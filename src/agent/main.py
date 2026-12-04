"""Agent entry point for Amazon Bedrock AgentCore Runtime.

Serves POST /invocations and GET /ping on port 8080 through BedrockAgentCoreApp.
The wire format is described in docs/handbook/04-architecture.md.

What the model is told and which tools it is offered are rebuilt before every
call to the model, from the session record, so they always match it.

Prompt text, reply text, people's names, tool arguments and documents are never
logged.
"""

import datetime
import importlib
import json
import logging
import os
import re
import sys
import time

from bedrock_agentcore import BedrockAgentCoreApp
from bedrock_agentcore.runtime.context import BedrockAgentCoreContext
from bedrock_agentcore.memory.integrations.strands.config import AgentCoreMemoryConfig
from bedrock_agentcore.memory.integrations.strands.session_manager import (
    AgentCoreMemorySessionManager,
)
from starlette.responses import JSONResponse
from strands import Agent
from strands import tool as as_tool
from strands.hooks import BeforeModelCallEvent, BeforeToolCallEvent
from strands.models import BedrockModel
from strands.tools.executors import SequentialToolExecutor

import loader
import prompt as prompts
from common.session import record as rec
from common.session.tools import CHANNEL_THREAD, DIRECT_MESSAGE, Turn, current_tools, make_tools


def _require_env(name):
    """Return a required environment variable, or stop the agent from starting."""
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"The {name} environment variable is not set.")
    return value


MODEL_ID = _require_env("MODEL_ID")
# How much the model reasons before answering. Unset, empty or "default" leaves
# the choice to the model.
REASONING_EFFORT = os.environ.get("REASONING_EFFORT")
MAX_PROMPT_CHARS = int(os.environ.get("MAX_PROMPT_CHARS", "4000"))
MEMORY_ID = os.environ.get("MEMORY_ID")
# The GitHub organisation the agent may work in, where the project has GitHub
# access. Empty where it has none.
GITHUB_ORG = os.environ.get("GITHUB_ORG") or ""
DEFAULT_ACTOR_ID = "default"

EMPTY_PROMPT_TEXT = "Please send a prompt."
LONG_PROMPT_TEXT = "The prompt is too long. The limit is {limit} characters."
ERROR_TEXT = "The agent could not produce a reply. Try again later."

# Tools of your own, as {name: function}. They are offered on every call to the
# model, whether or not a session is in progress. A function's name, type hints
# and docstring become the tool's description, as with the Strands @tool
# decorator. See docs/handbook/07-common-tasks.md.
OWN_TOOLS = {}

# Optional parts of the agent. Each is a module beside this one that is in the
# project only when its option was chosen when the project was generated, so it
# is used when it is there and not missed when it is not. A module has one
# function, attach(turn, org, person_texts), which is given the request's Turn,
# the GitHub organisation the deployment may work in, and a function returning
# what people have written in the conversation. It returns an object with:
#
#   guide            a section added to how a session is led, or ""
#   lines(record)    lines added to what the model is told of the session
#   tools()          its tools, as {name: function}
#   offered(record)  the names of those to offer for the record as it stands
#   log()            fields for the request's log record: no text people wrote
#   tool_calls       optionally, how many tool calls it counted itself
#
# It may also add to turn.after_finish (see common/session/tools.py).
#   stage_section(record)  optionally, a section of the prompt for the current stage
#
# A part may also add to turn.before_stage (see common/session/tools.py).
OPTIONAL_PARTS = ("repositories", "publishing", "workspace")


def _optional_parts():
    found = []
    for name in OPTIONAL_PARTS:
        try:
            found.append(importlib.import_module(name))
        except ModuleNotFoundError as missing:
            if missing.name != name:
                raise  # the part is here, and something it needs is not
    return found


EXTENSIONS = _optional_parts()

# What the caller sends in place of a person's message when a step that ran in
# the background has ended (see docs/handbook/04-architecture.md).
STEP_FINISHED = "step_finished"
STEP_FINISHED_TEXT = (
    "The step that was running has ended. Report it to the user now, as the session record "
    "describes it. If the record shows no step that has ended, its report was lost with the "
    "working copy: read where the feature stands, and say what is on the branch."
)
# Where a step's end is announced, so that the caller can ask for the report and
# post it. Absent where there is no caller that could, such as a branch's stack.
STEP_QUEUE_URL = os.environ.get("STEP_QUEUE_URL")

UNKNOWN_SPEAKER = "Someone"
NAME_CHARS = 80
END_WARNING_SECONDS = 24 * 60 * 60

logger = logging.getLogger("agent")
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO"))
if not logger.handlers:
    _handler = logging.StreamHandler(sys.stdout)
    _handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(_handler)
    logger.propagate = False

app = BedrockAgentCoreApp()

_model = None


class QuietWhenAReplyWasRequired(Exception):
    """The model stayed quiet twice when it had to reply. The caller treats it as a failure."""


def get_model():
    """Create the model client on first use so importing this module calls nothing."""
    global _model
    if _model is None:
        options = {"model_id": MODEL_ID}
        if REASONING_EFFORT and REASONING_EFFORT != "default":
            options["additional_request_fields"] = {"reasoning": {"effort": REASONING_EFFORT}}
        _model = BedrockModel(**options)
    return _model


def run_skill(instructions, access, root, step):
    """Run one skill kept in a repository, with the agent's model, and return its report.

    The skill is given as the model's instructions. The model may read anywhere
    in the working copy, write where `access` allows, and run the scripts
    common.workspace.scripts allows. It has no other tool. Between each call to
    the model and each tool, the step is asked whether its time is up.
    """
    from common.workspace import scripts

    def list_files(pattern: str = "**/*") -> str:
        """List the files of the repository that match a pattern such as specs/**/*.md."""
        paths, cut = access.list(pattern or "**/*")
        return "\n".join(paths) + ("\n(cut short)" if cut else "") if paths else "No file matches."

    def search_files(text: str, pattern: str = "**/*") -> str:
        """Find the lines of the repository's files that contain some text."""
        found, cut = access.search(text, pattern or "**/*")
        return "\n".join(f"{path}:{number}: {line}" for path, number, line in found) or "Nothing found."

    def read_file(path: str) -> str:
        """Read one file of the repository."""
        content, cut = access.read(path)
        return content + ("\n(cut short)" if cut else "")

    def write_file(path: str, content: str) -> str:
        """Write a file inside the feature's directory, replacing it if it is there."""
        access.write(path, content)
        return "Written."

    def edit_file(path: str, old: str, new: str) -> str:
        """Replace one passage of a file inside the feature's directory. The passage must occur once."""
        access.edit(path, old, new)
        return "Changed."

    def run_script(script: str, arguments: list = None) -> str:
        """Run one of Spec Kit's scripts, such as .specify/scripts/bash/setup-plan.sh, with arguments."""
        result = scripts.run_script(root, script, tuple(arguments or ()))
        ended = "timed out" if result.timed_out else f"exit code {result.exit_code}"
        return f"({ended})\n{result.output}"

    def answering(function):
        """Make a tool answer with the reason when it is refused, so the model can go on."""
        import functools

        @functools.wraps(function)
        def wrapper(*args, **kwargs):
            step.check()
            try:
                return function(*args, **kwargs)
            except Exception as error:
                if type(error).__name__ == "Refused":
                    return f"Not done. {error}"
                raise
        return wrapper

    tools = [as_tool(answering(function)) for function in
             (list_files, search_files, read_file, write_file, edit_file, run_script)]
    worker = Agent(model=get_model(), system_prompt=instructions, tools=tools,
                   callback_handler=None, tool_executor=SequentialToolExecutor())
    worker.hooks.add_callback(BeforeModelCallEvent, lambda event: step.check())
    worker.hooks.add_callback(BeforeToolCallEvent, lambda event: step.check())
    try:
        return str(worker("Run the step now, to its end.")).strip()
    except Exception as error:
        # The framework wraps what a hook or a tool raises. A step whose time is
        # up is stopped, whatever it was wrapped in.
        cause = error
        while cause is not None:
            if type(cause).__name__ == "Stopped":
                from common.workspace import steps
                raise steps.Stopped() from None
            cause = cause.__cause__ or cause.__context__
        raise


def _wire_steps():
    """Give the workspace, where the project has one, what it needs to run steps.

    A step runs after the reply that started it. While it runs the session is
    reported as busy, so that it is not ended for being idle. When it ends, the
    caller is told where there is one to tell.
    """
    workspace = next((part for part in EXTENSIONS if part.__name__ == "workspace"), None)
    if workspace is None:
        return
    from common.workspace import steps

    workspace.RUN_SKILL = run_skill
    tasks = {}

    def started(step):
        tasks[step.id] = app.add_async_task(f"step-{step.name}")

    def ended(step):
        if step.id in tasks:
            app.complete_async_task(tasks.pop(step.id))
        if STEP_QUEUE_URL and step.reply_to:
            import boto3

            notice = dict(step.reply_to)
            notice["stepId"] = step.id
            boto3.client("sqs").send_message(QueueUrl=STEP_QUEUE_URL, MessageBody=json.dumps(notice))
        logger.info(json.dumps({"step": step.name, "stepState": step.state,
                                "stepSeconds": step.seconds()}))

    steps.STEPS.on_start.append(started)
    steps.STEPS.on_end.append(ended)


_wire_steps()


def build_agent(session_id, actor_id):
    """Return an agent for one request.

    With MEMORY_ID set, the session's earlier messages and the agent's state are
    loaded from AgentCore Memory, and this exchange is saved to it. Tool calls
    and their results are left out of what is restored, so that a file read from
    a repository is not sent to the model again on every later turn. Without
    MEMORY_ID, the agent starts empty.
    """
    session_manager = None
    if MEMORY_ID and session_id:
        session_manager = AgentCoreMemorySessionManager(
            AgentCoreMemoryConfig(
                memory_id=MEMORY_ID,
                session_id=session_id,
                actor_id=actor_id,
                filter_restored_tool_context=True,
            )
        )
    return Agent(
        model=get_model(),
        system_prompt=prompts.build_system_prompt(None),
        callback_handler=None,
        session_manager=session_manager,
        # The tools change one record, so they run one after another.
        tool_executor=SequentialToolExecutor(),
    )


def clean_name(name):
    """Return a person's name made safe to put in front of the model.

    A display name is text its owner chose. Line breaks and markup are removed
    and its length is limited, so it cannot pass for anything but a name.
    """
    if not isinstance(name, str):
        return UNKNOWN_SPEAKER
    name = re.sub(r"[\x00-\x1f\x7f]", " ", name)
    name = re.sub(r"[<>`\[\]]", "", name)
    name = re.sub(r"\s+", " ", name).strip()[:NAME_CHARS].strip()
    return name or UNKNOWN_SPEAKER


def _end_time(value):
    """Return when the thread stops being answered as (text, datetime), or (None, None)."""
    if not isinstance(value, str):
        return None, None
    try:
        when = datetime.datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None, None
    if when.tzinfo is None:
        when = when.replace(tzinfo=datetime.timezone.utc)
    when = when.astimezone(datetime.timezone.utc)
    return when.strftime("%Y-%m-%d %H:%M"), when


def normalise(messages):
    """Make restored messages a sequence a model accepts, in place.

    With tool traffic left out, or after a request that failed part-way, two
    messages from the same side can be left running, or the conversation can
    begin with the model's words. Runs are joined into one message and leading
    model messages are dropped.
    """
    joined = []
    for message in messages:
        if joined and joined[-1]["role"] == message["role"]:
            joined[-1] = {"role": message["role"],
                          "content": list(joined[-1]["content"]) + list(message["content"])}
        elif joined or message["role"] == "user":
            joined.append(message)
    messages[:] = joined
    return messages


def _sync_tools(agent, offered):
    """Make the agent's tool registry hold exactly the offered tools, given as {name: tool}."""
    registry = agent.tool_registry
    for name in list(registry.registry):
        if name not in offered:
            registry.remove(name)
    for name, offered_tool in offered.items():
        if name not in registry.registry:
            registry.register_tool(offered_tool)


def _token_usage(result):
    usage = getattr(getattr(result, "metrics", None), "accumulated_usage", None) or {}
    return usage.get("inputTokens"), usage.get("outputTokens")


def _log_request(record, started):
    """Write the one log record for a request. Prompt and reply text are never logged."""
    record["durationMs"] = int((time.monotonic() - started) * 1000)
    logger.info(json.dumps(record))


def _answer(agent, payload, prompt, log, now):
    """Run one message through the agent. Return (kind, text, documents)."""
    speaker = clean_name(payload.get("speakerName"))
    conversation_type = payload.get("conversationType")
    if conversation_type != CHANNEL_THREAD:
        conversation_type = DIRECT_MESSAGE
    addressed = payload.get("addressed") is not False
    message_id = payload.get("messageId")
    message_id = message_id if isinstance(message_id, str) and message_id else None
    ends_text, ends_at = _end_time(payload.get("threadEndsAt"))
    if conversation_type != CHANNEL_THREAD:
        ends_text, ends_at = None, None

    # A step's end is the system speaking, not a person: nobody joins the session for it.
    from_system = payload.get("event") == STEP_FINISHED

    state = agent.state
    rec.begin_message(state, message_id)
    session = rec.load(state, loader.SKILLS)
    warn_end = False
    if session:
        session.next_turn()
        if not from_system:
            session.add_person(speaker)
        left = (ends_at - now).total_seconds() if ends_at else None
        if (session.in_progress and left is not None and 0 < left < END_WARNING_SECONDS
                and not session["endWarned"]):
            session.data["endWarned"] = True
            warn_end = True
        rec.save(state, session)
    quiet_allowed = bool(
        session and session.in_progress and conversation_type == CHANNEL_THREAD and not addressed
    )

    turn = Turn(state, speaker, loader.SKILLS, conversation_type, ends_text,
                today=now.date().isoformat(), agent_name=prompts.AGENT_NAME)
    # Where a later report of a step should be posted, kept only for the caller's
    # use: the agent does not read it.
    reply_to = payload.get("replyTo")
    turn.reply_to = reply_to if isinstance(reply_to, dict) else None
    turn.session_id = log.get("sessionId")
    turn.actor_id = payload.get("actorId") if isinstance(payload.get("actorId"), str) else None

    def person_texts():
        """What people have written: this message, and theirs among those still in view."""
        texts = [prompt]
        for message in agent.messages:
            if message["role"] == "user":
                texts.extend(block["text"] for block in message["content"] if "text" in block)
        return texts

    extensions = [part.attach(turn, GITHUB_ORG, person_texts) for part in EXTENSIONS]
    extra = dict(OWN_TOOLS)
    for extension in extensions:
        extra.update(extension.tools())
    tools = make_tools(turn, extra=extra)

    def before_model_call(event):
        current = rec.load(state, loader.SKILLS)
        agent.system_prompt = prompts.build_system_prompt(
            current, rec.load_repositories(state), ends_text, warn_end, extensions=extensions
        )
        always = tuple(OWN_TOOLS) + tuple(
            name for extension in extensions for name in extension.offered(current))
        _sync_tools(agent, current_tools(turn, tools, current, always=always))

    agent.hooks.add_callback(BeforeModelCallEvent, before_model_call)
    normalise(agent.messages)

    if from_system:
        result = agent(prompts.system_message(prompt))
    else:
        result = agent(prompts.user_message(prompt, speaker, quiet_allowed))
    text = str(result).strip()
    if prompts.is_quiet(text) and not quiet_allowed:
        result = agent(prompts.REPLY_REQUIRED_NUDGE)
        text = str(result).strip()
        if prompts.is_quiet(text):
            raise QuietWhenAReplyWasRequired()

    rec.end_message(state)
    manager = getattr(agent, "_session_manager", None)
    if manager is not None:
        manager.sync_agent(agent)

    current = rec.load(state, loader.SKILLS)
    if current:
        log["skill"], log["stage"] = current["skill"], current["stage"]
    log["toolCalls"] = turn.tool_calls + sum(
        getattr(extension, "tool_calls", 0) for extension in extensions)
    log["documents"] = len(turn.documents)
    for extension in extensions:
        log.update(extension.log())
    log["inputTokens"], log["outputTokens"] = _token_usage(result)

    if prompts.is_quiet(text):
        return "no_reply", "", []
    text = prompts.without_marker(text)
    if not text:
        raise QuietWhenAReplyWasRequired()
    return "answer", text, turn.documents


@app.entrypoint
def invoke(payload, context):
    started = time.monotonic()
    request_id = BedrockAgentCoreContext.get_request_id()
    session_id = getattr(context, "session_id", None)
    payload = payload if isinstance(payload, dict) else {}
    prompt = payload.get("prompt")
    prompt = prompt.strip() if isinstance(prompt, str) else ""
    if payload.get("event") == STEP_FINISHED:
        prompt = STEP_FINISHED_TEXT
    actor_id = payload.get("actorId")
    actor_id = actor_id if isinstance(actor_id, str) and actor_id else DEFAULT_ACTOR_ID

    record = {
        "requestId": request_id,
        "sessionId": session_id,
        "promptChars": len(prompt),
    }

    if not prompt:
        record["kind"] = "input_rejection"
        _log_request(record, started)
        return {"kind": "input_rejection", "text": EMPTY_PROMPT_TEXT, "requestId": request_id}

    if len(prompt) > MAX_PROMPT_CHARS:
        record["kind"] = "input_rejection"
        _log_request(record, started)
        return {
            "kind": "input_rejection",
            "text": LONG_PROMPT_TEXT.format(limit=MAX_PROMPT_CHARS),
            "requestId": request_id,
        }

    record["modelId"] = MODEL_ID
    try:
        agent = build_agent(session_id, actor_id)
        now = datetime.datetime.now(datetime.timezone.utc)
        kind, text, documents = _answer(agent, payload, prompt, record, now)
    except Exception as error:  # Any failure becomes a generic reply; detail goes to the log.
        record["kind"] = "error"
        record["errorType"] = type(error).__name__
        _log_request(record, started)
        # The traceback names the place, not the words: no exception here carries what
        # a person wrote, and tools log their own faults by type alone.
        logger.exception("Request %s failed", request_id)
        return JSONResponse(
            {"kind": "error", "text": ERROR_TEXT, "requestId": request_id},
            status_code=500,
        )

    record["kind"] = kind
    _log_request(record, started)
    reply = {"kind": kind, "text": text, "requestId": request_id}
    if documents:
        reply["documents"] = documents
    return reply


if __name__ == "__main__":
    app.run()

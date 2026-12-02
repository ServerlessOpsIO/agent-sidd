"""A step that runs after the reply that started it.

Some of what the agent does in a repository takes minutes: writing a
specification or a plan. A reply cannot wait that long, so such work is a step.
The message that starts it is answered at once, the step runs on a thread of
its own in the same session, and how it ended is kept here for the next
request to read.

One step runs at a time. A step has a deadline and is stopped when it passes:
the work asks, between each thing it does, whether its time is up. A thread
cannot be stopped from outside, so the work must ask.

This module knows nothing of repositories, models or sessions. It is given the
work as a function. What the work returns, a summary, the paths it changed and
whether they were pushed, is kept on the step.

Nothing here logs what a step wrote or said. A failure is logged by its type.
"""

import logging
import threading
import time
import uuid
from dataclasses import dataclass, field

logger = logging.getLogger("agent")

LIMIT_SECONDS = 15 * 60
SUMMARY_CHARS = 6000

RUNNING = "running"
DONE = "done"
FAILED = "failed"
STOPPED = "stopped"
ENDED = (DONE, FAILED, STOPPED)


class Stopped(Exception):
    """The step's time is up. Raised inside the work, by the step's own check."""


class Busy(Exception):
    """A step is already running."""


@dataclass
class Step:
    """One step and how it ended. Held in the session's machine, not in the record."""

    name: str
    started: float
    deadline: float
    clock: object = time.monotonic
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    state: str = RUNNING
    summary: str = ""
    changed: tuple = ()      # paths written, relative to the repository
    pushed: bool = False     # whether what it wrote reached GitHub
    data: dict = field(default_factory=dict)   # what the work found, for the session to record
    reply_to: object = None  # where the caller wants the report posted; opaque here
    absorbed: bool = False   # whether the session has taken the result into its record

    @property
    def running(self):
        return self.state == RUNNING

    def seconds(self):
        return max(0, int(self.clock() - self.started))

    def check(self):
        """Raise Stopped when the step's time is up. The work calls this between its actions."""
        if self.clock() >= self.deadline:
            raise Stopped()

    def about(self):
        """Return what the session keeps of a step: nothing a script printed or a file held."""
        return {
            "id": self.id, "name": self.name, "state": self.state, "seconds": self.seconds(),
            "summary": self.summary, "changed": list(self.changed), "pushed": self.pushed,
        }


class Steps:
    """The steps of one session's machine: the one running, or the last that ran."""

    def __init__(self, clock=time.monotonic, thread=threading.Thread):
        self.clock = clock
        self.thread = thread
        self.last = None
        self._lock = threading.Lock()
        # Told when a step starts and when it ends, so that the session can be
        # reported as busy and the caller can be told the result. Each is given
        # the step. A failure in either is logged and does not fail the step.
        self.on_start = []
        self.on_end = []

    def running(self):
        """Return the step that is running, or None."""
        step = self.last
        return step if step is not None and step.running else None

    def start(self, name, work, reply_to=None, limit=LIMIT_SECONDS):
        """Start a step and return it at once. Raises Busy when one is running.

        work is given the step and returns a dict with any of: summary,
        changed, pushed, data. It calls step.check() between its actions. When
        it raises Stopped the step is stopped; any other exception fails it.
        """
        with self._lock:
            if self.running():
                raise Busy()
            now = self.clock()
            step = Step(name=name, started=now, deadline=now + limit, clock=self.clock,
                        reply_to=reply_to)
            self.last = step
        self._tell(self.on_start, step)
        self.thread(target=self._run, args=(step, work), daemon=True).start()
        return step

    def _run(self, step, work):
        state, result = DONE, {}
        try:
            result = work(step) or {}
            # Work that finished after its time is still stopped: nothing of
            # it is to be treated as done.
            step.check()
        except Stopped:
            state = STOPPED
        except Exception as error:  # The step's fault must not take the session's machine with it.
            logger.error("Step %s failed: %s", step.name, type(error).__name__)
            state = FAILED
            result = getattr(error, "partial", None) or {}
        step.summary = str(result.get("summary") or "")[:SUMMARY_CHARS]
        step.changed = tuple(result.get("changed") or ())
        step.pushed = bool(result.get("pushed")) and state == DONE
        step.data = dict(result.get("data") or {}) if state == DONE else {}
        step.state = state
        self._tell(self.on_end, step)

    def _tell(self, listeners, step):
        for listener in list(listeners):
            try:
                listener(step)
            except Exception as error:
                logger.error("Step listener failed: %s", type(error).__name__)

    def forget(self):
        """Drop the last step once it has ended, so that it is not reported twice."""
        if self.last is not None and not self.last.running:
            self.last = None


# The steps of this process. One session has one machine, so one of these.
STEPS = Steps()

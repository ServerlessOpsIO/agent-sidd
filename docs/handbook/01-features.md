# Features

## The agent

- A Python 3.14 program in `src/agent/` using the Strands Agents SDK.
- A persona in `src/agent/persona.md`: who SiDD is, how it leads a conversation, how it
  speaks, and four rules that hold in every conversation. SiDD is a facilitator of
  spec-driven development (SDD) conversations for engineering teams: it asks, listens and
  reflects back to draw out what people want built. It answers a plain question that bears
  on SDD or on the feature being discussed, turns away what is neither, and never supplies
  a requirement, a scope or an acceptance criterion of its own. Its name was set from the
  Backstage form.
- Skills in `src/agent/skills/`, in the published Agent Skills format. A skill says what one
  kind of session is about. SiDD has one, `sdd`, which leads a spec-driven development
  session with GitHub Spec Kit. See [Spec-driven development sessions](12-sdd-sessions.md).
- A model on Amazon Bedrock, chosen by the `ModelId` deployment parameter. It is set to
  `us.openai.gpt-6.2-sol` in `cfn-parameters.json`.
- A reasoning effort setting, `ReasoningEffort`, for how much the model reasons before it
  answers. It is set to `default`; `default` leaves the choice to the model.
- Input checks before the model is called: empty prompts and prompts over `MaxPromptChars`
  (4,000 characters by default) are rejected without spending tokens.
- A generic error reply. Failure details go to the log and never to the caller.
- Conversation memory in AgentCore Memory. Requests that share a session ID continue one
  conversation; its messages and its session record are kept for `MemoryEventExpiryDays`
  (14 days by default).

## Guided sessions

SiDD leads people through a session of one of its skills, stage by stage, and gives them
a written document at the end. The participants do the work; the agent asks, explains and
records. See [Guided sessions](10-guided-sessions.md).

- A skill declares its stages, what is recorded in each, and its document in one YAML
  file. The tools the model is offered, the session record and the document are made from
  it. A new kind of session needs no new code.
- The session is kept as a record in the agent's state, not left to the model's memory of
  the conversation. The model changes it only through tools, and code keeps the rules that
  can be counted.
- What the model is told, and which tools it is offered, are rebuilt before every call to it.
- Hints, at most one for each entry in each stage, and facilitator's notes that are posted
  only when the session ends. A skill may turn both off, as `sdd` does.
- A skill may group its stages into phases, and an optional part of the agent may check a
  stage before it is entered. That is how the Plan phase of an SDD session waits for the
  specification's pull request to be merged.
- The written document and the notes are laid out by code from the record, as Markdown
  files. The model writes neither.
- In a conversation with several people the agent may stay quiet when they talk among
  themselves.
- A command plays a fixed session against the deployed agent and checks the result.

## GitHub

- The agent can read files from public repositories of the `ServerlessOpsIO` organisation, once
  a person has named one, to check what it is told.
- When a session finishes, the agent offers to open a pull request that adds the
  session's document to a repository of the `ServerlessOpsIO` organisation.
- It acts as a GitHub App of its own. It only opens pull requests and adds to its own. It
  never writes to a default branch and never merges, closes or deletes.
- It writes nothing until a person agrees, and warns first when the repository is public.
- Publishing is off until the app is created and installed. See [GitHub](11-github.md).
- In an SDD session the agent works in its own clone of a repository the app is installed
  on, public or private: it runs the repository's Spec Kit skills there, pushes branches
  named `spec/…` and `plan/…`, opens an issue and pull requests, and comments on the issue.
  It writes only inside the feature's spec directory, never overwrites another person's
  commit, and still never merges. See [Spec-driven development sessions](12-sdd-sessions.md).

## Hosting

- An Amazon Bedrock AgentCore Runtime, which runs the agent as a Linux arm64 container image
  and costs nothing while idle.
- Callers authenticate with IAM. There is no public, unauthenticated endpoint.
- An IAM execution role scoped to the agent's log groups, model and image repository.

## Delivery

- Unit tests that replace the model with a fake, so they never call AWS.
- GitHub Actions workflows that test the agent, build and push its image, and deploy the stack.
  Every deploying branch gets its own stack and its own runtime.

## The Slack app

- A Slack app for the agent, named SiDD. Its definition is `apps/slack/manifest.yaml`.
- A workflow that checks the definition on branches, applies it to Slack when it changes on
  `main`, reapplies it once a day, and creates the app only when started by hand.
- The app's ID, signing secret, client ID, client secret and bot token stored as GitHub
  values.
- **The agent answers in Slack.** A mention in a channel gets the agent's reply in a thread,
  and a direct message gets it in the direct message. See
  [Slack messaging](09-slack-messaging.md).

## The Slack receiving service

- A public address on API Gateway that accepts a request only when Slack's signature proves
  Slack sent it.
- Four Lambda functions in `src/handlers/`: one receives and queues, one asks the agent and
  posts the reply, one cleans up after a message that was not finished, and one posts the
  report of a step that ran in the background.
- Two SQS queues for messages, and one for notices that a step has ended. No database: which threads SiDD takes part in is read from Slack.
- One Slack thread is one agent session, shared by everyone in the thread. A direct message
  is one continuous session, answered without threads. A thread's earlier messages are given
  to the agent the first time SiDD answers in it.
- Only full members of the workspace are answered.
- What people write is never logged, and waits in a queue for at most an hour.
- Present only in the stack deployed from `main`, once the Slack app's secrets exist.

## Observability

- One structured JSON log record per request, with a correlation ID, outcome, duration and
  token usage. Prompt and reply text are not logged, nor are people's names or documents.
- OpenTelemetry traces through the AWS distribution, delivered to AWS X-Ray. Two settings
  keep what people write out of them.

## Not included

These are left for the project to add when it needs them: a chat front end other than Slack, reference
knowledge, gateways, multi-agent orchestration, and dashboards or alerts.

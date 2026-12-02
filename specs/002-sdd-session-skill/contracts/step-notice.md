# Contract: messages between the agent and the Slack service

**Spec**: [../spec.md](../spec.md) | **Research**: [../research.md](../research.md) R3

Two additions to what already passes between them.

## Where to reply

`AnswerSlackMessage` adds one field to the body it sends the agent.

| Field | Type | Meaning |
|---|---|---|
| `replyTo` | object | Where a later report should be posted: `teamId`, `channel`, `threadTs`, `user`. Opaque to the agent, which keeps it for the length of a step and returns it in the notice. |

Absent from a caller that is not Slack, such as `scripts/invoke.py`. A step then sends no
notice, and its result is given on the next call.

## The step notice

Sent by the agent to the step queue when a step ends, by any ending.

```json
{
  "sessionId": "slack-T0123-C0456-1733170000-000100",
  "actorId": null,
  "conversationType": "channel_thread",
  "stepId": "8f1c…",
  "replyTo": { "teamId": "T0123", "channel": "C0456", "threadTs": "1733170000.000100", "user": "U0789" }
}
```

`actorId` is null from Slack, which sends none: everyone in a thread shares one
conversation. `conversationType` is as it was for the message that started the step.
`threadTs` is null in a one-to-one direct message.

It holds no text: not the step's name, its summary, nor anything a person wrote.

## Reporting a step

`ReportStep` is triggered by the queue. For each notice it:

1. Calls the agent in the session named, with the body below.
2. Posts the agent's reply in the thread named by `replyTo`, with any documents.
3. On a failed call, tries once more. On a second failure it posts one fixed sentence
   saying a step finished and SiDD could not report it, and that asking where things stand
   will.

```json
{ "event": "step_finished", "stepId": "8f1c…", "actorId": "U0789",
  "conversationType": "channel_thread", "replyTo": { "…": "…" } }
```

`conversationType` is `channel_thread` or `direct_message`, as it was for the message that
started the step. In a one-to-one direct message the reply is posted in the direct
message itself, as every reply there is, and the session is the direct message's one
session.

The agent treats this as the system speaking, not a person: no participant is added, and
the model is told only that the step has ended and how. A notice for a step the agent no
longer knows, because the machine was replaced, is answered by reading where the feature
stands.

## Timing

| What | Limit |
|---|---|
| The reply that starts a step | As any reply today |
| A step | 15 minutes, then stopped (FR-064) |
| The report after a step ends | One call to the agent, as any reply |

A message from a person while a step runs is answered in the ordinary way, and is told the
step is still running (FR-062).

## Where it exists

The queue and `ReportStep` are in the stack deployed from `main`, as the rest of the Slack
service is. The agent sends a notice only when it is given the queue's address.

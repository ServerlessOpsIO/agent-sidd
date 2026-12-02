# Data Model: SiDD Leads a Spec-Driven Development Session

**Date**: 2026-12-02 | **Spec**: [spec.md](spec.md) | **Research**: [research.md](research.md)

Nothing is stored that was not stored before, apart from one queue of short-lived notices.
What this feature adds is structure: entries in the session record, facts read from GitHub
and the working copy, and files written to a repository.

## In the session record

Kept in the agent's state in AgentCore Memory with the conversation, as today. The kinds
of entry are declared in the skill's `session.yaml`.

### The user story

| Kind | Prefix | Fields | Recorded in | Who gives it |
|---|---|---|---|---|
| `sentence` | US | `text` (required) | `story` | The user |
| `problem` | P | `text` (required) | `story` | The user; SiDD may propose |
| `solution` | S | `text` (required) | `story` | The user; SiDD may propose |
| `scope` | SC | `text` (required), `side`: `in`, `out` or `boundary` (required) | `story` | The user only |
| `dependency` | D | `text` (required), `state`: `in_place`, `needed` or `risk` | `story` | The user; SiDD may state facts and propose |
| `criterion` | AC | `text` (required) | `story` | The user only |

The session's document is made from these: "User story: <feature>". It is what is read
back (FR-014), what is given to `/speckit-specify` (FR-015), and the issue's body (FR-017).

### Decisions

| Kind | Prefix | Fields | Recorded in |
|---|---|---|---|
| `decision` | DC | `question` (required), `answer` (required), `about`: `story`, `clarify`, `plan`, `analysis`, `checklist` or `skip` (required) | Every stage |

### What a scan and an analysis return

| Kind | Prefix | Fields | Recorded in |
|---|---|---|---|
| `question` | CQ | `text` (required), `why`, `options`, `recommended`, `state`: `open` or `settled` (required) | `clarify` |
| `finding` | F | `text` (required), `severity`: `critical`, `high`, `medium` or `low`, `where`, `needs`: `decision` or `none` (required), `state`: `open` or `settled` (required) | `analyze` |

Written by the workspace from a step's result, not typed by the model in conversation. A
question becomes `settled` when its answer is recorded as a decision. They last for the
session, so SiDD can go through them one at a time however long that takes.

A decision in `clarify` is also written into the specification's Clarifications by the
Spec Kit skill. A decision with `about: skip` names a step the user had skipped (FR-046).

### The feature

One for a session, set by the workspace's tools and not by the model.

| Field | Meaning | Rule |
|---|---|---|
| `repository` | The repository's name | In the organisation; the App installed; named by a person |
| `shortName` | The feature's short name | Proposed by SiDD, confirmed by the user (FR-014) |
| `issueType` | `feature`, `bug` or `doc` | Confirmed by the user (FR-014) |
| `specDirectory` | Such as `specs/002-sdd-session-skill` | The next free number and the short name; set once |
| `issue` | The issue's number | Set when the issue is opened |
| `confirmed` | Whether the story was confirmed | Set on a later message than the read-back |
| `skipped` | Steps the user had skipped | Names of stages |

### A step

At most one at a time for a session. Held in the session machine's memory and mirrored in
the record so the model is told of it.

| Field | Meaning |
|---|---|
| `name` | `specify`, `clarify-scan`, `plan`, `checklist`, `tasks` or `analyze` |
| `state` | `running`, `done`, `failed` or `stopped` |
| `startedAt`, `deadline` | The deadline is 15 minutes after the start |
| `summary` | What the step said when it ended, cut to a limit. Questions and findings are taken from it into entries. |
| `changed` | Paths the step wrote, relative to the repository |
| `pushed` | Whether the step's commit reached GitHub |

State transitions: `running` to `done`, `failed` (the skill or a script failed) or
`stopped` (the deadline). Only `done` commits and pushes. After `failed` or `stopped` the
files written stay in the working copy until the user chooses to run the step again or to
keep them. A step that is not `running` is cleared once it has been
reported.

## Read from GitHub and the working copy

Never stored. Read each time by `feature_status`.

| Fact | From |
|---|---|
| The features in a repository | The directories under `specs/` on the main branch and on `spec/*` branches |
| Which documents a feature has | The files in its spec directory |
| The feature's issue | `serverlessops.io/spec-issue` in its catalog file |
| The Spec pull request and its state | The pull request whose head is `spec/<name>`: `open`, `merged` or `closed` |
| The Plan pull request and its state | The same, for `plan/<name>` |
| Unchecked checklist items | Lines beginning `- [ ]` in the files under `checklists/` |
| Whether Spec Kit is set up, and where its skills are | `.specify/integration.json` for the integration in use, and `.specify/integrations/<integration>.manifest.json` for the files it installed |

**The gate** is one of these facts: the Spec pull request's state is `merged`.

**Where a feature stands**, worked out from them:

| What exists | Stands at |
|---|---|
| No spec directory | Not started |
| A `spec/<name>` branch, no pull request | Spec phase in progress |
| A Spec pull request, open | Waiting for review of the specification |
| A Spec pull request, closed and not merged | Stopped. Plan cannot start. |
| A Spec pull request, merged; no plan branch | Ready to plan |
| A `plan/<name>` branch, no pull request | Plan phase in progress |
| A Plan pull request, open | Waiting for review of the plan |
| A Plan pull request, merged | Both phases done |

## Written to the repository

All on a phase's branch. All inside the spec directory, except `.specify/feature.json`,
which Spec Kit's scripts use to find it and which this project leaves out of git.

| File | Written by | Phase |
|---|---|---|
| `spec.md`, `checklists/requirements.md` | `/speckit-specify`, `/speckit-clarify` | Spec |
| `catalog-info.yaml` | Code, from a fixed form | Spec |
| `plan.md`, `research.md`, `data-model.md`, `quickstart.md`, `contracts/` | `/speckit-plan` | Plan |
| `checklists/<name>.md` | `/speckit-checklist`; boxes checked in `review` | Plan |
| `tasks.md` | `/speckit-tasks` | Plan |

`/speckit-analyze` writes nothing. Changes that follow from its findings are made in the
conversation, to the files above.

## On GitHub

| Thing | Made by | Rule |
|---|---|---|
| Branch `spec/<name>` | `begin_phase` | From the main branch |
| Branch `plan/<name>` | `begin_phase` | From the main branch as it is on GitHub, after the gate |
| Issue | `open_issue` | Body is the user story; type is `feature`, `bug` or `doc` |
| Comment on the issue | `comment_on_issue` | One at the end of each phase; names any skipped step |
| Pull request | `open_pull_request` | Title begins `spec:` or `plan:`; names any skipped step |

## The step queue

One SQS queue, in the stack deployed from `main` only. A notice is a few identifiers and no
text a person wrote. See [contracts/step-notice.md](contracts/step-notice.md).

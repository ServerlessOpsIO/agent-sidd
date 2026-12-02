# Implementation Plan: SiDD Leads a Spec-Driven Development Session

**Branch**: `plan/002-sdd-session-skill` | **Date**: 2026-12-02 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/002-sdd-session-skill/spec.md`

**Implementation branch**: `feature/002-sdd-session-skill`, off `origin/main`.

## Summary

SiDD gains an SDD skill and the means to carry it out. The skill is written in the form
the project's session engine already reads: stages in order, a record of what the user
gives, and guidance for each stage. A new optional part of the agent, the workspace, gives
SiDD a working copy of a named repository, runs the repository's Spec Kit skills in it,
and does every GitHub action through tools whose rules are kept in code: branch names,
title prefixes, the gate, and what may be written, run or deleted.

The spec's largest assumption holds: each AgentCore session is its own machine with its
own filesystem ([research.md](research.md) R1). The working copy is not durable, so
GitHub is treated as the truth and the working copy is rebuilt when it is missing (R2).
The repository's Spec Kit skills are found from Spec Kit's own record of what it
installed, whichever coding agent the repository was set up for (R5).

## Technical Context

**Language/Version**: Python 3.14.

**Primary Dependencies**: Strands Agents SDK 1.65.0 and bedrock-agentcore 1.26.0, both
already in use. `git` is added to the agent's image. No new Python package is planned.

**Storage**: None added. The session record stays in AgentCore Memory. The working copy is
on the session machine's own disk and is disposable. One SQS queue is added for step
notices.

**Testing**: pytest, as `pipenv run test-unit`. Git is tested against a repository made in
a temporary directory; GitHub and Slack are faked, as the existing tests do.

**Target Platform**: Amazon Bedrock AgentCore Runtime (microVM sessions), reached through
the existing Slack receiving service.

**Project Type**: A deployed AI agent with a Slack front end.

**Performance Goals**: A reply that starts a step comes back as fast as any reply today.
Any one step ends within 15 minutes (FR-064).

**Constraints**:

- The working copy does not survive an idle session ([research.md](research.md) R2).
- The Slack worker waits at most its attempt time for a reply (R3).
- SiDD writes only inside a feature's spec directory, runs only Spec Kit's scripts, and
  holds no credential where a script can read it (R4, R6).
- The persona still names no stage and no tool.

**Scale/Scope**: One skill of ten stages; one optional part; five additions to the session
engine; one function and one queue added to the Slack service; two persona rules reworded.
The largest feature in the project so far.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

`.specify/memory/constitution.md` is the unfilled template. The constitution is left to a
later feature (issue #9), so there are no gates to evaluate.

In their place the plan holds to the project's own written rules, from the handbook:

| Rule | Held by |
|---|---|
| A new kind of session is a `session.yaml` and its words, not new code | The SDD skill is an engine skill. The engine changes only where no skill could express the need (R9). |
| A rule that can be counted is kept by code, whatever the model was told | The gate, names, prefixes, writes, scripts and deletions are in the workspace's tools ([contracts/workspace-tools.md](contracts/workspace-tools.md)). |
| The engine knows nothing of GitHub | The workspace is an optional part beside `repositories` and `publishing`. |
| Nothing a person wrote is logged | The workspace logs counts and names of steps only. |
| The persona holds no instruction for a session | Two rules are reworded; neither names a stage or a tool. |
| Each rule the persona or guide must contain has a test | [contracts/skill.md](contracts/skill.md) lists the phrases. |

**Result**: Pass, before and after design.

## Project Structure

### Documentation (this feature)

```text
specs/002-sdd-session-skill/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── skill.md             # The SDD skill: stages, entries, and what its text must say
│   ├── workspace-tools.md   # The tools, and the rule each keeps in code
│   └── step-notice.md       # The messages between the agent and the Slack service
├── checklists/
├── catalog-info.yaml
└── tasks.md                 # Written by /speckit-tasks
```

### Source Code (repository root)

```text
src/agent/
├── skills/sdd/                  # NEW. The SDD skill
│   ├── SKILL.md
│   ├── session.yaml
│   ├── SOURCE.md
│   └── references/              # One file for each of the ten stages
├── workspace.py                 # NEW. The optional part: attaches the tools below
├── workspace.md                 # NEW. Its section of the guide
├── main.py                      # Step notices; background tasks; the workspace part
├── persona.md                   # Two rules reworded
├── publishing.py                # Honours a skill that turns publishing off
└── Dockerfile                   # git

src/common/common/
├── workspace/                   # NEW
│   ├── clone.py                 # Clone, fetch, check out, commit, push with a check
│   ├── files.py                 # Read, list, search, write, edit; confined
│   ├── scripts.py               # Run a Spec Kit script; confined and timed
│   ├── speckit.py               # Find the skills from Spec Kit's own record of what it
│   │                            # installed; the next spec number; checklist state
│   ├── steps.py                 # Run one Spec Kit skill in the background, to a deadline
│   ├── status.py                # Where a feature stands; the gate
│   └── catalog.py               # The specification's catalog file
├── github/
│   ├── app.py                   # Issues; pull request state; delete a branch
│   └── issues.py                # NEW. Open, comment, close
└── session/
    ├── schema.py                # A stage's phase; notes and publishing switches
    ├── tools.py                 # A check before a stage is entered
    ├── summary.py               # Says when a step is running
    └── guide.md                 # Unchanged in what it says

src/handlers/
├── AnswerSlackMessage/          # Sends where to reply with each message
└── ReportStep/                  # NEW. Takes a step notice, asks the agent, posts the reply

template.yaml                    # Step queue, ReportStep, session lifetime, IAM
apps/github/manifest.json        # issues: write
tests/unit/                      # Tests for all of the above
docs/handbook/                   # Features, architecture, guided sessions, GitHub, Slack
README.md
```

**Structure Decision**: The existing layout is kept. The workspace follows the pattern of
the two optional parts already there: a module beside `main.py` that attaches tools and a
section of the guide, with its working code in `src/common/common/`.

## How a session runs

The stages, in order. A phase is a group of stages; the gate stands before `plan`.

| Phase | Stage | What happens | Where it runs |
|---|---|---|---|
| Spec | `story` | The user story conversation. SiDD opens the repository, reads what bears on the feature, and records the six components as the user gives them. It reads the story back with a proposed short name and issue type. | Conversation |
| Spec | `specify` | On confirmation: the branch, `/speckit-specify`, the catalog file, the issue. | Background step |
| Spec | `clarify` | A scan produces up to five questions, recorded as entries. Each is asked in turn and its answer written into the specification as the repository's clarify skill directs. Repeated until the user is satisfied. | Step, then conversation |
| Spec | `spec-pr` | The pull request titled `spec:` and the comment on the issue. | Conversation |
| Plan | `plan` | The gate. The branch. `/speckit-plan`. | Background step |
| Plan | `checklist` | `/speckit-checklist`. | Background step |
| Plan | `tasks` | `/speckit-tasks`. | Background step |
| Plan | `analyze` | `/speckit-analyze`, its findings recorded as entries, then taken one at a time. Repeated until the user is satisfied. | Step, then conversation |
| Plan | `review` | Each unchecked checklist item, one by one. | Conversation |
| Plan | `plan-pr` | The pull request titled `plan:` and the comment on the issue. | Conversation |

A feature picked up in a later conversation starts a session on the same skill, opens the
repository, reads where the feature stands, and goes to the stage that comes next.

In the `clarify`, `analyze` and `review` stages the conversation's model is shown the
repository's Spec Kit skill for that stage, and follows it (research.md R4). In every
other stage it sees no text from the repository except as content it has read.

## Changes made after analysis

`/speckit-analyze` on 2026-12-02 found nine points, none critical. Eight were applied and
one needed no change. One needed the owner's decision and is in the spec's planning
clarifications: the conversation follows the repository's skill in three stages.

## Changes made after the checklist review

The owner reviewed `checklists/session.md` on 2026-12-02. Thirty-five items were approved
as they stood. Nine led to decisions, each recorded in the spec's Clarifications and
carried into the contracts and tasks: what SiDD says before anything is created; what
"conversational" means; how much of a repository is read; a user story changed after it is
confirmed; when a proposal needs alternatives; what a progress comment contains; what
happens when someone else has pushed; which findings need a decision; and what a failed
step leaves behind.

## What keeps each rule

| Rule | Kept by |
|---|---|
| The repository is in the organisation, the App is installed, and a person named it (FR-004, FR-005) | `open_repository` |
| Spec Kit is set up (FR-006) | `open_repository` |
| Nothing is written before the story is confirmed (FR-014) | Write tools are offered from `specify` on; `begin_phase` needs a confirmation on a later message |
| Branch names (FR-015, FR-030) | `begin_phase` makes the name; no tool takes one |
| Issue type is feature, bug or doc (FR-017) | `open_issue` accepts nothing else |
| Title prefixes (FR-019, FR-039) | `open_pull_request` writes the prefix |
| The gate (FR-020 to FR-023) | A check in code when `plan` is entered |
| No merge (FR-026) | No such tool |
| Another person's commit is never overwritten; one outside the spec directory is brought in, one inside it stops the push (FR-029a) | `save_progress`, `resolve_push` |
| Commit and push after each step (FR-029b) | The step runner and `save_progress` |
| Writes stay in the spec directory; only Spec Kit scripts run (FR-008, FR-052) | `files.py`, `scripts.py` |
| Only a Spec Kit skill's text is ever given to the model as something to follow (FR-052) | The prompt builder takes it from `speckit.py` and from nowhere else |
| Every checklist item checked before the Plan pull request (FR-037) | `open_pull_request` refuses otherwise, unless the checklist step was skipped |
| A step is announced, limited and reported; only a finished step's work is pushed (FR-060 to FR-064a) | The step runner |
| Controls cannot be skipped (FR-047) | The checks above take no skip |
| Abandoning needs a confirmation and deletes only the phase's branch (FR-065 to FR-067) | `request_abandon`, `resolve_abandon` |
| No constitution, no implementation (FR-070, FR-071) | Writes are confined to the spec directory; no stage for either |

What code cannot keep is in the skill's text and is judged by using it: that the
conversation is conversational, that SiDD proposes no scope or acceptance criteria, that a
proposal comes with alternatives, and that a checklist item is checked only on the user's
word.

## How it is checked

1. **Unit tests**, gating the pull request.
2. **A rehearsal before merge** (SC-006): `scripts/invoke.py` against the branch's agent, on
   a repository made for the purpose, to an open Plan pull request.
3. **The acceptance test after merge** (SC-001 to SC-005): the owner, in Slack, on a real
   repository, in two or more conversations, to a merged Plan pull request.

Set out in [quickstart.md](quickstart.md).

## What the owner does by hand

- Adds `issues: write` to SiDD's GitHub App on GitHub and accepts it for the organisation.
- Makes the rehearsal repository, with Spec Kit set up and the App installed.
- Approves deployments, as today.
- Merges every pull request.

## Decisions the owner made in planning

Three, each set out with its alternatives in [research.md](research.md) and recorded in
the spec's Clarifications.

| # | Decision | Chosen |
|---|---|---|
| R2 | How a working copy lasts | Disposable: clone again when missing, push after every change, raise the session's lifetime |
| R5 | Which Spec Kit layouts are supported | Every layout Spec Kit installs, found from its own record of what it installed. Shell scripts only. |
| R9 | The facilitator's notes in an SDD session | Off for this skill, with the hint limit |

## Risks

| Risk | What is done about it |
|---|---|
| The configured model does not follow a Spec Kit skill well enough | The rehearsal is where this is found. Each step's output is on a branch and reviewed. |
| A step takes over 15 minutes on a large repository | It is stopped and reported; the user may run it again. Recorded on the Implement follow-up as a reason for another agent. |
| A script in a repository does something unwanted | It runs with no credential, for 120 seconds at most, and what it changes outside the spec directory is not committed. The owner accepted the remaining risk. |
| The machine is lost between a step ending and its report | The work is already pushed. SiDD reads where the feature stands and says the report was lost. |
| Slack reaches only `main` | The rehearsal uses the invoke script. Step notices are tested with the Slack service on `main` in the acceptance run. |
| The feature is large for one pull request | Tasks are ordered so the engine changes, the workspace and the skill can each be reviewed as a commit. |

## Complexity Tracking

No violations. Nothing to justify.

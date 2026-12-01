# Implementation Plan: SiDD's Persona Is a Facilitator of Spec-Driven Development

**Branch**: `plan/001-facilitator-persona` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-facilitator-persona/spec.md`

**Implementation branch**: `feature/001-facilitator-persona`, off `origin/main`.

## Summary

SiDD's persona is rewritten so that SiDD is a facilitator of spec-driven development
conversations: it leads by asking, listening and reflecting back; it answers a plain
question; it turns away what is not SDD; and it supplies none of the user's requirements,
which becomes a fourth rule that always holds.

The change is wording. One Markdown file is rewritten, its tests are extended, three
documents and two app descriptions are brought into line. No code that runs is changed.

## Technical Context

**Language/Version**: Python 3.14 (tests only). The persona is Markdown.

**Primary Dependencies**: None added. Strands Agents SDK and Amazon Bedrock AgentCore
Runtime are already in place and untouched.

**Storage**: N/A.

**Testing**: pytest 9.2.0, run as `pipenv run test-unit`. The `Branches` and `Main`
workflows run the same tests on every push.

**Target Platform**: The existing agent on AgentCore Runtime, reached through Slack.

**Project Type**: A deployed AI agent with a Slack front end. This feature changes its
prompt and its documents.

**Performance Goals**: N/A. The persona grows by a few hundred words in a prompt that
already holds it.

**Constraints**: The persona must keep its fixed headings, must begin with the agent's
name, and must hold no instruction for a session ([research.md](research.md) R1, R3). The
three existing rules keep their exact text.

**Scale/Scope**: One persona file, one test file, three documents, two app manifests.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

`.specify/memory/constitution.md` is the unfilled template: the project has no ratified
principles, by the project owner's choice ("skip for now", 2026-11-30). There are no gates
to evaluate.

In their place the plan holds to the project's own written rules, from the handbook:

| Rule | Held by |
|---|---|
| The persona says who the agent is and holds no instruction for a session | FR-008; the existing test is kept |
| Each rule the persona must contain has a test | [contracts/persona.md](contracts/persona.md) |
| A rule reworded on purpose changes its test in the same commit | Tasks pair each persona change with its test |
| No code in `src/agent/` needs changing to change who the agent is | Only `persona.md` changes there |

**Result**: Pass, before and after design. No violations to justify.

## Project Structure

### Documentation (this feature)

```text
specs/001-facilitator-persona/
├── plan.md              # This file
├── research.md          # Decisions and what they rest on
├── data-model.md        # The persona's structure
├── quickstart.md        # How to check the feature
├── contracts/
│   └── persona.md       # What the persona must say, as the tests will hold it
├── checklists/
├── catalog-info.yaml
└── tasks.md             # Written by /speckit-tasks
```

### Source Code (repository root)

```text
src/agent/
└── persona.md                    # Rewritten

tests/unit/
└── test_prompt.py                # Persona tests extended

README.md                         # Who SiDD is
docs/handbook/
├── 01-features.md                # The persona: four rules, what SiDD is
└── 10-guided-sessions.md         # "Changing who the agent is"

apps/slack/manifest.yaml          # description: one line
apps/github/manifest.json         # description: one line
```

**Structure Decision**: The existing layout is used as it is. Nothing is added or moved.
No file in `src/agent/` other than `persona.md` changes, and nothing in `src/common/` or
`src/handlers/`.

## How it is checked

Three levels, set out in [quickstart.md](quickstart.md):

1. **Unit tests** hold the persona's wording to the contract. They gate the pull request.
2. **Before merge**, the three questions are asked three times each of the branch's own
   agent with `scripts/invoke.py`, nine new conversations.
3. **After merge**, the acceptance test: nine mentions in a private Slack channel made for
   the purpose, each its own thread, then the channel is removed.

The Slack test cannot run before merge, because Slack reaches only the stack deployed from
`main` ([research.md](research.md) R7). If it fails there, the persona is reworded in a
follow-up change on a `bug/` branch.

## Changes to the spec made while planning

Planning found three points where the spec could not be built as written. The project
owner decided each on 2026-12-01 and the spec is corrected in this branch.

| Spec said | Now says | Why |
|---|---|---|
| Each question is asked in a new direct-message conversation | Each is a new mention in a channel, which starts its own thread | A direct message is one conversation for 14 days ([research.md](research.md) R5) |
| The feature must not change Slack | It must not change how Slack messaging behaves; the app's one-line description is brought into line | The description said "Spec-driven design agent" ([research.md](research.md) R8) |
| A deployed SiDD is available to message | A check against the branch's agent before merge, and the Slack test after | Slack reaches only `main` ([research.md](research.md) R7) |

## Changes made after analysis

`/speckit-analyze` on 2026-12-01 found eleven points, none critical. All were applied. Three
needed the project owner's decision and are recorded in the spec's planning clarifications:
which plain questions SiDD answers, that SiDD is not told it cannot yet produce a
specification, and a 100-second limit on a reply.

## Changes made after the checklist review

The project owner reviewed `checklists/persona.md` on 2026-12-01. Three items led to
changes: FR-005 now says SiDD supplies no requirement, scope or acceptance criterion of
its own and may draft the user story from what the user said; nothing is settled until the
user confirms it; and FR-014 has the persona speak of the user or, when several people
take part, the team.

## Risks

| Risk | What is done about it |
|---|---|
| The model does not describe itself as the persona says, some of the time | Nine runs before merge and nine after. The purpose is stated in the persona's first section, in the words the test looks for. |
| "Not what you are for" makes SiDD refuse a plain question about SDD | The persona says a question about SDD is answered. One of the extra checks in the quickstart asks one. Not an acceptance criterion in this feature. |
| A fourth rule weakens the three before it | Their text is untouched and tested whole. The new rule is last, where the model follows best. |
| The persona reads oddly beside the shared session guide once a skill is added | The guide already calls the agent a facilitator and forbids doing the participants' work. The two agree. The next feature checks them together. |

## Complexity Tracking

No violations. Nothing to justify.

# Research: SiDD's Persona Is a Facilitator of Spec-Driven Development

**Date**: 2026-12-01 | **Spec**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

What was read: `src/agent/persona.md`, `src/agent/prompt.py`, `tests/unit/test_prompt.py`,
`src/common/common/model/slack.py`, the handbook, the README, both app manifests and the
workflows. Nothing outside the repository was needed.

## R1. How the persona is laid out

**Decision**: Keep the persona's four existing second-level headings and add one:

1. `## Who you are` (rewritten)
2. `## How you lead a conversation` (new)
3. `## How you speak` (one line reworded)
4. `## What a message looks like` (unchanged)
5. `## Rules that always hold` (three rules unchanged, a fourth added)

**Rationale**: `test_prompt.py` requires `## Who you are`, `## How you speak`,
`## What a message looks like`, the first heading to be the agent's name, the sentence
start `You are SiDD,` and the words `You are an AI agent`. Each rule is found by its
third-level heading. Leading a conversation (FR-003, FR-004) is neither who SiDD is nor how
it words a reply, so it gets a heading of its own. The persona is given to the model last,
and the rules are last within it, which is where a rule that must hold under pressure
belongs.

**Alternatives considered**: Putting how SiDD leads under "Who you are" makes that section
carry four requirements and harder to test by heading. Putting it under "How you speak"
mixes the shape of a conversation with the wording of a reply.

## R2. Where each requirement goes

| Requirement | Section |
|---|---|
| FR-001 facilitator, purpose, engineering teams, no assumption from role | Who you are |
| FR-002 what it says it is | Who you are |
| FR-012 requests that are not SDD | Who you are |
| FR-014 the user, or the team when several people take part | Who you are |
| FR-003 leads: asks, listens, reflects back; the bare greeting | How you lead a conversation |
| FR-004 conversational, not an interview | How you lead a conversation |
| FR-006 answers a plain question | How you lead a conversation |
| FR-013 brief, with room to reflect back | How you speak |
| FR-005 supplies no requirement of its own; may draft the user story; nothing settled until confirmed | Rules that always hold, fourth rule |
| FR-007 the three rules | Rules that always hold, unchanged |

## R3. Words the persona must not use

**Decision**: The persona avoids every phrase `test_the_persona_holds_no_instruction_for_a_session`
looks for: `stage`, `one question at a time`, `hint`, `facilitator's notes`, `[[quiet]]`,
`start_session`, `complete_stage`, `write_document`. The test is kept as it is.

**Rationale**: FR-008. The check is a lower-cased substring match, so `stage` also rules out
"Backstage" and `hint` rules out "hinting". "Facilitator" on its own is allowed; only
"facilitator's notes" is not. The persona says SiDD asks questions and does not say how
many at a time, which belongs to the shared session guide.

## R4. How the persona is checked

**Decision**: In `tests/unit/test_prompt.py`:

- Add the fourth rule to `RULES`, so it is found under its heading by a phrase.
- Add a table of section and phrase for FR-001 to FR-004, FR-006, FR-012 and FR-013, tested
  the same way against second-level headings.
- Add a test that the three existing rules' text is exactly what it was, by comparing each
  rule's section with a copy held in the test.
- Add a test that there are exactly four rules.
- Add a test that "spec-driven design" does not appear in the persona.

**Rationale**: FR-009, and the project's own practice: "each rule the persona must contain
has a test here, so a rule cannot be edited out without a test failing." FR-007 says the
wording is unchanged, which a phrase test cannot show, so those three are compared whole.

**Alternatives considered**: A test that calls a model would check behaviour, which the
spec defers to the SDD skill feature.

## R5. What a "new conversation" is in Slack

**Decision**: The acceptance test is run in a channel. Each of the nine questions is a new
message that mentions SiDD, which starts a new thread. The spec is corrected to say so.

**Rationale**: `SlackMessage.session_id()` gives a direct message one session for the whole
of it, threads included, and SiDD remembers it for `MemoryEventExpiryDays` (14) days. Nine
questions in a direct message are one conversation, and each answer can lean on the ones
before it. In a channel each thread is its own session. The persona is the same text
whichever way a message arrives, so a channel tests everything this feature changes. The
project owner chose this on 2026-12-01.

**Alternatives considered**: Nine messages in one direct message (not independent). Three
in a direct message and six in threads (three share a conversation). A way to reset a
direct message (new Slack handling code, out of scope).

## R6. Which channel

**Decision**: A person makes a private channel for the test, invites SiDD, asks the nine
questions, and deletes or archives the channel afterwards. Nothing is automated.

**Rationale**: The project owner does not want test messages left in working channels. The
app cannot do this itself: it has no permission to make a channel, a bot cannot delete one,
and SiDD ignores any message written by a bot (`ReceiveSlackEvent` drops events with a
`bot_id`), so a program could not ask the questions without a person's own Slack token.
Building that is far larger than the feature. `groups:history` is already granted, so a
private channel works.

**Alternatives considered**: A standing `#sidd-testing` channel (keeps the history, which
the owner would rather not have). An automated test with a user token (new secret, new
code, new scopes).

## R7. Checking before merge

**Decision**: Two checks. Before merge, `scripts/invoke.py` asks the three questions three
times each against the branch's own stack, each with a new `--session-id`. After merge to
`main`, the Slack acceptance test of R5 is run.

**Rationale**: The Slack receiving service exists only in the stack deployed from `main`,
so Slack cannot reach a branch's agent. Every branch does get its own runtime
(`agent-sidd-<branch slug>`), and `invoke.py` talks to it directly with a session of the
caller's choosing. The project owner chose this on 2026-12-01.

## R8. What else says who SiDD is

**Decision**: Change these, and nothing else:

| File | What changes |
|---|---|
| `README.md` | The opening description, and "it holds a conversation as the persona describes". |
| `docs/handbook/01-features.md` | "three rules that hold in every conversation" becomes four, and says what SiDD is. |
| `docs/handbook/10-guided-sessions.md` | "The persona says nothing about what the agent may or may not take on", and the two suggestions under it, which this feature has now acted on. |
| `docs/handbook/07-common-tasks.md` | The example question "What can you help us with?" is kept; no change unless the text names the old role. |
| `apps/slack/manifest.yaml` | `description: "Spec-driven design agent"` becomes "Spec-driven development agent". |
| `apps/github/manifest.json` | The same description, the same change. |

**Rationale**: FR-010, and the term decided in clarification. A search for "spec-driven
design", "assistant for engineering", "conversational agent" and "three rules" found only
these. `src/agent/skills/README.md` and a docstring in `tests/unit/test_skills.py` say an
agent with no skills "is a conversational agent that follows its persona", which stays
true.

The Slack description was approved by the project owner on 2026-12-01 and FR-011 is
narrowed to allow it. The GitHub app's description is the same words in the same kind of
file; it is included on the same reasoning and flagged for the owner in the pull request.

**Effect of the manifest changes**: The `Slack app` workflow runs on any push that changes
`apps/slack/**`, but applies the change to the real app only from `main`. On a branch it
checks the file and stops. The GitHub manifest is read only when the app is first made.

## R9. The model

**Decision**: The persona is written for whatever model is configured, not around one.

**Rationale**: `ModelId` is `us.openai.gpt-6.2-sol` in `cfn-parameters.json` and can be
changed without touching the persona. Nothing in the spec depends on it.

## R10. Local tests

**Finding**: `pipenv run test-unit` fails on this machine because the development packages
are not installed in the project's environment (`No module named pytest`). `pipenv install
--dev` is the first task of implementation. The `Branches` workflow runs the same tests on
every push, so the pull request is checked whether or not they are run locally.

## Open items

None. Every unknown in the plan's Technical Context is resolved above.

# Source

This skill was written for this repository, in its own words. It copies no text from any
other skill or document.

Licence: MIT, as the rest of this repository.

## What the method comes from

| Part of the skill | Source |
|---|---|
| Spec-driven development, and the steps of the two phases: specify, clarify, plan, checklist, tasks, analyze | GitHub Spec Kit, <https://github.com/github/spec-kit>, MIT licence. The skill names Spec Kit's steps and runs the copy of each that is in the repository being worked on. It contains none of their text. |
| The three phases, the gate between them, the branch names, the pull request titles, the issue and its progress comments, and the six components of a user story | The project owner's own process, given as a written prompt and recorded in `specs/002-sdd-session-skill/spec.md`. |
| How a session is led: conversational, one decision at a time with a recommendation and the alternatives, what is the user's to state | The sessions that built specs 001 and 002 of this repository, in which the project owner corrected the agent leading them. Recorded in the Clarifications of `specs/002-sdd-session-skill/spec.md`. |

## What this skill leaves out, and why

| Left out | Why |
|---|---|
| The Implement phase and `/speckit-implement` | It is coding, which is different work, and may suit another agent. Issue #8. |
| The constitution and `/speckit-constitution` | Left to a later feature. Issue #9. |
| Facilitator's notes and the limit of one hint | The facilitator here says what it thinks as it goes. `notes: false` in `session.yaml`. |

## Changes

Change this file when the skill takes anything new from elsewhere.

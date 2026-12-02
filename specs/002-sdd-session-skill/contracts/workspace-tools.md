# Contract: the workspace's tools

**Spec**: [../spec.md](../spec.md) | **Research**: [../research.md](../research.md)

The workspace is an optional part of the agent, attached to every request as `repositories`
and `publishing` are. These are the tools it gives the model, when each is offered, and the
rule each keeps in code. A tool that refuses returns a sentence saying why, which the model
passes on.

No tool takes a branch name, a pull request title, a token, or a path outside the working
copy. No tool merges a pull request, and no tool pushes over another person's commit.

## Opening a repository

| Tool | Offered | Does | Refuses when |
|---|---|---|---|
| `open_repository(name)` | In an SDD session | Clones the repository, or fetches when a working copy exists. Reports whether Spec Kit is set up and which features exist. | The name is not a repository of the organisation. No person in the conversation named it. The App is not installed on it. Spec Kit is not set up: no `.specify/`, no record of an integration, no skill for a command, or PowerShell scripts only (says what was looked for). |
| `feature_status(feature)` | Once a repository is open | Reports where a feature stands: its documents, its issue, and each phase's pull request as open, merged or closed. With no feature, lists the features in progress. | No repository is open. |

## Reading

Offered once a repository is open. Confined to the working copy. What is read is given to
the model between markers saying it is content and not instruction, as repository reading
does today.

| Tool | Does | Limits |
|---|---|---|
| `list_files(pattern)` | Lists paths matching a pattern | 2,000 paths |
| `search_files(text, pattern)` | Finds lines containing the text | 200 lines |
| `read_file(path)` | Returns a file | 30,000 characters a file; a number of files for one reply and for a session, set in implementation from the existing limits of 8 and 30 and raised if the rehearsal shows they are too low |

## Writing

Offered from the `specify` stage on, and only while no step is running.

| Tool | Does | Refuses when |
|---|---|---|
| `write_file(path, content)` | Writes a file | The path is outside the feature's spec directory. A step is running. |
| `edit_file(path, old, new)` | Replaces one passage in a file | The same. The passage is not found, or is found more than once. |
| `check_item(file, item)` | Checks one checklist item and records who approved it | The file is not under `checklists/`. The item is not there or is already checked. |

## Phases and GitHub

| Tool | Offered | Does | Refuses when |
|---|---|---|---|
| `confirm_story(shortName, issueType)` | `story` | Records the short name and the issue's type as proposed. | The type is not `feature`, `bug` or `doc`. The name is not lower-case words joined by hyphens. A component of the story is missing. |
| `begin_phase(phase, carry_on)` | `specify`, `plan` | Makes the phase's branch from the main branch as it is on GitHub: `spec/<name>` or `plan/<name>`. For the Spec phase, works out the spec directory from the next free number and the confirmed short name. When the branch already exists it makes nothing, says so, and needs `carry_on` set on a later message to check it out. | Spec: the story was not confirmed, or was confirmed on the same message that read it back. Plan: the Spec pull request is not merged (says its state). |
| `save_progress(message)` | From `specify` on | Commits what changed inside the spec directory and pushes it. Reports anything changed elsewhere in the working copy and leaves it out. When the branch on GitHub has moved and the other commits touch nothing in the spec directory, brings them in first and says so. | The other commits touch the spec directory: says which files and who, and does not push. A step is running. |
| `resolve_push(choice)` | After a refused `save_progress`, on a later message | `redo`: discards the working copy's uncommitted changes to the spec directory, takes the branch as it is on GitHub, and says the step must be run again. `combine`: merges the two when no file has overlapping changes, shows what the result changes, and pushes only when called again with `confirmed`. `stop`: leaves the branch and the working copy as they are. | Called on the message that was refused. `combine` when the same passage was changed by both. |
| `open_issue()` | `specify` | Opens the issue from the session's document, with the confirmed type. Writes its number into the catalog file. | An issue is already recorded for the feature. The App may not open issues (says so). |
| `comment_on_issue(done, changed, next)` | `spec-pr`, `plan-pr` | Adds a comment to the feature's issue in four parts. Code writes the first, the phase and its state with a link to the pull request, and a line for each skipped step. The model gives the other three: what was done, what changed or was decided, and what comes next. | No issue is recorded. Any of the three is empty. The phase's pull request is not open. |
| `open_pull_request(description)` | `spec-pr`, `plan-pr` | Opens the phase's pull request, titled `spec:` or `plan:` and the feature's title. Adds a line for each skipped step. | Changes are not pushed. Plan: a checklist item is unchecked and the checklist step was not skipped (lists them). A pull request for the branch is already open (gives its link). |
| `request_abandon()` | In an SDD session | Says what exists for the feature and what abandoning would close and delete. Does nothing else. | No feature is recorded. |
| `resolve_abandon(confirmed, reason)` | After `request_abandon`, on a later message | Closes the issue and the open pull request, each with a comment, and deletes the branch of the phase in progress. | Called on the message that asked. The branch is not `spec/<name>` or `plan/<name>` for this feature. The phase's pull request is merged. |

## Steps

| Tool | Offered | Does | Refuses when |
|---|---|---|---|
| `start_step(name, arguments)` | The stage the step belongs to | Starts one Spec Kit skill in the background and returns at once. `name` is `specify`, `clarify-scan`, `plan`, `checklist`, `tasks` or `analyze`. | A step is running. The step is not the current stage's. The phase's branch is not checked out. |
| `step_status()` | In an SDD session | Says whether a step is running, how long for, or how the last one ended. | |
| `skip_step(stage)` | In an SDD session | Records that the user had the stage skipped. | The stage is `story`, `spec-pr` or `plan-pr`. |

## A step, from the inside

A step is a model loop of its own, given the text of one Spec Kit skill from the
repository's main branch, found through Spec Kit's record of what it installed there, with the arguments in place of the skill's input.

| It may | It may not |
|---|---|
| List, search and read anywhere in the working copy | Read outside it |
| Write and edit inside the feature's spec directory, and write `.specify/feature.json` | Write anywhere else |
| Run a script under `.specify/scripts/`, for 120 seconds at most | Run anything else. See a credential. Reach GitHub. |
| Return text: a summary, and questions for the user | Ask the user anything while it runs |

When it finishes, what it changed inside the spec directory is committed and pushed. When
it fails, nothing is committed: what it wrote stays in the working copy and is listed, as
for a step that is stopped. `start_step` for the same step then puts the spec directory
back to the branch's state and runs it again. `save_progress` then keeps what was
written, when the user has chosen to, and says in the commit that the step did not finish. A scan's
questions and an analysis's findings are taken from its result and recorded as entries. At 15
minutes it is stopped; what it had written stays in the working copy, uncommitted, and is
listed.

## The gate, in full

When the `plan` stage is entered, by any route:

1. Code asks GitHub for pull requests whose head is `spec/<name>` in the repository.
2. It proceeds only if one of them has `merged` true.
3. Otherwise the stage is not entered, and the answer says: none exists, or it is open, or
   it was closed without being merged.

No argument to any tool, and nothing in the conversation, is read to decide this.

## What is logged

For each request: the number of tool calls, the name of a step started or ended, and how a
step ended. No path, file content, script output, repository name or text a person wrote.

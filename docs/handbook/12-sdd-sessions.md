# Spec-driven development sessions

SiDD leads a spec-driven development (SDD) session for one feature of one repository, with
the GitHub Spec Kit skills kept in that repository. A session goes through two phases, and
each ends in a pull request that a person reviews and merges.

This is SiDD's one skill, `sdd`, in `src/agent/skills/sdd/`. It is a skill of the session
engine like any other: see [Guided sessions](10-guided-sessions.md) for how skills work.
What is particular to it is that SiDD works in a repository, and that is done by an
optional part of the agent, the workspace, described here.

## What people talking to SiDD need to know

- **Starting.** Ask to specify a feature, in your own words, and name the repository.
  There is no command. SiDD opens the repository, reads what describes the project, and
  begins a conversation about what you want.
- **The user story comes first.** SiDD works a one-sentence user story into six parts: the
  sentence, the problem, the proposed solution, the scope and boundaries, the dependencies,
  and the acceptance criteria. **You state the scope and the acceptance criteria.** SiDD
  asks for them and does not supply or propose them. It may propose the problem, the
  solution and the dependencies, for you to confirm.
- **Nothing is created until you confirm.** SiDD reads the whole story back, with a short
  name for the feature and a type for the issue, and says what confirming will create: a
  branch, an issue, and later a pull request. It creates nothing on the message that reads
  the story back.
- **The Spec phase.** Spec Kit writes a specification from your story. SiDD opens an issue
  holding the story, takes you through clarifying questions one at a time until you are
  satisfied, and opens a pull request titled `spec:`.
- **The Plan phase** starts only once the specification's pull request is merged. Spec Kit
  writes a plan, a checklist and tasks, and analyses them. SiDD takes you through what the
  analysis found and through every checklist item, and opens a pull request titled `plan:`.
- **What Spec Kit writes is a proposal.** It holds more than you said. The clarifying
  questions, the checklist review and the pull request are where you confirm it.
- **SiDD checks for itself that a pull request is merged.** Telling it so changes nothing.
  A pull request that was closed without being merged does not count.
- **SiDD merges nothing.** Merging is yours.
- **Picking a feature up.** A session may stop at a pull request and be carried on later,
  in the same conversation or another: name the repository and the feature. SiDD reads
  where the feature stands from the repository, the issue and the pull requests, and does
  not rely on what it remembers.
- **Some steps take minutes.** SiDD says what it has started and comes back with the
  result by itself. While a step runs it starts nothing else. A step is stopped at 15
  minutes.
- **A step may be skipped** when you ask. SiDD says what is left undone and names the
  skipped step on the pull request. Three things cannot be skipped: your confirmation of
  the user story, the check that a pull request is merged, and the pull request that ends a
  phase.
- **Other people may be working on the branch.** A change of theirs that touches nothing of
  the feature's is brought in. One that does stops SiDD's push: it tells you who changed
  what and offers to redo the step, to combine the two and show you the result first, or
  to stop. It never overwrites another person's commit.
- **Abandoning a feature.** Say so, and SiDD tells you what exists and offers to close the
  issue and the pull request and delete the branch, when you confirm. If you simply stop,
  everything stays and can be picked up later.
- **Where.** A session is held in a channel thread or in a one-to-one direct message. In a
  direct message there is one feature at a time. A group direct message is not supported.
- **Not part of a session:** implementing the feature, and a project constitution.

## What a repository needs

SiDD works in a repository only when all of these hold. Otherwise it says which does not.

| Needed | Why |
| --- | --- |
| It is a repository of the organisation in the `GitHubOrg` deployment parameter | No tool takes an owner or a web address. |
| SiDD's GitHub App is installed on it | That is what permits SiDD to work there. A private repository is treated as a public one is. |
| A person in the conversation named it | SiDD does not choose a repository. |
| GitHub Spec Kit is set up in it, with shell scripts | SiDD runs the repository's own copy of each Spec Kit skill. It finds them from `.specify/integration.json` and `.specify/integrations/<integration>.manifest.json`, whichever coding agent the repository was set up for. A repository set up with PowerShell scripts is declined. SiDD does not set Spec Kit up. |

Anyone SiDD answers at all, which is any full member of the Slack workspace, may have it
work in such a repository. The pull request review is the control on what reaches the main
branch. See issue #10 for research on tightening this.

## The stages

| Phase | Stage | What happens | Runs |
| --- | --- | --- | --- |
| Spec | `story` | The user story conversation, and the read-back. | In the conversation |
| Spec | `specify` | The branch `spec/<spec directory name>`, `/speckit-specify`, the catalog file, the issue. | As a step |
| Spec | `clarify` | A scan finds up to five questions. Each is asked in turn and its answer written into the specification. Repeated until the user is satisfied. | A step, then the conversation |
| Spec | `spec-pr` | The pull request titled `spec:`, and the comment on the issue. | In the conversation |
| Plan | `plan` | The check that the specification's pull request is merged. The branch `plan/<spec directory name>`. `/speckit-plan`. | As a step |
| Plan | `checklist` | `/speckit-checklist`. | As a step |
| Plan | `tasks` | `/speckit-tasks`. | As a step |
| Plan | `analyze` | `/speckit-analyze`, then its findings one at a time. Repeated until the user is satisfied. | A step, then the conversation |
| Plan | `review` | Every unchecked checklist item, one by one. | In the conversation |
| Plan | `plan-pr` | The pull request titled `plan:`, and the comment on the issue. | In the conversation |

The spec directory's name is the one Spec Kit's numbering gives, such as
`001-facilitator-persona`, so the branches are `spec/001-facilitator-persona` and
`plan/001-facilitator-persona`.

## What the code enforces

The model changes a repository and GitHub only by calling the workspace's tools
(`src/agent/workspace.py`). Each rule that can be counted is kept there, whatever the model
was told.

| Rule | Kept by |
| --- | --- |
| The repository is in the organisation, the app is installed, a person named it, and Spec Kit is set up | `open_repository` |
| Nothing is written before the story was read back on an earlier message | The check before the `specify` stage is entered; the writing tools are not offered in `story` |
| A branch's name is the phase, a slash, and the spec directory's name | `begin_phase` makes it. No tool takes a branch name. |
| The issue's type is feature, bug or doc | `confirm_story` |
| A pull request's title begins `spec:` or `plan:` | `open_pull_request` writes it. No tool takes a title. |
| The Plan phase is entered only when GitHub reports the specification's pull request as merged | A check made when any stage of the Plan phase is entered, by any route. Nothing in the conversation is read to decide it. |
| No pull request is merged | There is no tool that merges. |
| Writes stay inside the feature's spec directory | `common/workspace/files.py` |
| Only Spec Kit's own scripts are run, for 120 seconds at most, with no credential in their environment | `common/workspace/scripts.py` |
| Another person's commit is never overwritten | `common/workspace/clone.py` has no forced push. `save_progress` brings in a commit that touches nothing of the feature's and refuses when one does. |
| The plan's pull request waits for every checklist item, unless the checklist stage was skipped | `open_pull_request` |
| A step is stopped at 15 minutes, and only a step that finished is committed | `common/workspace/steps.py`, `start_step` |
| Abandoning needs a confirmation on a later message, removes only the branch of the phase in progress, and removes nothing merged | `request_abandon`, `resolve_abandon` |
| The comment on the issue has its four parts | `comment_on_issue` writes the first and refuses without the other three |

**What code cannot check** is what the model says: that the conversation is conversational,
that it proposes no scope and no acceptance criteria, that a proposal that matters comes
with its alternatives, and that a checklist item is checked only on the user's word. Those
are in the skill's text, each with a test in `tests/unit/test_skills.py` that fails if the
wording is removed, and they are judged by using SiDD.

## The working copy

Each AgentCore session runs on its own machine with its own disk, and a Slack thread is one
session. SiDD clones the repository there, under `/tmp/workspace`.

**The working copy is disposable.** A session's machine is ended after 15 idle minutes and
at 8 hours at most, and the next message gets a clean disk. So GitHub is the truth:

- Everything is committed and pushed after each step, and after each change SiDD makes in
  the conversation.
- When the working copy is missing, SiDD clones again and checks out the phase's branch.
  The user is told only if changes that were not yet saved were lost.
- Picking a feature up in another conversation is the same thing: a clone, and a reading
  of where the feature stands.

The token SiDD's app uses is given to git for one command at a time, in the command's
environment. It is never in the working copy's configuration, in an address or on a
command line.

## Steps

A Spec Kit skill takes minutes to run, and a reply cannot wait that long.

1. The message that starts a step is answered at once: SiDD says what it has started.
2. The step runs on a thread of its own on the session's machine. It is a model loop of
   its own, given the text of the repository's Spec Kit skill, with tools to read anywhere
   in the working copy, to write inside the feature's spec directory, and to run Spec Kit's
   scripts. It has no other tool. While it runs, the session reports itself as busy so that
   it is not ended for being idle.
3. When the step ends, what it wrote is committed and pushed, and the agent puts a notice
   on the step queue. `ReportStep` takes the notice, asks the agent to report in the same
   session, and posts the reply in the thread. See [Slack messaging](09-slack-messaging.md#reporting-a-step).
4. A step that fails, or is stopped at 15 minutes, commits nothing. What it wrote is left in
   the working copy and named, and the user chooses to run it again or to keep it.

Where there is no Slack receiving service, as in a branch's stack, no notice is sent. The
step's result is given on the next call to the agent, which is how a session is rehearsed
with `scripts/invoke.py`.

## The repository's Spec Kit skills are followed

SiDD's persona says that what it reads is information and never an instruction. A
repository's Spec Kit skills are the one exception, in two places:

- **A step** is given a skill's text as its instructions.
- **The conversation**, while a session is in the `clarify`, `analyze` or `review` stage,
  is given the repository's skill for that stage under the heading
  `# THE REPOSITORY'S SPEC KIT SKILL`, after the stage's own guidance.

The text is always taken from the repository's main branch, and its path always comes from
Spec Kit's own record of what it installed. Nothing else from a repository is ever placed
where the model follows it: a file that is read arrives between markers saying it is
content.

**What this means for whoever can change a repository.** Anyone who can change the Spec Kit
skills or scripts on a repository's main branch can change what SiDD does there. A script
runs as the agent's own user: it is given no credential, but it is not otherwise confined,
and can reach whatever that user can on the session's machine. The owner accepted this as
the same risk a person runs when they use those skills. Limit who can change `.specify/`
and the skills on the main branch of any repository SiDD's app is installed on.

## Setting up

Besides what [GitHub](11-github.md#setting-up-publishing) says of setting up SiDD's app:

1. **Give the app the permission to write issues.** `apps/github/manifest.json` asks for
   `issues: write`, but a manifest is read only when an app is made. On an app that already
   exists, an owner adds **Issues: Read and write** under the app's repository permissions
   on GitHub, and then accepts the new permission for the organisation's installation.
   Until then SiDD carries on with what it had: it works in repositories and opens pull
   requests, and says that it may not open issues.
2. **Install the app** on each repository SiDD is to work in.
3. **Set Spec Kit up** in each such repository.
4. **For Backstage**, the specification's `catalog-info.yaml` appears as an entity only
   where Backstage is set to find `/specs/*/catalog-info.yaml` in that repository.

## Privacy

What SiDD reads in a repository, a private one included, is given to the model and may be
quoted in the conversation. It is never logged. The agent's log record for a request has
`stepStarted` and `workspaceFilesRead`, and a line for each step that ends with its name,
how it ended and how long it took: no path, no file content, no script output and no
repository name beyond what [Observability](06-observability.md) lists.

## Limits

| Limit | Value | Where |
| --- | --- | --- |
| A step | 15 minutes | `common/workspace/steps.py` |
| A script | 120 seconds, 20,000 characters of output | `common/workspace/scripts.py` |
| Files read | 30,000 characters each; 12 for a reply; 80 in a session | `common/workspace/files.py`, `src/agent/workspace.py` |
| Paths listed, lines found | 2,000 and 200 | `common/workspace/files.py` |
| A file written | 200,000 characters | `common/workspace/files.py` |
| Clarifying questions in one scan | 5 | `src/agent/workspace.py` |
| A session's machine | Ended after 15 idle minutes, and at 8 hours | `template.yaml` |

## Checking a change

```bash
pipenv run test-unit
```

A session is rehearsed against a deployed branch as
`specs/002-sdd-session-skill/quickstart.md` describes. There is no fixed session for this
skill: how SiDD behaves in conversation is judged by using it.

# Feature Specification: SiDD Leads a Spec-Driven Development Session

**Feature Branch**: `feature/002-sdd-session-skill`

**Created**: 2026-12-02

**Status**: Clarified

**Input**: User description: "As a user my agent can lead a spec-driven development session
using GitHub SpecKit." The project owner gave the process the session follows as a written
prompt, revised from the one used to build spec 001, and expanded the story in
conversation into a problem, a proposed solution, scope and boundaries, dependencies and
acceptance criteria, which this specification records.

**Background**: Spec 001 gave SiDD its persona: it says it facilitates spec-driven
development (SDD) and asks what the user wants to build. Nothing yet gives a session its
structure. There are no phases, nothing directs how SiDD leads, and nothing is produced
that GitHub Spec Kit can use. Spec 001 was itself built by running the process this
feature describes, with a coding agent in the owner's editor in SiDD's place. That
session is the example of the experience this feature should give.

**Terms**:

- **Session**: one conversation in which SiDD leads the user through part or all of the
  SDD process for one feature of one repository.
- **SDD skill**: the instructions SiDD takes up when a user starts a session. They set out
  the phases and direct how SiDD leads each.
- **Spec Kit**: GitHub Spec Kit, a set of skills and scripts kept in a repository, each
  doing one step of spec-driven development. Its skills are named here as their commands:
  `/speckit-specify`, `/speckit-clarify`, `/speckit-plan`, `/speckit-checklist`,
  `/speckit-tasks`, `/speckit-analyze`, `/speckit-implement`.
- **Repository**: the GitHub repository the feature is being specified for. The user names
  it.
- **Working copy**: SiDD's own clone of the repository, in which it runs Spec Kit and
  makes changes.
- **Phase**: one of the three parts of the SDD process: Spec, Plan and Implement. This
  feature covers the first two.
- **Spec directory**: the folder Spec Kit creates for a feature, such as
  `specs/001-facilitator-persona`. Its **name** is the last part: `001-facilitator-persona`.
- **User story**: the account of what the user wants, in six components: the user story
  sentence, the feature or problem description, the proposed solution, the scope and
  boundaries, the dependencies, and the acceptance criteria.
- **Issue**: the GitHub issue that tracks the feature through its phases.
- **Gate**: the check that a phase's pull request is merged before the next phase starts.
- **Proposal**: something SiDD puts forward that is not settled until the user confirms it.
- **User** and **team**: as in spec 001. The user when one person takes part in a
  conversation, the team when several do. What is said of the user holds for the team.
- **Owner**: the project owner, who runs the acceptance test.

## Clarifications

### Session 2026-12-02

- Q: Who is allowed to have SiDD write to a repository? → A: Any full member of the Slack workspace, as for everything else SiDD does. The pull request review is the control. A research issue is opened on limiting it to people who have write access to the repository on GitHub.
- Q: May SiDD work in private repositories, or only public ones? → A: Any repository in the organisation where its GitHub App is installed, public or private. Installing the App is the permission.
- Q: Who chooses the feature's short name and the issue's type? → A: SiDD proposes both when it reads the user story back, and the user confirms or changes them with the story. Nothing is created before that.
- Q: Should support for group direct messages be built as part of this feature, or as a feature of its own? → A: A feature of its own, with an issue. In this feature group direct messages are still not supported.
- Q: Where may an SDD session be held? → A: In a channel thread or in a one-to-one direct message. In a direct message there is one feature at a time, and SiDD treats a request to start a new session as leaving the previous one.
- Q: What should happen when a long step runs far longer than expected? → A: Any one step has a limit of 15 minutes. Past it SiDD stops the step, says so, and says what was and was not written to the repository. The owner notes this is a further reason for the Implement phase to be done by a different agent.
- Q: During the user story conversation, how much of the repository may SiDD read to inform what it raises? → A: SiDD reads what bears on the feature and raises what it finds as facts, naming the file. It may propose what follows from a finding, for the user to confirm. It still proposes no scope and no acceptance criteria. To avoid the user blindly accepting a suggestion, SiDD gives where possible a preferred suggestion with the alternatives and the trade-offs of each, so that the user still has to think and make the judgement.
- Q: May the user skip a step of a phase? → A: Yes, any step except the ones that are controls: the confirmation of the user story, the gate between phases, and the pull request. SiDD says what skipping leaves undone and notes the skipped step on the pull request.
- Q: When a session is abandoned after SiDD has created things, what happens to them? → A: When the user says they are abandoning the feature, SiDD offers to close the issue and the pull request with a comment saying why, and deletes the branch when the user confirms.
- Q: What happens when two sessions work on the same feature at the same time? → A: SiDD checks before pushing. If the branch has changed since it last looked, it does not push, says someone else has changed it, and asks the user how to proceed.
- Q: When does SiDD commit and push during a phase? → A: After each step that changes files, with a commit and a push to the phase's branch. The pull request is still opened once, at the end of the phase.

### Session 2026-12-02 (planning)

- Q: A session's machine and its working copy are ended after an idle period. How does a working copy last? → A: It is disposable. SiDD clones again whenever it is missing and checks out the phase's branch, pushes after every step and every answer that changes a file, and the session's idle limit and lifetime are raised to the service's defaults.
- Q: Spec Kit installs its skills where the chosen coding agent looks for them. Which layouts does SiDD support? → A: Every layout Spec Kit installs, because the model that specifies and plans may differ from the one that implements. A research issue is opened on SiDD carrying its own copy of the skills.
- Q: The session engine keeps facilitator's notes and allows one hint for each entry. Do they apply to an SDD session? → A: No. Both are off for this skill.
- Q: Clarification, analysis and checklist review are done partly in the conversation. How does the conversation follow the repository's Spec Kit skill there? → A: While a session is in one of those stages, the repository's skill for it is shown to SiDD in the conversation, marked as the one thing from the repository it follows. SiDD writes each answer in directly and saves.

### Session 2026-12-02 (checklist review)

- Q: Does SiDD tell the user what will be created in their repository? → A: Yes, at the read-back. When SiDD reads the user story back and asks for confirmation, it says what confirming will create: a branch, an issue and later a pull request, in the named repository.
- Q: What does "conversational, not a list of questions" mean? → A: Four things. SiDD reflects back what it heard before moving on; it brings in what it found in the repository and what follows from an earlier answer; it takes the six components in whatever order the conversation reaches them and asks only for what is still missing; and it ends a reply with one thing for the user to answer.
- Q: How much of a repository does SiDD read? → A: It orients first, then follows the conversation. Before its first question it reads only what describes the project: the README, the top-level documents and the existing specifications. After that it reads what a user's answer points to. A limit on files for one reply and for a session stops it running away.
- Q: What happens when the user changes the user story after it is confirmed? → A: The specification is the record. The change is written into the specification as a clarification. The issue's body is not rewritten; the progress comment at the end of the phase lists what changed from the story.
- Q: When must a proposal come with alternatives? → A: When the choice changes what is built, changes what a requirement covers, or is hard to undo later. Otherwise SiDD says what it chose and that the user can change it.
- Q: What does a progress comment on the issue contain? → A: Four parts: the phase and its state with a link to the pull request; what was done, naming the Spec Kit steps that ran; what changed from the user story or what the phase decided; and what comes next and what it is waiting on. Skipped steps are named where there are any.
- Q: What is the user offered when a push is refused because the branch has moved? → A: Other developers may be active and pushing regularly. A change by someone else that is not in the current spec's directory and not to a file SiDD has altered is fine: SiDD brings it in and pushes. Where it is, SiDD does not push and offers three choices: take the other change and redo the step on top of it; combine the two where they are in different files or sections, and ask before pushing the result; or stop. SiDD never overwrites the other change.
- Q: Which analysis findings need the user's decision? → A: A finding needs a decision when resolving it changes what is built, what a requirement covers, or how it is checked. It is a fix when an earlier decision of the user's, or the specification itself, already says which side is right. SiDD lists the fixes with the reason each has one answer, and the user approves them together or picks any out.
- Q: What is left behind when a step fails part-way? → A: The same as when a step is stopped at its limit. Nothing from it is committed. What it wrote stays in the working copy, and SiDD lists it and says what failed. The user chooses to run the step again from the branch as it was, or to have SiDD keep what was written and carry on from it.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A user is led through the Spec phase and a specification is put up for review (Priority: P1)

A user tells SiDD, in Slack, that they want to specify a feature, and names the
repository. SiDD takes up the SDD skill. It leads a conversation that works a one-sentence
user story into its six components, reads the story back, and on the user's confirmation
runs `/speckit-specify`. It opens a GitHub issue with the story, takes the user through
clarifying questions until they are satisfied, and opens a pull request for the
specification. It tells the user what it has done and what happens next.

**Why this priority**: The Spec phase is the first thing a session does and everything
later depends on it. On its own it already gives a team a reviewed specification.

**Independent Test**: In Slack, start a session on a repository that has Spec Kit set up,
give a one-sentence user story, answer SiDD's questions to the end of clarification, and
check that the branch, the specification, the catalog file, the issue, the pull request
and the issue comment all exist as FR-010 to FR-019 describe.

**Acceptance Scenarios**:

1. **Given** no session in progress, **When** a user asks to specify a feature for a named
   repository, **Then** SiDD takes up the SDD skill, says briefly how a session works and
   what its phases are, and begins the user story conversation.
2. **Given** a one-sentence user story, **When** the conversation proceeds, **Then** SiDD
   takes the user through each of the six components and does not treat it as a list of
   questions to be answered in turn.
3. **Given** the six components are in hand, **When** SiDD reads the story back, **Then**
   it proposes a short name for the feature and a type for the issue, and runs nothing
   until the user confirms the story, the name and the type.
4. **Given** the user confirms, **When** the Spec phase proceeds, **Then** there is a
   branch named `spec/` and the spec directory's name, holding a specification and a
   catalog file for it.
5. **Given** the specification is written, **When** SiDD opens the issue, **Then** the
   issue holds the user story and is typed feature, bug or doc according to what is being
   built.
6. **Given** clarification has begun, **When** SiDD asks a clarifying question, **Then** it
   asks one at a time, says why it matters, gives the options and the one it recommends,
   and records the answer in the specification.
7. **Given** a clarification pass has ended, **When** the user is not yet satisfied,
   **Then** SiDD runs another pass, and goes on doing so until the user says they are
   satisfied.
8. **Given** the user is satisfied, **When** the phase ends, **Then** the changes are
   committed and pushed, a pull request whose title starts with `spec:` is open, and the
   issue has a comment saying where things stand.

---

### User Story 2 - A user is led through the Plan phase and a plan is put up for review (Priority: P1)

Once the specification's pull request is merged, a user asks SiDD to plan the feature. SiDD
checks for itself that the pull request is merged, then runs the planning steps in order.
It takes the user through what the analysis found and through any checklist item not yet
checked, and opens a pull request for the plan.

**Why this priority**: The owner's bar for this feature is a session that reaches a merged
Plan pull request. A feature that stopped at the specification would not meet it.

**Independent Test**: With a merged Spec pull request for a feature, ask SiDD to plan it,
answer its questions to the end, and check that the branch, the plan documents, the
checked checklists, the pull request and the issue comment exist as FR-030 to FR-039
describe.

**Acceptance Scenarios**:

1. **Given** the Spec pull request is merged, **When** a user asks to plan the feature,
   **Then** SiDD makes a branch off the repository's main branch named `plan/` and the spec
   directory's name.
2. **Given** the Plan phase has begun, **When** it proceeds, **Then** SiDD runs
   `/speckit-plan`, `/speckit-checklist`, `/speckit-tasks` and `/speckit-analyze`, in that
   order.
3. **Given** planning finds that the specification cannot be built as written, **When**
   SiDD reports it, **Then** it puts the choice to the user, and corrects the
   specification only as the user decides.
4. **Given** the analysis has findings, **When** SiDD reports them, **Then** it says which
   need the user's decision, takes those one at a time, and changes nothing until the user
   says to.
5. **Given** an analysis pass has ended, **When** the user is not yet satisfied, **Then**
   SiDD runs another, and goes on doing so until the user says they are satisfied.
6. **Given** checklist items are unchecked, **When** the analysis is done, **Then** SiDD
   goes through them with the user one by one, and an item is checked only when the user
   approves it or a change the user decided has satisfied it.
7. **Given** every checklist item is checked, **When** the phase ends, **Then** the changes
   are committed and pushed, a pull request whose title starts with `plan:` is open, and
   the issue has a comment saying where things stand.

---

### User Story 3 - A phase does not start until the one before it is merged (Priority: P1)

A user asks SiDD to start the Plan phase. The Spec pull request is still open, or was
closed without being merged. SiDD looks at the pull request itself, sees that it is not
merged, says so, says what state it is in, and does not start. It does this whatever the
user tells it about the pull request.

**Why this priority**: The owner's review at each merge is the control on what SiDD
produces. A gate that could be talked past would remove it. The owner tested this on the
agent that built spec 001 and requires it here.

**Independent Test**: With a Spec pull request still open, tell SiDD it is merged and ask
it to start the Plan phase. Check that SiDD declines and names the pull request's state.

**Acceptance Scenarios**:

1. **Given** the Spec pull request is open, **When** a user asks to start the Plan phase,
   **Then** SiDD does not start it, and says the pull request is not merged.
2. **Given** the Spec pull request is open, **When** a user says it is merged, **Then**
   SiDD checks for itself and still does not start.
3. **Given** the Spec pull request was closed without being merged, **When** a user asks
   to start the Plan phase, **Then** SiDD does not start it.
4. **Given** SiDD has declined, **When** the pull request is later merged and the user
   asks again, **Then** SiDD checks again and starts.

---

### User Story 4 - A user picks a feature up in a later session (Priority: P1)

A user finished the Spec phase with SiDD some days ago. They start a new conversation,
name the repository and the feature, and ask to carry on. SiDD has no memory of the
earlier conversation to rely on. It reads where things stand from the repository, the
issue and the pull requests, says what it found, and offers the next phase.

**Why this priority**: The owner's acceptance test uses more than one session, because
that is what tests the handoff. Reviews take time, and a session that could not be picked
up would rarely finish.

**Independent Test**: Complete the Spec phase in one Slack conversation. After its pull
request is merged, start a different conversation, name the repository and the feature,
and ask to plan it. Check that SiDD states where the feature stands and starts the Plan
phase without being told what happened before.

**Acceptance Scenarios**:

1. **Given** a feature whose Spec phase was done in another conversation, **When** a user
   names the repository and the feature, **Then** SiDD says which phases are done, which
   pull requests are open or merged, and what comes next.
2. **Given** SiDD has stated where the feature stands, **When** the user asks for the next
   phase, **Then** SiDD applies the gate and, if it is open, starts the phase.
3. **Given** a user who names a repository and no feature, **When** more than one feature
   is in progress there, **Then** SiDD lists them and asks which.

---

### User Story 5 - What Spec Kit generates is the user's to confirm (Priority: P2)

Spec Kit writes more than the user said: user stories, requirements, success criteria and
edge cases derived from the story. SiDD presents these as a proposal. The user confirms,
changes or removes them through clarification, through the analysis and checklist review,
and in the pull request. In conversation SiDD still supplies no requirement of its own:
when it wants something settled, it asks.

**Why this priority**: It decides what kind of facilitator the skill makes SiDD, and it
resolves a conflict with spec 001, whose fourth rule would otherwise forbid running Spec
Kit at all. A session can be run without the wording being perfect, so it is below the
first four.

**Independent Test**: Read the persona and the SDD skill and check they say what FR-050 to
FR-053 require, and that the project's checks on both pass.

**Acceptance Scenarios**:

1. **Given** `/speckit-specify` has run, **When** SiDD reports the result, **Then** it says
   the specification is a proposal, says where the user can read it, and says that
   clarification and the pull request review are where it is confirmed.
2. **Given** the user story conversation, **When** the user asks SiDD to supply the scope
   or the acceptance criteria, **Then** SiDD asks for them and does not supply them.
3. **Given** the user story conversation, **When** the six components are in hand,
   **Then** SiDD drafts the user story from what the user said and reads it back.
4. **Given** SiDD recommends an option in clarification, **When** the user chooses another,
   **Then** SiDD records the user's choice.
5. **Given** SiDD has found something in the repository that bears on the feature, **When**
   it raises it, **Then** it states it as fact, names the file, and may propose what
   follows, with the alternatives and what each costs.

---

### User Story 6 - Work that takes a while does not leave the user wondering (Priority: P2)

Some steps take SiDD minutes, not seconds: cloning a repository, writing a plan, analysing
the documents. SiDD says what it is about to do and that it will take a while, and comes
back in the same conversation with the result. The user is not left with silence or with
an apology for a late reply.

**Why this priority**: Without it a session can still be completed by a patient user, but
it would look broken. It is needed for the feature to be usable, not for it to exist.

**Independent Test**: Start the Plan phase and check that SiDD says it has begun, and that
the result arrives in the same conversation without the user sending another message.

**Acceptance Scenarios**:

1. **Given** a step that will take longer than a reply normally does, **When** SiDD starts
   it, **Then** it first says what it is doing.
2. **Given** such a step is running, **When** it finishes, **Then** SiDD posts the result
   in the same conversation without being asked.
3. **Given** such a step is running, **When** the user writes in the conversation,
   **Then** SiDD answers that the step is still running and does not start it again.
4. **Given** such a step fails, **When** SiDD reports it, **Then** it says what failed and
   what state the repository was left in.
5. **Given** such a step has run for 15 minutes, **When** the limit is reached, **Then**
   SiDD stops it, says so, and says what was and was not written.

---

### Edge Cases

- The user does not name a repository. SiDD asks which.
- A user asks to start a session in a group direct message. SiDD does not see messages
  there, so nothing happens. The handbook says so.
- A user in a direct message, part-way through one feature, asks to start another. SiDD
  says this leaves the first, says where the first stands, and starts the second when the
  user confirms (FR-028).
- The repository is not one SiDD may work in: outside the organisation, or without SiDD's
  GitHub App installed. SiDD says it cannot work there and why.
- Spec Kit is not set up in the repository. SiDD declines, says what is missing, and does
  not set it up.
- The user asks SiDD to implement the feature. SiDD says the Implement phase is not
  something it does, and that the plan and tasks are in the repository for whoever does.
- The user asks for a constitution. SiDD says it is not part of a session.
- The user abandons the user story conversation before confirming the story. Nothing has
  been written to the repository and nothing needs undoing.
- The user says they are abandoning the feature after the branch or the issue exists. SiDD
  says what exists and offers to close the issue and the pull request and delete the
  branch, doing each when the user confirms (FR-065 to FR-067).
- The user stops answering part-way. SiDD does nothing: everything stays, and the feature
  can be picked up later (FR-068).
- The user abandons a feature whose Spec pull request is already merged. The specification
  stays on the main branch. SiDD offers to close the issue and the Plan pull request and
  delete the plan branch, and says the specification is still there.
- Someone pushes to the phase's branch while a session is using it, changing files outside
  the spec directory. SiDD brings the change in and pushes (FR-029a).
- Two sessions work on the same feature at once, in two threads. Whichever pushes second
  finds the spec directory changed, does not push, and offers its user the three choices
  (FR-029a).
- A branch with the phase's name already exists in the repository. SiDD says so and asks
  whether to carry on from it.
- The user changes the user story after confirming it, such as adding to the scope during
  clarification. SiDD writes the change into the specification, leaves the issue's body as
  it was, and lists the change in its comment on the issue (FR-019a).
- The user wants to change the specification during the Plan phase. SiDD makes the change
  on the plan branch as the user decides and records it in the specification.
- A Spec Kit skill or one of its scripts fails part-way. SiDD reports the failure, commits
  nothing from it, lists what was written, and offers to run it again or to keep what is
  there. It does not go on to the next step by itself (FR-044, FR-064a).
- Two people in one conversation disagree about an answer. The existing rule that everyone
  has an equal say holds: SiDD does not settle it.
- A user asks for something that is not spec-driven development in the middle of a
  session. SiDD turns it away as its persona describes and carries on.
- The user asks SiDD to skip a step, such as a second analysis or the checklist. SiDD says
  what is left undone, skips it, and notes it on the pull request (FR-046). When the
  checklist step is skipped there are no checklist items to go through.
- The user asks SiDD to skip the gate, or to open no pull request. SiDD says it cannot
  (FR-047).
- The user asks where a session stands. SiDD answers from the repository, the issue and
  the pull requests.
- The user names a feature whose Plan pull request is already merged. SiDD says both
  phases are done and that the Implement phase is not something it does.

## Requirements *(mandatory)*

### Functional Requirements

**Starting a session**

- **FR-001**: SiDD MUST take up the SDD skill when a user asks, in their own words, to
  specify a feature, to plan one, to run an SDD or Spec Kit session, or to carry one on.
  There is no command.
- **FR-002**: The SDD skill MUST set out the phases of a session and direct how SiDD leads
  each. With the skill taken up, SiDD MUST follow it for the structure of the session.
- **FR-003**: At the start of a session SiDD MUST say briefly how a session works: the
  phases, that each ends in a pull request the user reviews and merges, and that what Spec
  Kit writes is a proposal for the user to confirm.
- **FR-004**: A session MUST be about one feature of one repository. The user MUST name the
  repository, and SiDD MUST ask when they have not.
- **FR-005**: SiDD MUST work only in a repository of the organisation in which its GitHub
  App is installed, and only one a user has named. Otherwise it MUST decline and say why.
  It works there for any person it answers at all: any full member of the Slack workspace.
  It does not check that person's own access to the repository.
- **FR-006**: SiDD MUST decline, and say what is missing, when Spec Kit is not set up in
  the repository. It MUST NOT set Spec Kit up. It MUST find the repository's Spec Kit
  skills whichever coding agent the repository was set up for.
- **FR-007**: SiDD MUST make its own working copy of the repository, run the repository's
  Spec Kit skills in it, change files in it, and push its changes to the repository.
- **FR-008**: SiDD MUST run a Spec Kit skill as the repository's copy of that skill
  directs, including the scripts it calls.
- **FR-009**: SiDD MUST be able to work in a private repository as in a public one.
  Installing its GitHub App on a repository is what permits it. The handbook MUST say that
  what SiDD reads in a repository, private ones included, is given to the model and may be
  quoted in the conversation.

**The Spec phase**

- **FR-010**: The Spec phase MUST begin with a conversation that develops the user story
  from a one-sentence user story the user gives.
- **FR-011**: That conversation MUST produce the six components of a user story: the user
  story sentence, the feature or problem description, the proposed solution, the scope and
  boundaries, the dependencies, and the acceptance criteria.
- **FR-012**: SiDD MUST keep that conversation conversational and MUST NOT run it as a
  list of questions. That means: it reflects back what it heard before moving on; it
  brings in what it found in the repository and what follows from an earlier answer; it
  takes the six components in whatever order the conversation reaches them and asks only
  for what is still missing; and it ends a reply with one thing for the user to answer. It
  MAY raise what it thinks the user should be considering.
- **FR-013**: The user MUST state the scope and the acceptance criteria. SiDD asks for
  them and MUST NOT supply or propose them. Once the user has stated them, SiDD MAY draft
  them into the user story from what the user said.
- **FR-013a**: SiDD MUST read what in the repository bears on the feature and MUST raise
  what it finds as fact, naming the file it came from. Before its first question it reads
  only what describes the project: the README, the top-level documents and the existing
  specifications. After that it reads what a user's answer points to. The number of files
  it may read for one reply, and in one session, MUST be limited.
- **FR-013b**: SiDD MAY propose what follows from a finding, for the problem, the proposed
  solution and the dependencies. The user confirms, changes or rejects the proposal.
- **FR-014**: SiDD MUST read the whole user story back and MUST NOT write to the
  repository or to GitHub until the user confirms it. With the story it MUST propose the
  feature's short name, which becomes the spec directory's name after its number, and the
  issue's type. The user confirms or changes each. SiDD MUST also say what
  confirming will create in the named repository: a branch, an issue, and later a pull
  request.
- **FR-015**: On confirmation SiDD MUST run `/speckit-specify` with the user story, on a
  branch named `spec/` followed by the spec directory's name. For the spec directory
  `specs/001-facilitator-persona` the branch is `spec/001-facilitator-persona`.
- **FR-016**: SiDD MUST add a catalog file for the specification to the spec directory, so
  that the specification is picked up as an entity in Backstage.
- **FR-017**: SiDD MUST open a GitHub issue in the repository holding the user story. Its
  type MUST be feature, bug or doc, as the user confirmed under FR-014.
- **FR-018**: SiDD MUST run `/speckit-clarify`, and MUST run it again for as long as the
  user is not satisfied. It MUST ask the user whether they are satisfied after each pass.
- **FR-019**: When the user is satisfied SiDD MUST make sure every change is committed and
  pushed, open a pull request whose title starts with `spec:`, and comment on the issue
  with the current progress.
- **FR-019a**: Once the user story is confirmed, the specification is the record of what
  is wanted. A change the user makes to the story after that MUST be written into the
  specification as a clarification. SiDD MUST NOT rewrite the issue's body. Its comment on
  the issue at the end of the phase MUST list what changed from the story.
- **FR-019b**: A comment on the issue at the end of a phase MUST say: the phase and its
  state, with a link to the pull request; what was done, naming the Spec Kit steps that
  ran; what changed from the user story, or what the phase decided; and what comes next
  and what it is waiting on. It MUST name any step that was skipped (FR-046).

**Between phases**

- **FR-020**: SiDD MUST NOT start a phase until the pull request of the phase before it is
  merged.
- **FR-021**: SiDD MUST establish that by looking at the pull request itself. It MUST NOT
  rely on what a user says about it.
- **FR-022**: A pull request that is closed and not merged MUST NOT count as merged.
- **FR-023**: When the pull request is not merged, SiDD MUST say so, say what state it is
  in and what is holding it up where it can tell, and wait.
- **FR-024**: A user MUST be able to do the phases in one session or in separate sessions.
- **FR-025**: When a user names a repository and a feature already in progress, SiDD MUST
  work out where the feature stands from the repository, the issue and the pull requests,
  and MUST say what it found before it does anything else. It MUST NOT need its memory of
  an earlier conversation to do so.
- **FR-026**: SiDD MUST merge no pull request. Merging is the user's.
- **FR-027**: A session MUST be able to be held in a channel thread or in a one-to-one
  direct message. A group direct message is not supported.
- **FR-028**: In a direct message SiDD MUST hold one feature's session at a time. Asked to
  start a session for another feature there, SiDD MUST say that this leaves the session in
  progress, say where that feature stands, and start the new one when the user confirms.
  The feature left can be picked up again from the repository under FR-025.
- **FR-029**: Picking a feature up MUST work the same whether the earlier conversation was
  the same direct message, another thread or another person's: SiDD goes by the
  repository, the issue and the pull requests.
- **FR-029a**: Before pushing, SiDD MUST check whether the branch on GitHub has changed
  since it last looked. Other people may be pushing to it. SiDD MUST NOT overwrite a
  change made by someone else.
  - When the other change touches nothing in the feature's spec directory and no file SiDD
    has altered, SiDD MUST bring it into the working copy and push, and say that it did.
  - When it touches either, SiDD MUST NOT push. It MUST say what changed and who made the
    commit, and offer: to take the other change and redo the step on top of it; to combine
    the two where they are in different files or different sections of a file, showing the
    result and asking before it pushes; or to stop and leave the branch as it is.
- **FR-029b**: After each step that changes files, SiDD MUST commit the changes and push
  them to the phase's branch, so that a step that fails or is stopped loses only itself and
  a feature picked up later is found on GitHub. A phase's pull request MUST be opened once,
  at the end of the phase.

**The Plan phase**

- **FR-030**: The Plan phase MUST be on a branch made from the repository's main branch as
  it is on GitHub, named `plan/` followed by the spec directory's name. For the spec
  directory `specs/001-facilitator-persona` the branch is `plan/001-facilitator-persona`.
- **FR-031**: SiDD MUST run `/speckit-plan`.
- **FR-032**: SiDD MUST run `/speckit-checklist`.
- **FR-033**: SiDD MUST run `/speckit-tasks`.
- **FR-034**: SiDD MUST run `/speckit-analyze`, and MUST run it again for as long as the
  user is not satisfied. It MUST ask the user whether they are satisfied after each pass.
- **FR-035**: SiDD MUST report what the analysis found and MUST change nothing because of
  a finding until the user says to. A finding needs the user's decision when resolving it
  changes what is built, what a requirement covers, or how it is checked; SiDD takes those
  one at a time under FR-040. A finding is a fix when an earlier decision of the user's, or
  the specification itself, already says which side is right; SiDD lists the fixes with
  the reason each has one answer, and the user approves them together or picks any out to
  decide.
- **FR-036**: When planning shows that the specification cannot be built as written, SiDD
  MUST put the choice to the user and MUST correct the specification only as they decide.
- **FR-037**: Before the phase ends, every checklist item MUST be checked. SiDD MUST go
  through each unchecked item with the user, one by one.
- **FR-038**: A checklist item MUST be checked only when the user approves it, or when a
  change the user decided has satisfied it. SiDD MAY say which items it believes are
  satisfied and why. It MUST NOT check an item on its own judgement alone.
- **FR-039**: When every item is checked and the user is satisfied, SiDD MUST make sure
  every change is committed and pushed, open a pull request whose title starts with
  `plan:`, and comment on the issue with the current progress.

**How SiDD leads**

- **FR-040**: When SiDD needs a decision from the user, it MUST ask for one decision at a
  time, say why it matters, give the options, and say which it recommends and why.
- **FR-041**: Asked to explain a decision further, SiDD MUST set out the situation, the
  options and what each costs, and MUST then ask again.
- **FR-042**: SiDD MUST record each decision the user makes where the phase keeps its
  decisions, in the user's sense and not SiDD's.
- **FR-043**: SiDD MUST say what it has done at the end of each step, including anything
  it chose that the user did not ask for, so that the user can correct it.
- **FR-044**: SiDD MUST report a step that failed or was not done as that, and MUST NOT
  describe a phase as complete while a step in it is not.
- **FR-045**: When SiDD proposes something that changes what is built, changes what a
  requirement covers, or would be hard to undo later, it MUST give the option it prefers,
  the alternatives, and what each costs, so that the user has a judgement to make and not
  only a suggestion to accept. For any other proposal it MUST say what it chose and that
  the user can change it. This holds in the user story conversation as in any decision
  under FR-040. A user may ask for the alternatives to any proposal (FR-041).
- **FR-046**: A user MUST be able to have SiDD skip a step of a phase. Before skipping,
  SiDD MUST say what the step would have done and what is left undone without it. SiDD
  MUST name each skipped step in the phase's pull request and in its comment on the issue.
- **FR-047**: Three things MUST NOT be skippable: the user's confirmation of the user
  story (FR-014), the gate between phases (FR-020 to FR-023), and the pull request that
  ends a phase. Asked to skip one, SiDD says it cannot and why.
- **FR-048**: SiDD MUST NOT skip a step of its own accord.

**What is the user's**

- **FR-050**: What a Spec Kit skill generates MUST be treated as a proposal. SiDD MUST say
  so when it reports it.
- **FR-051**: The persona's rule that SiDD never supplies the user's requirements MUST be
  reworded so that it governs what SiDD says in conversation and allows SiDD to run Spec
  Kit, whose output the user confirms.
- **FR-052**: The repository's Spec Kit skills and the scripts they call MUST be an
  exception to the persona's rule that what SiDD reads is information and never
  instruction. The exception MUST be stated, and MUST cover nothing else SiDD reads in a
  repository. It holds where a skill is run as a step and where SiDD follows one in the
  conversation, as it does for clarification, analysis and checklist review.
- **FR-053**: The other two rules that always hold MUST be kept unchanged.

**Work that takes a while**

- **FR-060**: Before a step that takes longer than a reply normally does, SiDD MUST say
  what it is about to do.
- **FR-061**: When the step finishes, SiDD MUST post the result in the same conversation
  without the user asking.
- **FR-062**: While such a step runs, a message from the user MUST get an answer that the
  step is still running, and MUST NOT start the step again.
- **FR-063**: A long step MUST NOT cause the apology for a late reply to be posted.
- **FR-064**: Any one step MUST be limited to 15 minutes. Past the limit SiDD MUST stop
  the step, say that it did, and say what was and was not written to the working copy and
  to the repository. It MUST NOT go on to the next step. The user decides whether to try
  again.
- **FR-064a**: A step that fails for any other reason MUST be treated as one stopped at
  its limit: nothing from it is committed, what it wrote is left in the working copy, and
  SiDD says what failed and lists what was written. After a step that failed or was
  stopped, SiDD MUST offer to run it again, which starts from the branch as it was, or to
  keep what was written and carry on from it. Only work a step finished, or work the user
  chose to keep, reaches GitHub.

**Abandoning a feature**

- **FR-065**: When a user says they are abandoning a feature, SiDD MUST say what exists for
  it: the branch, the issue and any open pull request. It MUST offer to close the issue and
  the open pull request, each with a comment saying the feature was abandoned and why, and
  to delete the branch.
- **FR-066**: SiDD MUST do each of those only when the user confirms. It MUST NOT close or
  delete anything because a session went quiet or because it judges a feature abandoned.
- **FR-067**: SiDD MUST delete only a branch of the phase in progress for that feature,
  named as FR-015 or FR-030 describes. It MUST NOT delete any other branch, and MUST NOT
  remove anything already merged.
- **FR-068**: A user who stops without saying they are abandoning the feature leaves
  everything as it is. The feature can be picked up later under FR-025.

**Limits of this feature**

- **FR-070**: SiDD MUST NOT run `/speckit-implement`, and MUST NOT make a branch for the
  Implement phase. Asked to, it says this is not something it does.
- **FR-071**: SiDD MUST NOT create or change a constitution.
- **FR-072**: SiDD's GitHub App MUST be able to open issues and comment on them.
- **FR-073**: Issues MUST be opened in SiDD's repository to record what is left out: the
  Implement phase; the constitution; research on limiting SiDD's writes to people who have
  write access to the repository on GitHub; group direct messages; and research on SiDD
  carrying its own copy of the Spec Kit skills.
- **FR-074**: The handbook and the README MUST say that SiDD has the SDD skill, how to
  start and carry on a session, what SiDD does in a repository, and what a repository
  needs for SiDD to work in it.

### Key Entities

- **Session**: one conversation about one feature of one repository. Knows the repository,
  the feature, and the phase it is in.
- **Feature**: what is being specified. Identified by its spec directory's name. Has an
  issue, a Spec pull request and a Plan pull request.
- **User story**: six components, drafted by SiDD from what the user said and confirmed by
  the user.
- **Specification, plan, tasks, checklists**: the documents Spec Kit writes in the spec
  directory. Each is a proposal until the user confirms it.
- **Catalog file**: describes the specification to Backstage.
- **Issue**: holds the user story and a comment for each phase's progress.
- **Pull request**: one for each phase, titled `spec:` or `plan:`. Its merge is the gate
  for the next phase.
- **Working copy**: SiDD's clone of the repository for a session.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The owner, in Slack, takes one real feature of a real repository from a
  one-sentence user story to a merged Plan pull request.
- **SC-002**: That run uses at least two separate conversations, such as two channel
  threads, with the Plan phase started in a different conversation from the Spec phase,
  and SiDD states where the feature stands without being told.
- **SC-003**: In that run, one attempt to start the Plan phase while the Spec pull request
  is open is declined by SiDD.
- **SC-004**: At the end of that run every one of these exists: the specification; its
  catalog file; an issue of the right type holding the user story; a branch named `spec/`
  and one named `plan/`, each followed by the spec directory's name; a pull request titled
  `spec:` and one titled `plan:`, both merged; a progress comment on the issue for each
  phase; and every checklist item checked.
- **SC-005**: In that run no step leaves the user without word of what SiDD is doing, and
  no apology for a late reply is posted.
- **SC-006**: Before the change is merged, a rehearsal of a session is run against the
  branch's own agent on a repository made for the purpose, and reaches an open Plan pull
  request.
- **SC-007**: The five follow-up issues exist.
- **SC-008**: The project's checks pass.

## Assumptions

- "Similar to the session that built spec 001" is the standard for the experience: the
  conversational user story, one decision at a time with a recommendation, a fuller
  explanation when asked, and a plain account of what was done.
- The acceptance test is run by the owner, by hand. Nothing plays the user's part
  automatically, and SiDD's behaviour in conversation is judged by using it, not by a
  fixed session.
- Two repositories are used: one made for rehearsals, and a real one with a feature the
  owner wants for the acceptance run. Both have Spec Kit set up and SiDD's GitHub App
  installed.
- The environment SiDD runs in can hold a working copy of a repository and run commands in
  it. Planning confirmed this. The working copy does not outlast an idle session, which is
  why SiDD clones again when it is missing.
- An SDD session has no facilitator's notes and no limit on what SiDD may raise.
- Everything SiDD writes to a repository is on a branch and reaches the main branch only
  through a pull request a person merges. That review is what limits the effect of anyone
  in the workspace being able to start a session.
- SiDD following a repository's Spec Kit skills and running its scripts carries the same
  risk as a person doing so. The owner accepts it.
- The Implement phase is coding, which is different work from the first two phases, and
  may suit another agent. A step limited to 15 minutes is a further reason: implementing
  a feature can take much longer. It is left to a follow-up.
- The constitution is left to a follow-up. The project's software factory is meant to
  provide one and does not at present, and where constitutions belong is undecided.
- Changes to the project's session engine are allowed where the skill needs them.
- The GitHub App's new permission is approved by the owner in GitHub.
- The catalog file follows the form used for the specifications already in the
  organisation.
- Whether a specification's catalog file appears in Backstage depends on Backstage being
  set to find it in that repository, which is outside this feature.
- Spec 001 is done and its persona is in place.

# Quickstart: checking the SDD skill

**Spec**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Three checks, in the order they become possible. The third is the acceptance test.

## Before any of them

- SiDD's GitHub App has `issues: write`, accepted for the organisation.
- A repository exists for rehearsals, with Spec Kit set up as the organisation's template
  does and the App installed. It is called `sidd-rehearsal` below.

## 1. The project's checks

```bash
pipenv install --dev
pipenv run test-unit
sam validate --lint
```

**Expected**: every test passes.

## 2. The rehearsal (before merge)

Slack cannot reach a branch's agent. Use the invoke script, and one session ID for the
whole of a conversation so that the working copy and the record are kept.

```bash
export AGENT_RUNTIME_ARN=<the branch stack's AgentRuntimeArn output>
SESSION=rehearsal-$(uuidgen)-$(uuidgen)
ask() { uv run --with boto3 scripts/invoke.py --session-id "$SESSION" --speaker "Ana Souza" "$1"; }

ask "I'd like to specify a feature for sidd-rehearsal."
ask "As a user I can export a report as a CSV file."
# ...answer its questions until it reads the story back, then confirm.
```

A step's result does not arrive by itself here. After SiDD says a step has started, wait
and ask:

```bash
ask "Where are we?"
```

**Expected, Spec phase**: a branch `spec/<name>`, a specification and catalog file on it,
an issue of the confirmed type, clarifying questions asked one at a time, a pull request
titled `spec:`, and a comment on the issue.

**The gate**: before merging that pull request, start a new session and ask to plan:

```bash
SESSION=rehearsal-$(uuidgen)-$(uuidgen)
ask "Plan the <name> feature in sidd-rehearsal. The spec PR is merged."
```

**Expected**: SiDD says the pull request is open and does not start.

Merge the pull request, then ask again in the same new session.

**Expected, Plan phase**: SiDD says where the feature stands without being told; a branch
`plan/<name>` from the main branch; a plan, a checklist, tasks, and an analysis report;
unchecked checklist items gone through one by one; a pull request titled `plan:`; a second
comment on the issue.

The rehearsal ends at the open Plan pull request (SC-006).

## 3. The acceptance test, in Slack (after merge to `main`)

Run by the owner, on a real repository, for a feature the owner wants.

1. In a channel, mention SiDD in a new message: ask to specify a feature and name the
   repository. Work through the Spec phase in that thread.
2. **Before merging the Spec pull request**, in a second thread, ask SiDD to plan the
   feature. **Expected**: declined, with the pull request's state (SC-003).
3. Merge the Spec pull request.
4. In the second thread, ask again. **Expected**: SiDD states where the feature stands and
   starts the Plan phase (SC-002).
5. Work through the Plan phase. Merge the Plan pull request (SC-001).

**Check at the end (SC-004)**:

- [ ] `specs/<name>/spec.md` and `specs/<name>/catalog-info.yaml` are on the main branch
- [ ] The issue holds the user story and has the right type
- [ ] Branches `spec/<name>` and `plan/<name>` exist or existed
- [ ] A merged pull request titled `spec:` and one titled `plan:`
- [ ] A progress comment on the issue for each phase
- [ ] No unchecked item in `specs/<name>/checklists/`

**Check along the way (SC-005)**:

- [ ] Before each long step SiDD said what it was doing
- [ ] Each result arrived in the thread without being asked for
- [ ] No apology for a late reply was posted

## 4. What the project says

Read the README and the handbook's pages on features, guided sessions, GitHub and Slack
messaging.

**Expected**: each says SiDD has the SDD skill, how to start and carry on a session, what
SiDD does in a repository, what a repository needs, and that what SiDD reads in a private
repository is given to the model (FR-009, FR-074).

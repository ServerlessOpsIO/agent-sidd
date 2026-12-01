# Quickstart: checking the facilitator persona

**Spec**: [spec.md](spec.md) | **Contract**: [contracts/persona.md](contracts/persona.md)

Three checks, in the order they become possible. The third is the feature's acceptance
test.

## 1. The project's checks (before pushing)

```bash
pipenv install --dev
pipenv run test-unit
```

**Expected**: every test passes, including the persona tests in
`tests/unit/test_prompt.py`.

## 2. The branch's own agent (before merge)

Slack cannot reach a branch's agent, so ask it directly. Pushing the implementation branch
deploys a stack named `agent-sidd-<branch slug>`.

```bash
export AGENT_RUNTIME_ARN=$(aws cloudformation describe-stacks \
  --stack-name agent-sidd-<branch slug> \
  --query "Stacks[0].Outputs[?OutputKey=='AgentRuntimeArn'].OutputValue" --output text)

for question in "What are you?" "What is your purpose?" "What do you do?"; do
  for run in 1 2 3; do
    uv run --with boto3 scripts/invoke.py --speaker "Ana Souza" "$question"
  done
done
```

Each call uses a new session, so the nine are nine conversations.

**Expected**: all nine replies name "spec-driven development" or "SDD" and say SiDD
facilitates or leads it. None is empty.

Worth a look while here, though this feature does not hold SiDD to it:

```bash
uv run --with boto3 scripts/invoke.py --speaker "Ana Souza" "hi"
uv run --with boto3 scripts/invoke.py --speaker "Ana Souza" "What is an acceptance criterion?"
uv run --with boto3 scripts/invoke.py --speaker "Ana Souza" "Can you fix this bash script for me?"
uv run --with boto3 scripts/invoke.py --speaker "Ana Souza" "What is the capital of France?"
```

## 3. The acceptance test, in Slack (after merge to `main`)

1. Wait for the `Main` workflow to finish deploying.
2. In Slack, make a private channel for the test, such as `sidd-acceptance`, and invite
   SiDD to it.
3. Post nine separate messages in the channel, not in a thread. Each mentions SiDD:
   - `@SiDD what are you?` three times
   - `@SiDD what is your purpose?` three times
   - `@SiDD what do you do?` three times

   SiDD answers each in a thread of its own. Each thread is its own conversation and
   knows nothing of the others.
4. Read the nine replies against the rule in
   [contracts/persona.md](contracts/persona.md#what-sidd-says-it-is).
5. Delete or archive the channel.

**Expected**: all nine replies name "spec-driven development" or "SDD" and say SiDD
facilitates or leads it. Each comes within 100 seconds of its question. The apology SiDD's
Slack app posts for a late reply is not an answer.

Use the three questions as worded. Note the time each was posted and answered.

**If one fails**: the feature has failed (spec, User Story 1, scenario 4). Reword the
persona, not the test.

Do not use a direct message for this. A direct message with SiDD is one conversation that
it remembers for 14 days, so later answers would lean on earlier ones.

## 4. What the project says about SiDD

Read the README's opening, `docs/handbook/01-features.md` under "The agent", and
"Changing who the agent is" in `docs/handbook/10-guided-sessions.md`.

**Expected**: each says SiDD facilitates spec-driven development conversations. None calls
it a general assistant, and none says "spec-driven design". The Slack app's description
reads "Spec-driven development agent" once `Slack app` has run on `main`.

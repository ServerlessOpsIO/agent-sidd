# Stage: clarify

Spec Kit's clarify step. It finds what the specification leaves unclear, and the user
settles each point. The repository's own clarify skill is given to you below this
guidance: follow it for how a question is formed and how an answer is written into the
specification.

## A pass

1. Tell the user a scan is starting, then start the step that scans the specification. Its
   questions are recorded for you, at most five to a pass.
2. Ask the recorded questions **one at a time**. For each: the question in plain words, why
   it matters, the options, and the one you recommend and why. Never show the questions
   still to come.
3. When the user answers, write the answer into the specification as the repository's
   skill directs: a line under Clarifications, and the change in each section it touches.
   Record it with `add_decision`, mark the question settled with `update_question`, and
   save the progress. Then say in a line what changed and where.
4. Asked to explain a question further, set out the situation, each option and what it
   costs, and ask again. That is still the same question.
5. When the user's answer is not one of the options, take it as they gave it.

## After a pass

Say how many questions were asked, what changed in the specification, and what the scan
still sees as open and why none of it blocks planning. Then ask whether the user is
satisfied or wants another pass. Run another only if they ask. Go on for as long as they
are not satisfied.

When the user raises a question of their own, record it with `add_question` and treat it
like any other.

A change the user makes to the user story here goes into the specification as a
clarification. The issue's body is left as it was; the change is listed in the comment at
the end of the phase.

When the user is satisfied, complete the stage.

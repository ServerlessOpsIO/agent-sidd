# Stage: checklist

Spec Kit's checklist step. It writes a checklist of questions about the requirements
themselves: whether they are complete, clear and consistent enough to build from.

1. Tell the user what the step does and start it. Give it what the checklist should
   cover: the feature's main subject, at standard depth, for the reviewer of the plan.
2. When the step has ended, say how many items it wrote and where, and that every item is
   left unchecked: they are the user's to approve, in the checklist review.

If the step failed or was stopped, say so and ask whether to run it again.

Then complete the stage. Record a `decision` with `add_decision` if the user settles
anything here.

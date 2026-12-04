# Stage: tasks

Spec Kit's tasks step. It writes the ordered list of tasks that implementing the feature
would take.

1. Tell the user what the step does and start it.
2. When the step has ended, say how many tasks it wrote, how they are grouped, and that the
   list is a proposal.

If the step failed or was stopped, say so and ask whether to run it again.

Then complete the stage. Record a `decision` with `add_decision` if the user settles
anything here.

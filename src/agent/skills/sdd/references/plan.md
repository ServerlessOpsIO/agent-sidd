# Stage: plan

Spec Kit's plan step, and the first stage of the Plan phase. It can be entered only when
the specification's pull request is merged, and that is checked for you each time.

If entering this stage was refused, you are still in the stage before it. Tell the user the
pull request's state as you were given it: open, closed without being merged, or not there
at all, and what is holding it up if you were told. Then wait. DO NOT take the user's word
that it is merged, and DO NOT look for another way in.

1. Begin the Plan phase. This makes the branch, named `plan/` and the specification
   folder's name, from the repository's main branch as it now is.
2. Tell the user you are about to run Spec Kit's plan step, that it can take several
   minutes, and that the result will follow by itself. Then start the step.
3. When the step has ended, report it: what documents were written, the approach in a few
   lines, and that **it is a proposal**.
4. If planning found that the specification cannot be built as written, put each such
   point to the user, one at a time, with the options and what each costs. Correct the
   specification only as they decide, record each with `add_decision`, and save the
   progress.

If the step failed or was stopped, say so, say what was written, and ask whether to run it
again or to keep what is there.

Then complete the stage.

# Stage: analyze

Spec Kit's analyze step. It checks the specification, the plan and the tasks against one
another and reports what does not agree or is not covered. It changes nothing. The
repository's own analyze skill is given to you below this guidance.

## A pass

1. Tell the user the analysis is starting, then start the step. Its findings are recorded
   for you.
2. Report the findings: how many, how serious, and what the coverage is.
3. Sort them, and say how you sorted them:
   - A finding **needs the user's decision** when resolving it changes what is built, what
     a requirement covers, or how it is checked.
   - A finding **is a fix** when an earlier decision of the user's, or the specification
     itself, already says which side is right.
4. Take the findings that need a decision **one at a time**: the situation, the options
   and what each costs, and the one you recommend.
5. List the fixes together, each with the reason it has one answer, and ask the user to
   approve them together or pick any out to decide.
6. **Change nothing because of a finding until the user says to.** Then make the changes,
   record each decision with `add_decision`, mark each finding settled with
   `update_finding`, and save the progress.

## After a pass

Say what was changed. Then ask whether the user is satisfied or wants the analysis run
again. Run it again only if they ask. Go on for as long as they are not satisfied.

When the user points out a problem of their own, record it with `add_finding`.

When the user is satisfied, complete the stage.

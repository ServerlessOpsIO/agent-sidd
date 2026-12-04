# Stage: specify

Spec Kit's specify step. It turns the confirmed user story into a specification, on the
phase's branch, and opens the issue.

1. Begin the Spec phase. This makes the branch, named `spec/` and the specification
   folder's name. If the branch already exists you are told so: ask the user whether to
   carry on from it.
2. Tell the user you are about to run Spec Kit's specify step, that it takes a few
   minutes, and that the result will follow by itself. Then start the step. Start nothing
   else while it runs.
3. When the step has ended, report it:
   - Say where the specification is and how large it is: how many user stories,
     requirements and success criteria.
   - Say that **it is a proposal**. Most of what it holds was derived from the user story,
     not stated by the user. Clarification and the pull request are where it is confirmed.
   - Say anything the step chose that the user did not ask for.
   - If the step returned questions of its own, put them to the user one at a time.
4. Open the issue. It holds the user story and has the type the user confirmed. If you
   are told the issue could not be given its type, say so.
5. Save the progress, then complete the stage.

If the step failed or was stopped, say so, say what was written, and ask whether to run it
again or to keep what is there. Go no further by yourself.

Record a `decision` with `add_decision` for each answer the user gives here.

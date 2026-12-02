"""Where a feature stands, and the gate between its phases.

A feature is taken through two phases, each ending in a pull request. Nothing
about a feature's progress is remembered between conversations: it is read each
time from the repository and from GitHub. This module turns those facts into
one answer, and into the stage a session should be in.

The gate is one of the facts. A phase's pull request is merged or it is not,
and GitHub is asked. A pull request that was merged is also reported by GitHub
as closed, so "closed" on its own says nothing: the merged state is what is
read. Nothing a person or the model says is an input to anything here.

This module is pure: it is given facts and returns answers. Gathering the
facts is the workspace's.
"""

from dataclasses import dataclass

SPEC = "spec"
PLAN = "plan"
PHASES = (SPEC, PLAN)

# The states GitHub's pull requests are reduced to (see common.github.issues).
OPEN = "open"
MERGED = "merged"
CLOSED = "closed"

NOT_STARTED = "not_started"
SPEC_IN_PROGRESS = "spec_in_progress"
SPEC_IN_REVIEW = "spec_in_review"
SPEC_STOPPED = "spec_stopped"
READY_TO_PLAN = "ready_to_plan"
PLAN_IN_PROGRESS = "plan_in_progress"
PLAN_IN_REVIEW = "plan_in_review"
PLAN_STOPPED = "plan_stopped"
DONE = "done"

SAID = {
    NOT_STARTED: "Not started: there is no specification for it yet.",
    SPEC_IN_PROGRESS: "The Spec phase is in progress: its branch exists and no pull request is open.",
    SPEC_IN_REVIEW: "The specification's pull request is open and waiting for review.",
    SPEC_STOPPED: (
        "The specification's pull request was closed without being merged, so the Plan phase "
        "cannot start."
    ),
    READY_TO_PLAN: "The specification's pull request is merged. The feature is ready to plan.",
    PLAN_IN_PROGRESS: "The Plan phase is in progress: its branch exists and no pull request is open.",
    PLAN_IN_REVIEW: "The plan's pull request is open and waiting for review.",
    PLAN_STOPPED: "The plan's pull request was closed without being merged.",
    DONE: (
        "Both phases are done: the plan's pull request is merged. Implementing the feature is "
        "not done here."
    ),
}

NOT_MERGED = {
    None: "There is no pull request for the specification yet.",
    OPEN: "The specification's pull request is open and not merged.",
    CLOSED: "The specification's pull request was closed without being merged.",
}


def branch_name(phase, directory_name):
    """Return a phase's branch for a feature: the phase, a slash, and the spec directory's name."""
    if phase not in PHASES:
        raise ValueError("phase")
    return f"{phase}/{directory_name}"


def gate(spec_pull_state):
    """Say whether the Plan phase may start.

    Returns (open, sentence). It is open only when the specification's pull
    request is merged. The sentence says the state found, for the model to
    pass on.
    """
    if spec_pull_state == MERGED:
        return True, "The specification's pull request is merged."
    return False, NOT_MERGED.get(spec_pull_state, NOT_MERGED[None])


def standing(on_main, spec_branch, spec_pull, plan_branch, plan_pull):
    """Return where a feature stands, as one of the keys of SAID.

    on_main: whether its spec directory is on the main branch.
    spec_branch, plan_branch: whether each phase's branch exists on GitHub.
    spec_pull, plan_pull: each phase's pull request state, or None for none.
    """
    if plan_pull == MERGED:
        return DONE
    if plan_pull == OPEN:
        return PLAN_IN_REVIEW
    if spec_pull == MERGED:
        if plan_pull == CLOSED:
            return PLAN_STOPPED
        return PLAN_IN_PROGRESS if plan_branch else READY_TO_PLAN
    if spec_pull == OPEN:
        return SPEC_IN_REVIEW
    if spec_pull == CLOSED:
        return SPEC_STOPPED
    if spec_branch:
        return SPEC_IN_PROGRESS
    # On the main branch with no pull request to say how it got there: someone
    # put it there by hand. It is treated as a specification ready to plan from
    # only by the gate, which will say no pull request was merged.
    return SPEC_IN_PROGRESS if on_main else NOT_STARTED


def next_stage(stands, documents):
    """Return the stage a session should be in for a feature, or None when nothing is left.

    documents: the names of the files in its spec directory on the branch in
    use, such as {"spec.md", "plan.md", "tasks.md", "checklists/session.md"}.
    """
    documents = set(documents or ())
    custom_checklists = {name for name in documents
                         if name.startswith("checklists/") and name != "checklists/requirements.md"}
    if stands == NOT_STARTED:
        return "story"
    if stands == SPEC_IN_PROGRESS:
        return "clarify" if "spec.md" in documents else "specify"
    if stands in (SPEC_IN_REVIEW, SPEC_STOPPED):
        return "spec-pr"
    if stands == READY_TO_PLAN:
        return "plan"
    if stands in (PLAN_IN_PROGRESS, PLAN_STOPPED):
        if "plan.md" not in documents:
            return "plan"
        if not custom_checklists:
            return "checklist"
        if "tasks.md" not in documents:
            return "tasks"
        return "analyze"
    if stands == PLAN_IN_REVIEW:
        return "plan-pr"
    return None


@dataclass(frozen=True)
class Standing:
    """What is known of one feature. Made afresh each time it is asked for."""

    name: str            # the spec directory's name, such as 002-sdd-session-skill
    stands: str          # a key of SAID
    documents: tuple     # files in its spec directory, relative to it
    issue: int = None
    spec_pull: dict = None   # {"number", "url", "state"} or None
    plan_pull: dict = None
    unchecked: int = 0       # checklist items not yet checked

    @property
    def stage(self):
        return next_stage(self.stands, self.documents)

    def said(self):
        """Return what is known as sentences, for the model to pass on."""
        lines = [f"{self.name}: {SAID[self.stands]}"]
        if self.documents:
            lines.append("Documents: " + ", ".join(sorted(self.documents)) + ".")
        if self.issue:
            lines.append(f"Issue: #{self.issue}.")
        for title, pull in (("Specification", self.spec_pull), ("Plan", self.plan_pull)):
            if pull:
                lines.append(f"{title} pull request: #{pull['number']}, {pull['state']}, {pull['url']}")
        if self.unchecked:
            lines.append(f"Checklist items not yet checked: {self.unchecked}.")
        return " ".join(lines)


def pick(pulls):
    """Return the pull request that speaks for a branch: a merged one, else an open one, else the latest closed."""
    pulls = list(pulls or ())
    for state in (MERGED, OPEN, CLOSED):
        found = [pull for pull in pulls if pull.get("state") == state]
        if found:
            return max(found, key=lambda pull: pull.get("number") or 0)
    return None

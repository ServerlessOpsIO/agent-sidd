"""Unit tests for where a feature stands and for the gate between its phases."""

import pytest

from common.workspace import status as st


def test_a_phase_s_branch_is_the_phase_and_the_spec_directory_s_name():
    assert st.branch_name("spec", "001-facilitator-persona") == "spec/001-facilitator-persona"
    assert st.branch_name("plan", "001-facilitator-persona") == "plan/001-facilitator-persona"
    with pytest.raises(ValueError):
        st.branch_name("feature", "001-facilitator-persona")


# --- the gate -----------------------------------------------------------------


def test_the_gate_is_open_only_when_the_pull_request_is_merged():
    assert st.gate(st.MERGED) == (True, "The specification's pull request is merged.")


@pytest.mark.parametrize("state, said", [
    (st.OPEN, "open and not merged"),
    (st.CLOSED, "closed without being merged"),
    (None, "no pull request"),
    ("something else", "no pull request"),
])
def test_the_gate_is_shut_and_says_the_state_found(state, said):
    is_open, sentence = st.gate(state)
    assert is_open is False and said in sentence


def test_a_pull_request_that_is_only_closed_does_not_open_the_gate():
    """GitHub reports a merged pull request as closed too, so closed alone must not count."""
    assert st.gate(st.CLOSED)[0] is False


# --- where a feature stands, one test for each row of the data model's table --


@pytest.mark.parametrize("facts, stands", [
    (dict(on_main=False, spec_branch=False, spec_pull=None, plan_branch=False, plan_pull=None), st.NOT_STARTED),
    (dict(on_main=False, spec_branch=True, spec_pull=None, plan_branch=False, plan_pull=None), st.SPEC_IN_PROGRESS),
    (dict(on_main=False, spec_branch=True, spec_pull=st.OPEN, plan_branch=False, plan_pull=None), st.SPEC_IN_REVIEW),
    (dict(on_main=False, spec_branch=True, spec_pull=st.CLOSED, plan_branch=False, plan_pull=None), st.SPEC_STOPPED),
    (dict(on_main=True, spec_branch=False, spec_pull=st.MERGED, plan_branch=False, plan_pull=None), st.READY_TO_PLAN),
    (dict(on_main=True, spec_branch=False, spec_pull=st.MERGED, plan_branch=True, plan_pull=None), st.PLAN_IN_PROGRESS),
    (dict(on_main=True, spec_branch=False, spec_pull=st.MERGED, plan_branch=True, plan_pull=st.OPEN), st.PLAN_IN_REVIEW),
    (dict(on_main=True, spec_branch=False, spec_pull=st.MERGED, plan_branch=True, plan_pull=st.CLOSED), st.PLAN_STOPPED),
    (dict(on_main=True, spec_branch=False, spec_pull=st.MERGED, plan_branch=False, plan_pull=st.MERGED), st.DONE),
])
def test_where_a_feature_stands(facts, stands):
    assert st.standing(**facts) == stands
    assert stands in st.SAID


def test_a_specification_on_the_main_branch_with_no_pull_request_is_not_ready_to_plan():
    assert st.standing(True, False, None, False, None) == st.SPEC_IN_PROGRESS


# --- the stage a session should be in -----------------------------------------


@pytest.mark.parametrize("stands, documents, stage", [
    (st.NOT_STARTED, (), "story"),
    (st.SPEC_IN_PROGRESS, (), "specify"),
    (st.SPEC_IN_PROGRESS, ("spec.md", "checklists/requirements.md"), "clarify"),
    (st.SPEC_IN_REVIEW, ("spec.md",), "spec-pr"),
    (st.SPEC_STOPPED, ("spec.md",), "spec-pr"),
    (st.READY_TO_PLAN, ("spec.md",), "plan"),
    (st.PLAN_IN_PROGRESS, ("spec.md",), "plan"),
    (st.PLAN_IN_PROGRESS, ("spec.md", "plan.md", "checklists/requirements.md"), "checklist"),
    (st.PLAN_IN_PROGRESS, ("spec.md", "plan.md", "checklists/session.md"), "tasks"),
    (st.PLAN_IN_PROGRESS, ("spec.md", "plan.md", "checklists/session.md", "tasks.md"), "analyze"),
    (st.PLAN_IN_REVIEW, ("spec.md", "plan.md", "tasks.md"), "plan-pr"),
    (st.DONE, ("spec.md", "plan.md", "tasks.md"), None),
])
def test_the_stage_that_comes_next(stands, documents, stage):
    assert st.next_stage(stands, documents) == stage


def test_every_stage_named_is_one_of_the_skill_s():
    import loader

    stages = set(loader.load_skills()["sdd"].stages)
    for stands in st.SAID:
        for documents in ((), ("spec.md",), ("spec.md", "plan.md"),
                          ("spec.md", "plan.md", "checklists/x.md"),
                          ("spec.md", "plan.md", "checklists/x.md", "tasks.md")):
            stage = st.next_stage(stands, documents)
            assert stage is None or stage in stages


# --- what is said, and which pull request speaks for a branch -----------------


def test_what_is_known_is_said_in_sentences():
    standing = st.Standing(
        name="002-export-csv", stands=st.SPEC_IN_REVIEW, documents=("spec.md",), issue=7,
        spec_pull={"number": 12, "url": "https://example.test/pull/12", "state": st.OPEN}, unchecked=3,
    )
    said = standing.said()
    assert "002-export-csv" in said and "waiting for review" in said
    assert "Issue: #7." in said and "#12, open" in said and "not yet checked: 3" in said
    assert standing.stage == "spec-pr"


def test_a_merged_pull_request_speaks_for_its_branch_over_any_other():
    pulls = [
        {"number": 3, "state": st.CLOSED}, {"number": 5, "state": st.MERGED},
        {"number": 9, "state": st.OPEN},
    ]
    assert st.pick(pulls)["number"] == 5
    assert st.pick(pulls[::2])["number"] == 9
    assert st.pick([{"number": 3, "state": st.CLOSED}, {"number": 4, "state": st.CLOSED}])["number"] == 4
    assert st.pick([]) is None

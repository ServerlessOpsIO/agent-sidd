"""Unit tests for what a skill may switch on or off: phases, a check before a
stage is entered, the facilitator's notes, and publishing."""

import copy
from types import SimpleNamespace

import pytest
import yaml

import example
from common.session import record as rec
from common.session import schema as sch
from common.session import tools
from common.session.record import Refused
from common.session.tools import Turn

GOOD = yaml.safe_load((example.SKILLS_DIR / example.SKILL / "session.yaml").read_text())
ANA = "Ana Souza"


def changed(change):
    data = copy.deepcopy(GOOD)
    change(data)
    return data


def in_two_phases(data):
    for position, stage in enumerate(data["stages"]):
        stage["phase"] = "first" if position < 3 else "second"


def skills_of(schema):
    return {"review": SimpleNamespace(schema=schema)}


def started(state, schema):
    turn = Turn(state, ANA, skills_of(schema), today="2026-12-02", agent_name="Dee")
    turn.start_session("review", "Login service")
    return turn


def stage_of(state, schema):
    return rec.load(state, skills_of(schema))["stage"]


# --- the schema ---------------------------------------------------------------


def test_a_skill_without_the_new_settings_is_as_it_was():
    schema = sch.parse(GOOD)
    assert schema.notes is True and schema.publish is True
    assert schema.phases == ()
    assert all(stage.phase == "" and stage.follows == "" for stage in schema.stages)


def test_stages_are_grouped_into_phases():
    schema = sch.parse(changed(in_two_phases))
    assert schema.phases == ("first", "second")
    assert schema.phase_of("parts") == "first" and schema.phase_of("rating") == "second"
    assert schema.first_stage_of("second") == "rating"
    assert schema.next_stage("findings") == "rating" and schema.next_stage("report") is None


def test_a_stage_may_follow_a_repository_s_skill():
    schema = sch.parse(changed(lambda d: d["stages"][1].update(follows="speckit-clarify")))
    assert schema.stage("parts").follows == "speckit-clarify"


@pytest.mark.parametrize("change, problem", [
    (lambda d: d["stages"][0].update(phase="first"), "every stage must"),
    (lambda d: [s.update(phase=p) for s, p in zip(d["stages"], "abacde")], "follow one another"),
    (lambda d: [s.update(phase="Bad Name") for s in d["stages"]], "phase is lower case"),
    (lambda d: d["stages"][0].update(follows="Not A Command"), "follows is lower case"),
    (lambda d: d.update(notes="no"), "notes must be true or false"),
    (lambda d: d.update(publish=0), "publish must be true or false"),
])
def test_a_bad_setting_is_refused_with_the_place(change, problem):
    with pytest.raises(sch.SchemaError, match=problem):
        sch.parse(changed(change))


# --- a check before a stage is entered ----------------------------------------


def closed_before(stage_name):
    def check(session, stage):
        if stage == stage_name:
            raise Refused("The gate is shut.")
    return check


def test_a_refused_stage_is_not_entered_by_completing_the_one_before(state):
    schema = sch.parse(GOOD)
    turn = started(state, schema)
    turn.before_stage.append(closed_before("parts"))
    answer = turn.complete_stage()
    assert answer == "Not done. The gate is shut."
    assert stage_of(state, schema) == "scope"
    assert rec.load(state, skills_of(schema))["stages"]["scope"] == "in_progress"


def test_a_refused_stage_is_not_entered_by_going_to_it(state):
    schema = sch.parse(GOOD)
    turn = started(state, schema)
    turn.before_stage.append(closed_before("plan"))
    assert turn.go_to_stage("plan") == "Not done. The gate is shut."
    assert stage_of(state, schema) == "scope"
    assert turn.go_to_stage("rating").startswith("Now in the rating stage")


def test_a_refused_stage_is_not_entered_by_skipping_the_one_before(state):
    schema = sch.parse(GOOD)
    turn = started(state, schema)
    turn.before_stage.append(closed_before("parts"))
    assert turn.request_change("skip_stage") == "Not done. The gate is shut."
    assert stage_of(state, schema) == "scope"


def test_a_check_that_allows_changes_nothing(state):
    schema = sch.parse(GOOD)
    turn = started(state, schema)
    seen = []
    turn.before_stage.append(lambda session, stage: seen.append(stage))
    assert "parts stage" in turn.complete_stage()
    assert seen == ["parts"] and stage_of(state, schema) == "parts"


def test_the_last_stage_has_no_stage_after_it_to_check(state):
    schema = sch.parse(GOOD)
    turn = started(state, schema)
    turn.go_to_stage("report")
    turn.before_stage.append(lambda session, stage: (_ for _ in ()).throw(Refused("never asked")))
    assert "last stage" in turn.complete_stage()


# --- the facilitator's notes --------------------------------------------------


def test_a_skill_with_notes_offers_the_tools_for_them(state):
    schema = sch.parse(GOOD)
    started(state, schema)
    offered = tools.tools_for(rec.load(state, skills_of(schema)))
    assert set(tools.NOTES_TOOLS) <= set(offered)


def test_a_skill_without_notes_offers_none_and_says_nothing_of_them(state):
    schema = sch.parse(changed(lambda d: d.update(notes=False)))
    turn = Turn(state, ANA, skills_of(schema), today="2026-12-02", agent_name="Dee")
    opening = turn.start_session("review", "Login service")
    assert "notes" not in opening
    offered = tools.tools_for(rec.load(state, skills_of(schema)))
    assert not set(tools.NOTES_TOOLS) & set(offered)
    assert "complete_stage" in offered and "write_document" in offered


def test_a_session_without_notes_ends_with_the_document_alone(state):
    schema = sch.parse(changed(lambda d: d.update(notes=False)))
    turn = started(state, schema)
    announced = turn.request_change("finish")
    assert "the document is about to be posted" in announced and "notes" not in announced
    session = rec.load(state, skills_of(schema))
    session.next_turn()
    rec.save(state, session)
    later = Turn(state, ANA, skills_of(schema), today="2026-12-02", agent_name="Dee")
    said = later.resolve_change(True)
    assert "The document is attached" in said and "notes" not in said
    assert [d["filename"] for d in later.documents] == ["review-login-service.md"]


# --- publishing ---------------------------------------------------------------


def finished(state, schema):
    turn = started(state, schema)
    turn.request_change("finish")
    session = rec.load(state, skills_of(schema))
    session.next_turn()
    rec.save(state, session)
    later = Turn(state, ANA, skills_of(schema), today="2026-12-02", agent_name="Dee")
    return later


def test_a_skill_that_turns_publishing_off_is_offered_none(state):
    import publishing

    schema = sch.parse(changed(lambda d: d.update(publish=False)))
    later = finished(state, schema)
    part = publishing.Publishing(later, SimpleNamespace(set_up=True))
    said = later.resolve_change(True)
    record = rec.load(state, skills_of(schema))
    assert record.finished
    assert part.offered(record) == () and part.lines(record) == []
    assert "pull request" not in said


def test_a_skill_that_leaves_publishing_on_is_offered_it(state):
    import publishing

    schema = sch.parse(GOOD)
    later = finished(state, schema)
    part = publishing.Publishing(later, SimpleNamespace(set_up=True))
    said = later.resolve_change(True)
    record = rec.load(state, skills_of(schema))
    assert part.offered(record) == publishing.PUBLISH_TOOLS
    assert "pull request" in said

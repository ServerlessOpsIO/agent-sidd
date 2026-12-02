"""Unit tests for the agent's skills and for how a skill is loaded.

The first part runs against every skill in src/agent/skills, whatever they are,
so it keeps passing when a skill is added, changed or replaced, and fails when
one is malformed. A new project has no skills, and then those tests have nothing
to run against. Add tests of your own skill's content at the end.
"""

import re
import shutil

import pytest

import example
import loader
import prompt
from common.session import record as rec
from common.session import tools

SKILLS = sorted(loader.SKILLS)
TOOL_NAME = re.compile(r"`((?:add|update)_[a-z0-9_]+)`")


def tool_names(skill):
    """Every tool a session of the skill can be offered."""
    made = [name for kind in skill.schema.kinds for name in (tools.add_tool(kind), tools.update_tool(kind))]
    return set(tools.STATIC_TOOLS) | set(tools.REPOSITORY_TOOLS) | set(made)


# --- every skill the agent has ------------------------------------------------


def test_an_agent_may_have_no_skills(tmp_path):
    """A new project has none: it is a conversational agent that follows its persona."""
    assert loader.load_skills(tmp_path) == {}
    assert loader.load_skills(tmp_path / "missing") == {}
    (tmp_path / "README.md").write_text("Not a skill.", encoding="utf-8")
    assert loader.load_skills(tmp_path) == {}


@pytest.mark.parametrize("name", SKILLS)
def test_a_skill_is_whole(name):
    skill = loader.SKILLS[name]
    assert skill.name == name == skill.path.name
    assert skill.description and skill.instructions.startswith("# ")
    assert len(skill.stages) >= 2
    for stage in skill.stages:
        assert skill.reference(stage).startswith("# Stage:"), stage


@pytest.mark.parametrize("name", SKILLS)
def test_a_skill_names_only_tools_that_exist(name):
    skill = loader.SKILLS[name]
    texts = {"SKILL.md": skill.instructions}
    texts.update({f"references/{stage}.md": skill.reference(stage) for stage in skill.stages})
    for where, text in texts.items():
        unknown = set(TOOL_NAME.findall(text)) - tool_names(skill)
        assert not unknown, f"{where} names {sorted(unknown)}, which the skill's session.yaml does not make"


@pytest.mark.parametrize("name", SKILLS)
def test_a_stage_s_reference_names_only_tools_offered_in_that_stage(name):
    skill = loader.SKILLS[name]
    every = {tool for kind in skill.schema.kinds for tool in (tools.add_tool(kind), tools.update_tool(kind))}
    for stage in skill.schema.stages:
        offered = {tool for kind in stage.records for tool in (tools.add_tool(kind), tools.update_tool(kind))}
        offered |= {tools.update_tool(kind) for kind in stage.fills}
        named = set(TOOL_NAME.findall(skill.reference(stage.name))) & every
        assert named <= offered, f"references/{stage.name}.md names {sorted(named - offered)}"


@pytest.mark.parametrize("name", SKILLS)
def test_a_skill_does_not_say_who_the_agent_is(name):
    skill = loader.SKILLS[name]
    assert prompt.AGENT_NAME not in skill.instructions


def test_the_shared_guide_names_only_tools_that_exist():
    known = set(tools.STATIC_TOOLS) | set(tools.REPOSITORY_TOOLS)
    words = set(rec.NOTE_KINDS) | set(rec.FINDING_KINDS) | set(rec.CHANGES)
    named = set(re.findall(r"`([a-z]+_[a-z_]+)`", prompt.GUIDE)) - words
    assert named <= known, sorted(named - known)


# --- how a skill is loaded ----------------------------------------------------


@pytest.fixture
def copy(tmp_path):
    """A copy of the tests' skills folder that a test may damage."""
    target = tmp_path / "skills"
    shutil.copytree(example.SKILLS_DIR, target)
    return target


def test_a_skill_loads_with_its_schema_and_its_stages(copy):
    skill = loader.load_skills(copy)[example.SKILL]
    assert skill.stages == ("scope", "parts", "findings", "rating", "plan", "report")
    assert skill.schema.document_title == "Review"
    assert skill.description == "A skill the unit tests use. It reviews a system in six stages."
    assert skill.reference("rating") == "# Stage: rating\n\nThe guidance for the rating stage."


@pytest.mark.parametrize("stage", ["scope", "report"])
def test_removing_a_stage_s_reference_stops_the_agent_starting(copy, stage):
    (copy / example.SKILL / "references" / f"{stage}.md").unlink()
    with pytest.raises(loader.SkillError, match=f"no references/{stage}.md"):
        loader.load_skills(copy)


def test_a_skill_without_a_session_file_does_not_load(copy):
    (copy / example.SKILL / "session.yaml").unlink()
    with pytest.raises(loader.SkillError, match="session.yaml: no session.yaml"):
        loader.load_skills(copy)


def test_a_bad_session_file_says_where(copy):
    path = copy / example.SKILL / "session.yaml"
    path.write_text(path.read_text().replace("prefix: FX", "prefix: F"), encoding="utf-8")
    with pytest.raises(loader.SkillError, match="test-review: session.yaml: records.fix.prefix: F is used twice"):
        loader.load_skills(copy)


def test_a_skill_without_its_source_does_not_load(copy):
    (copy / example.SKILL / "SOURCE.md").unlink()
    with pytest.raises(loader.SkillError, match="SOURCE.md"):
        loader.load_skills(copy)


def test_a_source_that_names_no_licence_does_not_load(copy):
    (copy / example.SKILL / "SOURCE.md").write_text("# Source\n\nWritten here.\n", encoding="utf-8")
    with pytest.raises(loader.SkillError, match="names no licence"):
        loader.load_skills(copy)


@pytest.mark.parametrize("content", ["", "no front matter here", "---\nname: test-review\n---\n"])
def test_a_malformed_skill_file_does_not_load(copy, content):
    (copy / example.SKILL / "SKILL.md").write_text(content, encoding="utf-8")
    with pytest.raises(loader.SkillError):
        loader.load_skills(copy)


def test_a_skill_whose_name_is_not_its_folder_s_does_not_load(copy):
    (copy / example.SKILL).rename(copy / "another-name")
    with pytest.raises(loader.SkillError):
        loader.load_skills(copy)


def test_folders_that_begin_with_a_dot_or_an_underscore_are_not_skills(copy):
    (copy / "_drafts").mkdir()
    (copy / ".hidden").mkdir()
    assert list(loader.load_skills(copy)) == [example.SKILL]


# --- this agent's own skills --------------------------------------------------
# Tests of what your skills must say go here: one for each rule a skill must keep,
# looking for a phrase, so that a rule cannot be edited out unnoticed. For example:
#
#     def test_my_skill_keeps_the_work_with_the_participants():
#         skill = loader.SKILLS["my-skill"]
#         assert "DO NOT propose an option" in skill.instructions


# What the SDD skill must say. See specs/002-sdd-session-skill/contracts/skill.md. Each
# phrase is on one line of the file it is looked for in.

SDD = loader.SKILLS.get("sdd")

SDD_MUST_SAY = [
    "one feature of one repository",
    "Each phase ends in a pull request that the user reviews and merges",
    "It starts only once the specification's pull",
    "**The user states the scope and the acceptance criteria.**",
    "DO NOT supply",
    "**You may propose the problem, the solution and the dependencies**",
    "Here this skill differs from the general rule",
    "**What Spec Kit writes is a proposal.**",
    "give the",
    "the alternatives, and what each costs",
    "say\n  what you chose and that the user can change it",
    "**One decision at a time.**",
    "Record the user's choice, not your recommendation",
    "**Asked to explain a decision further**",
    "**Say what you did.**",
    "**A step that failed is reported as failed.**",
    "**Never skip a step of your own accord.**",
    "**Nothing is merged from here.**",
    "DO NOT rely on what you remember of an earlier conversation",
    "Implementing the feature is not part of a session, and neither is a project constitution",
    "Say what you found, before doing anything else",
    "Asked to start on another feature while one is\nin progress, say that this leaves the first",
    "Leaving it closes nothing and deletes nothing on GitHub",
]

SDD_STAGES_MUST_SAY = {
    "story": [
        "read only what describes the project",
        "Keep it a conversation, not a list of questions",
        "**Reflect back**", "**Bring in**", "**Take the components in whatever order**",
        "**End a reply with one thing**",
        "state it as a fact\nand name the file",
        "DO NOT put forward a scope item or a criterion",
        "Read the whole story back",
        "Say what confirming will create in the repository: a branch, an issue, and later a pull\n   request",
        "Run nothing and\ncreate nothing until the user confirms, in a message after the read-back",
        "**in the same reply as the\nread-back**", "**Ask for confirmation\nonce.**",
    ],
    "specify": [
        "Say that **it is a proposal**", "Open the issue", "Start nothing\n   else while it runs",
        "ask whether to run it\nagain or to keep what is there",
    ],
    "clarify": [
        "**one at a time**", "why\n   it matters", "the one you recommend and why",
        "Never show the questions\n   still to come", "as the repository's\n   skill directs",
        "ask whether the user is\nsatisfied or wants another pass", "Run another only if they ask",
        "The issue's body is left as it was",
    ],
    "spec-pr": [
        "Open the pull request", "Comment on the issue", "what changed from the user story",
        "Plan phase starts once the pull request is merged",
        "DO NOT complete this stage until the user asks to plan",
    ],
    "plan": [
        "DO NOT take the user's word\nthat it is merged", "Then wait",
        "**it is a proposal**", "Correct the\n   specification only as they decide",
    ],
    "checklist": ["every item is\n   left unchecked", "they are the user's to approve"],
    "tasks": ["the\n   list is a proposal"],
    "analyze": [
        "It changes nothing", "**needs the user's decision** when resolving it changes what is built",
        "**is a fix** when an earlier decision of the user's",
        "**one at a time**", "each with the reason it has one answer",
        "**Change nothing because of a finding until the user says to.**",
        "Run it again only if they ask",
    ],
    "review": [
        "**Ask the\n   user to approve them.**", "**one by one**",
        "DO NOT check an item on\n   your own judgement alone",
        "If the checklist step was skipped there is nothing to review",
    ],
    "plan-pr": [
        "Open the pull request", "Comment on the issue",
        "implementing the feature is not done here",
    ],
}


@pytest.mark.skipif(SDD is None, reason="the agent has no sdd skill")
@pytest.mark.parametrize("phrase", SDD_MUST_SAY)
def test_the_sdd_skill_keeps_each_of_its_rules(phrase):
    assert phrase in SDD.instructions


@pytest.mark.skipif(SDD is None, reason="the agent has no sdd skill")
@pytest.mark.parametrize("stage, phrase", [
    (stage, phrase) for stage, phrases in SDD_STAGES_MUST_SAY.items() for phrase in phrases])
def test_each_sdd_stage_s_guidance_keeps_its_rules(stage, phrase):
    assert phrase in SDD.reference(stage), f"references/{stage}.md"


@pytest.mark.skipif(SDD is None, reason="the agent has no sdd skill")
def test_the_sdd_skill_is_shaped_as_its_contract_says():
    schema = SDD.schema
    assert SDD.stages == ("story", "specify", "clarify", "spec-pr", "plan", "checklist", "tasks",
                          "analyze", "review", "plan-pr")
    assert schema.phases == ("spec", "plan") and schema.first_stage_of("plan") == "plan"
    assert schema.notes is False and schema.publish is False
    assert {stage.name: stage.follows for stage in schema.stages if stage.follows} == {
        "clarify": "clarify", "analyze": "analyze", "review": "checklist"}
    assert set(schema.kinds) == {"sentence", "problem", "solution", "scope", "dependency",
                                 "criterion", "decision", "question", "finding"}
    assert schema.stage("story").records == ("sentence", "problem", "solution", "scope",
                                             "dependency", "criterion", "decision")
    assert all("decision" in stage.records for stage in schema.stages)
    for kind in ("scope", "criterion"):
        assert "never one you proposed" in schema.kinds[kind].description.lower()


@pytest.mark.skipif(SDD is None, reason="the agent has no sdd skill")
def test_the_sdd_skill_s_opening_says_what_a_session_is():
    opening = " ".join(SDD.schema.opening)
    assert "each ending in a pull request" in opening
    assert "starts only once the Spec pull request is merged" in opening
    assert "is a proposal" in opening


@pytest.mark.skipif(SDD is None, reason="the agent has no sdd skill")
def test_the_sdd_skill_credits_spec_kit_and_says_what_it_leaves_out():
    source = (SDD.path / "SOURCE.md").read_text(encoding="utf-8")
    assert "GitHub Spec Kit" in source and "https://github.com/github/spec-kit" in source
    assert "Implement phase" in source and "constitution" in source

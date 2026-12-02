"""Finding a repository's Spec Kit skills, naming features and reading checklists."""

import json
from pathlib import Path

import pytest

from common.workspace import speckit
from common.workspace.speckit import Item, NotSetUp

ROOT = Path(__file__).resolve().parents[2]


def from_disk(path):
    file = ROOT / path
    return file.read_text(encoding="utf-8") if file.is_file() else None


def on_disk(path):
    return (ROOT / path).is_file()


def layout(skill_path="{dir}/speckit.{command}.md", integration="copilot", settings=None, drop=()):
    """A made-up repository as a dict of path to text."""
    paths = {
        command: skill_path.format(command=command, dir=".tool/commands")
        for command in speckit.COMMANDS if command not in drop
    }
    files = {path: f"Do {command}.\n\n$ARGUMENTS\n" for command, path in paths.items()}
    files[".specify/integration.json"] = json.dumps(
        settings if settings is not None else {"integration": integration}
    )
    files[f".specify/integrations/{integration}.manifest.json"] = json.dumps(
        {"integration": integration, "files": {path: "hash" for path in paths.values()}}
    )
    files[".specify/scripts/bash/common.sh"] = "#!/bin/sh\n"
    return files


def find(files):
    return speckit.find(files.get, lambda path: path in files)


def refusal(files):
    with pytest.raises(NotSetUp) as raised:
        find(files)
    message = str(raised.value)
    assert message and not message.startswith("/") and str(ROOT) not in message
    return message


# --- find: this repository ---------------------------------------------------

def test_find_reads_this_repository():
    found = speckit.find(from_disk, on_disk)
    assert found.integration == "claude"
    assert found.specs_dir == "specs"
    assert found.skills == {
        command: f".claude/skills/speckit-{command}/SKILL.md" for command in speckit.COMMANDS
    }
    for path in found.skills.values():
        assert on_disk(path)


def test_this_repositorys_skills_take_arguments():
    found = speckit.find(from_disk, on_disk)
    for path in found.skills.values():
        text = speckit.skill_instructions(from_disk(path))
        assert "$ARGUMENTS" in text
        assert "$ARGUMENTS" not in speckit.with_arguments(text, "export as CSV")


# --- find: other layouts -----------------------------------------------------

def test_find_copilot_layout():
    files = layout(".github/prompts/speckit.{command}.prompt.md")
    found = find(files)
    assert found.integration == "copilot"
    assert found.skills["plan"] == ".github/prompts/speckit.plan.prompt.md"
    assert set(found.skills) == set(speckit.COMMANDS)


def test_find_gemini_layout():
    found = find(layout(".gemini/commands/speckit.{command}.toml", integration="gemini"))
    assert found.skills["clarify"] == ".gemini/commands/speckit.clarify.toml"


def test_find_matches_whatever_the_case():
    found = find(layout(".Tool/Skills/SpecKit-{command}/Skill.MD"))
    assert found.skills["tasks"] == ".Tool/Skills/SpecKit-tasks/Skill.MD"


def test_find_prefers_the_skill_file_in_a_skill_directory():
    files = layout(".claude/skills/speckit-{command}/SKILL.md")
    extra = ".claude/skills/speckit-plan/A.md"
    files[extra] = "notes"
    manifest = ".specify/integrations/copilot.manifest.json"
    listed = json.loads(files[manifest])
    listed["files"] = {extra: "hash", **listed["files"]}
    files[manifest] = json.dumps(listed)
    assert find(files).skills["plan"] == ".claude/skills/speckit-plan/SKILL.md"


def test_find_does_not_take_a_longer_name():
    files = layout(".claude/skills/speckit-{command}/SKILL.md", drop=("plan",))
    manifest = ".specify/integrations/copilot.manifest.json"
    listed = json.loads(files[manifest])
    for path in (".claude/skills/speckit-planning/SKILL.md", ".github/prompts/speckit.planning.prompt.md",
                 ".claude/skills/my-speckit-plan/SKILL.md"):
        listed["files"][path] = "hash"
        files[path] = "other"
    files[manifest] = json.dumps(listed)
    message = refusal(files)
    assert "plan" in message and "copilot" in message
    assert "clarify" not in message


def test_find_prefers_the_exact_name_when_both_are_listed():
    files = layout(".claude/skills/speckit-{command}/SKILL.md")
    manifest = ".specify/integrations/copilot.manifest.json"
    listed = json.loads(files[manifest])
    listed["files"] = {".claude/skills/speckit-planning/SKILL.md": "hash", **listed["files"]}
    files[".claude/skills/speckit-planning/SKILL.md"] = "other"
    files[manifest] = json.dumps(listed)
    assert find(files).skills["plan"] == ".claude/skills/speckit-plan/SKILL.md"


@pytest.mark.parametrize("settings", [
    {"default_integration": "copilot"},
    {"installed_integrations": ["copilot"]},
    {"integration": "", "default_integration": "copilot"},
    {"integration": "copilot", "integration_settings": {"copilot": {"script": "sh"}}},
    {"integration": "copilot", "integration_settings": {"copilot": {}}},
    {"integration": "copilot", "integration_settings": {"other": {"script": "ps"}}},
])
def test_find_works_out_the_integration(settings):
    assert find(layout(settings=settings)).integration == "copilot"


def test_find_uses_the_named_integration_of_several():
    files = layout(settings={"integration": "copilot", "installed_integrations": ["claude", "copilot"]})
    files[".specify/integrations/claude.manifest.json"] = json.dumps({"files": {}})
    assert find(files).integration == "copilot"


# --- find: refusals ----------------------------------------------------------

def test_no_spec_kit():
    assert ".specify/integration.json" in refusal({})


@pytest.mark.parametrize("settings", [
    {},
    {"installed_integrations": ["claude", "copilot"]},
    {"integration": "../../etc/passwd"},
    {"integration": 7},
])
def test_no_integration_named(settings):
    assert "which coding agent" in refusal(layout(settings=settings))


def test_powershell_is_declined():
    settings = {"integration": "copilot", "integration_settings": {"copilot": {"script": "ps"}}}
    message = refusal(layout(settings=settings))
    assert "shell scripts" in message and "ps" in message


def test_missing_manifest():
    files = layout()
    del files[".specify/integrations/copilot.manifest.json"]
    message = refusal(files)
    assert ".specify/integrations/copilot.manifest.json" in message and "copilot" in message


def test_missing_commands_are_named():
    message = refusal(layout(drop=("checklist", "analyze")))
    assert "checklist" in message and "analyze" in message and "copilot" in message
    assert "specify," not in message


def test_a_listed_file_that_is_not_there_is_missing():
    files = layout()
    del files[".tool/commands/speckit.tasks.md"]
    assert "tasks" in refusal(files)


def test_paths_outside_the_repository_are_not_taken():
    files = layout(drop=("plan",))
    manifest = ".specify/integrations/copilot.manifest.json"
    listed = json.loads(files[manifest])
    for path in ("../other/speckit.plan.md", "/etc/speckit.plan.md"):
        listed["files"][path] = "hash"
        files[path] = "other"
    files[manifest] = json.dumps(listed)
    assert "plan" in refusal(files)


@pytest.mark.parametrize("path", [
    ".specify/integration.json",
    ".specify/integrations/copilot.manifest.json",
])
@pytest.mark.parametrize("text", ["{not json", "[1, 2]", "", "null"])
def test_malformed_json(path, text):
    files = layout()
    files[path] = text
    assert path in refusal(files)


def test_manifest_without_files():
    files = layout()
    files[".specify/integrations/copilot.manifest.json"] = json.dumps({"files": "none"})
    assert "lists no installed files" in refusal(files)


def test_missing_shell_scripts():
    files = layout()
    del files[".specify/scripts/bash/common.sh"]
    assert ".specify/scripts/bash/common.sh" in refusal(files)


# --- skill text --------------------------------------------------------------

def test_skill_instructions_are_the_file_stripped():
    assert speckit.skill_instructions("\n---\nname: x\n---\n\nBody\n\n") == "---\nname: x\n---\n\nBody"
    assert speckit.skill_instructions('prompt = """\nDo it\n"""\n') == 'prompt = """\nDo it\n"""'


def test_with_arguments_replaces_every_placeholder():
    text = "A $ARGUMENTS B {{args}} C $ARGUMENTS"
    assert speckit.with_arguments(text, "x") == "A x B x C x"


def test_with_arguments_takes_the_input_as_it_is():
    assert speckit.with_arguments("Say: $ARGUMENTS", r"\1 {{args}} $ARGUMENTS \g<0>") == (
        r"Say: \1 {{args}} $ARGUMENTS \g<0>"
    )


def test_with_arguments_appends_when_there_is_no_placeholder():
    assert speckit.with_arguments("Do it.", "x") == "Do it.\n\n## User Input\n\nx"


# --- names -------------------------------------------------------------------

@pytest.mark.parametrize("name", [
    "export-csv", "sdd-session-skill", "a-b", "oauth2-login", "one-two-three-four-five",
    "a" * 19 + "-" + "b" * 20,
])
def test_valid_short_names(name):
    assert speckit.valid_short_name(name)


@pytest.mark.parametrize("name", [
    "export", "Export-csv", "export_csv", "export--csv", "-export-csv", "export-csv-",
    "2fa-login", "export csv", "one-two-three-four-five-six", "a" * 20 + "-" + "b" * 20,
    "export-csv\n", "", None, 7, "export-csv/..", "expért-csv",
])
def test_invalid_short_names(name):
    assert not speckit.valid_short_name(name)


@pytest.mark.parametrize("names, number", [
    ([], "001"),
    (["001-facilitator-persona", "002-sdd-session-skill"], "003"),
    (["002-b", "010-a", "001-c"], "011"),
    (["001-a", "001-a", "README.md", "notes", "12", "-3-x", "x-004-y"], "002"),
    (["999-a"], "1000"),
    (["1000-a"], "1001"),
    (["007-a", "7-b"], "008"),
])
def test_next_number(names, number):
    assert speckit.next_number(names) == number


def test_next_number_takes_any_iterable():
    assert speckit.next_number(name for name in ("001-a",)) == "002"


def test_directory_name_and_feature_number():
    assert speckit.directory_name("003", "export-csv") == "003-export-csv"
    assert speckit.feature_number("003-export-csv") == "003"
    assert speckit.feature_number("1000-a") == "1000"
    assert speckit.feature_number("export-csv") is None
    assert speckit.feature_number("003") is None
    assert speckit.feature_number(speckit.directory_name(speckit.next_number([]), "a-b")) == "001"


# --- checklists --------------------------------------------------------------

CHECKLIST = """# Checklist

- [ ] CHK001 First thing [Gap]
- [x] CHK002 Second thing
  * [X] CHK003 Nested, starred
- [ ] No identifier here
- [] not a box
- [y] not a box either
-[ ] no space after the bullet

```markdown
- [ ] CHK900 inside a fence
```

~~~~
- [ ] CHK901 inside a tilde fence
```
- [ ] CHK902 still inside
~~~~

- [ ] CHK001 the same identifier again
- [ ]
Text with - [ ] in the middle
"""


def test_checklist_items():
    assert speckit.checklist_items(CHECKLIST) == [
        Item("CHK001", "CHK001 First thing [Gap]", False, 3),
        Item("CHK002", "CHK002 Second thing", True, 4),
        Item("CHK003", "CHK003 Nested, starred", True, 5),
        Item("L6", "No identifier here", False, 6),
        Item("L21", "CHK001 the same identifier again", False, 21),
        Item("L22", "", False, 22),
    ]


def test_checklist_with_nothing_in_it():
    assert speckit.checklist_items("") == []
    assert speckit.checklist_items("# Title\n\nWords.\n") == []


def test_an_unclosed_fence_hides_the_rest():
    assert speckit.checklist_items("```\n- [ ] CHK001 a\n") == []


@pytest.mark.parametrize("item_id, line", [("CHK001", 3), ("L6", 6), ("L21", 21), ("L3", 3)])
def test_check_item_changes_one_line(item_id, line):
    changed = speckit.check_item(CHECKLIST, item_id)
    before, after = CHECKLIST.split("\n"), changed.split("\n")
    assert len(before) == len(after)
    assert [n + 1 for n, (a, b) in enumerate(zip(before, after)) if a != b] == [line]
    assert after[line - 1] == before[line - 1].replace("[ ]", "[x]", 1)


def test_check_item_refusals():
    with pytest.raises(KeyError):
        speckit.check_item(CHECKLIST, "CHK999")
    with pytest.raises(KeyError):
        speckit.check_item(CHECKLIST, "CHK900")
    with pytest.raises(KeyError):
        speckit.check_item(CHECKLIST, "L1")
    with pytest.raises(ValueError):
        speckit.check_item(CHECKLIST, "CHK002")
    with pytest.raises(ValueError):
        speckit.check_item(CHECKLIST, "CHK003")


def test_check_item_keeps_line_endings_and_odd_bytes():
    text = "- [ ] CHK001 a\r\n- [ ] CHK002 b   c\x0c\r\n\r\nno newline at the end"
    assert speckit.check_item(text, "CHK002") == (
        "- [ ] CHK001 a\r\n- [x] CHK002 b   c\x0c\r\n\r\nno newline at the end"
    )
    assert [item.id for item in speckit.checklist_items(text)] == ["CHK001", "CHK002"]


def test_a_real_checklist():
    path = "specs/002-sdd-session-skill/checklists/session.md"
    text = from_disk(path)
    items = speckit.checklist_items(text)
    assert len(items) == sum(
        line.startswith(("- [ ]", "- [x]", "- [X]")) for line in text.split("\n")
    )
    assert len(items) > 10
    assert all(item.id.startswith("CHK") for item in items)
    assert len({item.id for item in items}) == len(items)

    target = items[4]
    cleared = text.split("\n")
    cleared[target.line - 1] = cleared[target.line - 1].replace("[x]", "[ ]", 1).replace("[X]", "[ ]", 1)
    cleared = "\n".join(cleared)
    assert Item(target.id, target.text, False, target.line) in speckit.unchecked({path: cleared})[path]

    changed = speckit.check_item(cleared, target.id)
    differing = [n for n, (a, b) in enumerate(zip(cleared.split("\n"), changed.split("\n"))) if a != b]
    assert differing == [target.line - 1]
    assert len(changed) == len(cleared)
    assert changed.split("\n")[target.line - 1].startswith(f"- [x] {target.id} ")
    if target.checked:
        assert changed.replace("[X]", "[x]") == text.replace("[X]", "[x]")


def test_every_real_checklist_reads():
    files = sorted((ROOT / "specs").glob("*/checklists/*.md"))
    assert files
    for file in files:
        assert speckit.checklist_items(file.read_text(encoding="utf-8")), file.name


def test_unchecked():
    files = {
        "checklists/a.md": "- [x] CHK001 done\n- [ ] CHK002 not done\n- [ ] CHK003 nor this\n",
        "checklists/b.md": "- [x] CHK001 done\n",
        "checklists/c.md": "# Nothing\n",
    }
    assert speckit.unchecked(files) == {
        "checklists/a.md": [
            Item("CHK002", "CHK002 not done", False, 2),
            Item("CHK003", "CHK003 nor this", False, 3),
        ],
    }
    assert speckit.unchecked({}) == {}

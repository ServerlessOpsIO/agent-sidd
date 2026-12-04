"""The catalog file written for a specification."""

from pathlib import Path

import pytest
import yaml

from common.workspace import catalog

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = (ROOT / "specs/002-sdd-session-skill/catalog-info.yaml").read_text(encoding="utf-8")
ROOT_CATALOG = (ROOT / "catalog-info.yaml").read_text(encoding="utf-8")

SLUG = "ServerlessOpsIO/agent-sidd"
DIRECTORY = "002-sdd-session-skill"
TITLE = "SiDD leads a spec-driven development session"


def make(**changes):
    arguments = {
        "slug": SLUG,
        "directory_name": DIRECTORY,
        "title": TITLE,
        "description": "As a user I can do a thing",
        "spec_type": "feature",
        "issue": None,
        "root_catalog": ROOT_CATALOG,
    }
    arguments.update(changes)
    return catalog.catalog_file(**arguments)


def keys(value):
    """The keys of every mapping in a structure, in order."""
    if isinstance(value, dict):
        return [(key, keys(inner)) for key, inner in value.items()]
    if isinstance(value, list):
        return [keys(inner) for inner in value]
    return None


def test_the_example_is_reproduced():
    example = yaml.safe_load(EXAMPLE)
    text = make(description=example["metadata"]["description"], issue=7)
    made = yaml.safe_load(text)
    assert made == example
    assert keys(made) == keys(example)
    assert text.endswith("\n") and "\n---" not in text


def test_strings_that_look_like_numbers_stay_strings():
    annotations = yaml.safe_load(make(issue=7))["metadata"]["annotations"]
    assert annotations["serverlessops.io/spec-number"] == "002"
    assert annotations["serverlessops.io/spec-issue"] == "7"


def test_without_an_issue():
    made = yaml.safe_load(make())
    assert "serverlessops.io/spec-issue" not in made["metadata"]["annotations"]
    assert [link["title"] for link in made["metadata"]["links"]] == [
        "Specification", "Implementation plan",
    ]


def test_name_and_title_come_from_the_slug_and_directory():
    made = yaml.safe_load(make(slug="Some-Org/My.Repo", directory_name="1000-export-csv", title="Export"))
    metadata = made["metadata"]
    assert metadata["name"] == "my.repo-spec-1000"
    assert metadata["title"] == "1000 - Export"
    assert metadata["annotations"]["github.com/project-slug"] == "Some-Org/My.Repo"
    assert metadata["annotations"]["serverlessops.io/spec-dir"] == "specs/1000-export-csv"
    assert metadata["annotations"]["backstage.io/source-location"] == (
        "url:https://github.com/Some-Org/My.Repo/tree/main/specs/1000-export-csv/"
    )
    assert metadata["links"][0]["url"] == (
        "https://github.com/Some-Org/My.Repo/blob/main/specs/1000-export-csv/spec.md"
    )


@pytest.mark.parametrize("spec_type", ["feature", "bug", "doc"])
def test_spec_types(spec_type):
    made = yaml.safe_load(make(spec_type=spec_type))
    assert made["metadata"]["annotations"]["serverlessops.io/spec-type"] == spec_type
    assert made["spec"]["type"] == "doc-spec"


@pytest.mark.parametrize("spec_type", ["Feature", "chore", "", None])
def test_other_spec_types_are_refused(spec_type):
    with pytest.raises(ValueError):
        make(spec_type=spec_type)


def test_a_directory_without_a_number_is_refused():
    with pytest.raises(ValueError):
        make(directory_name="export-csv")


@pytest.mark.parametrize("words", [
    "Export: as CSV",
    "Export # not a comment",
    "'single' and \"double\" quotes",
    "- starts like a list",
    "{braces} [brackets] & *stars* !bang |pipe >fold",
    "@at `tick` %percent",
    "yes",
    "null",
    "123",
    "café — 日本語 \U0001f600",
    "back\\slash and trailing colon:",
    "key: value\nkind: Component",
    "x" * 500 + " " + "y" * 500,
])
def test_hostile_titles_and_descriptions_round_trip(words):
    made = yaml.safe_load(make(title=words, description=words, issue=3))
    expected = " ".join(words.split())
    assert made["metadata"]["title"] == f"002 - {expected}"
    assert made["metadata"]["description"] == expected
    assert made["kind"] == "Resource"
    assert made["metadata"]["name"] == "agent-sidd-spec-002"
    assert catalog.issue_of(make(title=words, description=words, issue=3)) == 3


def test_newlines_and_runs_of_space_are_collapsed():
    made = yaml.safe_load(make(title="  One\r\n\ttwo \n\n three  ", description="a\nb"))
    assert made["metadata"]["title"] == "002 - One two three"
    assert made["metadata"]["description"] == "a b"


# --- what is copied from the repository's own catalog file -------------------

def test_owner_system_and_component_are_copied():
    spec = yaml.safe_load(make())["spec"]
    assert spec == {
        "type": "doc-spec",
        "owner": "group:00gjdgxs1ur6lsu",
        "system": "engineering-agents",
        "dependsOn": ["component:default/agent-sidd"],
    }
    assert not catalog.omitted(ROOT_CATALOG)


def test_the_first_component_of_several_documents_is_used():
    root = (
        "apiVersion: backstage.io/v1alpha1\nkind: System\nmetadata:\n  name: a-system\n"
        "spec:\n  owner: group:systems\n"
        "---\n"
        "kind: Component\nmetadata:\n  name: first\nspec:\n  owner: team-a\n  system: plain\n"
        "---\n"
        "kind: Component\nmetadata:\n  name: second\nspec:\n  owner: team-b\n  system: other\n"
    )
    assert yaml.safe_load(make(root_catalog=root))["spec"] == {
        "type": "doc-spec",
        "owner": "team-a",
        "system": "plain",
        "dependsOn": ["component:default/first"],
    }


def test_a_component_without_owner_or_system_still_gives_the_component():
    root = "kind: Component\nmetadata:\n  name: bare\nspec:\n  type: service\n"
    assert yaml.safe_load(make(root_catalog=root))["spec"] == {
        "type": "doc-spec",
        "dependsOn": ["component:default/bare"],
    }
    assert not catalog.omitted(root)


@pytest.mark.parametrize("root", [
    None,
    "",
    "just words",
    "kind: [unclosed",
    "\tkind: Component",
    "kind: System\nmetadata:\n  name: a-system\n",
    "kind: Component\nmetadata: {}\n",
    "kind: Component\n",
    "- kind: Component\n",
    "a: &a [*a]\nkind: Component\nmetadata: 3\n",
])
def test_no_usable_root_catalog(root):
    assert catalog.omitted(root)
    assert yaml.safe_load(make(root_catalog=root))["spec"] == {"type": "doc-spec"}


# --- the issue ---------------------------------------------------------------

def test_issue_of():
    assert catalog.issue_of(EXAMPLE) == 7
    assert catalog.issue_of(make(issue=41)) == 41
    assert catalog.issue_of(make()) is None


@pytest.mark.parametrize("text", [
    "", "words", "kind: [unclosed", "- a\n- b\n", "kind: Resource\n", "metadata: 3\n",
    "metadata:\n  annotations: none\n",
    "metadata:\n  annotations:\n    serverlessops.io/spec-issue: seven\n",
    "metadata:\n  annotations:\n    serverlessops.io/spec-issue: \"\"\n",
    "metadata:\n  annotations:\n    serverlessops.io/spec-issue: -3\n",
])
def test_issue_of_text_that_records_none(text):
    assert catalog.issue_of(text) is None


def test_issue_of_reads_an_unquoted_number():
    assert catalog.issue_of("metadata:\n  annotations:\n    serverlessops.io/spec-issue: 12\n") == 12


def test_set_issue_adds_what_catalog_file_would_have_written():
    assert catalog.set_issue(make(), 7) == make(issue=7)


def test_set_issue_on_the_example_changes_only_the_issue():
    changed = yaml.safe_load(catalog.set_issue(EXAMPLE, 19))
    expected = yaml.safe_load(EXAMPLE)
    expected["metadata"]["annotations"]["serverlessops.io/spec-issue"] = "19"
    expected["metadata"]["links"][2]["url"] = "https://github.com/ServerlessOpsIO/agent-sidd/issues/19"
    assert changed == expected
    assert keys(changed) == keys(expected)


def test_set_issue_replaces_and_does_not_repeat():
    text = catalog.set_issue(catalog.set_issue(make(issue=7), 8), 9)
    assert text == make(issue=9)
    assert catalog.issue_of(text) == 9
    assert text.count("Spec tracking issue") == 1


def test_set_issue_keeps_hostile_words():
    words = "Export: as CSV # \"quoted\" 'too'"
    made = yaml.safe_load(catalog.set_issue(make(title=words, description=words), 5))
    assert made["metadata"]["title"] == f"002 - {words}"
    assert made["metadata"]["description"] == words


@pytest.mark.parametrize("issue", [0, -1, "7", None, True, 1.5])
def test_set_issue_refuses_what_is_not_an_issue_number(issue):
    with pytest.raises(ValueError):
        catalog.set_issue(make(), issue)
    if issue is not None:
        with pytest.raises(ValueError):
            make(issue=issue)


@pytest.mark.parametrize("text", ["", "kind: [unclosed", "kind: Resource\n",
                                  "metadata:\n  annotations:\n    a: b\n"])
def test_set_issue_refuses_text_it_cannot_use(text):
    with pytest.raises(ValueError):
        catalog.set_issue(text, 7)


def test_what_a_catalog_file_says_of_its_feature():
    text = catalog.catalog_file("Org/shop", "011-us-profile", "Use a US profile", "As a developer...",
                                "bug", issue=33)
    assert catalog.about(text) == {"title": "Use a US profile", "type": "bug"}
    assert catalog.about("not: [yaml") == {"title": None, "type": None}
    assert catalog.about("") == {"title": None, "type": None}

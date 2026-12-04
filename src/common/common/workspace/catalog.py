"""The catalog file that describes a specification to Backstage.

Each feature's directory under specs/ has a catalog-info.yaml. It names the
specification, links to its documents and its tracking issue, and says which
component it belongs to. The file has one right form, so it is written here by
code and not by a model.

The owner, the system and the component a specification depends on are copied
from the repository's own catalog-info.yaml. When the repository has none that
can be used, those three are left out.

This module works on text. It reads and writes no file, and logs nothing.
"""

import re

import yaml

SPEC_TYPES = ("feature", "bug", "doc")

ISSUE_ANNOTATION = "serverlessops.io/spec-issue"
ISSUE_LINK_TITLE = "Spec tracking issue"

_SLUG_ANNOTATION = "github.com/project-slug"
_NUMBER_ANNOTATION = "serverlessops.io/spec-number"
_GITHUB = "https://github.com"
_NUMBER = re.compile(r"(\d+)-")


def catalog_file(slug, directory_name, title, description, spec_type, issue=None, root_catalog=None):
    """The text of a specification's catalog-info.yaml."""
    if spec_type not in SPEC_TYPES:
        raise ValueError(f"spec_type must be one of {', '.join(SPEC_TYPES)}")
    numbered = _NUMBER.match(directory_name)
    if not numbered:
        raise ValueError("directory_name must start with the feature's number and a hyphen")
    number = numbered.group(1)
    repository = slug.split("/")[-1].lower()
    directory = f"specs/{directory_name}"
    blob = f"{_GITHUB}/{slug}/blob/main/{directory}"
    entity = {
        "apiVersion": "backstage.io/v1alpha1",
        "kind": "Resource",
        "metadata": {
            "name": f"{repository}-spec-{number}",
            "title": f"{number} - {_one_line(title)}",
            "description": _one_line(description),
            "annotations": {
                _SLUG_ANNOTATION: slug,
                "serverlessops.io/spec-dir": directory,
                _NUMBER_ANNOTATION: number,
                "serverlessops.io/spec-type": spec_type,
                "backstage.io/source-location": f"url:{_GITHUB}/{slug}/tree/main/{directory}/",
                "backstage.io/techdocs-ref": "dir:.",
            },
            "tags": ["speckit"],
            "links": [
                {"url": f"{blob}/spec.md", "title": "Specification", "icon": "docs"},
                {"url": f"{blob}/plan.md", "title": "Implementation plan", "icon": "docs"},
            ],
        },
        "spec": {"type": "doc-spec", **_belongs_to(root_catalog)},
    }
    if issue is not None:
        _record_issue(entity, issue)
    return _dump(entity)


def omitted(root_catalog):
    """Whether catalog_file would leave out owner, system and dependsOn."""
    return not _belongs_to(root_catalog)


def set_issue(text, issue):
    """The catalog text with the issue's annotation and link added or replaced."""
    entity = _load(text)
    if entity is None:
        raise ValueError("the catalog file could not be read")
    _record_issue(entity, issue)
    return _dump(entity)


def issue_of(text):
    """The issue number a catalog file records, or None."""
    entity = _load(text)
    if entity is None:
        return None
    value = str(entity["metadata"]["annotations"].get(ISSUE_ANNOTATION, "")).strip()
    return int(value) if value.isascii() and value.isdigit() else None


def about(text):
    """What a catalog file says of its feature: {"title", "type"}, each None when it is not there.

    The title is given without the number it is filed under, so "011 - Use a
    US profile" is "Use a US profile". For a session that picks a feature up
    from the repository and so was never told either.
    """
    entity = _load(text)
    if entity is None:
        return {"title": None, "type": None}
    title = _one_line(entity["metadata"].get("title") or "")
    number, dash, rest = title.partition(" - ")
    if dash and number.strip().isdigit():
        title = rest.strip()
    kind = str(entity["metadata"]["annotations"].get("serverlessops.io/spec-type", "")).strip()
    return {"title": title or None, "type": kind if kind in SPEC_TYPES else None}


def _one_line(words):
    return " ".join(str(words).split())


def _dump(entity):
    return yaml.safe_dump(
        entity, sort_keys=False, default_flow_style=False, allow_unicode=True, width=10000
    )


def _load(text):
    """A catalog file as a dict with metadata and annotations, or None."""
    try:
        entity = yaml.safe_load(text)
    except (yaml.YAMLError, AttributeError, TypeError):
        return None
    if not isinstance(entity, dict):
        return None
    metadata = entity.get("metadata")
    if not isinstance(metadata, dict) or not isinstance(metadata.get("annotations"), dict):
        return None
    return entity


def _record_issue(entity, issue):
    """Put the issue in an entity's annotations and links, in their usual places."""
    if isinstance(issue, bool) or not isinstance(issue, int) or issue < 1:
        raise ValueError("issue must be a positive whole number")
    metadata = entity["metadata"]
    metadata["annotations"] = _placed_after(
        metadata["annotations"], _NUMBER_ANNOTATION, ISSUE_ANNOTATION, str(issue)
    )
    slug = metadata["annotations"].get(_SLUG_ANNOTATION)
    if not isinstance(slug, str) or not slug:
        raise ValueError(f"the catalog file has no {_SLUG_ANNOTATION} annotation")
    link = {"url": f"{_GITHUB}/{slug}/issues/{issue}", "title": ISSUE_LINK_TITLE, "icon": "github"}
    links = metadata.get("links")
    links = list(links) if isinstance(links, list) else []
    for index, existing in enumerate(links):
        if isinstance(existing, dict) and existing.get("title") == ISSUE_LINK_TITLE:
            links[index] = link
            break
    else:
        links.append(link)
    metadata["links"] = links


def _placed_after(mapping, before, key, value):
    """A copy of a mapping with key set: where it was, else after `before`, else last."""
    if key in mapping:
        return {**mapping, key: value}
    placed = {}
    for name, existing in mapping.items():
        placed[name] = existing
        if name == before:
            placed[key] = value
    placed[key] = value
    return placed


def _belongs_to(root_catalog):
    """The owner, system and dependsOn taken from the repository's own catalog file."""
    component = _component(root_catalog)
    if component is None:
        return {}
    spec = component.get("spec") if isinstance(component.get("spec"), dict) else {}
    belongs = {}
    owner = spec.get("owner")
    if isinstance(owner, str) and owner.strip():
        belongs["owner"] = owner.strip()
    system = spec.get("system")
    if isinstance(system, str) and system.strip().removeprefix("system:"):
        belongs["system"] = system.strip().removeprefix("system:")
    belongs["dependsOn"] = [f"component:default/{component['metadata']['name'].strip()}"]
    return belongs


def _component(root_catalog):
    """The first named Component in a catalog file's text, or None."""
    if not isinstance(root_catalog, str):
        return None
    try:
        documents = list(yaml.safe_load_all(root_catalog))
    except (yaml.YAMLError, AttributeError, TypeError):
        return None
    for document in documents:
        if not isinstance(document, dict) or document.get("kind") != "Component":
            continue
        metadata = document.get("metadata")
        name = metadata.get("name") if isinstance(metadata, dict) else None
        return document if isinstance(name, str) and name.strip() else None
    return None

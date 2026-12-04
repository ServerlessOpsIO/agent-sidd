"""What Spec Kit put in a repository, and the small rules that go with it.

A repository set up with GitHub Spec Kit keeps a record of what was installed:
.specify/integration.json names the coding agent it was set up for, and
.specify/integrations/<name>.manifest.json lists every file installed for that
agent. This module reads those two files to find the skill file for each
command a session runs, whatever layout the integration uses.

It also holds the rules for naming a feature's directory under specs/, and for
reading and checking the items of a checklist.

Everything here is a function over text. Files are read through two functions
the caller gives, so they can come from a working tree or from a git ref. This
module runs no command, knows nothing of the agent, and logs nothing.
"""

import json
import re
from dataclasses import dataclass

# The Spec Kit commands a session runs.
COMMANDS = ("specify", "clarify", "plan", "checklist", "tasks", "analyze")

SPECS_DIR = "specs"

_SETTINGS_FILE = ".specify/integration.json"
_MANIFEST_FILE = ".specify/integrations/{}.manifest.json"
_SCRIPTS_FILE = ".specify/scripts/bash/common.sh"

_INTEGRATION = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,60}\Z")
_PLACEHOLDER = re.compile(r"\$ARGUMENTS|\{\{args\}\}")

# 2 to 5 lower-case words of letters and digits joined by single hyphens, at
# most 40 characters, starting with a letter.
SHORT_NAME = re.compile(r"(?=.{1,40}\Z)[a-z][a-z0-9]*(?:-[a-z0-9]+){1,4}\Z")

_NUMBERED = re.compile(r"(\d+)-")
_ITEM = re.compile(r"^(\s*[-*+]\s+\[)([ xX])(\])(?:[ \t]+(.*))?$")
_ITEM_ID = re.compile(r"([A-Z]{1,6}\d+)\b")
_FENCE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")


class NotSetUp(Exception):
    """Spec Kit is not usable in this repository.

    The message is one or two plain sentences saying what was looked for and
    not found, fit to hand to a person.
    """


@dataclass(frozen=True)
class SpecKit:
    integration: str
    skills: dict
    specs_dir: str


def find(read, exists):
    """Find the repository's Spec Kit skills, or say why they cannot be used.

    `read(path)` gives a file's text or None when there is none, and
    `exists(path)` says whether a file is there. Paths are relative to the
    repository root.
    """
    if not exists(_SETTINGS_FILE):
        raise NotSetUp(
            f"Spec Kit is not set up in this repository: there is no {_SETTINGS_FILE}."
        )
    settings = _json_object(read(_SETTINGS_FILE), _SETTINGS_FILE)
    integration = _integration(settings)
    _require_shell(settings, integration)
    if not exists(_SCRIPTS_FILE):
        raise NotSetUp(
            f"Spec Kit's shell scripts are missing from this repository: there is no {_SCRIPTS_FILE}."
        )
    manifest_file = _MANIFEST_FILE.format(integration)
    text = read(manifest_file)
    if text is None:
        raise NotSetUp(
            f"Spec Kit is set up for {integration} in this repository, but the list of "
            f"what it installed, {manifest_file}, is not there."
        )
    paths = _manifest_paths(_json_object(text, manifest_file), manifest_file)
    skills = {}
    for command in COMMANDS:
        path = _skill_file(paths, command, exists)
        if path:
            skills[command] = path
    missing = [command for command in COMMANDS if command not in skills]
    if missing:
        raise NotSetUp(
            f"The Spec Kit files installed for {integration} in this repository have no "
            f"skill for: {', '.join(missing)}. They were looked for among the files "
            f"listed in {manifest_file}."
        )
    return SpecKit(integration=integration, skills=skills, specs_dir=SPECS_DIR)


def _json_object(text, path):
    try:
        value = json.loads(text) if text is not None else None
    except ValueError:
        value = None
    if not isinstance(value, dict):
        raise NotSetUp(f"Spec Kit's file {path} in this repository could not be read as JSON.")
    return value


def _integration(settings):
    name = settings.get("integration") or settings.get("default_integration")
    if not name:
        installed = settings.get("installed_integrations")
        if isinstance(installed, list) and len(installed) == 1:
            name = installed[0]
    if not isinstance(name, str) or not _INTEGRATION.match(name):
        raise NotSetUp(
            f"{_SETTINGS_FILE} in this repository does not say which coding agent "
            "Spec Kit was set up for."
        )
    return name


def _require_shell(settings, integration):
    every = settings.get("integration_settings")
    own = every.get(integration) if isinstance(every, dict) else None
    script = (own.get("script") if isinstance(own, dict) else None) or "sh"
    if script != "sh":
        raise NotSetUp(
            f"Spec Kit in this repository was set up with '{script}' scripts. "
            "Only shell scripts (sh) are supported."
        )


def _manifest_paths(manifest, manifest_file):
    files = manifest.get("files")
    if not isinstance(files, (dict, list)):
        raise NotSetUp(f"{manifest_file} in this repository lists no installed files.")
    paths = []
    for path in files:
        if not isinstance(path, str):
            continue
        path = path.replace("\\", "/")
        parts = path.split("/")
        if path.startswith("/") or ".." in parts or "" in parts:
            continue
        paths.append(path)
    return paths


def _skill_file(paths, command, exists):
    """The best file among `paths` whose path names the command, or None."""
    names = (f"speckit-{command}", f"speckit.{command}")
    found = []
    for path in paths:
        rank = _match(path, names)
        if rank is not None:
            found.append((rank, len(path), path))
    for _, _, path in sorted(found):
        if exists(path):
            return path
    return None


def _match(path, names):
    """How well a path names a command: lower is better, None is not at all.

    The file's own name is the best match, then a SKILL.md in a directory of
    that name, then any other file in such a directory. A name must be equal,
    so speckit-planning is not speckit-plan.
    """
    *directories, file_name = path.lower().split("/")
    if any(stem in names for stem in _stems(file_name)):
        return 0
    if any(directory in names for directory in directories):
        return 1 if file_name == "skill.md" else 2
    return None


def _stems(file_name):
    """A file's name with its endings taken off one at a time."""
    stems = [file_name]
    while "." in file_name:
        file_name = file_name.rsplit(".", 1)[0]
        stems.append(file_name)
    return stems


def skill_instructions(text):
    """The text handed to a model as the skill: the file as it is."""
    return text.strip()


def with_arguments(text, arguments):
    """Put the user's input where the skill file says it goes."""
    if _PLACEHOLDER.search(text):
        return _PLACEHOLDER.sub(lambda _: arguments, text)
    return text + "\n\n## User Input\n\n" + arguments


def valid_short_name(name):
    return isinstance(name, str) and bool(SHORT_NAME.match(name))


def next_number(directory_names):
    """The next free feature number, given the names under specs/ on every branch."""
    highest = 0
    for name in directory_names:
        numbered = _NUMBERED.match(name)
        if numbered:
            highest = max(highest, int(numbered.group(1)))
    return f"{highest + 1:03d}"


def directory_name(number, short_name):
    return f"{number}-{short_name}"


def feature_number(directory_name):
    numbered = _NUMBERED.match(directory_name)
    return numbered.group(1) if numbered else None


@dataclass(frozen=True)
class Item:
    id: str
    text: str
    checked: bool
    line: int


def checklist_items(text):
    """Every task-list line of a checklist, leaving out fenced code blocks."""
    return [item for item, _ in _items(text)]


def _items(text):
    """Each item with the place of its box's mark: (Item, (line index, column))."""
    found = []
    seen = set()
    fence = None
    for index, line in enumerate(text.split("\n")):
        line = line.rstrip("\r")
        fenced = _FENCE.match(line)
        if fence:
            if fenced and fenced.group(1).startswith(fence) and not fenced.group(2).strip():
                fence = None
            continue
        if fenced:
            fence = fenced.group(1)
            continue
        item = _ITEM.match(line)
        if not item:
            continue
        words = (item.group(4) or "").strip()
        named = _ITEM_ID.match(words)
        identifier = named.group(1) if named and named.group(1) not in seen else f"L{index + 1}"
        seen.add(identifier)
        found.append((
            Item(id=identifier, text=words, checked=item.group(2) != " ", line=index + 1),
            (index, item.start(2)),
        ))
    return found


def check_item(text, item_id):
    """The text with one item's box checked and nothing else changed.

    An item is named by its id, or by "L" and its line number.
    """
    for item, (index, column) in _items(text):
        if item_id not in (item.id, f"L{item.line}"):
            continue
        if item.checked:
            raise ValueError(f"{item_id} is already checked")
        lines = text.split("\n")
        lines[index] = lines[index][:column] + "x" + lines[index][column + 1:]
        return "\n".join(lines)
    raise KeyError(item_id)


def unchecked(files):
    """The unchecked items of each file that has any: {path: [Item, ...]}."""
    left = {}
    for path, text in files.items():
        items = [item for item in checklist_items(text) if not item.checked]
        if items:
            left[path] = items
    return left

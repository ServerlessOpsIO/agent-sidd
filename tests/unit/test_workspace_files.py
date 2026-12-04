"""Unit tests for the files of a working copy. Real files, in a directory of the test's own."""

import os

import pytest

from common.workspace import files
from common.workspace.files import Files, Refused

SPEC = "specs/002-x"
SECRET = "the-secret-outside"


@pytest.fixture
def root(tmp_path):
    """A working copy, with a file beside it that nothing may reach."""
    (tmp_path / "outside").mkdir()
    (tmp_path / "outside" / "secret.txt").write_text(SECRET)
    root = tmp_path / "copy"
    for path, content in {
        "README.md": "# Example\n\nA flamingo queue.\n",
        "src/app.py": "def handler():\n    return 'flamingo'\n",
        "specs/002-x/spec.md": "# Spec\n\nFirst line.\nSecond line.\n",
        "specs/002-x/checklists/requirements.md": "- [ ] One\n",
        "specs/001-y/spec.md": "# Older\n",
        ".specify/feature.json": "{}\n",
        ".specify/scripts/bash/common.sh": "echo hello\n",
        ".git/config": "[remote]\n\turl = flamingo\n",
        ".git/HEAD": "ref: refs/heads/main\n",
    }.items():
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content)
    return root


@pytest.fixture
def copy(root):
    return Files(root, writable=(SPEC, ".specify/feature.json"))


def refusal(call, *args):
    with pytest.raises(Refused) as caught:
        call(*args)
    return str(caught.value)


# Paths

BAD_PATHS = ["", "/etc/passwd", "../outside/secret.txt", "specs/../../outside/secret.txt", "src/..", "a\0b", ".", "./", None, 7]


@pytest.mark.parametrize("path", BAD_PATHS)
def test_a_bad_path_is_refused_for_reading_and_writing(copy, path):
    refusal(copy.read, path)
    refusal(copy.write, path, "x")
    refusal(copy.edit, path, "a", "b")
    assert copy.may_write(path) is False


def test_an_absolute_path_inside_the_root_is_refused_too(copy, root):
    refusal(copy.read, str(root / "README.md"))
    refusal(copy.write, str(root / SPEC / "spec.md"), "x")


def test_a_link_to_a_file_outside_is_not_read(copy, root):
    os.symlink(root.parent / "outside" / "secret.txt", root / "notes.txt")
    assert "outside the repository" in refusal(copy.read, "notes.txt")


def test_a_linked_parent_directory_leading_outside_is_not_read(copy, root):
    os.symlink(root.parent / "outside", root / "vendor")
    assert "outside the repository" in refusal(copy.read, "vendor/secret.txt")


def test_a_link_that_stays_inside_is_read(copy, root):
    os.symlink(root / "README.md", root / "docs.md")
    assert copy.read("docs.md")[0].startswith("# Example")


def test_no_refusal_names_where_the_working_copy_is_or_what_a_file_holds(copy, root):
    os.symlink(root.parent / "outside", root / "vendor")
    (root / "binary.bin").write_bytes(b"\xff\xfe" + SECRET.encode())
    messages = [
        refusal(copy.read, "vendor/secret.txt"),
        refusal(copy.read, "missing.md"),
        refusal(copy.read, "src"),
        refusal(copy.read, "binary.bin"),
        refusal(copy.read, str(root / "README.md")),
        refusal(copy.write, "README.md", SECRET),
        refusal(copy.write, "vendor/x.md", SECRET),
        refusal(copy.edit, f"{SPEC}/spec.md", "not there " + SECRET, "x"),
        refusal(copy.edit, f"{SPEC}/spec.md", "line", SECRET),
        refusal(copy.list, "/etc/*"),
    ]
    for message in messages:
        assert str(root.parent) not in message and str(root.parent.resolve()) not in message
        assert SECRET not in message
        assert message.endswith(".") and "\n" not in message


# .git

@pytest.mark.parametrize("path", [".git/config", ".git/HEAD", ".GIT/config", ".git", "src/.git/config"])
def test_nothing_under_git_is_read_or_written(root, path):
    copy = Files(root, writable=("src", "specs"))
    assert ".git" in refusal(copy.read, path)
    assert ".git" in refusal(copy.write, path, "x")
    assert ".git" in refusal(copy.edit, path, "url", "x")
    assert copy.may_write(path) is False


def test_a_link_to_git_is_not_read_or_written(root):
    copy = Files(root, writable=("specs",))
    os.symlink(root / ".git", root / "specs" / "history")
    os.symlink(root / ".git" / "config", root / "specs" / "settings")
    assert ".git" in refusal(copy.read, "specs/history/config")
    assert ".git" in refusal(copy.read, "specs/settings")
    refusal(copy.write, "specs/history/config", "x")
    refusal(copy.write, "specs/settings", "x")
    assert "flamingo" in (root / ".git" / "config").read_text()


def test_git_cannot_be_made_writable(root):
    with pytest.raises(ValueError):
        Files(root, writable=(".git/hooks",))


@pytest.mark.parametrize("entry", ["/tmp", "../outside", "", "specs/../.."])
def test_a_writable_path_must_be_inside_the_root(root, entry):
    with pytest.raises(ValueError):
        Files(root, writable=(entry,))


def test_writable_paths_must_be_a_list(root):
    with pytest.raises(ValueError):
        Files(root, writable="specs")


def test_the_root_must_be_a_directory(root):
    with pytest.raises(ValueError):
        Files(root / "README.md")


# Reading

def test_read_returns_a_file(copy):
    assert copy.read("src/app.py") == ("def handler():\n    return 'flamingo'\n", False)
    assert copy.read("./src//app.py")[0].startswith("def handler")


def test_read_cuts_a_long_file(copy, root):
    (root / "long.txt").write_text("é" * (files.MAX_CHARS + 5))
    content, truncated = copy.read("long.txt")
    assert content == "é" * files.MAX_CHARS and truncated is True
    (root / "exact.txt").write_text("a" * files.MAX_CHARS)
    assert copy.read("exact.txt") == ("a" * files.MAX_CHARS, False)


def test_reading_a_directory_is_refused(copy):
    assert "is a directory" in refusal(copy.read, "src")


def test_reading_a_missing_file_is_refused(copy):
    assert refusal(copy.read, "src/missing.py") == "There is no file at src/missing.py."
    assert "no file" in refusal(copy.read, "README.md/inside")


def test_reading_a_file_that_is_not_utf8_is_refused(copy, root):
    (root / "image.png").write_bytes(b"\x89PNG\r\n\xff\xfe\x00")
    assert "not UTF-8" in refusal(copy.read, "image.png")


def test_reading_something_that_is_not_a_file_is_refused(copy, root):
    os.mkfifo(root / "pipe")
    assert "not an ordinary file" in refusal(copy.read, "pipe")


# Listing

def test_list_returns_files_sorted_and_never_git(copy):
    paths, truncated = copy.list()
    assert truncated is False
    assert paths == sorted(paths)
    assert "README.md" in paths and "src/app.py" in paths and ".specify/feature.json" in paths
    assert "src" not in paths
    assert not [path for path in paths if ".git" in path.split("/")]


def test_list_takes_a_pattern(copy):
    assert copy.list("specs/**/*.md")[0] == [
        "specs/001-y/spec.md", "specs/002-x/checklists/requirements.md", "specs/002-x/spec.md",
    ]
    assert copy.list("*.md")[0] == ["README.md"]
    assert copy.list("**/*.py")[0] == ["src/app.py"]
    assert copy.list("nothing/**")[0] == []


def test_list_takes_a_directory_for_all_that_is_in_it(copy):
    assert copy.list("specs/002-x")[0] == ["specs/002-x/checklists/requirements.md", "specs/002-x/spec.md"]
    assert copy.list("./specs/001-y/")[0] == ["specs/001-y/spec.md"]


@pytest.mark.parametrize("pattern", ["/etc/*", "../*", "specs/../../outside/*", "**/../*", "", "a\0*", None, "*" * 301])
def test_a_bad_pattern_is_refused(copy, pattern):
    refusal(copy.list, pattern)
    refusal(copy.search, "secret", pattern)


def test_a_pattern_cannot_reach_git(copy):
    assert copy.list(".git/*")[0] == []
    assert copy.list("**/config")[0] == []
    assert copy.search("flamingo", ".git/**")[0] == []


def test_list_stops_at_the_limit(copy, root, monkeypatch):
    monkeypatch.setattr(files, "MAX_PATHS", 3)
    for number in range(5):
        (root / f"many-{number}.txt").write_text("x")
    paths, truncated = copy.list("many-*")
    assert paths == ["many-0.txt", "many-1.txt", "many-2.txt"] and truncated is True
    assert copy.list("many-[0-2].txt") == (["many-0.txt", "many-1.txt", "many-2.txt"], False)


def test_list_leaves_out_links_that_lead_outside_and_what_is_behind_a_linked_directory(copy, root):
    os.symlink(root.parent / "outside" / "secret.txt", root / "notes.txt")
    os.symlink(root.parent / "outside", root / "vendor")
    os.symlink(root / ".git" / "config", root / "settings")
    os.symlink(root / "README.md", root / "docs.md")
    os.mkfifo(root / "pipe")
    paths = copy.list()[0]
    assert "docs.md" in paths
    assert not {"notes.txt", "vendor", "vendor/secret.txt", "settings", "pipe"} & set(paths)
    assert copy.search(SECRET)[0] == []
    assert [match[0] for match in copy.search("url = flamingo")[0]] == []


# Searching

def test_search_finds_lines_with_their_numbers(copy):
    matches, truncated = copy.search("flamingo")
    assert truncated is False
    assert matches == [("README.md", 3, "A flamingo queue."), ("src/app.py", 2, "    return 'flamingo'")]


def test_search_is_plain_text_and_minds_case(copy):
    assert copy.search("Flamingo")[0] == []
    assert copy.search("f.amingo")[0] == []
    assert copy.search("def handler():")[0] == [("src/app.py", 1, "def handler():")]


def test_search_takes_a_pattern(copy):
    assert [match[0] for match in copy.search("#", "specs/**/*.md")[0]] == ["specs/001-y/spec.md", "specs/002-x/spec.md"]


def test_search_skips_files_that_are_not_text(copy, root):
    (root / "binary.bin").write_bytes(b"flamingo\x00\x01")
    (root / "latin.txt").write_bytes(b"flamingo \xe9\n")
    assert {match[0] for match in copy.search("flamingo")[0]} == {"README.md", "src/app.py"}


def test_search_cuts_lines_and_stops_at_the_limit(copy, root):
    (root / "wide.txt").write_text("needle" + "x" * 1000 + "\n")
    assert copy.search("needle")[0] == [("wide.txt", 1, ("needle" + "x" * 1000)[:300])]
    (root / "tall.txt").write_text("thread\n" * (files.MAX_LINES + 1))
    matches, truncated = copy.search("thread")
    assert len(matches) == files.MAX_LINES and truncated is True
    (root / "tall.txt").write_text("thread\n" * files.MAX_LINES)
    assert copy.search("thread") == ([("tall.txt", number, "thread") for number in range(1, files.MAX_LINES + 1)], False)


@pytest.mark.parametrize("text", ["", None, 5])
def test_search_needs_text(copy, text):
    refusal(copy.search, text)


# Writing

def test_write_creates_a_file_and_its_directories(copy, root):
    copy.write(f"{SPEC}/contracts/api/tools.md", "# Tools\n")
    assert (root / SPEC / "contracts" / "api" / "tools.md").read_text() == "# Tools\n"


def test_write_replaces_a_file(copy, root):
    copy.write(f"{SPEC}/spec.md", "new\r\ntext é\n")
    assert (root / SPEC / "spec.md").read_bytes() == "new\r\ntext é\n".encode()


def test_a_single_file_can_be_writable(copy, root):
    copy.write(".specify/feature.json", '{"feature": "002-x"}\n')
    assert (root / ".specify" / "feature.json").read_text() == '{"feature": "002-x"}\n'
    assert copy.may_write(".specify/feature.json") is True
    assert copy.may_write(".specify/other.json") is False
    refusal(copy.write, ".specify/scripts/bash/common.sh", "rm -rf /\n")
    refusal(copy.write, ".specify/feature.json/inside", "x")


def test_the_spec_directory_is_made_when_it_is_not_there(root):
    copy = Files(root, writable=("specs/003-new",))
    copy.write("specs/003-new/spec.md", "# New\n")
    assert (root / "specs" / "003-new" / "spec.md").read_text() == "# New\n"


@pytest.mark.parametrize("path", [
    "README.md", "src/app.py", "specs/001-y/spec.md", "specs/002-xy/spec.md", "specs/002-x.md", "specs/new.md",
    "SPECS/002-x/spec.md", ".specify/scripts/bash/new.sh",
])
def test_writing_outside_the_writable_paths_is_refused(copy, root, path):
    before = sorted(str(found) for found in root.rglob("*"))
    assert copy.may_write(path) is False
    assert "may not be written" in refusal(copy.write, path, "x")
    assert "may not be written" in refusal(copy.edit, path, "#", "x")
    assert sorted(str(found) for found in root.rglob("*")) == before
    assert (root / "README.md").read_text().startswith("# Example")


def test_nothing_is_writable_unless_it_was_said_to_be(root):
    copy = Files(root)
    assert copy.may_write(f"{SPEC}/spec.md") is False
    assert "Nothing may be written" in refusal(copy.write, f"{SPEC}/spec.md", "x")
    assert copy.read(f"{SPEC}/spec.md")[0].startswith("# Spec")


def test_may_write_says_what_write_would_do(copy):
    assert copy.may_write(f"{SPEC}/spec.md") is True
    assert copy.may_write(f"{SPEC}/new/deep/file.md") is True
    assert copy.may_write(SPEC) is False
    assert copy.may_write(f"{SPEC}/checklists") is False


def test_a_link_in_the_writable_directory_that_leads_outside_the_root_is_not_written(copy, root):
    secret = root.parent / "outside" / "secret.txt"
    os.symlink(secret, root / SPEC / "notes.md")
    os.symlink(root.parent / "outside", root / SPEC / "vendor")
    for path in (f"{SPEC}/notes.md", f"{SPEC}/vendor/secret.txt", f"{SPEC}/vendor/new.txt"):
        assert copy.may_write(path) is False
        refusal(copy.write, path, "x")
        refusal(copy.edit, path, "secret", "x")
    assert secret.read_text() == SECRET
    assert os.listdir(root.parent / "outside") == ["secret.txt"]


def test_a_link_in_the_writable_directory_that_leads_elsewhere_in_the_root_is_not_written(copy, root):
    os.symlink(root / "README.md", root / SPEC / "readme.md")
    os.symlink(root / "src", root / SPEC / "code")
    for path in (f"{SPEC}/readme.md", f"{SPEC}/code/app.py", f"{SPEC}/code/new.py"):
        assert copy.may_write(path) is False
        refusal(copy.write, path, "x")
        refusal(copy.edit, path, "flamingo", "x")
    assert (root / "README.md").read_text().startswith("# Example")
    assert sorted(os.listdir(root / "src")) == ["app.py"]


def test_a_link_at_the_target_is_never_written_through_even_inside_the_writable_directory(copy, root):
    os.symlink(root / SPEC / "spec.md", root / SPEC / "alias.md")
    os.symlink(root / SPEC / "not-there.md", root / SPEC / "dangling.md")
    assert "symbolic link" in refusal(copy.write, f"{SPEC}/alias.md", "x")
    assert "symbolic link" in refusal(copy.edit, f"{SPEC}/alias.md", "First", "x")
    assert "symbolic link" in refusal(copy.write, f"{SPEC}/dangling.md", "x")
    assert (root / SPEC / "spec.md").read_text().startswith("# Spec")
    assert not (root / SPEC / "not-there.md").exists()
    assert copy.read(f"{SPEC}/alias.md")[0].startswith("# Spec")


def test_a_writable_directory_that_is_itself_a_link_is_not_written(root):
    (root / "specs" / "002-x").rename(root / "elsewhere")
    os.symlink(root / "elsewhere", root / "specs" / "002-x")
    copy = Files(root, writable=(SPEC,))
    refusal(copy.write, f"{SPEC}/spec.md", "x")
    refusal(copy.write, f"{SPEC}/new.md", "x")
    assert sorted(os.listdir(root / "elsewhere")) == ["checklists", "spec.md"]


def test_writing_a_directory_is_refused(copy):
    assert "is a directory" in refusal(copy.write, f"{SPEC}/checklists", "x")
    assert "is a directory" in refusal(copy.write, SPEC, "x")
    assert "is a directory" in refusal(copy.write, f"{SPEC}/checklists/", "x")


def test_writing_over_something_that_is_not_a_file_is_refused(copy, root):
    os.mkfifo(root / SPEC / "pipe")
    assert "not an ordinary file" in refusal(copy.write, f"{SPEC}/pipe", "x")


def test_writing_too_much_is_refused(copy, root):
    assert "too long" in refusal(copy.write, f"{SPEC}/big.md", "a" * (files.MAX_WRITE_CHARS + 1))
    assert not (root / SPEC / "big.md").exists()
    copy.write(f"{SPEC}/big.md", "a" * files.MAX_WRITE_CHARS)


@pytest.mark.parametrize("content", [b"bytes", None, 5, ["a"]])
def test_writing_what_is_not_text_is_refused(copy, root, content):
    assert "must be text" in refusal(copy.write, f"{SPEC}/spec.md", content)
    assert (root / SPEC / "spec.md").read_text().startswith("# Spec")


def test_text_that_is_not_utf8_leaves_the_file_as_it_was(copy, root):
    refusal(copy.write, f"{SPEC}/spec.md", "broken \ud800")
    assert (root / SPEC / "spec.md").read_text().startswith("# Spec")


# Editing

def test_edit_replaces_one_passage(copy, root):
    copy.edit(f"{SPEC}/spec.md", "First line.", "The first line, changed.")
    assert (root / SPEC / "spec.md").read_text() == "# Spec\n\nThe first line, changed.\nSecond line.\n"


def test_edit_keeps_line_endings(copy, root):
    (root / SPEC / "dos.md").write_bytes(b"one\r\ntwo\r\n")
    copy.edit(f"{SPEC}/dos.md", "two", "three")
    assert (root / SPEC / "dos.md").read_bytes() == b"one\r\nthree\r\n"


def test_edit_refuses_a_passage_that_is_not_there(copy, root):
    assert "is not in specs/002-x/spec.md" in refusal(copy.edit, f"{SPEC}/spec.md", "Third line.", "x")
    assert (root / SPEC / "spec.md").read_text() == "# Spec\n\nFirst line.\nSecond line.\n"


def test_edit_refuses_a_passage_found_more_than_once(copy, root):
    assert "more than once" in refusal(copy.edit, f"{SPEC}/spec.md", "line.", "x")
    (root / SPEC / "aaa.md").write_text("aaa")
    assert "more than once" in refusal(copy.edit, f"{SPEC}/aaa.md", "aa", "x")
    assert (root / SPEC / "spec.md").read_text() == "# Spec\n\nFirst line.\nSecond line.\n"
    assert (root / SPEC / "aaa.md").read_text() == "aaa"


def test_edit_refuses_a_missing_file_a_directory_and_bad_arguments(copy):
    assert "no file" in refusal(copy.edit, f"{SPEC}/missing.md", "a", "b")
    assert "is a directory" in refusal(copy.edit, f"{SPEC}/checklists", "a", "b")
    refusal(copy.edit, f"{SPEC}/spec.md", "", "b")
    refusal(copy.edit, f"{SPEC}/spec.md", None, "b")
    refusal(copy.edit, f"{SPEC}/spec.md", "First", None)


def test_edit_refuses_a_file_that_is_not_utf8_or_would_grow_too_long(copy, root):
    (root / SPEC / "latin.md").write_bytes(b"caf\xe9\n")
    assert "not UTF-8" in refusal(copy.edit, f"{SPEC}/latin.md", "caf", "x")
    assert "too long" in refusal(copy.edit, f"{SPEC}/spec.md", "First", "a" * files.MAX_WRITE_CHARS)
    assert (root / SPEC / "spec.md").read_text().startswith("# Spec")


def test_nothing_is_logged(copy, caplog):
    with caplog.at_level(0):
        copy.list()
        copy.search("flamingo")
        copy.read("README.md")
        copy.write(f"{SPEC}/a.md", "x")
        copy.edit(f"{SPEC}/a.md", "x", "y")
        refusal(copy.read, "/etc/passwd")
    assert caplog.records == []

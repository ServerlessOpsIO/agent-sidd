"""The working copy, tested with real git against repositories made for each test.

There are three: a bare one standing for GitHub, a clone that another person
pushes from, and the working copy under test. The bare one is reached by a
file:// address and allows partial clones, so that file contents really are
fetched only when needed, as they are from GitHub.
"""

import base64
import os
import pathlib
import shutil
import subprocess

import pytest

from common.workspace import clone
from common.workspace.clone import GitFailed, Incoming, WorkingCopy

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")

SPEC = "specs/001-thing"
SIDD = ("SiDD", "sidd@example.com")
ENV = {
    "PATH": os.environ.get("PATH", ""),
    "HOME": os.environ.get("HOME", ""),
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_TERMINAL_PROMPT": "0",
}


def git(where, *args, name="Other Person"):
    env = dict(ENV)
    env.update({
        "GIT_AUTHOR_NAME": name, "GIT_AUTHOR_EMAIL": "other@example.com",
        "GIT_COMMITTER_NAME": name, "GIT_COMMITTER_EMAIL": "other@example.com",
    })
    done = subprocess.run(["git", *args], cwd=str(where), env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def write(root, path, text):
    target = pathlib.Path(root) / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)


class Other:
    """Another person, with a clone of their own."""

    def __init__(self, path):
        self.path = path

    def push(self, branch, path, text, name="Other Person"):
        git(self.path, "fetch", "-q", "origin")
        git(self.path, "checkout", "-q", "-B", branch, f"origin/{branch}")
        write(self.path, path, text)
        git(self.path, "add", "-A")
        git(self.path, "commit", "-q", "-m", f"change {path}", name=name)
        git(self.path, "push", "-q", "origin", branch)
        return git(self.path, "rev-parse", "HEAD")


@pytest.fixture
def origin(tmp_path):
    bare = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(bare))
    git(bare, "config", "uploadpack.allowFilter", "true")
    git(bare, "config", "uploadpack.allowAnySHA1InWant", "true")
    return bare


@pytest.fixture
def other(tmp_path, origin):
    path = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(origin), str(path))
    git(path, "checkout", "-q", "-B", "main")
    write(path, "README.md", "hello\n")
    write(path, f"{SPEC}/spec.md", "the spec\n")
    write(path, ".gitignore", "*.log\n")
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", "first")
    git(path, "push", "-q", "origin", "main")
    return Other(path)


@pytest.fixture
def url(origin):
    return origin.as_uri()


@pytest.fixture
def work(tmp_path, url, other):
    copy = WorkingCopy(tmp_path / "work", url)
    copy.clone()
    return copy


def on_branch(work, branch="spec/001-thing"):
    """Put the working copy on a branch that is also on the server, with one commit of its own."""
    work.create_branch(branch)
    write(work.path, f"{SPEC}/plan.md", "a plan\n")
    work.commit(SPEC, "add plan", *SIDD)
    assert work.push(branch, SPEC).pushed
    return branch


def origin_at(origin, branch):
    return git(origin, "rev-parse", f"refs/heads/{branch}")


# --- the clone ------------------------------------------------------------------


def test_clone_fetch_and_default_branch(tmp_path, url, other, origin):
    copy = WorkingCopy(tmp_path / "deep" / "work", url)
    assert copy.exists() is False

    copy.clone()

    assert copy.exists() is True
    assert copy.default_branch() == "main"
    assert copy.current_branch() == "main"
    assert (copy.path / "README.md").read_text() == "hello\n"
    assert "blob:none" in (copy.path / ".git" / "config").read_text()

    other.push("main", "later.md", "later\n")
    git(other.path, "push", "-q", "origin", "main:refs/heads/feature/one")
    assert copy.has_remote_branch("feature/one") is False
    copy.fetch()
    assert copy.has_remote_branch("feature/one") is True
    assert copy.remote_branches() == ["feature/one", "main"]
    assert copy.remote_branches("feature/") == ["feature/one"]
    assert copy.show("origin/main", "later.md") == "later\n"

    git(origin, "branch", "-D", "feature/one")
    copy.fetch()
    assert copy.has_remote_branch("feature/one") is False


def test_exists_is_false_for_a_clone_of_something_else(tmp_path, work):
    assert WorkingCopy(work.path, "https://example.com/another.git").exists() is False
    assert WorkingCopy(tmp_path / "nothing", work.url).exists() is False


def test_a_failed_clone_leaves_nothing_behind(tmp_path):
    copy = WorkingCopy(tmp_path / "work", (tmp_path / "no-such.git").as_uri())
    with pytest.raises(GitFailed) as raised:
        copy.clone()
    assert raised.value.reason == "clone_failed"
    assert not copy.path.exists()


def test_an_address_carrying_a_password_is_refused(tmp_path):
    copy = WorkingCopy(tmp_path / "work", "https://x-access-token:abc@github.com/org/repo.git")
    with pytest.raises(GitFailed) as raised:
        copy.clone()
    assert raised.value.reason == "bad_url"


def test_no_working_copy_is_a_reason_of_its_own(tmp_path, url):
    with pytest.raises(GitFailed) as raised:
        WorkingCopy(tmp_path / "missing", url).fetch()
    assert raised.value.reason == "no_working_copy"


# --- branches -------------------------------------------------------------------


def test_create_branch_starts_from_the_servers_main_when_the_local_one_is_behind(work, other):
    behind = work.head()
    ahead = other.push("main", "later.md", "later\n")
    work.fetch()

    work.create_branch("spec/001-thing")

    assert work.current_branch() == "spec/001-thing"
    assert work.head() == ahead
    assert git(work.path, "rev-parse", "main") == behind
    assert (work.path / "later.md").exists()


def test_create_branch_from_a_named_start(work, other):
    start = work.head()
    other.push("main", "later.md", "later\n")
    work.fetch()
    work.create_branch("spec/002-old", start=start)
    assert work.head() == start


def test_create_branch_refuses_a_name_in_use(work, other):
    git(other.path, "push", "-q", "origin", "main:refs/heads/spec/taken")
    work.fetch()
    with pytest.raises(GitFailed) as raised:
        work.create_branch("spec/taken")
    assert raised.value.reason == "branch_exists"

    work.create_branch("spec/mine")
    work.checkout("main")
    with pytest.raises(GitFailed) as raised:
        work.create_branch("spec/mine")
    assert raised.value.reason == "branch_exists"
    assert work.current_branch() == "main"


def test_checkout_a_local_or_a_remote_branch(work, other):
    theirs = other.push("main", "later.md", "later\n")
    git(other.path, "push", "-q", "origin", "main:refs/heads/plan/001-thing")
    work.fetch()

    work.checkout("plan/001-thing")
    assert work.current_branch() == "plan/001-thing"
    assert work.head() == theirs

    work.checkout("main")
    assert work.current_branch() == "main"

    with pytest.raises(GitFailed) as raised:
        work.checkout("no/such")
    assert raised.value.reason == "no_such_branch"


@pytest.mark.parametrize("name", ["--orphan", "", "a..b", "a b", "-x", "x.lock"])
def test_a_branch_name_that_could_be_an_option_is_refused(work, name):
    for call in (work.checkout, work.create_branch, work.has_remote_branch, work.incoming):
        with pytest.raises(GitFailed) as raised:
            call(name)
        assert raised.value.reason == "bad_branch"


# --- changes and commits --------------------------------------------------------


def test_changed_lists_modified_deleted_and_new_but_not_ignored(work):
    write(work.path, "README.md", "changed\n")
    write(work.path, f"{SPEC}/spec.md", "changed\n")
    write(work.path, f"{SPEC}/checklists/one.md", "new\n")
    write(work.path, f"{SPEC}/run.log", "ignored\n")
    write(work.path, "specs/001-thing-else/spec.md", "a neighbour\n")

    assert work.changed(SPEC) == [f"{SPEC}/checklists/one.md", f"{SPEC}/spec.md"]
    assert work.changed() == [
        "README.md", "specs/001-thing-else/spec.md", f"{SPEC}/checklists/one.md", f"{SPEC}/spec.md"]

    (work.path / SPEC / "spec.md").unlink()
    assert f"{SPEC}/spec.md" in work.changed(SPEC + "/")


def test_restore_discards_everything_under_the_prefix_and_nothing_else(work):
    write(work.path, "README.md", "changed\n")
    write(work.path, f"{SPEC}/spec.md", "changed\n")
    write(work.path, f"{SPEC}/checklists/one.md", "new\n")
    write(work.path, f"{SPEC}/staged.md", "staged\n")
    git(work.path, "add", f"{SPEC}/staged.md")
    (work.path / ".gitignore").unlink()

    work.restore(SPEC)

    assert work.changed(SPEC) == []
    assert (work.path / SPEC / "spec.md").read_text() == "the spec\n"
    assert not (work.path / SPEC / "checklists").exists()
    assert not (work.path / SPEC / "staged.md").exists()
    assert work.changed() == [".gitignore", "README.md"]


def test_restore_of_a_directory_that_was_never_committed(work):
    write(work.path, "specs/002-new/spec.md", "new\n")
    work.restore("specs/002-new")
    assert not (work.path / "specs/002-new/spec.md").exists()
    assert work.changed() == []


def test_commit_takes_only_what_is_under_the_prefix(work):
    before = work.head()
    write(work.path, "README.md", "changed\n")
    write(work.path, "elsewhere/staged.md", "staged by somebody\n")
    git(work.path, "add", "elsewhere/staged.md")
    write(work.path, f"{SPEC}/spec.md", "changed\n")
    write(work.path, f"{SPEC}/checklists/one.md", "new\n")
    write(work.path, f"{SPEC}/gone.md", "x\n")
    work.commit(SPEC, "add gone", *SIDD)
    (work.path / SPEC / "gone.md").unlink()

    sha = work.commit(SPEC, "save the spec", *SIDD)

    assert sha == work.head() != before
    assert work.diff_names(f"{sha}~1", sha) == [f"{SPEC}/gone.md"]  # A deletion is committed too.
    assert work.diff_names(before) == [
        f"{SPEC}/checklists/one.md", f"{SPEC}/spec.md"]
    assert work.changed() == ["README.md", "elsewhere/staged.md"]
    assert git(work.path, "log", "-1", "--format=%an <%ae> %cn <%ce> %s") == (
        "SiDD <sidd@example.com> SiDD <sidd@example.com> save the spec")
    assert "sidd@example.com" not in (work.path / ".git" / "config").read_text()


def test_commit_returns_none_when_nothing_under_the_prefix_changed(work):
    before = work.head()
    write(work.path, "README.md", "changed\n")
    write(work.path, f"{SPEC}/run.log", "ignored\n")

    assert work.commit(SPEC, "nothing", *SIDD) is None
    assert work.head() == before
    assert work.changed() == ["README.md"]


@pytest.mark.parametrize("prefix", ["/etc", "../outside", "specs/../.."])
def test_a_prefix_outside_the_working_copy_is_refused(work, prefix):
    for call in (work.changed, work.restore):
        with pytest.raises(GitFailed) as raised:
            call(prefix)
        assert raised.value.reason == "bad_path"


# --- pushing --------------------------------------------------------------------


def test_push_when_the_server_has_not_moved(work, origin):
    work.create_branch("spec/001-thing")
    write(work.path, f"{SPEC}/plan.md", "a plan\n")
    sha = work.commit(SPEC, "add plan", *SIDD)

    assert work.incoming("spec/001-thing") == []
    result = work.push("spec/001-thing", SPEC)

    assert (result.pushed, result.brought_in, result.blocked_by) == (True, (), ())
    assert origin_at(origin, "spec/001-thing") == sha

    write(work.path, f"{SPEC}/plan.md", "a better plan\n")
    again = work.commit(SPEC, "better", *SIDD)
    assert work.push("spec/001-thing", SPEC).pushed
    assert origin_at(origin, "spec/001-thing") == again


def test_push_brings_in_a_commit_that_is_outside_the_prefix(work, other, origin):
    branch = on_branch(work)
    theirs = other.push(branch, "docs/notes.md", "notes\n")
    write(work.path, f"{SPEC}/plan.md", "a better plan\n")
    mine = work.commit(SPEC, "better", *SIDD)

    result = work.push(branch, SPEC)

    assert result.pushed is True
    assert result.brought_in == ("docs/notes.md",)
    assert result.blocked_by == ()
    assert origin_at(origin, branch) == work.head()
    assert work.is_ancestor(theirs, work.head())
    assert work.is_ancestor(mine, work.head())
    assert git(origin, "merge-base", "--is-ancestor", theirs, f"refs/heads/{branch}") == ""
    assert (work.path / "docs/notes.md").read_text() == "notes\n"
    assert (work.path / SPEC / "plan.md").read_text() == "a better plan\n"
    assert git(work.path, "log", "-1", "--format=%an") == "SiDD"


def test_push_brings_in_with_nothing_local_to_add(work, other, origin):
    branch = on_branch(work)
    theirs = other.push(branch, "docs/notes.md", "notes\n")

    result = work.push(branch, SPEC)

    assert result.pushed and result.brought_in == ("docs/notes.md",)
    assert work.head() == theirs == origin_at(origin, branch)


def test_push_after_a_fresh_clone_merges_as_the_branchs_author(tmp_path, url, work, other, origin):
    branch = on_branch(work)
    again = WorkingCopy(tmp_path / "again", url)
    again.clone()
    again.checkout(branch)
    write(again.path, f"{SPEC}/plan.md", "a better plan\n")
    git(again.path, "add", "-A")
    git(again.path, "commit", "-q", "-m", "better", name="SiDD")
    other.push(branch, "docs/notes.md", "notes\n")

    assert again.push(branch, SPEC).pushed
    assert git(again.path, "log", "-1", "--format=%an %p").startswith("SiDD ")
    assert len(git(again.path, "log", "-1", "--format=%p").split()) == 2


def test_push_is_refused_when_a_commit_touches_the_prefix(work, other, origin):
    branch = on_branch(work)
    outside = other.push(branch, "docs/notes.md", "notes\n")
    inside = other.push(branch, f"{SPEC}/spec.md", "their spec\n", name="Ada Lovelace")
    write(work.path, f"{SPEC}/plan.md", "a better plan\n")
    mine = work.commit(SPEC, "better", *SIDD)
    write(work.path, "README.md", "uncommitted\n")

    result = work.push(branch, SPEC)

    assert result.pushed is False
    assert result.brought_in == ()
    assert result.blocked_by == (
        Incoming(sha=inside, author="Ada Lovelace", files=(f"{SPEC}/spec.md",)),)
    assert origin_at(origin, branch) == inside
    assert work.head() == mine
    assert not work.is_ancestor(outside, "HEAD")
    assert work.changed() == ["README.md"]
    assert (work.path / SPEC / "spec.md").read_text() == "the spec\n"
    assert [(c.sha, c.author) for c in work.incoming(branch)] == [
        (outside, "Other Person"), (inside, "Ada Lovelace")]


def test_a_neighbouring_directory_is_not_under_the_prefix(work, other):
    branch = on_branch(work)
    other.push(branch, f"{SPEC}-else/spec.md", "a neighbour\n")
    result = work.push(branch, SPEC)
    assert result.pushed and result.brought_in == (f"{SPEC}-else/spec.md",)


def test_updating_the_branch_from_main_is_brought_in(work, other, origin):
    """A merge of main into the branch, as GitHub's "Update branch" makes, changes nothing in the spec."""
    branch = on_branch(work)
    on_main = other.push("main", "src/app.py", "print()\n")
    git(other.path, "checkout", "-q", "-B", branch, f"origin/{branch}")
    git(other.path, "merge", "-q", "--no-ff", "--no-edit", "origin/main")
    git(other.path, "push", "-q", "origin", branch)
    merge = git(other.path, "rev-parse", "HEAD")

    found = {c.sha: c.files for c in work.incoming(branch)}
    assert found == {on_main: ("src/app.py",), merge: ("src/app.py",)}

    result = work.push(branch, SPEC)
    assert result.pushed and result.brought_in == ("src/app.py",)
    assert work.head() == merge


def test_a_merge_that_changes_the_spec_itself_is_refused(work, other, origin):
    branch = on_branch(work)
    other.push("main", "src/app.py", "print()\n")
    git(other.path, "checkout", "-q", "-B", branch, f"origin/{branch}")
    git(other.path, "merge", "-q", "--no-ff", "--no-commit", "origin/main")
    write(other.path, f"{SPEC}/spec.md", "changed in the merge\n")
    git(other.path, "add", "-A")
    git(other.path, "commit", "-q", "-m", "merge", name="Ada Lovelace")
    git(other.path, "push", "-q", "origin", branch)

    result = work.push(branch, SPEC)

    assert result.pushed is False
    assert [(c.author, c.files) for c in result.blocked_by] == [
        ("Ada Lovelace", (f"{SPEC}/spec.md", "src/app.py"))]


def test_push_needs_the_branch_checked_out(work):
    on_branch(work)
    work.checkout("main")
    with pytest.raises(GitFailed) as raised:
        work.push("spec/001-thing", SPEC)
    assert raised.value.reason == "not_checked_out"


def test_a_merge_that_conflicts_while_pushing_is_undone(work, other, origin):
    branch = on_branch(work)
    theirs = other.push(branch, "README.md", "theirs\n")
    write(work.path, "README.md", "mine\n")
    git(work.path, "commit", "-q", "-am", "mine", name="SiDD")
    mine = work.head()

    with pytest.raises(GitFailed) as raised:
        work.push(branch, SPEC)

    assert raised.value.reason == "merge_conflict"
    assert work.head() == mine
    assert work.changed() == []
    assert origin_at(origin, branch) == theirs


def test_no_code_here_can_force_a_push():
    source = pathlib.Path(clone.__file__).read_text()
    assert "--force" not in source
    assert "+refs" not in source
    assert "--mirror" not in source
    assert "--delete" not in source
    assert source.count('"push"') == 1


# --- after a refusal ------------------------------------------------------------


def test_take_remote(work, other, origin):
    branch = on_branch(work)
    theirs = other.push(branch, f"{SPEC}/spec.md", "their spec\n")
    write(work.path, f"{SPEC}/plan.md", "a better plan\n")
    work.commit(SPEC, "better", *SIDD)
    write(work.path, f"{SPEC}/spec.md", "half written\n")
    write(work.path, f"{SPEC}/research.md", "new\n")
    write(work.path, "README.md", "kept\n")

    work.take_remote(branch, SPEC)

    assert work.head() == theirs == origin_at(origin, branch)
    assert work.current_branch() == branch
    assert (work.path / SPEC / "spec.md").read_text() == "their spec\n"
    assert (work.path / SPEC / "plan.md").read_text() == "a plan\n"
    assert work.changed() == ["README.md"]
    assert work.push(branch, SPEC).pushed


def test_take_remote_stops_when_a_change_outside_the_prefix_is_in_the_way(work, other):
    branch = on_branch(work)
    other.push(branch, "README.md", "theirs\n")
    write(work.path, "README.md", "mine, uncommitted\n")
    before = work.head()

    with pytest.raises(GitFailed) as raised:
        work.take_remote(branch, SPEC)

    assert raised.value.reason == "local_changes"
    assert work.head() == before
    assert (work.path / "README.md").read_text() == "mine, uncommitted\n"


def test_merge_remote_clean(work, other, origin):
    branch = on_branch(work)
    theirs = other.push(branch, f"{SPEC}/spec.md", "their spec\n")
    write(work.path, f"{SPEC}/plan.md", "a better plan\n")
    mine = work.commit(SPEC, "better", *SIDD)

    assert work.merge_remote(branch) == ()

    assert work.is_ancestor(theirs, "HEAD") and work.is_ancestor(mine, "HEAD")
    assert (work.path / SPEC / "spec.md").read_text() == "their spec\n"
    assert (work.path / SPEC / "plan.md").read_text() == "a better plan\n"
    assert origin_at(origin, branch) == theirs  # Nothing was pushed.
    assert work.diff_names(mine) == [f"{SPEC}/spec.md"]

    assert work.push(branch, SPEC) == clone.PushResult(pushed=True)
    assert origin_at(origin, branch) == work.head()


def test_merge_remote_with_a_conflict_leaves_the_working_copy_as_it_was(work, other, origin):
    branch = on_branch(work)
    theirs = other.push(branch, f"{SPEC}/plan.md", "their plan\n")
    write(work.path, f"{SPEC}/plan.md", "my plan\n")
    mine = work.commit(SPEC, "mine", *SIDD)
    write(work.path, "README.md", "uncommitted\n")
    write(work.path, f"{SPEC}/research.md", "new\n")

    assert work.merge_remote(branch) == (f"{SPEC}/plan.md",)

    assert work.head() == mine
    assert work.current_branch() == branch
    assert (work.path / SPEC / "plan.md").read_text() == "my plan\n"
    assert work.changed() == ["README.md", f"{SPEC}/research.md"]
    assert (work.path / "README.md").read_text() == "uncommitted\n"
    assert not (work.path / ".git" / "MERGE_HEAD").exists()
    assert origin_at(origin, branch) == theirs


# --- reading --------------------------------------------------------------------


def test_show(work, other):
    other.push("main", f"{SPEC}/spec.md", "the spec on main\n")
    work.fetch()

    assert work.show("HEAD", f"{SPEC}/spec.md") == "the spec\n"
    assert work.show("origin/main", f"{SPEC}/spec.md") == "the spec on main\n"
    assert work.show("origin/main", "no/such.md") is None
    assert work.show("origin/main", "specs") is None
    assert work.show("origin/none", "README.md") is None
    with pytest.raises(GitFailed) as raised:
        work.show("--output=x", "README.md")
    assert raised.value.reason == "bad_ref"


def test_is_ancestor_and_diff_names(work, other):
    first = work.head()
    second = other.push("main", "later.md", "later\n")
    work.fetch()

    assert work.is_ancestor(first, "origin/main") is True
    assert work.is_ancestor("origin/main", first) is False
    assert work.diff_names("HEAD", "origin/main") == ["later.md"]
    assert work.diff_names(second, "origin/main") == []
    with pytest.raises(GitFailed) as raised:
        work.diff_names("no-such-ref")
    assert raised.value.reason == "bad_ref"


# --- the token and the environment ----------------------------------------------


class Recorder:
    """Runs git for real and keeps what each command was given."""

    def __init__(self):
        self.calls = []

    def __call__(self, argv, **kwargs):
        self.calls.append((list(argv), dict(kwargs["env"]), kwargs))
        return subprocess.run(argv, **kwargs)


def everything(work, other):
    """Use every part of the working copy once."""
    work.clone()
    branch = on_branch(work)
    other.push(branch, "docs/notes.md", "notes\n")
    write(work.path, f"{SPEC}/plan.md", "a better plan\n")
    work.commit(SPEC, "better", *SIDD)
    work.push(branch, SPEC)
    work.merge_remote(branch)
    work.take_remote(branch, SPEC)
    work.restore(SPEC)
    work.show("origin/main", "README.md")
    work.checkout("main")
    work.remote_branches()
    work.exists()


def test_the_token_reaches_git_only_through_the_environment(tmp_path, url, other):
    token = "ghs_VerySecretToken123"
    encoded = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    run = Recorder()
    work = WorkingCopy(tmp_path / "work", url, token=lambda: token, run=run)

    everything(work, other)

    assert run.calls
    with_token = []
    for argv, env, _ in run.calls:
        assert not any(token in arg or encoded in arg for arg in argv)
        assert not any(token in value for value in env.values())
        if "GIT_CONFIG_COUNT" in env:
            assert env["GIT_CONFIG_COUNT"] == "1"
            assert env["GIT_CONFIG_KEY_0"] == "http.extraheader"
            assert env["GIT_CONFIG_VALUE_0"] == f"AUTHORIZATION: basic {encoded}"
            with_token.append(argv[1])
        else:
            assert not any(encoded in value for value in env.values())
    assert {"clone", "fetch", "push"} <= set(with_token)
    assert not {"status", "commit", "add", "log", "config", "rev-parse"} & set(with_token)

    for kept in (work.path / ".git").rglob("*"):
        if kept.is_file() and kept.stat().st_size < 1_000_000:
            content = kept.read_bytes()
            assert token.encode() not in content, kept
            assert encoded.encode() not in content, kept
    config = (work.path / ".git" / "config").read_text()
    assert "extraheader" not in config.lower()
    assert git(work.path, "remote", "get-url", "origin") == url


def test_without_a_token_git_is_given_no_header(tmp_path, url, other):
    for token in (None, lambda: None, lambda: ""):
        run = Recorder()
        work = WorkingCopy(tmp_path / f"work-{len(list(tmp_path.iterdir()))}", url, token=token, run=run)
        work.clone()
        work.fetch()
        assert run.calls
        for _, env, _ in run.calls:
            assert not any(name.startswith("GIT_CONFIG_KEY") for name in env)
            assert "GIT_CONFIG_COUNT" not in env


def test_the_token_is_asked_for_each_time(tmp_path, url, other):
    tokens = iter(f"token-{n}" for n in range(1000))
    run = Recorder()
    work = WorkingCopy(tmp_path / "work", url, token=lambda: next(tokens), run=run)
    work.clone()
    work.fetch()
    values = [env["GIT_CONFIG_VALUE_0"] for _, env, _ in run.calls if "GIT_CONFIG_VALUE_0" in env]
    assert len(values) == len(set(values)) >= 2


def test_git_is_given_none_of_this_process_s_credentials(tmp_path, url, other, monkeypatch):
    secrets = {
        "AWS_SECRET_ACCESS_KEY": "aws-secret", "AWS_SESSION_TOKEN": "aws-session",
        "GITHUB_TOKEN": "github-secret", "GITHUB_APP_KEY_SECRET_ARN": "arn:secret",
        "GH_TOKEN": "gh-secret", "GIT_ASKPASS": "/bin/echo", "SSH_AUTH_SOCK": "/tmp/agent",
    }
    for name, value in secrets.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("LANG", "C.UTF-8")
    run = Recorder()
    work = WorkingCopy(tmp_path / "work", url, token=lambda: "a-token", run=run)

    everything(work, other)

    allowed = {
        "PATH", "HOME", "LANG", "GIT_TERMINAL_PROMPT", "GIT_CONFIG_NOSYSTEM", "GIT_CONFIG_GLOBAL",
        "GIT_LITERAL_PATHSPECS", "GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0", "GIT_CONFIG_VALUE_0",
        "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL",
    }
    for argv, env, kwargs in run.calls:
        assert set(env) <= allowed, argv
        assert not any(name.startswith(("AWS_", "GITHUB_")) for name in env)
        assert not set(secrets.values()) & set(env.values())
        assert env["GIT_TERMINAL_PROMPT"] == "0"
        assert env["PATH"] == os.environ["PATH"] and env["LANG"] == "C.UTF-8"
        assert isinstance(argv, list) and argv[0] == "git"
        assert not kwargs.get("shell")
        assert kwargs["timeout"] == 120
        assert kwargs["cwd"] in (str(work.path), str(work.path.parent))


# --- failures -------------------------------------------------------------------


def test_a_timeout_becomes_a_reason(work):
    def slow(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, kwargs["timeout"], output=b"secret file content")

    stuck = WorkingCopy(work.path, work.url, run=slow, timeout=3)
    with pytest.raises(GitFailed) as raised:
        stuck.fetch()
    assert raised.value.reason == "timed_out"
    assert raised.value.args == ("timed_out",)
    assert raised.value.__context__ is None and raised.value.__cause__ is None


def test_no_git_becomes_a_reason(work):
    def missing(argv, **kwargs):
        raise FileNotFoundError(2, "No such file or directory", "git")

    with pytest.raises(GitFailed) as raised:
        WorkingCopy(work.path, work.url, run=missing).head()
    assert raised.value.reason == "git_missing"


def test_a_failure_carries_a_key_and_none_of_gits_output(work, origin):
    shutil.rmtree(origin)
    with pytest.raises(GitFailed) as raised:
        work.fetch()
    assert raised.value.reason == "fetch_failed"
    assert str(raised.value) == "fetch_failed"
    assert vars(raised.value) == {"reason": "fetch_failed"}


def test_a_push_the_server_refuses_is_push_failed(work, other, origin, monkeypatch):
    """The server's branch moves between the fetch and the push. Nothing there is replaced."""
    branch = on_branch(work)
    write(work.path, f"{SPEC}/plan.md", "a better plan\n")
    work.commit(SPEC, "better", *SIDD)
    monkeypatch.setattr(work, "fetch", lambda: None)
    theirs = other.push(branch, "docs/notes.md", "notes\n")

    with pytest.raises(GitFailed) as raised:
        work.push(branch, SPEC)

    assert raised.value.reason == "push_failed"
    assert origin_at(origin, branch) == theirs


def test_the_files_and_directories_at_a_ref_can_be_listed(tmp_path):
    """Added for the workspace: where a feature stands is read from a ref, not the working tree."""
    import subprocess as sp

    origin = tmp_path / "o.git"
    seed = tmp_path / "seed"
    sp.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    sp.run(["git", "clone", "-q", str(origin), str(seed)], check=True)
    for path in ("specs/001-a/spec.md", "specs/001-a/checklists/requirements.md", "specs/002-b/spec.md",
                 "specs/README.md"):
        (seed / path).parent.mkdir(parents=True, exist_ok=True)
        (seed / path).write_text("x")
    sp.run(["git", "-C", str(seed), "add", "."], check=True)
    sp.run(["git", "-C", str(seed), "-c", "user.name=A", "-c", "user.email=a@example.test",
            "commit", "-q", "-m", "seed"], check=True)
    sp.run(["git", "-C", str(seed), "push", "-q", "origin", "HEAD:main"], check=True)
    copy = clone.WorkingCopy(tmp_path / "work", str(origin))
    copy.clone()
    assert copy.list_at("origin/main", "specs/001-a") == ["checklists/requirements.md", "spec.md"]
    assert copy.directories_at("origin/main", "specs") == ["001-a", "002-b"]
    assert copy.list_at("origin/main", "specs/999-none") == []
    assert copy.directories_at("origin/nowhere", "specs") == []


def test_the_token_is_held_to_the_host_it_is_for(tmp_path):
    copy = clone.WorkingCopy(tmp_path / "w", "https://github.com/Org/repo.git", token=lambda: "t")
    assert copy._header_key() == "http.https://github.com/.extraheader"
    assert clone.WorkingCopy(tmp_path / "w", str(tmp_path))._header_key() == "http.extraheader"

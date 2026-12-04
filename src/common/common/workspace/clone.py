"""A working copy of one repository, kept with git.

The agent works on a repository in a clone of its own. This module is that
clone and nothing more. It knows nothing of the agent, of sessions or of
GitHub's API: it is given a directory, an address and a way to ask for a token.

- Every git command is run in one place, `_git`, as a list of arguments and
  never through a shell, with a time limit and a small environment of its own.
  Nothing of this process's credentials is handed to git, and git reads no
  configuration but the working copy's.
- The token is given to git for one command at a time, in that command's
  environment. It is never in an argument, in the address or in the working
  copy's configuration, so nothing that later runs in the working copy finds it.
- The clone leaves file contents on the server until they are needed, so that
  every branch and its history are there and a large repository is still quick.
  A command that may have to go back for contents is given the token as well.
- A push only ever adds to the branch. When other people's commits are there
  first they are either merged in, or the push is refused and they are named.
  There is no code here that can replace a commit on the server.
- A failure is turned into one key, at the place it happens. Only the key
  travels on.

Nothing here logs or prints. Git's output can quote a file, so none of it is
kept on an exception.
"""

import base64
import dataclasses
import os
import pathlib
import re
import shutil
import subprocess
import urllib.parse

REMOTE = "origin"
TIMEOUT_SECONDS = 120

# What git is allowed to inherit from this process. Everything else is left out.
INHERITED = ("PATH", "HOME", "LANG")

# A branch's name, narrowly. It can never be read as an option or as a range.
BRANCH = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,200}$")


class GitFailed(Exception):
    """Git could not do what was asked. The reason is one of a fixed set of keys, and nothing else.

    The keys: git_missing, timed_out, no_working_copy, bad_url, bad_branch, bad_ref,
    bad_path, clone_failed, fetch_failed, no_default_branch, detached, no_such_branch,
    branch_exists, not_checked_out, checkout_failed, status_failed, restore_failed,
    commit_failed, read_failed, push_failed, merge_conflict, merge_failed,
    local_changes, reset_failed.
    """

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


@dataclasses.dataclass
class Incoming:
    """One commit on the server's branch that the local branch does not have."""

    sha: str
    author: str   # the author's name only
    files: tuple  # the paths it changed, from the repository's root


@dataclasses.dataclass
class PushResult:
    """How a push ended."""

    pushed: bool
    brought_in: tuple = ()  # paths changed by other people's commits, merged in before pushing
    blocked_by: tuple = ()  # the commits that touch the protected directory; nothing was pushed or merged


def _prefix(prefix):
    """Return a directory inside the repository as git wants it, or "" for all of it."""
    text = str(prefix or "")
    if text.startswith("/") or ".." in text.split("/"):
        raise GitFailed("bad_path")
    return text.strip("/")


def _under(path, prefix):
    return not prefix or path == prefix or path.startswith(prefix + "/")


def _branch(name):
    name = str(name or "")
    if not BRANCH.match(name) or ".." in name or name.endswith("/") or name.endswith(".lock"):
        raise GitFailed("bad_branch")
    return name


def _ref(name):
    """Refuse a ref that git could read as an option."""
    name = str(name or "")
    if not name or name.startswith("-") or any(c.isspace() for c in name):
        raise GitFailed("bad_ref")
    return name


def _names(text):
    """Return the paths in output that git ended with NUL bytes."""
    return [name for name in text.split("\0") if name]


class WorkingCopy:
    """One clone of one repository, and what may be done to it."""

    def __init__(self, path, url, token=None, run=subprocess.run, timeout=TIMEOUT_SECONDS):
        self.path = pathlib.Path(path)
        self.url = str(url)
        self.token = token      # a callable returning the token as it is now, or None
        self.run = run
        self.timeout = timeout
        self._identity = None   # (name, email) of the last commit made here, for a merge's commit

    # --- running git ----------------------------------------------------------

    def _header_key(self):
        """Return the setting that carries the token, held to the one host it is for.

        Left unscoped, git would send the token to any https host a command
        reached, such as one a redirect pointed at. Scoped to the address's own
        host it goes nowhere else. An address that is not https has no host to
        scope to; only the tests use one.
        """
        parts = urllib.parse.urlsplit(str(self.url))
        if parts.scheme == "https" and parts.hostname:
            return f"http.https://{parts.hostname}/.extraheader"
        return "http.extraheader"

    def _environment(self, auth):
        """Return what one git command is allowed to see."""
        env = {name: os.environ[name] for name in INHERITED if name in os.environ}
        env.update({
            "GIT_TERMINAL_PROMPT": "0",       # Fail, do not wait for a person to type a password.
            "GIT_CONFIG_NOSYSTEM": "1",       # A machine's or a user's configuration can name a
            "GIT_CONFIG_GLOBAL": os.devnull,  # credential helper, and that would be a credential.
            "GIT_LITERAL_PATHSPECS": "1",     # A directory's name is a name, never a pattern.
        })
        token = self.token() if auth and self.token else None
        if token:
            basic = base64.b64encode(f"x-access-token:{token}".encode("utf-8")).decode("ascii")
            env.update({
                "GIT_CONFIG_COUNT": "1",
                "GIT_CONFIG_KEY_0": self._header_key(),
                "GIT_CONFIG_VALUE_0": f"AUTHORIZATION: basic {basic}",
            })
        return env

    def _git(self, args, reason, ok=(0,), auth=False, where=None, extra=None):
        """Run one git command. Return (exit code, what it printed).

        `ok` is the exit codes that are answers. Any other, or no answer at all,
        raises GitFailed with `reason`. `auth` is set for a command that may talk
        to the server, which with this kind of clone includes one that needs a
        file's contents.
        """
        cwd = pathlib.Path(where) if where is not None else self.path
        if not cwd.is_dir():
            raise GitFailed("no_working_copy")
        env = self._environment(auth)
        env.update(extra or {})
        done = None
        try:
            done = self.run(
                ["git", *args], cwd=str(cwd), env=env, timeout=self.timeout,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired:
            reason = "timed_out"
        except FileNotFoundError:
            reason = "git_missing"
        except Exception:
            pass  # Whatever went wrong, only the key is kept.
        # Raised here, outside the handler, so that nothing of the error travels with it.
        if done is None or done.returncode not in ok:
            raise GitFailed(reason)
        out = done.stdout or ""
        if isinstance(out, bytes):
            out = out.decode("utf-8", "replace")
        return done.returncode, out

    def _has(self, ref):
        code, _ = self._git(["show-ref", "--verify", "--quiet", ref], "read_failed", ok=(0, 1))
        return code == 0

    def _on(self, branch):
        """Insist that `branch` is the one checked out, since a merge lands on whatever is."""
        if self.current_branch() != branch:
            raise GitFailed("not_checked_out")

    def _as(self, name, email):
        return {
            "GIT_AUTHOR_NAME": name, "GIT_AUTHOR_EMAIL": email,
            "GIT_COMMITTER_NAME": name, "GIT_COMMITTER_EMAIL": email,
        }

    def _merging_as(self):
        """Return who a merge's commit is made by: whoever committed here last.

        A working copy that was cloned again has made no commit yet. Then it is
        the author of the commit the branch is at, which is the agent's own
        whenever there is anything to merge.
        """
        if self._identity:
            return self._as(*self._identity)
        _, out = self._git(["log", "-1", "--format=%an%x00%ae"], "read_failed")
        name, _, email = out.strip().partition("\0")
        return self._as(name, email)

    # --- the clone ------------------------------------------------------------

    def exists(self):
        """Say whether a usable clone of this repository is at the path."""
        if not (self.path / ".git").is_dir():
            return False
        try:
            code, out = self._git(["config", "--get", "remote.origin.url"], "read_failed", ok=(0, 1))
        except GitFailed:
            return False
        return code == 0 and out.strip() == self.url

    def clone(self):
        """Clone the repository, leaving file contents on the server until they are needed.

        Not a shallow clone: every branch and its history must be here for
        branches and merges to work.
        """
        try:
            parts = urllib.parse.urlsplit(self.url)
            carries_secret = bool(parts.username or parts.password)
        except ValueError:
            carries_secret = True
        if carries_secret:
            raise GitFailed("bad_url")  # A token in the address would be written to the configuration.
        was_there = self.path.exists()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._git(
                ["clone", "--quiet", "--filter=blob:none", "--origin", REMOTE, "--", self.url, str(self.path)],
                "clone_failed", auth=True, where=self.path.parent)
        except GitFailed:
            if not was_there:
                shutil.rmtree(self.path, ignore_errors=True)  # Half a clone must not pass for one.
            raise

    def fetch(self):
        """Learn what is on the server now, and forget branches that were deleted there."""
        self._git(["fetch", "--quiet", "--prune", REMOTE], "fetch_failed", auth=True)

    # --- branches -------------------------------------------------------------

    def default_branch(self):
        """Return the server's main branch by name, as the clone recorded it."""
        ask = ["symbolic-ref", "--quiet", "--short", f"refs/remotes/{REMOTE}/HEAD"]
        code, out = self._git(ask, "no_default_branch", ok=(0, 1))
        if code != 0:
            self._git(["remote", "set-head", REMOTE, "--auto"], "no_default_branch", auth=True)
            _, out = self._git(ask, "no_default_branch")
        name = out.strip().removeprefix(f"{REMOTE}/")
        if not name:
            raise GitFailed("no_default_branch")
        return name

    def current_branch(self):
        _, out = self._git(["branch", "--show-current"], "read_failed")
        name = out.strip()
        if not name:
            raise GitFailed("detached")
        return name

    def has_remote_branch(self, branch):
        """Say whether the server had this branch when it was last fetched."""
        return self._has(f"refs/remotes/{REMOTE}/{_branch(branch)}")

    def remote_branches(self, prefix=""):
        """Return the server's branches whose names begin with `prefix`, as last fetched."""
        _, out = self._git(
            ["for-each-ref", "--format=%(refname:lstrip=3)", f"refs/remotes/{REMOTE}"], "read_failed")
        names = [name for name in out.splitlines() if name and name != "HEAD"]
        return sorted(name for name in names if name.startswith(prefix))

    def checkout(self, branch):
        """Check out a branch that exists here or on the server, following the server's."""
        branch = _branch(branch)
        if self._has(f"refs/heads/{branch}"):
            self._git(["checkout", "--quiet", branch, "--"], "checkout_failed", auth=True)
        elif self.has_remote_branch(branch):
            self._git(
                ["checkout", "--quiet", "-b", branch, "--track", f"{REMOTE}/{branch}", "--"],
                "checkout_failed", auth=True)
        else:
            raise GitFailed("no_such_branch")

    def create_branch(self, branch, start=None):
        """Make a branch and check it out.

        It starts from the server's main branch as last fetched, not the local
        one, which may be behind. A name already used here or on the server is
        refused, so that nobody's branch is picked up by accident.
        """
        branch = _branch(branch)
        if self._has(f"refs/heads/{branch}") or self.has_remote_branch(branch):
            raise GitFailed("branch_exists")
        start = _ref(start) if start else f"{REMOTE}/{self.default_branch()}"
        self._git(
            ["checkout", "--quiet", "--no-track", "-b", branch, start, "--"],
            "checkout_failed", auth=True)

    # --- what has changed here ------------------------------------------------

    def changed(self, prefix=""):
        """Return the paths under `prefix` that differ from the last commit.

        Changed, deleted and new files are all listed. Ignored files are not.
        """
        prefix = _prefix(prefix)
        _, out = self._git(
            ["status", "--porcelain=v1", "-z", "--untracked-files=all", "--", prefix or "."],
            "status_failed")
        found = set()
        entries = out.split("\0")
        at = 0
        while at < len(entries):
            entry = entries[at]
            at += 1
            if len(entry) < 4:
                continue
            found.add(entry[3:])
            if entry[0] in "RC" and at < len(entries):
                if entry[0] == "R":
                    found.add(entries[at])  # A rename's old name follows as an entry of its own.
                at += 1
        return sorted(path for path in found if _under(path, prefix))

    def restore(self, prefix):
        """Throw away everything under `prefix` that is not committed, new files included."""
        prefix = _prefix(prefix)
        spec = prefix or "."
        self._git(["reset", "--quiet", "--", spec], "restore_failed")
        # Checking out a directory the commit does not have is an error, so look first.
        _, tracked = self._git(["ls-tree", "-r", "-z", "--name-only", "HEAD", "--", spec], "restore_failed")
        if _names(tracked):
            self._git(["checkout", "--quiet", "HEAD", "--", spec], "restore_failed", auth=True)
        self._git(["clean", "--quiet", "-f", "-d", "--", spec], "restore_failed")

    def commit(self, prefix, message, author_name, author_email):
        """Commit what changed under `prefix`, and only that. Return the new commit's id.

        Returns None when nothing under `prefix` changed. A path outside it is
        never committed, even one that somebody has already staged.
        """
        prefix = _prefix(prefix)
        spec = prefix or "."
        if not self.changed(prefix):
            return None
        self._git(["add", "--all", "--", spec], "commit_failed")
        code, _ = self._git(
            ["diff", "--cached", "--quiet", "HEAD", "--", spec], "commit_failed", ok=(0, 1))
        if code == 0:
            return None
        self._identity = (author_name, author_email)
        # Naming the paths makes git commit those and leave the rest of what is staged alone.
        self._git(
            ["commit", "--quiet", "--only", "-m", message, "--", spec],
            "commit_failed", extra=self._as(author_name, author_email))
        return self.head()

    # --- other people's commits -----------------------------------------------

    def _incoming(self, branch):
        """Return the server's commits the local branch lacks, oldest first, as last fetched."""
        if not self._has(f"refs/heads/{branch}"):
            raise GitFailed("no_such_branch")
        if not self.has_remote_branch(branch):
            return []
        _, out = self._git(
            ["log", "--reverse", "--format=%H%x00%P%x00%an",
             f"refs/heads/{branch}..refs/remotes/{REMOTE}/{branch}", "--"],
            "read_failed")
        commits = []
        for line in out.splitlines():
            sha, parents, author = (line.split("\0") + ["", ""])[:3]
            if not sha:
                continue
            parents = parents.split()
            if len(parents) > 1:
                # A merge is judged by what it changed on the branch it was made on. Compared
                # with the other side it would seem to change every file the branch has.
                args = ["diff-tree", "-r", "-z", "--name-only", parents[0], sha]
            else:
                args = ["diff-tree", "-r", "-z", "--name-only", "--no-commit-id", "--root", sha]
            _, names = self._git(args, "read_failed")
            commits.append(Incoming(sha=sha, author=author, files=tuple(sorted(_names(names)))))
        return commits

    def incoming(self, branch):
        """Fetch, then return the commits on the server's branch that the local one lacks.

        Oldest first. Empty when the server does not have the branch yet.
        """
        branch = _branch(branch)
        self.fetch()
        return self._incoming(branch)

    def _send(self, branch):
        # A plain push. The server refuses it if the branch has moved again, and that is wanted.
        self._git(
            ["push", "--quiet", REMOTE, f"refs/heads/{branch}:refs/heads/{branch}"],
            "push_failed", auth=True)

    def _merge(self, branch):
        """Merge the server's branch into the one checked out. Return the files in conflict.

        When any file conflicts the merge is undone, and the working copy is as it was.
        """
        code, _ = self._git(
            ["merge", "--quiet", "--no-edit", f"refs/remotes/{REMOTE}/{branch}"],
            "merge_failed", ok=(0, 1, 2, 128), auth=True, extra=self._merging_as())
        if code == 0:
            return ()
        begun, _ = self._git(["rev-parse", "--quiet", "--verify", "MERGE_HEAD"], "merge_failed", ok=(0, 1))
        if begun != 0:
            raise GitFailed("merge_failed")  # It never started: an uncommitted file was in its way.
        _, names = self._git(
            ["diff", "--name-only", "-z", "--diff-filter=U"], "merge_failed")
        self._git(["merge", "--abort"], "merge_failed", auth=True)
        conflicted = tuple(sorted(_names(names)))
        if not conflicted:
            raise GitFailed("merge_failed")
        return conflicted

    def push(self, branch, protected_prefix):
        """Send the local branch to the server without ever replacing a commit there.

        When the server has commits the local branch lacks, they decide it. If
        any of them touches `protected_prefix`, nothing is merged or pushed and
        they are returned in `blocked_by`. Otherwise they are merged in first
        and the paths they changed are returned in `brought_in`.
        """
        branch = _branch(branch)
        protected = _prefix(protected_prefix)
        self._on(branch)
        self.fetch()
        incoming = self._incoming(branch)
        if not incoming:
            self._send(branch)
            return PushResult(pushed=True)
        blocked = tuple(
            commit for commit in incoming if any(_under(path, protected) for path in commit.files))
        if blocked:
            return PushResult(pushed=False, blocked_by=blocked)
        if self._merge(branch):
            raise GitFailed("merge_conflict")
        self._send(branch)
        brought_in = sorted({path for commit in incoming for path in commit.files})
        return PushResult(pushed=True, brought_in=tuple(brought_in))

    def take_remote(self, branch, prefix):
        """Give up the local branch for the server's.

        Fetches, throws away what is uncommitted under `prefix`, and moves the
        branch to where the server's is. Local commits the server does not have
        are dropped. An uncommitted change outside `prefix` is kept where it
        can be; where it cannot, this raises GitFailed("local_changes") and the
        branch is not moved.
        """
        branch = _branch(branch)
        self._on(branch)
        self.fetch()
        if not self.has_remote_branch(branch):
            raise GitFailed("no_such_branch")
        self.restore(prefix)
        code, _ = self._git(
            ["reset", "--quiet", "--keep", f"refs/remotes/{REMOTE}/{branch}", "--"],
            "reset_failed", ok=(0, 1, 128), auth=True)
        if code != 0:
            raise GitFailed("local_changes" if self.changed() else "reset_failed")

    def merge_remote(self, branch):
        """Fetch, then merge the server's branch into the local one, and push nothing.

        Returns () when it merged cleanly. When any file conflicts, the merge
        is undone, the working copy is left as it was, and the conflicting
        paths are returned.
        """
        branch = _branch(branch)
        self._on(branch)
        self.fetch()
        if not self.has_remote_branch(branch):
            raise GitFailed("no_such_branch")
        return self._merge(branch)

    # --- reading --------------------------------------------------------------

    def diff_names(self, base, head="HEAD"):
        """Return the paths that differ between two refs."""
        _, out = self._git(
            ["diff", "--name-only", "-z", "--no-renames", _ref(base), _ref(head), "--"], "bad_ref")
        return sorted(_names(out))

    def head(self):
        _, out = self._git(["rev-parse", "--verify", "HEAD"], "read_failed")
        return out.strip()

    def show(self, ref, path):
        """Return a file's text as it is at a ref, or None when it is not there."""
        ref = _ref(ref)
        path = _prefix(path)
        if not path:
            return None
        code, listed = self._git(["ls-tree", "-z", ref, "--", path], "read_failed", ok=(0, 128))
        if code != 0:
            return None
        for entry in _names(listed):
            about, _, name = entry.partition("\t")
            if name == path and about.split()[1:2] == ["blob"]:
                _, out = self._git(["cat-file", "blob", f"{ref}:{path}"], "read_failed", auth=True)
                return out
        return None

    def list_at(self, ref, prefix):
        """Return the files under a directory as they are at a ref, relative to it. Empty when none."""
        ref = _ref(ref)
        prefix = _prefix(prefix)
        if not prefix:
            return []
        code, listed = self._git(
            ["ls-tree", "-r", "-z", "--name-only", ref, "--", prefix + "/"], "read_failed", ok=(0, 128))
        if code != 0:
            return []
        return sorted(name[len(prefix) + 1:] for name in _names(listed) if _under(name, prefix))

    def directories_at(self, ref, prefix):
        """Return the names of the directories directly under one at a ref. Empty when none."""
        ref = _ref(ref)
        prefix = _prefix(prefix)
        if not prefix:
            return []
        code, listed = self._git(["ls-tree", "-z", ref, "--", prefix + "/"], "read_failed", ok=(0, 128))
        if code != 0:
            return []
        found = []
        for entry in _names(listed):
            about, _, name = entry.partition("\t")
            if about.split()[1:2] == ["tree"]:
                found.append(name[len(prefix) + 1:])
        return sorted(found)

    def is_ancestor(self, ancestor, descendant):
        """Say whether everything in `ancestor` is already in `descendant`."""
        code, _ = self._git(
            ["merge-base", "--is-ancestor", _ref(ancestor), _ref(descendant)], "bad_ref", ok=(0, 1))
        return code == 0

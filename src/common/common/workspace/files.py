"""Files in a working copy: read anywhere in it, write in one place.

A model is given a git working copy of a repository. It may list, search and
read files anywhere in that copy, and may write only inside the few paths it
was opened with. Every limit on that is kept here, in code, whatever the model
was told. What the model gives as a path, a pattern or content is not trusted.

- Every path is relative to the top of the working copy. An absolute path, a
  `..`, an empty path and a NUL character are refused.
- A path is followed through its symbolic links before it is judged. One that
  ends outside the working copy is refused, for reading as for writing.
- Nothing under `.git` is listed, searched, read or written.
- A file is written only when the place it really is, links followed, is inside
  a writable path. A symbolic link is never written through, and a directory is
  never written over.
- A pattern is held to the same rules as a path, and matches files only.
- What comes back is cut: MAX_CHARS of a file, MAX_PATHS of a list, MAX_LINES
  of a search.

A refusal is a Refused, and its text is one sentence fit to hand to the model.
It names the path as the model gave it, never where the working copy is, and
never a file's content.

This module knows nothing of the agent, a session or Spec Kit. It does not log.

What it does not close: a path is judged and then opened, and those are two
moments. Something else changing the working copy between them, such as a
script that is running, could swap a directory for a link. The caller keeps
writing and running apart.
"""

import glob
import os
import re
import stat

MAX_CHARS = 30_000     # of one file returned by read
MAX_PATHS = 2_000      # returned by list
MAX_LINES = 200        # returned by search
MAX_WRITE_CHARS = 200_000

LINE_CHARS = 300               # of one line returned by search
MAX_SEARCH_BYTES = 2_000_000   # a file larger than this is not searched
MAX_PATTERN_CHARS = 300
SHOWN_CHARS = 200              # of a path repeated in a refusal

GIT = ".git"

NOT_GIT = "Nothing under .git is read or written."
OUTSIDE = "That path leads outside the repository, so it is refused."


class Refused(Exception):
    """The request is not allowed or cannot be met.

    str(error) is one plain sentence fit to hand to the model, naming no absolute path.
    """


def _parts(path):
    """Return a relative path's components, or refuse it."""
    if not isinstance(path, str) or not path:
        raise Refused("A path is needed, relative to the top of the repository.")
    if "\0" in path:
        raise Refused("A path cannot hold a NUL character.")
    if path.startswith("/") or os.path.isabs(path):
        raise Refused("Paths are relative to the top of the repository. An absolute path is refused.")
    parts = tuple(part for part in path.split("/") if part not in ("", "."))
    if ".." in parts:
        raise Refused("A path cannot hold '..'. Give it from the top of the repository.")
    if not parts:
        raise Refused("A path to a file is needed, relative to the top of the repository.")
    return parts


def _names_git(parts):
    """Say whether any component is .git, in any case: some file systems ignore case."""
    return any(part.casefold() == GIT for part in parts)


def _shown(parts):
    """A path as the model gave it, made safe to repeat in a sentence."""
    text = "/".join(parts)
    text = "".join(character if character.isprintable() else "?" for character in text)
    return text if len(text) <= SHOWN_CHARS else text[:SHOWN_CHARS] + "..."


class Files:
    """The files of one working copy, with the paths that may be written."""

    def __init__(self, root, writable=()):
        self.root = os.path.realpath(os.fspath(root))
        if not os.path.isdir(self.root):
            raise ValueError("The working copy's root must be a directory.")
        if isinstance(writable, (str, bytes)):
            raise ValueError("The writable paths must be a list of relative paths.")
        entries = []
        for entry in writable:
            try:
                parts = _parts(entry)
            except Refused:
                raise ValueError("A writable path must be relative and inside the working copy.") from None
            if _names_git(parts):
                raise ValueError("A writable path cannot be under .git.")
            entries.append(parts)
        self.writable = tuple(entries)

    # Reading

    def list(self, pattern="**/*"):
        """Return (paths, truncated): the files matching a pattern, sorted."""
        paths = self._matching(pattern)
        return paths[:MAX_PATHS], len(paths) > MAX_PATHS

    def search(self, text, pattern="**/*"):
        """Return (matches, truncated): each match is (path, line number, line)."""
        if not isinstance(text, str) or not text:
            raise Refused("Some text to search for is needed.")
        matches = []
        for path in self._matching(pattern):
            try:
                with open(os.path.join(self.root, path), "rb") as file:
                    data = file.read(MAX_SEARCH_BYTES + 1)
            except OSError:
                continue
            if len(data) > MAX_SEARCH_BYTES or b"\0" in data:
                continue
            try:
                content = data.decode("utf-8")
            except UnicodeDecodeError:
                continue
            if text not in content:
                continue
            for number, line in enumerate(content.split("\n"), 1):
                if text in line:
                    if len(matches) == MAX_LINES:
                        return matches, True
                    matches.append((path, number, line.rstrip("\r")[:LINE_CHARS]))
        return matches, False

    def read(self, path):
        """Return (content, truncated): one file's text, cut to MAX_CHARS."""
        shown, resolved, _ = self._resolve(path)
        try:
            mode = os.stat(resolved).st_mode
        except (FileNotFoundError, NotADirectoryError):
            raise Refused(f"There is no file at {shown}.") from None
        except OSError:
            raise Refused(f"{shown} could not be read.") from None
        if stat.S_ISDIR(mode):
            raise Refused(f"{shown} is a directory, not a file. List it to see what it holds.")
        if not stat.S_ISREG(mode):
            raise Refused(f"{shown} is not an ordinary file, so it is not read.")
        try:
            with open(resolved, encoding="utf-8", newline="") as file:
                content = file.read(MAX_CHARS + 1)
        except UnicodeDecodeError:
            raise Refused(f"{shown} is not UTF-8 text, so it cannot be read.") from None
        except OSError:
            raise Refused(f"{shown} could not be read.") from None
        return content[:MAX_CHARS], len(content) > MAX_CHARS

    # Writing

    def may_write(self, path):
        """Say whether a file may be written at this path."""
        try:
            self._target(path)
        except Refused:
            return False
        return True

    def write(self, path, content):
        """Create or replace a file. Its parent directories are created."""
        if not isinstance(content, str):
            raise Refused("What is written must be text.")
        if len(content) > MAX_WRITE_CHARS:
            raise Refused(f"That is too long to write: a file may hold {MAX_WRITE_CHARS:,} characters at most.")
        shown, resolved = self._target(path)
        self._put(shown, resolved, content)

    def edit(self, path, old, new):
        """Replace the one place `old` is found in a file with `new`."""
        if not isinstance(old, str) or not old:
            raise Refused("The passage to replace is needed.")
        if not isinstance(new, str):
            raise Refused("What replaces the passage must be text.")
        shown, resolved = self._target(path)
        if not os.path.isfile(resolved):
            raise Refused(f"There is no file at {shown}.")
        try:
            with open(resolved, "rb") as file:
                data = file.read(MAX_WRITE_CHARS * 4 + 1)
        except OSError:
            raise Refused(f"{shown} could not be read.") from None
        if len(data) > MAX_WRITE_CHARS * 4:
            raise Refused(f"{shown} is too long to edit.")
        try:
            content = data.decode("utf-8")
        except UnicodeDecodeError:
            raise Refused(f"{shown} is not UTF-8 text, so it cannot be edited.") from None
        first = content.find(old)
        if first == -1:
            raise Refused(f"That passage is not in {shown}. Nothing was changed.")
        if content.find(old, first + 1) != -1:
            raise Refused(
                f"That passage is in {shown} more than once. Nothing was changed. "
                "Give more of the text around it, so it is found once."
            )
        changed = content[:first] + new + content[first + len(old):]
        if len(changed) > MAX_WRITE_CHARS:
            raise Refused(f"That would make {shown} too long: a file may hold {MAX_WRITE_CHARS:,} characters at most.")
        self._put(shown, resolved, changed)

    # The rules

    def _inside(self, resolved):
        """Return a resolved path's components below the root, or None when it is not below it."""
        if resolved == self.root:
            return ()
        prefix = self.root.rstrip("/") + "/"
        if not resolved.startswith(prefix):
            return None
        return tuple(resolved[len(prefix):].split("/"))

    def _git_id(self):
        """Return what identifies the working copy's .git on disk, or None."""
        try:
            found = os.stat(os.path.join(self.root, GIT))
        except OSError:
            return None
        return found.st_dev, found.st_ino

    def _is_git(self, inside):
        """Say whether a path below the root is .git or under it, whatever it is spelt as."""
        git = self._git_id()
        if git is None:
            return False
        path = self.root
        for part in inside:
            path = os.path.join(path, part)
            try:
                found = os.stat(path)
            except OSError:
                return False
            if (found.st_dev, found.st_ino) == git:
                return True
        return False

    def _resolve(self, path):
        """Return (the path to show, where it really is, its components there), or refuse it."""
        parts = _parts(path)
        if _names_git(parts):
            raise Refused(NOT_GIT)
        resolved = os.path.realpath(os.path.join(self.root, *parts))
        inside = self._inside(resolved)
        if inside is None:
            raise Refused(OUTSIDE)
        if _names_git(inside) or self._is_git(inside):
            raise Refused(NOT_GIT)
        return _shown(parts), resolved, inside

    def _target(self, path):
        """Return (the path to show, where to write), or refuse to write there."""
        parts = _parts(path)
        if _names_git(parts):
            raise Refused(NOT_GIT)
        shown = _shown(parts)
        if os.path.islink(os.path.join(self.root, *parts)):
            raise Refused(f"{shown} is a symbolic link, and a link is never written through.")
        _, resolved, inside = self._resolve(path)
        # Judged by where it really is: a link among the parents does not move the line.
        if not any(inside[:len(entry)] == entry for entry in self.writable):
            if not self.writable:
                raise Refused("Nothing may be written in this repository now.")
            allowed = ", ".join("/".join(entry) for entry in self.writable)
            raise Refused(f"{shown} may not be written. Writing is allowed only inside: {allowed}.")
        try:
            mode = os.lstat(resolved).st_mode
        except FileNotFoundError:
            return shown, resolved
        except OSError:
            raise Refused(f"{shown} could not be written.") from None
        if stat.S_ISDIR(mode):
            raise Refused(f"{shown} is a directory. Give the path of a file inside it.")
        if not stat.S_ISREG(mode):
            raise Refused(f"{shown} is not an ordinary file, so it is not written.")
        return shown, resolved

    def _put(self, shown, resolved, content):
        """Write text to a place _target allowed."""
        failed = Refused(f"{shown} could not be written.")
        try:
            data = content.encode("utf-8")
        except UnicodeEncodeError:
            raise Refused("That text cannot be written as UTF-8.") from None
        try:
            os.makedirs(os.path.dirname(resolved), exist_ok=True)
        except OSError:
            raise failed from None
        if os.path.realpath(resolved) != resolved:  # It moved while the directories were made.
            raise Refused(OUTSIDE)
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
        try:
            descriptor = os.open(resolved, flags, 0o644)
        except OSError:
            raise failed from None
        try:
            with os.fdopen(descriptor, "wb") as file:
                file.write(data)
        except OSError:
            raise failed from None

    def _matching(self, pattern):
        """Return every file's path that matches a pattern, sorted, with .git left out."""
        wanted = _pattern(pattern)
        git = self._git_id()
        found = []
        for directory, names, files in os.walk(self.root):
            names[:] = [name for name in names if not self._git_entry(directory, name, git)]
            below = self._inside(directory)
            for name in files:
                if name.casefold() == GIT:
                    continue
                path = "/".join((*below, name))
                if wanted(path) and self._listable(os.path.join(directory, name)):
                    found.append(path)
        return sorted(found)

    def _git_entry(self, directory, name, git):
        if name.casefold() == GIT:
            return True
        if git is None:
            return False
        try:
            found = os.lstat(os.path.join(directory, name))
        except OSError:
            return True
        return (found.st_dev, found.st_ino) == git

    def _listable(self, full):
        """Say whether a path is an ordinary file, or a link to one inside the working copy."""
        try:
            mode = os.lstat(full).st_mode
        except OSError:
            return False
        if stat.S_ISREG(mode):
            return True
        if not stat.S_ISLNK(mode):
            return False
        resolved = os.path.realpath(full)
        inside = self._inside(resolved)
        if inside is None or _names_git(inside) or self._is_git(inside):
            return False
        return os.path.isfile(resolved)


def _pattern(pattern):
    """Return a function that says whether a relative path matches a glob pattern, or refuse the pattern."""
    if not isinstance(pattern, str) or not pattern:
        raise Refused("A pattern is needed, such as **/*.md.")
    if "\0" in pattern:
        raise Refused("A pattern cannot hold a NUL character.")
    if len(pattern) > MAX_PATTERN_CHARS:
        raise Refused(f"That pattern is too long: {MAX_PATTERN_CHARS} characters at most.")
    if pattern.startswith("/") or os.path.isabs(pattern):
        raise Refused("Patterns are relative to the top of the repository. An absolute pattern is refused.")
    parts = [part for part in pattern.split("/") if part not in ("", ".")]
    if ".." in parts:
        raise Refused("A pattern cannot hold '..'. Give it from the top of the repository.")
    if not parts:
        raise Refused("A pattern is needed, such as **/*.md.")
    cleaned = "/".join(parts)
    try:
        # A directory's own name also stands for everything in it.
        matchers = [
            re.compile(glob.translate(each, recursive=True, include_hidden=True, seps="/"))
            for each in (cleaned, cleaned + "/**")
        ]
    except (re.error, ValueError):
        raise Refused("That pattern could not be understood. Try one such as **/*.md.") from None
    return lambda path: any(matcher.match(path) for matcher in matchers)

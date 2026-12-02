"""Running a script from a working copy's own Spec Kit scripts, and nothing else.

A model is given a git working copy of a repository, and may ask for one of the
scripts GitHub Spec Kit installed under `.specify/scripts/` to be run. Every
limit on that is kept here, in code, whatever the model was told. The script's
name and its arguments are not trusted.

- The script is named by a path relative to the top of the working copy. It is
  followed through its symbolic links, and must then be an ordinary file inside
  `.specify/scripts/`. An absolute path, a `..`, a script anywhere else, a link
  that leads out of that directory, a directory and a missing file are refused.
- It is run without a shell, as `bash <script>` or `python <script>` by its
  ending. Any other ending is refused. Arguments are passed as they are, each
  its own word; there are 20 at most, of 2,000 characters each.
- It runs at the top of the working copy.
- Its environment is made here and is not this process's: a PATH, an empty home
  directory, a locale, and git told not to ask for anything. No credential this
  process holds in its environment reaches it. A caller may add variables whose
  names begin SPECIFY_, and no others.
- It has TIMEOUT_SECONDS. Then it is killed, with everything it started.
- Its output is kept from the end, MAX_OUTPUT_CHARS at most.

Refused is the same class as in common.workspace.files, so one `except` serves
both. Its text is one sentence fit to hand to the model.

This module knows nothing of the agent or a session. It does not log.

What it does not close: this is a clean environment, not a sandbox. A script is
the repository's code running as this process's user. It can read what that
user can read, use the network, and write anywhere in the working copy. A
process it starts in a session of its own outlives the kill.
"""

import dataclasses
import os
import re
import signal
import stat
import subprocess
import sys
import tempfile

from common.workspace.files import Refused

SCRIPTS_DIR = ".specify/scripts"
TIMEOUT_SECONDS = 120
MAX_OUTPUT_CHARS = 20_000

MAX_ARGS = 20
MAX_ARG_CHARS = 2_000
DEFAULT_PATH = "/usr/local/bin:/usr/bin:/bin"
EXTRA_ENV = re.compile(r"^SPECIFY_[A-Za-z0-9_]*$")
CUT = "[The start of the output was cut. This is the end of it.]\n"

# Enough of each stream's end to fill the output whatever the characters are.
_KEPT_BYTES = MAX_OUTPUT_CHARS * 4 + 4


@dataclasses.dataclass
class ScriptResult:
    exit_code: int | None      # None when it timed out
    output: str                # stdout then stderr, cut to MAX_OUTPUT_CHARS from the end
    timed_out: bool


def run_in_group(command, *, cwd, env, timeout, **_):
    """Run a command as subprocess.run does, and leave nothing of it running.

    subprocess.run kills only the process it started, and then waits for the
    pipes to close, which a child of that process can hold open. Here the
    command leads a session of its own, the whole group is killed when the time
    is up and again when it ends, and output goes to files, so no pipe is
    waited on. Only the end of each stream is read back.
    """
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        process = subprocess.Popen(
            command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
            start_new_session=True,
        )
        timed_out = False
        try:
            try:
                process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
        finally:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except OSError:  # Nothing of it is left.
                pass
            process.wait()
        if timed_out:
            raise subprocess.TimeoutExpired(command, timeout, output=_tail(out), stderr=_tail(err))
        return subprocess.CompletedProcess(command, process.returncode, _tail(out), _tail(err))


def run_script(root, script, args=(), timeout=TIMEOUT_SECONDS, extra_env=None, run=run_in_group):
    """Run one of the working copy's Spec Kit scripts and return what it said.

    `run` is called as subprocess.run is, and subprocess.run may be given. The
    default also kills what the script started.
    """
    root = os.path.realpath(os.fspath(root))
    path = _script(root, script)
    command = [*_interpreter(path), path, *_args(args)]
    extra = _extra(extra_env)
    # The home directory is new and empty for each run, and removed after it. The
    # working copy's parent may hold other working copies, and the real home holds
    # git's and other tools' credentials; an empty one can hold neither.
    with tempfile.TemporaryDirectory(prefix="script-home-", ignore_cleanup_errors=True) as home:
        env = {
            "PATH": os.environ.get("PATH") or DEFAULT_PATH,
            "HOME": home,
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "GIT_TERMINAL_PROMPT": "0",
            # A machine's own git settings can name a store of credentials.
            "GIT_CONFIG_NOSYSTEM": "1",
            **extra,
        }
        try:
            done = run(
                command, cwd=root, env=env, timeout=timeout, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
            )
        except subprocess.TimeoutExpired as expired:
            return ScriptResult(None, _output(expired.stdout, expired.stderr), True)
        except OSError:
            raise Refused("That script could not be started.") from None
    return ScriptResult(done.returncode, _output(done.stdout, done.stderr), False)


def _script(root, script):
    """Return where a script really is, or refuse it."""
    if not isinstance(script, str) or not script:
        raise Refused("A script is needed, as a path under .specify/scripts.")
    if "\0" in script:
        raise Refused("A script's path cannot hold a NUL character.")
    if script.startswith("/") or os.path.isabs(script):
        raise Refused("A script is named relative to the top of the repository. An absolute path is refused.")
    parts = [part for part in script.split("/") if part not in ("", ".")]
    if ".." in parts:
        raise Refused("A script's path cannot hold '..'.")
    only = f"Only a script under {SCRIPTS_DIR} may be run."
    if not parts:
        raise Refused(only)
    resolved = os.path.realpath(os.path.join(root, *parts))
    # The directory is taken as written below the root: if it is itself a link, nothing is inside it.
    if not resolved.startswith(os.path.join(root, *SCRIPTS_DIR.split("/")) + os.sep):
        raise Refused(only)
    try:
        mode = os.stat(resolved).st_mode
    except OSError:
        raise Refused(f"There is no such script under {SCRIPTS_DIR}.") from None
    if stat.S_ISDIR(mode):
        raise Refused("That is a directory, not a script.")
    if not stat.S_ISREG(mode):
        raise Refused("That is not an ordinary file, so it is not run.")
    return resolved


def _interpreter(path):
    if path.endswith(".sh"):
        return ["bash"]
    if path.endswith(".py"):
        return [sys.executable or "python3"]
    raise Refused("Only a script ending .sh or .py may be run.")


def _args(args):
    if isinstance(args, (str, bytes)) or not isinstance(args, (list, tuple)):
        raise Refused("A script's arguments must be a list of text.")
    if len(args) > MAX_ARGS:
        raise Refused(f"A script may be given {MAX_ARGS} arguments at most.")
    for arg in args:
        if not isinstance(arg, str):
            raise Refused("A script's arguments must be a list of text.")
        if "\0" in arg:
            raise Refused("An argument cannot hold a NUL character.")
        if len(arg) > MAX_ARG_CHARS:
            raise Refused(f"An argument may be {MAX_ARG_CHARS:,} characters at most.")
    return list(args)


def _extra(extra_env):
    if extra_env is None:
        return {}
    if not isinstance(extra_env, dict):
        raise Refused("A script's extra settings must be names and values.")
    for name, value in extra_env.items():
        if not isinstance(name, str) or not EXTRA_ENV.match(name):
            raise Refused("A script may be given only settings whose names begin SPECIFY_.")
        if not isinstance(value, str) or "\0" in value:
            raise Refused("A setting given to a script must be text.")
    return dict(extra_env)


def _tail(file):
    size = file.seek(0, os.SEEK_END)
    file.seek(max(0, size - _KEPT_BYTES))
    return file.read()


def _text(stream):
    if stream is None:
        return ""
    if isinstance(stream, bytes):
        return stream.decode("utf-8", errors="replace")
    return str(stream)


def _output(stdout, stderr):
    """Join what a script said, and keep the end of it when it is long."""
    out, err = _text(stdout), _text(stderr)
    if out and err and not out.endswith("\n"):
        out += "\n"
    output = out + err
    if len(output) <= MAX_OUTPUT_CHARS:
        return output
    return CUT + output[-(MAX_OUTPUT_CHARS - len(CUT)):]

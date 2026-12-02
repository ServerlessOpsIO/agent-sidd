"""Unit tests for running a working copy's Spec Kit scripts. Real scripts, run by a real bash."""

import os
import shutil
import subprocess
import sys
import time

import pytest

from common.workspace import files, scripts
from common.workspace.scripts import Refused, ScriptResult, run_script

needs_bash = pytest.mark.skipif(shutil.which("bash") is None, reason="bash is not installed")

SCRIPTS = {
    ".specify/scripts/bash/hello.sh": 'echo "hello $1"\necho "to stderr" >&2\n',
    ".specify/scripts/bash/args.sh": 'for arg in "$@"; do echo "[$arg]"; done\n',
    ".specify/scripts/bash/env.sh": "env\n",
    ".specify/scripts/bash/where.sh": "pwd -P\ncd ~ && pwd -P\nls -A ~ | wc -l\n",
    ".specify/scripts/bash/fail.sh": "echo before\nexit 3\n",
    ".specify/scripts/bash/loud.sh": 'for i in $(seq 1 4000); do echo "line $i of output"; done\necho "the end" >&2\n',
    ".specify/scripts/bash/stdin.sh": 'if read -r -t 5 line; then echo "read: $line"; else echo "nothing to read"; fi\n',
    ".specify/scripts/bash/sleep.sh": 'sleep 30 &\necho $! > "$SPECIFY_PID_FILE"\necho started\nwait\n',
    ".specify/scripts/python/hello.py": "import sys\nprint('python', sys.argv[1:])\n",
    ".specify/scripts/notes.txt": "not a script\n",
    "scripts/elsewhere.sh": "echo elsewhere\n",
    "outside.sh": "echo top\n",
}


@pytest.fixture
def root(tmp_path):
    (tmp_path / "outside").mkdir()
    (tmp_path / "outside" / "evil.sh").write_text("echo evil\n")
    root = tmp_path / "copy"
    for path, content in SCRIPTS.items():
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content)
    return root


class Recorder:
    """Stands in for subprocess.run, and remembers what it was asked."""

    def __init__(self, answer=None):
        self.calls = []
        self.answer = answer

    def __call__(self, command, **kwargs):
        self.calls.append((command, kwargs))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer or subprocess.CompletedProcess(command, 0, b"out\n", b"")


def refusal(root, script, **kwargs):
    run = Recorder()
    with pytest.raises(Refused) as caught:
        run_script(root, script, run=run, **kwargs)
    assert run.calls == []
    message = str(caught.value)
    assert str(root.parent) not in message and str(root.parent.resolve()) not in message
    return message


# Which script

def test_refused_is_the_same_as_for_files():
    assert scripts.Refused is files.Refused


@pytest.mark.parametrize("script", [
    "", None, 7, "/bin/sh", "../outside/evil.sh", ".specify/scripts/../../outside.sh",
    ".specify/scripts/bash/../../../outside.sh", "a\0.sh", ".", ".specify/scripts",
])
def test_a_bad_script_path_is_refused(root, script):
    refusal(root, script)


def test_an_absolute_path_to_a_real_script_is_refused(root):
    assert "absolute" in refusal(root, str(root / ".specify/scripts/bash/hello.sh"))


@pytest.mark.parametrize("script", ["outside.sh", "scripts/elsewhere.sh", ".specify/hello.sh", ".specify/scripts-other/x.sh"])
def test_a_script_elsewhere_in_the_repository_is_refused(root, script):
    (root / ".specify/hello.sh").write_text("echo no\n")
    (root / ".specify/scripts-other").mkdir()
    (root / ".specify/scripts-other/x.sh").write_text("echo no\n")
    assert "Only a script under .specify/scripts" in refusal(root, script)


def test_a_link_in_the_scripts_directory_that_leads_out_of_it_is_refused(root):
    os.symlink(root.parent / "outside" / "evil.sh", root / ".specify/scripts/bash/evil.sh")
    os.symlink(root / "outside.sh", root / ".specify/scripts/bash/top.sh")
    os.symlink(root.parent / "outside", root / ".specify/scripts/more")
    assert "Only a script under" in refusal(root, ".specify/scripts/bash/evil.sh")
    assert "Only a script under" in refusal(root, ".specify/scripts/bash/top.sh")
    assert "Only a script under" in refusal(root, ".specify/scripts/more/evil.sh")


def test_a_scripts_directory_that_is_itself_a_link_is_refused(root):
    shutil.rmtree(root / ".specify/scripts")
    os.symlink(root.parent / "outside", root / ".specify/scripts")
    assert "Only a script under" in refusal(root, ".specify/scripts/evil.sh")


def test_a_directory_and_a_missing_file_are_refused(root):
    (root / ".specify/scripts/bash/dir.sh").mkdir()
    assert "directory" in refusal(root, ".specify/scripts/bash")
    assert "directory" in refusal(root, ".specify/scripts/bash/dir.sh")
    assert "no such script" in refusal(root, ".specify/scripts/bash/missing.sh")


def test_something_that_is_not_a_file_is_refused(root):
    os.mkfifo(root / ".specify/scripts/bash/pipe.sh")
    assert "not an ordinary file" in refusal(root, ".specify/scripts/bash/pipe.sh")


@pytest.mark.parametrize("name", ["notes.txt", "tool", "tool.rb", "tool.sh.bak", "tool.SH"])
def test_any_other_ending_is_refused(root, name):
    (root / ".specify/scripts" / name).write_text("echo no\n")
    assert ".sh or .py" in refusal(root, f".specify/scripts/{name}")


# How it is run

def test_a_shell_script_is_run_by_bash_without_a_shell(root):
    run = Recorder()
    result = run_script(root, ".specify/scripts/bash/hello.sh", ["a b", "; rm -rf /", "$(id)"], run=run)
    command, kwargs = run.calls[0]
    real = str(root.resolve() / ".specify/scripts/bash/hello.sh")
    assert command == ["bash", real, "a b", "; rm -rf /", "$(id)"]
    assert not kwargs.get("shell")
    assert kwargs["cwd"] == str(root.resolve())
    assert kwargs["timeout"] == scripts.TIMEOUT_SECONDS == 120
    assert kwargs["start_new_session"] is True
    assert result == ScriptResult(exit_code=0, output="out\n", timed_out=False)


def test_a_python_script_is_run_by_this_python(root):
    run = Recorder()
    run_script(root, ".specify/scripts/python/hello.py", ("--json",), run=run)
    assert run.calls[0][0] == [sys.executable, str(root.resolve() / ".specify/scripts/python/hello.py"), "--json"]


def test_a_link_inside_the_scripts_directory_runs_what_it_leads_to(root):
    os.symlink(root / ".specify/scripts/python/hello.py", root / ".specify/scripts/bash/alias.sh")
    run = Recorder()
    run_script(root, ".specify/scripts/bash/alias.sh", run=run)
    assert run.calls[0][0] == [sys.executable, str(root.resolve() / ".specify/scripts/python/hello.py")]


@pytest.mark.parametrize("args", [
    "--json", b"--json", None, {"a": 1}, [1], [None], ["ok", b"bytes"], ["a\0b"],
    ["x"] * 21, ["x" * 2001],
])
def test_bad_arguments_are_refused(root, args):
    refusal(root, ".specify/scripts/bash/hello.sh", args=args)


def test_arguments_at_the_limits_are_taken(root):
    run = Recorder()
    run_script(root, ".specify/scripts/bash/hello.sh", ["x" * 2000] * 20, run=run)
    assert len(run.calls[0][0]) == 22


# Its environment

def test_the_environment_is_made_here_and_holds_no_credential(root, monkeypatch):
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "aws-secret-value")
    monkeypatch.setenv("GITHUB_TOKEN", "github-token-value")
    monkeypatch.setenv("PATH", "/custom/bin:/usr/bin:/bin")
    monkeypatch.setenv("HOME", "/the/real/home")
    run = Recorder()
    run_script(root, ".specify/scripts/bash/env.sh", extra_env={"SPECIFY_FEATURE": "002-x"}, run=run)
    env = run.calls[0][1]["env"]
    assert set(env) == {"PATH", "HOME", "LANG", "LC_ALL", "GIT_TERMINAL_PROMPT", "GIT_CONFIG_NOSYSTEM", "SPECIFY_FEATURE"}
    assert env["PATH"] == "/custom/bin:/usr/bin:/bin"
    assert env["LANG"] == env["LC_ALL"] == "C.UTF-8"
    assert env["GIT_TERMINAL_PROMPT"] == "0"
    assert env["SPECIFY_FEATURE"] == "002-x"
    assert env["HOME"] != "/the/real/home"
    assert not os.path.exists(env["HOME"])  # It was the run's own, and went with it.
    assert not env["HOME"].startswith(str(root.resolve()))


def test_path_has_a_default(root, monkeypatch):
    monkeypatch.delenv("PATH")
    run = Recorder()
    run_script(root, ".specify/scripts/bash/env.sh", run=run)
    assert run.calls[0][1]["env"]["PATH"] == "/usr/local/bin:/usr/bin:/bin"


@pytest.mark.parametrize("extra", [
    {"GITHUB_TOKEN": "x"}, {"PATH": "/tmp"}, {"LD_PRELOAD": "x"}, {"specify_x": "x"}, {"SPECIFY_A=B": "x"},
    {"XSPECIFY_A": "x"}, {"SPECIFY_A": 5}, {"SPECIFY_A": "a\0b"}, {7: "x"}, [("SPECIFY_A", "x")],
    {"SPECIFY_OK": "x", "HOME": "/root"},
])
def test_other_extra_settings_are_refused(root, extra):
    refusal(root, ".specify/scripts/bash/env.sh", extra_env=extra)


@needs_bash
def test_a_script_does_not_see_this_process_s_credentials(root, monkeypatch):
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "aws-secret-value")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "aws-session-value")
    monkeypatch.setenv("GITHUB_TOKEN", "github-token-value")
    monkeypatch.setenv("GITHUB_APP_KEY_SECRET_ARN", "arn:aws:secretsmanager:eu-west-1:1:secret:key")
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "http.extraheader")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "AUTHORIZATION: basic git-header-value")
    result = run_script(root, ".specify/scripts/bash/env.sh", extra_env={"SPECIFY_FEATURE": "002-x"})
    assert result.exit_code == 0 and result.timed_out is False
    for hidden in (
        "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "GITHUB_TOKEN", "GITHUB_APP_KEY_SECRET_ARN", "GIT_CONFIG_VALUE_0",
        "GIT_CONFIG_COUNT", "aws-secret-value", "aws-session-value", "github-token-value", "secretsmanager",
        "git-header-value",
    ):
        assert hidden not in result.output
    seen = dict(line.split("=", 1) for line in result.output.splitlines() if "=" in line)
    assert seen["SPECIFY_FEATURE"] == "002-x"
    assert seen["GIT_TERMINAL_PROMPT"] == "0"
    assert seen["LC_ALL"] == "C.UTF-8"
    assert seen["HOME"] != os.environ["HOME"]
    # bash adds a few of its own, such as PWD and SHLVL. Nothing else came from here.
    assert set(seen) <= {
        "PATH", "HOME", "LANG", "LC_ALL", "GIT_TERMINAL_PROMPT", "GIT_CONFIG_NOSYSTEM", "SPECIFY_FEATURE",
        "PWD", "OLDPWD", "SHLVL", "_",
    }


@needs_bash
def test_a_script_runs_at_the_root_with_an_empty_home(root):
    result = run_script(root, ".specify/scripts/bash/where.sh")
    where, home, held = result.output.split("\n")[:3]
    assert where == str(root.resolve())
    assert home != str(root.resolve()) and home != os.path.realpath(os.path.expanduser("~"))
    assert held.strip() == "0"
    assert not os.path.exists(home)


# What comes back

@needs_bash
def test_a_script_s_output_and_exit_code_come_back(root):
    result = run_script(root, ".specify/scripts/bash/hello.sh", ["there; echo injected"])
    assert result == ScriptResult(exit_code=0, output="hello there; echo injected\nto stderr\n", timed_out=False)
    assert run_script(root, ".specify/scripts/bash/fail.sh") == ScriptResult(3, "before\n", False)


@needs_bash
def test_arguments_reach_the_script_as_they_are(root):
    args = ["two words", "$HOME", "`id`", "*", "", "--flag=é"]
    result = run_script(root, ".specify/scripts/bash/args.sh", args)
    assert result.output == "".join(f"[{arg}]\n" for arg in args)


def test_a_python_script_runs(root):
    result = run_script(root, ".specify/scripts/python/hello.py", ["a", "b"])
    assert result == ScriptResult(0, "python ['a', 'b']\n", False)


@needs_bash
def test_a_script_has_nothing_to_read_from(root):
    assert run_script(root, ".specify/scripts/bash/stdin.sh").output == "nothing to read\n"


@needs_bash
def test_long_output_keeps_its_end_and_says_it_was_cut(root):
    result = run_script(root, ".specify/scripts/bash/loud.sh")
    assert result.exit_code == 0
    assert len(result.output) == scripts.MAX_OUTPUT_CHARS
    assert result.output.startswith(scripts.CUT) and "was cut" in scripts.CUT
    assert result.output.endswith("line 4000 of output\nthe end\n")
    assert "line 1 of output" not in result.output


def test_output_is_joined_and_cut_whatever_ran_it(root):
    done = subprocess.CompletedProcess([], 0, "no newline", b"then \xff stderr")
    assert run_script(root, ".specify/scripts/bash/hello.sh", run=Recorder(done)).output == "no newline\nthen � stderr"
    done = subprocess.CompletedProcess([], 0, None, None)
    assert run_script(root, ".specify/scripts/bash/hello.sh", run=Recorder(done)).output == ""
    done = subprocess.CompletedProcess([], 0, "a" * scripts.MAX_OUTPUT_CHARS, "")
    assert run_script(root, ".specify/scripts/bash/hello.sh", run=Recorder(done)).output == "a" * scripts.MAX_OUTPUT_CHARS
    done = subprocess.CompletedProcess([], 1, "a" * 50_000, "the end")
    output = run_script(root, ".specify/scripts/bash/hello.sh", run=Recorder(done)).output
    assert len(output) == scripts.MAX_OUTPUT_CHARS and output.startswith(scripts.CUT) and output.endswith("a\nthe end")


@needs_bash
def test_subprocess_run_may_be_given(root):
    result = run_script(root, ".specify/scripts/bash/hello.sh", ["again"], run=subprocess.run)
    assert result == ScriptResult(0, "hello again\nto stderr\n", False)


def test_a_script_that_cannot_be_started_is_refused(root):
    run = Recorder(FileNotFoundError(2, "No such file", "/somewhere/secret/bash"))
    with pytest.raises(Refused) as caught:
        run_script(root, ".specify/scripts/bash/hello.sh", run=run)
    assert str(caught.value) == "That script could not be started."


# Time

def test_a_timeout_from_whatever_ran_it_is_reported(root):
    run = Recorder(subprocess.TimeoutExpired(["bash"], 5, output=b"so far\n", stderr=None))
    result = run_script(root, ".specify/scripts/bash/hello.sh", timeout=5, run=run)
    assert result == ScriptResult(exit_code=None, output="so far\n", timed_out=True)
    assert run.calls[0][1]["timeout"] == 5


def gone(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    return False


@needs_bash
def test_a_script_that_runs_too_long_is_killed_with_what_it_started(root, tmp_path):
    pid_file = tmp_path / "pid"
    began = time.monotonic()
    result = run_script(
        root, ".specify/scripts/bash/sleep.sh", timeout=1, extra_env={"SPECIFY_PID_FILE": str(pid_file)},
    )
    assert time.monotonic() - began < 10
    assert result == ScriptResult(exit_code=None, output="started\n", timed_out=True)
    child = int(pid_file.read_text())
    deadline = time.monotonic() + 5
    while not gone(child) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert gone(child)


@needs_bash
def test_what_a_script_leaves_running_is_killed_when_it_ends(root, tmp_path):
    (root / ".specify/scripts/bash/leave.sh").write_text('sleep 30 &\necho $! > "$SPECIFY_PID_FILE"\necho done\n')
    pid_file = tmp_path / "pid"
    began = time.monotonic()
    result = run_script(root, ".specify/scripts/bash/leave.sh", extra_env={"SPECIFY_PID_FILE": str(pid_file)})
    assert time.monotonic() - began < 10
    assert result == ScriptResult(0, "done\n", False)
    child = int(pid_file.read_text())
    deadline = time.monotonic() + 5
    while not gone(child) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert gone(child)


def test_nothing_is_logged(root, caplog):
    with caplog.at_level(0):
        run_script(root, ".specify/scripts/python/hello.py")
        with pytest.raises(Refused):
            run_script(root, "/bin/sh")
    assert caplog.records == []

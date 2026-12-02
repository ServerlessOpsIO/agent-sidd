"""Issues, pull requests by branch, and the little that is ever closed or deleted.

Each function takes a repository already opened as the agent's app
(`app.Repository`) and does one thing on GitHub:

- An issue is opened, commented on, and closed as not planned.
- A branch's pull requests are read, and each is "open", "merged" or "closed".
  GitHub reports a merged pull request as closed, so whether it was merged is
  read from when it was merged, and from nothing a person said.
- A pull request is opened for a branch that already exists, and closed, unless
  it was merged.
- A branch is deleted only when it is a phase's branch, `spec/<name>` or
  `plan/<name>`, and never the default branch.

There is no function here that merges a pull request, and none that moves a
branch. What may be closed or deleted is decided here, in code, whatever the
caller was told.

Nothing here logs. A failure is a key (app.Failed), never GitHub's words. A
value that is wrong before GitHub is asked anything is a ValueError.
"""

import re
import urllib.parse

from common.github.app import Failed

ISSUE_TYPES = ("feature", "bug", "doc")

# The only branches that may be deleted: a phase's own.
PHASE_BRANCH = re.compile(r"^(spec|plan)/[0-9]+-[a-z0-9-]+$")

OPEN, MERGED, CLOSED = "open", "merged", "closed"

# A check that ended in one of these did not pass.
FAILED_CONCLUSIONS = ("failure", "timed_out", "cancelled", "action_required")
PENDING = "pending: "


def _quote(path):
    """A path in an address: a branch keeps its slash."""
    return urllib.parse.quote(path, safe="/")


def _value(text):
    """A value in a query: nothing is left as it was."""
    return urllib.parse.quote(text, safe="")


def _number(number):
    if isinstance(number, bool) or not isinstance(number, int) or number < 1:
        raise ValueError("not an issue's or a pull request's number")
    return number


# --- the repository -----------------------------------------------------------


def repository_facts(repo):
    """Return {"default_branch", "private", "slug"} for the repository, as GitHub has it."""
    _, about = repo.get("")
    about = about if isinstance(about, dict) else {}
    owner = str((about.get("owner") or {}).get("login") or repo.app.org)
    name = str(about.get("name") or repo.name)
    return {
        "default_branch": str(about.get("default_branch") or ""),
        # Anything but a plain "not private" is treated as private.
        "private": about.get("private") is not False,
        "slug": f"{owner}/{name}",
    }


def branch_exists(repo, branch):
    """Say whether the repository has a branch of this name."""
    status, _ = repo.get(f"/git/ref/heads/{_quote(branch)}", accept=(200, 404, 409))
    return status == 200


def spec_directories(repo, ref):
    """Return the names of the directories directly under `specs/` at a ref. None is []."""
    status, found = repo.get(f"/contents/specs?ref={_value(ref)}", accept=(200, 404))
    if status != 200 or not isinstance(found, list):
        return []
    return sorted(str(entry.get("name")) for entry in found
                  if isinstance(entry, dict) and entry.get("type") == "dir" and entry.get("name"))


# --- issues -------------------------------------------------------------------


def open_issue(repo, title, body, issue_type):
    """Open an issue of one of ISSUE_TYPES. Return {"number", "url", "typed"}.

    `typed` says whether GitHub gave the issue its type. GitHub refuses a type
    the organisation does not have, and then the issue is opened once more
    without one. It can also open the issue and leave the type off without
    saying so, which is why the answer is read and not assumed.
    """
    if issue_type not in ISSUE_TYPES:
        raise ValueError("not a type of issue")
    asked = {"title": title, "body": body, "type": issue_type}
    status, made = repo.write("POST", "/issues", asked, accept=(201, 422))
    if status == 422:
        # GitHub's reason is not kept, so it is not read either: the same issue
        # without a type is tried once. Refused again, the type was not why.
        _, made = repo.write("POST", "/issues", {"title": title, "body": body}, accept=(201,))
        typed = False
    else:
        typed = bool(isinstance(made, dict) and made.get("type"))
    return {"number": made["number"], "url": made["html_url"], "typed": typed}


def comment(repo, number, body):
    """Add a comment to an issue or a pull request. Return the comment's address."""
    _, made = repo.write("POST", f"/issues/{_number(number)}/comments", {"body": body}, accept=(201,))
    return made["html_url"]


def close_issue(repo, number, comment_body):
    """Say why on the issue, then close it as not planned."""
    comment(repo, number, comment_body)
    repo.write("PATCH", f"/issues/{_number(number)}",
               {"state": "closed", "state_reason": "not_planned"}, accept=(200,))


# --- pull requests ------------------------------------------------------------


def _state(pull):
    if pull.get("merged_at"):
        return MERGED
    return OPEN if pull.get("state") == "open" else CLOSED


def pulls_for_branch(repo, branch):
    """Return every pull request from a branch of this repository, in any state.

    Each is {"number", "url", "title", "state"}, the state being "open",
    "merged" or "closed".
    """
    head = _value(f"{repo.app.org}:{branch}")
    _, pulls = repo.get(f"/pulls?head={head}&state=all&per_page=100")
    return [
        {"number": pull["number"], "url": pull["html_url"], "title": str(pull.get("title") or ""),
         "state": _state(pull)}
        # GitHub lists every pull request when it cannot read the head it was given.
        for pull in pulls or [] if (pull.get("head") or {}).get("ref") == branch
    ]


def branch_state(repo, branch):
    """Return where a phase stands from its branch's pull requests, or None when there is none.

    "merged" when any was merged, else "open" when any is open, else "closed".
    """
    states = [pull["state"] for pull in pulls_for_branch(repo, branch)]
    for state in (MERGED, OPEN, CLOSED):
        if state in states:
            return state
    return None


def failing_checks(repo, number):
    """Return the names of the checks on a pull request that failed or have not finished.

    One still running is given as "pending: <name>". This is help for a person,
    not a rule: when GitHub cannot be asked, the answer is [].
    """
    try:
        _, pull = repo.get(f"/pulls/{_number(number)}")
        sha = _value(str(pull["head"]["sha"]))
        _, found = repo.get(f"/commits/{sha}/check-runs?per_page=100")
    except Failed:
        return []
    names = []
    for run in (found or {}).get("check_runs") or []:
        name = str(run.get("name") or "")
        if run.get("status") != "completed":
            names.append(PENDING + name)
        elif run.get("conclusion") in FAILED_CONCLUSIONS:
            names.append(name)
    return names


def _open_one(repo, branch):
    opened = [pull for pull in pulls_for_branch(repo, branch) if pull["state"] == OPEN]
    return opened[0] if opened else None


def open_pull(repo, branch, base, title, body):
    """Open a pull request from a branch that exists into `base`. Return {"number", "url"}.

    Raises Failed("pull_exists"), with its address, when one is already open.
    """
    there = _open_one(repo, branch)
    if there:
        raise Failed("pull_exists", link=there["url"])
    status, pull = repo.write(
        "POST", "/pulls", {"title": title, "head": branch, "base": base, "body": body},
        accept=(201, 422))
    if status == 422:
        # One was opened since it was looked for, or GitHub will not have this one.
        there = _open_one(repo, branch)
        if there:
            raise Failed("pull_exists", link=there["url"])
        raise Failed("cannot_write")
    return {"number": pull["number"], "url": pull["html_url"]}


def close_pull(repo, number, comment_body):
    """Say why on the pull request, then close it. A merged one is refused: Failed("pull_merged")."""
    _, pull = repo.get(f"/pulls/{_number(number)}")
    if pull.get("merged_at") or pull.get("merged"):
        raise Failed("pull_merged", link=pull.get("html_url"))
    comment(repo, number, comment_body)  # a pull request takes an issue's comments
    repo.write("PATCH", f"/pulls/{_number(number)}", {"state": "closed"}, accept=(200,))


# --- branches -----------------------------------------------------------------


def delete_branch(repo, branch):
    """Delete a phase's branch, `spec/<name>` or `plan/<name>`, and no other.

    Any other name is a ValueError, before GitHub is asked anything. The
    default branch is refused: Failed("branch_default"). A branch that is
    already gone is left as done.
    """
    if not isinstance(branch, str) or not PHASE_BRANCH.fullmatch(branch):
        raise ValueError("not a phase's branch")
    if repository_facts(repo)["default_branch"] == branch:
        raise Failed("branch_default")
    status, _ = repo.write("DELETE", f"/git/refs/heads/{_quote(branch)}", None, accept=(204, 422))
    if status == 422 and branch_exists(repo, branch):
        raise Failed("cannot_write")

"""Unit tests for issues, pull requests by branch, closing and deleting. Nothing here contacts GitHub or AWS."""

import json
import logging
import pathlib
import re

import pytest

from common.github import app as github_app
from common.github import issues
from common.github.app import Failed
from fake_github import ERROR_TEXT, Clock, app_for

BASE = "/repos/ExampleOrg/billing"
WEB = "https://github.com/ExampleOrg/billing"


class Canned:
    """A `send` that remembers each call and answers with what the test put there.

    It answers for the app's installation and its token itself. Every other
    call needs an answer given with `answer`, in the order they are used, and
    a call with none fails the test.
    """

    def __init__(self, org="ExampleOrg"):
        self.org = org
        self.calls = []           # (method, path within the repository, body)
        self.token_requests = []
        self.tokens = []
        self.bearers = []
        self._answers = {}
        self.unknown = []

    def answer(self, method, path, status=200, body=None):
        self._answers.setdefault((method, path), []).append((status, body))
        return self

    def send(self, method, url, headers, body, timeout):
        assert url.startswith(github_app.API)
        path = url[len(github_app.API):]
        sent = json.loads(body) if body else None
        if path.endswith("/installation"):
            return 200, {}, json.dumps({"id": 7, "app_slug": "dee", "suspended_at": None}).encode()
        if path.endswith("/access_tokens"):
            self.token_requests.append(sent)
            self.tokens.append(f"ghs_fake_{len(self.tokens) + 1}_SECRET-TOKEN")
            return 201, {}, json.dumps(
                {"token": self.tokens[-1], "expires_at": "2099-01-01T00:00:00Z"}).encode()
        assert path.startswith(BASE), path
        path = path[len(BASE):]
        self.calls.append((method, path, sent))
        self.bearers.append(headers.get("Authorization"))
        waiting = self._answers.get((method, path))
        if not waiting:
            self.unknown.append(f"{method} {path}")
            raise AssertionError(f"no answer for {method} {path}")
        status, answer = waiting.pop(0)
        return status, {}, (json.dumps(answer).encode() if answer is not None else b"")

    def made(self):
        return [(method, path) for method, path, _ in self.calls]

    def writes(self):
        return [(method, path, body) for method, path, body in self.calls if method != "GET"]


@pytest.fixture
def github():
    hub = Canned()
    yield hub
    assert hub.unknown == [], hub.unknown


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def repo(github, clock):
    return app_for(github, clock).open("billing")


def failure(call):
    with pytest.raises(Failed) as caught:
        call()
    assert ERROR_TEXT not in str(caught.value)
    assert caught.value.args == (caught.value.reason,)
    return caught.value


def pull(number, state="open", merged=False, ref="spec/001-thing", title="spec: A thing"):
    return {"number": number, "state": state, "title": title,
            "html_url": f"{WEB}/pull/{number}",
            "merged_at": "2026-11-01T00:00:00Z" if merged else None,
            "head": {"ref": ref, "sha": "abc123"}}


def about(default="main", private=True):
    return {"name": "billing", "owner": {"login": "ExampleOrg"}, "private": private,
            "default_branch": default}


HEAD = "/pulls?head=ExampleOrg%3Aspec%2F001-thing&state=all&per_page=100"
REFUSED = {"message": ERROR_TEXT, "errors": [{"field": "type", "code": "invalid"}]}


# --- the app's part -----------------------------------------------------------


def test_the_token_asks_for_issues_as_well(github, repo):
    repo.token()
    assert github.token_requests == [{
        "repositories": ["billing"],
        "permissions": {"contents": "write", "pull_requests": "write", "issues": "write",
                        "metadata": "read"},
    }]


def test_the_token_for_git_is_the_one_calls_carry_and_is_kept_while_it_is_good(github, clock):
    app = app_for(github, clock)
    repo = app.open("billing")
    token = repo.token()
    assert token == github.tokens[0] and repo.bot == "dee[bot]"
    assert repo.token() == token
    assert app.open("billing").token() == token
    assert len(github.token_requests) == 1

    github.answer("GET", "", body=about())
    repo.get("")
    assert github.bearers == [f"Bearer {token}"]


def test_a_token_near_its_end_is_replaced_for_git(github, clock):
    app = app_for(github, clock)
    repo = app.open("billing")
    first = repo.token()
    app._tokens["billing"] = (first, "dee[bot]", clock.now + 299)
    second = repo.token()
    assert second != first and second == github.tokens[1]

    github.answer("GET", "", body=about())
    repo.get("")
    assert github.bearers == [f"Bearer {second}"]


def test_a_repository_may_be_opened_for_longer_than_a_publication(github, clock):
    app = app_for(github, clock)
    short, long = app.open("billing"), app.open("billing", seconds=300)
    clock.now += 100
    assert failure(lambda: short.get("")).reason == "unavailable"
    github.answer("GET", "", body=about())
    assert long.get("")[0] == 200


# --- the repository -----------------------------------------------------------


def test_the_repositorys_facts(github, repo):
    github.answer("GET", "", body=about(default="trunk", private=False))
    assert issues.repository_facts(repo) == {
        "default_branch": "trunk", "private": False, "slug": "ExampleOrg/billing"}


def test_a_repository_is_private_unless_github_says_it_is_not(github, repo):
    github.answer("GET", "", body={"name": "Billing", "owner": {"login": "ExampleOrg"},
                                   "default_branch": "main"})
    assert issues.repository_facts(repo) == {
        "default_branch": "main", "private": True, "slug": "ExampleOrg/Billing"}


def test_whether_a_branch_exists(github, repo):
    github.answer("GET", "/git/ref/heads/spec/001-thing", body={"ref": "refs/heads/spec/001-thing"})
    github.answer("GET", "/git/ref/heads/plan/001-thing", status=404, body={"message": ERROR_TEXT})
    github.answer("GET", "/git/ref/heads/main", status=409, body={"message": ERROR_TEXT})
    assert issues.branch_exists(repo, "spec/001-thing") is True
    assert issues.branch_exists(repo, "plan/001-thing") is False
    assert issues.branch_exists(repo, "main") is False  # an empty repository has none


def test_the_spec_directories_are_the_directories_under_specs(github, repo):
    github.answer("GET", "/contents/specs?ref=spec%2F001-thing", body=[
        {"type": "dir", "name": "002-other"},
        {"type": "file", "name": "README.md"},
        {"type": "dir", "name": "001-thing"},
    ])
    assert issues.spec_directories(repo, "spec/001-thing") == ["001-thing", "002-other"]


def test_no_specs_directory_is_no_spec_directories(github, repo):
    github.answer("GET", "/contents/specs?ref=main", status=404, body={"message": ERROR_TEXT})
    github.answer("GET", "/contents/specs?ref=main", body={"type": "file", "name": "specs"})
    assert issues.spec_directories(repo, "main") == []
    assert issues.spec_directories(repo, "main") == []  # a file called specs is not one either


# --- issues -------------------------------------------------------------------


def test_an_issue_is_opened_with_its_type(github, repo):
    github.answer("POST", "/issues", status=201, body={
        "number": 12, "html_url": f"{WEB}/issues/12", "type": {"name": "feature"}})
    assert issues.open_issue(repo, "A thing", "As a person...", "feature") == {
        "number": 12, "url": f"{WEB}/issues/12", "typed": True}
    assert github.writes() == [
        ("POST", "/issues", {"title": "A thing", "body": "As a person...", "type": "feature"})]


def test_an_issue_github_refuses_is_opened_once_more_without_its_type(github, repo, clock):
    github.answer("POST", "/issues", status=422, body=REFUSED)
    github.answer("POST", "/issues", status=201, body={
        "number": 13, "html_url": f"{WEB}/issues/13", "type": None})
    assert issues.open_issue(repo, "A fault", "It breaks.", "bug") == {
        "number": 13, "url": f"{WEB}/issues/13", "typed": False}
    assert [body for _, _, body in github.writes()] == [
        {"title": "A fault", "body": "It breaks.", "type": "bug"},
        {"title": "A fault", "body": "It breaks."},
    ]
    assert clock.slept == [pytest.approx(1)]  # the second write waits its second


def test_an_issue_refused_twice_is_not_tried_a_third_time(github, repo):
    github.answer("POST", "/issues", status=422, body=REFUSED)
    github.answer("POST", "/issues", status=422, body={"message": ERROR_TEXT})
    assert failure(lambda: issues.open_issue(repo, "A thing", "", "doc")).reason == "cannot_write"
    assert len(github.writes()) == 2


def test_a_type_github_left_off_without_saying_so_is_reported(github, repo):
    github.answer("POST", "/issues", status=201, body={
        "number": 14, "html_url": f"{WEB}/issues/14", "type": None})
    assert issues.open_issue(repo, "A thing", "", "doc")["typed"] is False
    assert len(github.writes()) == 1


def test_an_app_that_may_not_open_issues_is_told_so_by_one_key(github, repo):
    github.answer("POST", "/issues", status=403, body={"message": ERROR_TEXT})
    assert failure(lambda: issues.open_issue(repo, "A thing", "", "feature")).reason == "cannot_write"


@pytest.mark.parametrize("issue_type", ["Feature", "task", "", None])
def test_an_issue_of_another_type_is_not_asked_for(github, repo, issue_type):
    with pytest.raises(ValueError):
        issues.open_issue(repo, "A thing", "", issue_type)
    assert github.calls == []


def test_a_comment_gives_its_address(github, repo):
    github.answer("POST", "/issues/12/comments", status=201,
                  body={"html_url": f"{WEB}/issues/12#issuecomment-1"})
    assert issues.comment(repo, 12, "Done.") == f"{WEB}/issues/12#issuecomment-1"
    assert github.writes() == [("POST", "/issues/12/comments", {"body": "Done."})]


@pytest.mark.parametrize("number", ["12", "12/../../pulls/3", 0, -1, None, True, 1.5])
def test_a_number_that_is_not_one_is_not_sent(github, repo, number):
    for call in (lambda: issues.comment(repo, number, "x"),
                 lambda: issues.close_issue(repo, number, "x"),
                 lambda: issues.close_pull(repo, number, "x"),
                 lambda: issues.failing_checks(repo, number)):
        with pytest.raises(ValueError):
            call()
    assert github.calls == []


def test_an_issue_is_closed_as_not_planned_after_saying_why(github, repo, clock):
    github.answer("POST", "/issues/12/comments", status=201, body={"html_url": "x"})
    github.answer("PATCH", "/issues/12", body={"number": 12, "state": "closed"})
    assert issues.close_issue(repo, 12, "Abandoned: not needed.") is None
    assert github.writes() == [
        ("POST", "/issues/12/comments", {"body": "Abandoned: not needed."}),
        ("PATCH", "/issues/12", {"state": "closed", "state_reason": "not_planned"}),
    ]
    assert clock.slept == [pytest.approx(1)]


def test_an_issue_is_not_closed_when_the_comment_could_not_be_made(github, repo):
    github.answer("POST", "/issues/12/comments", status=403, body={"message": ERROR_TEXT})
    assert failure(lambda: issues.close_issue(repo, 12, "Why.")).reason == "cannot_write"
    assert len(github.writes()) == 1


# --- pull requests by branch --------------------------------------------------


def test_the_head_is_asked_for_with_its_colon_and_slash_encoded(github, repo):
    github.answer("GET", HEAD, body=[])
    assert issues.pulls_for_branch(repo, "spec/001-thing") == []
    assert github.made() == [("GET", "/pulls?head=ExampleOrg%3Aspec%2F001-thing&state=all&per_page=100")]


def test_a_merged_pull_request_is_merged_though_github_calls_it_closed(github, repo):
    github.answer("GET", HEAD, body=[
        pull(9, state="open"),
        pull(7, state="closed", merged=True),
        pull(5, state="closed"),
    ])
    assert issues.pulls_for_branch(repo, "spec/001-thing") == [
        {"number": 9, "url": f"{WEB}/pull/9", "title": "spec: A thing", "state": "open"},
        {"number": 7, "url": f"{WEB}/pull/7", "title": "spec: A thing", "state": "merged"},
        {"number": 5, "url": f"{WEB}/pull/5", "title": "spec: A thing", "state": "closed"},
    ]


def test_a_pull_request_from_another_branch_is_left_out(github, repo):
    # GitHub lists every pull request when it cannot read the head it was given.
    github.answer("GET", HEAD, body=[pull(3, ref="spec/001-thing-else"), pull(4)])
    assert [p["number"] for p in issues.pulls_for_branch(repo, "spec/001-thing")] == [4]


@pytest.mark.parametrize("pulls, expected", [
    ([], None),
    ([pull(1, state="closed")], "closed"),
    ([pull(2), pull(1, state="closed")], "open"),
    ([pull(3), pull(2, state="closed", merged=True), pull(1, state="closed")], "merged"),
    ([pull(2, state="closed"), pull(1, state="closed", merged=True)], "merged"),
])
def test_a_branchs_state_comes_from_its_pull_requests(github, repo, pulls, expected):
    github.answer("GET", HEAD, body=pulls)
    assert issues.branch_state(repo, "spec/001-thing") == expected


def test_a_state_that_cannot_be_read_is_a_failure_and_not_a_guess(github, repo):
    github.answer("GET", HEAD, status=500, body={"message": ERROR_TEXT})
    assert failure(lambda: issues.branch_state(repo, "spec/001-thing")).reason == "unavailable"


# --- checks -------------------------------------------------------------------


def test_checks_that_failed_or_have_not_finished_are_named(github, repo):
    github.answer("GET", "/pulls/9", body=pull(9))
    github.answer("GET", "/commits/abc123/check-runs?per_page=100", body={"check_runs": [
        {"name": "unit", "status": "completed", "conclusion": "success"},
        {"name": "lint", "status": "completed", "conclusion": "failure"},
        {"name": "slow", "status": "completed", "conclusion": "timed_out"},
        {"name": "stopped", "status": "completed", "conclusion": "cancelled"},
        {"name": "approve", "status": "completed", "conclusion": "action_required"},
        {"name": "skipped", "status": "completed", "conclusion": "skipped"},
        {"name": "neutral", "status": "completed", "conclusion": "neutral"},
        {"name": "deploy", "status": "in_progress", "conclusion": None},
        {"name": "queue", "status": "queued", "conclusion": None},
    ]})
    assert issues.failing_checks(repo, 9) == [
        "lint", "slow", "stopped", "approve", "pending: deploy", "pending: queue"]


@pytest.mark.parametrize("on", ["/pulls/9", "/commits/abc123/check-runs?per_page=100"])
def test_checks_that_cannot_be_read_are_none(github, repo, on):
    if on != "/pulls/9":
        github.answer("GET", "/pulls/9", body=pull(9))
    github.answer("GET", on, status=403, body={"message": ERROR_TEXT})
    assert issues.failing_checks(repo, 9) == []


# --- opening and closing a pull request ---------------------------------------


def test_a_pull_request_is_opened_for_a_branch(github, repo):
    github.answer("GET", HEAD, body=[pull(5, state="closed")])
    github.answer("POST", "/pulls", status=201, body=pull(10))
    assert issues.open_pull(repo, "spec/001-thing", "main", "spec: A thing", "What it is.") == {
        "number": 10, "url": f"{WEB}/pull/10"}
    assert github.writes() == [("POST", "/pulls", {
        "title": "spec: A thing", "head": "spec/001-thing", "base": "main", "body": "What it is."})]


def test_a_second_pull_request_is_not_opened_for_a_branch(github, repo):
    github.answer("GET", HEAD, body=[pull(9)])
    failed = failure(lambda: issues.open_pull(repo, "spec/001-thing", "main", "spec: A thing", ""))
    assert (failed.reason, failed.link) == ("pull_exists", f"{WEB}/pull/9")
    assert github.writes() == []


def test_a_pull_request_opened_in_the_meantime_is_found(github, repo):
    github.answer("GET", HEAD, body=[])
    github.answer("POST", "/pulls", status=422, body={"message": ERROR_TEXT})
    github.answer("GET", HEAD, body=[pull(11)])
    failed = failure(lambda: issues.open_pull(repo, "spec/001-thing", "main", "spec: A thing", ""))
    assert (failed.reason, failed.link) == ("pull_exists", f"{WEB}/pull/11")


def test_a_pull_request_github_will_not_have_is_one_key(github, repo):
    github.answer("GET", HEAD, body=[])
    github.answer("POST", "/pulls", status=422, body={"message": ERROR_TEXT})
    github.answer("GET", HEAD, body=[])
    failed = failure(lambda: issues.open_pull(repo, "spec/001-thing", "main", "spec: A thing", ""))
    assert (failed.reason, failed.link) == ("cannot_write", None)


def test_a_pull_request_is_closed_after_saying_why(github, repo):
    github.answer("GET", "/pulls/9", body=pull(9))
    github.answer("POST", "/issues/9/comments", status=201, body={"html_url": "x"})
    github.answer("PATCH", "/pulls/9", body=pull(9, state="closed"))
    assert issues.close_pull(repo, 9, "Abandoned.") is None
    assert github.writes() == [
        ("POST", "/issues/9/comments", {"body": "Abandoned."}),
        ("PATCH", "/pulls/9", {"state": "closed"}),
    ]


def test_a_merged_pull_request_is_not_closed_or_commented_on(github, repo):
    github.answer("GET", "/pulls/7", body=pull(7, state="closed", merged=True))
    failed = failure(lambda: issues.close_pull(repo, 7, "Abandoned."))
    assert (failed.reason, failed.link) == ("pull_merged", f"{WEB}/pull/7")
    assert github.writes() == []


# --- deleting a branch --------------------------------------------------------


def test_a_phases_branch_is_deleted(github, repo):
    github.answer("GET", "", body=about())
    github.answer("DELETE", "/git/refs/heads/spec/001-thing", status=204)
    assert issues.delete_branch(repo, "spec/001-thing") is None
    assert github.writes() == [("DELETE", "/git/refs/heads/spec/001-thing", None)]


@pytest.mark.parametrize("branch", [
    "main", "feature/001-thing", "bug/001-thing", "spec/thing", "spec/001", "spec/001-Thing",
    "spec/001-thing/more", "spec/001-thing\n", " spec/001-thing", "plan/001-thing?x=1",
    "refs/heads/spec/001-thing", "spec/../main", "", None,
])
def test_no_other_branch_is_deleted(github, repo, branch):
    with pytest.raises(ValueError):
        issues.delete_branch(repo, branch)
    assert github.calls == []


def test_the_default_branch_is_not_deleted_whatever_it_is_called(github, repo):
    github.answer("GET", "", body=about(default="plan/001-thing"))
    assert failure(lambda: issues.delete_branch(repo, "plan/001-thing")).reason == "branch_default"
    assert github.writes() == []


def test_a_branch_already_gone_is_done(github, repo):
    github.answer("GET", "", body=about())
    github.answer("DELETE", "/git/refs/heads/plan/001-thing", status=422, body={"message": ERROR_TEXT})
    github.answer("GET", "/git/ref/heads/plan/001-thing", status=404, body={"message": ERROR_TEXT})
    assert issues.delete_branch(repo, "plan/001-thing") is None


def test_a_branch_github_will_not_delete_is_one_key(github, repo):
    github.answer("GET", "", body=about())
    github.answer("DELETE", "/git/refs/heads/plan/001-thing", status=422, body={"message": ERROR_TEXT})
    github.answer("GET", "/git/ref/heads/plan/001-thing", body={"ref": "refs/heads/plan/001-thing"})
    assert failure(lambda: issues.delete_branch(repo, "plan/001-thing")).reason == "cannot_write"


# --- what is not there, and what is never said --------------------------------


def test_nothing_merges_and_nothing_here_moves_a_branch():
    folder = pathlib.Path(github_app.__file__).parent
    for name in ("issues.py", "app.py"):
        source = (folder / name).read_text()
        assert not re.search(r"""["'][^"'\n]*/merge""", source), name  # no address that merges
        assert not re.search(r"""["']force["']\s*:""", source), name   # no ref moved by force
        assert "/merges" not in source and "merge_method" not in source, name
    source = (folder / "issues.py").read_text()
    assert not re.search(r"^def \w*merge\w*\(", source, re.MULTILINE)
    # the only thing deleted is a ref, and the only refs written to are deleted, never moved
    assert re.findall(r'"(DELETE|PUT)"', source) == ["DELETE"]
    assert "/git/refs" not in source.replace('"DELETE", f"/git/refs/heads/', "")


def test_no_token_or_error_text_reaches_a_log_or_an_exception(github, repo, caplog):
    caplog.set_level(logging.DEBUG)
    problems = []
    github.answer("POST", "/issues", status=422, body=REFUSED)
    github.answer("POST", "/issues", status=422, body=REFUSED)
    github.answer("POST", "/issues/1/comments", status=404, body={"message": ERROR_TEXT})
    github.answer("GET", "/pulls/1", status=500, body={"message": ERROR_TEXT})
    github.answer("GET", HEAD, status=401, body={"message": ERROR_TEXT})
    for call in (lambda: issues.open_issue(repo, "T", "B", "bug"),
                 lambda: issues.comment(repo, 1, "B"),
                 lambda: issues.close_pull(repo, 1, "B"),
                 lambda: issues.open_pull(repo, "spec/001-thing", "main", "T", "B")):
        with pytest.raises(Failed) as caught:
            call()
        problems.append(caught.value)
    said = caplog.text + "".join(repr(p) + str(p) + repr(p.__cause__) + repr(p.__context__)
                                 for p in problems)
    for secret in (github.tokens[0], ERROR_TEXT, "Bearer"):
        assert secret not in said


# --- an installation that has not yet accepted the permission to write issues --


def test_a_token_refused_for_asking_too_much_is_asked_for_again_without_issues():
    """Until an owner accepts the newer permission, the app goes on with what it had."""
    import json as _json

    asked = []

    def send(method, url, headers, body, timeout):
        if url.endswith("/installation"):
            return 200, {}, _json.dumps({"id": 7, "app_slug": "sidd"}).encode()
        if url.endswith("/access_tokens"):
            permissions = _json.loads(body)["permissions"]
            asked.append(permissions)
            if "issues" in permissions:
                return 422, {}, b"{}"
            return 201, {}, _json.dumps({"token": "t0", "expires_at": "2099-01-01T00:00:00Z"}).encode()
        raise AssertionError(url)

    from types import SimpleNamespace

    repo = app_for(SimpleNamespace(org="ServerlessOpsIO", send=send), Clock()).open("shop")
    assert repo.token() == "t0"
    assert repo.may_write_issues() is False
    assert [("issues" in p) for p in asked] == [True, False]
    assert asked[1] == github_app.WITHOUT_ISSUES

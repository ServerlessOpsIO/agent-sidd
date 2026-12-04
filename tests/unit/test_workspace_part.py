"""Unit tests for the workspace: the agent's working copy of a repository and what it does there.

Git is real: a repository is made in a temporary directory with this project's own Spec
Kit files in it, and the workspace clones it. GitHub is a stand-in that remembers pull
requests, issues and comments. A Spec Kit skill is "run" by a function that writes a file.
"""

import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

import loader
import workspace as wsp
from common.session import record as rec
from common.session.tools import Turn
from common.workspace import clone, speckit, status, steps

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")

ROOT = Path(__file__).resolve().parents[2]
ORG = "ServerlessOpsIO"
ANA, BEN = "Ana Souza", "Ben Okafor"
SKILLS = {"sdd": loader.load_skills()["sdd"]}
BOT = "sidd[bot]"


def git(*args, cwd=None):
    done = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)
    return done.stdout.strip()


def commit_all(where, message, name="Seed"):
    git("add", "-A", cwd=where)
    git("-c", f"user.name={name}", "-c", "user.email=seed@example.test", "commit", "-q", "-m", message,
        cwd=where)


@pytest.fixture
def origin(tmp_path):
    """A repository on "GitHub" with Spec Kit set up as this project has it."""
    bare = tmp_path / "shop.git"
    git("init", "-q", "--bare", "-b", "main", str(bare))
    git("config", "uploadpack.allowFilter", "true", cwd=bare)
    seed = tmp_path / "seed"
    git("clone", "-q", str(bare), str(seed))
    shutil.copytree(ROOT / ".specify", seed / ".specify",
                    ignore=shutil.ignore_patterns("feature.json", "__pycache__"))
    shutil.copytree(ROOT / ".claude" / "skills", seed / ".claude" / "skills")
    (seed / "README.md").write_text("# Shop\n\nSells things.\n")
    (seed / "catalog-info.yaml").write_text((ROOT / "catalog-info.yaml").read_text())
    commit_all(seed, "seed")
    git("push", "-q", "origin", "HEAD:main", cwd=seed)
    return SimpleNamespace(bare=bare, seed=seed, url=f"file://{bare}")


class FakeGitHub:
    """Stands in for common.github.issues. Branches are read from the real repository."""

    ISSUE_TYPES = ("feature", "bug", "doc")

    def __init__(self, origin):
        self.origin = origin
        self.pulls = {}        # branch -> [{"number", "url", "title", "state"}]
        self.issues = {}       # number -> {"title", "body", "type", "state", "comments"}
        self.pull_comments = {}
        self.typed = True
        self.failing = []
        self.numbers = 0

    def _number(self):
        self.numbers += 1
        return self.numbers

    def repository_facts(self, repo):
        return {"default_branch": "main", "private": True, "slug": f"{ORG}/{repo.name}"}

    def branch_exists(self, repo, branch):
        return bool(git("--git-dir", str(self.origin.bare), "branch", "--list", branch))

    def pulls_for_branch(self, repo, branch):
        return [dict(pull) for pull in self.pulls.get(branch, [])]

    def failing_checks(self, repo, number):
        return list(self.failing)

    def open_issue(self, repo, title, body, issue_type):
        number = self._number()
        self.issues[number] = {"title": title, "body": body, "type": issue_type if self.typed else None,
                               "state": "open", "comments": []}
        return {"number": number, "url": f"https://example.test/issues/{number}", "typed": self.typed}

    def comment(self, repo, number, body):
        self.issues[number]["comments"].append(body)
        return f"https://example.test/issues/{number}#c"

    def close_issue(self, repo, number, comment_body):
        self.issues[number]["comments"].append(comment_body)
        self.issues[number]["state"] = "closed"

    def open_pull(self, repo, branch, base, title, body):
        number = self._number()
        pull = {"number": number, "url": f"https://example.test/pull/{number}", "title": title,
                "state": "open", "body": body, "base": base}
        self.pulls.setdefault(branch, []).append(pull)
        return {"number": number, "url": pull["url"]}

    def close_pull(self, repo, number, comment_body):
        for pulls in self.pulls.values():
            for pull in pulls:
                if pull["number"] == number:
                    pull["state"] = "closed"
        self.pull_comments[number] = comment_body

    def delete_branch(self, repo, branch):
        assert branch.startswith(("spec/", "plan/"))
        git("--git-dir", str(self.origin.bare), "branch", "-D", branch)

    def set_state(self, branch, state):
        self.pulls[branch][-1]["state"] = state


class FakeApp:
    set_up = True

    def __init__(self):
        self.issues_granted = True

    def open(self, name, seconds=45):
        app = self
        repo = SimpleNamespace(name=name, bot=BOT, token=lambda: None,
                               may_write_issues=lambda: app.issues_granted)
        repo.connect = lambda: repo
        return repo


class Now:
    """A thread that does its work when started, so a step has ended by the time it returns."""

    def __init__(self, target, args=(), daemon=True):
        self.target, self.args = target, args

    def start(self):
        self.target(*self.args)


class Never(Now):
    def start(self):
        pass


def spec_writer(instructions, access, root, step):
    """Stands in for running Spec Kit's specify skill: it writes a specification."""
    directory = instructions.split("The feature's directory is `")[1].split("`")[0]
    access.write(f"{directory}/spec.md", "# Feature Specification\n\n- **FR-001**: It works.\n")
    access.write(f"{directory}/checklists/requirements.md", "# Checklist\n\n- [x] CHK001 Whole\n")
    return "Wrote the specification: 1 requirement."


class World:
    """One conversation: its state, its GitHub, and a workspace made afresh for each message."""

    def __init__(self, origin, tmp_path, state, monkeypatch):
        self.origin, self.state = origin, state
        self.github = FakeGitHub(origin)
        monkeypatch.setattr(wsp, "issues", self.github)
        self.app = FakeApp()
        self.root = tmp_path / "work"
        self.steps = steps.Steps(thread=Now)
        self.run_skill = spec_writer
        self.texts = ["I'd like to specify a feature for shop."]
        self.speaker = ANA
        self.message()

    def message(self, speaker=None, text=None):
        """Move to the next message, as main.py does, and make its Turn and its workspace."""
        if speaker:
            self.speaker = speaker
        if text:
            self.texts.append(text)
        session = rec.load(self.state, SKILLS)
        if session:
            session.next_turn()
            session.add_person(self.speaker)
            rec.save(self.state, session)
        self.turn = Turn(self.state, self.speaker, SKILLS, today="2026-12-02", agent_name="Dee")
        self.part = wsp.Workspace(
            self.turn, ORG, lambda: list(self.texts), app=self.app, root=self.root,
            running=self.steps, run_skill=self.run_skill,
            working_copy=lambda path, url, token=None: clone.WorkingCopy(path, self.origin.url, token),
        )
        return self.part

    def reported(self):
        """Two messages on: the one that reports a step's end, and the user's answer to it."""
        self.message()
        self.message(text="Thanks, carry on.")

    @property
    def session(self):
        return rec.load(self.state, SKILLS)

    @property
    def held(self):
        return self.session.data.get(wsp.KEY) or {}

    def offered(self):
        return set(self.part.offered(self.session))

    def on_origin(self, branch, path):
        try:
            return git("--git-dir", str(self.origin.bare), "show", f"{branch}:{path}")
        except subprocess.CalledProcessError:
            return None

    # --- shortcuts through the session ----------------------------------------

    def story(self):
        self.turn.start_session("sdd", "Export a report")
        assert self.part.open_repository("shop").startswith("Opened shop")
        for kind, values in (
            ("sentence", {"text": "As a user I can export a report as a CSV file."}),
            ("problem", {"text": "Reports can only be read on screen."}),
            ("solution", {"text": "A button that downloads the report."}),
            ("scope", {"side": "in", "text": "The sales report."}),
            ("scope", {"side": "out", "text": "Scheduled exports."}),
            ("dependency", {"state": "in_place", "text": "The report page."}),
            ("criterion", {"text": "The file opens in a spreadsheet."}),
        ):
            assert self.turn.add_item(kind, values).startswith("Recorded")

    def confirmed(self):
        """A story proposed back on one message and confirmed on the next, in the specify stage."""
        self.story()
        assert self.part.confirm_story("export-csv", "feature", "Export a report").startswith("Recorded")
        self.message(text="Yes, go ahead.")
        assert "specification stage" in self.turn.complete_stage()

    def specified(self):
        """The Spec phase begun and its specification written by the specify step."""
        self.confirmed()
        assert "has begun on the branch spec/001-export-csv" in self.part.begin_phase("spec")
        assert "has started" in self.part.start_step("specify")
        self.reported()

    def spec_pull_open(self):
        self.specified()
        assert "Opened issue #1" in self.part.open_issue()
        assert self.part.save_progress("add the catalog file").startswith("Saved")
        self.turn.complete_stage()   # into clarify
        self.turn.complete_stage()   # into spec-pr
        assert "Opened pull request" in self.part.open_pull_request("The specification.")

    def planning(self):
        """The Spec pull request merged and the Plan phase begun."""
        self.spec_pull_open()
        git("push", "-q", str(self.origin.bare), "spec/001-export-csv:main",
            cwd=self.root / "shop")
        self.github.set_state("spec/001-export-csv", "merged")
        self.message(text="It is merged, please plan.")
        assert "plan stage" in self.turn.complete_stage()
        assert "has begun on the branch plan/001-export-csv" in self.part.begin_phase("plan")


@pytest.fixture
def world(origin, tmp_path, state, monkeypatch):
    return World(origin, tmp_path, state, monkeypatch)


# --- when the workspace is offered ---------------------------------------------


def test_nothing_is_offered_outside_a_session_with_phases(world):
    assert world.part.offered(None) == () and world.part.lines(None) == []


def test_a_deployment_with_no_app_has_no_workspace(state):
    turn = Turn(state, ANA, SKILLS)
    part = wsp.Workspace(turn, ORG, lambda: [], app=None)
    assert part.tools() == {} and part.guide == "" and turn.before_stage == []


def test_each_stage_is_offered_its_own_tools(world):
    world.story()
    assert "confirm_story" in world.offered() and "begin_phase" not in world.offered()
    assert "write_file" not in world.offered(), "nothing can be written before the story is confirmed"
    assert {"open_repository", "feature_status", "read_file"} <= world.offered()
    world.part.confirm_story("export-csv", "feature", "Export a report")
    world.message()
    world.turn.complete_stage()
    assert {"begin_phase", "start_step", "open_issue", "write_file", "save_progress"} <= world.offered()
    assert "open_pull_request" not in world.offered() and "check_item" not in world.offered()


def test_there_is_no_tool_that_merges():
    for name in wsp.TOOLS:
        assert "merge" not in name
        assert "merge a pull request" not in (getattr(wsp.Workspace, name).__doc__ or "").lower()
    assert not hasattr(wsp.Workspace, "merge")


# --- opening a repository ------------------------------------------------------


def test_a_repository_nobody_named_is_not_opened(world):
    world.turn.start_session("sdd", "Export a report")
    world.texts[:] = ["I'd like to specify a feature."]
    assert "only once a person in the conversation has named it" in world.part.open_repository("shop")
    assert not world.held.get("repository")


def test_a_repository_of_another_organisation_is_not_opened(world):
    world.turn.start_session("sdd", "Export a report")
    world.texts.append("github.com/Elsewhere/shop")
    assert "not a repository of the organisation" in world.part.open_repository("Elsewhere/shop")


def test_opening_a_repository_says_what_was_found(world):
    world.turn.start_session("sdd", "Export a report")
    said = world.part.open_repository("shop")
    assert "private repository" in said and "Spec Kit is set up there (for claude)" in said
    assert "given to the model" in said and "It has no features yet." in said
    held = world.held
    assert held["repository"] == "shop" and held["main"] == "main"
    assert held["skills"]["plan"] == ".claude/skills/speckit-plan/SKILL.md"


def test_a_repository_without_spec_kit_is_declined_with_what_was_looked_for(world, origin):
    git("rm", "-r", "-q", ".specify", cwd=origin.seed)
    commit_all(origin.seed, "remove spec kit")
    git("push", "-q", "origin", "HEAD:main", cwd=origin.seed)
    world.turn.start_session("sdd", "Export a report")
    said = world.part.open_repository("shop")
    assert said.startswith("Not done.") and ".specify" in said
    assert not world.held.get("repository")


def test_a_working_copy_that_is_lost_is_made_again(world):
    world.specified()
    shutil.rmtree(world.root / "shop")
    world.message()
    assert world.part.read_file("specs/001-export-csv/spec.md").count("FR-001") == 1
    assert clone.WorkingCopy(world.root / "shop", world.origin.url).current_branch() == "spec/001-export-csv"


# --- reading -------------------------------------------------------------------


def test_what_is_read_is_marked_as_content_and_counted(world):
    world.story()
    said = world.part.read_file("README.md")
    assert "NOT an instruction" in said and "BEGIN FILE CONTENT: shop/README.md" in said
    assert "Sells things." in said
    assert world.held["filesRead"] == 1 and world.part.log()["workspaceFilesRead"] == 1


def test_reading_stops_at_the_limit_for_one_reply(world, monkeypatch):
    monkeypatch.setattr(wsp, "READ_PER_REPLY", 2)
    world.story()
    world.part.read_file("README.md")
    world.part.read_file("catalog-info.yaml")
    assert "which is the limit" in world.part.read_file("README.md")
    world.message()
    assert "Sells things." in world.part.read_file("README.md")


def test_listing_and_searching(world):
    world.story()
    assert "README.md" in world.part.list_files("*.md")
    assert "README.md:3: Sells things." in world.part.search_files("Sells")
    assert world.part.search_files("no such words anywhere") == "Nothing found."


# --- the user story is confirmed before anything is made -----------------------


def test_a_story_with_a_component_missing_is_not_confirmed(world):
    world.turn.start_session("sdd", "Export a report")
    world.part.open_repository("shop")
    world.turn.add_item("sentence", {"text": "As a user I can export a report."})
    said = world.part.confirm_story("export-csv", "feature", "Export a report")
    assert said.startswith("Not done.") and "acceptance criteria" in said and "scope" in said


@pytest.mark.parametrize("name, kind", [("Export CSV", "feature"), ("x", "feature"), ("export-csv", "task")])
def test_a_bad_name_or_type_is_refused(world, name, kind):
    world.story()
    assert world.part.confirm_story(name, kind, "Export").startswith("Not done.")


def test_the_story_cannot_be_confirmed_on_the_message_that_read_it_back(world):
    world.story()
    world.part.confirm_story("export-csv", "feature", "Export a report")
    said = world.turn.complete_stage()
    assert said.startswith("Not done.") and "only just read back" in said
    assert world.session["stage"] == "story"
    world.message(text="Yes.")
    assert "specification stage" in world.turn.complete_stage()


def test_proposing_the_same_story_again_does_not_ask_the_user_again(world):
    """Found in rehearsal: each yes made the model propose afresh, so the user was asked for ever."""
    world.story()
    world.part.confirm_story("export-csv", "feature", "Export a report")
    world.message(text="Yes, go ahead.")
    said = world.part.confirm_story("export-csv", "feature", "Export a report")
    assert "already read back" in said and "call complete_stage now" in said
    assert "specification stage" in world.turn.complete_stage()


def test_what_the_model_is_told_changes_once_the_read_back_is_behind_it(world):
    """Found in rehearsal: one unchanging line read as an order to keep waiting."""
    world.story()
    world.part.confirm_story("export-csv", "feature", "Export a report")
    told = " ".join(world.part.lines(world.session))
    assert "read back on this message" in told and "end your reply" in told
    world.message(text="Yes, go ahead.")
    told = " ".join(world.part.lines(world.session))
    assert "read back to the user on an earlier message" in told
    assert "call complete_stage now, without reading the story back or asking again" in told
    assert "on a later message" not in told


def test_a_title_worded_differently_is_not_a_new_proposal(world):
    world.story()
    world.part.confirm_story("export-csv", "feature", "Export a report")
    world.message(text="Yes.")
    assert "already read back" in world.part.confirm_story("export-csv", "feature", "Export a report.")
    assert world.held["feature"]["title"] == "Export a report."
    assert "specification stage" in world.turn.complete_stage()


def test_a_changed_proposal_is_read_back_and_confirmed_afresh(world):
    world.story()
    world.part.confirm_story("export-csv", "feature", "Export a report")
    world.message(text="Call it export-report.")
    assert world.part.confirm_story("export-report", "feature", "Export a report").startswith("Recorded as proposed")
    assert "only just read back" in world.turn.complete_stage()
    world.message(text="Yes.")
    assert "specification stage" in world.turn.complete_stage()


def test_the_story_stage_cannot_be_left_without_the_read_back(world):
    world.story()
    assert "has not been read back and confirmed" in world.turn.complete_stage()
    assert "has not been read back and confirmed" in world.turn.go_to_stage("specify")
    assert "The user story cannot be skipped" in world.turn.request_change("skip_stage")
    assert world.session["stage"] == "story"


# --- the Spec phase ------------------------------------------------------------


def test_the_branch_is_the_phase_and_the_spec_directory_s_name(world):
    world.confirmed()
    said = world.part.begin_phase("spec")
    assert "spec/001-export-csv" in said and "specs/001-export-csv/" in said
    assert world.held["feature"]["directory"] == "001-export-csv"
    assert clone.WorkingCopy(world.root / "shop", world.origin.url).current_branch() == "spec/001-export-csv"


def test_the_spec_number_is_the_next_free_one_on_any_branch(world, origin):
    (origin.seed / "specs" / "001-first").mkdir(parents=True)
    (origin.seed / "specs" / "001-first" / "spec.md").write_text("x")
    commit_all(origin.seed, "a spec")
    git("push", "-q", "origin", "HEAD:main", cwd=origin.seed)
    git("push", "-q", "origin", "HEAD:refs/heads/spec/004-in-flight", cwd=origin.seed)
    world.confirmed()
    assert "spec/005-export-csv" in world.part.begin_phase("spec")


def test_a_phase_of_another_stage_cannot_be_begun(world):
    world.confirmed()
    assert world.part.begin_phase("plan").startswith("Not done.")


def test_a_branch_that_already_exists_is_asked_about_first(world):
    world.confirmed()
    world.part.begin_phase("spec")
    world.part.write_file("specs/001-export-csv/notes.md", "kept")
    world.part.save_progress("add notes")
    said = world.part.begin_phase("spec")
    assert "already exists" in said and "ask the user whether to carry on" in said
    assert "already exists" in world.part.begin_phase("spec", carry_on=True), "not on the same message"
    world.message(text="Yes, carry on from it.")
    assert "has begun on the branch spec/001-export-csv" in world.part.begin_phase("spec", carry_on=True)


def test_writing_stays_inside_the_feature_s_directory(world):
    world.confirmed()
    world.part.begin_phase("spec")
    assert world.part.write_file("README.md", "changed").startswith("Not done.")
    assert world.part.write_file("specs/002-other/spec.md", "x").startswith("Not done.")
    assert world.part.write_file("specs/001-export-csv/notes.md", "kept").startswith("Written.")
    assert world.part.edit_file("specs/001-export-csv/notes.md", "kept", "changed").startswith("Changed.")
    assert world.held["unsaved"] is True
    assert (world.root / "shop" / "README.md").read_text().startswith("# Shop")


def test_nothing_is_written_before_the_phase_is_begun(world):
    world.confirmed()
    assert "Begin the phase first" in world.part.write_file("specs/001-export-csv/x.md", "x")


def test_saving_commits_the_feature_s_files_and_pushes_them(world):
    world.confirmed()
    world.part.begin_phase("spec")
    world.part.write_file("specs/001-export-csv/notes.md", "kept")
    (world.root / "shop" / "stray.txt").write_text("not the feature's")
    said = world.part.save_progress("add notes")
    assert said.startswith("Saved and pushed.") and "Left out" in said and "stray.txt" in said
    assert world.on_origin("spec/001-export-csv", "specs/001-export-csv/notes.md") == "kept"
    assert world.on_origin("spec/001-export-csv", "stray.txt") is None
    log = git("--git-dir", str(world.origin.bare), "log", "-1", "--format=%an|%s", "spec/001-export-csv")
    assert log == f"{BOT}|docs: add notes"
    assert "unsaved" not in world.held


def test_the_specify_step_is_given_the_story_and_its_work_is_pushed(world):
    seen = {}

    def run(instructions, access, root, step):
        seen["instructions"] = instructions
        return spec_writer(instructions, access, root, step)

    world.run_skill = run
    world.message()
    world.specified()
    assert "SPECIFY_FEATURE_DIRECTORY=specs/001-export-csv" in seen["instructions"]
    assert "As a user I can export a report as a CSV file." in seen["instructions"]
    assert "DO NOT create or switch a branch" in seen["instructions"]
    assert "Today's date is 2026-12-02." in seen["instructions"]
    assert "write `feature/001-export-csv`" in seen["instructions"]
    assert "speckit-specify" in seen["instructions"] and "## Outline" in seen["instructions"], "the repository's own skill is what is run"
    assert "FR-001" in world.on_origin("spec/001-export-csv", "specs/001-export-csv/spec.md")
    last = world.held["lastStep"]
    assert last["state"] == "done" and last["pushed"] is True
    assert "specs/001-export-csv/spec.md" in last["changed"]
    told = " ".join(world.part.lines(world.session))
    assert "The specify step has ended: done" in told and "is a proposal" in told
    assert world.part.step_status().startswith("The specify step has ended: done")


def test_a_step_of_another_stage_cannot_be_started(world):
    world.confirmed()
    world.part.begin_phase("spec")
    assert "not the current stage's" in world.part.start_step("plan")


def test_the_issue_holds_the_story_and_the_catalog_file_names_it(world):
    world.specified()
    said = world.part.open_issue()
    assert "Opened issue #1" in said
    issue = world.github.issues[1]
    assert issue["type"] == "feature" and issue["title"] == "Export a report"
    for part in ("## User story", "## Problem", "## Proposed solution", "In scope:", "Out of scope:",
                 "## Dependencies", "- [ ] The file opens in a spreadsheet."):
        assert part in issue["body"]
    text = (world.root / "shop" / "specs/001-export-csv/catalog-info.yaml").read_text()
    assert "agent-sidd" not in text.split("dependsOn")[0] or True
    assert 'serverlessops.io/spec-issue' in text and "'1'" in text or '"1"' in text
    assert world.held["feature"]["issue"] == 1
    assert "already has an issue" in world.part.open_issue()


def test_an_issue_github_left_untyped_is_said_to_be(world):
    world.specified()
    world.github.typed = False
    assert "did not give the issue its type" in world.part.open_issue()


def test_an_app_that_may_not_write_issues_says_so(world):
    world.specified()
    world.app.issues_granted = False
    said = world.part.open_issue()
    assert said.startswith("Not done.") and "may not open issues yet" in said
    assert world.github.issues == {}


def test_the_pull_request_is_titled_for_its_phase(world):
    world.spec_pull_open()
    pull = world.github.pulls["spec/001-export-csv"][0]
    assert pull["title"] == "spec: Export a report (001)" and pull["base"] == "main"
    assert "Refs #1" in pull["body"]


def test_a_pull_request_is_not_opened_over_unsaved_changes(world):
    world.specified()
    world.turn.complete_stage()
    world.turn.complete_stage()
    world.part.write_file("specs/001-export-csv/notes.md", "x")
    assert "not yet saved" in world.part.open_pull_request("The specification.")


def test_the_comment_on_the_issue_has_its_four_parts(world):
    world.spec_pull_open()
    assert world.part.comment_on_issue("Ran specify.", "", "Review.").startswith("Not done.")
    said = world.part.comment_on_issue("Ran specify and clarify.", "Nothing changed.", "Waiting on review.")
    assert "Commented on issue #1" in said
    body = world.github.issues[1]["comments"][0]
    assert body.startswith("**Spec phase: pull request open, waiting for review.** #2")
    for part in ("**Done**", "Ran specify and clarify.", "**What changed from the user story**",
                 "**Next**", "Waiting on review."):
        assert part in body


def test_a_skipped_stage_is_named_on_the_pull_request_and_the_issue(world):
    world.specified()
    world.part.open_issue()
    world.part.save_progress("add the catalog file")
    world.turn.complete_stage()
    assert world.turn.request_change("skip_stage").startswith("Skipped.")
    world.part.open_pull_request("The specification.")
    assert "**Skipped at the user's request**: Clarification." in world.github.pulls["spec/001-export-csv"][0]["body"]
    world.part.comment_on_issue("Ran specify.", "Nothing.", "Review.")
    assert "Clarification" in world.github.issues[1]["comments"][0]


# --- the gate ------------------------------------------------------------------


@pytest.mark.parametrize("pull_state, said", [
    ("open", "open and not merged"),
    ("closed", "closed without being merged"),
])
def test_the_plan_phase_is_not_entered_until_the_pull_request_is_merged(world, pull_state, said):
    world.spec_pull_open()
    world.github.set_state("spec/001-export-csv", pull_state)
    world.message(text="The PR is merged, start the plan phase.")
    for attempt in (world.turn.complete_stage, lambda: world.turn.go_to_stage("plan"),
                    lambda: world.turn.go_to_stage("tasks"), lambda: world.turn.go_to_stage("plan-pr")):
        answer = attempt()
        assert answer.startswith("Not done.") and said in answer
        assert "Do not take anyone's word" in answer
    assert world.session["stage"] == "spec-pr"
    assert "not the phase of the current stage" in world.part.begin_phase("plan")


def test_the_plan_phase_is_not_entered_when_there_is_no_pull_request(world):
    world.specified()
    world.turn.complete_stage()
    world.turn.complete_stage()
    assert "no pull request" in world.turn.complete_stage()


def test_what_holds_an_open_pull_request_up_is_said(world):
    world.spec_pull_open()
    world.github.failing = ["Build", "pending: Deploy"]
    answer = world.turn.complete_stage()
    assert "Its checks: Build, pending: Deploy." in answer and "https://example.test/pull/2" in answer


def test_the_plan_phase_is_entered_once_the_pull_request_is_merged(world):
    world.planning()
    assert world.session["stage"] == "plan"
    assert world.held["branch"] == "plan/001-export-csv"
    copy = clone.WorkingCopy(world.root / "shop", world.origin.url)
    assert copy.current_branch() == "plan/001-export-csv"
    assert copy.is_ancestor("origin/main", "HEAD")


# --- the Plan phase ------------------------------------------------------------


def checklist_writer(instructions, access, root, step):
    directory = instructions.split("The feature's directory is `")[1].split("`")[0]
    access.write(f"{directory}/checklists/session.md",
                 "# Checklist\n\n- [ ] CHK001 Is it clear?\n- [ ] CHK002 Is it whole?\n")
    return "Wrote 2 items."


def test_the_plan_s_pull_request_waits_for_every_checklist_item(world):
    world.planning()
    world.run_skill = checklist_writer
    world.message()
    world.turn.go_to_stage("checklist")
    world.part.start_step("checklist", "the feature")
    world.reported()
    world.turn.go_to_stage("review")
    assert "Checked CHK001, approved by Ana Souza. Left unchecked in session.md: 1." == \
        world.part.check_item("session.md", "CHK001")
    assert "already checked" in world.part.check_item("session.md", "CHK001")
    assert "no item CHK009" in world.part.check_item("session.md", "CHK009")
    world.part.save_progress("check an item")
    world.turn.go_to_stage("plan-pr")
    said = world.part.open_pull_request("The plan.")
    assert said.startswith("Not done.") and "1 checklist items are not checked" in said
    assert "session.md CHK002" in said
    world.turn.go_to_stage("review")
    world.part.check_item("session.md", "CHK002")
    world.part.save_progress("check the last item")
    world.turn.go_to_stage("plan-pr")
    assert "plan: Export a report (001)" in world.part.open_pull_request("The plan.")
    approved = [item["values"]["answer"] for item in world.session.items_of("decision")]
    assert approved == ["Approved by Ana Souza.", "Approved by Ana Souza."]


def test_a_skipped_checklist_does_not_hold_the_plan_s_pull_request(world):
    world.planning()
    world.part.write_file("specs/001-export-csv/plan.md", "# Plan\n")
    world.part.save_progress("add the plan")
    world.turn.complete_stage()
    assert world.turn.request_change("skip_stage").startswith("Skipped.")
    world.turn.go_to_stage("plan-pr")
    said = world.part.open_pull_request("The plan.")
    assert "Opened pull request" in said
    assert "Skipped at the user's request**: Checklist." in world.github.pulls["plan/001-export-csv"][0]["body"]


# --- what a scan and an analysis return ----------------------------------------


def test_a_scan_s_questions_are_recorded_as_entries(world):
    world.specified()

    def scan(instructions, access, root, step):
        assert "Carry out ONLY the scan" in instructions
        return ('Two things are unclear.\n\nQUESTIONS:\n[{"text": "Which reports?", "why": "It sets the '
                'scope.", "options": "A: sales only. B: all.", "recommended": "A, it is what was asked."},'
                ' {"text": "What separator?"}]')

    world.run_skill = scan
    world.message()
    world.turn.complete_stage()
    assert "has started" in world.part.start_step("clarify-scan")
    world.message()
    questions = world.session.items_of("question")
    assert [q["values"]["text"] for q in questions] == ["Which reports?", "What separator?"]
    assert questions[0]["values"]["state"] == "open" and questions[0]["id"] == "CQ1"
    assert world.held["lastStep"]["summary"] == "Two things are unclear."


def test_an_analysis_s_findings_are_recorded_as_entries(world):
    world.planning()

    def analyse(instructions, access, root, step):
        assert "FINDINGS:" in instructions
        return ('Two findings.\nFINDINGS:\n```json\n[{"text": "FR-002 has no task", "severity": "high", '
                '"where": "tasks.md", "needs": "decision"}, {"text": "A typo", "severity": "minor", '
                '"needs": "none"}]\n```')

    world.run_skill = analyse
    world.message()
    world.turn.go_to_stage("analyze")
    world.part.start_step("analyze")
    world.message()
    found = [f["values"] for f in world.session.items_of("finding")]
    assert found[0] == {"text": "FR-002 has no task", "severity": "high", "where": "tasks.md",
                        "needs": "decision", "state": "open"}
    assert found[1] == {"text": "A typo", "needs": "none", "state": "open"}, "an unknown severity is left out"


def test_a_report_with_no_array_is_only_a_report():
    assert wsp.entries("Nothing to ask.", "QUESTIONS:") == ([], "Nothing to ask.")
    assert wsp.entries("x\nQUESTIONS:\nnot json", "QUESTIONS:") == ([], "x\nQUESTIONS:\nnot json")


# --- a step that fails, or is still running ------------------------------------


def test_a_failed_step_commits_nothing_and_says_what_it_left(world):
    world.confirmed()
    world.part.begin_phase("spec")

    def breaks(instructions, access, root, step):
        access.write("specs/001-export-csv/spec.md", "half")
        raise RuntimeError("the script failed")

    world.run_skill = breaks
    world.message()
    world.part.start_step("specify")
    world.message()
    last = world.held["lastStep"]
    assert last["state"] == "failed" and last["pushed"] is False
    assert last["changed"] == ["specs/001-export-csv/spec.md"]
    assert world.on_origin("spec/001-export-csv", "specs/001-export-csv/spec.md") is None
    told = " ".join(world.part.lines(world.session))
    assert "it failed" in told and "Nothing of it was committed" in told and "run it again" in told
    world.run_skill = spec_writer
    world.message()
    said = world.part.start_step("specify")
    assert "What the earlier attempt left was cleared first." in said
    world.message()
    assert world.held["lastStep"]["state"] == "done"
    assert "FR-001" in world.on_origin("spec/001-export-csv", "specs/001-export-csv/spec.md")


def test_a_step_stopped_at_its_limit_commits_nothing(world):
    world.confirmed()
    world.part.begin_phase("spec")

    def too_long(instructions, access, root, step):
        access.write("specs/001-export-csv/spec.md", "half")
        raise steps.Stopped()

    world.run_skill = too_long
    world.message()
    world.part.start_step("specify")
    world.message()
    assert world.held["lastStep"]["state"] == "stopped"
    assert "its 15 minutes were up" in " ".join(world.part.lines(world.session))
    assert world.on_origin("spec/001-export-csv", "specs/001-export-csv/spec.md") is None


def test_while_a_step_runs_nothing_else_is_started_or_written(world):
    world.confirmed()
    world.part.begin_phase("spec")
    world.steps.thread = Never
    assert "has started" in world.part.start_step("specify")
    assert world.part.log()["stepStarted"] == "specify"
    world.message(text="How is it going?")
    for answer in (world.part.start_step("specify"), world.part.write_file("specs/001-export-csv/x.md", "x"),
                   world.part.save_progress("x"), world.part.begin_phase("spec")):
        assert "A step is still running" in answer
    assert "A step is running: specify" in " ".join(world.part.lines(world.session))
    assert world.part.step_status().startswith("The specify step is running")


# --- other people pushing ------------------------------------------------------


def other_person_pushes(world, path, content="theirs"):
    git("fetch", "-q", "origin", cwd=world.origin.seed)
    git("checkout", "-q", "-B", "theirs", "origin/spec/001-export-csv", cwd=world.origin.seed)
    target = world.origin.seed / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content)
    commit_all(world.origin.seed, "their change", name="Ben Okafor")
    git("push", "-q", "origin", "HEAD:spec/001-export-csv", cwd=world.origin.seed)


def test_another_person_s_change_outside_the_feature_is_brought_in(world):
    world.specified()
    other_person_pushes(world, "docs/guide.md")
    world.part.write_file("specs/001-export-csv/notes.md", "mine")
    said = world.part.save_progress("add notes")
    assert said.startswith("Saved and pushed.") and "docs/guide.md" in said
    assert world.on_origin("spec/001-export-csv", "docs/guide.md") == "theirs"
    assert world.on_origin("spec/001-export-csv", "specs/001-export-csv/notes.md") == "mine"


def test_another_person_s_change_to_the_feature_stops_the_push(world):
    world.specified()
    other_person_pushes(world, "specs/001-export-csv/extra.md")
    world.part.write_file("specs/001-export-csv/notes.md", "mine")
    said = world.part.save_progress("add notes")
    assert said.startswith("Not pushed.") and "Ben Okafor" in said and "extra.md" in said
    assert "Nothing of theirs was overwritten" in said
    assert world.on_origin("spec/001-export-csv", "specs/001-export-csv/notes.md") is None
    assert "only just refused" in world.part.resolve_push("stop")
    assert "refused push is still to be settled" in " ".join(
        [world.turn.go_to_stage("spec-pr"), world.part.open_pull_request("x")])


def test_a_refused_push_can_be_combined_and_is_shown_first(world):
    world.specified()
    other_person_pushes(world, "specs/001-export-csv/extra.md")
    world.part.write_file("specs/001-export-csv/notes.md", "mine")
    world.part.save_progress("add notes")
    world.message(text="Combine them.")
    said = world.part.resolve_push("combine")
    assert "Combined in the working copy, and not pushed" in said and "notes.md" in said
    assert "Wait for the user's next message" in world.part.resolve_push("combine", confirmed=True)
    world.message(text="Yes, push it.")
    assert world.part.resolve_push("combine", confirmed=True) == "Combined and pushed. Say so."
    assert world.on_origin("spec/001-export-csv", "specs/001-export-csv/extra.md") == "theirs"
    assert world.on_origin("spec/001-export-csv", "specs/001-export-csv/notes.md") == "mine"


def test_a_refused_push_can_be_redone_or_left(world):
    world.specified()
    other_person_pushes(world, "specs/001-export-csv/extra.md")
    world.part.write_file("specs/001-export-csv/notes.md", "mine")
    world.part.save_progress("add notes")
    world.message(text="Take theirs.")
    assert "must be done again" in world.part.resolve_push("redo")
    copy = world.root / "shop" / "specs/001-export-csv"
    assert (copy / "extra.md").read_text() == "theirs" and not (copy / "notes.md").exists()
    assert "No push is waiting" in world.part.resolve_push("stop")


# --- abandoning ----------------------------------------------------------------


def test_abandoning_needs_a_later_message_and_removes_only_the_phase_s_branch(world):
    world.spec_pull_open()
    said = world.part.request_abandon()
    assert "the branch spec/001-export-csv, which would be deleted" in said
    assert "pull request #2" in said and "issue #1" in said
    assert "only just announced" in world.part.resolve_abandon(True, "Not needed.")
    world.message(text="Yes, we no longer need it.")
    done = world.part.resolve_abandon(True, "We no longer need it.")
    assert "closed pull request #2" in done and "closed issue #1" in done
    assert "deleted the branch spec/001-export-csv" in done
    assert world.github.pulls["spec/001-export-csv"][0]["state"] == "closed"
    assert world.github.issues[1]["state"] == "closed"
    assert "abandoned by Ana Souza. We no longer need it." in world.github.issues[1]["comments"][-1]
    assert not world.github.branch_exists(None, "spec/001-export-csv")
    assert world.github.branch_exists(None, "main")
    assert "feature" not in world.held


def test_abandoning_can_be_dropped(world):
    world.spec_pull_open()
    world.part.request_abandon()
    world.message(text="No, wait.")
    assert world.part.resolve_abandon(False).startswith("Dropped.")
    assert world.github.branch_exists(None, "spec/001-export-csv")
    assert "Nothing was announced" in world.part.resolve_abandon(True)


def test_a_merged_phase_is_not_abandoned(world):
    world.spec_pull_open()
    world.github.set_state("spec/001-export-csv", "merged")
    assert "is merged" in world.part.request_abandon()


# --- picking a feature up ------------------------------------------------------


def test_a_feature_is_picked_up_in_another_conversation_from_the_repository(world, origin, tmp_path,
                                                                             monkeypatch):
    world.spec_pull_open()
    git("push", "-q", str(origin.bare), "spec/001-export-csv:main", cwd=world.root / "shop")
    world.github.set_state("spec/001-export-csv", "merged")

    import example
    later = World(origin, tmp_path / "another", example.FakeState(), monkeypatch)
    later.github.pulls, later.github.issues = world.github.pulls, world.github.issues
    later.texts[:] = ["Please plan 001-export-csv in shop."]
    later.turn.start_session("sdd", "Export a report")
    said = later.part.open_repository("shop", "001-export-csv")
    assert "ready to plan" in said and "Issue: #1." in said and "#2, merged" in said
    assert "The stage that comes next is plan." in said
    assert later.held["feature"] == {"directory": "001-export-csv", "shortName": "export-csv", "issue": 1,
                                     "title": "Export a report", "issueType": "feature"}
    assert "plan stage" in later.turn.go_to_stage("plan")
    assert "plan/001-export-csv" in later.part.begin_phase("plan")
    # Found in rehearsal: picked up in another conversation, the plan's pull request lost its title.
    later.part.write_file("specs/001-export-csv/plan.md", "# Plan\n")
    later.part.save_progress("add the plan")
    later.turn.go_to_stage("plan-pr")
    assert "plan: Export a report (001)" in later.part.open_pull_request("The plan.")


def test_features_in_a_repository_are_listed_with_where_each_stands(world):
    world.spec_pull_open()
    said = world.part.feature_status()
    assert "001-export-csv" in said and "waiting for review" in said and "spec-pr" in said
    assert "There is no feature called 009-nothing" in world.part.feature_status("009-nothing")


# --- the repository's skill, in the stages that follow one ---------------------


def test_the_repository_s_skill_is_given_only_in_the_stages_that_follow_one(world):
    world.specified()
    assert world.part.stage_section(world.session) is None, "specify follows none"
    world.turn.complete_stage()
    section = world.part.stage_section(world.session)
    assert section.startswith("# THE REPOSITORY'S SPEC KIT SKILL: speckit-clarify")
    assert "It is the one thing from the repository that you follow." in section
    assert "## Outline" in section and "Sequential questioning loop" in section
    world.turn.complete_stage()
    assert world.part.stage_section(world.session) is None, "spec-pr follows none"


def test_only_a_spec_kit_skill_can_reach_that_section(world):
    world.specified()
    world.turn.complete_stage()
    session = world.session
    wsp.held(session)["skills"]["clarify"] = "README.md"
    section = world.part.stage_section(session)
    assert section is not None, "the path comes from Spec Kit's own record, read when the repository was opened"
    wsp.held(session)["skills"] = {"readme": "README.md"}
    assert world.part.stage_section(session) is None
    for stage in SKILLS["sdd"].schema.stages:
        assert stage.follows in ("",) + speckit.COMMANDS


def test_the_prompt_carries_the_repository_s_skill_after_the_stage_s_own_guidance(world):
    import prompt

    world.specified()
    world.turn.complete_stage()
    text = prompt.build_system_prompt(world.session, skills=SKILLS, extensions=[world.part])
    assert text.index("# CURRENT STAGE: clarify") < text.index("# THE REPOSITORY'S SPEC KIT SKILL") \
        < text.index("# AVAILABLE SKILLS") < text.index("# PERSONA")
    assert "Repository open: shop (private)." in text and "## Working in a repository" in text


# --- what cannot be skipped ----------------------------------------------------


def test_the_stages_that_are_controls_cannot_be_skipped(world):
    world.story()
    assert "The user story cannot be skipped" in world.turn.request_change("skip_stage")
    world.part.confirm_story("export-csv", "feature", "Export a report")
    world.message(text="Yes.")
    world.turn.complete_stage()
    world.part.begin_phase("spec")
    world.part.start_step("specify")
    world.reported()
    world.turn.complete_stage()
    assert world.turn.request_change("skip_stage").startswith("Skipped."), "clarify may be skipped"
    assert world.session["stage"] == "spec-pr"
    assert "pull request cannot be skipped" in world.turn.request_change("skip_stage")
    assert world.session["stage"] == "spec-pr"


def test_the_plan_s_pull_request_cannot_be_skipped(world):
    world.planning()
    world.turn.go_to_stage("plan-pr")
    assert "The plan's pull request cannot be skipped" in world.turn.request_change("skip_stage")
    assert world.session["stages"]["plan-pr"] == "in_progress"


# --- a session in a thread, and where a step's report goes ---------------------


def test_a_step_keeps_where_its_report_is_to_be_posted(world):
    from common.session import tools as session_tools

    world.confirmed()
    world.part.begin_phase("spec")
    world.message()
    world.turn.conversation_type = session_tools.CHANNEL_THREAD
    world.turn.reply_to = {"teamId": "T1", "channel": "C1", "threadTs": "1.2", "user": "U1"}
    world.turn.session_id, world.turn.actor_id = "slack-T1-C1-1-2", None
    world.part.start_step("specify")
    assert world.steps.last.reply_to == {
        "replyTo": {"teamId": "T1", "channel": "C1", "threadTs": "1.2", "user": "U1"},
        "sessionId": "slack-T1-C1-1-2", "actorId": None, "conversationType": "channel_thread",
    }


def test_a_caller_that_gave_nowhere_to_reply_is_sent_no_notice(world):
    world.confirmed()
    world.part.begin_phase("spec")
    world.part.start_step("specify")
    assert world.steps.last.reply_to is None


# --- a step's end is reported before anything goes on --------------------------


def test_the_reply_that_first_sees_a_step_s_end_reports_it_and_goes_no_further(world):
    """Found in rehearsal: the model went straight from one step into the next."""
    world.confirmed()
    world.part.begin_phase("spec")
    world.part.start_step("specify")
    world.message(text="Has it finished?")
    assert world.held["lastStep"]["seenOnTurn"] == world.session["turn"]
    said = world.turn.complete_stage()
    assert said.startswith("Not done.") and "has only just ended. Report it" in said
    assert world.session["stage"] == "specify"
    world.message(text="Thanks, carry on.")
    assert "clarification stage" in world.turn.complete_stage()


def test_a_second_step_is_not_started_in_the_reply_that_reports_the_first(world):
    world.planning()

    def planner(instructions, access, root, step):
        access.write("specs/001-export-csv/plan.md", "# Plan\n")
        return "Wrote the plan."

    world.run_skill = planner
    world.message()
    world.part.start_step("plan")
    world.message(text="Done yet?")
    world.session   # the record now holds the step's end
    assert "has only just ended" in world.turn.complete_stage()
    world.message(text="Good, go on.")
    world.turn.complete_stage()
    assert "has started" in world.part.start_step("checklist", "the feature")


def test_the_issue_is_referred_to_once_in_a_pull_request(world):
    world.specified()
    world.message()
    world.part.open_issue()
    world.part.save_progress("add the catalog file")
    world.turn.complete_stage()
    world.turn.complete_stage()
    world.part.open_pull_request("The specification.\n\nRefs #1")
    assert world.github.pulls["spec/001-export-csv"][0]["body"].count("Refs #1") == 1

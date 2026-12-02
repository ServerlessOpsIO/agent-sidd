"""Unit tests for a step that runs after the reply that started it."""

import logging

import pytest

from common.workspace import steps


class Now:
    """A thread that does its work when started."""

    def __init__(self, target, args=(), daemon=True):
        self.target, self.args = target, args

    def start(self):
        self.target(*self.args)


class Later(Now):
    held = []

    def start(self):
        Later.held.append(self)


class Clock:
    def __init__(self):
        self.now = 0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def running(clock):
    return steps.Steps(clock=clock, thread=Now)


def test_a_step_that_finishes_keeps_what_its_work_returned(running):
    step = running.start("plan", lambda step: {
        "summary": "Wrote the plan.", "changed": ["specs/001-x/plan.md"], "pushed": True,
        "data": {"questions": [{"text": "Which?"}]}})
    assert step.state == steps.DONE and not step.running
    assert step.summary == "Wrote the plan." and step.changed == ("specs/001-x/plan.md",)
    assert step.pushed is True and step.data == {"questions": [{"text": "Which?"}]}
    assert running.running() is None and running.last is step
    assert step.about() == {"id": step.id, "name": "plan", "state": "done", "seconds": 0,
                            "summary": "Wrote the plan.", "changed": ["specs/001-x/plan.md"],
                            "pushed": True}


def test_a_step_has_fifteen_minutes(running, clock):
    assert steps.LIMIT_SECONDS == 15 * 60
    seen = {}

    def work(step):
        seen["deadline"] = step.deadline
        step.check()
        clock.now = 15 * 60
        step.check()

    step = running.start("plan", work)
    assert seen["deadline"] == 900 and step.state == steps.STOPPED


def test_work_that_finishes_after_its_time_is_stopped_and_nothing_of_it_counts(running, clock):
    def work(step):
        clock.now = 901
        return {"summary": "Finished late.", "changed": ["a"], "pushed": True, "data": {"x": 1}}

    step = running.start("plan", work)
    assert step.state == steps.STOPPED
    assert step.pushed is False and step.data == {}
    assert step.changed == ("a",), "what was written is still named"


def test_a_step_that_fails_is_failed_and_logs_only_the_kind_of_fault(running, caplog):
    def work(step):
        error = RuntimeError("the secret words a script printed")
        error.partial = {"changed": ["specs/001-x/spec.md"]}
        raise error

    with caplog.at_level(logging.ERROR, logger="agent"):
        step = running.start("specify", work)
    assert step.state == steps.FAILED and step.pushed is False
    assert step.changed == ("specs/001-x/spec.md",)
    assert "RuntimeError" in caplog.text and "secret words" not in caplog.text


def test_one_step_runs_at_a_time(clock):
    Later.held.clear()
    running = steps.Steps(clock=clock, thread=Later)
    first = running.start("plan", lambda step: {})
    assert running.running() is first and first.running
    with pytest.raises(steps.Busy):
        running.start("tasks", lambda step: {})
    Later.held.pop().target(first, lambda step: {})
    assert running.running() is None
    assert running.start("tasks", lambda step: {}).name == "tasks"


def test_the_start_and_the_end_of_a_step_are_told(running):
    told = []
    running.on_start.append(lambda step: told.append(("start", step.name, step.state)))
    running.on_end.append(lambda step: told.append(("end", step.name, step.state)))
    running.on_end.append(lambda step: 1 / 0)   # a listener's fault is not the step's
    step = running.start("plan", lambda step: {}, reply_to={"channel": "C1"})
    assert told == [("start", "plan", "running"), ("end", "plan", "done")]
    assert step.state == steps.DONE and step.reply_to == {"channel": "C1"}


def test_a_long_summary_is_cut(running):
    step = running.start("plan", lambda step: {"summary": "x" * 10_000})
    assert len(step.summary) == steps.SUMMARY_CHARS


def test_an_ended_step_can_be_forgotten_and_a_running_one_cannot(clock):
    Later.held.clear()
    running = steps.Steps(clock=clock, thread=Later)
    running.start("plan", lambda step: {})
    running.forget()
    assert running.last is not None
    done = steps.Steps(clock=clock, thread=Now)
    done.start("plan", lambda step: {})
    done.forget()
    assert done.last is None

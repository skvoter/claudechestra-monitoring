"""``runs``: runs rebuilt from the event log, plus the problem kinds and the run-id rule."""

from datetime import datetime, timedelta

import pytest
from claudechestra.models import CurrentRun, Event, EventKind
from claudechestra.notify import _PROBLEMS  # private on purpose: catch drift until core exports it

from claudechestra_monitoring.runs import PROBLEM_KINDS, Run, is_run_id, runs

T0 = datetime.fromisoformat("2026-12-08T10:00:00+04:00")


def at(minute: float) -> datetime:
    return T0 + timedelta(minutes=minute)


def ev(kind: EventKind, run_id: str, minute: float, task: str = "Agent/Tasks/x.md") -> Event:
    return Event(ts=at(minute), kind=kind, task_id=task, run_id=run_id, message="m")


def current(run_id: str, minute: float) -> CurrentRun:
    return CurrentRun(
        run_id=run_id, task_id="Agent/Tasks/x.md", step=1, steps=2, started_at=at(minute)
    )


DONE = [ev(EventKind.RUN_STARTED, "done", 0), ev(EventKind.RUN_DONE, "done", 2.5)]
FAILED = [ev(EventKind.RUN_STARTED, "failed", 10), ev(EventKind.RUN_FAILED, "failed", 11)]
RUNNING = [ev(EventKind.RUN_STARTED, "running", 30)]
INTERRUPTED = [ev(EventKind.RUN_STARTED, "interrupted", 20)]


def test_done_run() -> None:
    assert runs(DONE, None) == [Run("done", "Agent/Tasks/x.md", "done", at(0), at(2.5), 150.0)]


def test_failed_run() -> None:
    [run] = runs(FAILED, None)

    assert (run.status, run.duration_s) == ("failed", 60.0)


def test_start_without_end_matching_current_run_is_running() -> None:
    [run] = runs(RUNNING, current("running", 30))

    assert (run.status, run.finished_at, run.duration_s) == ("running", None, None)


def test_start_without_end_otherwise_is_interrupted() -> None:
    [run] = runs(INTERRUPTED, current("something-else", 30))

    assert (run.status, run.finished_at, run.duration_s) == ("interrupted", None, None)


def test_end_without_start_is_listed() -> None:
    [run] = runs([ev(EventKind.RUN_FAILED, "old", 5)], None)

    assert (run.run_id, run.status, run.started_at, run.finished_at, run.duration_s) == (
        "old",
        "failed",
        None,
        at(5),
        None,
    )


def test_newest_first_and_limit() -> None:
    events = DONE + FAILED + RUNNING + INTERRUPTED + [ev(EventKind.RUN_DONE, "old", 25)]

    assert [r.run_id for r in runs(events, current("running", 30))] == [
        "running",
        "old",
        "interrupted",
        "failed",
        "done",
    ]
    assert [r.run_id for r in runs(events, None, limit=2)] == ["running", "old"]


def test_events_order_does_not_matter() -> None:
    assert runs(list(reversed(DONE)), None) == runs(DONE, None)


def test_other_events_are_ignored() -> None:
    noise = [
        Event(ts=T0, kind=EventKind.TASK_PLANNED, task_id="Agent/Tasks/x.md", message="m"),
        Event(ts=T0, kind=EventKind.RUN_STARTED, task_id="Agent/Tasks/x.md", message="no run id"),
    ]

    assert runs(noise, None) == []


def test_problem_kinds_match_core() -> None:
    assert frozenset(_PROBLEMS) == PROBLEM_KINDS


@pytest.mark.parametrize("run_id", ["20261206-1015-a3f9", "20991231-2359-0000"])
def test_valid_run_ids(run_id: str) -> None:
    assert is_run_id(run_id)


@pytest.mark.parametrize(
    "run_id",
    [
        "",
        " ",
        "../x",
        "x.md",
        "20261206-1015-A3F9",
        "20261206-1015-a3f9/../../x",
        "20261206-1015-a3f9\n",
        "2026126-1015-a3f9",
    ],
)
def test_invalid_run_ids(run_id: str) -> None:
    assert not is_run_id(run_id)

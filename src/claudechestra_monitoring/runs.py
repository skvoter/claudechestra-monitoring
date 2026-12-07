"""Runs rebuilt from the event log, the problem kinds, and the run-id rule. Pure: no I/O.

A run is a ``run_started`` paired with the ``run_done`` or ``run_failed`` for the same ``run_id``.
A start without an end is ``running`` if it is the daemon's ``current_run``, otherwise
``interrupted`` (the daemon died mid-run). An end whose start fell out of the event window is
still listed, without a start time.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from claudechestra.models import CurrentRun, Event, EventKind

RunStatus = Literal["running", "done", "failed", "interrupted"]

PROBLEM_KINDS = frozenset(
    {
        EventKind.RUN_FAILED,
        EventKind.PLANNER_ERROR,
        EventKind.PLAN_HASH_MISMATCH,
        EventKind.INVALID_TRANSITION,
        EventKind.SYNC_CONFLICT,
        EventKind.SYNC_ERROR,
        EventKind.MODULE_DISABLED,
        EventKind.TASK_HELD,
    }
)
"""Events shown under ``/errors``. Same list as core's private ``notify._PROBLEMS`` (a test checks
it); it should move to core's ``models.py``."""

_RUN_ID = re.compile(r"[0-9]{8}-[0-9]{4}-[0-9a-f]{4}")
"""Core's run id: ``YYYYMMDD-HHMM-xxxx`` (``claudechestra.ids.new_run_id``)."""

_ENDS: dict[EventKind, RunStatus] = {EventKind.RUN_DONE: "done", EventKind.RUN_FAILED: "failed"}


def is_run_id(value: str) -> bool:
    return _RUN_ID.fullmatch(value) is not None


@dataclass(frozen=True)
class Run:
    run_id: str
    task_id: str | None
    status: RunStatus
    started_at: datetime | None
    finished_at: datetime | None
    duration_s: float | None


def runs(
    events: Iterable[Event], current_run: CurrentRun | None, *, limit: int | None = None
) -> list[Run]:
    """Runs found in ``events``, newest first (by start, or end if the start is unknown)."""
    starts: dict[str, Event] = {}
    ends: dict[str, Event] = {}
    for event in events:
        if event.run_id is None:
            continue
        if event.kind is EventKind.RUN_STARTED:
            starts[event.run_id] = event
        elif event.kind in _ENDS:
            ends[event.run_id] = event

    result: list[Run] = []
    for run_id in starts.keys() | ends.keys():
        start, end = starts.get(run_id), ends.get(run_id)
        first = start if start is not None else end
        assert first is not None  # run_id came from one of the two maps
        status: RunStatus
        if end is not None:
            status = _ENDS[end.kind]
        elif current_run is not None and current_run.run_id == run_id:
            status = "running"
        else:
            status = "interrupted"
        started = None if start is None else start.ts
        finished = None if end is None else end.ts
        duration = (
            None if started is None or finished is None else (finished - started).total_seconds()
        )
        result.append(Run(run_id, first.task_id, status, started, finished, duration))

    result.sort(key=_moment, reverse=True)
    return result[:limit]


def _moment(run: Run) -> datetime:
    moment = run.started_at or run.finished_at
    assert moment is not None  # every run has a start or an end event
    return moment

"""Pending tasks: who has to act next on each one. Pure: no I/O.

``waiting_for_agent``: ``new`` notes (the agent plans them) and ``approved`` notes (it runs them).
``waiting_for_owner``: ``planned`` notes (approve or reject), **held** notes and ``new`` notes
whose **planning failed**. Core holds a note that has uncommitted owner edits and records
``task_held`` once (core task 025); the note counts as held while that is its most recent event.
When planning fails, core writes the error into the note, then records ``planner_error``, and does
not plan again until the note changes; so a ``new`` note waits for the owner while that is its
most recent event and the note is no newer than it. ``running`` and finished notes are never
pending.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from claudechestra.models import Event, EventKind, TaskEntry, TaskStatus

REASON_NEW = "agent will plan it next cycle"
REASON_APPROVED = "agent will run it next cycle"
REASON_PLANNED = "approve or reject the plan"
REASON_HELD = "uncommitted changes: commit them on the Mac"
REASON_PLANNING_FAILED = "planning failed: edit the note to retry"


@dataclass(frozen=True)
class PendingItem:
    entry: TaskEntry
    reason: str


@dataclass(frozen=True)
class Pending:
    waiting_for_agent: list[PendingItem]
    waiting_for_owner: list[PendingItem]


def latest_events(events: Iterable[Event]) -> dict[str, Event]:
    """The most recent event of each task (by time, not list order)."""
    latest: dict[str, Event] = {}
    for event in events:
        if event.task_id is None:
            continue
        seen = latest.get(event.task_id)
        if seen is None or event.ts >= seen.ts:
            latest[event.task_id] = event
    return latest


def _planning_failed(entry: TaskEntry, latest: Event | None) -> bool:
    return (
        entry.task.status is TaskStatus.NEW
        and latest is not None
        and latest.kind is EventKind.PLANNER_ERROR
        and entry.updated <= latest.ts
    )


def pending(entries: Sequence[TaskEntry], events: Iterable[Event]) -> Pending:
    """Group ``entries`` (kept in their order) by who acts next."""
    latest = latest_events(events)
    agent: list[PendingItem] = []
    owner: list[PendingItem] = []
    for entry in entries:
        status = entry.task.status
        last = latest.get(entry.task.id)
        if last is not None and last.kind is EventKind.TASK_HELD:
            owner.append(PendingItem(entry, REASON_HELD))
        elif _planning_failed(entry, last):
            owner.append(PendingItem(entry, REASON_PLANNING_FAILED))
        elif status is TaskStatus.NEW:
            agent.append(PendingItem(entry, REASON_NEW))
        elif status is TaskStatus.APPROVED:
            agent.append(PendingItem(entry, REASON_APPROVED))
        elif status is TaskStatus.PLANNED:
            owner.append(PendingItem(entry, REASON_PLANNED))
    return Pending(waiting_for_agent=agent, waiting_for_owner=owner)

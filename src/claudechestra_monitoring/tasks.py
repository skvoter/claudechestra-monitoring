"""Pending tasks: who has to act next on each one. Pure: no I/O.

``waiting_for_agent``: ``new`` notes (the agent plans them) and ``approved`` notes (it runs them).
``waiting_for_owner``: ``planned`` notes (approve or reject) and **held** notes. Core holds a note
that has uncommitted owner edits and records ``task_held`` once (core task 025); the note counts
as held while that is its most recent event. ``running`` and finished notes are never pending.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from claudechestra.models import Event, EventKind, TaskEntry, TaskStatus

REASON_NEW = "agent will plan it next cycle"
REASON_APPROVED = "agent will run it next cycle"
REASON_PLANNED = "approve or reject the plan"
REASON_HELD = "uncommitted changes: commit them on the Mac"


@dataclass(frozen=True)
class PendingItem:
    entry: TaskEntry
    reason: str


@dataclass(frozen=True)
class Pending:
    waiting_for_agent: list[PendingItem]
    waiting_for_owner: list[PendingItem]


def held_ids(events: Iterable[Event]) -> set[str]:
    """Task ids whose most recent event is ``task_held``."""
    latest: dict[str, Event] = {}
    for event in events:
        if event.task_id is None:
            continue
        seen = latest.get(event.task_id)
        if seen is None or event.ts >= seen.ts:
            latest[event.task_id] = event
    return {tid for tid, e in latest.items() if e.kind is EventKind.TASK_HELD}


def pending(entries: Sequence[TaskEntry], events: Iterable[Event]) -> Pending:
    """Group ``entries`` (kept in their order) by who acts next."""
    held = held_ids(events)
    agent: list[PendingItem] = []
    owner: list[PendingItem] = []
    for entry in entries:
        status = entry.task.status
        if entry.task.id in held:
            owner.append(PendingItem(entry, REASON_HELD))
        elif status is TaskStatus.NEW:
            agent.append(PendingItem(entry, REASON_NEW))
        elif status is TaskStatus.APPROVED:
            agent.append(PendingItem(entry, REASON_APPROVED))
        elif status is TaskStatus.PLANNED:
            owner.append(PendingItem(entry, REASON_PLANNED))
    return Pending(waiting_for_agent=agent, waiting_for_owner=owner)

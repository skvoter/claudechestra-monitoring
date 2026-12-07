"""``pending``: who has to act next on each task. Pure: entries and events in, groups out."""

from datetime import datetime, timedelta

from claudechestra.models import Event, EventKind, Task, TaskEntry, TaskFolder, TaskStatus

from claudechestra_monitoring.tasks import (
    REASON_APPROVED,
    REASON_HELD,
    REASON_NEW,
    REASON_PLANNED,
    REASON_PLANNING_FAILED,
    Pending,
    PendingItem,
    latest_events,
    pending,
)

T0 = datetime.fromisoformat("2026-12-08T10:00:00+04:00")


def entry(
    name: str, status: TaskStatus, folder: TaskFolder = "tasks", age_min: int = 0
) -> TaskEntry:
    base = {"inbox": "Agent/Inbox", "tasks": "Agent/Tasks", "archive": "Agent/Archive"}[folder]
    task = Task(id=f"{base}/{name}.md", title=name, body="", status=status, created=T0)
    return TaskEntry(task=task, folder=folder, updated=T0 - timedelta(minutes=age_min))


def ev(task_id: str, kind: EventKind, minute: int) -> Event:
    return Event(ts=T0 + timedelta(minutes=minute), kind=kind, task_id=task_id, message="m")


INBOX_NEW = entry("a", TaskStatus.NEW, "inbox", age_min=1)
TASK_NEW = entry("b", TaskStatus.NEW, age_min=2)
PLANNED = entry("c", TaskStatus.PLANNED, age_min=3)
APPROVED = entry("d", TaskStatus.APPROVED, age_min=4)
HELD_APPROVED = entry("e", TaskStatus.APPROVED, age_min=5)
RUNNING = entry("f", TaskStatus.RUNNING, age_min=6)
DONE = entry("g", TaskStatus.DONE, "archive", age_min=7)
FAILED = entry("h", TaskStatus.FAILED, age_min=8)
REJECTED = entry("i", TaskStatus.REJECTED, age_min=9)
ALL = [INBOX_NEW, TASK_NEW, PLANNED, APPROVED, HELD_APPROVED, RUNNING, DONE, FAILED, REJECTED]


def test_groups_by_who_acts_next() -> None:
    events = [ev(HELD_APPROVED.task.id, EventKind.TASK_HELD, 1)]

    assert pending(ALL, events) == Pending(
        waiting_for_agent=[
            PendingItem(INBOX_NEW, REASON_NEW),
            PendingItem(TASK_NEW, REASON_NEW),
            PendingItem(APPROVED, REASON_APPROVED),
        ],
        waiting_for_owner=[
            PendingItem(PLANNED, REASON_PLANNED),
            PendingItem(HELD_APPROVED, REASON_HELD),
        ],
    )


def test_nothing_pending() -> None:
    assert pending([RUNNING, DONE, FAILED, REJECTED], []) == Pending([], [])


def test_held_only_while_latest_event_is_task_held() -> None:
    tid = HELD_APPROVED.task.id
    events = [
        ev(tid, EventKind.TASK_HELD, 1),
        ev(tid, EventKind.RUN_STARTED, 2),
        ev("Agent/Tasks/other.md", EventKind.TASK_HELD, 3),
    ]

    assert pending([HELD_APPROVED], events).waiting_for_agent == [
        PendingItem(HELD_APPROVED, REASON_APPROVED)
    ]


def test_latest_event_per_task() -> None:
    a, b = PLANNED.task.id, TASK_NEW.task.id
    events = [ev(a, EventKind.TASK_PLANNED, 1), ev(b, EventKind.TASK_PICKED_UP, 2)]

    assert latest_events(events) == {a: events[0], b: events[1]}


def test_latest_event_uses_time_not_list_order() -> None:
    tid = PLANNED.task.id
    events = [ev(tid, EventKind.TASK_HELD, 5), ev(tid, EventKind.TASK_PLANNED, 1)]  # newest first

    assert latest_events(events) == {tid: events[0]}


def test_events_without_task_are_ignored() -> None:
    event = Event(ts=T0, kind=EventKind.PAUSED, message="m")

    assert latest_events([event]) == {}


def test_held_planned_note_is_listed_once_as_held() -> None:
    events = [ev(PLANNED.task.id, EventKind.TASK_HELD, 1)]

    assert pending([PLANNED], events).waiting_for_owner == [PendingItem(PLANNED, REASON_HELD)]


# --- planning failed: core retries only after the note changes -------------------------------


def test_failed_planning_waits_for_owner_until_note_changes() -> None:
    # The agent writes the error into the note, then records the event: updated <= event ts.
    events = [
        ev(TASK_NEW.task.id, EventKind.TASK_PICKED_UP, 1),
        ev(TASK_NEW.task.id, EventKind.PLANNER_ERROR, 2),
    ]

    assert pending([TASK_NEW], events) == Pending(
        waiting_for_agent=[], waiting_for_owner=[PendingItem(TASK_NEW, REASON_PLANNING_FAILED)]
    )


def test_owner_edit_after_failed_planning_goes_back_to_agent() -> None:
    edited = TASK_NEW.model_copy(update={"updated": T0 + timedelta(minutes=5)})
    events = [ev(TASK_NEW.task.id, EventKind.PLANNER_ERROR, 1)]

    assert pending([edited], events).waiting_for_agent == [PendingItem(edited, REASON_NEW)]


def test_new_attempt_after_failed_planning_goes_back_to_agent() -> None:
    """A daemon restart forgets the failed planning: core picks the task up again."""
    events = [
        ev(TASK_NEW.task.id, EventKind.PLANNER_ERROR, 1),
        ev(TASK_NEW.task.id, EventKind.TASK_PICKED_UP, 2),
    ]

    assert pending([TASK_NEW], events).waiting_for_agent == [PendingItem(TASK_NEW, REASON_NEW)]


def test_planner_error_on_a_planned_note_changes_nothing() -> None:
    events = [ev(PLANNED.task.id, EventKind.PLANNER_ERROR, 1)]

    assert pending([PLANNED], events).waiting_for_owner == [PendingItem(PLANNED, REASON_PLANNED)]

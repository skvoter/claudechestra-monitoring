"""Fixtures: a state dir with ``status.json`` and event files written through core's models."""

import logging
import os
from collections.abc import Iterable, Iterator
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest
from claudechestra.events import EVENTS_DIR, event_file_name
from claudechestra.models import STATUS_FILE, DaemonStatus, Event, EventKind

AT = datetime.fromisoformat("2026-12-08T10:15:30+04:00")


@pytest.fixture
def state_dir(tmp_path: Path) -> Path:
    folder = tmp_path / "state"
    folder.mkdir()
    return folder


def daemon_status(**overrides: Any) -> DaemonStatus:
    data: dict[str, Any] = {
        "core_version": "0.1.0",
        "pid": 4242,
        "started_at": AT,
        "heartbeat_at": AT,
    }
    data.update(overrides)
    return DaemonStatus.model_validate(data)


def write_status(state_dir: Path, status: DaemonStatus | None = None) -> DaemonStatus:
    status = status or daemon_status()
    (state_dir / STATUS_FILE).write_text(status.model_dump_json(indent=2), encoding="utf-8")
    return status


def event(ts: str, kind: EventKind = EventKind.RUN_DONE, message: str = "m") -> Event:
    return Event(ts=datetime.fromisoformat(ts), kind=kind, message=message)


def write_events(
    state_dir: Path, day: date, events: Iterable[Event], extra_lines: Iterable[str] = ()
) -> Path:
    folder = state_dir / EVENTS_DIR
    folder.mkdir(exist_ok=True)
    path = folder / event_file_name(day)
    lines = [e.model_dump_json() for e in events] + list(extra_lines)
    path.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
    return path


def note_text(
    status: str,
    title: str = "A task",
    *,
    run_id: str = "",
    plan: str = "",
    result: str = "",
    body: str = "Do something.",
) -> str:
    """A task note in core's format (``specs/task-lifecycle.md``), like core's own fixtures."""
    return (
        f"---\nstatus: {status}\ncreated: 2026-12-05T21:10\nrun_id: {run_id}\nplan_sha:\n---\n"
        f"# {title}\n\n{body}\n\n## Plan\n{plan}\n## Result\n{result}"
    )


def put_note(vault: Path, rel: str, text: str, mtime: datetime | None = None) -> Path:
    path = vault / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        f.write(text)
    if mtime is not None:
        os.utime(path, (mtime.timestamp(), mtime.timestamp()))
    return path


@pytest.fixture
def clean_loggers() -> Iterator[None]:
    """Undo ``configure_logging``: restore the app's and uvicorn's log handlers after a test."""
    names = ["claudechestra_monitoring", "uvicorn", "uvicorn.error"]
    saved = {n: list(logging.getLogger(n).handlers) for n in names}
    yield
    for name, handlers in saved.items():
        logger = logging.getLogger(name)
        for h in logger.handlers:
            if h not in handlers:
                h.close()
        logger.handlers = handlers

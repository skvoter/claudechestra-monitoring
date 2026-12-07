"""Readers for the core daemon's state files: ``status.json`` and the daily event logs.

Both files are owned by core and may be mid-write or from a newer core. Readers never raise
on bad content: ``read_status`` returns ``StatusUnavailable`` with a reason, and ``read_events``
skips lines it cannot parse and counts them. Nothing here writes to the state dir.
"""

import json
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from claudechestra.events import EVENTS_DIR, event_files
from claudechestra.models import STATUS_FILE, DaemonStatus, Event, EventKind
from pydantic import ValidationError

SCHEMA_VERSION: int = DaemonStatus.model_fields["schema_version"].default
"""The newest ``status.json`` schema this build understands."""


@dataclass(frozen=True)
class StatusUnavailable:
    """``status.json`` exists but cannot be used; ``reason`` says why."""

    reason: str


def read_status(state_dir: Path) -> DaemonStatus | StatusUnavailable | None:
    """The daemon's status; ``None`` if it never wrote one."""
    try:
        text = (state_dir / STATUS_FILE).read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError as e:
        return StatusUnavailable(f"unreadable: {e.strerror or e}")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        return StatusUnavailable(f"unreadable: invalid JSON ({e.msg})")
    if not isinstance(data, dict):
        return StatusUnavailable("unreadable: not a JSON object")
    version = data.get("schema_version")
    if isinstance(version, int) and version > SCHEMA_VERSION:
        return StatusUnavailable(
            f"newer core: status schema {version}, this monitoring reads up to {SCHEMA_VERSION}"
        )
    try:
        return DaemonStatus.model_validate(data)
    except ValidationError as e:
        return StatusUnavailable(f"unreadable: {e.error_count()} invalid field(s)")


@dataclass(frozen=True)
class EventsResult:
    events: list[Event]
    """Newest first."""
    skipped_lines: int
    """Lines in the files read that could not be parsed (torn, or from a newer core)."""


def read_events(
    state_dir: Path,
    *,
    since: datetime | None = None,
    kinds: Collection[EventKind] | None = None,
    limit: int | None = None,
) -> EventsResult:
    """Events at or after ``since`` of the given ``kinds``, newest first, at most ``limit``."""
    # Files are named by the writer's local day; a day of margin covers any offset difference.
    first_day = None if since is None else since.astimezone().date() - timedelta(days=1)
    events: list[Event] = []
    skipped = 0
    for path in event_files(state_dir / EVENTS_DIR, first_day):
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            if not line.strip():
                continue
            try:
                ev = Event.model_validate_json(line)
            except ValidationError:
                skipped += 1
                continue
            if since is not None and ev.ts < since:
                continue
            if kinds is not None and ev.kind not in kinds:
                continue
            events.append(ev)
    events.sort(key=lambda e: e.ts, reverse=True)
    return EventsResult(events=events if limit is None else events[:limit], skipped_lines=skipped)

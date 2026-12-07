"""Readers for the core's state files: never raise on a bad file, never write anything."""

import json
from datetime import date, datetime
from pathlib import Path

from claudechestra.models import STATUS_FILE, EventKind

from claudechestra_monitoring.state import (
    EventsResult,
    StatusUnavailable,
    read_events,
    read_status,
)
from tests.conftest import daemon_status, event, write_events, write_status

# --- read_status -------------------------------------------------------------------------------


def test_missing_status_is_none(state_dir: Path) -> None:
    assert read_status(state_dir) is None


def test_missing_state_dir_is_none(tmp_path: Path) -> None:
    assert read_status(tmp_path / "nope") is None


def test_valid_status_is_returned(state_dir: Path) -> None:
    written = write_status(state_dir, daemon_status(paused=True))

    assert read_status(state_dir) == written


def test_garbage_status_is_unreadable(state_dir: Path) -> None:
    for text in ["", "{not json", "[]", '{"pid": "x"}']:
        (state_dir / STATUS_FILE).write_text(text)

        result = read_status(state_dir)

        assert isinstance(result, StatusUnavailable), text
        assert result.reason.startswith("unreadable"), text


def test_status_that_cannot_be_read_is_unreadable(state_dir: Path) -> None:
    (state_dir / STATUS_FILE).mkdir()

    result = read_status(state_dir)

    assert isinstance(result, StatusUnavailable)
    assert result.reason.startswith("unreadable")


def test_newer_schema_is_reported_as_newer_core(state_dir: Path) -> None:
    data = json.loads(daemon_status().model_dump_json())
    data.update(schema_version=99, something_new=True)
    (state_dir / STATUS_FILE).write_text(json.dumps(data))

    result = read_status(state_dir)

    assert isinstance(result, StatusUnavailable)
    assert result.reason.startswith("newer core")
    assert "99" in result.reason


def test_unknown_field_at_current_schema_is_unreadable(state_dir: Path) -> None:
    data = json.loads(daemon_status().model_dump_json())
    data["something_new"] = True
    (state_dir / STATUS_FILE).write_text(json.dumps(data))

    result = read_status(state_dir)

    assert isinstance(result, StatusUnavailable)
    assert result.reason.startswith("unreadable")


# --- read_events -------------------------------------------------------------------------------

DAY1, DAY2 = date(2026, 12, 7), date(2026, 12, 8)
E1 = event("2026-12-07T09:00:00+04:00", EventKind.TASK_PLANNED)
E2 = event("2026-12-07T18:00:00+04:00", EventKind.RUN_FAILED)
E3 = event("2026-12-08T08:00:00+04:00", EventKind.RUN_STARTED)
E4 = event("2026-12-08T09:00:00+04:00", EventKind.RUN_DONE)


def two_days(state_dir: Path) -> None:
    write_events(state_dir, DAY1, [E1, E2])
    write_events(state_dir, DAY2, [E3, E4])


def test_no_events_dir_is_empty(state_dir: Path) -> None:
    assert read_events(state_dir) == EventsResult(events=[], skipped_lines=0)


def test_events_newest_first_across_files(state_dir: Path) -> None:
    two_days(state_dir)

    assert read_events(state_dir).events == [E4, E3, E2, E1]


def test_since_cuts_inside_a_file_inclusive(state_dir: Path) -> None:
    two_days(state_dir)

    assert read_events(state_dir, since=E2.ts).events == [E4, E3, E2]


def test_since_in_another_timezone_finds_previous_local_day(state_dir: Path) -> None:
    two_days(state_dir)
    since = datetime.fromisoformat("2026-12-07T13:30:00+00:00")  # 17:30 at +04:00, day 1

    assert read_events(state_dir, since=since).events == [E4, E3, E2]


def test_kinds_filter(state_dir: Path) -> None:
    two_days(state_dir)

    result = read_events(state_dir, kinds={EventKind.RUN_FAILED, EventKind.RUN_DONE})

    assert result.events == [E4, E2]


def test_limit_applies_after_filtering(state_dir: Path) -> None:
    two_days(state_dir)

    result = read_events(state_dir, kinds={EventKind.RUN_FAILED, EventKind.TASK_PLANNED}, limit=1)

    assert result.events == [E2]


def test_bad_lines_are_skipped_and_counted(state_dir: Path) -> None:
    unknown_kind = json.loads(E3.model_dump_json()) | {"kind": "from_the_future"}
    extra_field = json.loads(E3.model_dump_json()) | {"new_field": 1}
    write_events(
        state_dir,
        DAY2,
        [E3, E4],
        extra_lines=["", json.dumps(unknown_kind), json.dumps(extra_field), '{"ts": "2026-12'],
    )

    result = read_events(state_dir)

    assert result == EventsResult(events=[E4, E3], skipped_lines=3)


def test_skipped_lines_count_only_files_read(state_dir: Path) -> None:
    write_events(state_dir, date(2026, 12, 5), [], extra_lines=["garbage"])  # before the margin
    write_events(state_dir, DAY2, [E4])

    assert read_events(state_dir, since=E4.ts) == EventsResult(events=[E4], skipped_lines=0)


def test_event_file_that_cannot_be_read_is_passed_over(state_dir: Path) -> None:
    write_events(state_dir, DAY2, [E4])
    (state_dir / "events" / "events-2026-12-07.jsonl").mkdir()

    assert read_events(state_dir) == EventsResult(events=[E4], skipped_lines=0)


# --- read-only ---------------------------------------------------------------------------------


def snapshot(folder: Path) -> dict[str, tuple[bytes, int]]:
    return {
        str(p.relative_to(folder)): (p.read_bytes(), p.stat().st_mtime_ns)
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def test_readers_never_change_the_state_dir(state_dir: Path) -> None:
    write_status(state_dir)
    two_days(state_dir)
    write_events(state_dir, date(2026, 12, 6), [], extra_lines=["torn"])
    before = snapshot(state_dir)
    dirs_before = sorted(p for p in state_dir.rglob("*") if p.is_dir())

    read_status(state_dir)
    read_events(state_dir)
    read_events(state_dir, since=E3.ts, kinds={EventKind.RUN_DONE}, limit=1)

    assert snapshot(state_dir) == before
    assert sorted(p for p in state_dir.rglob("*") if p.is_dir()) == dirs_before

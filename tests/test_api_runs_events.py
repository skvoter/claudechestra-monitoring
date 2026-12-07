"""``/runs``, ``/runs/{run_id}/log``, ``/errors`` and ``/events`` over hand-written files."""

from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from claudechestra.models import CurrentRun, Event, EventKind
from fastapi.testclient import TestClient

from tests.api import client, make_settings
from tests.conftest import daemon_status, write_events, write_status

T0 = datetime.fromisoformat("2026-12-08T10:00:00+04:00")
RUN = "20261208-1000-a3f9"
LIVE = "20261208-1030-bbbb"
LOG = "# Run 20261208-1000-a3f9\n\n```\n$ ffmpeg -i in.wav out.wav\nexit 0\n```\n"


def at(minute: float) -> datetime:
    return T0 + timedelta(minutes=minute)


def ev(kind: EventKind, minute: float, run_id: str | None = None, msg: str = "m") -> Event:
    return Event(ts=at(minute), kind=kind, task_id="Agent/Tasks/x.md", run_id=run_id, message=msg)


EVENTS = [
    ev(EventKind.TASK_PLANNED, 0),
    ev(EventKind.RUN_STARTED, 1, RUN),
    ev(EventKind.RUN_FAILED, 3, RUN, "step 1 failed"),
    ev(EventKind.SYNC_CONFLICT, 5, msg="rebase conflict"),
    ev(EventKind.PAUSED, 6),
    ev(EventKind.TASK_HELD, 7),
    ev(EventKind.RUN_STARTED, 30, LIVE),
]


@pytest.fixture
def files(tmp_path: Path) -> Path:
    state = tmp_path / "state"
    state.mkdir()
    write_events(state, date(2026, 12, 8), EVENTS, extra_lines=["torn{"])
    live = CurrentRun(run_id=LIVE, task_id="Agent/Tasks/x.md", step=1, steps=1, started_at=at(30))
    write_status(state, daemon_status(current_run=live))
    logs = tmp_path / "vault" / "Agent" / "Logs"
    logs.mkdir(parents=True)
    (logs / f"{RUN}.md").write_text(LOG, encoding="utf-8")
    return tmp_path


@pytest.fixture
def api(files: Path) -> TestClient:
    return client(make_settings(files))


# --- /runs -------------------------------------------------------------------------------------


def test_runs(api: TestClient) -> None:
    data = api.get("/runs").json()

    assert [(r["run_id"], r["status"]) for r in data["runs"]] == [
        (LIVE, "running"),
        (RUN, "failed"),
    ]
    failed = data["runs"][1]
    assert failed["task_id"] == "Agent/Tasks/x.md"
    assert failed["duration_s"] == 120
    assert datetime.fromisoformat(failed["started_at"]) == at(1)
    assert datetime.fromisoformat(failed["finished_at"]) == at(3)
    assert failed["log_url"] == f"/runs/{RUN}/log"


def test_runs_limit(api: TestClient) -> None:
    assert [r["run_id"] for r in api.get("/runs?limit=1").json()["runs"]] == [LIVE]


def test_runs_without_status_marks_open_run_interrupted(files: Path) -> None:
    (files / "state" / "status.json").unlink()

    data = client(make_settings(files)).get("/runs").json()

    assert data["runs"][0]["status"] == "interrupted"


# --- /runs/{run_id}/log ------------------------------------------------------------------------


def test_run_log_is_served_as_markdown(api: TestClient) -> None:
    response = api.get(f"/runs/{RUN}/log")

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/markdown; charset=utf-8"
    assert response.text == LOG


@pytest.mark.parametrize(
    "run_id",
    [
        "..%2Fx",
        "x.md",
        "20261208-1000-A3F9",
        "%20",
        "20261208-1000-a3f9%2F..%2F..%2Fx",
        "20261208-1000-a3f9.md",
    ],
)
def test_run_log_refuses_bad_ids(api: TestClient, run_id: str) -> None:
    assert api.get(f"/runs/{run_id}/log").status_code == 400


def test_run_log_traversal_in_path_never_reaches_a_file(api: TestClient, files: Path) -> None:
    (files / "vault" / "secret.md").write_text("secret")

    response = api.get(f"/runs/{RUN}/../../secret.md/log")

    assert response.status_code in (400, 404)
    assert "secret" not in response.text


def test_run_log_symlink_out_of_logs_is_refused(api: TestClient, files: Path) -> None:
    outside = files / "outside.md"
    outside.write_text("not a log")
    link = "20261208-1100-cccc"
    (files / "vault" / "Agent" / "Logs" / f"{link}.md").symlink_to(outside)

    response = api.get(f"/runs/{link}/log")

    assert response.status_code == 400
    assert "not a log" not in response.text


def test_run_log_missing_is_404(api: TestClient) -> None:
    assert api.get("/runs/20261208-1100-dddd/log").status_code == 404


# --- /errors -----------------------------------------------------------------------------------


def test_errors_only_problem_kinds_newest_first(api: TestClient) -> None:
    data = api.get("/errors").json()

    assert [e["kind"] for e in data["events"]] == ["task_held", "sync_conflict", "run_failed"]
    assert data["events"][1]["message"] == "rebase conflict"


def test_errors_since(api: TestClient) -> None:
    since = at(4).isoformat()

    data = api.get("/errors", params={"since": since}).json()

    assert [e["kind"] for e in data["events"]] == ["task_held", "sync_conflict"]


@pytest.mark.parametrize("since", ["2026-12-08T10:00:00", "yesterday"])
def test_errors_bad_since_is_400(api: TestClient, since: str) -> None:
    assert api.get("/errors", params={"since": since}).status_code == 400


# --- /events -----------------------------------------------------------------------------------


def test_events_all_newest_first_with_skipped(api: TestClient) -> None:
    data = api.get("/events").json()

    assert len(data["events"]) == len(EVENTS)
    assert data["events"][0]["run_id"] == LIVE
    assert data["skipped_lines"] == 1


def test_events_two_kinds_since_and_limit(api: TestClient) -> None:
    params: list[tuple[str, str | int | float | bool | None]] = [
        ("kind", "run_started"),
        ("kind", "paused"),
        ("since", at(2).isoformat()),
    ]

    data = api.get("/events", params=params).json()
    assert [e["kind"] for e in data["events"]] == ["run_started", "paused"]

    limited = api.get("/events", params=[*params, ("limit", "1")]).json()
    assert [e["kind"] for e in limited["events"]] == ["run_started"]


def test_events_unknown_kind_is_422(api: TestClient) -> None:
    assert api.get("/events", params={"kind": "bogus"}).status_code == 422


def test_events_naive_since_is_400(api: TestClient) -> None:
    assert api.get("/events", params={"since": "2026-12-08T10:00"}).status_code == 400


# --- read-only ---------------------------------------------------------------------------------


def snapshot(folder: Path) -> dict[str, tuple[bytes, int]]:
    return {
        str(p.relative_to(folder)): (p.read_bytes(), p.stat().st_mtime_ns)
        for p in sorted(folder.rglob("*"))
        if p.is_file() and not p.is_symlink()
    }


def test_endpoints_never_change_state_or_vault(api: TestClient, files: Path) -> None:
    before = snapshot(files)

    for path in ["/runs", f"/runs/{RUN}/log", "/runs/x/log", "/errors", "/events?kind=paused"]:
        api.get(path)

    assert snapshot(files) == before

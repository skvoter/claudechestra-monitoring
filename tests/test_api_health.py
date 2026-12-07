"""``/health``, ``/runs/current`` and ``/modules`` over hand-written state files."""

import json
import os
import subprocess
import sys
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

import pytest
from claudechestra.models import CurrentRun, ModuleStatus, SyncState
from fastapi.testclient import TestClient

from claudechestra_monitoring.app import create_app, pid_alive
from tests.api import FakeClock, client, make_settings
from tests.conftest import AT, daemon_status, write_status


@pytest.fixture
def state(tmp_path: Path) -> Path:
    folder = tmp_path / "state"
    folder.mkdir()
    return folder


def health(tmp_path: Path, clock: FakeClock | None = None, alive: bool = True) -> dict[str, object]:
    response = client(make_settings(tmp_path), clock, lambda pid: alive).get("/health")
    assert response.status_code == 200
    data: dict[str, object] = response.json()
    return data


# --- /health -----------------------------------------------------------------------------------


def test_health_down_without_status_file(tmp_path: Path, state: Path) -> None:
    data = health(tmp_path)

    assert data["level"] == "down"
    assert data["reasons"] == ["daemon has not written status.json"]


def test_health_ok_with_fresh_heartbeat(tmp_path: Path, state: Path) -> None:
    write_status(state, daemon_status(last_poll_at=AT, last_sync=SyncState(ok=True, at=AT)))
    clock = FakeClock()
    clock.advance(12)

    data = health(tmp_path, clock)

    assert (data["level"], data["reasons"], data["heartbeat_age_s"]) == ("ok", [], 12)
    assert data["last_sync"] == {"ok": True, "at": "2026-12-08T10:15:30+04:00", "error": None}


def test_health_down_with_stale_heartbeat(tmp_path: Path, state: Path) -> None:
    write_status(state, daemon_status(last_poll_at=AT))
    clock = FakeClock()
    clock.advance(3 * 45 + 1)

    assert health(tmp_path, clock)["level"] == "down"


def test_health_down_when_stopped(tmp_path: Path, state: Path) -> None:
    write_status(state, daemon_status(last_poll_at=AT, stopped_at=AT))

    assert health(tmp_path)["reasons"] == ["stopped"]


def test_health_down_when_process_gone(tmp_path: Path, state: Path) -> None:
    write_status(state, daemon_status(last_poll_at=AT))

    assert health(tmp_path, alive=False)["reasons"] == ["process 4242 is not running"]


def test_health_degraded_when_pull_failed(tmp_path: Path, state: Path) -> None:
    write_status(state, daemon_status(last_poll_at=AT, last_sync=SyncState(ok=False, at=AT)))

    assert health(tmp_path)["level"] == "degraded"


def test_health_degraded_when_paused(tmp_path: Path, state: Path) -> None:
    write_status(state, daemon_status(last_poll_at=AT, paused=True))

    data = health(tmp_path)

    assert (data["level"], data["paused"]) == ("degraded", True)


def test_health_uses_configured_poll_interval(tmp_path: Path, state: Path) -> None:
    write_status(state, daemon_status(last_poll_at=AT))
    clock = FakeClock()
    clock.advance(3 * 30 + 1)
    settings = make_settings(tmp_path, "poll_interval_s = 30\n")

    data = client(settings, clock).get("/health").json()

    assert data["level"] == "down"


# --- /runs/current -----------------------------------------------------------------------------


def test_current_run_is_null_when_idle(tmp_path: Path, state: Path) -> None:
    write_status(state)

    response = client(make_settings(tmp_path)).get("/runs/current")

    assert response.status_code == 200
    assert response.json() is None


def test_current_run_is_null_without_status(tmp_path: Path, state: Path) -> None:
    assert client(make_settings(tmp_path)).get("/runs/current").json() is None


def test_current_run_is_null_when_status_unreadable(tmp_path: Path, state: Path) -> None:
    (state / "status.json").write_text("{")

    assert client(make_settings(tmp_path)).get("/runs/current").json() is None


def test_current_run_shows_progress(tmp_path: Path, state: Path) -> None:
    run = CurrentRun(
        run_id="20261208-1015-a3f9", task_id="Agent/Tasks/x.md", step=2, steps=3, started_at=AT
    )
    write_status(state, daemon_status(current_run=run))
    clock = FakeClock()
    clock.advance(600)

    data = client(make_settings(tmp_path), clock).get("/runs/current").json()

    assert data == {
        "run_id": "20261208-1015-a3f9",
        "task_id": "Agent/Tasks/x.md",
        "step": 2,
        "steps": 3,
        "elapsed_s": 600,
        "timeout_s": 1800,
    }


# --- /modules ----------------------------------------------------------------------------------


def test_modules_lists_modules_with_problems(tmp_path: Path, state: Path) -> None:
    modules = [
        ModuleStatus(id="audio", version="0.1.0", state="enabled"),
        ModuleStatus(id="video", version=None, state="invalid", problems=["requires core >=0.3"]),
    ]
    write_status(state, daemon_status(modules=modules))

    data = client(make_settings(tmp_path)).get("/modules").json()

    assert data == {"modules": [m.model_dump() for m in modules]}


def test_modules_empty_without_status(tmp_path: Path, state: Path) -> None:
    assert client(make_settings(tmp_path)).get("/modules").json() == {"modules": []}


# --- safety ------------------------------------------------------------------------------------


def route_methods(routes: Sequence[object], prefix: str = "") -> set[tuple[str, str]]:
    """(path, method) for every route, descending into included routers.

    A route that is neither an endpoint nor an included router yields ``"?"``, so an unknown
    route type (e.g. after a FastAPI upgrade) fails the guard instead of slipping past it.
    """
    found: set[tuple[str, str]] = set()
    for route in routes:
        router = getattr(route, "original_router", None)
        if router is not None:
            found |= route_methods(router.routes, prefix)
            continue
        path = prefix + str(getattr(route, "path", "?"))
        found |= {(path, m) for m in getattr(route, "methods", None) or {"?"}}
    return found


def test_every_route_is_get_only(tmp_path: Path) -> None:
    methods = route_methods(create_app(make_settings(tmp_path)).routes)

    assert ("/health", "GET") in methods
    assert {m for _, m in methods} <= {"GET", "HEAD"}, sorted(methods)


def test_every_api_operation_is_get(tmp_path: Path) -> None:
    schema = create_app(make_settings(tmp_path)).openapi()

    assert {op for ops in schema["paths"].values() for op in ops} == {"get"}


def test_responses_never_contain_config_paths(tmp_path: Path, state: Path) -> None:
    write_status(
        state,
        daemon_status(
            last_poll_at=AT,
            current_run=CurrentRun(
                run_id="r", task_id="Agent/Tasks/x.md", step=1, steps=1, started_at=AT
            ),
        ),
    )
    c = client(make_settings(tmp_path))

    for path in ["/health", "/runs/current", "/modules", "/openapi.json"]:
        text = json.dumps(c.get(path).json())
        assert str(tmp_path / "vault") not in text, path
        assert str(state) not in text, path


# --- pid_alive ---------------------------------------------------------------------------------


def test_pid_alive_for_this_process() -> None:
    assert pid_alive(os.getpid()) is True


def test_pid_not_alive_after_exit() -> None:
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait()

    assert pid_alive(child.pid) is False


def test_pid_alive_when_not_permitted_to_signal() -> None:
    # pid 1 (launchd/init) belongs to root: signalling it is refused, but it exists
    if os.geteuid() == 0:
        pytest.skip("root may signal any process")
    assert pid_alive(1) is True


def test_default_clock_is_the_real_time(tmp_path: Path, state: Path) -> None:
    write_status(state, daemon_status(heartbeat_at=datetime.now().astimezone()))
    app = create_app(make_settings(tmp_path), pid_alive=lambda pid: True)

    data = TestClient(app).get("/health").json()

    assert data["heartbeat_age_s"] < 60

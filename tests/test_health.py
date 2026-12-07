"""``assess``: the health rules, case by case. Pure: no files, no clock, no processes."""

from datetime import datetime, timedelta
from typing import Any

import pytest
from claudechestra.models import CurrentRun, DaemonStatus, ModuleStatus, SyncState

from claudechestra_monitoring.health import NOT_ENABLED, Health, assess
from claudechestra_monitoring.state import StatusUnavailable

NOW = datetime.fromisoformat("2026-12-08T12:00:00+04:00")
INTERVAL = 45
TIMEOUT = 1800


def ago(seconds: float) -> datetime:
    return NOW - timedelta(seconds=seconds)


def status(**overrides: Any) -> DaemonStatus:
    data: dict[str, Any] = {
        "core_version": "0.1.0",
        "pid": 4242,
        "started_at": ago(3600),
        "heartbeat_at": ago(10),
        "last_poll_at": ago(20),
        "last_sync": SyncState(ok=True, at=ago(20)),
    }
    data.update(overrides)
    return DaemonStatus.model_validate(data)


def run(started_s_ago: float) -> CurrentRun:
    return CurrentRun(
        run_id="r", task_id="Agent/Tasks/x.md", step=1, steps=2, started_at=ago(started_s_ago)
    )


def check(s: DaemonStatus | StatusUnavailable | None, alive: bool = True) -> Health:
    return assess(
        s, NOW, poll_interval_s=INTERVAL, run_timeout_s=TIMEOUT, pid_alive=lambda pid: alive
    )


def test_healthy_is_ok() -> None:
    health = check(status())

    assert (health.level, health.reasons) == ("ok", [])
    assert (health.heartbeat_age_s, health.last_poll_age_s) == (10, 20)
    assert health.last_sync == SyncState(ok=True, at=ago(20))
    assert health.paused is False


@pytest.mark.parametrize(
    ("given", "alive", "reason"),
    [
        (None, True, "daemon has not written status.json"),
        (StatusUnavailable("unreadable: invalid JSON"), True, "unreadable: invalid JSON"),
        (status(stopped_at=ago(5)), True, "stopped"),
        (status(heartbeat_at=ago(3 * INTERVAL + 1)), True, "no heartbeat for 136s"),
        (status(), False, "process 4242 is not running"),
    ],
)
def test_down_rules(
    given: DaemonStatus | StatusUnavailable | None, alive: bool, reason: str
) -> None:
    health = check(given, alive)

    assert health.level == "down"
    assert reason in health.reasons


def test_no_status_has_no_ages() -> None:
    health = check(None)

    assert (health.heartbeat_age_s, health.last_poll_age_s, health.last_sync) == (None, None, None)


@pytest.mark.parametrize(
    ("given", "reason"),
    [
        (
            status(last_sync=SyncState(ok=False, at=ago(20), error="conflict")),
            "last pull failed: conflict",
        ),
        (status(last_sync=SyncState(ok=False, at=ago(20))), "last pull failed"),
        (status(paused=True), "paused (Agent/STOP.md)"),
        (status(last_poll_at=ago(3 * INTERVAL + 1)), "no poll cycle for 136s"),
        (status(last_poll_at=None, started_at=ago(3 * INTERVAL + 1)), "no poll cycle since start"),
        (status(current_run=run(TIMEOUT + INTERVAL + 1)), "run r is past its timeout"),
        (
            status(
                modules=[
                    ModuleStatus(
                        id="audio", version="0.1.0", state="disabled", problems=["ffmpeg missing"]
                    )
                ]
            ),
            "module audio: ffmpeg missing",
        ),
    ],
)
def test_degraded_rules(given: DaemonStatus, reason: str) -> None:
    health = check(given)

    assert health.level == "degraded"
    assert health.reasons == [reason]


def test_module_not_enabled_is_not_degraded() -> None:
    notes = ModuleStatus(id="notes", version="0.1.0", state="disabled", problems=[NOT_ENABLED])

    health = check(status(modules=[notes]))

    assert health.level == "ok"
    assert health.reasons == []


def test_module_not_enabled_plus_real_problem_degrades() -> None:
    problems = ["missing system tool: ffmpeg", NOT_ENABLED]
    audio = ModuleStatus(id="audio", version="0.1.0", state="disabled", problems=problems)

    health = check(status(modules=[audio]))

    assert health.level == "degraded"
    assert health.reasons == ["module audio: missing system tool: ffmpeg"]


def test_paused_is_reported_in_field() -> None:
    assert check(status(paused=True)).paused is True


def test_long_run_does_not_mean_stuck_loop() -> None:
    # a run blocks the loop: last_poll_at is old, but the run is within its timeout
    health = check(status(last_poll_at=ago(600), current_run=run(600)))

    assert health.level == "ok"


def test_new_daemon_not_yet_polled_is_ok() -> None:
    assert check(status(last_poll_at=None, started_at=ago(5))).level == "ok"


def test_worst_level_wins_and_reasons_add_up() -> None:
    health = check(status(paused=True, heartbeat_at=ago(1000)))

    assert health.level == "down"
    assert health.reasons == ["no heartbeat for 1000s", "paused (Agent/STOP.md)"]


def test_boundaries_at_exactly_three_intervals_are_fresh() -> None:
    edge = 3 * INTERVAL
    health = check(status(heartbeat_at=ago(edge), last_poll_at=ago(edge)))

    assert health.level == "ok"


def test_run_timeout_boundary() -> None:
    assert check(status(current_run=run(TIMEOUT + INTERVAL))).level == "ok"


def test_stopped_daemon_pid_is_not_checked() -> None:
    calls: list[int] = []

    def alive(pid: int) -> bool:
        calls.append(pid)
        return False

    health = assess(
        status(stopped_at=ago(5)),
        NOW,
        poll_interval_s=INTERVAL,
        run_timeout_s=TIMEOUT,
        pid_alive=alive,
    )

    assert health.reasons == ["stopped"]
    assert calls == []

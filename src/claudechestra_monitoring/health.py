"""Health rules: ``ok`` / ``degraded`` / ``down`` from the daemon's status. Pure: no I/O.

Each rule that applies adds a reason; the worst level wins. The API and the dashboard both call
``assess``, so they can never disagree.

``down``: no status, an unavailable status, a clean stop, no heartbeat for more than 3 poll
intervals, or the daemon's process is gone.
``degraded``: the last pull failed, paused (kill switch), the loop is stuck (no run, and no poll
cycle for more than 3 intervals), a run past its timeout plus one interval, a module with problems
(not being enabled is not one: see ``module_problems``).
"""

from collections.abc import Callable
from datetime import datetime
from typing import Literal

from claudechestra.models import DaemonStatus, ModuleStatus, SyncState

from claudechestra_monitoring.api_models import ApiModel
from claudechestra_monitoring.state import StatusUnavailable

Level = Literal["ok", "degraded", "down"]
STALE_INTERVALS = 3
"""Heartbeat or poll older than this many poll intervals counts as stale."""
NOT_ENABLED = "not listed in enabled_modules"
"""Core's reason for an installed module the owner has not enabled: a choice, not a fault."""


def module_problems(module: ModuleStatus) -> list[str]:
    """The module's problems, without ``NOT_ENABLED``: core 0.1.1+ always reports its built-in
    ``notes`` module, which most owners never enable."""
    return [p for p in module.problems if p != NOT_ENABLED]


class Health(ApiModel):
    level: Level
    reasons: list[str]
    heartbeat_age_s: float | None = None
    last_poll_age_s: float | None = None
    last_sync: SyncState | None = None
    paused: bool = False


def assess(
    status: DaemonStatus | StatusUnavailable | None,
    now: datetime,
    *,
    poll_interval_s: int,
    run_timeout_s: int,
    pid_alive: Callable[[int], bool],
) -> Health:
    if status is None:
        return Health(level="down", reasons=["daemon has not written status.json"])
    if isinstance(status, StatusUnavailable):
        return Health(level="down", reasons=[status.reason])

    stale_after = STALE_INTERVALS * poll_interval_s
    heartbeat_age = (now - status.heartbeat_at).total_seconds()
    poll_age = None if status.last_poll_at is None else (now - status.last_poll_at).total_seconds()
    down: list[str] = []
    degraded: list[str] = []

    if status.stopped_at is not None:
        down.append("stopped")
    elif not pid_alive(status.pid):
        down.append(f"process {status.pid} is not running")
    if heartbeat_age > stale_after:
        down.append(f"no heartbeat for {int(heartbeat_age)}s")

    if status.last_sync is not None and not status.last_sync.ok:
        error = status.last_sync.error
        degraded.append("last pull failed" + (f": {error}" if error else ""))
    if status.paused:
        degraded.append("paused (Agent/STOP.md)")
    run = status.current_run
    if run is None:
        if poll_age is not None and poll_age > stale_after:
            degraded.append(f"no poll cycle for {int(poll_age)}s")
        elif poll_age is None and (now - status.started_at).total_seconds() > stale_after:
            degraded.append("no poll cycle since start")
    elif (now - run.started_at).total_seconds() > run_timeout_s + poll_interval_s:
        degraded.append(f"run {run.run_id} is past its timeout")
    for module in status.modules:
        degraded.extend(f"module {module.id}: {problem}" for problem in module_problems(module))

    level: Level = "down" if down else "degraded" if degraded else "ok"
    return Health(
        level=level,
        reasons=down + degraded,
        heartbeat_age_s=heartbeat_age,
        last_poll_age_s=poll_age,
        last_sync=status.last_sync,
        paused=status.paused,
    )

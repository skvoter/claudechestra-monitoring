"""The FastAPI app. Read-only by construction: only GET routes are registered.

``create_app`` takes everything from outside (settings, clock, pid check), so tests run it
against files in a temp dir with a fake clock. Each area has its own router module.
"""

import os
from collections.abc import Callable
from datetime import datetime

from fastapi import FastAPI

from claudechestra_monitoring import __version__, routes_health, routes_runs, routes_tasks, ui
from claudechestra_monitoring.context import Context
from claudechestra_monitoring.settings import Settings


def _now() -> datetime:
    return datetime.now().astimezone()


def pid_alive(pid: int) -> bool:
    """Whether process ``pid`` exists on this machine. No permission to signal it still counts."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def create_app(
    settings: Settings,
    *,
    clock: Callable[[], datetime] = _now,
    pid_alive: Callable[[int], bool] = pid_alive,
) -> FastAPI:
    app = FastAPI(
        title="Claudechestra monitoring",
        version=__version__,
        description="Read-only status of the Claudechestra daemon.",
    )
    app.state.ctx = Context(settings=settings, clock=clock, pid_alive=pid_alive)
    app.include_router(routes_health.router)
    app.include_router(routes_tasks.router)
    app.include_router(routes_runs.router)
    app.include_router(ui.router)
    return app

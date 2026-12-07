"""What every route needs: settings, the clock and the pid check, injected by ``create_app``."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from fastapi import Request

from claudechestra_monitoring.settings import Settings


@dataclass(frozen=True)
class Context:
    settings: Settings
    clock: Callable[[], datetime]
    pid_alive: Callable[[int], bool]


def get_context(request: Request) -> Context:
    """FastAPI dependency: ``ctx: Annotated[Context, Depends(get_context)]``."""
    ctx: Context = request.app.state.ctx
    return ctx

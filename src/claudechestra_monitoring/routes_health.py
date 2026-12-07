"""``/health``, ``/runs/current`` and ``/modules``: all from ``status.json``."""

from typing import Annotated

from claudechestra.models import DaemonStatus
from fastapi import APIRouter, Depends

from claudechestra_monitoring.api_models import CurrentRunOut, ModulesOut
from claudechestra_monitoring.context import Context, get_context
from claudechestra_monitoring.health import Health, assess
from claudechestra_monitoring.state import read_status

router = APIRouter()
Ctx = Annotated[Context, Depends(get_context)]


def _status(ctx: Context) -> DaemonStatus | None:
    status = read_status(ctx.settings.core.state_dir)
    return status if isinstance(status, DaemonStatus) else None


def health_for(ctx: Context) -> Health:
    core = ctx.settings.core
    return assess(
        read_status(core.state_dir),
        ctx.clock(),
        poll_interval_s=core.poll_interval_s,
        run_timeout_s=core.run_timeout_s,
        pid_alive=ctx.pid_alive,
    )


def current_run_for(ctx: Context) -> CurrentRunOut | None:
    status = _status(ctx)
    if status is None or status.current_run is None:
        return None
    run = status.current_run
    return CurrentRunOut(
        run_id=run.run_id,
        task_id=run.task_id,
        step=run.step,
        steps=run.steps,
        elapsed_s=(ctx.clock() - run.started_at).total_seconds(),
        timeout_s=ctx.settings.core.run_timeout_s,
    )


def modules_for(ctx: Context) -> ModulesOut:
    status = _status(ctx)
    return ModulesOut(modules=[] if status is None else status.modules)


@router.get("/health")
def health(ctx: Ctx) -> Health:
    return health_for(ctx)


@router.get("/runs/current")
def current_run(ctx: Ctx) -> CurrentRunOut | None:
    return current_run_for(ctx)


@router.get("/modules")
def modules(ctx: Ctx) -> ModulesOut:
    return modules_for(ctx)

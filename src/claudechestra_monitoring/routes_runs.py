"""``/runs``, ``/runs/{run_id}/log``, ``/errors`` and ``/events``: from the event log and run logs.

The run id in the log URL is untrusted. It must match core's run-id format exactly; the log path
built from it must still resolve inside ``Agent/Logs/`` (so a symlink can't lead out). Nothing
else in the vault is ever served.
"""

from collections.abc import Collection
from datetime import datetime
from typing import Annotated

from claudechestra.models import DaemonStatus, EventKind
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from claudechestra_monitoring.api_models import ApiModel
from claudechestra_monitoring.context import Context, get_context
from claudechestra_monitoring.runs import PROBLEM_KINDS, RunStatus, is_run_id, runs
from claudechestra_monitoring.state import read_events, read_status

router = APIRouter()
Ctx = Annotated[Context, Depends(get_context)]
LOGS_DIR = "Agent/Logs"


class RunOut(ApiModel):
    run_id: str
    task_id: str | None
    status: RunStatus
    started_at: datetime | None
    finished_at: datetime | None
    duration_s: float | None
    log_url: str


class RunList(ApiModel):
    runs: list[RunOut]


class EventOut(ApiModel):
    ts: datetime
    kind: EventKind
    task_id: str | None
    run_id: str | None
    message: str


class EventList(ApiModel):
    events: list[EventOut]
    skipped_lines: int
    """Lines in the event files read that could not be parsed."""


def parse_since(value: str | None) -> datetime | None:
    """ISO 8601 with an offset; a naive or malformed time is a 400 (no guessing time zones)."""
    if value is None:
        return None
    try:
        since = datetime.fromisoformat(value)
    except ValueError as e:
        raise HTTPException(
            status_code=400, detail=f"since: not an ISO 8601 time: {value!r}"
        ) from e
    if since.tzinfo is None:
        raise HTTPException(status_code=400, detail=f"since: needs a UTC offset: {value!r}")
    return since


def runs_for(ctx: Context, limit: int | None = None) -> RunList:
    state_dir = ctx.settings.core.state_dir
    status = read_status(state_dir)
    current = status.current_run if isinstance(status, DaemonStatus) else None
    found = runs(read_events(state_dir).events, current, limit=limit)
    return RunList(
        runs=[
            RunOut(
                run_id=r.run_id,
                task_id=r.task_id,
                status=r.status,
                started_at=r.started_at,
                finished_at=r.finished_at,
                duration_s=r.duration_s,
                log_url=f"/runs/{r.run_id}/log",
            )
            for r in found
        ]
    )


def run_log_for(ctx: Context, run_id: str) -> str:
    """The log note's text; raises ``HTTPException`` 400 (bad id, outside Agent/Logs) or 404."""
    if not is_run_id(run_id):
        raise HTTPException(status_code=400, detail="run id must look like 20261206-1015-a3f9")
    logs = (ctx.settings.core.vault / LOGS_DIR).resolve()
    path = (logs / f"{run_id}.md").resolve()
    if path.parent != logs:
        raise HTTPException(status_code=400, detail="run log resolves outside Agent/Logs")
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=f"no log for run {run_id}") from e


@router.get("/runs")
def list_runs(ctx: Ctx, limit: Annotated[int | None, Query(ge=1)] = None) -> RunList:
    return runs_for(ctx, limit)


@router.get("/runs/{run_id:path}/log", response_class=Response)
def run_log(ctx: Ctx, run_id: str) -> Response:
    return Response(content=run_log_for(ctx, run_id), media_type="text/markdown; charset=utf-8")


@router.get("/errors")
def errors(ctx: Ctx, since: str | None = None) -> EventList:
    return events_for(ctx, since=parse_since(since), kinds=PROBLEM_KINDS)


@router.get("/events")
def events(
    ctx: Ctx,
    since: str | None = None,
    kind: Annotated[list[EventKind] | None, Query()] = None,
    limit: Annotated[int | None, Query(ge=1)] = None,
) -> EventList:
    return events_for(ctx, since=parse_since(since), kinds=kind or None, limit=limit)


def events_for(
    ctx: Context,
    *,
    since: datetime | None = None,
    kinds: Collection[EventKind] | None = None,
    limit: int | None = None,
) -> EventList:
    result = read_events(ctx.settings.core.state_dir, since=since, kinds=kinds, limit=limit)
    return EventList(
        events=[EventOut.model_validate(e.model_dump()) for e in result.events],
        skipped_lines=result.skipped_lines,
    )

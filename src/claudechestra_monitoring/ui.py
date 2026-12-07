"""The HTML dashboard: ``/``, ``/ui/tasks/{task_id}`` and ``/ui/runs/{run_id}/log``.

Server-rendered with Jinja2, autoescape always on: titles, bodies, messages and logs come from
notes and command output and are untrusted. No JavaScript, no external assets, no forms. Each page
gets its data from the same ``*_for`` functions as the JSON API, so the two cannot disagree.
"""

from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from jinja2 import Environment, FileSystemLoader

from claudechestra_monitoring.context import Context, get_context
from claudechestra_monitoring.health import module_problems
from claudechestra_monitoring.routes_health import current_run_for, health_for, modules_for
from claudechestra_monitoring.routes_runs import events_for, run_log_for, runs_for
from claudechestra_monitoring.routes_tasks import pending_for, task_detail_for
from claudechestra_monitoring.runs import PROBLEM_KINDS

REFRESH_S = 15
RECENT = 10
"""How many errors and runs the dashboard shows."""

router = APIRouter()
Ctx = Annotated[Context, Depends(get_context)]


def humanize_seconds(seconds: float | None) -> str:
    if seconds is None:
        return "—"
    s = int(seconds)
    if s < 60:
        return f"{s} s"
    minutes = s // 60
    if minutes < 60:
        return f"{minutes} min"
    hours, rest = divmod(minutes, 60)
    return f"{hours} h" + (f" {rest} min" if rest else "")


_env = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=True,
)
_env.filters["ago"] = humanize_seconds
templates = Jinja2Templates(env=_env)


def _render(request: Request, name: str, status_code: int = 200, **context: Any) -> HTMLResponse:
    return templates.TemplateResponse(request, name, context, status_code=status_code)


def _error(request: Request, e: HTTPException) -> HTMLResponse:
    return _render(request, "error.html", e.status_code, status=e.status_code, detail=e.detail)


@router.get("/", response_class=HTMLResponse)
def dashboard(request: Request, ctx: Ctx) -> HTMLResponse:
    current = current_run_for(ctx)
    title = None
    if current is not None:
        try:
            title = task_detail_for(ctx, current.task_id).title
        except HTTPException:
            title = None
    return _render(
        request,
        "dashboard.html",
        refresh=REFRESH_S,
        health=health_for(ctx),
        current=current,
        current_title=title,
        pending=pending_for(ctx),
        errors=events_for(ctx, kinds=PROBLEM_KINDS, limit=RECENT).events,
        runs=runs_for(ctx, RECENT).runs,
        modules=[
            m.model_copy(update={"problems": problems})
            for m in modules_for(ctx).modules
            if (problems := module_problems(m))
        ],
    )


@router.get("/ui/tasks/{task_id:path}", response_class=HTMLResponse)
def task_page(request: Request, ctx: Ctx, task_id: str) -> HTMLResponse:
    try:
        task = task_detail_for(ctx, task_id)
    except HTTPException as e:
        return _error(request, e)
    return _render(request, "task.html", task=task)


@router.get("/ui/runs/{run_id:path}/log", response_class=HTMLResponse)
def run_log_page(request: Request, ctx: Ctx, run_id: str) -> HTMLResponse:
    try:
        text = run_log_for(ctx, run_id)
    except HTTPException as e:
        return _error(request, e)
    return _render(request, "run_log.html", run_id=run_id, text=text)

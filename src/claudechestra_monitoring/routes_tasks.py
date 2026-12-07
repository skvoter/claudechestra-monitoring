"""``/tasks``, ``/tasks/pending`` and ``/tasks/{task_id}``: the vault's task notes, read-only.

Notes are read only through core's ``MarkdownTaskReader``. The task id in the URL is untrusted and
goes to the reader unchanged: core's ``checked_note_path`` refuses anything outside
``Agent/Inbox``, ``Agent/Tasks`` and ``Agent/Archive``. Monitoring never builds a note path.
"""

from datetime import datetime
from typing import Annotated

from claudechestra.models import TaskEntry, TaskFolder, TaskStatus
from claudechestra.vault.note import NoteFormatError
from claudechestra.vault.store import MarkdownTaskReader, TaskIdError
from fastapi import APIRouter, Depends, HTTPException, Query

from claudechestra_monitoring.api_models import ApiModel
from claudechestra_monitoring.context import Context, get_context
from claudechestra_monitoring.state import read_events
from claudechestra_monitoring.tasks import pending as group_pending

router = APIRouter()
Ctx = Annotated[Context, Depends(get_context)]


class TaskSummary(ApiModel):
    id: str
    title: str
    status: TaskStatus
    folder: TaskFolder
    created: datetime
    updated: datetime
    """When the note file last changed."""
    run_id: str | None


class SkippedOut(ApiModel):
    path: str
    reason: str


class TaskList(ApiModel):
    tasks: list[TaskSummary]
    skipped: list[SkippedOut]
    """Notes that could not be parsed; they are left as they are."""


class PendingOut(ApiModel):
    task: TaskSummary
    reason: str


class PendingTasks(ApiModel):
    waiting_for_agent: list[PendingOut]
    waiting_for_owner: list[PendingOut]


class TaskDetail(TaskSummary):
    body: str
    skill_hint: str | None
    inputs: list[str]
    plan_sha: str | None
    owner_comment: str | None
    plan: str | None
    """``## Plan`` as markdown, as written."""
    result: str | None
    """``## Result`` as markdown, as written."""
    log_url: str | None


def _aware(ts: datetime) -> datetime:
    """Note times are written without an offset and mean the Mac's local time."""
    return ts if ts.tzinfo is not None else ts.astimezone()


def _summary(entry: TaskEntry) -> TaskSummary:
    t = entry.task
    return TaskSummary(
        id=t.id,
        title=t.title,
        status=t.status,
        folder=entry.folder,
        created=_aware(t.created),
        updated=entry.updated,
        run_id=t.run_id,
    )


def _reader(ctx: Context) -> MarkdownTaskReader:
    return MarkdownTaskReader(ctx.settings.core.vault)


def task_list_for(
    ctx: Context, statuses: list[TaskStatus] | None = None, limit: int | None = None
) -> TaskList:
    reader = _reader(ctx)
    entries = reader.list_tasks(statuses or None)
    return TaskList(
        tasks=[_summary(e) for e in entries[:limit]],
        skipped=[SkippedOut(path=s.path, reason=s.reason) for s in reader.skipped],
    )


def pending_for(ctx: Context) -> PendingTasks:
    entries = _reader(ctx).list_tasks()
    groups = group_pending(entries, read_events(ctx.settings.core.state_dir).events)
    return PendingTasks(
        waiting_for_agent=[
            PendingOut(task=_summary(i.entry), reason=i.reason) for i in groups.waiting_for_agent
        ],
        waiting_for_owner=[
            PendingOut(task=_summary(i.entry), reason=i.reason) for i in groups.waiting_for_owner
        ],
    )


def task_detail_for(ctx: Context, task_id: str) -> TaskDetail:
    """One task; raises ``HTTPException`` 400 (bad id), 404 (missing) or 422 (unreadable)."""
    reader = _reader(ctx)
    try:
        entry = reader.read(task_id)
        plan = reader.read_section(task_id, "Plan")
        result = reader.read_section(task_id, "Result")
    except TaskIdError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=f"no such task: {task_id}") from e
    except (NoteFormatError, UnicodeDecodeError) as e:
        raise HTTPException(status_code=422, detail=f"unreadable note: {e}") from e
    t = entry.task
    return TaskDetail(
        **_summary(entry).model_dump(),
        body=t.body,
        skill_hint=t.skill_hint,
        inputs=t.inputs,
        plan_sha=t.plan_sha,
        owner_comment=t.owner_comment,
        plan=plan,
        result=result,
        log_url=None if t.run_id is None else f"/runs/{t.run_id}/log",
    )


@router.get("/tasks")
def list_tasks(
    ctx: Ctx,
    status: Annotated[list[TaskStatus] | None, Query()] = None,
    limit: Annotated[int | None, Query(ge=1)] = None,
) -> TaskList:
    return task_list_for(ctx, status, limit)


@router.get("/tasks/pending")
def pending_tasks(ctx: Ctx) -> PendingTasks:
    return pending_for(ctx)


@router.get("/tasks/{task_id:path}")
def task_detail(ctx: Ctx, task_id: str) -> TaskDetail:
    return task_detail_for(ctx, task_id)

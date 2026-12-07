# Plan 004 — Task endpoints: `/tasks`, `/tasks/pending`, `/tasks/{task_id}`

## Summary

Three read-only endpoints over the vault's task notes, through core's `MarkdownTaskReader` only. Monitoring never builds a note path itself. "Pending" groups tasks by who has to act next, including **held** notes (core 025).

## Depends on 003

This task plugs into the layout agreed in plan 003 (`create_app`, `Context`/`get_context`, `ApiModel`, the `tests/api.py` helpers). The branch is cut from `develop`, and 003's branch is merged into it once 003's code is in, so 004 is built on the real skeleton. The PR is opened after 003 merges and contains only 004's changes.

## Checked against core `v0.1.0`

- `MarkdownTaskReader(vault)` has:
  - `list_tasks(statuses=None, *, folders=…)`, newest `updated` first, ties by id;
  - `read(task_id) -> TaskEntry`, which raises `TaskIdError`, `FileNotFoundError` or `NoteFormatError`;
  - `read_section(task_id, "Plan" | "Result")`;
  - `skipped -> list[SkippedNote(path, reason)]`.
- `TaskEntry(task, folder, updated)` and `Task(id, title, body, status, created, skill_hint, inputs, run_id, plan_sha, owner_comment)`.
- Core has **no note writer** for whole notes (only `set_fields` and `replace_section` on existing text). Test fixtures write notes as a template string in core's format, as core's own `tests/vault/notes.py` does, and every fixture note is checked by parsing it back through `MarkdownTaskReader`.

## Steps

1. **`tasks.py` (pure), tests first** (`tests/test_tasks.py`):
   - `pending(entries, events) -> Pending(waiting_for_agent, waiting_for_owner)`. Items are `PendingItem(entry, reason)`.
   - `waiting_for_agent`:
     - a `new` note → "agent will plan it next cycle";
     - an `approved` note that is not held → "agent will run it next cycle".
   - `waiting_for_owner`:
     - a `planned` note → "approve or reject the plan";
     - any held note → "uncommitted changes: commit them on the Mac".
   - **Held:** the note's most recent event with its `task_id` is `task_held`.
   - Cases:
     - every status;
     - a held `approved` note goes to the owner;
     - `task_held` followed by `run_started` is no longer held;
     - `running`, `done`, `failed` and `rejected` are never pending;
     - the order of each group follows the input entries (newest first).
2. **Route module `routes_tasks.py`** with its response models (on `ApiModel`):
   - `TaskSummary(id, title, status, folder, created, updated, run_id)`;
   - `TaskList(tasks, skipped: list[{path, reason}])`;
   - `PendingTasks`;
   - `TaskDetail(summary fields + body, skill_hint, inputs, plan_sha, owner_comment, plan, result, log_url)`.

   Routes:
   - `GET /tasks?status=&limit=`: `status` repeats, and an unknown status → 422 (FastAPI enum validation); `limit` ≥ 1.
   - `GET /tasks/pending`: events from `read_events(state_dir)` for held detection.
   - `GET /tasks/{task_id:path}`: `TaskIdError` → 400; `FileNotFoundError` → 404; `NoteFormatError` → 422 with the reason. `log_url = "/runs/{run_id}/log"` when `run_id` is set.
   - Route order: `/tasks/pending` is declared before `/tasks/{task_id:path}`.
3. **API tests first** (`tests/test_api_tasks.py`; a temp vault fixture with notes in every status and folder, plus a broken note):
   - `/tasks`: all tasks; one status filter; two status filters; `limit`; newest first; the broken note is in `skipped`.
   - `/tasks/pending`: end to end with real files and an event file holding a `task_held`.
   - `/tasks/Agent/Tasks/x.md`: the fields, `plan` and `result` markdown, `log_url`.
   - An archived task works.
   - Bad ids → 400: `Agent/Tasks/../../etc/passwd`, `Agent/Tasks/sub/x.md`, `KB/x.md`.
   - Missing → 404.
   - **Read-only:** the vault tree (paths, bytes, mtimes) is unchanged after calling every endpoint.
4. **Wire** `routes_tasks.router` into `create_app` (one line).
5. **Spec** (`claudechestra-develop`, committed directly): `monitoring.md` covers the pending groups with reasons, held tasks, `skipped` in `/tasks`, `folder` in summaries, and the status codes for task ids.
6. **Finish:** `make check`, 100% coverage of `tasks.py` and `routes_tasks.py`, then a PR into `develop`.

## Risks and [Guess]es

- [Guess] The pending reasons' wording, as above.
- [Guess] An unparseable note requested directly → 422 with the parser's reason; the task file didn't cover this case.
- [Guess] Held detection looks at the whole event history `read_events` returns (30 days). A note held longer than that without any other event would stop showing as held. That's acceptable for v1, and the note still shows by its status.
- The `{task_id:path}` id is passed to core's reader unchanged; core's `checked_note_path` is the only guard, and core tests it.

## Open questions for the reviewer

None.

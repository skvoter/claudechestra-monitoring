# 004 — Task endpoints: `/tasks`, `/tasks/pending`, `/tasks/{task_id}`

## Context

Spec: `../claudechestra-develop/specs/monitoring.md` (API v1). The vault is read only through core's `MarkdownTaskReader` (core task 023), which lists and reads notes in `Agent/Inbox/`, `Agent/Tasks/` and `Agent/Archive/` without being able to write. Task ids are vault-relative note paths (`Agent/Tasks/x.md`).

| Endpoint | Returns |
|---|---|
| `GET /tasks?status=&limit=` | Tasks with id, title, status, folder, created, updated, run_id. `status` may repeat (`?status=planned&status=approved`) |
| `GET /tasks/pending` | Tasks needing action, grouped: `waiting_for_agent`, `waiting_for_owner` |
| `GET /tasks/{task_id:path}` | One task: frontmatter fields, request body, `## Plan` and `## Result` as markdown, link to its run log |

Builds on 002 (settings) and 003 (app factory, response-model conventions).

## Reasoning

**Pending groups** [Guess; spec update in this PR]:
- `waiting_for_agent`: `new` notes (Inbox or Tasks) and `approved` notes that are not held.
- `waiting_for_owner`: `planned` notes (approve or reject), and **held** notes. Core task 025 holds a note with uncommitted owner edits and emits `task_held` once. A note counts as held when its most recent event (from `read_events`) is `task_held`. The owner has to commit it, so it waits on them, with reason `"uncommitted changes"`.
- `running` is not pending; `/runs/current` covers it.

Each item says why it is listed (`reason`), so the dashboard can show "approve or reject" vs "commit your edit" vs "agent will plan it next cycle".

**The task id is in the URL path** (`{task_id:path}`) and comes from the client, so it is untrusted. Pass it straight to `MarkdownTaskReader.read`, which refuses anything outside the three folders (core 023 tests that). Map `TaskIdError` → 400 and `FileNotFoundError` → 404. Never build file paths in monitoring.

**Run log link**: if the task has a `run_id`, include `log_url: "/runs/{run_id}/log"` (served by task 005). Don't read the log here.

**Unreadable notes** from the reader's `skipped` are reported in a `skipped` field of `/tasks`, not silently dropped.

## Implementation

### Files

```
src/claudechestra_monitoring/tasks.py        # pure: pending grouping from entries + events
src/claudechestra_monitoring/api_models.py   # TaskSummary, TaskDetail, PendingTasks
src/claudechestra_monitoring/app.py          # routes
tests/test_tasks.py
tests/test_api_tasks.py
tests/conftest.py                            # vault fixture: notes in each status and folder
```

Write the fixture notes in the core note format (see `../claudechestra-develop/specs/task-lifecycle.md`), or better build them with a core helper if 023 exposes one. Don't hand-roll a second note writer if core has one.

### Tests to write first

- `tasks.py` grouping (pure): a set of entries in every status plus events, including a held `approved` note and a note whose `task_held` was followed by a `run_started` (no longer held) → the expected groups and reasons.
- `/tasks`: all tasks; one status filter; two status filters; `limit`; sorted newest `updated` first; a broken note shows in `skipped`.
- `/tasks/pending`: the groups above, end to end with real files.
- `/tasks/Agent/Tasks/x.md`: fields, plan and result markdown, `log_url`; an archived task works; `Agent/Tasks/../../etc/passwd` → 400; a missing note → 404.
- Read-only: the vault's file tree, contents and mtimes are unchanged after calling every endpoint (snapshot test).

## Acceptance criteria

- All three endpoints work against a temp vault; untrusted ids are refused through core's reader.
- `make check` passes; `tasks.py` coverage 100%.
- `monitoring.md` updated in the same PR: pending groups, held tasks, `skipped`.
- PR into `develop`.

## Out of scope

- Writing anything, including approving (spec: read-only, approval stays in the vault).
- Search or pagination beyond `limit`.

## Open questions

None.

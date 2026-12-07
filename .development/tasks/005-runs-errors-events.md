# 005 — Runs, errors and events: `/runs`, `/runs/{run_id}/log`, `/errors`, `/events`

## Context

Spec: `../claudechestra-develop/specs/monitoring.md` (API v1). Data: the core event log (`read_events`, task 002) and run logs in the vault at `Agent/Logs/<run_id>.md` (core audit log, `../claudechestra-develop/specs/safety.md` Audit).

| Endpoint | Returns |
|---|---|
| `GET /runs?limit=` | Recent runs: run id, task id, status (`running`/`done`/`failed`), started, finished, duration |
| `GET /runs/{run_id}/log` | The run log note as markdown (`text/markdown`) |
| `GET /errors?since=` | Problem events, newest first |
| `GET /events?since=&kind=&limit=` | Raw event history, newest first; `kind` may repeat |

## Reasoning

**Runs come from events.** Pair `run_started` with the `run_done`/`run_failed` for the same `run_id`. A run with a start and no end is `running` if it matches `status.json`'s `current_run`. Otherwise it is `interrupted` (the daemon died mid-run; core fails such a task on restart, and that `run_failed` closes it). Pure function, table-tested.

**Outputs are not in events**, and parsing them out of `## Result` markdown would be a second parser of core's format. For v1, `/runs` has no outputs; `/tasks/{id}` shows `## Result`, which lists them. [Guess] Update the spec: "outputs" moves to the task detail.

**Problem kinds** for `/errors`: `run_failed`, `planner_error`, `plan_hash_mismatch`, `invalid_transition`, `sync_conflict`, `sync_error`, `module_disabled`, `task_held` (a problem by owner decision, 2026-12-07; core task 025). Core's `LogNotifier` has the same list as a private `_PROBLEMS` set. Use it from core if it is public by `v0.1.0`; otherwise define it once here, and the spec lists it as the shared definition. Note in the PR that it should move to core `models.py` later.

**Run log path is built from an untrusted `run_id`**. Validate against the core run-id format (`YYYYMMDD-HHMM-xxxx`; use core's `claudechestra.ids` pattern if it exports one, otherwise a strict regex here). Then read `vault / "Agent/Logs" / f"{run_id}.md"`, `resolve()` it and check that it is still inside `Agent/Logs/`. Invalid id → 400, missing → 404. Never serve anything else from the vault.

**`since`** accepts ISO 8601 with offset; a naive time is a 400 (no guessing time zones).

## Implementation

### Files

```
src/claudechestra_monitoring/runs.py         # pure: runs from events + current_run
src/claudechestra_monitoring/api_models.py   # RunSummary, EventOut
src/claudechestra_monitoring/app.py          # routes
tests/test_runs.py
tests/test_api_runs_events.py
```

### Tests to write first

- `runs.py`: done run, failed run, running run (matches `current_run`), interrupted run (start without end and no `current_run`), duration math; newest first; `limit`.
- `/runs/{run_id}/log`: serves the note as `text/markdown`; `../x`, `20261206-1015-a3f9/../../x`, `x.md` and an empty id → 400; a well-formed but missing id → 404.
- `/errors`: only problem kinds, newest first, `since` filter; a naive `since` → 400.
- `/events`: `kind` filter with two kinds, `since`, `limit`; skipped lines reported.

## Acceptance criteria

- All four endpoints work against hand-written state and vault files.
- Path handling for run logs is covered by named tests.
- `make check` passes; `runs.py` coverage 100%.
- `monitoring.md` updated in the same PR (runs from events, outputs in task detail, the problem-kind list).
- PR into `develop`.

## Out of scope

- Rendering run-log markdown to HTML (the dashboard, 006, shows it as preformatted text).
- `/metrics` (later).

## Open questions

None.

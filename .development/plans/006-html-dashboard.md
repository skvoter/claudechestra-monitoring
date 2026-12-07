# Plan 006 — HTML dashboard

## Summary

Server-rendered HTML for the owner at `http://127.0.0.1:8765/`. Three pages:
- `/`: health, the current run, what's waiting for the owner and for the agent, recent errors and runs, module problems;
- `/ui/tasks/{task_id}`;
- `/ui/runs/{run_id}/log`.

The design:
- **Templates:** Jinja2 with autoescape on, no JavaScript, refresh with `<meta http-equiv="refresh" content="15">`, one inline `<style>` block (system font, light and dark), nothing external.
- **Same data as the API:** the pages use the same functions as the JSON routes, so the two can never disagree.

## Same data as the API: small refactors first

The JSON routes compute their data inline today. To share code rather than copy it, I'll move what each route computes into plain functions next to it, and have both the JSON route and the UI route call them:
- `routes_health`: `health_for(ctx) -> Health`, `current_run_for(ctx) -> CurrentRunOut | None`, `modules_for(ctx) -> ModulesOut`;
- `routes_tasks`: `task_list_for(ctx, statuses, limit) -> TaskList`, `pending_for(ctx) -> PendingTasks`, `task_detail_for(ctx, task_id) -> TaskDetail`. The last one raises the same `HTTPException`s (400/404/422).
- `routes_runs`: `runs_for(ctx, limit) -> RunList`, `events_for(ctx, since, kinds, limit) -> EventList`, `run_log_for(ctx, run_id) -> str`, which raises 400/404.

These are pure moves. The existing API tests must stay green without edits, which proves the behaviour didn't change.

## Steps

1. **Dependency:** `uv add jinja2`.
2. **Refactor** as above. Run `make check` with the existing tests unchanged.
3. **Tests first** (`tests/test_ui.py`, using the fixtures from the 003–005 tests: state files, a temp vault, a fake clock):
   - `/` with a full fixture: each section shows its items (current run "step 2 of 3" with a `<progress>`; the planned and held tasks with their reasons; new and approved tasks; the last 10 errors; the last 10 runs; modules with problems).
   - The banners: `OK`, `DEGRADED`, `DOWN` (text, not only colour) for the matching state files.
   - Empty states: no status file shows the `DOWN` banner and "no run"; no tasks, no errors.
   - **Escaping** (named tests): a task titled `<script>alert(1)</script>` and an error message `"><img src=x onerror=alert(1)>` come out escaped on `/`, on the task page and in a run log containing `<script>`. The raw strings must not appear; the escaped forms must.
   - **Same numbers as the API:** for one fixture, `/` shows the same health level, current step and counts of waiting tasks (owner and agent) as `/health`, `/runs/current` and `/tasks/pending`.
   - **No external URLs:** no `http://` or `https://` in any rendered page.
   - **Auto-refresh:** the 15 s meta tag is on `/`. Task and log pages don't refresh; they're for reading.
   - **Errors:**
     - a bad task id gives a 400 HTML page;
     - a missing task gives a 404 page;
     - a bad run id gives 400 and a missing log 404, all as HTML pages, never tracebacks.
   - **Links:** task links go to `/ui/tasks/...` and run-log links to `/ui/runs/.../log`, with the id URL-encoded (`urlencode` filter / `quote`).
   - The existing GET-only guard (003) already walks all routes, so it covers `/ui/...` automatically. One test asserts that it sees `/` and `/ui/tasks/{task_id:path}`.
4. **Implementation:**
   - `ui.py`: a router with `GET /`, `/ui/tasks/{task_id:path}` and `/ui/runs/{run_id:path}/log`, plus `Jinja2Templates(directory=<package>/templates)` with autoescape. An HTML `HTTPException` handler would apply to the whole app, so the UI routes catch `HTTPException` themselves and render an `error.html` page with the status code.
   - Templates: `base.html`, `dashboard.html`, `task.html`, `run_log.html`, `error.html` in `src/claudechestra_monitoring/templates/`.
   - Ages and durations go through a small `humanize_seconds` filter ("12 s", "3 min", "2 h 5 min"), unit-tested.
5. **Wheel check:** extend `tests/test_packaging.py` (integration): the wheel contains `claudechestra_monitoring/templates/dashboard.html`. Hatchling includes non-Python files inside the package dir; the test proves it.
6. **Wire** `ui.router` into `create_app`.
7. **Spec** (`claudechestra-develop`, committed directly): the dashboard paragraph in `monitoring.md` lists the three pages, the 15 s refresh, autoescape, no JS or external assets, and HTML error pages. `decisions.md` #11 is already answered; nothing to change there.
8. **Finish:** `make check`, `make test-integration`, 100% coverage of `ui.py`, then a PR into `develop`.

## Files touched

- `pyproject.toml`, `uv.lock`
- `routes_health.py`, `routes_tasks.py`, `routes_runs.py`: the refactors
- `app.py`: one line
- new: `ui.py`, `templates/*.html`
- `tests/test_ui.py`, `tests/test_packaging.py`

## Risks and [Guess]es

- [Guess] 15 s refresh (from the task). The dashboard shows "last 10" errors and runs.
- [Guess] A held task is shown with the same reason text as the API ("uncommitted changes: commit them on the Mac").
- 007 adds `server.py` and changes the CLI in parallel. The only shared file might be `README.md`, which 007 owns; 006 doesn't touch it.

## Open questions for the reviewer

None.

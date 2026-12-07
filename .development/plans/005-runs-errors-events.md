# Plan 005 — Runs, errors and events: `/runs`, `/runs/{run_id}/log`, `/errors`, `/events`

## Summary

Runs are rebuilt from the event log, problems are filtered from it, and the raw events are served. Run logs are read from `Agent/Logs/<run_id>.md`, behind a strict run-id check plus a resolve-and-contain check.

## Depends on 003

Same as 004: it plugs into plan 003's layout. 003's branch is merged in once its code exists, and the PR is opened after 003 merges.

## Checked against core `v0.1.0`

- No run-id pattern is exported (`ids.new_run_id` formats `%Y%m%d-%H%M-<4 hex>`). Monitoring defines `RUN_ID = re.compile(r"\d{8}-\d{4}-[0-9a-f]{4}")` with `fullmatch`.
- The problem-kind set is private in core (`notify._PROBLEMS`). Monitoring defines `PROBLEM_KINDS` once, with the same 8 kinds. A test asserts it equals core's private set, so drift fails CI here; the PR notes it should move into core's `models.py`.
- `Event(ts, kind, task_id, run_id, message)`; `run_started` / `run_done` / `run_failed` carry `run_id`.

## Steps

1. **`runs.py` (pure), tests first** (`tests/test_runs.py`):
   - `runs(events, current_run, *, limit=None) -> list[Run]`, where `Run(run_id, task_id, status: running|done|failed|interrupted, started_at, finished_at, duration_s)`.
   - The status comes from pairing `run_started` with the `run_done`/`run_failed` for the same `run_id`:
     - a start without an end, matching `current_run.run_id` → `running` (`duration_s` = None);
     - otherwise → `interrupted`.
   - An end without a start (its start fell outside the 30-day window) is still listed: `started_at` None, duration None.
   - Newest first by start time (or end time when there is no start); then `limit`.
2. **Route module `routes_runs.py`** with its response models (`RunOut`, `EventOut(ts, kind, task_id, run_id, message)`, `EventList(events, skipped_lines)`):
   - `GET /runs?limit=`: events from `read_events`; `current_run` from `read_status` (none if unavailable).
   - `GET /runs/{run_id}/log`:
     - an id that doesn't fully match `RUN_ID` → 400;
     - otherwise the path is `vault/Agent/Logs/<id>.md`; it is `resolve()`d and must be inside `(vault/Agent/Logs).resolve()` (a symlink pointing out → 400);
     - a missing file → 404;
     - the response is `text/markdown; charset=utf-8`.
   - `GET /errors?since=`: problem kinds only, newest first. `since` must be timezone-aware; a naive one → 400.
   - `GET /events?since=&kind=&limit=`: `kind` repeats; an unknown kind → 422; `skipped_lines` is reported.
   - `since` parsing is shared: `parse_since(str | None) -> datetime | None`, raising `HTTPException(400)` for a naive or invalid value.
3. **API tests first** (`tests/test_api_runs_events.py`; state dir and vault in `tmp_path`, fake clock):
   - `/runs`: done, failed, running and interrupted runs.
   - Run log: served as `text/markdown`.
   - Bad run ids → 400, named: `../x`, `20261206-1015-a3f9/../../x` (URL-encoded where needed), `x.md`, an uppercase hex suffix.
   - A symlinked log pointing outside `Agent/Logs/` → 400; a well-formed missing id → 404.
   - `/errors`: problem kinds only, newest first; the `since` filter; a naive `since` → 400.
   - `/events`: two `kind` filters, `since`, `limit`, `skipped_lines`.
   - **Read-only:** the state dir and vault are unchanged.
4. **Wire** `routes_runs.router` into `create_app`.
5. **Spec** (`claudechestra-develop`, committed directly): `monitoring.md` gets:
   - runs rebuilt from events, with the `interrupted` status;
   - outputs move to the task detail (`/runs` has none);
   - the problem-kind list as the shared definition;
   - the run-log id rules.
6. **Finish:** `make check`, 100% coverage of `runs.py` and `routes_runs.py`, then a PR into `develop`.

## Risks and [Guess]es

- [Guess] `/runs` has no outputs (v1); they're shown under the task's `## Result`.
- [Guess] An empty run id can't reach the route (`/runs//log` doesn't match), so "empty → 400" is tested as `/runs/%20/log` → 400.
- [Guess] The test that `PROBLEM_KINDS` equals core's private `_PROBLEMS` imports a private name on purpose, to catch drift until core exports it.

## Open questions for the reviewer

None.

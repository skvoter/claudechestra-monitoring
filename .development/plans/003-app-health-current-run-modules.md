# Plan 003 — API app, `/health`, `/runs/current`, `/modules`

## Summary

The first HTTP endpoints, on FastAPI:
- `/health`: `ok` / `degraded` / `down`, with reasons;
- `/runs/current`;
- `/modules`.

The logic is pure (`health.assess`, table-tested); routes only read files and serialise. This task also lays down the **app skeleton that 004 and 005 plug into** (see "Shared layout"), so the three can be built side by side.

## Shared layout (agreed for 003/004/005)

- `app.py`: `create_app(settings, *, clock=_now, pid_alive=_pid_alive) -> FastAPI`.
  - It stores a `Context(settings, clock, pid_alive)` on `app.state` and includes one `APIRouter` per area: `routes_health.router` (003), `routes_tasks.router` (004), `routes_runs.router` (005).
  - Each later task adds one `include_router` line.
- `context.py`: the frozen `Context` dataclass and `get_context(request) -> Context`, a FastAPI dependency. Each route module takes `ctx: Annotated[Context, Depends(get_context)]`.
- `api_models.py`: shared response conventions. An `ApiModel` base (frozen, `extra="forbid"`; datetimes serialise as ISO 8601 with offset, pydantic's default for aware datetimes) and 003's models.
  - 004 and 005 define their response models in their own route modules, on `ApiModel`, so no two branches append to the same file.
- `tests/api.py`: test helpers `make_settings(tmp_path, **monitoring)`, `FakeClock`, and `client(settings, clock, pid_alive) -> TestClient`.

## Steps

1. **Dependencies:** `uv add fastapi uvicorn`; `uv add --dev httpx` (`TestClient`).
2. **`health.py` (pure), tests first** (`tests/test_health.py`, a table):
   - `Health(level: Literal["ok","degraded","down"], reasons: list[str], heartbeat_age_s, last_poll_age_s, last_sync, paused)`.
   - `assess(status: DaemonStatus | StatusUnavailable | None, now, *, poll_interval_s, run_timeout_s, pid_alive) -> Health`.
   - `down` when:
     - there is no status ("daemon has not written status.json");
     - the status is unavailable (its reason);
     - `stopped_at` is set ("stopped");
     - the heartbeat is older than 3× the interval ("no heartbeat for Ns");
     - the pid is not alive ("process <pid> is not running").
   - `degraded` when:
     - the last pull failed;
     - the daemon is paused;
     - the loop is stuck (no current run and `last_poll_at` older than 3× the interval, or never polled since a start more than 3× the interval ago);
     - a run is overdue (older than `run_timeout_s` + one interval);
     - any module has problems.
   - The worst level wins and all reasons are kept.
   - Boundaries: exactly 3× the interval is still fresh; "older" means strictly older.
   - The pid is not checked once `stopped_at` is set: a stopped daemon's pid may be reused.
3. **`pid_alive(pid)`**, the default: `os.kill(pid, 0)`. `ProcessLookupError` → False; `PermissionError` → True. Tested against `os.getpid()` (alive) and the pid of a finished child (dead).
4. **App skeleton and routes, tests first** (`tests/test_api_health.py`, `TestClient`, a `tmp_path` state dir written via the 002 fixtures, a fake clock, a `pid_alive` lambda):
   - `/health`: no file → `down`; fresh → `ok`; stale → `down`; `stopped_at` → `down`; a failed pull → `degraded`; paused → `degraded`.
   - `/runs/current`: `null` when idle; at step 2 of 3, started 10 min ago → `task_id`, `run_id`, `step`, `steps`, `elapsed_s` 600, `timeout_s`. An unavailable status → `null`.
   - `/modules`: the list from `status.json` with problems; an empty list when the status is missing.
   - The **GET-only guard**: every route in `app.routes` (including FastAPI's docs routes) has methods ⊆ {GET, HEAD}.
   - **No config values**: the JSON of every endpoint never contains the vault path or the `state_dir` path.
5. **Spec** (`claudechestra-develop`, committed directly): `specs/monitoring.md`.
   - The health rules and the pid check in the `/health` row, or a short "Health" subsection.
   - Fix "Running": `state_dir` is core's top-level key, not a `[monitoring]` key.
6. **Finish:** `make check`, 100% coverage of `health.py` (and of the new modules), then a PR into `develop`.

## Files touched

`pyproject.toml`, `uv.lock`; new: `src/claudechestra_monitoring/{health,context,api_models,app,routes_health}.py`, `tests/{api,test_health,test_api_health}.py`.

## Risks and [Guess]es

- [Guess] The health rules above (thresholds 3× the interval; the overdue run allows one extra interval), as in the task.
- [Guess] `/runs/current` returns `null` (not an error) when `status.json` is missing or unavailable; `/health` explains why.
- [Guess] FastAPI's OpenAPI and docs routes (`/docs`, `/openapi.json`) stay on. They're GET-only and local, and useful while building 004–006.
- The pid check assumes monitoring and the daemon run on the same machine, which is true by design (both are launchd agents on the Mac).

## Open questions for the reviewer

None.

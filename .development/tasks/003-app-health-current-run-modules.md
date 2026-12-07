# 003 — API app, `/health`, `/runs/current`, `/modules`

## Context

The first HTTP endpoints. Spec: `../claudechestra-develop/specs/monitoring.md` (API v1, Safety). Builds on task 002 (settings, `read_status`, `read_events`). Stack [Guess, in decisions.md]: FastAPI + uvicorn.

Endpoints in this task:

| Endpoint | Returns |
|---|---|
| `GET /health` | `ok` / `degraded` / `down`, reasons, heartbeat age, last poll age, last sync result, `paused` |
| `GET /runs/current` | The running task, current step of n, elapsed time vs `run_timeout_s`; `null` when idle |
| `GET /modules` | Modules from `status.json`: id, version, state, problems |

## Reasoning

**Logic is pure; the web layer is thin.** `health.py` has `assess(status, now, poll_interval_s, run_timeout_s, pid_alive) -> Health`, a pure function with no I/O, tested as a table. Route handlers only read files, call it and serialise. The HTML dashboard (task 006) calls the same functions, so the two views cannot disagree.

**Health rules** [Guess; listed in the spec update]. Each rule adds a reason; the worst level wins:
- `down`: no `status.json`; `StatusUnavailable`; `stopped_at` is set (clean stop); `heartbeat_at` older than 3× `poll_interval_s`; or the pid is not alive.
- `degraded`: the last pull failed; `paused` (kill switch on); no current run and `last_poll_at` older than 3× `poll_interval_s` (heartbeat alive but the loop is stuck); a current run older than `run_timeout_s` plus one poll interval; any module with problems.
- `ok` otherwise.

The pid check (`os.kill(pid, 0)`, same machine) turns `down` around right away after a crash, without waiting 3 intervals. It goes behind a `pid_alive: Callable[[int], bool]` parameter, so tests pass a lambda. Not having permission to signal the pid (`PermissionError`) counts as alive.

**Time is injected**: `create_app(settings, *, clock=..., pid_alive=...)`. Tests use a fake clock. The process clock is never patched (spec: "inject the clock, do not mock time globally").

**Response models** are pydantic models in `api_models.py`; FastAPI generates the OpenAPI schema from them. Times are ISO 8601 with offset.

**Read-only by construction**: register GET routes only. A test asserts that every route in `app.routes` is `GET` (or `HEAD`), so a future write endpoint fails CI.

## Implementation

### Files

```
pyproject.toml / uv.lock                     # fastapi, uvicorn; dev: httpx (TestClient)
src/claudechestra_monitoring/health.py       # Health, assess()
src/claudechestra_monitoring/api_models.py   # response models
src/claudechestra_monitoring/app.py          # create_app(settings, clock, pid_alive) and routes
tests/test_health.py
tests/test_api_health.py
```

### Tests to write first

`tests/test_health.py`, a table of cases for `assess`: each `down` and `degraded` rule alone; two rules at once give the worst level with both reasons; healthy → `ok`; boundaries exactly at 3× interval.

`tests/test_api_health.py`, with FastAPI's `TestClient` over a `tmp_path` state dir and a fake clock:
- `/health` for: no status file (`down`), fresh heartbeat (`ok`), stale heartbeat (`down`), `stopped_at` (`down`), failed pull (`degraded`), paused (`degraded`).
- `/runs/current`: `null` when idle; with a run at step 2 of 3 started 10 min ago → step, steps, elapsed seconds, timeout seconds, task id, run id.
- `/modules`: lists modules with problems.
- Every route is GET-only (the guard test above).
- No response contains config values other than the documented ones: grep the JSON for the vault path and the `state_dir` path.

## Acceptance criteria

- The three endpoints work against hand-written state files; the health rules are covered case by case.
- `make check` passes; `health.py` coverage 100%.
- `../claudechestra-develop/specs/monitoring.md` updated in the same PR: health rules, pid check.
- PR into `develop`.

## Out of scope

- Task endpoints (004), runs/errors/events (005), HTML (006), the `serve` command (007).

## Open questions

None.

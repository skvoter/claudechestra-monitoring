# Changelog

## 0.1.2 — 2026-12-10

Install from the git tag `v0.1.2`. Requires `claudechestra-core` `>=0.1.2,<0.2` (core's `main`).

### Dependencies

- `claudechestra-core` is now tracked from its `main` branch (latest release, currently 0.1.2) instead of a tag, locked to an exact commit in `uv.lock`. A test checks that the installed core is a release within `>=0.1.2,<0.2`. `make upgrade-core` moves to the latest core release.
- With core 0.1.2, task notes in day folders (`Agent/Tasks/YYYY-MM-DD/…`, `Agent/Archive/YYYY-MM-DD/…`) are listed and shown.

## 0.1.1 — 2026-12-08

Install from the git tag `v0.1.1`. Requires `claudechestra-core` `v0.1.1`.

### Fix

- A module that is only "not listed in `enabled_modules`" no longer makes `/health` degraded or shows under "Modules with problems" on the dashboard. Core 0.1.1 always reports its built-in `notes` module, which most owners don't enable. `/modules` still lists it with its reason, and a module disabled for a real reason (e.g. a missing system tool) still degrades health.

### Dependencies

- `claudechestra-core` `v0.1.1`.

## 0.1.0 — 2026-12-08

The first release. Not on PyPI; install from the git tag `v0.1.0`. Requires `claudechestra-core` `v0.1.0`.

### Status API

- A read-only HTTP API on `127.0.0.1` only, built from core's `status.json`, its daily event logs and the vault's task notes (read through core's `MarkdownTaskReader`). It never writes anything.
- `/health`: `ok` / `degraded` / `down`, with reasons.
  - **Down:** no status, a clean stop, no heartbeat for 3 poll intervals, or the daemon's process is gone.
  - **Degraded:** failed pull, paused, stuck loop, a run past its timeout, or a module with problems.
- `/runs/current`, `/runs` and `/runs/{run_id}/log`: the run in progress (step i of n, elapsed vs timeout), recent runs with their outcome, and run logs from `Agent/Logs/`.
- `/tasks`, `/tasks/pending` and `/tasks/{task_id}`: task notes.
  - Pending tasks are grouped by who acts next, each with a reason.
  - The owner is next for a planned note, a note held for uncommitted edits, or a new note whose planning failed.
- `/errors`, `/events` and `/modules`: problem events, the event log, and the modules the daemon loaded.

### Dashboard

- An HTML dashboard at `/`, with task and run-log pages. It has no JavaScript, refreshes every 15 s, and escapes everything that comes from notes, logs and events.

### Operations

- `claudechestra-monitoring serve`: runs the server in-process. It refuses a non-loopback host, logs to `~/Library/Logs/claudechestra/monitoring.log`, and exits 0 on SIGTERM or Ctrl-C.
- A launchd user agent in `deploy/`, separate from the core daemon's, so a crashed or stopped daemon shows as down.

### Acceptance

- Phase 1b acceptance test, `tests/integration/test_phase1b.py`: the real core daemon runs on a temp git vault, with the API reporting what it does.
- A live check under launchd, recorded in `docs/live-check.md`.

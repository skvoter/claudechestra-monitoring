# 008 — Phase 1b acceptance: monitoring against a running daemon

## Context

Roadmap Phase 1b (`../claudechestra-develop/specs/roadmap.md`) is done when, with the daemon running against a test vault, the API reports:
1. a run in progress (`/runs/current`),
2. a task waiting for the owner (`/tasks/pending` → `waiting_for_owner`),
3. a failed run (`/errors`),
4. `/health` flipping to `down` when the daemon stops.

The owner decided (2026-12-07) that this proof lives **in the monitoring repo**, not in `claudechestra-testing` (which still starts in Phase 2). Depends on 001–007 and core `v0.1.0`.

Two parts: an automated integration test, and a one-time live check on the owner's Mac with launchd. The live check is also the first real run of the core daemon (it has never run outside tests), so it doubles as the Phase 1 smoke test.

## Reasoning

**Automated test: drive the real core daemon in-process.** Core's composition root takes its machine dependencies through `RunDeps` (core `daemon.py`: `entry_points`, `secrets`, `clock`, `planner`, `which`, `log_file`). The test therefore needs no Keychain, no API key and no installed module:
- a tiny test module package inside `tests/` (one write skill that copies an input file, one that fails, one that blocks on a `threading.Event` so a run can be observed mid-step), passed as hand-built `importlib.metadata.EntryPoint` objects;
- a fake `Planner` that returns a fixed plan per task title;
- a temp vault: a bare remote plus a "mac" clone for the daemon and a "phone" clone for the owner's commits (copy the shape of core's `tests/gitrepo.py`; it is not packaged, so copy it).

This couples the test to core's `build_daemon`/`RunDeps`, which are not a declared public API. That is acceptable for an acceptance test. Note it in the PR; if they change in a later core version, this test is the place that tells us.

**Down within 3 poll intervals**: core's `poll_interval_s` is at least 30 s, so the test does not wait in real time. It checks both paths: a clean stop sets `stopped_at` → `down` immediately; and for a crash, the app's injected clock is moved past 3× the interval with `pid_alive` returning false → `down`. The live check covers the real-time behaviour.

**The daemon runs in a thread** (`Daemon.run_forever(stop)`), the API through `TestClient` with the same settings. No sleeps for synchronisation: wait on files or events with a bounded poll helper.

## Implementation

### Files

```
tests/integration/__init__.py
tests/integration/test_phase1b.py      # marked integration (needs git)
tests/integration/gitvault.py          # bare remote + clones (shape of core tests/gitrepo.py)
tests/integration/demo_module/         # claudechestra.toml + skills (ok, fail, blocking)
docs/live-check.md                     # the live check runbook
```

### Automated scenario (`make test-integration`)

1. Phone commits three tasks to `Agent/Inbox/`: "block", "fail", "plan only". Push.
2. Daemon cycle: all three planned. **Check**: `/tasks/pending` lists them under `waiting_for_owner`; `/health` is `ok`.
3. Phone approves "fail" and pushes; cycle → `/errors` has a `run_failed` for it; `/runs` shows it `failed`.
4. Phone approves "block"; the daemon cycle runs in a thread and blocks inside the step. **Check**: `/runs/current` shows that task, step 1 of 1; `/health` still `ok` (heartbeat moving). Release the event; `/runs/current` → `null`.
5. "plan only" is still in `waiting_for_owner` throughout.
6. Set `stop`; after `run_forever` returns, `/health` is `down` with the reason "stopped".
7. Separately: a status file with an old heartbeat and a dead pid → `down` via the clock and `pid_alive` seams.

### Live check (`docs/live-check.md`, done once by the owner and the agent together)

1. The test vault **`skvoter/claudechestra-vault-test`** (private, created 2026-12-07 with the real vault's `Agent/` layout; cloned at `~/code/claudechestra/claudechestra-vault-test/`), **never** the real `claudechestra-vault`. `~/.config/claudechestra/config.toml` points at that clone and has a `[monitoring]` section. For the phone steps, clone the test vault on the iPhone (Obsidian Git or Working Copy) next to the real one.
2. `claudechestra doctor` passes (API key in the Keychain).
3. Load both launchd agents (core `deploy/README.md`, monitoring `deploy/README.md`).
4. Open `http://127.0.0.1:8765/`: `OK`. Write a task from the iPhone, push, watch it go to "waiting for you". Without a real module the planner reports "no enabled skills", which must show under errors. That is expected until Phase 2 and still proves the path end to end.
5. `launchctl bootout` the core agent: the dashboard shows `DOWN` within 3 poll intervals. Bootstrap it again: back to `OK`.
6. Record the result (date, what was seen, anything surprising) at the end of `docs/live-check.md` and in the PR.

## Acceptance criteria

- `make test-integration` passes the scenario above; `make check` passes.
- The live check is done and recorded.
- `../claudechestra-develop/specs/roadmap.md` Phase 1b marked done (with links to the test and the live-check record); `specs/README.md` repo map updated.
- PR into `develop`. Then release monitoring `0.1.0` (`develop` → `main`, tag `v0.1.0`), same steps as core task 026.

## Out of scope

- Real modules (Phase 2), `claudechestra-testing` (Phase 2).
- Alerts.

## Open questions

None. The owner decided (2026-12-07) that the live check uses the private test repo `skvoter/claudechestra-vault-test`.

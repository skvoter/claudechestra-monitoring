# Plan 008 — Phase 1b acceptance: monitoring against a running daemon

## Summary

Prove the roadmap's Phase 1b "done when" with the real core daemon (core `v0.1.0`) writing to a temp git vault and state dir, and this repo's API reading them:
- a run in progress (`/runs/current`);
- a task waiting for the owner (`/tasks/pending`);
- a failed run (`/errors`);
- `/health` going `down` when the daemon stops.

There are two parts:
- an automated integration test (`make test-integration`);
- a one-time live check on the owner's Mac with launchd and `claudechestra-vault-test`, with its runbook and record in `docs/live-check.md`.

Then come the spec updates, the PR, and after merge the monitoring `0.1.0` release.

## Corrections to the task (found while reading core v0.1.0)

1. **No `threading.Event` for the blocking skill.** Core's `LocalRunner` runs each skill in a spawned child process, so an event in the test process can't reach it. The blocking skill uses the same file handshake as core's `tests/fake_module_ops` `Wait` skill:
   - it writes `started` to its output dir;
   - it then polls, up to 30 s, for a `release` file there.

   The test waits for `started`, makes its checks, then creates `release`.
2. **Two skills, not three.** The scenario never needs the "copies an input file" skill:
   - "block" runs `demo.wait`, which ends `done` once released, so `/runs` also shows a `done` run;
   - "fail" runs `demo.fail`, which raises.

   I'm dropping the copy skill (KISS). If you want it anyway, it's a third step on "block".
3. **The daemon is driven cycle by cycle, not by `run_forever`, for steps 1–5.** `poll_interval_s` is at least 30, and `run_forever` sleeps that long between cycles. Steps 1–5 call `daemon.startup()` once, then `daemon.run_cycle()` directly; the cycle with the blocking run goes in a thread. Step 6 then runs `run_forever(stop)` in a thread: it does one cycle, and setting `stop` ends it at once, writing `stopped_at`. So the real loop, heartbeat thread and clean stop are still exercised.

## Steps

1. **Test helpers (copied, since core's `tests/` isn't packaged).**
   - `tests/integration/gitvault.py`: `git()`, `Vaults(remote, mac, phone)`, `phone_push`, `phone_read`, and a `make_vaults(tmp_path, monkeypatch)` fixture body. Shape of core's `tests/gitrepo.py` and the `vaults` fixture, including the git-config isolation (`GIT_CONFIG_GLOBAL=/dev/null`, …) and a seed with `Agent/Tasks/.gitkeep`.
   - `needs_git` skip marker.
2. **Demo module, `tests/integration/demo_module/`.**
   - `__init__.py` holds `module = ModuleRef(package="tests.integration.demo_module")`.
   - `claudechestra.toml` declares id `demo`, `core = ">=0.1,<0.2"` and the skills `wait` (write) and `fail` (write).
   - `skills.py`: `Wait` as above; `Fail`, whose `run` raises `RuntimeError("demo failure")`.
   - It is passed to `RunDeps.entry_points` as a hand-built `EntryPoint(name="demo", value="tests.integration.demo_module:module", group=ENTRY_POINT_GROUP)`.
3. **Fake planner** (in the test file): `TitlePlanner.plan(task, skills, run_id)` returns a one-step plan by title.
   - "block" → `demo.wait` with output `<output_root>/<run_id>/started`;
   - "fail" → `demo.fail`;
   - "plan only" → `demo.wait` (never approved).
4. **Scenario test, `tests/integration/test_phase1b.py`** (`@pytest.mark.integration` + `needs_git`). Setup:
   - config written to `tmp_path` with `vault` = the mac clone, `state_dir`, `output_root`, `allowed_inputs` and `enabled_modules = ["demo"]`;
   - `build_daemon(load_config(...), RunDeps(..., secrets=<in-memory store>, planner=TitlePlanner, which=lambda _: None, log_file=tmp_path/…))`;
   - the API is `TestClient(create_app(load_settings(same config)))` with the **real** clock and the **real** `pid_alive` (the daemon is this process, so it is alive).

   Steps, each with its checks:
   1. Phone pushes three notes to `Agent/Inbox/`; `startup()`; one cycle. **Check**: `/tasks/pending` → all three under `waiting_for_owner` (reason "approve or reject the plan"); `/health` → `ok`.
   2. Phone approves "fail" (`status: approved`, read back from the phone after the agent's push); one cycle. **Check**:
      - `/errors` has a `run_failed` event for that task;
      - `/runs` shows its run `failed`;
      - `/health` is still `ok` (a failed run doesn't degrade health).
   3. Phone approves "block"; `run_cycle()` in a thread; wait (bounded poll, 15 s) for `<output_root>/<run_id>/started`. **Check**:
      - `/runs/current` → that task, `step == 1`, `steps == 1`;
      - `/health` → `ok`.

      Then create `release` and join the thread. **Check**:
      - `/runs/current` → `null`;
      - `/runs` shows the "block" run `done`.
   4. Throughout: "plan only" stays in `waiting_for_owner` (checked after each step).
   5. `run_forever(stop)` in a thread; wait until `status.json`'s `last_poll_at` moves, then set `stop` and join. **Check**: `/health` → `down`, with reasons containing `"stopped"`.
5. **Crash path, separate test.**
   - Build the daemon and run one cycle, so `status.json` is real core output.
   - Give the app a `FakeClock` set to `heartbeat_at + 3 × poll_interval + 1 s` and `pid_alive = lambda pid: False`.
   - **Check**: `/health` → `down`, with both reasons: the process isn't running and there's no heartbeat.
6. **Runbook, `docs/live-check.md`:** the steps from the task, filled in.
   - **Install:** `make install` in both checkouts. Core is checked out at `v0.1.0`; monitoring at the branch under test.
   - **Config:** `~/.config/claudechestra/config.toml` pointing at `~/code/claudechestra/claudechestra-vault-test`, with `[monitoring]`.
   - **Before loading the agents:** `claudechestra doctor`, then `claudechestra run --once`.
   - **Agents:** bootstrap both launchd agents.
   - **iPhone:** push a task; the dashboard shows it waiting for the owner, and "no enabled skills" under errors.
   - **Stop and restart:** `bootout` the core agent → `DOWN` within 3 × poll interval; bootstrap it → `OK`.
   - **Cleanup** (optional bootout of both).
   - It ends with a "Record" section.
7. **The live check itself** (needs you; see "Live check split" below). Record it in `docs/live-check.md` and the PR.
8. **Specs** (`claudechestra-develop`, committed directly on `main`):
   - `roadmap.md`: Phase 1b marked done, with links to `tests/integration/test_phase1b.py` and `docs/live-check.md`.
   - `README.md`: repo map updated (monitoring is done; release `v0.1.0` once tagged).
   - `monitoring.md`: one line on where acceptance lives, if it isn't already there.
9. `make check` + `make test-integration` + coverage; PR into `develop`.
10. **After you approve the merge:** release `0.1.0` the way core 026 did:
    - on `develop`, set the version to `0.1.0` + `CHANGELOG.md`;
    - open a PR `develop` → `main`; tag `v0.1.0` on `main`; create the GitHub release;
    - bump `develop` to `0.2.0.dev0`.

## Files touched

New:
- `tests/integration/__init__.py`
- `tests/integration/gitvault.py`
- `tests/integration/test_phase1b.py`
- `tests/integration/demo_module/__init__.py`, `claudechestra.toml`, `skills.py`
- `docs/live-check.md`

Changed:
- `README.md`: a link to `docs/live-check.md`, under Development.
- In the release step only: `pyproject.toml` (version) and `CHANGELOG.md` (new).

No `src/` changes are expected. If the scenario finds a monitoring bug, I'll stop, write a failing unit test for it, and update this plan.

## Tests first

This task *is* tests. The "see it fail" step is a sanity run before the scenario is complete: the first check runs against an app whose state dir is empty, so `/health` → `down` ("has not written status.json") and the assertion fails. That shows the wiring reads the daemon's real files. After that every check should pass on the first real run, since 001–007 are done. Any that doesn't is a real bug and gets a unit test.

Fakes:
- the in-memory secret store and `TitlePlanner` are small classes in the test file (no `unittest.mock`);
- `FakeClock` comes from `tests/api.py`.

The tests use real git, the real core daemon, the real runner child processes and the real FastAPI app.

## Spec updates

`roadmap.md` (Phase 1b done), `README.md` (repo map), and `monitoring.md` if needed (step 8).

## Risks and [Guess]es

- **[Guess] Internal coupling.** The test uses core's `build_daemon`, `RunDeps` and `Daemon`, which aren't a declared public API (the task accepts this). It's noted in the test module's docstring and in the PR.
- **Spawned children re-import `tests.integration.demo_module`.** `multiprocessing` spawn passes `sys.path` to the child, so this works as it does in core's e2e. If it doesn't, I stop and revise.
- **Timing.** The heartbeat thread only beats every `poll_interval_s` (30 s), and `/health` uses the real clock, so the heartbeat age stays well under 90 s for the length of the test (a few seconds). Every wait is a bounded poll on a file or status field, never a bare sleep.
- **Run time.** Each run spawns a Python child (about 0.5–1 s). I expect the scenario to take under 10 s.

## Live check split

I'm running on your Mac, so I can do most of the live check myself. Every step below that touches your machine outside the repos, I'll ask about first, one at a time.

Owner:
- put the Anthropic API key in the Keychain (`claudechestra doctor` says how);
- the iPhone step: clone `claudechestra-vault-test` in Obsidian Git or Working Copy, write a task and push.

Agent:
- write `~/.config/claudechestra/config.toml`;
- run `doctor` and `run --once`;
- install and bootstrap both launchd agents;
- watch the dashboard (`curl` + `/health`);
- `bootout` and bootstrap the core agent, timing the `DOWN`;
- write the record.

If you'd rather skip the iPhone, I can push the task from a second clone of the test vault on the Mac instead. That proves the same path except Obsidian Git on the phone.

No Anthropic API call is made. Confirmed in core v0.1.0 (`planner/claude.py:91`): with no enabled skills the planner raises "no enabled skills: enable a module to plan tasks" before any API call. The daemon still needs the key in the Keychain to start (`make_claude_planner`), but no request is sent.

## Open questions for the reviewer

1. Is it OK to drop the third ("copy input file") skill (correction 2)?
2. iPhone push or Mac-side second clone for the live check's task?
3. After the live check, should both launchd agents stay installed (pointing at the test vault), or should I boot them out? I'd boot them out until Phase 2 points the config at the real vault.

## Review decisions (2026-12-08)

1. Dropping the copy-input skill: approved.
2. Live check task: pushed from a second clone of `claudechestra-vault-test` on the Mac (not the iPhone).
3. Both launchd agents are booted out after the live check.

The owner has put the Anthropic API key in the Keychain.

## Revision 1 (2026-12-08): a bug found by the live check — needs approval

**Seen.** A task pushed to the test vault was picked up. Core's planner failed with "no enabled skills", as expected, and `/errors` showed the `planner_error`. But `/tasks/pending` listed the task under `waiting_for_agent` with the reason "agent will plan it next cycle", and the dashboard did the same.

**Why it's wrong.** Core v0.1.0 (`orchestrator._plan`/`_planning_failed`) writes the error into the note's `## Plan` and remembers the note's fingerprint. It does not plan the task again (a paid call) until the note changes, so the agent will *not* plan it next cycle. The owner has to edit the note (or enable a module and edit it). The task said the live task should go to "waiting for you"; that was right.

**Fix** (monitoring, `tasks.py`, pure):
- A `new` task goes under `waiting_for_owner` with the reason **"planning failed: edit the note to retry"** when both of these hold:
  - its most recent event is `planner_error`;
  - the note hasn't changed since that event (`entry.updated <= event.ts`). Core writes the error into the note *before* it records the event, so the agent's own write never counts as a change. An owner edit, pulled later, is newer and puts the task back under "agent will plan it next cycle".
- `held_ids` generalises to a "latest event per task" map, shared by both rules.
- A daemon restart clears core's in-memory fingerprint, so core re-plans once. That shows up as a newer `task_picked_up` event, so the rule follows it without special handling.

**Tests first** (`tests/test_tasks.py`, unit, pure):
1. `new` + latest event `planner_error`, note not changed since → owner, with the new reason.
2. The same, but the note changed after the event → agent, "will plan it next cycle".
3. `planner_error` followed by a later `task_picked_up` → agent.
4. An existing held-task test still passes (the shared map).

The acceptance test adds a "planning fails" task: the fake planner raises for the title "Unplannable". `/tasks/pending` must list it under `waiting_for_owner` with that reason, and `/errors` must have its `planner_error`.

**Spec:** in `specs/monitoring.md` the pending rule gains the case "`new` after a failed planning, until the note changes".

**Live check:** after the fix, restart the monitoring agent and confirm the live task moves to "waiting for you". Then finish the record.

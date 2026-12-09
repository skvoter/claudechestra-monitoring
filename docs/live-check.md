# Live check: monitoring against the real daemon under launchd

The Phase 1b acceptance has two parts. The automated part is `tests/integration/test_phase1b.py` (`make test-integration`): the real core daemon on a temp git vault, the API read through a test client. This runbook is the other part: both launchd agents on the owner's Mac, a real GitHub vault, real time. It also covers what the automated test can't: Keychain, launchd start, stop and restart, HTTPS pull and push, and heartbeat ageing in real time.

Run it against the throwaway private vault **`skvoter/claudechestra-vault-test`**, never the real vault.

## Steps

1. **Checkouts.**
   - Core at the release under test, in its own worktree: `git worktree add --detach ../.worktrees/core-v0.1.2 v0.1.2`, then `make install`. Monitoring itself installs core from its own `uv.lock` (core's `main`), which should be the same release.
   - Monitoring at the branch under test: `make install`.
2. **Config.** Write `~/.config/claudechestra/config.toml`:

   ```toml
   # The TEST vault only, never the real one.
   vault = "~/code/claudechestra/claudechestra-vault-test"

   [monitoring]
   host = "127.0.0.1"
   port = 8765
   ```
3. **Doctor and one cycle.**
   - From the core checkout: `.venv/bin/claudechestra doctor` must report 0 failures. The API key must be in the Keychain.
   - `.venv/bin/claudechestra run --once`: the log must show `pull=ok … push=ok`.
4. **Agents.** Install and bootstrap both launchd agents, as in core's and this repo's `deploy/README.md`: `sed` the plist template, `plutil -lint`, then `launchctl bootstrap gui/$(id -u) …`.
5. **Dashboard.** Open `http://127.0.0.1:8765/`; it must show `OK`.
6. **A task.** Push a note to `Agent/Inbox/` from a second clone of the test vault (the phone or a Mac clone), using the template in `Agent/Templates/task.md`.

   With no module installed, core's planner fails with "no enabled skills" *before* any API call. On the dashboard:
   - the `planner_error` shows under errors;
   - the task shows under "Waiting for you", with "planning failed: edit the note to retry".

   This is expected until Phase 2, and it still proves the path end to end.
7. **Retry.** Edit the note's body from the second clone and push. Within one poll interval, core retries once (a new `planner_error`), and the task returns to "Waiting for you".
8. **Stop and start.**
   - `launchctl bootout gui/$(id -u)/com.claudechestra.core`: the dashboard must show `DOWN` ("stopped") within 3 poll intervals.
   - Bootstrap it again: back to `OK`.
9. **Crash** (optional).
   - `kill -9` the daemon's pid (from `launchctl print gui/$(id -u)/com.claudechestra.core`): `DOWN`, with "process … is not running".
   - launchd restarts it (`ThrottleInterval` 60 s): back to `OK`.
10. **Clean up.** Boot out both agents and delete their plists from `~/Library/LaunchAgents`. Otherwise they load again at the next login, still pointing at the test vault and a worktree that may be gone.

Note: if you `bootstrap` right after a `bootout`, launchd can fail with "Bootstrap failed: 5: Input/output error", because the bootout finishes asynchronously. Wait a second and run it again.

## Record

### 2026-12-08: core v0.1.0, monitoring branch `008-phase1b-acceptance`

Done by the agent on the owner's Mac. The owner put the API key in the Keychain. The task was pushed from a second clone of the test vault on the Mac, not the iPhone (owner's choice). Poll interval: 45 s (the default).

| Step | Seen |
|---|---|
| 3. doctor | 0 failures, 2 warnings, both expected: `~/AgentOutput` doesn't exist, and no modules are installed |
| 3. `run --once` | `pull=ok … push=ok`. 23 s from start to the end of the cycle (not profiled); the launchd cycles that followed took 2–3 s |
| 4–5. agents | Both bootstrapped. `/health` was `ok` within 30 s, before the daemon's first cycle, because `status.json` starts with a fresh heartbeat |
| 6. task | Picked up within one poll interval, and `planner_error` "no enabled skills: enable a module to plan tasks" showed under `/errors`. No API call was made. **Found a bug**, see below |
| 6, after the fix | The task is under `waiting_for_owner` with "planning failed: edit the note to retry", on the dashboard too |
| 7. retry | The owner's edit was pulled at 02:07:01.143; core retried (`task_picked_up` .310, `planner_error` .315); the task went back under "Waiting for you" |
| 8. bootout | `DOWN` ("stopped") within 1 s. The core log shows "received SIGTERM … daemon stopped", and `stopped_at` was set |
| 8. bootstrap | `OK` again 4 s later |
| 9. `kill -9` | `DOWN` ("process 13466 is not running") within 1 s. launchd restarted the daemon (runs = 2), and `OK` came back 55 s after the kill |
| 10. clean up | Both agents booted out and their plists removed |

**Bug found and fixed in this task.** After a planning failure, core writes the error into the note and won't plan it again until the note changes. Monitoring listed such a task under "waiting for agent: agent will plan it next cycle", which was wrong. Now a `new` note whose latest event is `planner_error`, and which hasn't changed since, waits for the owner. Tests: `tests/test_tasks.py`, plus the "Unplannable" task in the acceptance test.

**Other observations, not monitoring bugs:**
- **A daemon restart re-plans a task whose planning failed.** Core remembers the failure in memory only. With a real module, each restart costs one planning call per failed task. Worth a core task if restarts become frequent.
- **The first start was slow.** About 35 s passed from `bootstrap` to "daemon started" in the log. Not profiled; the Keychain lookup and first imports are the likely suspects. Monitoring reported `ok` during that time, as designed: the heartbeat was fresh and no cycle was overdue yet.

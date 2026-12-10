# Plan 012: Track core's latest release (`main`) instead of a tag

## Summary

Switch monitoring's core dependency from `@v0.1.1` to `@main`. Core's `main` only receives releases, and `uv.lock` keeps the exact commit, so builds stay reproducible. Upgrading becomes `make upgrade-core` with no edits to `pyproject.toml`. A test replaces the exact-version pin. It asserts that core is a release (not `.devN`) inside `SUPPORTED_CORE = ">=0.1.2,<0.2"`. A second test proves monitoring lists and reads day-folder task notes, the reason for moving to 0.1.2. Docs and specs are updated.

**Risk from the task, settled.** In a scratch experiment I ran on 2026-12-09, a local git repo stood in for core and was used as an `@main` dependency. After a new commit on `main`:
- a plain `uv lock` and `uv sync` kept the locked commit;
- only `uv lock --upgrade-package <pkg>` moved it.

So CI and `make install` (`uv sync`) stay on the locked core without `--locked`. Nothing changes there.

## Steps

1. **Tests first** (core 0.1.1 is still locked):
   - In `tests/test_core_dependency.py`, replace `test_core_is_v0_1_1` with `SUPPORTED_CORE` and `test_core_is_a_supported_release`.
   - In `tests/test_api_tasks.py`, add `test_day_folder_tasks_are_listed_and_read`.
   - Run `uv add --dev packaging`, then run both tests. Each should fail for the reason below.
2. **Switch the dependency:**
   - In `pyproject.toml`, set core to `@main` and update the `allow-direct-references` comment.
   - Run `uv lock --upgrade-package claudechestra-core`, then `make install`.
   - Check `uv.lock`: core `0.1.2`, `rev=main`, and the commit that `v0.1.2` points to (`git rev-parse v0.1.2^{commit}` in core).
   - Run both tests again. They pass.
3. **Makefile:**
   - Add `upgrade-core: ## Move to core's latest release (then run make check)`, which runs `uv lock --upgrade-package claudechestra-core && uv sync`.
   - Add it to `.PHONY`.
4. **Docs:**
   - `README.md`:
     - Change the status-line dependency sentence.
     - Add an "Upgrading core" paragraph: `make upgrade-core`, `make check`, commit `uv.lock`.
     - Add `upgrade-core` to the Makefile table if the README has one.
   - `docs/live-check.md`: the core worktree example uses `v0.1.2`. Add one sentence: monitoring installs core from its own lock.
   - `CHANGELOG.md`: add `## Unreleased` → **Dependencies**: core is now tracked from `main` (currently 0.1.2), the range is checked by a test, `make upgrade-core` is new, and day-folder task notes are listed.
5. **Run checks:** `make check` and `make test-integration`. The `test_phase1b.py` test runs the real core 0.1.2 daemon. Then run coverage for the changed tests (no source modules change).
6. **Live check** on the test vault (`~/.config/claudechestra/config.toml`):
   - Start the core daemon from core's `main` checkout at `v0.1.2`, in its own worktree, with the test config.
   - Start `claudechestra-monitoring serve` from this worktree with plain `uv run`, without `--with-editable`.
   - Drop a plain note in the test vault's `Agent/Inbox/`, commit and push it, and let the daemon pick it up.
   - Check:
     - `/tasks` lists it under `Agent/Tasks/<today>/NNNN-…md`;
     - `/tasks/{id}` opens it;
     - the dashboard shows it;
     - `/health` is `ok`.
   - Stop both processes. Note that the task will be planned with the real planner, which costs one API call. The note is a harmless request, "write a note titled 012 live check".
7. **Specs** (`claudechestra-develop`, branch `monitoring-012-track-core-main` from `main`):
   - `specs/decisions.md`: the tag pin is superseded (wording as in the task).
   - `specs/monitoring.md`: the dependency sentence.
   - `specs/README.md`: the monitoring row.
8. Open a PR into `develop`, plus the spec PR.

## Files touched

- `pyproject.toml`, `uv.lock`: core `@main` at the 0.1.2 commit, and `packaging` as a dev dependency.
- `Makefile`: the `upgrade-core` target.
- `tests/test_core_dependency.py`: `SUPPORTED_CORE`, and `test_core_is_a_supported_release` in place of `test_core_is_v0_1_1`.
- `tests/test_api_tasks.py`: one new test with its own small vault.
- `README.md`, `docs/live-check.md`, `CHANGELOG.md`.
- Specs: `decisions.md`, `monitoring.md`, `README.md` in `claudechestra-develop`.
- No `src/` changes.

## Tests first

1. `test_core_is_a_supported_release`:
   - `v = Version(claudechestra.__version__)`.
   - Assert `not v.is_prerelease` (which also covers `.devN`), and `v in SpecifierSet(SUPPORTED_CORE)`.
   - Expected failure on the current lock: `0.1.1` is not in `>=0.1.2,<0.2`.
2. `test_day_folder_tasks_are_listed_and_read`:
   - Setup, in its own `tmp_path` vault (the shared `NOTES` fixture stays as it is, so the other tests' expectations don't move):
     - `Agent/Tasks/2026-12-09/0007-20261209-1210-backup-photos.md` with status `planned`;
     - `Agent/Archive/2026-12-08/0006-20261208-0900-old-task.md` with status `done`.
   - Assert that `/tasks` ids are exactly those two paths.
   - Assert that `/tasks/{id}` returns 200 for each, with the right `folder` (`tasks` and `archive`).
   - Assert that `/tasks/pending` `waiting_for_owner` holds the planned one, with "approve or reject the plan".
   - Expected failure on core 0.1.1: the notes aren't listed, and the detail call returns 404/400.
3. Existing guard: `test_task_detail` refuses `Agent/Tasks/sub/x.md`. Core 0.1.2 still refuses non-date subfolders (core 033), so this must stay green after the switch. If it doesn't, stop and report; don't change it.

## Spec updates

- `decisions.md`, `monitoring.md`, `README.md`, as in step 7.

## Risks and [Guess]es

- **Moving `main`.** Core's `main` will move with future releases. That only matters at `make upgrade-core`, where the range test guards it.
- **Live check cost.** One real planner call, plus one namer (Haiku) call for the slug. The test vault gets one new task note and an agent commit, which is fine for a throwaway vault.
- **Pre-release rule.** `SUPPORTED_CORE` lower bound 0.1.2 [Guess]. It is the first release with day folders. Earlier cores would make the day-folder test fail anyway.

## Open questions

- None.

## Revision 1 (2026-12-09): the Phase 1b acceptance test needs day-folder ids

**Found in step 5.** `make test-integration` fails in `tests/integration/test_phase1b.py::test_monitoring_follows_a_running_daemon`.
- The test runs the real core daemon (`build_daemon`), and its task ids are module constants: `BLOCK, FAIL, PLAN_ONLY, UNPLANNABLE = (f"Agent/Tasks/{name}.md" ...)`.
- Core 0.1.2 files picked-up notes as `Agent/Tasks/<pickup day>/<NNNN>-<created>-<slug>.md`, for example `Agent/Tasks/2026-12-09/0001-20261208-0900-block.md`.
- So `/tasks/pending` returns the new ids and the assertion fails.
- Monitoring itself behaves correctly. Only the test's expectations are out of date.
- The plan missed it because I didn't check which tests hard-code task paths that the daemon creates.

**Change.** This is the only file added to the plan: `tests/integration/test_phase1b.py`. No `src/` changes.
1. Pass a fake `TitleNamer` through the existing `RunDeps(namer=...)` seam.
   - It implements core's `TaskNamer.suggest_slug(title, body)` and returns the slug for the title (`Block` → `block`, `Plan only` → `plan-only`).
   - Naming is then deterministic and offline. Today it falls back from the Claude namer, which has no key here, and logs a warning per task.
2. Replace the constant ids with ids looked up after the first cycle.
   - Read `/tasks` once and map title to id.
   - Assert that each id has the day-folder shape: `^Agent/Tasks/\d{4}-\d{2}-\d{2}/\d{4}-20261208-0900-<slug>\.md$`. The day is the real pickup date, so it isn't hard-coded and the test can't flake at midnight.
   - The rest of the test uses those ids exactly as it used the constants.
3. The daemon's real clock stays as it is. A fixed clock would age the heartbeat against monitoring's real clock and break `/health`.

The acceptance test now also proves day folders end to end, through the real daemon and the API.

Verify as in step 5: `make check`, `make test-integration`, then continue with steps 6–8 unchanged.

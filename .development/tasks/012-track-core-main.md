# 012: Track core's latest release (`main`) instead of a tag

## Context

Monitoring depends on core through a git URL pinned to one tag. This was the owner's decision on 2026-12-07 (task 002; `specs/decisions.md`, `specs/monitoring.md`).

```toml
"claudechestra-core @ git+https://github.com/skvoter/claudechestra-core@v0.1.1",
```

Every core release, even a patch, therefore needs a monitoring task (010 was one) that does four things:
- edits `pyproject.toml`;
- relocks;
- updates `tests/test_core_dependency.py::test_core_is_v0_1_1`, which asserts the exact version;
- updates the README.

A git URL can't express a version range, so the pin can't simply be loosened.

Core 0.1.2 is released (tag `v0.1.2`, 2026-12-09, core task 037). It files task notes in day folders: `Agent/Tasks/YYYY-MM-DD/NNNN-YYYYMMDD-HHMM-<slug>.md` (core task 033).
- Monitoring on core 0.1.1 **can't list them**: its `MarkdownTaskReader` only knows the flat layout.
- During live checks, monitoring was run with `uv run --with-editable ../claudechestra-core` to work around this.
- Monitoring's own code needs no change. The `/tasks/{task_id:path}` route already accepts ids with an extra folder level, and core 033 checked this.
- No monitoring test has a day-folder task yet.

On 2026-12-09 the owner chose to **track core's `main` branch** instead of a tag (option 1 of three):
- Option 1, track `main`: chosen.
- Option 2, publish core to a package index: later, when external modules exist.
- Option 3, one repo with uv workspaces: rejected.

Core's `main` only ever receives release merges (workflow rules in `claudechestra-develop/CLAUDE.md`). So `main` always means "the latest core release".

## Reasoning

- **Depend on `@main`; `uv.lock` holds the exact commit.**
  - Builds stay reproducible. `make install` (`uv sync`) installs the locked commit, and so does CI.
  - Moving to a newer core is one command, `uv lock --upgrade-package claudechestra-core`, plus `make check`. `pyproject.toml` and the tests don't change.
- **The range is checked by a test, not by the resolver.** uv can't enforce a range on a git dependency. Instead, `tests/test_core_dependency.py` asserts that the installed core is inside the range monitoring supports.
  - The range is `>=0.1.2,<0.2`. 0.1.2 is the first release with day folders, and `<0.2` because a 0.x minor bump may break monitoring.
  - A test also asserts the version is a release, not a `.devN` pre-release. That catches a lock pointed at `develop` by mistake.
  - The range lives in one place: a constant in that test module.
  - When core 0.2.0 lands on `main`, upgrading the lock fails this test. Monitoring is then reviewed for 0.2 and the range widened in a task. The test does exactly the job that used to need a tag edit.
- **A `make upgrade-core` target** wraps the upgrade command and `uv sync`. Repos may add their own targets on top of the common ones (`claudechestra-develop/CLAUDE.md`, Makefile interface).
- **Rejected: keep tags, but script the bump.** That still means a commit to `pyproject.toml` for every release, which is the churn the owner wants gone.
- **Rejected: a runtime check at `serve` start.** Installs go through `uv.lock`, so the installed core is always the tested one. A runtime check would only guard installs that ignore the lock.

## Implementation

On a branch `012-track-core-main` from `develop`.

Tests first, in `tests/test_core_dependency.py`:

1. Replace `test_core_is_v0_1_1` with:
   - `SUPPORTED_CORE = ">=0.1.2,<0.2"`, a module constant;
   - `test_core_is_a_supported_release`: `Version(claudechestra.__version__)` is not a pre-release or dev release, and `SpecifierSet(SUPPORTED_CORE).contains(...)` holds.

   Use `packaging`, the same library core's module loader uses for manifest ranges. Add it as an explicit **dev** dependency (`uv add --dev packaging`) rather than relying on it arriving through core.

   Run the test against the current lock (core 0.1.1). It must fail with "0.1.1 not in >=0.1.2,<0.2".
2. Add `test_lists_and_reads_a_day_folder_task` to the reader or API tests, using the existing temp-vault helpers:
   - Write `Agent/Tasks/2026-12-09/0007-20261209-1210-backup-photos.md`.
   - Assert that `/tasks` lists it with id `Agent/Tasks/2026-12-09/0007-20261209-1210-backup-photos.md`.
   - Assert that `/tasks/{that id}` returns it, and that `/tasks/pending` includes it when its status waits for the owner.
   - Do the same for an archived note in `Agent/Archive/2026-12-09/`.
   - It must fail on core 0.1.1, because the note isn't listed.

Then:

3. In `pyproject.toml`, change `@v0.1.1` to `@main`. Fix the `allow-direct-references` comment to say "core is a git dependency on its `main` branch (latest release), locked in uv.lock". Run `uv lock --upgrade-package claudechestra-core`, then `make install`.
   - `uv.lock` must show core `version = "0.1.2"` at the commit tagged `v0.1.2`.
   - Tests 1 and 2 pass.
4. Makefile: add `upgrade-core`, which runs `uv lock --upgrade-package claudechestra-core && uv sync`, with `## Move to core's latest release (then run make check)`. It goes in `make help` and in the `.PHONY` line.
5. Docs:
   - `README.md`:
     - Replace "Depends on `claudechestra-core` `v0.1.1`" with "Depends on the latest `claudechestra-core` release (its `main` branch), locked to an exact commit in `uv.lock`. Supported: core `>=0.1.2,<0.2`."
     - Add a short "Upgrading core" paragraph: `make upgrade-core`, then `make check`, then commit `uv.lock`.
   - `docs/live-check.md`: the core worktree example uses the latest tag (`v0.1.2`). Add a note that monitoring itself installs core from its lock. Past records stay unchanged.
   - `CHANGELOG.md`: add an `## Unreleased` section with a **Dependencies** entry: core is now tracked from `main` (0.1.2), and day-folder task notes are listed.
6. Run `make check` and `make test-integration`. `test_phase1b.py` runs the real core 0.1.2 daemon.
7. Live check, on the test vault only (`~/.config/claudechestra/config.toml`):
   - Run the core daemon and `claudechestra-monitoring serve` from this branch **without** `--with-editable`.
   - Drop a plain note in `Agent/Inbox/` and let it be picked up.
   - Confirm `/tasks` and the dashboard show the dated note, and that `/health` is `ok`.
8. Open a PR into `develop`.

### Specs (`claudechestra-develop`, branch `monitoring-012-track-core-main` from `main`)

- `specs/decisions.md`: under the 2026-12-07 entry, mark the tag pin as superseded: "Changed 2026-12-09: tracks core's `main` (latest release), locked in `uv.lock`; supported range checked by a test (monitoring task 012). Revisit with a package index when external modules exist."
- `specs/monitoring.md`: in the first sentence of the "depends on core" paragraph, change "git URL pinned to a release tag" to the same wording.
- `specs/README.md`: in the monitoring row, change "pins core `v0.1.1`" to "tracks core `main` (0.1.2)".

## Acceptance criteria

- `pyproject.toml` depends on core `@main`, and `uv.lock` locks the `v0.1.2` commit.
- Tests 1 and 2 failed against core 0.1.1 and pass against 0.1.2. `make check` and `make test-integration` pass.
- `make upgrade-core` exists, and the README documents it.
- The live check shows day-folder tasks through monitoring installed from the lock, without the editable workaround.
- The specs are updated as listed.

## Out of scope

- A monitoring release (0.1.2). Do it as a separate task once this is merged, so a tagged monitoring exists that supports core 0.1.2.
- A scheduled CI job that tries `make upgrade-core` and reports breakage. Add it later if upgrades get forgotten.
- Publishing core to a package index (option 2).
- Any change to how modules declare their core range (`core = ">=0.1,<0.2"` in manifests already works across patches).

## Open questions

- None.

## Risks for the plan

- Check that a plain `uv lock` or `uv sync` keeps the locked `main` commit and moves it only with `--upgrade-package`. If uv re-resolves branch refs on every lock, CI would silently pick up new core releases. In that case, CI and `make install` must use `uv sync --locked`, and the plan must say so.

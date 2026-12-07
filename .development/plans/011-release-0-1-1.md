# Plan 011 — Release monitoring 0.1.1

## Summary

Release `develop` as monitoring **0.1.1**. It carries task 010: the core pin moves to `v0.1.1`, and a module that's only "not listed in `enabled_modules`" is no longer a problem. The release follows core 029: a release branch into `develop`, then `develop` → `main` with a merge commit, the annotated tag `v0.1.1`, a GitHub release, a check from the tag, and `develop` → `0.1.2.dev0`. The only changes are the version, the changelog and the README.

## Steps

### Branch `011-release-0-1-1` (PR into `develop`)

1. **Plan commit:** this file.
2. **Version:** set `pyproject.toml` to `version = "0.1.1"`, then run `uv lock` and `make install`. Before installing, `tests/test_version.py` already guards that `__version__` matches the metadata. I'll run it to confirm it passes on the new install.
3. **`CHANGELOG.md`:** add `## 0.1.1 — 2026-12-08` above 0.1.0.
   - Intro: "Install from the git tag `v0.1.1`. Requires `claudechestra-core` `v0.1.1`."
   - Section "Fix": a module that's only "not listed in `enabled_modules`" no longer makes `/health` degraded or shows under "Modules with problems". `/modules` still lists it with its reason.
   - Section "Dependencies": core `v0.1.1`.
4. **`README.md`:** the status line becomes `**Status: 0.1.1** (see …). Depends on claudechestra-core v0.1.1.`, and the install example becomes `git clone --branch v0.1.1 …`.
5. **Verify:** `make check`, `make test-integration` (packaging test, plus `test_phase1b.py` on core 0.1.1) and coverage. Then `uv build` into the scratchpad. Check that the wheel and sdist are named `0.1.1` and the sdist has no `.development/`.
6. **Push and PR** into `develop`. **Stop:** you merge.

### Release (after the step 6 merge)

7. Open a PR `develop` → `main` titled `Release 0.1.1`, with the changelog section as the body. **Stop:** you merge it, or tell me to, after CI.
8. On `main`: `git tag -a v0.1.1 -m "claudechestra-monitoring 0.1.1"`, push the tag, then `gh release create v0.1.1 --title "claudechestra-monitoring 0.1.1" --notes-file <section>`.
9. **Check from the tag:**
   - In the scratchpad, run `git clone --branch v0.1.1 https://github.com/skvoter/claudechestra-monitoring.git`, then `make install`. `claudechestra-monitoring --version` prints `0.1.1`, and `uv pip show claudechestra-core` shows `0.1.1`.
   - Download the release tarball and confirm it contains no `.development/`.
   - **Health:** core `run --once` with your config writes `status.json`. Then `serve` on a scratch port (e.g. 8799), then `curl /health` and `/modules`:
     - `/health` must not list `module notes: …`;
     - `/modules` shows `notes` enabled, since your config now enables it.
     - [Guess] To also cover the not-enabled case, repeat with a scratch config without `enabled_modules`: `/health` shows no `notes` reason.
     - Stop `serve` afterwards.
   - **Running core with your config:** it's the test vault, and there are no `new` or `approved` tasks, so the cycle only pulls and does nothing else. If a task is pending, I'll stop and ask before running.
10. **Bump `develop`:** a branch `011-bump-0-1-2-dev0` sets `version = "0.1.2.dev0"` and runs `uv lock`, then `make check`, then a PR into `develop`. **Stop:** you merge.

### Specs (`claudechestra-develop`, a branch and PR into `main`, after the tag)

11. Update:
    - `specs/README.md`:
      - intro: monitoring 0.1.1 released;
      - monitoring row: "released 0.1.1 (tag `v0.1.1`), `develop` is `0.1.2.dev0`".
    - `specs/roadmap.md`, Phase 1b "Released" line: monitoring 0.1.1 on 2026-12-08 (core `v0.1.1` pin, not-enabled fix), and `develop` is `0.1.2.dev0`.

## Files touched

- `pyproject.toml`, `uv.lock`: version (`0.1.1`, then `0.1.2.dev0`).
- `CHANGELOG.md`, `README.md`.
- Specs: `specs/README.md`, `specs/roadmap.md`.

No code or interface changes.

## Tests first

No new tests. This is a release with no behaviour change. The existing guards are:
- `test_version.py`: the version matches the metadata.
- `test_core_dependency.py`: core is 0.1.1, and the not-enabled reason matches core.
- `test_packaging.py` (integration): no `.development/` in what ships.

## Risks and [Guess]es

- [Guess] The changelog date is 2026-12-08, or the tag date if that's later.
- [Guess] The task's launchd restart check is replaced by a local `serve` check, because no monitoring launchd agent is installed on this Mac (`launchctl list` shows none).
- Risk: running the core daemon once with your config touches the test vault (`claudechestra-vault-test`), never the real one. Step 9 checks that no task is pending before it runs.
- `main` has only merge commits that `develop` lacks; the release merge should be clean, as it was for core.

## Open questions for the reviewer

- `develop` after the release: `0.1.2.dev0`, as proposed, matching core.
- Should I merge the release PR and the bump PR after CI, as I did for core, or leave each merge to you?

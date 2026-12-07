# 011 — Release monitoring 0.1.1

## Context

Monitoring 0.1.0 (tag `v0.1.0`) pins core `v0.1.0`. Core 0.1.1 is out (core task 029). It always reports its built-in `notes` module, as `disabled` with the reason `not listed in enabled_modules` when the owner hasn't enabled it.

An installed monitoring 0.1.0 reads whichever core daemon is running. Next to a core 0.1.1 daemon it shows `/health` as permanently **degraded** and lists `notes` under "Modules with problems".

Task 010 (PR #14, merged into `develop`) fixed that: a module whose only problem is `not listed in enabled_modules` is no longer a problem. It also moved the pin to core `v0.1.1`. That fix ships only with a release.

Changes on `develop` since `v0.1.0`, all from task 010:
- `pyproject.toml` and `uv.lock`: core `@v0.1.1`.
- `health.py`: `NOT_ENABLED`, `module_problems()`.
- `ui.py`: "Modules with problems" ignores the not-enabled reason.
- README and `docs/live-check.md`: core `v0.1.1`.

The owner asked for the release on 2026-12-08. The process is the one from monitoring task 008 and core tasks 026/029: a release branch, then `develop` → `main` with a merge commit, then an annotated tag on `main`. Nothing is committed to `main` directly. The packaging exclusions for `.development/` exist already (task 009).

## Reasoning

- **0.1.1:** a bug fix plus a dependency bump. No API or config change.
- **`develop` after the release continues as `0.1.2.dev0`**, matching core (task 029). Today `develop` is `0.2.0.dev0` (task 008). Nothing pins monitoring's version, so either works, but keeping both repos on the same line is simpler to read. See the open questions.

## Implementation

### On a branch `011-release-0-1-1` from `develop`

1. `pyproject.toml`: `version = "0.1.1"`, then `uv lock` and `make install`. `tests/test_version.py` checks that `__version__` matches the package metadata.
2. `CHANGELOG.md`: add `## 0.1.1 — <date>` above 0.1.0, with these items:
   - Requires `claudechestra-core` `v0.1.1`.
   - **Fix:** a module that's only "not listed in `enabled_modules`" no longer makes `/health` degraded or appears under "Modules with problems". Core 0.1.1 always reports its built-in `notes` module. `/modules` still shows it with its reason.
3. `README.md`: the status line becomes `**Status: 0.1.1**`, and the install example tag becomes `v0.1.1`.
4. Run `make check`, `make test-integration` (packaging test and `test_phase1b.py` against core 0.1.1), and coverage. Open a PR into `develop`.

### Release

5. Open a PR `develop` → `main` titled `Release 0.1.1`, with the changelog section as the body. Merge it with a merge commit after CI.
6. On `main`: `git tag -a v0.1.1 -m "claudechestra-monitoring 0.1.1"`, push the tag, then `gh release create v0.1.1` with the changelog section as notes.
7. Back on `develop`: bump to `0.1.2.dev0` with `uv lock`, in a small PR.

### Check

- Install from the tag in a scratch dir: `git clone --branch v0.1.1 …` (README install path), then `make install`.
  - `claudechestra-monitoring --version` prints `0.1.1`.
  - `uv pip show claudechestra-core` shows `0.1.1`.
- If the owner's monitoring launchd agent is installed, restart it on the new release. `/health` next to the core daemon (with or without `notes` enabled) must not list `module notes: not listed in enabled_modules`.
- Download the release "Source code" archive and confirm it contains no `.development/`.

### Specs (`claudechestra-develop`)

- `specs/README.md`, monitoring row: "released 0.1.1 (tag `v0.1.1`), `develop` is `0.1.2.dev0`".
- `specs/roadmap.md`, Phase 1b "Released" line: add monitoring 0.1.1.

## Acceptance criteria

- Tag `v0.1.1` is on `main`, the GitHub release exists, and the tag installs and runs (check above).
- `make check` and `make test-integration` pass on the release branch.
- The release archive and sdist contain no `.development/`.
- `develop` is `0.1.2.dev0`.
- The specs are updated.

## Out of scope

- Any code change beyond the version, changelog and README.
- PyPI.

## Open questions

- Should `develop` be `0.1.2.dev0` after the release (proposed, matching core) or stay `0.2.0.dev0`?

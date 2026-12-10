# 013 — Release monitoring 0.1.2

## Context

Monitoring 0.1.1 (tag `v0.1.1`, on `main`) depends on core `@v0.1.1`. Two problems follow:
- **It can't list day-folder tasks.** Core 0.1.2 writes task notes into `Agent/Tasks/YYYY-MM-DD/…` (core task 033), and core 0.1.1's reader cannot list them. The entry repo's live run on 2026-12-10 confirmed it: `/tasks` showed only a flat-folder note. `docs/getting-started.md` in the entry repo warns about it.
- **It can't share an environment with core 0.1.2.** `uv lock` fails for an environment holding core `@v0.1.2` and monitoring `@v0.1.1`. The entry repo's `claudechestra-setup` (entry repo task 003) installs core, modules and monitoring into one environment, so it needs a monitoring release on core `main`.

Task 012 (PR #18, merged into `develop`) fixed both: monitoring tracks core `main` (latest release, now 0.1.2), locked in `uv.lock`, with a range test `>=0.1.2,<0.2` and day-folder tests. The fix ships only with a release.

Changes on `develop` since `v0.1.1`:
- 011: `develop` bumped to `0.1.2.dev0`.
- 012: core from `main`, `make upgrade-core`, the range test, day-folder tests, docs and the changelog "Unreleased" section.

The owner asked for the release on 2026-12-10. The process is the same as task 011: a release branch, then `develop` → `main` with a merge commit, then an annotated tag on `main`. Nothing is committed to `main` directly.

## Reasoning

- **0.1.2:** a dependency change plus a fix (day folders). No API or config change.
- **`develop` continues as `0.1.3.dev0` after the release**, like core.

## Implementation

### On a branch `013-release-0-1-2` from `develop`

1. `pyproject.toml`: `version = "0.1.2"`, then `uv lock` and `make install`.
2. `CHANGELOG.md`: "Unreleased" becomes `## 0.1.2 — 2026-12-10`, with the line "Install from the git tag `v0.1.2`. Requires `claudechestra-core` `>=0.1.2,<0.2` (core's `main`)."
3. `README.md`: `**Status: 0.1.2**`, and the install example tag `v0.1.2`.
4. Run `make check`, `make test-integration` and coverage. Open a PR into `develop`.

### Release

5. A PR `develop` → `main` titled `Release 0.1.2`, with the changelog section as the body. Merge it with a merge commit after CI.
6. On `main`: `git tag -a v0.1.2 -m "claudechestra-monitoring 0.1.2"`, push the tag, then `gh release create v0.1.2` with the changelog section as notes.
7. Back on `develop`: bump to `0.1.3.dev0` with `uv lock`, in a small PR.

### Check

- Install from the tag in a scratch folder (`git clone --branch v0.1.2 …`, `make install`):
  - `claudechestra-monitoring --version` prints `0.1.2`;
  - `uv pip show claudechestra-core` shows `0.1.2`.
- `uv lock` succeeds for an environment holding core `@main` and monitoring `@main`. This is the entry repo's setup case.
- The release "Source code" archive contains no `.development/`.

### Specs (`claudechestra-develop`)

- `specs/README.md`, monitoring row: "released 0.1.2 (tag `v0.1.2`), `develop` is `0.1.3.dev0`".
- `specs/roadmap.md`: remove the open follow-up "monitoring still pins core `v0.1.1`", and add monitoring 0.1.2 to the released list.

## Acceptance criteria

- Tag `v0.1.2` is on `main`, the GitHub release exists, and the checks above pass.
- `make check` and `make test-integration` pass on the release branch.
- `develop` is `0.1.3.dev0`. The specs are updated.

## Out of scope

- Any code change beyond the version, changelog and README.
- The entry repo's docs: they drop the monitoring warning in task 003.

## Open questions

None.

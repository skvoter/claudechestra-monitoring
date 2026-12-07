# Plan 009 — Keep `.development/` out of the sdist and release archives

## Summary

`.development/` stays in git but must not ship.
- The wheel already contains only `claudechestra_monitoring/`.
- The sdist and GitHub's "Source code" archives include it.

Add an sdist exclude and a `.gitattributes` `export-ignore`, both proven by one integration test. This is the same approach as core 026, step 4.

## Steps

1. **Tests first** (`tests/test_packaging.py`, marked `integration`; skip if `uv` or `git` is missing):
   - `test_sdist_and_wheel_have_no_development_dir`: `uv build --out-dir tmp_path`.
     - No member path of the sdist or the wheel contains `.development/`.
     - The wheel contains `claudechestra_monitoring/__init__.py`.
     - The sdist contains `src/claudechestra_monitoring/` and `pyproject.toml`.
   - `test_git_archive_has_no_development_dir`: `git archive --worktree-attributes HEAD` piped into `tarfile`. No `.development/` entries; `src/claudechestra_monitoring/__init__.py` is present.

   Run `make test-integration` and see both fail.
2. **Config:**
   - `pyproject.toml`: `[tool.hatch.build.targets.sdist] exclude = [".development"]`.
   - New `.gitattributes`: `.development export-ignore`.

   The tests now pass.
3. **Verify:** `make check` and `make test-integration`, then a PR into `develop`.

## Files touched

| File | Change |
|---|---|
| `tests/test_packaging.py` | new |
| `pyproject.toml` | sdist exclude |
| `.gitattributes` | new |

## Risks and [Guess]es

- [Guess] The git-archive check runs against `HEAD`. Files that are committed only after the change still use the working-tree `.gitattributes` (`--worktree-attributes`), so the test is valid before the commit.
- Duplication with core's `test_packaging.py`: two copies in two repos is fine, and there's no shared test-utils package to put it in.

## Open questions for the reviewer

None.

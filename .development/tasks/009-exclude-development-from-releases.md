# 009 — Keep `.development/` out of the sdist and release archives

## Context

Owner decision (2026-12-08): `.development/` (task and plan files) stays in git on `develop` and `main`, but must not ship in anything released. Core does the same in its release task (`../claudechestra-core/.development/tasks/026-release-0-1-0.md`, step 4); this task brings monitoring in line.

What ships from this repo:
- the **wheel** (what a git-URL install builds): hatchling packages only `src/claudechestra_monitoring` (task 001), so `.development/` is already out. Keep it that way;
- the **sdist** (`uv build`): hatchling's default sdist includes every file git tracks, `.development/` included;
- GitHub's **"Source code" archives** on a release: the whole tagged tree.

**Must merge before monitoring's first release** (the release step at the end of task 008). It does not depend on any other task and can be done any time after 001.

## Reasoning

- Deleting `.development/` on `main` is rejected: each `develop` → `main` merge would then hit a modify/delete conflict, and the files would stay in history anyway.
- `[tool.hatch.build.targets.sdist] exclude = [".development"]` keeps it out of the sdist.
- `.development export-ignore` in `.gitattributes` keeps it out of `git archive`, which GitHub uses for release archives.
- One test proves both, so a later change to the build config can't quietly bring it back.

## Implementation

### Files

```
pyproject.toml                # [tool.hatch.build.targets.sdist] exclude
.gitattributes                # new: .development export-ignore
tests/test_packaging.py       # marked integration
```

### Tests to write first

`tests/test_packaging.py`, marked `integration` (it runs `uv build` and `git archive`, so it is slow and needs `uv` and `git`; it skips if either is missing):
- Build the sdist and wheel into `tmp_path` with `uv build --out-dir`. No member path of either contains `.development/`; the wheel contains `claudechestra_monitoring/__init__.py`; the sdist still contains `src/claudechestra_monitoring/` and `pyproject.toml`.
- `git archive --worktree-attributes HEAD` (piped to `tarfile`) has no `.development/` entries. `--worktree-attributes` reads `.gitattributes` from the working tree, so the test sees the change before it is committed.

See them fail, then add the two config lines.

## Acceptance criteria

- `make check` and `make test-integration` pass.
- `uv build` output has no `.development/`, and the wheel is otherwise unchanged.
- PR into `develop`.

## Out of scope

- Moving tasks and plans out of the public repos (a bigger workflow change; the owner chose not to).

## Open questions

None.

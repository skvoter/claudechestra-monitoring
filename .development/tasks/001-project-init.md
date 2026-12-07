# 001 — Project initialization for `claudechestra-monitoring`

## Context

`claudechestra-monitoring` is the Phase 1b companion service of Claudechestra: a separate, read-only process with a JSON API and an HTML dashboard that answers "what is Claudechestra doing right now?". Spec: `../claudechestra-develop/specs/monitoring.md`; roadmap Phase 1b in `../claudechestra-develop/specs/roadmap.md`.

The repo was created on 2026-12-07 with only `README.md`, `LICENSE` (MIT), `.gitignore` and `.development/`. Remote `origin` = `github.com/skvoter/claudechestra-monitoring` (private, like core for now). Branches: `main` (releases) and `develop` (working base). Follow `../claudechestra-develop/CLAUDE.md` for everything: venv, Makefile interface, tests first, no mocks, change pipeline.

This task is tooling only, like core's task 001 (`../claudechestra-core/.development/tasks/001-project-init.md`; copy its choices so the repos are driven the same way). **No dependency on `claudechestra-core` yet**: that comes in task 002, once core `v0.1.0` is tagged (core task 026). This task can therefore start right away.

## Reasoning

- The same tooling as core (uv, hatchling, ruff, strict mypy, pytest, the same Makefile targets, CI calling `make check`) means people, agents and CI drive both repos the same way.
- A minimal real behaviour (`claudechestra-monitoring --version`) gives tests, mypy and the console script something to check.
- FastAPI and uvicorn are added by the task that first uses them (003/007), not here.

## Implementation

### Files

```
.python-version            # 3.12
pyproject.toml
uv.lock
Makefile
.github/workflows/ci.yml
src/claudechestra_monitoring/
  __init__.py              # __version__ from package metadata
  py.typed
  cli.py                   # typer app with --version only
tests/
  __init__.py
  test_version.py
  test_cli.py
```

- `pyproject.toml`: `name = "claudechestra-monitoring"`, import package `claudechestra_monitoring`, `version = "0.1.0.dev0"`, `requires-python = ">=3.12"`, `license = "MIT"`, `license-files = ["LICENSE"]`. Runtime dep: `typer` only. Dev group: `pytest`, `pytest-cov`, `ruff`, `mypy`. Script `claudechestra-monitoring = "claudechestra_monitoring.cli:app"`. Ruff, mypy (`strict`, `plugins = ["pydantic.mypy"]` once pydantic arrives with core), pytest settings and markers (`integration`, deselected by default) the same as core's `pyproject.toml`.
- `Makefile`: exactly core's common targets (`help` default, `install`, `test`, `test-integration`, `lint`, `format`, `typecheck`, `check`, `clean`). `run` is added in task 007.
- CI: same as core's `.github/workflows/ci.yml` (macOS runner, setup-uv, `make install`, `make check`) on pushes and PRs to `develop` and `main`.

### Tests to write first

- `__version__` matches the installed package metadata.
- `claudechestra-monitoring --version` prints `claudechestra-monitoring 0.1.0.dev0` and exits 0; no args prints help.

## Acceptance criteria

- `make install && make check` pass locally from a fresh clone; CI is green on the PR.
- `make clean` leaves `.venv` and `.development/` alone.
- PR into `develop`.

## Out of scope

- The core dependency and anything reading core files (002 onwards).

## Open questions

- **CI access to private core** (matters from task 002): while `skvoter/claudechestra-core` is private, CI needs a token to `uv sync` a git dependency on it. Options: make core public (the specs' intent; see core task 026), or a fine-grained read-only PAT stored as an Actions secret and passed to git with `git config --global url."https://x-access-token:${TOKEN}@github.com/".insteadOf "https://github.com/"`. The owner decides before 002 merges.

# Plan 001 — Project initialization for `claudechestra-monitoring`

## Summary

Tooling only: an empty but fully wired Python project, so that every later task has `make check` as its gate from day one. It copies `claudechestra-core`'s setup (uv, hatchling, ruff, strict mypy, pytest, the same Makefile targets, CI on macOS calling `make check`). The one real behaviour is `claudechestra-monitoring --version`. There is no dependency on core yet: task 002 adds it once core `v0.1.0` is tagged.

## Steps

1. Write `tests/test_version.py` and `tests/test_cli.py` first (below). With no package yet, `uv run pytest` can't import them. That's the expected first failure; record it.
2. `pyproject.toml`, `.python-version`, `src/claudechestra_monitoring/{__init__.py, py.typed, cli.py}`; `uv sync` creates `.venv` and `uv.lock`. Tests pass.
3. `Makefile` with core's common targets, copied as is except for the help text. No `run` target yet (task 007).
4. `.github/workflows/ci.yml`, a copy of core's (macOS runner, `astral-sh/setup-uv`, Python 3.12, `make install`, `make check`), on pushes and PRs to `develop` and `main`.
5. README: a short "Develop" section (`make install`, `make check`).
6. Check from a fresh clone of the branch: `make install && make check`; `make clean` leaves `.venv` and `.development/`. Push and confirm CI is green on the PR.

## Files touched

| File | Content |
|---|---|
| `.python-version` | `3.12` |
| `pyproject.toml` | `name = "claudechestra-monitoring"`, `version = "0.1.0.dev0"`, description, `readme`, `requires-python = ">=3.12"`, `license = "MIT"`, `license-files = ["LICENSE"]`; deps `typer`; script `claudechestra-monitoring = "claudechestra_monitoring.cli:app"`; hatchling with `packages = ["src/claudechestra_monitoring"]`; `[tool.ruff]`/`[tool.ruff.lint]` identical to core; `[tool.mypy] strict = true, files = ["src", "tests"]` (no pydantic plugin until pydantic arrives with core in 002); `[tool.pytest.ini_options]` like core: `addopts = "-ra --strict-markers -m 'not integration'"`, marker `integration` only (no `llm`: monitoring never calls the API); dev group `mypy`, `pytest`, `pytest-cov`, `ruff` |
| `uv.lock` | generated |
| `Makefile` | `help` (default), `install`, `test`, `test-integration` (exit code 5 tolerated), `lint`, `format`, `typecheck`, `check`, `clean`; all `.PHONY`; recipes identical to core's |
| `.github/workflows/ci.yml` | as core |
| `src/claudechestra_monitoring/__init__.py` | `__version__ = importlib.metadata.version("claudechestra-monitoring")` |
| `src/claudechestra_monitoring/py.typed` | empty |
| `src/claudechestra_monitoring/cli.py` | typer app; callback with an eager `--version` printing `claudechestra-monitoring <version>`; no args prints help |
| `tests/__init__.py`, `tests/test_version.py`, `tests/test_cli.py` | below |
| `README.md` | "Develop" section |

## Tests first

- `test_version_matches_package_metadata`: `__version__ == importlib.metadata.version("claudechestra-monitoring")`, non-empty.
- `test_version_flag_prints_version`: `CliRunner().invoke(app, ["--version"])` → exit 0, output `claudechestra-monitoring 0.1.0.dev0` (built from `__version__`).
- `test_no_args_shows_help`: exit 0, `Usage` in the output.

## Spec updates

None. The specs already describe the repo; its status in `specs/README.md` changes when Phase 1b lands (task 008).

## Risks and [Guess]es

- [Guess] Typer with a callback-only app: with no subcommand, typer may need `invoke_without_command=True` (core does the same). `serve` arrives in 007.
- [Guess] No `llm` marker (not needed here). The task text says "same markers as core"; this one difference is deliberate.
- Copying core's tooling duplicates the Makefile and pyproject settings across repos. That's intended (CLAUDE.md: same targets everywhere). A shared template is Phase 3 (`templates/module/`).

## Open questions for the reviewer

None.

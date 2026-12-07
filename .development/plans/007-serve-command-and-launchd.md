# Plan 007 — `serve` command, `make run` and launchd agent

## Summary

- **`claudechestra-monitoring serve [--config PATH]`:** loads settings, refuses a non-loopback host, sets up logging, then runs uvicorn in-process on `create_app`.
- **`make run`.**
- **launchd:** a user-agent template `deploy/com.claudechestra.monitoring.plist` and `deploy/README.md`, copying core's conventions (core task 017).
- **README:** install, configure, run.

## Checked against core

- Core's `claudechestra run`:
  - on a `ConfigError` it prints `claudechestra run: <error>` to stderr and **exits 1**;
  - it logs to a rotating `~/Library/Logs/claudechestra/core.log` (`LOG_MAX_BYTES` 1 MB × `LOG_BACKUPS` 5, `LOG_FORMAT`, all in core's `daemon.py`, public at `v0.1.0`), plus stderr when it's a TTY.
- Core's plist:
  - `RunAtLoad`;
  - `KeepAlive = {SuccessfulExit: false}`;
  - `ThrottleInterval` 60;
  - `ProcessType Background`;
  - `__HOME__` and `__CORE__` placeholders, filled with `sed` per `deploy/README.md`;
  - launchd stdout and stderr go to `~/Library/Logs/claudechestra/launchd.log`.
- **The task disagrees with core on one point:** it says a config error exits with **2** "like core's `run`", but core exits **1**. I'll follow core (exit 1), since the task's stated intent is to match it. [Guess]

## Steps

1. **Tests first, `tests/test_server.py`:**
   - `is_loopback(host)`:
     - true for `127.0.0.1`, `127.0.0.2`, `::1`, `localhost`, `LOCALHOST`;
     - false for `0.0.0.0`, `::`, `192.168.1.5`, `example.com` and an empty host.
   - `build_server(settings, *, log_file=None)`:
     - returns a `uvicorn.Server` whose config has the settings' host and port, `access_log=False` and `log_config=None` (logging is ours);
     - raises `NonLoopbackHost` with a message naming the host and "loopback" for `0.0.0.0`.
   - `configure_logging(log_file, *, stderr)`:
     - writes `claudechestra_monitoring` and `uvicorn` (error) records to the file in core's format;
     - creates the folder;
     - adds a stderr handler only when asked;
     - adds no duplicate handlers when called twice (tests call it many times).
   - **Integration** (marked): start the real server on a free port in a thread, GET `/health` with `httpx` (200, `down` without a status file), set `server.should_exit`, and the thread ends within 5 s.
2. **Tests first, `tests/test_cli.py`:**
   - `serve --config missing.toml` → exit 1, stderr `claudechestra-monitoring serve: … cannot read config`;
   - an unknown `[monitoring]` key → exit 1;
   - `host = "0.0.0.0"` → exit 1 and the loopback message;
   - a valid config with a fake runner → the server is built with the right host and port, and nothing is bound.
     - The CLI takes a small injected seam, `ServeDeps(home, run_server)`, passed through `ctx.obj` the way core passes `RunDeps`. So the test checks what would be served without opening a port.
   - `--help` lists `serve`.
3. **Tests first, `tests/test_deploy.py`:**
   - the plist parses with `plistlib`;
   - Label `com.claudechestra.monitoring` (different from core's);
   - `ProgramArguments` ends with `serve`;
   - `RunAtLoad` true; `KeepAlive {SuccessfulExit: false}`; `ThrottleInterval` 60; `ProcessType Background`;
   - after the `sed` substitution, all paths are absolute and there are no leftover `__` placeholders;
   - launchd logs go to `~/Library/Logs/claudechestra/monitoring-launchd.log`, separate from core's.
4. **Implementation:**
   - `server.py`: `is_loopback`, `NonLoopbackHost`, `configure_logging` (core's constants), `build_server`, `LOG_FILE = Library/Logs/claudechestra/monitoring.log`.
   - `cli.py`: the `serve` command and `ServeDeps`. The default `run_server` is `server.run()`; uvicorn handles SIGTERM and SIGINT and shuts down cleanly.
   - `Makefile`: `run: ## Serve the API and dashboard (ARGS=--config PATH)`, which runs `uv run claudechestra-monitoring serve $(ARGS)`; add it to `.PHONY`.
   - `deploy/com.claudechestra.monitoring.plist` and `deploy/README.md`: install, status, restart, logs and uninstall, with `__HOME__` and `__MONITORING__` placeholders.
   - `README.md`: what it is, the status line, install, the `[monitoring]` section, `make run`, the launchd pointer, and the endpoints list.
5. **Spec** (`claudechestra-develop`, committed directly): `monitoring.md` "Running" and "Safety" get:
   - the loopback-only rule (refused at start, with the reason; opening it needs a decision, see #10);
   - the log file;
   - the plist label;
   - the exit code.
6. **Finish:** `make check`, `make test-integration`, 100% coverage of `server.py` and `cli.py`, then a PR into `develop`.

## Risks and [Guess]es

- [Guess] Exit code 1 for config and host errors, matching core (the task said 2).
- [Guess] `localhost` counts as loopback. uvicorn resolves it, and on macOS it resolves to 127.0.0.1 or ::1.
- [Guess] The plist's `KeepAlive` copies core's (restart only after a crash). A clean `bootout` isn't restarted.
- Merges with 006: 006 touches `app.py`, `pyproject.toml` and `uv.lock`; 007 doesn't. Both touch `tests/test_packaging.py` only if needed; 007 doesn't. No overlap expected.

## Open questions for the reviewer

None.

# 007 — `serve` command, `make run` and launchd agent

## Context

Spec: `../claudechestra-develop/specs/monitoring.md` (Running, Safety). Monitoring runs as its own launchd user agent, independent of the core daemon, so it keeps answering when the daemon is down. Core's equivalent is core task 017 (`claudechestra run`, `deploy/com.claudechestra.core.plist`, `deploy/README.md`). Copy its conventions.

## Reasoning

- **`claudechestra-monitoring serve [--config PATH]`** loads settings (task 002), builds the app (`create_app`) and runs uvicorn programmatically (`uvicorn.Server(Config(app, host, port))`), so tests can construct everything without a subprocess.
- **Loopback only in v1.** The spec says bind `127.0.0.1` by default; remote access is an open question (decisions.md #10). `serve` refuses a host that is not a loopback address (`127.0.0.0/8`, `::1`, `localhost`) and explains why. That stops a typo or a copied config from exposing vault contents on the LAN. Opening it up later is a deliberate change with its own decision. [Guess, recorded in the spec update.]
- **Startup does not need the daemon**: no `status.json` is a valid state (`/health` says `down`). A missing or invalid config is a clear error and exit code 2, like core's `run`.
- **Logs**: uvicorn and app logs to `~/Library/Logs/claudechestra/monitoring.log` (rotating, same sizes as core's `core.log`), plus stderr in the foreground. Access logs off by default (the dashboard refreshes every 15 s).
- **launchd**: `deploy/com.claudechestra.monitoring.plist` with `RunAtLoad` and `KeepAlive`, running the installed console script with the user's config. `deploy/README.md` covers install and uninstall with `launchctl bootstrap gui/$UID` / `bootout`, exactly like core's.

## Implementation

### Files

```
src/claudechestra_monitoring/cli.py        # serve command
src/claudechestra_monitoring/server.py     # build_server(settings) -> uvicorn.Server; loopback check; logging
deploy/com.claudechestra.monitoring.plist
deploy/README.md
Makefile                                   # run: uv run claudechestra-monitoring serve $(ARGS)
README.md                                  # install, configure ([monitoring] section), run, launchd
tests/test_server.py
tests/test_cli.py
tests/test_deploy.py                       # plist is valid (plistlib) and points at the console script
```

### Tests to write first

- Loopback check: `127.0.0.1`, `127.0.0.2`, `::1` and `localhost` are allowed; `0.0.0.0`, `192.168.1.5` and `::` are refused with a message.
- `serve` with a missing config → exit code 2 and a clear message; with an invalid `[monitoring]` key → exit code 2.
- `build_server` uses host and port from settings.
- One test (marked `integration`) starts the real server on a free port in a thread, GETs `/health` with `httpx`, and stops it cleanly.
- The plist parses with `plistlib`, has `RunAtLoad`/`KeepAlive` and the `serve` arguments, and its label differs from core's.

## Acceptance criteria

- `make run` serves the API and dashboard on `127.0.0.1:8765` with the owner's config.
- A non-loopback host is refused (named test).
- `make check` passes.
- `monitoring.md` updated in the same PR: loopback-only rule, log file, plist label.
- PR into `develop`.

## Out of scope

- Installing the agent on the owner's Mac (done by hand in task 008's live check).
- Remote access, auth.

## Open questions

None.

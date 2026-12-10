# claudechestra-monitoring

Read-only status API and HTML dashboard for [Claudechestra](https://github.com/skvoter/claudechestra-core): is the daemon alive, which tasks are running or waiting for the owner, and what failed.

It is a companion service, not a module: a separate process that reads the core's `status.json`, its event log and the vault through `claudechestra-core`, and never writes anything. It serves this Mac only (`127.0.0.1`).

**Status: 0.1.2** (see [CHANGELOG.md](CHANGELOG.md)). Depends on the latest `claudechestra-core` release (core's `main` branch), locked to an exact commit in `uv.lock`. Supported: core `>=0.1.2,<0.2`.

## Install and run

Python 3.12+ and [uv](https://docs.astral.sh/uv/). It reads the core's config, `~/.config/claudechestra/config.toml`, so set up the core first.

```sh
git clone --branch v0.1.2 https://github.com/skvoter/claudechestra-monitoring.git
cd claudechestra-monitoring
make install
make run                                  # or: make run ARGS="--config /path/to/config.toml"
```

Then open <http://127.0.0.1:8765/>. To start it at login, see [deploy/README.md](deploy/README.md).

## Configure

Optional, in the same `config.toml`:

```toml
[monitoring]
host = "127.0.0.1"   # loopback only: 127.0.0.1, ::1 or localhost; anything else is refused
port = 8765
```

It also uses the core's `vault`, `state_dir`, `poll_interval_s` and `run_timeout_s`. Logs go to `~/Library/Logs/claudechestra/monitoring.log`.

## What it serves

All read-only (`GET`).

| Path | |
|---|---|
| `/` | Dashboard: health, current run, what's waiting for you and for the agent, recent errors and runs |
| `/health` | `ok` / `degraded` / `down` with reasons |
| `/runs/current`, `/runs`, `/runs/{run_id}/log` | Runs, from the core's event log; run logs from `Agent/Logs/` |
| `/tasks`, `/tasks/pending`, `/tasks/{task_id}` | Task notes, read through the core |
| `/errors`, `/events` | The event log |
| `/modules` | Modules the daemon loaded, with problems |
| `/docs` | The API schema |

## Develop

Every repo of the project is driven with the same `make` targets:

```sh
make install   # create .venv and install dependencies
make check     # lint + typecheck + tests; must pass before a change is done
make help      # all targets
```

`make test-integration` also runs the tests that need git or a real server, including the Phase 1b acceptance test (`tests/integration/test_phase1b.py`): the real core daemon on a temp git vault, with the API reporting what it does. The matching check on a real Mac, under launchd, is [docs/live-check.md](docs/live-check.md).

### Upgrading core

Monitoring tracks core's `main` branch, which only receives releases; `uv.lock` holds the exact commit, so `make install` and CI always use the tested core. To move to a newer core release:

```sh
make upgrade-core   # relock core to the latest release and sync
make check          # fails if the new core is outside the supported range
```

Then commit `uv.lock`. The supported range is `SUPPORTED_CORE` in `tests/test_core_dependency.py`; widen it in a reviewed change when a new core minor version comes out.

## Licence

MIT

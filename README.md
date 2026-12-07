# claudechestra-monitoring

Read-only status API and HTML dashboard for [Claudechestra](https://github.com/skvoter/claudechestra-core): is the daemon alive, which tasks are running or waiting for the owner, and what failed.

It is a companion service, not a module: a separate process that reads the core's `status.json`, its event log and the vault through `claudechestra-core`, and never writes anything. Binds to `127.0.0.1` only.

Status: not implemented yet. Development tasks are in `.development/tasks/`.

## Develop

Python 3.12+ and [uv](https://docs.astral.sh/uv/). Every repo of the project is driven with the same `make` targets:

```sh
make install   # create .venv and install dependencies
make check     # lint + typecheck + tests; must pass before a change is done
make help      # all targets
```

## Licence

MIT

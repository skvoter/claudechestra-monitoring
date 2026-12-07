# claudechestra-monitoring

Read-only status API and HTML dashboard for [Claudechestra](https://github.com/skvoter/claudechestra-core): is the daemon alive, which tasks are running or waiting for the owner, and what failed.

It is a companion service, not a module: a separate process that reads the core's `status.json`, its event log and the vault through `claudechestra-core`, and never writes anything. Binds to `127.0.0.1` only.

Status: not implemented yet. Development tasks are in `.development/tasks/`.

## Licence

MIT

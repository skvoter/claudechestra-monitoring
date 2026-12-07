# 002 — Core dependency, settings and state readers

## Context

Monitoring reads three things, all owned by the core (`../claudechestra-develop/specs/monitoring.md`, Data sources):

| Source | Written by core in | Model / helper in core |
|---|---|---|
| `status.json` in the state dir | core task 022 | `claudechestra.models.DaemonStatus`, `STATUS_FILE` |
| `events/events-YYYY-MM-DD.jsonl` in the state dir | core task 021 | `claudechestra.models.Event`, `claudechestra.events.event_files` |
| The vault clone (`Agent/…`) | owner + core | `claudechestra.vault.store.MarkdownTaskReader` (core task 023) |

Settings come from the shared `~/.config/claudechestra/config.toml` (core task 024 lets it hold a `[monitoring]` section). Core keys are read through core's `load_config`.

The owner decided (2026-12-07) that monitoring depends on core through a **git URL pinned to a tag**. **Depends on core `v0.1.0` (core task 026) and task 001.** Check the actual names in the tagged core before starting, since tasks 021–023 may have adjusted them in review. If anything here disagrees with the tag, the tag wins; note it in the plan.

## Reasoning

- **Import, never redefine**, the core's models and file names (spec: "so note parsing has one source"). A schema change in core then shows up as a type error here, not as silent drift.
- **Readers are plain functions/classes over a directory**, tested against files written in `tmp_path`. No running daemon is needed, and no mocks.
- **Never trust the files**: the daemon may be mid-write (events) or from another version (status). Readers return clear "unavailable" results instead of raising into the API:
  - `status.json` missing → `None`. Unparseable or a `schema_version` newer than this build knows → a `StatusUnavailable` with the reason (shown by `/health` as `down` with that reason, task 003).
  - An event line that does not parse (a torn last line, an unknown kind from a newer core) is skipped and counted, never fatal.
- **Settings**: `MonitoringSettings` (pydantic, `extra="forbid"`) validates `config.monitoring` (`host = "127.0.0.1"`, `port = 8765` [Guess]). Core's `CoreConfig` gives `vault`, `state_dir`, `poll_interval_s` and `run_timeout_s`. One `load_settings(path, home)` returns both, so the rest of the app never reads TOML.

## Implementation

### Files

```
pyproject.toml / uv.lock     # claudechestra-core @ git+https://github.com/skvoter/claudechestra-core@v0.1.0
src/claudechestra_monitoring/settings.py   # MonitoringSettings, Settings (core + monitoring), load_settings
src/claudechestra_monitoring/state.py      # read_status, read_events
tests/test_settings.py
tests/test_state.py
tests/conftest.py                          # fixtures: state dir with status/events written via core models
```

- `uv add "claudechestra-core @ git+https://github.com/skvoter/claudechestra-core@v0.1.0"`; `uv.lock` pins the commit.
- `read_status(state_dir) -> DaemonStatus | None | StatusUnavailable`.
- `read_events(state_dir, *, since: datetime | None = None, kinds: Collection[EventKind] | None = None, limit: int | None = None) -> EventsResult` (events newest first, plus `skipped_lines: int`). Use core's `event_files(dir, since)` to pick files, then filter by `ts` exactly.
- Fixtures build files with the core models (`DaemonStatus(...).model_dump_json()`, `Event(...).model_dump_json()`), so tests use the real schema.

### Tests to write first

- `load_settings`: defaults for host and port; values from `[monitoring]`; an unknown monitoring key is an error; a non-loopback host is accepted here (task 007 decides what to do with it); core keys come through (`state_dir`, `poll_interval_s`).
- `read_status`: missing file → `None`; valid file → model; garbage → `StatusUnavailable("unreadable …")`; `schema_version: 99` → `StatusUnavailable("newer core …")`.
- `read_events`: across two day files, newest first; `since` cuts inside a file by `ts`; `kinds` filters; `limit` applies after filtering; a torn last line and an unknown `kind` are skipped and counted.
- **Read-only**: reading never creates, changes or deletes anything in the state dir (snapshot before and after).

## Acceptance criteria

- Monitoring installs core from the `v0.1.0` tag and imports its models; no core schema is copied.
- `make check` passes, locally and in CI (core is public, so CI fetches it without credentials).
- PR into `develop`.

## Out of scope

- HTTP (003). Vault reading beyond what core provides (004 uses `MarkdownTaskReader` directly).

## Open questions

None.

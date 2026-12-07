# Plan 002 — Core dependency, settings and state readers

## Summary

Monitoring takes a dependency on core `v0.1.0` (git URL pinned to the tag) and gets three building blocks for the API tasks:
- `load_settings`: core's config plus a validated `[monitoring]` section;
- `read_status`: reads `status.json` and never raises on a bad file;
- `read_events`: reads the daily event files, filters them, and skips bad lines.

Everything imports core's models and file names; nothing is redefined.

## Checked against the tag (`v0.1.0`)

The names in the task match the tag:
- `load_config(path, home) -> CoreConfig`, `ConfigError` and `default_config_path(home)`;
- `CoreConfig.vault/state_dir/poll_interval_s/run_timeout_s/monitoring`;
- `DaemonStatus` (`schema_version = 1`) and `STATUS_FILE`;
- `Event(ts, kind, task_id, run_id, message)` and `EventKind`;
- `EVENTS_DIR` and `event_files(folder, since: date | None)`, oldest first;
- `MarkdownTaskReader` (used in task 004).

Two details the task doesn't spell out:
- **Core models are `extra="forbid"`.** A `status.json` from a newer core with an extra field would fail validation. So `read_status` reads the raw JSON first: if `schema_version` is greater than `DaemonStatus`'s default, the result is `StatusUnavailable("newer core …")`; any other validation error gives `StatusUnavailable("unreadable …")`. Events work the same way: a line from a newer core (unknown kind or field) is skipped and counted.
- **`event_files` takes a `date`**, and files are split by each event's local day (`event.ts.date()`). To pick files for a `datetime` `since`, I pass `since.astimezone().date() - 1 day` and then filter exactly by `ts`. The day of margin covers timezone and offset differences between the reader and the writer.

## Steps

1. **Dependency:**
   - `uv add "claudechestra-core @ git+https://github.com/skvoter/claudechestra-core@v0.1.0"`;
   - mypy `plugins = ["pydantic.mypy"]` (task 001 deferred this until pydantic arrived with core).

   `make check` stays green.
2. **Settings, tests first** (`tests/test_settings.py`, real TOML files in `tmp_path`):
   - defaults `127.0.0.1:8765`;
   - values from `[monitoring]`;
   - an unknown monitoring key is a `ConfigError` naming the key;
   - a bad port type or range (1–65535) is an error;
   - a non-loopback host is accepted;
   - core keys come through (`vault`, `state_dir` with `~` expanded against `home`, `poll_interval_s`, `run_timeout_s`);
   - core's own errors (missing file, secret key) surface as `ConfigError`.

   Then `settings.py`:
   - `MonitoringSettings(host: str = "127.0.0.1", port: int = Field(8765, ge=1, le=65535))`, `extra="forbid"`, frozen;
   - `Settings(core: CoreConfig, monitoring: MonitoringSettings)`, a frozen dataclass;
   - `load_settings(path, home) -> Settings`, which raises core's `ConfigError` with the same `path: loc: msg` style for monitoring errors (`monitoring.<key>`).
3. **`read_status`, tests first** (`tests/test_state.py`; files written with `DaemonStatus(...).model_dump_json()`):
   - a missing file → `None`;
   - a valid file → equal model;
   - garbage or an empty file → `StatusUnavailable` with a reason starting "unreadable";
   - `schema_version: 99` with an extra field → "newer core";
   - an unknown field at `schema_version` 1 → "unreadable".

   Then `state.py`:
   - `StatusUnavailable(reason: str)`, a frozen dataclass;
   - `read_status(state_dir) -> DaemonStatus | StatusUnavailable | None`.
4. **`read_events`, tests first:**
   - two day files → newest first across files;
   - `since` cuts inside a file by `ts` (inclusive);
   - `kinds` filters;
   - `limit` applies after filtering;
   - a torn last line, an unknown `kind`, an extra field and a blank line → skipped; `skipped_lines` counts the first three, and blank lines are not counted;
   - no `events/` dir → empty;
   - `since` in another timezone still finds the previous local day's file.

   Then `read_events(state_dir, *, since=None, kinds=None, limit=None) -> EventsResult(events: list[Event], skipped_lines: int)`.
5. **Read-only test:** snapshot the state dir (paths, bytes, mtimes) before and after `read_status` and `read_events` on a full fixture; no changes.
6. **Shared fixtures** in `tests/conftest.py`:
   - `state_dir`;
   - `write_status(dir, **overrides)`;
   - `write_events(dir, day, events, extra_lines=())`.
7. **Finish:** `make check`, coverage of `settings.py` and `state.py` (100%), `make test-integration`, then a PR into `develop`. CI must install core from GitHub without credentials (core is public).

## Files touched

| File | Change |
|---|---|
| `pyproject.toml`, `uv.lock` | core dependency (git tag); mypy pydantic plugin |
| `src/claudechestra_monitoring/settings.py` | new: `MonitoringSettings`, `Settings`, `load_settings` |
| `src/claudechestra_monitoring/state.py` | new: `StatusUnavailable`, `read_status`, `EventsResult`, `read_events` |
| `tests/conftest.py` | new: fixtures |
| `tests/test_settings.py`, `tests/test_state.py` | new |

## Risks and [Guess]es

- [Guess] Default port 8765 (from the task and the vault docs).
- [Guess] One day of margin when picking event files for `since` (see above).
- [Guess] `read_events` loads the chosen files fully. That's fine at a 30-day retention of small JSONL files; a streaming reader can come later if `/events` without `since` turns out slow.
- Reading `status.json` while the daemon replaces it is safe: core writes atomically (temp file plus rename).

## Open questions for the reviewer

None.

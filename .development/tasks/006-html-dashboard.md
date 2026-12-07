# 006 — HTML dashboard

## Context

The owner decided (2026-12-07, open question 11 in `../claudechestra-develop/specs/decisions.md`) that v1 ships an **HTML dashboard** as well as the JSON API. Spec: `../claudechestra-develop/specs/monitoring.md` (the spec listed it as "[Later]"; this task moves it into v1 and updates the spec).

It is for the owner on the Mac, at `http://127.0.0.1:8765/`, to see the state at a glance: is it healthy, what is running, what is waiting for me, what broke. Builds on 003–005.

## Reasoning

- **Server-rendered HTML, no JavaScript framework, no build step.** One process, one language, nothing to bundle. Refresh with `<meta http-equiv="refresh" content="15">` [Guess] (no websockets or polling JS). It works with JavaScript off.
- **Same data as the API**: handlers call the same functions (`assess`, pending grouping, runs from events) and the same readers. The dashboard never computes its own version of a status. A test compares `/` with the JSON endpoints for the same fixture.
- **Templates: Jinja2 with autoescape on** (FastAPI's `Jinja2Templates`). Task titles, bodies, error messages and run logs come from notes and command output. They are untrusted text and must be escaped everywhere. Building HTML with f-strings makes forgetting easy; autoescape makes escaping the default. One new dependency, already common with FastAPI.
- **Read-only, still**: no forms, no buttons that change anything, no links that look like actions. Approving stays in the vault (plan-hash gate).
- **Styling**: one small inline `<style>` block, system font, light and dark via `prefers-color-scheme`. Status colours are paired with text (`OK`, `DEGRADED`, `DOWN`), not colour alone. No external CSS, fonts or CDNs: the page must work offline and leak nothing.

### Pages

| Path | Shows |
|---|---|
| `GET /` | Health banner (level, reasons, heartbeat and last poll age, paused); current run (task title, step i of n as a progress bar, elapsed vs timeout); waiting for you (planned and held tasks, with reason); waiting for the agent; recent errors (last 10); recent runs (last 10); modules with problems |
| `GET /ui/tasks/{task_id:path}` | One task: fields, request, plan and result (markdown shown as preformatted text in v1), link to the run log |
| `GET /ui/runs/{run_id}/log` | The run log as preformatted text |

JSON stays at its current paths. The UI lives at `/` and `/ui/...`, so the two never clash.

## Implementation

### Files

```
pyproject.toml / uv.lock                         # jinja2
src/claudechestra_monitoring/ui.py               # UI routes (GET only), uses the same services as app.py
src/claudechestra_monitoring/templates/*.html    # base, dashboard, task, run_log
tests/test_ui.py
```

Templates ship in the wheel (check `[tool.hatch.build]` includes them; test by building the wheel in CI or with `uv build` in a test marked `integration`).

### Tests to write first

- `/` renders with the fixture: each section shows the expected items; `DOWN`, `DEGRADED` and `OK` banners for the matching state files.
- **Escaping**: a task titled `<script>alert(1)</script>` and an error message with `"><img src=x onerror=…>` come out escaped on every page.
- Same numbers as the API: counts of waiting tasks, the current step and the health level on `/` equal the JSON endpoints for the same fixture.
- The GET-only route guard from task 003 covers UI routes too.
- No external URLs in the rendered HTML (no `http://` or `https://` except links back to the app itself).
- Task and run-log pages: refused ids give 400/404 pages, not tracebacks.

## Acceptance criteria

- The dashboard shows health, current run, tasks waiting on the owner and the agent, recent errors and runs, and module problems, refreshing every 15 s.
- All note-derived text is escaped (named tests).
- `make check` passes.
- `monitoring.md` updated in the same PR: the dashboard is in v1 (pages above); `decisions.md` open question 11 is answered (HTML dashboard in v1; Telegram push alerts still later).
- PR into `develop`.

## Out of scope

- Rendering markdown to HTML (later, if wanted; it needs a sanitiser).
- Remote access (`decisions.md` open question 10).
- Charts and metrics.

## Open questions

None.

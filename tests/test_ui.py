"""The HTML dashboard: same data as the API, everything escaped, nothing external, GET only."""

import re
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from claudechestra.models import CurrentRun, Event, EventKind, ModuleStatus, SyncState
from fastapi.testclient import TestClient

from claudechestra_monitoring.app import create_app
from claudechestra_monitoring.health import NOT_ENABLED
from claudechestra_monitoring.ui import humanize_seconds
from tests.api import FakeClock, client, make_settings
from tests.conftest import AT, daemon_status, note_text, put_note, write_events, write_status
from tests.test_api_health import route_methods

XSS_TITLE = "<script>alert(1)</script>"
XSS_MESSAGE = '"><img src=x onerror=alert(1)>'
RUN = "20261208-1000-a3f9"
LIVE = "20261208-1010-bbbb"


def at(minute: float) -> datetime:
    return AT + timedelta(minutes=minute)


@pytest.fixture
def files(tmp_path: Path) -> Path:
    vault = tmp_path / "vault"
    put_note(vault, "Agent/Inbox/new.md", note_text("new", "Fresh idea"), mtime=at(-1))
    put_note(vault, "Agent/Tasks/planned.md", note_text("planned", XSS_TITLE), mtime=at(-2))
    put_note(vault, "Agent/Tasks/approved.md", note_text("approved", "Go ahead"), mtime=at(-3))
    put_note(vault, "Agent/Tasks/held.md", note_text("approved", "Edited on Mac"), mtime=at(-4))
    put_note(vault, "Agent/Tasks/running.md", note_text("running", "Master the beat", run_id=LIVE))
    put_note(
        vault,
        "Agent/Tasks/failed.md",
        note_text("failed", "Broken run", run_id=RUN, result=f"\n{XSS_MESSAGE}\n"),
    )
    logs = vault / "Agent" / "Logs"
    logs.mkdir(parents=True)
    (logs / f"{RUN}.md").write_text(f"# Run {RUN}\n\n<script>evil()</script>\n")

    state = tmp_path / "state"
    state.mkdir()
    live = CurrentRun(
        run_id=LIVE, task_id="Agent/Tasks/running.md", step=2, steps=3, started_at=at(-5)
    )
    write_status(
        state,
        daemon_status(
            heartbeat_at=AT,
            last_poll_at=AT,
            last_sync=SyncState(ok=True, at=AT),
            current_run=live,
            modules=[
                ModuleStatus(id="audio", version="0.1.0", state="enabled"),
                ModuleStatus(id="video", version=None, state="invalid", problems=[XSS_MESSAGE]),
                ModuleStatus(id="notes", version="0.1.0", state="disabled", problems=[NOT_ENABLED]),
            ],
        ),
    )
    write_events(
        state,
        date(2026, 12, 8),
        [
            Event(
                ts=at(-30),
                kind=EventKind.RUN_STARTED,
                task_id="Agent/Tasks/failed.md",
                run_id=RUN,
                message="m",
            ),
            Event(
                ts=at(-29),
                kind=EventKind.RUN_FAILED,
                task_id="Agent/Tasks/failed.md",
                run_id=RUN,
                message=XSS_MESSAGE,
            ),
            Event(
                ts=at(-20),
                kind=EventKind.TASK_HELD,
                task_id="Agent/Tasks/held.md",
                message="uncommitted",
            ),
            Event(
                ts=at(-5),
                kind=EventKind.RUN_STARTED,
                task_id="Agent/Tasks/running.md",
                run_id=LIVE,
                message="m",
            ),
        ],
    )
    return tmp_path


@pytest.fixture
def ui(files: Path) -> TestClient:
    return client(make_settings(files))


def page(api: TestClient, path: str, status: int = 200) -> str:
    response = api.get(path)
    assert response.status_code == status, response.text
    assert response.headers["content-type"].startswith("text/html")
    return response.text


def section(html: str, name: str) -> str:
    """The HTML of ``<section id="name">``."""
    match = re.search(rf'<section id="{name}".*?</section>', html, re.S)
    assert match, f"no section {name}"
    return match.group(0)


# --- the dashboard -----------------------------------------------------------------------------


def test_dashboard_sections(ui: TestClient) -> None:
    html = page(ui, "/")

    assert "DEGRADED" in section(html, "health")  # the video module has a problem
    current = section(html, "current-run")
    assert "Master the beat" in current
    assert "step 2 of 3" in current
    assert '<progress value="2" max="3">' in current
    owner = section(html, "waiting-for-owner")
    assert "approve or reject the plan" in owner
    assert "Edited on Mac" in owner
    assert "uncommitted changes" in owner
    agent = section(html, "waiting-for-agent")
    assert "Fresh idea" in agent
    assert "Go ahead" in agent
    assert "Edited on Mac" not in agent
    assert "run_failed" in section(html, "errors")
    assert "task_held" in section(html, "errors")
    runs = section(html, "runs")
    assert RUN in runs
    assert "failed" in runs
    assert "running" in runs
    modules = section(html, "modules")
    assert "video" in modules
    assert "audio" not in modules  # only modules with problems
    assert "notes" not in modules  # not enabled is the owner's choice, not a problem


def test_dashboard_links_to_ui_pages(ui: TestClient) -> None:
    html = page(ui, "/")

    assert 'href="/ui/tasks/Agent/Tasks/planned.md"' in html
    assert f'href="/ui/runs/{RUN}/log"' in html


def test_dashboard_refreshes_every_15_seconds(ui: TestClient) -> None:
    assert '<meta http-equiv="refresh" content="15">' in page(ui, "/")


@pytest.mark.parametrize(
    ("overrides", "banner"),
    [
        ({"last_poll_at": AT}, "OK"),
        ({"last_poll_at": AT, "paused": True}, "DEGRADED"),
        ({"last_poll_at": AT, "stopped_at": AT}, "DOWN"),
    ],
)
def test_health_banner(tmp_path: Path, overrides: dict[str, object], banner: str) -> None:
    (tmp_path / "state").mkdir()
    write_status(tmp_path / "state", daemon_status(heartbeat_at=AT, **overrides))

    html = page(client(make_settings(tmp_path)), "/")

    assert banner in section(html, "health")
    assert f'class="level {banner.lower()}"' in html


def test_empty_dashboard(tmp_path: Path) -> None:
    html = page(client(make_settings(tmp_path)), "/")

    assert "DOWN" in section(html, "health")
    assert "daemon has not written status.json" in html
    assert "Nothing is running" in section(html, "current-run")
    assert "Nothing waiting" in section(html, "waiting-for-owner")
    assert "No errors" in section(html, "errors")
    assert "No runs" in section(html, "runs")


# --- same data as the API ----------------------------------------------------------------------


def test_dashboard_matches_the_api(ui: TestClient) -> None:
    html = page(ui, "/")
    health = ui.get("/health").json()
    current = ui.get("/runs/current").json()
    pending = ui.get("/tasks/pending").json()

    assert health["level"].upper() in section(html, "health")
    assert f"step {current['step']} of {current['steps']}" in section(html, "current-run")
    owner = section(html, "waiting-for-owner")
    agent = section(html, "waiting-for-agent")
    assert owner.count('class="task"') == len(pending["waiting_for_owner"])
    assert agent.count('class="task"') == len(pending["waiting_for_agent"])


# --- escaping ----------------------------------------------------------------------------------


def test_note_text_is_escaped_on_the_dashboard(ui: TestClient) -> None:
    html = page(ui, "/")

    assert XSS_TITLE not in html
    assert XSS_MESSAGE not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "&lt;img src=x onerror=alert(1)&gt;" in html


def test_note_text_is_escaped_on_the_task_page(ui: TestClient) -> None:
    html = page(ui, "/ui/tasks/Agent/Tasks/failed.md")

    assert XSS_MESSAGE not in html
    assert "&lt;img src=x onerror=alert(1)&gt;" in html
    assert XSS_TITLE not in page(ui, "/ui/tasks/Agent/Tasks/planned.md")


def test_run_log_is_escaped(ui: TestClient) -> None:
    html = page(ui, f"/ui/runs/{RUN}/log")

    assert "<script>evil()</script>" not in html
    assert "&lt;script&gt;evil()&lt;/script&gt;" in html


# --- task and run-log pages --------------------------------------------------------------------


def test_task_page(ui: TestClient) -> None:
    html = page(ui, "/ui/tasks/Agent/Tasks/failed.md")

    assert "Broken run" in html
    assert "failed" in html
    assert "Do something." in html
    assert "<pre" in html
    assert f'href="/ui/runs/{RUN}/log"' in html
    assert 'href="/"' in html


@pytest.mark.parametrize(
    ("path", "status"),
    [
        ("/ui/tasks/Agent/Tasks/../../etc/passwd", 400),
        ("/ui/tasks/KB/x.md", 400),
        ("/ui/tasks/Agent/Tasks/nope.md", 404),
        ("/ui/runs/..%2Fx/log", 400),
        ("/ui/runs/20261208-1100-dddd/log", 404),
    ],
)
def test_bad_ids_give_html_error_pages(ui: TestClient, path: str, status: int) -> None:
    html = page(ui, path, status)

    assert "Traceback" not in html
    assert str(status) in html
    assert 'href="/"' in html


def test_unreadable_note_gives_422_page(ui: TestClient, files: Path) -> None:
    put_note(files / "vault", "Agent/Tasks/broken.md", "not a note\n")

    assert "422" in page(ui, "/ui/tasks/Agent/Tasks/broken.md", 422)


# --- safety ------------------------------------------------------------------------------------


def test_no_external_urls(ui: TestClient) -> None:
    for path in ["/", "/ui/tasks/Agent/Tasks/failed.md", f"/ui/runs/{RUN}/log", "/ui/tasks/KB/x"]:
        html = ui.get(path).text
        assert "http://" not in html, path
        assert "https://" not in html, path


def test_ui_routes_are_get_only(files: Path) -> None:
    methods = route_methods(create_app(make_settings(files)).routes)
    paths = {p for p, _ in methods}

    assert {"/", "/ui/tasks/{task_id:path}", "/ui/runs/{run_id:path}/log"} <= paths
    assert {m for _, m in methods} <= {"GET", "HEAD"}


def test_no_forms_or_buttons(ui: TestClient) -> None:
    for path in ["/", "/ui/tasks/Agent/Tasks/planned.md"]:
        html = ui.get(path).text.lower()
        assert "<form" not in html
        assert "<button" not in html


def test_dashboard_with_unreadable_status_still_renders(tmp_path: Path) -> None:
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "status.json").write_text("{")
    clock = FakeClock()

    html = page(client(make_settings(tmp_path), clock), "/")

    assert "unreadable" in section(html, "health")


# --- humanize_seconds --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("seconds", "text"),
    [
        (None, "—"),
        (0, "0 s"),
        (12.4, "12 s"),
        (59, "59 s"),
        (60, "1 min"),
        (3599, "59 min"),
        (3600, "1 h"),
        (7500, "2 h 5 min"),
    ],
)
def test_humanize_seconds(seconds: float | None, text: str) -> None:
    assert humanize_seconds(seconds) == text


def test_current_run_whose_note_is_gone_shows_the_task_id(tmp_path: Path) -> None:
    (tmp_path / "state").mkdir()
    run = CurrentRun(run_id=LIVE, task_id="Agent/Tasks/gone.md", step=1, steps=1, started_at=AT)
    write_status(tmp_path / "state", daemon_status(current_run=run))

    current = section(page(client(make_settings(tmp_path)), "/"), "current-run")

    assert "Agent/Tasks/gone.md" in current
    assert "step 1 of 1" in current

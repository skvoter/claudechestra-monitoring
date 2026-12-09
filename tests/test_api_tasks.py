"""``/tasks``, ``/tasks/pending`` and ``/tasks/{task_id}`` over a temp vault of real notes."""

from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from claudechestra.models import Event, EventKind
from claudechestra.vault.store import MarkdownTaskReader
from fastapi.testclient import TestClient

from tests.api import client, make_settings
from tests.conftest import note_text, put_note, write_events

T0 = datetime.fromisoformat("2026-12-08T10:00:00+04:00")
PLAN = "\n1. `fake.echo` with `x`\n\n"
RESULT = "\n- Output: `~/AgentOutput/r/out.txt`\n"
NOTES = {
    "Agent/Inbox/a.md": note_text("new", "Inbox task"),
    "Agent/Tasks/b.md": note_text("planned", "Planned task", plan=PLAN),
    "Agent/Tasks/c.md": note_text("approved", "Approved task"),
    "Agent/Tasks/d.md": note_text("approved", "Held task"),
    "Agent/Tasks/e.md": note_text("running", "Running task", run_id="20261208-0950-aaaa"),
    "Agent/Archive/f.md": note_text(
        "done", "Done task", run_id="20261207-1015-a3f9", plan=PLAN, result=RESULT
    ),
    "Agent/Tasks/g.md": note_text("failed", "Failed task", run_id="20261208-0900-bbbb"),
}


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    folder = tmp_path / "vault"
    for i, (rel, text) in enumerate(NOTES.items()):
        put_note(folder, rel, text, mtime=T0 - timedelta(minutes=i))  # a is newest
    put_note(folder, "Agent/Tasks/broken.md", "no frontmatter here\n")
    (tmp_path / "state").mkdir()
    write_events(
        tmp_path / "state",
        date(2026, 12, 8),
        [Event(ts=T0, kind=EventKind.TASK_HELD, task_id="Agent/Tasks/d.md", message="held")],
    )
    return folder


@pytest.fixture
def api(tmp_path: Path, vault: Path) -> TestClient:
    return client(make_settings(tmp_path))


def test_fixture_notes_parse_with_core(vault: Path) -> None:
    reader = MarkdownTaskReader(vault)

    assert {e.task.id for e in reader.list_tasks()} == set(NOTES)
    assert [s.path for s in reader.skipped] == ["Agent/Tasks/broken.md"]


# --- /tasks ------------------------------------------------------------------------------------


def test_tasks_lists_all_newest_first(api: TestClient) -> None:
    data = api.get("/tasks").json()

    assert [t["id"] for t in data["tasks"]] == list(NOTES)
    first = data["tasks"][0]
    assert first == {
        "id": "Agent/Inbox/a.md",
        "title": "Inbox task",
        "status": "new",
        "folder": "inbox",
        "created": first["created"],
        "updated": first["updated"],
        "run_id": None,
    }
    assert datetime.fromisoformat(first["updated"]) == T0
    created = datetime.fromisoformat(first["created"])
    assert created.tzinfo is not None
    assert created.replace(tzinfo=None) == datetime(2026, 12, 5, 21, 10)  # local time kept


def test_tasks_reports_skipped_notes(api: TestClient) -> None:
    skipped = api.get("/tasks").json()["skipped"]

    assert [s["path"] for s in skipped] == ["Agent/Tasks/broken.md"]
    assert skipped[0]["reason"]


def test_tasks_one_status(api: TestClient) -> None:
    ids = [t["id"] for t in api.get("/tasks", params={"status": "approved"}).json()["tasks"]]

    assert ids == ["Agent/Tasks/c.md", "Agent/Tasks/d.md"]


def test_tasks_two_statuses(api: TestClient) -> None:
    data = api.get("/tasks", params=[("status", "done"), ("status", "failed")]).json()

    assert [t["id"] for t in data["tasks"]] == ["Agent/Archive/f.md", "Agent/Tasks/g.md"]


def test_tasks_limit(api: TestClient) -> None:
    data = api.get("/tasks", params={"limit": 2}).json()

    assert [t["id"] for t in data["tasks"]] == ["Agent/Inbox/a.md", "Agent/Tasks/b.md"]


@pytest.mark.parametrize("params", [{"status": "bogus"}, {"limit": 0}])
def test_tasks_bad_query_is_422(api: TestClient, params: dict[str, str | int]) -> None:
    assert api.get("/tasks", params=params).status_code == 422


def test_tasks_without_vault_folders_is_empty(tmp_path: Path) -> None:
    data = client(make_settings(tmp_path)).get("/tasks").json()

    assert data == {"tasks": [], "skipped": []}


# --- /tasks/pending ----------------------------------------------------------------------------


def test_pending_groups(api: TestClient) -> None:
    data = api.get("/tasks/pending").json()

    def summary(group: str) -> list[tuple[str, str]]:
        return [(i["task"]["id"], i["reason"]) for i in data[group]]

    assert summary("waiting_for_agent") == [
        ("Agent/Inbox/a.md", "agent will plan it next cycle"),
        ("Agent/Tasks/c.md", "agent will run it next cycle"),
    ]
    assert summary("waiting_for_owner") == [
        ("Agent/Tasks/b.md", "approve or reject the plan"),
        ("Agent/Tasks/d.md", "uncommitted changes: commit them on the Mac"),
    ]


# --- /tasks/{task_id} --------------------------------------------------------------------------


def test_task_detail(api: TestClient, vault: Path) -> None:
    reader = MarkdownTaskReader(vault)
    response = api.get("/tasks/Agent/Archive/f.md")

    assert response.status_code == 200
    data = response.json()
    assert (data["id"], data["title"], data["status"], data["folder"]) == (
        "Agent/Archive/f.md",
        "Done task",
        "done",
        "archive",
    )
    assert data["body"] == "Do something."
    assert data["plan"] == reader.read_section("Agent/Archive/f.md", "Plan")
    assert data["result"] == reader.read_section("Agent/Archive/f.md", "Result")
    assert "`fake.echo`" in data["plan"]
    assert "out.txt" in data["result"]
    assert data["run_id"] == "20261207-1015-a3f9"
    assert data["log_url"] == "/runs/20261207-1015-a3f9/log"
    assert set(data) >= {"skill_hint", "inputs", "plan_sha", "owner_comment", "created", "updated"}


def test_task_detail_without_run_has_no_log_url(api: TestClient) -> None:
    data = api.get("/tasks/Agent/Inbox/a.md").json()

    assert (data["run_id"], data["log_url"]) == (None, None)


@pytest.mark.parametrize(
    "task_id",
    [
        "Agent/Tasks/../../etc/passwd",
        "Agent/Tasks/%2E%2E/%2E%2E/etc/passwd",
        "Agent/Tasks/sub/x.md",
        "KB/x.md",
        "Agent/Tasks/.hidden.md",
        "Agent/Tasks/x.txt",
    ],
)
def test_task_detail_refuses_ids_outside_task_folders(api: TestClient, task_id: str) -> None:
    assert api.get(f"/tasks/{task_id}").status_code == 400


def test_task_detail_refuses_symlink_out_of_folder(api: TestClient, vault: Path) -> None:
    secret = vault.parent / "secret.md"
    secret.write_text(note_text("new", "Secret"))
    (vault / "Agent/Tasks/link.md").symlink_to(secret)

    assert api.get("/tasks/Agent/Tasks/link.md").status_code == 400


def test_task_detail_missing_is_404(api: TestClient) -> None:
    assert api.get("/tasks/Agent/Tasks/nope.md").status_code == 404


def test_task_detail_unparseable_is_422(api: TestClient) -> None:
    response = api.get("/tasks/Agent/Tasks/broken.md")

    assert response.status_code == 422
    assert response.json()["detail"]


# --- read-only ---------------------------------------------------------------------------------


def snapshot(folder: Path) -> dict[str, tuple[bytes, int]]:
    return {
        str(p.relative_to(folder)): (p.read_bytes(), p.stat().st_mtime_ns)
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def test_endpoints_never_change_the_vault(api: TestClient, vault: Path) -> None:
    before = snapshot(vault)
    dirs = sorted(p for p in vault.rglob("*") if p.is_dir())

    for path in [
        "/tasks",
        "/tasks?status=planned",
        "/tasks/pending",
        "/tasks/Agent/Archive/f.md",
        "/tasks/Agent/Tasks/broken.md",
        "/tasks/Agent/Tasks/nope.md",
    ]:
        api.get(path)

    assert snapshot(vault) == before
    assert sorted(p for p in vault.rglob("*") if p.is_dir()) == dirs


# --- day folders (core 0.1.2+) -----------------------------------------------------------------

DAY_TASK = "Agent/Tasks/2026-12-09/0007-20261209-1210-backup-photos.md"
DAY_ARCHIVED = "Agent/Archive/2026-12-08/0006-20261208-0900-old-task.md"


def test_day_folder_tasks_are_listed_and_read(tmp_path: Path) -> None:
    folder = tmp_path / "vault"
    put_note(folder, DAY_TASK, note_text("planned", "Backup photos", plan=PLAN), mtime=T0)
    put_note(
        folder,
        DAY_ARCHIVED,
        note_text("done", "Old task", run_id="20261208-0900-cccc", plan=PLAN, result=RESULT),
        mtime=T0 - timedelta(minutes=1),
    )
    (tmp_path / "state").mkdir()
    api = client(make_settings(tmp_path))

    assert [t["id"] for t in api.get("/tasks").json()["tasks"]] == [DAY_TASK, DAY_ARCHIVED]
    for task_id, folder_name in [(DAY_TASK, "tasks"), (DAY_ARCHIVED, "archive")]:
        response = api.get(f"/tasks/{task_id}")
        assert response.status_code == 200, response.text
        assert (response.json()["id"], response.json()["folder"]) == (task_id, folder_name)
    waiting = api.get("/tasks/pending").json()["waiting_for_owner"]
    assert [(i["task"]["id"], i["reason"]) for i in waiting] == [
        (DAY_TASK, "approve or reject the plan")
    ]

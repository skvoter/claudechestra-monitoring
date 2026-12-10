"""Phase 1b "done when": the API reports what a real, running core daemon is doing.

The real core daemon (``build_daemon``) works on a temp git vault (bare remote, "mac" clone for
the daemon, "phone" clone for the owner) and writes ``status.json`` and the event log to a temp
state dir; the real API reads them through a ``TestClient`` with the real clock and the real
process check. Only the planner is fake (plans by task title) and the skills come from a demo
module in this folder, run by core's real runner in a child process.

This drives core's composition root (``build_daemon``, ``RunDeps``, ``Daemon``), which is not a
declared public API of core. That is accepted for an acceptance test: if those change in a later
core version, this test is where we find out.
"""

import re
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import timedelta
from importlib.metadata import EntryPoint
from pathlib import Path
from typing import Any

import pytest
from claudechestra.daemon import Daemon, RunDeps, build_daemon
from claudechestra.interfaces import Skill
from claudechestra.models import STATUS_FILE, DaemonStatus, Plan, Step, Task, TaskStatus
from claudechestra.modules.loader import ENTRY_POINT_GROUP
from claudechestra.vault.note import parse_note, set_fields
from fastapi.testclient import TestClient

from claudechestra_monitoring.app import create_app
from claudechestra_monitoring.settings import Settings, load_settings
from tests.api import FakeClock
from tests.integration.demo_module.skills import RELEASE, STARTED
from tests.integration.gitvault import Vaults, make_vaults, needs_git, phone_push, phone_read

pytestmark = [pytest.mark.integration, needs_git]

DEMO = EntryPoint(
    name="demo", value="tests.integration.demo_module:module", group=ENTRY_POINT_GROUP
)
TITLES = {"block": "Block", "fail": "Fail", "plan-only": "Plan only", "unplannable": "Unplannable"}
"""Note file name -> title; the planner plans by title."""
SLUGS = {title: name for name, title in TITLES.items()}
TASK_ID = re.compile(r"Agent/Tasks/\d{4}-\d{2}-\d{2}/\d{4}-20261208-0900-(?P<slug>[a-z-]+)\.md")
"""Core 0.1.2+ files a picked-up note under its pickup day: number, created time, slug."""
WAIT_S = 15.0


def note(title: str) -> str:
    return (
        "---\nstatus: new\ncreated: 2026-12-08T09:00\nrun_id:\nplan_sha:\n---\n"
        f"# {title}\n\n{title}, please.\n"
    )


class TitlePlanner:
    """One step per task: "Fail" fails, anything else waits to be released; "Unplannable" raises."""

    def __init__(self, output_root: Path) -> None:
        self._output_root = output_root

    def plan(self, task: Task, skills: Sequence[Skill], run_id: str) -> Plan:
        if task.title == "Unplannable":
            raise RuntimeError("cannot plan this")
        if task.title == "Fail":
            step = Step(skill="demo.fail", inputs={}, outputs=[], commands=[], risk="write")
        else:
            started = str(self._output_root / run_id / STARTED)
            step = Step(skill="demo.wait", inputs={}, outputs=[started], commands=[], risk="write")
        return Plan(steps=[step], summary=f"{task.title}.", run_id=run_id)


class TitleNamer:
    """Slugs a task by its inbox file name, so ids are predictable and nothing calls Claude."""

    def suggest_slug(self, title: str, body: str) -> str:
        return SLUGS[title]


class NoSecrets:
    """The planner is injected, so the daemon never asks for the API key."""

    def get(self, name: str) -> str | None:
        return None


def wait_for(condition: Callable[[], bool], what: str) -> None:
    deadline = time.monotonic() + WAIT_S
    while not condition():
        assert time.monotonic() < deadline, f"timed out waiting for {what}"
        time.sleep(0.05)


@dataclass
class Phase1b:
    vaults: Vaults
    settings: Settings
    daemon: Daemon
    api: TestClient

    @property
    def output_root(self) -> Path:
        return self.settings.core.output_root

    def status(self) -> DaemonStatus:
        path = self.settings.core.state_dir / STATUS_FILE
        return DaemonStatus.model_validate_json(path.read_text())

    def get(self, url: str) -> Any:
        response = self.api.get(url)
        assert response.status_code == 200, response.text
        return response.json()

    def health(self) -> tuple[str, list[str]]:
        body = self.get("/health")
        return body["level"], body["reasons"]

    def waiting_for_owner(self) -> set[str]:
        return {item["task"]["id"] for item in self.get("/tasks/pending")["waiting_for_owner"]}

    def run_status(self, task_id: str) -> str:
        found = [r["status"] for r in self.get("/runs")["runs"] if r["task_id"] == task_id]
        assert len(found) == 1, (task_id, found)
        return str(found[0])

    def approve(self, task_id: str) -> str:
        """The owner approves the plan on the phone; returns the task's run id."""
        planned = phone_read(self.vaults, task_id)
        task = parse_note(task_id, planned)
        assert task.status is TaskStatus.PLANNED
        assert task.run_id is not None
        phone_push(self.vaults, task_id, set_fields(planned, status=TaskStatus.APPROVED))
        return task.run_id


@pytest.fixture
def phase1b(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Phase1b]:
    vaults = make_vaults(tmp_path, monkeypatch)
    inputs = tmp_path / "Inputs"
    inputs.mkdir()
    config = tmp_path / "config.toml"
    config.write_text(
        f'vault = "{vaults.mac}"\n'
        f'state_dir = "{tmp_path / "state"}"\n'
        f'output_root = "{tmp_path / "AgentOutput"}"\n'
        f'allowed_inputs = ["{inputs}"]\n'
        'enabled_modules = ["demo"]\n'
    )
    settings = load_settings(config, tmp_path)
    deps = RunDeps(
        config_path=config,
        home=tmp_path,
        secrets=NoSecrets(),
        entry_points=[DEMO],
        env={},
        which=lambda name: None,
        planner=TitlePlanner(settings.core.output_root),
        namer=TitleNamer(),
        log_file=tmp_path / "logs" / "core.log",
    )
    daemon = build_daemon(settings.core, deps)
    with TestClient(create_app(settings)) as api:
        yield Phase1b(vaults, settings, daemon, api)


def test_monitoring_follows_a_running_daemon(phase1b: Phase1b) -> None:
    # 1. The owner adds four tasks on the phone; one cycle plans three, planning one fails.
    for name, title in TITLES.items():
        phone_push(phase1b.vaults, f"Agent/Inbox/{name}.md", note(title))
    phase1b.daemon.startup()
    phase1b.daemon.run_cycle()

    ids = {t["title"]: t["id"] for t in phase1b.get("/tasks")["tasks"]}
    for title, task_id in ids.items():
        match = TASK_ID.fullmatch(task_id)
        assert match is not None, task_id
        assert match["slug"] == SLUGS[title]
    block, fail, plan_only, unplannable = (ids[title] for title in TITLES.values())

    pending = phase1b.get("/tasks/pending")
    assert pending["waiting_for_agent"] == []
    assert {item["task"]["id"]: item["reason"] for item in pending["waiting_for_owner"]} == {
        block: "approve or reject the plan",
        fail: "approve or reject the plan",
        plan_only: "approve or reject the plan",
        unplannable: "planning failed: edit the note to retry",
    }
    errors = phase1b.get("/errors")["events"]
    assert [(e["task_id"], e["kind"]) for e in errors] == [(unplannable, "planner_error")]
    assert phase1b.health() == ("ok", [])

    # 2. "Fail" is approved and its run fails: an error, a failed run, health still ok.
    phase1b.approve(fail)
    phase1b.daemon.run_cycle()

    errors = phase1b.get("/errors")["events"]
    assert [e["kind"] for e in errors if e["task_id"] == fail] == ["run_failed"]
    assert phase1b.run_status(fail) == "failed"
    assert phase1b.health() == ("ok", [])
    assert {plan_only, unplannable} <= phase1b.waiting_for_owner()

    # 3. "Block" is approved; its run is observed mid-step, then released.
    run_id = phase1b.approve(block)
    output_dir = phase1b.output_root / run_id
    with ThreadPoolExecutor(max_workers=1) as pool:
        cycle = pool.submit(phase1b.daemon.run_cycle)
        wait_for((output_dir / STARTED).exists, "the block run to start its step")

        current = phase1b.get("/runs/current")
        assert (current["task_id"], current["run_id"]) == (block, run_id)
        assert (current["step"], current["steps"]) == (1, 1)
        assert phase1b.health() == ("ok", [])
        assert phase1b.run_status(block) == "running"
        assert {plan_only, unplannable} <= phase1b.waiting_for_owner()

        (output_dir / RELEASE).write_text("")
        cycle.result(timeout=WAIT_S)

    assert phase1b.get("/runs/current") is None
    assert phase1b.run_status(block) == "done"
    assert phase1b.waiting_for_owner() == {plan_only, unplannable}

    # 4. The real loop runs a cycle, then stops cleanly: health is down, "stopped".
    last_poll = phase1b.status().last_poll_at
    stop = threading.Event()
    loop = threading.Thread(target=phase1b.daemon.run_forever, args=(stop,))
    loop.start()
    try:
        wait_for(lambda: phase1b.status().last_poll_at != last_poll, "a cycle of the loop")
        assert phase1b.health() == ("ok", [])
    finally:
        stop.set()
        loop.join(WAIT_S)
    assert not loop.is_alive()

    level, reasons = phase1b.health()
    assert level == "down"
    assert "stopped" in reasons
    assert phase1b.waiting_for_owner() == {plan_only, unplannable}


def test_crashed_daemon_is_down(phase1b: Phase1b) -> None:
    """No clean stop: the process is gone and the heartbeat is older than 3 poll intervals."""
    phase1b.daemon.startup()
    phase1b.daemon.run_cycle()
    status = phase1b.status()
    interval = phase1b.settings.core.poll_interval_s
    clock = FakeClock(status.heartbeat_at + timedelta(seconds=3 * interval + 1))
    app = create_app(phase1b.settings, clock=clock, pid_alive=lambda pid: False)

    with TestClient(app) as api:
        body = api.get("/health").json()

    stale = 3 * interval + 1
    assert body["level"] == "down"
    assert body["reasons"] == [
        f"process {status.pid} is not running",
        f"no heartbeat for {stale}s",
        f"no poll cycle for {stale}s",  # the last cycle beat at the same moment
    ]

"""Helpers for API tests: settings over ``tmp_path``, a fake clock and a ``TestClient``."""

from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from claudechestra_monitoring.app import create_app
from claudechestra_monitoring.settings import Settings, load_settings
from tests.conftest import AT


class FakeClock:
    def __init__(self, now: datetime = AT) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


def make_settings(tmp_path: Path, extra: str = "") -> Settings:
    """Settings with the vault at ``tmp_path/vault`` and the state dir at ``tmp_path/state``."""
    config = tmp_path / "config.toml"
    config.write_text(
        f'vault = "{tmp_path / "vault"}"\nstate_dir = "{tmp_path / "state"}"\n{extra}',
        encoding="utf-8",
    )
    return load_settings(config, tmp_path / "home")


def client(
    settings: Settings,
    clock: Callable[[], datetime] | None = None,
    pid_alive: Callable[[int], bool] = lambda pid: True,
) -> TestClient:
    return TestClient(create_app(settings, clock=clock or FakeClock(), pid_alive=pid_alive))

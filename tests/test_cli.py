import signal
from pathlib import Path

import pytest
import uvicorn
from typer.testing import CliRunner, Result

from claudechestra_monitoring import __version__
from claudechestra_monitoring.cli import ServeDeps, app

runner = CliRunner()


def test_version_flag_prints_version() -> None:
    result = runner.invoke(app, ["--version"])

    assert result.exit_code == 0
    assert result.output.strip() == f"claudechestra-monitoring {__version__}"


def test_no_args_shows_help() -> None:
    result = runner.invoke(app, [])

    assert result.exit_code == 0
    assert "Usage" in result.output


# --- serve -------------------------------------------------------------------------------------


def write_config(tmp_path: Path, extra: str = "") -> Path:
    path = tmp_path / "config.toml"
    path.write_text(f'vault = "{tmp_path / "vault"}"\nstate_dir = "{tmp_path / "state"}"\n{extra}')
    return path


class FakeServe:
    """Records the server ``serve`` would run, without binding a port."""

    def __init__(self) -> None:
        self.servers: list[uvicorn.Server] = []

    def __call__(self, server: uvicorn.Server) -> None:
        self.servers.append(server)


@pytest.fixture(autouse=True)
def _restore_logging(clean_loggers: None) -> None:
    """``serve`` configures logging; undo it after each test."""


def serve(tmp_path: Path, *args: str) -> tuple[Result, FakeServe]:
    fake = FakeServe()
    deps = ServeDeps(home=tmp_path / "home", log_file=tmp_path / "logs" / "m.log", run_server=fake)
    result = runner.invoke(app, ["serve", *args], obj=deps)
    return result, fake


def test_serve_runs_server_with_config(tmp_path: Path) -> None:
    config = write_config(tmp_path, "[monitoring]\nport = 9555\n")

    result, fake = serve(tmp_path, "--config", str(config))

    assert result.exit_code == 0, result.output
    [server] = fake.servers
    assert (server.config.host, server.config.port) == ("127.0.0.1", 9555)
    assert (tmp_path / "logs" / "m.log").exists()


def test_serve_missing_config_exits_1(tmp_path: Path) -> None:
    result, fake = serve(tmp_path, "--config", str(tmp_path / "missing.toml"))

    assert result.exit_code == 1
    assert "claudechestra-monitoring serve:" in result.stderr
    assert "cannot read config" in result.stderr
    assert fake.servers == []


def test_serve_unknown_monitoring_key_exits_1(tmp_path: Path) -> None:
    config = write_config(tmp_path, "[monitoring]\nprot = 1\n")

    result, _ = serve(tmp_path, "--config", str(config))

    assert result.exit_code == 1
    assert "monitoring.prot" in result.stderr


def test_serve_refuses_non_loopback_host(tmp_path: Path) -> None:
    config = write_config(tmp_path, '[monitoring]\nhost = "0.0.0.0"\n')

    result, fake = serve(tmp_path, "--config", str(config))

    assert result.exit_code == 1
    assert "loopback" in result.stderr
    assert fake.servers == []


def test_serve_defaults_to_the_users_config(tmp_path: Path) -> None:
    folder = tmp_path / "home" / ".config" / "claudechestra"
    folder.mkdir(parents=True)
    write_config(folder)

    result, fake = serve(tmp_path)

    assert result.exit_code == 0, result.output
    assert len(fake.servers) == 1


def test_help_lists_serve() -> None:
    assert "serve" in runner.invoke(app, ["--help"]).output


def test_default_deps_point_at_the_users_home() -> None:
    deps = ServeDeps.from_environment()

    assert deps.home == Path.home()
    assert deps.log_file == Path.home() / "Library/Logs/claudechestra/monitoring.log"


def test_default_runner_runs_the_server(tmp_path: Path) -> None:
    calls: list[str] = []

    class RecordingServer(uvicorn.Server):
        def run(self, sockets: object = None) -> None:
            calls.append("run")

    server = RecordingServer(uvicorn.Config(lambda: None))
    saved = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGINT)}
    try:
        ServeDeps(home=tmp_path, log_file=tmp_path / "m.log").run_server(server)

        assert calls == ["run"]
        with pytest.raises(SystemExit) as stop:
            signal.raise_signal(signal.SIGTERM)  # what uvicorn does after shutting down
        assert stop.value.code == 0
    finally:
        for s, handler in saved.items():
            signal.signal(s, handler)

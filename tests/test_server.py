"""``server``: loopback-only binding, logging, and the uvicorn server built from settings."""

import logging
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import pytest

from claudechestra_monitoring.server import (
    HANDLER_NAME,
    NonLoopbackHostError,
    build_server,
    configure_logging,
    is_loopback,
)
from tests.api import make_settings


@pytest.mark.parametrize("host", ["127.0.0.1", "127.0.0.2", "::1", "localhost", "LOCALHOST"])
def test_loopback_hosts_allowed(host: str) -> None:
    assert is_loopback(host)


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.1.5", "example.com", "", "10.0.0.1"])
def test_other_hosts_refused(host: str) -> None:
    assert not is_loopback(host)


def test_build_server_uses_settings(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, '[monitoring]\nhost = "127.0.0.2"\nport = 9123\n')

    server = build_server(settings)

    assert (server.config.host, server.config.port) == ("127.0.0.2", 9123)
    assert server.config.access_log is False
    assert server.config.log_config is None


def test_build_server_refuses_non_loopback(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, '[monitoring]\nhost = "0.0.0.0"\n')

    with pytest.raises(NonLoopbackHostError, match=r"0\.0\.0\.0.*loopback"):
        build_server(settings)


def test_configure_logging_writes_file(tmp_path: Path, clean_loggers: None) -> None:
    log_file = tmp_path / "logs" / "monitoring.log"

    configure_logging(log_file, stderr=False)
    logging.getLogger("claudechestra_monitoring.x").info("hello")
    logging.getLogger("uvicorn.error").error("bind failed")
    for h in logging.getLogger("claudechestra_monitoring").handlers:
        h.flush()

    text = log_file.read_text()
    assert "INFO claudechestra_monitoring.x: hello" in text
    assert "ERROR uvicorn.error: bind failed" in text


def test_configure_logging_twice_adds_no_duplicates(tmp_path: Path, clean_loggers: None) -> None:
    log_file = tmp_path / "monitoring.log"

    configure_logging(log_file, stderr=True)
    configure_logging(log_file, stderr=True)

    for name in ("claudechestra_monitoring", "uvicorn.error"):
        ours = [h for h in logging.getLogger(name).handlers if h.get_name() == HANDLER_NAME]
        assert len(ours) == 2, name  # the file and stderr, once


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port: int = s.getsockname()[1]
        return port


@pytest.mark.integration
def test_real_server_serves_health_and_stops(tmp_path: Path) -> None:
    port = free_port()
    server = build_server(make_settings(tmp_path, f"[monitoring]\nport = {port}\n"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started:
            assert time.monotonic() < deadline, "server did not start"
            time.sleep(0.05)

        response = httpx.get(f"http://127.0.0.1:{port}/health")

        assert response.status_code == 200
        assert response.json()["level"] == "down"
    finally:
        server.should_exit = True
        thread.join(5)
    assert not thread.is_alive()


@pytest.mark.integration
@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT])
def test_serve_exits_0_on_stop_signal(tmp_path: Path, sig: signal.Signals) -> None:
    """launchd restarts a non-zero exit (KeepAlive SuccessfulExit=false): a stop must exit 0."""
    script = Path(sys.executable).parent / "claudechestra-monitoring"
    port = free_port()
    config = tmp_path / "config.toml"
    config.write_text(
        f'vault = "{tmp_path / "vault"}"\nstate_dir = "{tmp_path / "state"}"\n'
        f"[monitoring]\nport = {port}\n"
    )
    proc = subprocess.Popen(
        [str(script), "serve", "--config", str(config)],
        env={**os.environ, "HOME": str(tmp_path)},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 15
        while True:
            assert time.monotonic() < deadline, "server did not start"
            try:
                httpx.get(f"http://127.0.0.1:{port}/health")
                break
            except httpx.TransportError:
                time.sleep(0.1)

        proc.send_signal(sig)

        assert proc.wait(10) == 0
    finally:
        proc.kill()

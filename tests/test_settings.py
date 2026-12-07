"""``load_settings``: core's config plus a validated ``[monitoring]`` section."""

from pathlib import Path

import pytest
from claudechestra.config import ConfigError

from claudechestra_monitoring.settings import MonitoringSettings, load_settings


@pytest.fixture
def home(tmp_path: Path) -> Path:
    return tmp_path / "home"


def write_config(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "config.toml"
    path.write_text('vault = "~/Vault"\n' + text, encoding="utf-8")
    return path


def test_defaults_when_no_monitoring_section(tmp_path: Path, home: Path) -> None:
    settings = load_settings(write_config(tmp_path, ""), home)

    assert settings.monitoring == MonitoringSettings(host="127.0.0.1", port=8765)


def test_values_from_monitoring_section(tmp_path: Path, home: Path) -> None:
    path = write_config(tmp_path, '[monitoring]\nhost = "127.0.0.2"\nport = 9000\n')

    settings = load_settings(path, home)

    assert (settings.monitoring.host, settings.monitoring.port) == ("127.0.0.2", 9000)


def test_non_loopback_host_is_accepted_here(tmp_path: Path, home: Path) -> None:
    path = write_config(tmp_path, '[monitoring]\nhost = "0.0.0.0"\n')

    assert load_settings(path, home).monitoring.host == "0.0.0.0"


def test_unknown_monitoring_key_is_an_error(tmp_path: Path, home: Path) -> None:
    path = write_config(tmp_path, "[monitoring]\nprot = 9000\n")

    with pytest.raises(ConfigError, match=r"monitoring\.prot"):
        load_settings(path, home)


@pytest.mark.parametrize("port", ["0", "65536", '"http"'])
def test_bad_port_is_an_error(tmp_path: Path, home: Path, port: str) -> None:
    path = write_config(tmp_path, f"[monitoring]\nport = {port}\n")

    with pytest.raises(ConfigError, match=r"monitoring\.port"):
        load_settings(path, home)


def test_error_names_the_config_file(tmp_path: Path, home: Path) -> None:
    path = write_config(tmp_path, "[monitoring]\nport = 0\n")

    with pytest.raises(ConfigError, match=str(path)):
        load_settings(path, home)


def test_core_keys_come_through(tmp_path: Path, home: Path) -> None:
    path = write_config(
        tmp_path, 'state_dir = "~/state"\npoll_interval_s = 30\nrun_timeout_s = 600\n'
    )

    core = load_settings(path, home).core

    assert core.vault == home / "Vault"
    assert core.state_dir == home / "state"
    assert (core.poll_interval_s, core.run_timeout_s) == (30, 600)


def test_core_errors_surface(tmp_path: Path, home: Path) -> None:
    with pytest.raises(ConfigError, match="cannot read config"):
        load_settings(tmp_path / "missing.toml", home)
    with pytest.raises(ConfigError, match="secrets are not allowed"):
        load_settings(write_config(tmp_path, '[monitoring]\napi_token = "x"\n'), home)

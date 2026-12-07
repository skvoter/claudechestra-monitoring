from typer.testing import CliRunner

from claudechestra_monitoring import __version__
from claudechestra_monitoring.cli import app

runner = CliRunner()


def test_version_flag_prints_version() -> None:
    result = runner.invoke(app, ["--version"])

    assert result.exit_code == 0
    assert result.output.strip() == f"claudechestra-monitoring {__version__}"


def test_no_args_shows_help() -> None:
    result = runner.invoke(app, [])

    assert result.exit_code == 0
    assert "Usage" in result.output

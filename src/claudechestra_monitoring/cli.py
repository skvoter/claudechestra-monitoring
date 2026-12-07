"""Command-line interface: ``claudechestra-monitoring serve`` and ``--version``."""

import signal
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import FrameType
from typing import Annotated

import typer
import uvicorn
from claudechestra.config import ConfigError, default_config_path

from claudechestra_monitoring import __version__
from claudechestra_monitoring.server import (
    LOG_FILE,
    NonLoopbackHostError,
    build_server,
    configure_logging,
)
from claudechestra_monitoring.settings import load_settings

app = typer.Typer()


def _exit_cleanly(signum: int, frame: FrameType | None) -> None:
    raise SystemExit(0)


def _run(server: uvicorn.Server) -> None:
    """Run until SIGTERM or Ctrl-C, then exit 0.

    uvicorn shuts down on these signals and then re-raises them to the handler it found. With the
    default handler the process would die by the signal, which launchd counts as a failure and
    restarts (``KeepAlive`` ``SuccessfulExit = false``); a stop is not a failure.
    """
    signal.signal(signal.SIGTERM, _exit_cleanly)
    signal.signal(signal.SIGINT, _exit_cleanly)
    server.run()


@dataclass(frozen=True)
class ServeDeps:
    """What ``serve`` takes from the machine; tests pass their own through ``ctx.obj``."""

    home: Path
    log_file: Path
    run_server: Callable[[uvicorn.Server], None] = _run

    @classmethod
    def from_environment(cls) -> "ServeDeps":
        home = Path.home()
        return cls(home=home, log_file=home / LOG_FILE)


def _print_version(value: bool) -> None:
    if value:
        typer.echo(f"claudechestra-monitoring {__version__}")
        raise typer.Exit()


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_print_version,
            is_eager=True,
            help="Show the version and exit.",
        ),
    ] = False,
) -> None:
    """Claudechestra monitoring: read-only status API and dashboard."""
    if ctx.invoked_subcommand is None:
        typer.echo(ctx.get_help())


@app.command()
def serve(
    ctx: typer.Context,
    config: Annotated[
        Path | None,
        typer.Option(
            "--config",
            help="Config file to use instead of ~/.config/claudechestra/config.toml.",
        ),
    ] = None,
) -> None:
    """Serve the API and dashboard on [monitoring] host:port (127.0.0.1:8765) until stopped."""
    deps = ctx.obj if isinstance(ctx.obj, ServeDeps) else ServeDeps.from_environment()
    path = config or default_config_path(deps.home)
    try:
        settings = load_settings(path, deps.home)
        server = build_server(settings)
    except (ConfigError, NonLoopbackHostError) as e:
        typer.echo(f"claudechestra-monitoring serve: {e}", err=True)
        raise typer.Exit(1) from None
    configure_logging(deps.log_file, stderr=sys.stderr.isatty())
    deps.run_server(server)

"""Command-line interface."""

from typing import Annotated

import typer

from claudechestra_monitoring import __version__

app = typer.Typer()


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

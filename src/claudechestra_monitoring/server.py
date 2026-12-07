"""Run the app with uvicorn, in-process: loopback-only binding and logging.

v1 serves the Mac only. A host that is not a loopback address is refused at start, so a typo or a
copied config can't expose vault contents on the network; opening it up needs a decision
(``specs/decisions.md``, open question 10).
"""

import ipaddress
import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

import uvicorn
from claudechestra.daemon import LOG_BACKUPS, LOG_FORMAT, LOG_MAX_BYTES

from claudechestra_monitoring.app import create_app
from claudechestra_monitoring.settings import Settings

LOG_FILE = Path("Library/Logs/claudechestra/monitoring.log")
"""Relative to the home folder; core's ``core.log`` sits next to it."""
_LOGGERS = ("claudechestra_monitoring", "uvicorn.error")
HANDLER_NAME = "claudechestra-monitoring"


class NonLoopbackHostError(ValueError):
    """``[monitoring] host`` is not a loopback address."""


def is_loopback(host: str) -> bool:
    if host.casefold() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def configure_logging(log_file: Path, *, stderr: bool) -> None:
    """Log the app and uvicorn's errors to a rotating file (and stderr). Safe to call again."""
    log_file.parent.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [
        RotatingFileHandler(
            log_file, maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUPS, encoding="utf-8"
        )
    ]
    if stderr:
        handlers.append(logging.StreamHandler(sys.stderr))
    formatter = logging.Formatter(LOG_FORMAT)
    for handler in handlers:
        handler.set_name(HANDLER_NAME)
        handler.setFormatter(formatter)
    for name in _LOGGERS:
        logger = logging.getLogger(name)
        logger.setLevel(logging.INFO)
        for old in [h for h in logger.handlers if h.get_name() == HANDLER_NAME]:
            logger.removeHandler(old)
            old.close()
        for handler in handlers:
            logger.addHandler(handler)


def build_server(settings: Settings) -> uvicorn.Server:
    host, port = settings.monitoring.host, settings.monitoring.port
    if not is_loopback(host):
        raise NonLoopbackHostError(
            f"host {host!r} is not a loopback address; v1 serves this Mac only "
            "(use 127.0.0.1, ::1 or localhost)"
        )
    config = uvicorn.Config(
        create_app(settings),
        host=host,
        port=port,
        access_log=False,
        log_config=None,
    )
    return uvicorn.Server(config)

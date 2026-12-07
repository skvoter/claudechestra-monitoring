"""Settings: core's ``config.toml`` plus the ``[monitoring]`` section, validated here.

Core passes ``[monitoring]`` through untouched (core task 024); monitoring owns its keys. The rest
of the app gets a ``Settings`` and never reads TOML itself.
"""

from dataclasses import dataclass
from pathlib import Path

from claudechestra.config import ConfigError, CoreConfig, load_config
from pydantic import BaseModel, ConfigDict, Field, ValidationError

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765  # [Guess]


class MonitoringSettings(BaseModel):
    """The ``[monitoring]`` section of ``config.toml``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    host: str = DEFAULT_HOST
    port: int = Field(default=DEFAULT_PORT, ge=1, le=65535)


@dataclass(frozen=True)
class Settings:
    core: CoreConfig
    monitoring: MonitoringSettings


def load_settings(path: Path, home: Path) -> Settings:
    """Read the config file; raise core's ``ConfigError`` (``path: loc: msg``) on any problem."""
    core = load_config(path, home)
    try:
        monitoring = MonitoringSettings.model_validate(core.monitoring)
    except ValidationError as e:
        problems = "; ".join(
            f"monitoring.{'.'.join(str(part) for part in err['loc'])}: {err['msg']}"
            for err in e.errors()
        )
        raise ConfigError(f"{path}: {problems}") from e
    return Settings(core=core, monitoring=monitoring)

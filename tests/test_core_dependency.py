"""The core monitoring is built against: the pinned tag, and core facts monitoring relies on."""

from pathlib import Path

import claudechestra
from claudechestra.config import CoreConfig
from claudechestra.modules.loader import discover, load_modules

from claudechestra_monitoring.health import NOT_ENABLED


def test_core_is_v0_1_1() -> None:
    # Fails if uv.lock drifts from the pin in pyproject.toml.
    assert claudechestra.__version__ == "0.1.1"


def test_not_enabled_reason_matches_core(tmp_path: Path) -> None:
    # Core's built-in `notes` module, installed but not enabled: its only problem is the reason
    # monitoring treats as an owner choice. Fails if core rewords it.
    eps = [ep for ep in discover() if ep.name == "notes"]
    config = CoreConfig(vault=tmp_path, enabled_modules=[])

    report = load_modules(eps, claudechestra.__version__, config, env={})

    assert [(m.id, m.state, m.problems) for m in report.modules] == [
        ("notes", "disabled", (NOT_ENABLED,))
    ]

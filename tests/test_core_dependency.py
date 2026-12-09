"""The core monitoring is built against (core's latest release, locked in uv.lock), and core facts
monitoring relies on."""

from pathlib import Path

import claudechestra
from claudechestra.config import CoreConfig
from claudechestra.modules.loader import discover, load_modules
from packaging.specifiers import SpecifierSet
from packaging.version import Version

from claudechestra_monitoring.health import NOT_ENABLED


# The core releases monitoring supports. 0.1.2 is the first with day-folder task notes; a 0.x
# minor bump may break monitoring, so `make upgrade-core` to 0.2 fails here until it is reviewed.
SUPPORTED_CORE = ">=0.1.2,<0.2"


def test_core_is_a_supported_release() -> None:
    version = Version(claudechestra.__version__)

    assert not version.is_prerelease, f"core {version} is not a release (lock points off main?)"
    assert version in SpecifierSet(SUPPORTED_CORE), f"core {version} not in {SUPPORTED_CORE}"


def test_not_enabled_reason_matches_core(tmp_path: Path) -> None:
    # Core's built-in `notes` module, installed but not enabled: its only problem is the reason
    # monitoring treats as an owner choice. Fails if core rewords it.
    eps = [ep for ep in discover() if ep.name == "notes"]
    config = CoreConfig(vault=tmp_path, enabled_modules=[])

    report = load_modules(eps, claudechestra.__version__, config, env={})

    assert [(m.id, m.state, m.problems) for m in report.modules] == [
        ("notes", "disabled", (NOT_ENABLED,))
    ]

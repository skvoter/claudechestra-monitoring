"""The launchd plist template (deploy/) is a valid plist with the agreed keys."""

import plistlib
from pathlib import Path
from typing import Any

PLIST = Path(__file__).resolve().parents[1] / "deploy" / "com.claudechestra.monitoring.plist"


def load(text: str | None = None) -> dict[str, Any]:
    data = plistlib.loads((text or PLIST.read_text()).encode())
    assert isinstance(data, dict)
    return data


def test_plist_keys() -> None:
    data = load()

    assert data["Label"] == "com.claudechestra.monitoring"
    assert data["Label"] != "com.claudechestra.core"
    assert data["ProgramArguments"][-1] == "serve"
    assert data["RunAtLoad"] is True
    assert data["KeepAlive"] == {"SuccessfulExit": False}
    assert data["ThrottleInterval"] == 60
    assert data["ProcessType"] == "Background"


def test_rendered_plist_has_absolute_paths_only() -> None:
    rendered = (
        PLIST.read_text()
        .replace("__HOME__", "/Users/me")
        .replace("__MONITORING__", "/Users/me/monitoring")
    )

    data = load(rendered)

    assert "__" not in rendered
    assert data["ProgramArguments"][0] == "/Users/me/monitoring/.venv/bin/claudechestra-monitoring"
    for key in ("StandardOutPath", "StandardErrorPath"):
        assert data[key] == "/Users/me/Library/Logs/claudechestra/monitoring-launchd.log"


def test_readme_installs_and_uninstalls_this_label() -> None:
    readme = (PLIST.parent / "README.md").read_text()

    assert "launchctl bootstrap gui/$(id -u)" in readme
    assert "launchctl bootout gui/$(id -u)/com.claudechestra.monitoring" in readme

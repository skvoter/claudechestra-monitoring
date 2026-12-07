"""The core monitoring is built against: the pinned tag, and core facts monitoring relies on."""

import claudechestra


def test_core_is_v0_1_1() -> None:
    # Fails if uv.lock drifts from the pin in pyproject.toml.
    assert claudechestra.__version__ == "0.1.1"

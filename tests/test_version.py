import importlib.metadata

import claudechestra_monitoring


def test_version_matches_package_metadata() -> None:
    assert claudechestra_monitoring.__version__ == importlib.metadata.version(
        "claudechestra-monitoring"
    )
    assert claudechestra_monitoring.__version__

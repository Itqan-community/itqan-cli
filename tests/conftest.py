import pytest


@pytest.fixture(autouse=True)
def isolated_config_dir(tmp_path_factory, monkeypatch):
    """Keep `quran-pm login` credentials and QURAN_PM_* settings from the developer's
    machine out of every test."""
    monkeypatch.setenv("QURAN_PM_CONFIG_DIR", str(tmp_path_factory.mktemp("quran-pm-config")))
    # Every setting under its new and its old (itqan-cli) name.
    for prefix in ("QURAN_PM_", "ITQAN_"):
        for name in ("API_KEY", "REGISTRY_URL", "NO_TELEMETRY", "NO_UPDATE_NOTICE"):
            monkeypatch.delenv(prefix + name, raising=False)
    monkeypatch.delenv("ITQAN_CONFIG_DIR", raising=False)
    # The opt-out variable, so the usage-header tests see the default.
    monkeypatch.delenv("DO_NOT_TRACK", raising=False)

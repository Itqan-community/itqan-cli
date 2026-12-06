"""The CLI's command names."""

from importlib.metadata import entry_points


def test_console_scripts_where_installed_should_offer_itqan_and_itqan_cli():
    # Arrange / Act
    scripts = {ep.name: ep.value for ep in entry_points(group="console_scripts") if ep.value.startswith("quran_pm")}

    # Assert
    assert scripts == {"itqan": "quran_pm.main:cli", "itqan-cli": "quran_pm.main:cli"}

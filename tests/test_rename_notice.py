"""The notice printed when the CLI is started under its old `itqan` name."""

import sys

import pytest

from quran_pm import main


@pytest.mark.parametrize(
    "argv0, expected",
    [
        ("/usr/local/bin/itqan", "itqan"),
        (r"C:\Users\me\AppData\itqan.exe", "itqan"),
        ("itqan-cli", "itqan-cli"),
        ("/opt/homebrew/bin/quran", "quran"),
        ("QURAN-PM.CMD", "quran-pm"),
    ],
)
def test_command_name_where_given_argv0_should_strip_folder_and_extension(argv0, expected):
    # Arrange / Act
    name = main.command_name(argv0.replace("\\", "/"))

    # Assert
    assert name == expected


@pytest.mark.parametrize("argv0", ["/opt/homebrew/bin/itqan", "itqan-cli"])
def test_run_where_started_as_itqan_should_print_notice_then_run(monkeypatch, capsys, argv0):
    # Arrange
    monkeypatch.setattr(sys, "argv", [argv0, "--version"])

    # Act
    with pytest.raises(SystemExit) as exc:
        main.run()

    # Assert
    assert exc.value.code == 0
    out = capsys.readouterr()
    assert out.err.strip() == main.RENAME_NOTICE
    assert out.out.startswith("quran-pm, version ")


@pytest.mark.parametrize("argv0", ["/opt/homebrew/bin/quran", "quran-pm", "/site-packages/quran_pm/__main__.py"])
def test_run_where_started_as_quran_should_print_no_notice(monkeypatch, capsys, argv0):
    # Arrange
    monkeypatch.setattr(sys, "argv", [argv0, "--version"])

    # Act
    with pytest.raises(SystemExit):
        main.run()

    # Assert
    assert capsys.readouterr().err == ""


def test_legacy_cli_should_print_notice_to_stderr_only(monkeypatch, capsys):
    # Arrange
    monkeypatch.setattr(sys, "argv", ["itqan", "--version"])

    # Act
    with pytest.raises(SystemExit):
        main.legacy_cli()

    # Assert
    out = capsys.readouterr()
    assert "quran-pm" in out.err
    assert "Note:" not in out.out

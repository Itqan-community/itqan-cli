"""`quran-pm migrate`: switch a project from the itqan-cli names to the quran-pm ones."""

from pathlib import Path
import subprocess

from click.testing import CliRunner
import pytest

from quran_pm import main
from quran_pm.main import cli

MANIFEST = (
    "schema_version: 1\n"
    "assets_dir: public\n"
    "assets:\n"
    "  # itqan:columns CSV, one row per ayah: surah, ayah, q\n"
    "  # itqan:columns   q: Question\n"
    '  qa:\n    version: "^1.0.0"\n'
)
OLD_WORKFLOW = """\
# Written by `itqan autoupdate`. Runs `itqan install --force` on a schedule.
name: Update Itqan assets
jobs:
  update:
    steps:
      - uses: itqan-community/setup-itqan@v1
      - run: "itqan install --force"
        env:
          ITQAN_API_KEY: ${{ secrets.ITQAN_API_KEY }}  # only needed for assets that need access approval
      - uses: peter-evans/create-pull-request@v8
        with:
          branch: itqan/update-assets
          commit-message: "chore: update Itqan assets"
          title: "Update Itqan assets"
          body: "`itqan install --force` found newer versions allowed by `itqan-assets.yaml`."
"""
PUBSPEC = "name: app\nflutter:\n  assets:\n    # itqan:start (managed by `itqan install`, do not edit)\n    - public/qa/\n    # itqan:end\n"


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A git repository on the old names: manifest, lockfile, markers, pubspec and workflow."""
    _git(tmp_path, "init", "-q")
    (tmp_path / "itqan-assets.yaml").write_text(MANIFEST)
    (tmp_path / "itqan-assets.lock").write_text("{}\n")
    (tmp_path / "pubspec.yaml").write_text(PUBSPEC)
    (tmp_path / "public" / ".itqan").mkdir(parents=True)
    (tmp_path / "public" / ".itqan" / "qa").write_text("1.0.0")
    workflow = tmp_path / ".github" / "workflows" / "update-itqan-assets.yml"
    workflow.parent.mkdir(parents=True)
    workflow.write_text(OLD_WORKFLOW)
    (tmp_path / "Makefile").write_text("assets:\n\titqan install\n")
    _git(tmp_path, "add", "itqan-assets.yaml", "itqan-assets.lock", "pubspec.yaml", ".github", "Makefile")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "old names")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_migrate_where_dry_run_should_list_the_changes_and_change_nothing(repo):
    # Act
    result = CliRunner().invoke(cli, ["migrate", "--dry-run"])

    # Assert
    assert result.exit_code == 0, result.output
    assert "Rename itqan-assets.yaml to quran-assets.yaml" in result.output
    assert "Rename itqan-assets.lock to quran-assets.lock" in result.output
    assert "Rename .github/workflows/update-itqan-assets.yml to update-quran-assets.yml" in result.output
    assert "Makefile:2: itqan install" in result.output
    assert (repo / "itqan-assets.yaml").exists()
    assert not (repo / "quran-assets.yaml").exists()


def test_migrate_where_not_a_terminal_and_no_yes_should_refuse(repo):
    # Act
    result = CliRunner().invoke(cli, ["migrate"])

    # Assert
    assert result.exit_code == 1
    assert "Pass --yes" in result.output
    assert (repo / "itqan-assets.yaml").exists()


def test_migrate_where_yes_should_move_everything_to_the_new_names(repo):
    # Act
    result = CliRunner().invoke(cli, ["migrate", "--yes"])

    # Assert
    assert result.exit_code == 0, result.output
    manifest = (repo / "quran-assets.yaml").read_text()
    assert "# quran-pm:columns CSV" in manifest and "# itqan:" not in manifest
    assert (repo / "quran-assets.lock").read_text() == "{}\n"
    assert not (repo / "itqan-assets.yaml").exists() and not (repo / "itqan-assets.lock").exists()
    pubspec = (repo / "pubspec.yaml").read_text()
    assert "# quran-pm:start" in pubspec and "# quran-pm:end" in pubspec and "# itqan:" not in pubspec
    assert (repo / "public" / ".quran-pm" / "qa").read_text() == "1.0.0"
    assert not (repo / "public" / ".itqan").exists()
    workflow = (repo / ".github" / "workflows" / "update-quran-assets.yml").read_text()
    assert not (repo / ".github" / "workflows" / "update-itqan-assets.yml").exists()
    for expected in (
        "itqan-community/setup-quran-pm@v1",
        'run: "quran-pm install --force"',
        "QURAN_PM_API_KEY: ${{ secrets.QURAN_PM_API_KEY || secrets.ITQAN_API_KEY }}",
        "branch: quran-pm/update-assets",
        'title: "Update Quran assets"',
        "allowed by `quran-assets.yaml`",
        "# Written by `quran-pm autoupdate`",
    ):
        assert expected in workflow, expected
    assert "Rename the ITQAN_API_KEY repository secret" in result.output


def test_migrate_where_files_are_tracked_should_rename_them_with_git(repo):
    # Act
    CliRunner().invoke(cli, ["migrate", "--yes"])

    # Assert
    status = _git(repo, "status", "--porcelain")
    assert "itqan-assets.yaml -> quran-assets.yaml" in status
    assert ".github/workflows/update-itqan-assets.yml -> .github/workflows/update-quran-assets.yml" in status
    assert "itqan-assets.lock -> quran-assets.lock" in status


def test_migrate_where_terminal_and_declined_should_change_nothing(repo, monkeypatch):
    # Arrange
    monkeypatch.setattr(main, main._interactive_terminal.__name__, lambda: True)

    # Act
    result = CliRunner().invoke(cli, ["migrate"], input="n\n")

    # Assert
    assert "Nothing changed." in result.output
    assert (repo / "itqan-assets.yaml").exists()


def test_migrate_where_both_names_exist_should_refuse(repo):
    # Arrange
    (repo / "quran-assets.yaml").write_text(MANIFEST)

    # Act
    result = CliRunner().invoke(cli, ["migrate", "--yes"])

    # Assert
    assert result.exit_code != 0
    assert "Both itqan-assets.yaml and quran-assets.yaml exist" in result.output
    assert (repo / "itqan-assets.lock").exists()  # nothing was renamed


def test_migrate_where_already_migrated_should_say_so(tmp_path, monkeypatch):
    # Arrange
    (tmp_path / "quran-assets.yaml").write_text("schema_version: 1\nassets: {}\n")
    monkeypatch.chdir(tmp_path)

    # Act
    result = CliRunner().invoke(cli, ["migrate", "--yes"])

    # Assert
    assert result.exit_code != 0
    assert "Nothing to migrate" in result.output


def test_migrate_where_not_in_git_should_rename_plainly(tmp_path, monkeypatch):
    # Arrange
    (tmp_path / "itqan-assets.yaml").write_text("schema_version: 1\nassets: {}\n")
    monkeypatch.chdir(tmp_path)

    # Act
    result = CliRunner().invoke(cli, ["migrate", "--yes"])

    # Assert
    assert result.exit_code == 0, result.output
    assert (tmp_path / "quran-assets.yaml").exists()
    assert not (tmp_path / "itqan-assets.yaml").exists()

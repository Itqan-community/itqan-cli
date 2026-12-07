"""The itqan-cli names quran-pm still accepts: new names win, old ones keep working."""

import json
import uuid

from click.testing import CliRunner
import pytest
import responses

from quran_pm import columns_comment, credentials, flutter, names, usage
from quran_pm.client import ResolvedAssetPayload
from quran_pm.downloader import AssetDownloader
from quran_pm.exceptions import DownloadError
from quran_pm.main import cli

REGISTRY = "https://registry.test"
MANIFEST = 'schema_version: 1\nassets:\n  tafsir:\n    version: "^1.0.0"\n'


@pytest.fixture(autouse=True)
def fresh_notices(monkeypatch):
    monkeypatch.setattr(names, "_noticed", set())


def _mock_resolve(registry: str = REGISTRY) -> None:
    result = {
        "slug": "tafsir",
        "asset_version_id": 1,
        "resolved_version": "1.0.0",
        "asset_name": "Tafsir",
        "download_url": "https://cdn.test/tafsir.csv",
    }
    responses.add(responses.POST, f"{registry}/packages/resolve/manifest/", json={"results": [result]}, status=200)
    responses.add(responses.GET, "https://cdn.test/tafsir.csv", body=b"surah,ayah,text\n", status=200)


# Manifest and lockfile


@pytest.mark.parametrize(
    "present, expected",
    [
        ([], "quran-assets.yaml"),
        (["itqan-assets.yaml"], "itqan-assets.yaml"),
        (["itqan-assets.yaml", "quran-assets.yaml"], "quran-assets.yaml"),
    ],
)
def test_default_manifest_where_files_present_should_prefer_new_name(tmp_path, monkeypatch, present, expected):
    # Arrange
    monkeypatch.chdir(tmp_path)
    for name in present:
        (tmp_path / name).write_text(MANIFEST)

    # Act / Assert
    assert names.default_manifest() == expected


def test_default_lockfile_where_only_old_exists_should_use_it_and_note_the_new_name_once(tmp_path, monkeypatch, capsys):
    # Arrange
    monkeypatch.chdir(tmp_path)
    (tmp_path / "itqan-assets.lock").write_text("{}")

    # Act
    first = names.default_lockfile()
    second = names.default_lockfile()

    # Assert
    assert first == second == "itqan-assets.lock"
    err = capsys.readouterr().err
    assert err.count("itqan-assets.lock is the old name of quran-assets.lock") == 1


@responses.activate
def test_install_where_project_has_old_files_should_keep_using_them(tmp_path, monkeypatch):
    # Arrange
    monkeypatch.chdir(tmp_path)
    (tmp_path / "itqan-assets.yaml").write_text(MANIFEST)
    _mock_resolve()

    # Act
    result = CliRunner().invoke(cli, ["install", "--registry-url", REGISTRY])

    # Assert
    assert result.exit_code == 0, result.output
    assert (tmp_path / "itqan-assets.lock").is_file()
    assert not (tmp_path / "quran-assets.lock").exists()
    assert not (tmp_path / "quran-assets.yaml").exists()
    assert "itqan-assets.yaml is the old name of quran-assets.yaml; run `quran-pm migrate`" in result.output


@responses.activate
def test_install_where_new_project_should_write_new_lockfile(tmp_path, monkeypatch):
    # Arrange
    monkeypatch.chdir(tmp_path)
    (tmp_path / "quran-assets.yaml").write_text(MANIFEST)
    _mock_resolve()

    # Act
    result = CliRunner().invoke(cli, ["install", "--registry-url", REGISTRY])

    # Assert
    assert result.exit_code == 0, result.output
    assert (tmp_path / "quran-assets.lock").is_file()
    assert (tmp_path / "assets" / ".quran-pm" / "tafsir").read_text() == "1.0.0"
    assert "old name" not in result.output


def test_init_where_folder_is_empty_should_create_new_manifest(tmp_path, monkeypatch):
    # Arrange
    monkeypatch.chdir(tmp_path)

    # Act
    result = CliRunner().invoke(cli, ["init", "--registry-url", "http://127.0.0.1:9"])

    # Assert
    assert result.exit_code == 0, result.output
    assert (tmp_path / "quran-assets.yaml").is_file()
    assert not (tmp_path / "itqan-assets.yaml").exists()


# Environment variables


@pytest.mark.parametrize(
    "env, expected",
    [
        ({"ITQAN_API_KEY": "old"}, "old"),
        ({"QURAN_PM_API_KEY": "new"}, "new"),
        ({"ITQAN_API_KEY": "old", "QURAN_PM_API_KEY": "new"}, "new"),
        ({}, None),
    ],
)
def test_env_where_old_and_new_names_set_should_prefer_new(monkeypatch, env, expected):
    # Arrange
    for var, value in env.items():
        monkeypatch.setenv(var, value)

    # Act / Assert
    assert names.env("API_KEY") == expected


@responses.activate
def test_install_where_old_registry_variable_set_should_use_it(tmp_path, monkeypatch):
    # Arrange
    monkeypatch.chdir(tmp_path)
    (tmp_path / "quran-assets.yaml").write_text(MANIFEST)
    monkeypatch.setenv("ITQAN_REGISTRY_URL", "https://old.test")
    _mock_resolve("https://old.test")

    # Act
    result = CliRunner().invoke(cli, ["install"])

    # Assert
    assert result.exit_code == 0, result.output
    assert responses.calls[0].request.url == "https://old.test/packages/resolve/manifest/"


def test_telemetry_disabled_where_old_opt_out_set_should_be_true(monkeypatch):
    # Arrange
    monkeypatch.setenv("ITQAN_NO_TELEMETRY", "1")

    # Act / Assert
    assert usage.telemetry_disabled()


# Config folder


@pytest.fixture
def config_home(tmp_path, monkeypatch):
    """The default config locations under tmp_path: no config-dir variable set."""
    monkeypatch.delenv("QURAN_PM_CONFIG_DIR", raising=False)
    monkeypatch.setattr("sys.platform", "linux")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    return tmp_path


def test_config_dir_where_no_variable_should_be_the_new_folder(config_home):
    # Act / Assert
    assert credentials.config_dir() == config_home / "quran-pm"
    assert credentials.old_config_dir() == config_home / "itqan"


def test_config_dir_where_old_variable_set_should_use_it(tmp_path, monkeypatch):
    # Arrange
    monkeypatch.delenv("QURAN_PM_CONFIG_DIR", raising=False)
    monkeypatch.setenv("ITQAN_CONFIG_DIR", str(tmp_path / "custom"))

    # Act / Assert
    assert credentials.config_dir() == tmp_path / "custom"
    assert credentials.old_config_dir() is None


def test_credentials_where_saved_by_itqan_cli_should_be_read_then_copied_on_save(config_home):
    # Arrange
    old = config_home / "itqan" / "credentials"
    old.parent.mkdir()
    old.write_text(json.dumps({"registries": {"https://a.test": {"api_key": "old-key"}}}))

    # Act
    loaded = credentials.load_api_key("https://a.test")
    credentials.save_api_key("https://b.test", "new-key")

    # Assert
    assert loaded == "old-key"
    saved = json.loads((config_home / "quran-pm" / "credentials").read_text())
    assert saved["registries"] == {
        "https://a.test": {"api_key": "old-key"},
        "https://b.test": {"api_key": "new-key"},
    }


def test_install_id_where_made_by_itqan_cli_should_be_kept(config_home):
    # Arrange
    old_id = str(uuid.uuid4())
    (config_home / "itqan").mkdir()
    (config_home / "itqan" / "install-id").write_text(old_id + "\n")

    # Act
    install = usage.install_id()

    # Assert
    assert install == old_id
    assert (config_home / "quran-pm" / "install-id").read_text().strip() == old_id


def test_usage_headers_should_use_new_header_names():
    # Act
    headers = usage.usage_headers()

    # Assert
    assert "X-Quran-Pm-Install-Id" in headers
    assert not any(name.startswith("X-Itqan") for name in headers)


# Version markers


def _asset(version: str = "1.2.0") -> ResolvedAssetPayload:
    return ResolvedAssetPayload(
        slug="tafsir",
        asset_version_id=1,
        resolved_version=version,
        asset_name="T",
        download_url="https://cdn.test/t.csv",
    )


@responses.activate
def test_materialize_asset_where_marker_in_old_folder_should_move_it_without_downloading(tmp_path):
    # Arrange
    assets = tmp_path / "assets"
    (assets / "tafsir").mkdir(parents=True)
    (assets / "tafsir" / "t.csv").write_bytes(b"a,b")
    (assets / ".itqan").mkdir()
    (assets / ".itqan" / "tafsir").write_text("1.2.0")

    # Act
    result = AssetDownloader(assets_dir=assets).materialize_asset(_asset())

    # Assert
    assert result.downloaded is False
    assert len(responses.calls) == 0
    assert (assets / ".quran-pm" / "tafsir").read_text() == "1.2.0"
    assert not (assets / ".itqan").exists()


@responses.activate
def test_materialize_asset_where_old_marker_outdated_should_download_and_remove_it(tmp_path):
    # Arrange
    assets = tmp_path / "assets"
    (assets / "tafsir").mkdir(parents=True)
    (assets / "tafsir" / "t.csv").write_bytes(b"a,b")
    (assets / ".itqan").mkdir()
    (assets / ".itqan" / "tafsir").write_text("1.1.0")
    (assets / ".itqan" / "other").write_text("3.0.0")
    responses.add(responses.GET, "https://cdn.test/t.csv", body=b"new", status=200)

    # Act
    result = AssetDownloader(assets_dir=assets).materialize_asset(_asset())

    # Assert
    assert result.downloaded is True
    assert (assets / ".quran-pm" / "tafsir").read_text() == "1.2.0"
    assert not (assets / ".itqan" / "tafsir").exists()
    assert (assets / ".itqan" / "other").exists()  # another entry's marker waits for its own install


@pytest.mark.parametrize("slug", [".itqan", ".quran-pm"])
def test_materialize_asset_where_slug_is_a_marker_folder_should_refuse(tmp_path, slug):
    # Arrange
    asset = ResolvedAssetPayload(
        slug=slug, asset_version_id=1, resolved_version="1.0.0", asset_name="X", download_url="https://cdn.test/x"
    )

    # Act / Assert
    with pytest.raises(DownloadError, match="reserved"):
        AssetDownloader(assets_dir=tmp_path).materialize_asset(asset)


# Comment markers


@pytest.mark.parametrize(
    "manifest, prefix",
    [
        ("itqan-assets.yaml", "# itqan:"),
        ("quran-assets.yaml", "# quran-pm:"),
        ("sub/custom.yaml", "# quran-pm:"),
    ],
)
def test_comment_prefix_should_follow_the_manifest_name(manifest, prefix):
    # Act / Assert
    assert names.comment_prefix(manifest) == prefix


STRUCTURE = columns_comment.PackageStructure(
    template="ayah",
    header=("surah", "ayah", "q", "a"),
    columns=(columns_comment.PackageColumn("q", "Question"), columns_comment.PackageColumn("a", "Answer")),
)


@pytest.mark.parametrize("marker", ["# quran-pm:columns", "# itqan:columns"])
def test_replace_block_where_old_marker_lines_present_should_replace_them(marker):
    # Arrange
    content = (
        "schema_version: 1\nassets:\n"
        "  # itqan:columns CSV, one row per ayah: surah, ayah, q\n"
        "  # itqan:columns   q: Question\n"
        '  qa:\n    version: "^1.0.0"\n'
    )

    # Act
    updated = columns_comment.replace_block(content, "qa", columns_comment.render_block(STRUCTURE, "  ", marker))

    # Assert
    block = [line for line in updated.splitlines() if ":columns" in line]
    assert len(block) == 3
    assert all(line.lstrip().startswith(marker) for line in block)


PUBSPEC = "name: app\nflutter:\n  assets:\n    # itqan:start (managed by `itqan install`, do not edit)\n    - assets/old/\n    # itqan:end\n"


def test_flutter_render_where_old_block_and_new_prefix_should_rewrite_with_new_markers():
    # Act
    updated = flutter.render(PUBSPEC, ["assets/a/"])

    # Assert
    assert "# itqan:" not in updated
    assert (
        "    # quran-pm:start (managed by `quran-pm install`, do not edit)\n    - assets/a/\n    # quran-pm:end\n"
        in updated
    )


def test_flutter_render_where_old_prefix_should_keep_old_markers():
    # Act
    updated = flutter.render(PUBSPEC, ["assets/a/"], names.OLD_COMMENT_PREFIX)

    # Assert
    assert (
        "    # itqan:start (managed by `quran-pm install`, do not edit)\n    - assets/a/\n    # itqan:end\n" in updated
    )


# Generated workflow


@pytest.fixture
def repo(tmp_path, monkeypatch):
    (tmp_path / ".git").mkdir()
    (tmp_path / "quran-assets.yaml").write_text("schema_version: 1\nassets: {}\n")
    old = tmp_path / ".github" / "workflows" / "update-itqan-assets.yml"
    old.parent.mkdir(parents=True)
    old.write_text("name: Update Itqan assets\n")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_autoupdate_where_old_workflow_exists_should_refuse_without_force(repo):
    # Act
    result = CliRunner().invoke(cli, ["autoupdate"])

    # Assert
    assert result.exit_code != 0
    assert "update-itqan-assets.yml already exists" in result.output
    assert not (repo / ".github" / "workflows" / "update-quran-assets.yml").exists()


def test_autoupdate_where_old_workflow_and_force_should_replace_it(repo):
    # Act
    result = CliRunner().invoke(cli, ["autoupdate", "--force"])

    # Assert
    assert result.exit_code == 0, result.output
    workflows = repo / ".github" / "workflows"
    assert not (workflows / "update-itqan-assets.yml").exists()
    text = (workflows / "update-quran-assets.yml").read_text()
    assert "secrets.QURAN_PM_API_KEY || secrets.ITQAN_API_KEY" in text
    assert "Removed .github/workflows/update-itqan-assets.yml" in result.output


def test_autoupdate_where_project_has_old_manifest_should_not_pass_it_explicitly(tmp_path, monkeypatch):
    # Arrange
    (tmp_path / ".git").mkdir()
    (tmp_path / "itqan-assets.yaml").write_text("schema_version: 1\nassets: {}\n")
    monkeypatch.chdir(tmp_path)

    # Act
    result = CliRunner().invoke(cli, ["autoupdate"])

    # Assert
    assert result.exit_code == 0, result.output
    text = (tmp_path / ".github" / "workflows" / "update-quran-assets.yml").read_text()
    assert "run: \"quran-pm install --force --changelog-file '${{ runner.temp }}/quran-pm-pr-body.md'\"\n" in text

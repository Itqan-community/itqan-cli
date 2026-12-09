"""CLI support for file formats: the `format` manifest field, its lockfile record
and the registry request."""

import json
from pathlib import Path

from click.testing import CliRunner
import pytest
import responses
from responses import matchers

from quran_pm.client import RegistryClient
from quran_pm.exceptions import RegistryApiError, UnknownFieldError
from quran_pm.lockfile import (
    AssetLockfile,
    LockfileEntry,
    LockfileState,
    evaluate_lockfile_state,
    parse_lockfile_content,
    serialize_lockfile,
)
from quran_pm.main import cli
from quran_pm.manifest import parse_manifest_content

REGISTRY = "https://api.itqan.dev/api"

JSON_MANIFEST = b"""schema_version: 1

assets:
  tafsir:
    version: "^2.0.0"
    format: json
"""


def _lockfile(**entry_fields) -> bytes:
    return serialize_lockfile(
        AssetLockfile(
            lockfile_version=1,
            manifest_schema_version=1,
            assets={"tafsir": LockfileEntry(slug="tafsir", constraint="^2.0.0", version="2.0.0", **entry_fields)},
        )
    )


@pytest.fixture(autouse=True)
def _no_saved_key(monkeypatch, tmp_path: Path):
    monkeypatch.delenv("QURAN_PM_API_KEY", raising=False)
    monkeypatch.setenv("QURAN_PM_CONFIG_DIR", str(tmp_path / "config"))


def test_parse_manifest_content_where_entry_sets_format_should_parse_and_request_it():
    # Arrange / Act
    entry = parse_manifest_content(JSON_MANIFEST).assets["tafsir"]

    # Assert
    assert entry.format == "json"
    assert entry.to_request() == {"version": "^2.0.0", "format": "json"}


def test_parse_manifest_content_where_entry_has_no_format_should_not_request_one():
    # Arrange / Act
    entry = parse_manifest_content(JSON_MANIFEST.replace(b"    format: json\n", b"")).assets["tafsir"]

    # Assert
    assert entry.format is None
    assert entry.to_request() == {"version": "^2.0.0"}


def test_parse_manifest_content_where_format_is_empty_should_raise():
    # Arrange
    content = JSON_MANIFEST.replace(b"format: json", b'format: ""')

    # Act / Assert
    with pytest.raises(UnknownFieldError):
        parse_manifest_content(content)


def test_serialize_lockfile_where_entry_has_format_should_write_it_after_language_and_round_trip():
    # Arrange
    lockfile = AssetLockfile(
        lockfile_version=1,
        manifest_schema_version=1,
        assets={
            "tafsir-en": LockfileEntry(
                slug="tafsir-en", constraint="^1.0.0", version="1.0.0", asset="tafsir", language="en", format="sqlite"
            ),
        },
    )

    # Act
    raw = serialize_lockfile(lockfile)

    # Assert
    assert raw == (
        b"lockfile_version: 1\n"
        b"manifest_schema_version: 1\n"
        b"\n"
        b"assets:\n"
        b'  "tafsir-en":\n'
        b'    asset: "tafsir"\n'
        b'    language: "en"\n'
        b'    format: "sqlite"\n'
        b'    constraint: "^1.0.0"\n'
        b'    version: "1.0.0"\n'
    )
    assert parse_lockfile_content(raw) == lockfile


@pytest.mark.parametrize(
    ("manifest", "lockfile", "expected"),
    [
        (JSON_MANIFEST, _lockfile(format="json"), LockfileState.FRESH),
        (JSON_MANIFEST, _lockfile(), LockfileState.STALE),
        (JSON_MANIFEST.replace(b"format: json", b"format: sqlite"), _lockfile(format="json"), LockfileState.STALE),
        (JSON_MANIFEST.replace(b"    format: json\n", b""), _lockfile(format="json"), LockfileState.STALE),
        # A project from before formats: neither file has one, and it stays FRESH.
        (JSON_MANIFEST.replace(b"    format: json\n", b""), _lockfile(), LockfileState.FRESH),
    ],
)
def test_evaluate_lockfile_state_where_formats_compared_should_follow_the_manifest(
    tmp_path: Path, manifest: bytes, lockfile: bytes, expected: LockfileState
):
    # Arrange
    (tmp_path / "quran-assets.yaml").write_bytes(manifest)
    (tmp_path / "quran-assets.lock").write_bytes(lockfile)

    # Act
    state, _manifest, _lockfile = evaluate_lockfile_state(
        tmp_path / "quran-assets.yaml", tmp_path / "quran-assets.lock"
    )

    # Assert
    assert state == expected


def _resolved(**fields) -> dict:
    return {
        "name": "tafsir",
        "slug": "tafsir",
        "asset_version_id": 1,
        "resolved_version": "2.0.0",
        "asset_name": "Tafsir",
        "download_url": "https://cdn.itqan.dev/tafsir-ar-2.0.json",
        **fields,
    }


@responses.activate
def test_resolve_manifest_where_registry_serves_the_format_should_carry_it():
    # Arrange
    responses.add(
        responses.POST,
        f"{REGISTRY}/packages/resolve/manifest/",
        json={"results": [_resolved(format="json")]},
        status=200,
        match=[matchers.json_params_matcher({"assets": {"tafsir": {"version": "^2.0.0", "format": "json"}}})],
    )

    # Act
    (result,) = RegistryClient(base_url=REGISTRY).resolve_manifest({"tafsir": {"version": "^2.0.0", "format": "json"}})

    # Assert
    assert result.format == "json"


@responses.activate
def test_resolve_manifest_where_registry_ignores_the_format_should_raise():
    # Arrange: a registry that predates formats answers with the stored CSV.
    responses.add(
        responses.POST,
        f"{REGISTRY}/packages/resolve/manifest/",
        json={"results": [_resolved(download_url="https://cdn.itqan.dev/tafsir-ar-2.0.csv")]},
        status=200,
    )

    # Act / Assert
    with pytest.raises(RegistryApiError, match="too old to support `format`"):
        RegistryClient(base_url=REGISTRY).resolve_manifest({"tafsir": {"version": "^2.0.0", "format": "json"}})


@responses.activate
def test_resolve_manifest_where_format_not_available_should_say_so():
    # Arrange
    responses.add(
        responses.POST,
        f"{REGISTRY}/packages/resolve/manifest/",
        json={"error_name": "format_not_available", "message": "tafsir is available as csv, json, sqlite, not xml."},
        status=400,
    )

    # Act / Assert
    with pytest.raises(RegistryApiError, match="Format not available: tafsir is available as") as caught:
        RegistryClient(base_url=REGISTRY).resolve_manifest({"tafsir": {"version": "^2.0.0", "format": "xml"}})
    assert caught.value.error_name == "format_not_available"


@responses.activate
def test_install_command_where_entry_sets_format_should_download_it_and_lock_the_format(tmp_path: Path):
    # Arrange
    (tmp_path / "quran-assets.yaml").write_bytes(JSON_MANIFEST)
    download_url = f"{REGISTRY}/packages/download/1/tafsir-ar-2.0.json/?format=json"
    responses.add(
        responses.POST,
        f"{REGISTRY}/packages/resolve/manifest/",
        json={"results": [_resolved(format="json", download_url=download_url)]},
        status=200,
    )
    responses.add(responses.GET, download_url, body=b'[{"surah":1,"ayah":1,"text":"t"}]', status=200)

    # Act
    result = CliRunner().invoke(
        cli,
        [
            "install",
            "-m",
            str(tmp_path / "quran-assets.yaml"),
            "-l",
            str(tmp_path / "quran-assets.lock"),
            "--registry-url",
            REGISTRY,
        ],
    )

    # Assert
    assert result.exit_code == 0, result.output
    assert json.loads(responses.calls[0].request.body) == {
        "assets": {"tafsir": {"version": "^2.0.0", "format": "json"}}
    }
    assert (tmp_path / "assets" / "tafsir" / "tafsir-ar-2.0.json").is_file()
    assert parse_lockfile_content((tmp_path / "quran-assets.lock").read_bytes()).assets["tafsir"].format == "json"

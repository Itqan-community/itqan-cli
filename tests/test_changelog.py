"""`quran-pm install --changelog-file`: the update pull request's body, with release notes as Dependabot shows them."""

import json
from pathlib import Path

from click.testing import CliRunner
import pytest
import responses

from quran_pm.changelog import Change, EntryNotes, VersionNotes, changes_between, render_pr_body
from quran_pm.main import cli

REGISTRY = "https://api.example/api"
HAFS = Change("hafs", "quran-uthmani-hafs", "ar", "Quran Hafs", "1.0.0", "1.2.0")
HAFS_NOTES = EntryNotes(
    name="hafs",
    url="https://cms.example/gallery/asset/7",
    versions=[
        VersionNotes("1.2.0", "New fonts", "خطوط جديدة"),
        VersionNotes("1.1.0", "Fixed page 5", "", withdrawn=True),
    ],
)


def test_changes_between_where_versions_moved_or_entry_new_should_list_only_those():
    # Arrange
    old = {"hafs": "1.0.0", "warsh": "2.0.0"}
    new = {
        "hafs": ("1.2.0", "quran-uthmani-hafs", "ar", "Quran Hafs"),
        "warsh": ("2.0.0", "warsh", "ar", "Warsh"),
        "tafsir": ("1.0.0", "tafsir", "en", "Tafsir"),
    }

    # Act
    changes = changes_between(old, new)

    # Assert
    assert changes == [
        HAFS,
        Change("tafsir", "tafsir", "en", "Tafsir", None, "1.0.0"),
    ]


def test_render_pr_body_where_notes_given_should_list_table_and_every_version():
    # Act
    body = render_pr_body([HAFS], {"hafs": HAFS_NOTES}, manifest_name="quran-assets.yaml")

    # Assert
    assert body.startswith("Updates 1 Quran asset to the newest versions `quran-assets.yaml` allows.")
    assert "| [Quran Hafs](https://cms.example/gallery/asset/7) (`hafs`, `ar`) | `1.0.0` | `1.2.0` |" in body
    assert "<summary><code>hafs</code>: 1.0.0 → 1.2.0</summary>" in body
    assert body.index("#### 1.2.0") < body.index("#### 1.1.0 (withdrawn by the publisher)")
    assert '<div dir="rtl" lang="ar">\n\nخطوط جديدة\n\n</div>' in body
    assert body.endswith("*Written by [`quran-pm install --changelog-file`](https://quran-pm.dev).*")


def test_render_pr_body_where_registry_gave_no_notes_should_keep_the_table():
    # Act
    body = render_pr_body([HAFS], None, manifest_name="quran-assets.yaml")

    # Assert
    assert "| Quran Hafs (`hafs`, `ar`) | `1.0.0` | `1.2.0` |" in body
    assert "Release notes" not in body


def test_render_pr_body_where_nothing_changed_should_say_so():
    # Act
    body = render_pr_body([], None, manifest_name="quran-assets.yaml")

    # Assert
    assert body.startswith("`quran-pm install --force` found no newer versions allowed by `quran-assets.yaml`.")


def test_render_pr_body_where_notes_too_long_should_stay_under_limit_and_link_gallery():
    # Arrange
    many = EntryNotes(
        name="hafs",
        url="https://cms.example/gallery/asset/7",
        versions=[VersionNotes(f"1.{n}.0", "x" * 400) for n in range(50, 0, -1)],
    )

    # Act
    body = render_pr_body([HAFS], {"hafs": many}, manifest_name="quran-assets.yaml", max_length=5_000)

    # Assert
    assert len(body) <= 5_000
    assert "#### 1.50.0" in body
    assert "#### 1.1.0\n" not in body
    assert "more version(s): see [the gallery page](https://cms.example/gallery/asset/7)." in body


MANIFEST = b"""schema_version: 1

assets:
  hafs:
    asset: quran-uthmani-hafs
    version: "^1.0.0"
"""

LOCKFILE = b"""lockfile_version: 1
manifest_schema_version: 1

assets:
  "hafs":
    constraint: "^1.0.0"
    version: "1.0.0"
    asset: "quran-uthmani-hafs"
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / "quran-assets.yaml").write_bytes(MANIFEST)
    (tmp_path / "quran-assets.lock").write_bytes(LOCKFILE)
    responses.add(
        responses.POST,
        f"{REGISTRY}/packages/resolve/manifest/",
        json={
            "results": [
                {
                    "name": "hafs",
                    "slug": "quran-uthmani-hafs",
                    "language": "ar",
                    "asset_version_id": 12,
                    "resolved_version": "1.2.0",
                    "asset_name": "Quran Hafs",
                    "download_url": "https://cdn.example/hafs.pdf",
                }
            ]
        },
    )
    responses.add(responses.GET, "https://cdn.example/hafs.pdf", body=b"%PDF-1.4")
    return tmp_path


def _install(project: Path, body_file: Path):
    return CliRunner().invoke(
        cli,
        [
            "install",
            "--force",
            "--manifest",
            str(project / "quran-assets.yaml"),
            "--lockfile",
            str(project / "quran-assets.lock"),
            "--registry-url",
            REGISTRY,
            "--no-progress",
            "--changelog-file",
            str(body_file),
        ],
    )


@responses.activate
def test_install_where_changelog_file_given_should_write_body_with_registry_notes(project: Path, tmp_path_factory):
    # Arrange
    responses.add(
        responses.POST,
        f"{REGISTRY}/packages/changelog/",
        json={
            "results": [
                {
                    "name": "hafs",
                    "slug": "quran-uthmani-hafs",
                    "language": "ar",
                    "asset_name": "Quran Hafs",
                    "url": "https://cms.example/gallery/asset/7",
                    "versions": [
                        {"version": "1.2.0", "summary_en": "New fonts", "summary_ar": "", "withdrawn": False},
                        {"version": "1.1.0", "summary_en": "Fixed page 5", "summary_ar": "", "withdrawn": False},
                    ],
                }
            ]
        },
    )
    body_file = tmp_path_factory.mktemp("runner") / "body.md"

    # Act
    result = _install(project, body_file)

    # Assert
    assert result.exit_code == 0, result.output
    changelog_call = next(c for c in responses.calls if c.request.url.endswith("/packages/changelog/"))
    assert json.loads(changelog_call.request.body) == {
        "entries": [
            {
                "name": "hafs",
                "slug": "quran-uthmani-hafs",
                "language": "ar",
                "from_version": "1.0.0",
                "to_version": "1.2.0",
            }
        ]
    }
    body = body_file.read_text(encoding="utf-8")
    assert "| [Quran Hafs](https://cms.example/gallery/asset/7) (`hafs`, `ar`) | `1.0.0` | `1.2.0` |" in body
    assert "#### 1.1.0\n\nFixed page 5" in body
    assert f"Wrote the changes to {body_file}" in result.output


@responses.activate
def test_install_where_registry_lacks_changelog_should_warn_and_write_table_only(project: Path, tmp_path_factory):
    # Arrange
    responses.add(responses.POST, f"{REGISTRY}/packages/changelog/", status=404, json={"detail": "Not Found"})
    body_file = tmp_path_factory.mktemp("runner") / "body.md"

    # Act
    result = _install(project, body_file)

    # Assert
    assert result.exit_code == 0, result.output
    assert "Warning: release notes left out of" in result.output
    body = body_file.read_text(encoding="utf-8")
    assert "| Quran Hafs (`hafs`, `ar`) | `1.0.0` | `1.2.0` |" in body
    assert "Release notes" not in body


@responses.activate
def test_install_where_nothing_changed_should_not_ask_registry_for_notes(project: Path, tmp_path_factory):
    # Arrange
    (project / "quran-assets.lock").write_bytes(LOCKFILE.replace(b'version: "1.0.0"', b'version: "1.2.0"'))
    body_file = tmp_path_factory.mktemp("runner") / "body.md"

    # Act
    result = _install(project, body_file)

    # Assert
    assert result.exit_code == 0, result.output
    assert not any(c.request.url.endswith("/packages/changelog/") for c in responses.calls)
    assert "found no newer versions" in body_file.read_text(encoding="utf-8")

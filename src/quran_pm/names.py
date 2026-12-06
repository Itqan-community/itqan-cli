"""The names quran-pm uses, and the itqan-cli names it still accepts.

Since the rename from itqan-cli, everything new gets a quran-pm name: files the CLI creates,
environment variables, the config folder and comment markers. Wherever an old name is
already in use (a project's itqan-assets.yaml, an ITQAN_API_KEY secret, keys saved in the old
config folder), it keeps working: the new name wins when both exist.
"""

from __future__ import annotations

import os
from pathlib import Path

import click

MANIFEST = "quran-assets.yaml"
LOCKFILE = "quran-assets.lock"
OLD_MANIFEST = "itqan-assets.yaml"
OLD_LOCKFILE = "itqan-assets.lock"

ENV_PREFIX = "QURAN_PM_"
OLD_ENV_PREFIX = "ITQAN_"

CONFIG_FOLDER = "quran-pm"
OLD_CONFIG_FOLDER = "itqan"

# Version markers in the assets folder: <assets_dir>/.quran-pm/<entry name>.
MARKER_DIR = ".quran-pm"
OLD_MARKER_DIR = ".itqan"

# Comment markers the CLI writes into manifests and pubspec.yaml.
COMMENT_PREFIX = "# quran-pm:"
OLD_COMMENT_PREFIX = "# itqan:"

_noticed: set[str] = set()


def comment_prefix(manifest_path: str | Path) -> str:
    """The comment marker prefix to write for this manifest. A project whose manifest still has
    the old name may have teammates on itqan-cli, which only knows the old markers."""
    return OLD_COMMENT_PREFIX if Path(manifest_path).name == OLD_MANIFEST else COMMENT_PREFIX


def env_names(name: str) -> list[str]:
    """``API_KEY`` -> ``["QURAN_PM_API_KEY", "ITQAN_API_KEY"]``, the order click's ``envvar`` tries."""
    return [ENV_PREFIX + name, OLD_ENV_PREFIX + name]


def env(name: str) -> str | None:
    """The value of ``QURAN_PM_<name>``, else of the old ``ITQAN_<name>``, else None."""
    for var in env_names(name):
        value = os.environ.get(var)
        if value is not None:
            return value
    return None


def default_path(new: str, old: str) -> str:
    """``new`` unless only the old-named file exists here, so old projects keep working and
    new ones get the new name."""
    if not Path(new).exists() and Path(old).exists():
        notice_old_name(old, new)
        return old
    return new


def default_manifest() -> str:
    return default_path(MANIFEST, OLD_MANIFEST)


def default_lockfile() -> str:
    """Like ``default_manifest``; with neither lockfile yet, the one that pairs with the manifest
    in use, so an old-named project doesn't get a mix of names."""
    if not Path(LOCKFILE).exists() and not Path(OLD_LOCKFILE).exists():
        return OLD_LOCKFILE if not Path(MANIFEST).exists() and Path(OLD_MANIFEST).exists() else LOCKFILE
    return default_path(LOCKFILE, OLD_LOCKFILE)


def notice_old_name(old: str, new: str) -> None:
    """Once per run, suggest renaming a file that still has its itqan-cli name."""
    if old in _noticed:
        return
    _noticed.add(old)
    click.echo(f"Note: {old} is the old name of {new}; run `quran-pm migrate` to switch this project.", err=True)

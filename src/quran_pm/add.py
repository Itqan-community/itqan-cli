"""`quran-pm add`: add assets to the manifest by name, like `uv add` or `npm install <pkg>`.

The pieces are plain functions; `main.add_command` does the I/O.
"""

from __future__ import annotations

import re

from quran_pm.client import CatalogLanguage, CatalogPackage
from quran_pm.exceptions import ManifestError, QuranPmError
from quran_pm.manifest import AssetManifest, parse_manifest_content
from quran_pm.semver import parse_constraint


def parse_spec(spec: str) -> tuple[str, str | None]:
    """``slug`` or ``slug@range`` → (slug, range or None).

    Raises:
        QuranPmError when the slug is empty or the range isn't valid.
    """
    slug, sep, constraint = spec.partition("@")
    slug = slug.strip()
    if not slug:
        raise QuranPmError(f"Missing asset name in {spec!r}.")
    if not sep:
        return slug, None
    try:
        parse_constraint(constraint)
    except ValueError as exc:
        raise QuranPmError(f"Invalid version range in {spec!r}: {exc}.") from exc
    return slug, constraint.strip()


def pick_language(package: CatalogPackage, language: str | None) -> CatalogLanguage:
    """The rendition to add: ``language``, or the source language when None.

    Raises:
        QuranPmError when the asset has no such language.
    """
    if language is None:
        source = next((lang for lang in package.languages if lang.is_source), None)
        if source is not None:
            return source
        if package.languages:
            return package.languages[0]
    else:
        match = next((lang for lang in package.languages if lang.language == language), None)
        if match is not None:
            return match
    available = ", ".join(lang.language or "source" for lang in package.languages) or "none"
    raise QuranPmError(f"{package.slug} is not available in {language or 'any language'}; it has: {available}.")


def pick_format(package: CatalogPackage, file_format: str) -> str:
    """``file_format`` lower-cased, when the asset comes in it.

    Raises:
        QuranPmError when the catalog doesn't list it for the asset.
    """
    normalized = file_format.strip().lower()
    if normalized in package.formats:
        return normalized
    if package.formats:
        raise QuranPmError(f"{package.slug} is available as {', '.join(package.formats)}, not {file_format}.")
    raise QuranPmError(f"{package.slug} comes only in its uploaded format; leave out --format.")


def existing_entry(manifest: AssetManifest | None, package: CatalogPackage, language: CatalogLanguage) -> str | None:
    """The name of the manifest entry that already installs this language of the package."""
    if manifest is None:
        return None
    for name, entry in manifest.assets.items():
        if (entry.asset or entry.slug) != package.slug:
            continue
        if entry.language == language.language or (entry.language is None and language.is_source):
            return name
    return None


_VERSION_LINE = re.compile(r"^(?P<indent>[ \t]+)version[ \t]*:.*$")
_FORMAT_LINE = re.compile(r"^(?P<indent>[ \t]+)format[ \t]*:.*$")


def _entry_body(lines: list[str], name: str) -> range:
    """The line numbers of entry ``name``'s fields (comments and blank lines included).

    Raises:
        ManifestError when the entry can't be found.
    """
    key = re.compile(rf"^(?P<indent>[ \t]+)(\"{re.escape(name)}\"|'{re.escape(name)}'|{re.escape(name)})[ \t]*:")
    start = next((i for i, line in enumerate(lines) if key.match(line)), None)
    if start is None:
        raise ManifestError(f"Could not find the {name!r} entry to update.")
    key_indent = len(key.match(lines[start]).group("indent"))
    end = start + 1
    for i in range(start + 1, len(lines)):
        line = lines[i]
        if line.strip() and not line.lstrip().startswith("#") and len(line) - len(line.lstrip()) <= key_indent:
            break  # the next entry or key
        end = i + 1
    return range(start + 1, end)


def set_entry_format(content: str, name: str, file_format: str) -> str:
    """``content`` with entry ``name``'s `format:` set to ``file_format``, added
    above its `version:` line when it has none; every other line is kept.

    Raises:
        ManifestError when the entry can't be found or the result is invalid.
    """
    lines = content.splitlines()
    body = _entry_body(lines, name)
    line = f'format: "{file_format}"'
    existing = next((i for i in body if _FORMAT_LINE.match(lines[i])), None)
    if existing is not None:
        lines[existing] = _FORMAT_LINE.match(lines[existing]).group("indent") + line
    else:
        version = next((i for i in body if _VERSION_LINE.match(lines[i])), None)
        if version is None:
            raise ManifestError(f"The {name!r} entry has no `version:` line to put `format:` next to.")
        lines.insert(version, _VERSION_LINE.match(lines[version]).group("indent") + line)
    updated = "\n".join(lines) + "\n"
    if parse_manifest_content(updated.encode("utf-8")).assets[name].format != file_format:
        raise ManifestError(f"Could not update the {name!r} entry's format.")
    return updated


def set_entry_version(content: str, name: str, constraint: str) -> str:
    """``content`` with entry ``name``'s `version:` set to ``constraint``, leaving
    every other line as it is.

    Raises:
        ManifestError when the entry can't be found or the result is invalid.
    """
    lines = content.splitlines()
    key = re.compile(rf"^(?P<indent>[ \t]+)(\"{re.escape(name)}\"|'{re.escape(name)}'|{re.escape(name)})[ \t]*:")
    start = next((i for i, line in enumerate(lines) if key.match(line)), None)
    if start is None:
        raise ManifestError(f"Could not find the {name!r} entry to update.")
    key_indent = len(key.match(lines[start]).group("indent"))
    for i in range(start + 1, len(lines)):
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if len(line) - len(line.lstrip()) <= key_indent:
            break  # the next entry or key
        match = _VERSION_LINE.match(line)
        if match:
            lines[i] = f'{match.group("indent")}version: "{constraint}"'
            updated = "\n".join(lines) + "\n"
            if parse_manifest_content(updated.encode("utf-8")).assets[name].version != constraint:
                raise ManifestError(f"Could not update the {name!r} entry's version.")
            return updated
    raise ManifestError(f"The {name!r} entry has no `version:` line to update.")

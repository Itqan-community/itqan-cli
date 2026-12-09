"""Shelves: community package sources, like Homebrew taps or apt PPAs.

A shelf belongs to a publisher on Fanar, who releases packages on it without Itqan
review. Its address is ``<owner>/<shelf>`` and its packages install as
``<owner>/<shelf>/<slug>``. Official packages keep their bare slug and always win:
a bare name is looked up among them first, and an entry without `shelf:` never
resolves to a community package.

The manifest lists the shelves `quran-pm shelf add` subscribed to under `shelves:`,
and each community entry names its own with `shelf:`. These helpers edit that text
in place, so the file's comments and layout survive.
"""

from __future__ import annotations

import re

from quran_pm.exceptions import ManifestError, QuranPmError
from quran_pm.manifest import ASSETS_KEY_LINE, AssetManifest, is_shelf_address, parse_manifest_content

COMMUNITY_LABEL = "community"
COMMUNITY_NOTICE = (
    "Community packages come from publishers' shelves and are not reviewed by Itqan. "
    "Report a problem from the package's page on Fanar."
)

# The manifest's top-level `shelves:` line; anything after the colon is a flow list.
_SHELVES_KEY_LINE = re.compile(r"^shelves[ \t]*:(?P<rest>.*)$")
_LIST_ITEM = re.compile(r"^(?P<indent>[ \t]+)-[ \t]+(?P<value>.+?)[ \t]*(#.*)?$")


def parse_address(text: str) -> str:
    """``<owner>/<shelf>`` as typed, checked.

    Raises:
        QuranPmError when ``text`` isn't a shelf address.
    """
    address = text.strip().strip("/")
    if not is_shelf_address(address):
        raise QuranPmError(f"{text!r} is not a shelf; write it as <owner>/<shelf>.")
    return address


def split_package(spec: str) -> tuple[str | None, str]:
    """``<owner>/<shelf>/<slug>`` → (shelf address, slug); a bare ``slug`` → (None, slug).

    Raises:
        QuranPmError for any other number of parts.
    """
    parts = spec.split("/")
    if len(parts) == 1:
        return None, spec
    if len(parts) == 3 and all(part.strip() for part in parts):
        return f"{parts[0]}/{parts[1]}", parts[2]
    raise QuranPmError(f"{spec!r} is not a package name: use <slug> or <owner>/<shelf>/<slug>.")


def label(shelf: str | None) -> str:
    """`` (community: owner/shelf)`` for a community package, "" for an official one."""
    return f" ({COMMUNITY_LABEL}: {shelf})" if shelf else ""


def entries_using(manifest: AssetManifest, address: str) -> list[str]:
    return [name for name, entry in manifest.assets.items() if entry.shelf == address]


def _quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _flow(addresses: list[str]) -> str:
    return "[" + ", ".join(_quote(address) for address in addresses) + "]"


def add_shelf(content: str, address: str) -> str:
    """``content`` with ``address`` added to its `shelves:` list, which is created
    above `assets:` when missing. Unchanged when the shelf is already listed.

    Raises:
        ManifestError when the result would not be a valid manifest.
    """
    current = list(parse_manifest_content(content.encode("utf-8")).shelves)
    if address in current:
        return content
    lines = content.splitlines()
    key = next((i for i, line in enumerate(lines) if _SHELVES_KEY_LINE.match(line)), None)
    if key is None:
        assets = next((i for i, line in enumerate(lines) if ASSETS_KEY_LINE.match(line)), None)
        if assets is None:
            raise ManifestError("Could not find a block-style `assets:` key to put `shelves:` above.")
        lines[assets:assets] = ["shelves:", f"  - {_quote(address)}", ""]
    elif _SHELVES_KEY_LINE.match(lines[key]).group("rest").split("#")[0].strip():
        lines[key] = f"shelves: {_flow([*current, address])}"
    else:
        last, indent = key, "  "
        for i in range(key + 1, len(lines)):
            item = _LIST_ITEM.match(lines[i])
            if item:
                last, indent = i, item.group("indent")
            elif lines[i].strip() and not lines[i].lstrip().startswith("#"):
                break
        lines.insert(last + 1, f"{indent}- {_quote(address)}")
    return _checked("\n".join(lines) + "\n", lambda shelves: address in shelves)


def remove_shelf(content: str, address: str) -> str:
    """``content`` without ``address`` in `shelves:`; the key goes when the list empties.

    Raises:
        ManifestError when the result would not be a valid manifest.
    """
    current = list(parse_manifest_content(content.encode("utf-8")).shelves)
    if address not in current:
        return content
    remaining = [item for item in current if item != address]
    lines = content.splitlines()
    key = next(i for i, line in enumerate(lines) if _SHELVES_KEY_LINE.match(line))
    end = key  # last line of the block
    for i in range(key + 1, len(lines)):
        if _LIST_ITEM.match(lines[i]) or lines[i].lstrip().startswith("#"):
            end = i
        elif lines[i].strip():
            break
    if not remaining:
        del lines[key : end + 1]
        if key < len(lines) and not lines[key].strip():
            del lines[key]  # the blank line that separated it from `assets:`
    elif end == key:
        lines[key] = f"shelves: {_flow(remaining)}"
    else:
        for i in range(key + 1, end + 1):
            item = _LIST_ITEM.match(lines[i])
            if item and item.group("value").strip("\"'") == address:
                del lines[i]
                break
    return _checked("\n".join(lines) + "\n", lambda shelves: address not in shelves)


def _checked(updated: str, ok) -> str:
    manifest = parse_manifest_content(updated.encode("utf-8"))
    if not ok(manifest.shelves):
        raise ManifestError("Could not update the manifest's `shelves:` list.")
    return updated

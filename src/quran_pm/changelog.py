"""The body of an asset-update pull request, with each update's release notes as Dependabot shows them.

`quran-pm install --changelog-file <path>` writes it once the install has succeeded; the
`quran-pm autoupdate` workflow passes the file to peter-evans/create-pull-request as `body-path`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# GitHub rejects a pull request body over 65,536 characters; leave room for the footer.
MAX_BODY_LENGTH = 60_000

FOOTER = "---\n*Written by [`quran-pm install --changelog-file`](https://quran-pm.dev).*"


@dataclass(frozen=True, slots=True)
class Change:
    """One manifest entry the install moved to another version. ``old_version`` is None for a new entry."""

    entry_name: str
    slug: str
    language: str | None
    asset_name: str
    old_version: str | None
    new_version: str
    shelf: str | None = None  # `<owner>/<shelf>` of a community package


@dataclass(frozen=True, slots=True)
class VersionNotes:
    version: str
    summary_en: str = ""
    summary_ar: str = ""
    withdrawn: bool = False


@dataclass(frozen=True, slots=True)
class EntryNotes:
    """The registry's release notes for one entry's update, newest version first."""

    name: str
    url: str | None = None
    versions: list[VersionNotes] = field(default_factory=list)


def changes_between(old: dict[str, str], new: dict[str, tuple]) -> list[Change]:
    """The entries whose version changed, sorted by name.

    ``old`` maps entry name to the locked version; ``new`` maps entry name to
    (version, slug, language, asset name[, shelf]) as the install resolved them.
    """
    changes = []
    for name in sorted(new):
        version, slug, language, asset_name, *rest = new[name]
        previous = old.get(name)
        if previous != version:
            changes.append(Change(name, slug, language, asset_name, previous, version, rest[0] if rest else None))
    return changes


def _version_block(notes: VersionNotes) -> str:
    heading = f"#### {notes.version}" + (" (withdrawn by the publisher)" if notes.withdrawn else "")
    english = notes.summary_en.strip()
    arabic = notes.summary_ar.strip()
    if arabic == english:
        arabic = ""
    parts = [heading]
    if english:
        parts.append(english)
    if arabic:
        parts.append(f'<div dir="rtl" lang="ar">\n\n{arabic}\n\n</div>')
    if not english and not arabic:
        parts.append("*No release notes provided.*")
    return "\n\n".join(parts)


def _entry_section(change: Change, notes: EntryNotes, budget: int) -> str:
    """One entry's notes in a collapsible block, cut to ``budget`` characters by leaving out the oldest."""
    span = f"{change.old_version} → {change.new_version}" if change.old_version else f"new, {change.new_version}"
    head = f"<details>\n<summary><code>{change.entry_name}</code>: {span}</summary>\n\n"
    tail = "\n\n</details>"
    blocks = [_version_block(v) for v in notes.versions] or ["*No release notes provided.*"]
    kept: list[str] = []
    used = len(head) + len(tail) + 120  # the "older versions" line
    for block in blocks:
        if used + len(block) + 2 > budget:
            break
        kept.append(block)
        used += len(block) + 2
    left_out = len(blocks) - len(kept)
    if left_out:
        where = f"see [the gallery page]({notes.url})" if notes.url else "see the asset's page in the Fanar gallery"
        kept.append(f"*…{left_out} more version(s): {where}.*")
    return head + "\n\n".join(kept) + tail


def render_pr_body(
    changes: list[Change],
    notes: dict[str, EntryNotes] | None,
    *,
    manifest_name: str,
    max_length: int = MAX_BODY_LENGTH,
) -> str:
    """The pull request body: a table of the updates, then each one's release notes.

    ``notes`` maps entry name to the registry's notes; None when the registry couldn't give
    them (an older registry, a network error), and the body then has the table only.
    """
    if not changes:
        return f"`quran-pm install --force` found no newer versions allowed by `{manifest_name}`.\n\n{FOOTER}"
    rows = ["| Asset | From | To |", "| --- | --- | --- |"]
    for change in changes:
        url = notes[change.entry_name].url if notes and change.entry_name in notes else None
        title = f"[{change.asset_name}]({url})" if url else change.asset_name
        language = f", `{change.language}`" if change.language else ""
        old = f"`{change.old_version}`" if change.old_version else "new"
        rows.append(f"| {title} (`{change.entry_name}`{language}) | {old} | `{change.new_version}` |")
    count = len(changes)
    intro = (
        f"Updates {count} Quran asset{'s' if count != 1 else ''} to the newest versions "
        f"`{manifest_name}` allows.\n\n" + "\n".join(rows)
    )
    if notes is None:
        return f"{intro}\n\n{FOOTER}"
    # Share what's left of the limit between the entries; one that needs less leaves the rest to the others.
    remaining = max_length - len(intro) - len(FOOTER) - len("\n\n### Release notes\n\n") - 8
    sections = []
    for index, change in enumerate(changes):
        budget = max(remaining // (count - index), 0)
        section = _entry_section(change, notes.get(change.entry_name, EntryNotes(change.entry_name)), budget)
        remaining -= len(section) + 2
        sections.append(section)
    return f"{intro}\n\n### Release notes\n\n" + "\n\n".join(sections) + f"\n\n{FOOTER}"

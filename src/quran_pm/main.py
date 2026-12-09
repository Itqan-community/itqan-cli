"""quran-pm entrypoint implementing the `quran-pm` command (alias `quran`)."""

from __future__ import annotations

import copy
import dataclasses
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import click

from quran_pm import (
    add,
    autoupdate,
    browse,
    changelog,
    credentials,
    flutter as flutter_pubspec,
    migrate,
    names,
    progress,
    shelves,
    updates,
)
from quran_pm.client import (
    DEFAULT_REGISTRY_URL,
    INVALID_API_KEY,
    CatalogLanguage,
    CatalogPackage,
    RegistryClient,
    ResolvedAssetPayload,
)
from quran_pm.columns_comment import refresh_blocks
from quran_pm.downloader import AssetDownloader
from quran_pm.exceptions import ManifestError, QuranPmError, RegistryApiError
from quran_pm.init_template import pick_samples, render_fallback, render_from_catalog, render_header
from quran_pm.lockfile import (
    AssetLockfile,
    LockfileEntry,
    LockfileState,
    evaluate_lockfile_state,
    serialize_lockfile,
)
from quran_pm.manifest import AssetManifest, load_manifest, parse_manifest_content, validate_assets_dir

DEFAULT_ASSETS_DIR = "assets"


@click.group()
@click.version_option(package_name="quran-pm", prog_name="quran-pm")
def cli() -> None:
    """quran-pm: the Quran package manager.

    Install and pin Quranic assets from Fanar, Itqan's Quranic data registry, in your project.
    """


def _run_install(
    manifest_path: str,
    lockfile_path: str,
    assets_dir: str | None,
    registry_url: str,
    api_key: str | None,
    force: bool,
    flutter: bool | None = None,
    no_progress: bool = False,
    changelog_file: str | None = None,
) -> int:
    m_path = Path(manifest_path)
    l_path = Path(lockfile_path)

    click.echo(f"Evaluating asset declarations in {m_path}...")
    state, manifest, lockfile = evaluate_lockfile_state(m_path, l_path)

    if state == LockfileState.ABSENT:
        click.echo(f"No manifest found at {m_path}. Nothing to install.", err=True)
        return 1

    if state == LockfileState.INVALID:
        click.echo("Error: Manifest or lockfile is invalid or malformed.", err=True)
        return 1

    if state == LockfileState.ORPHAN:
        click.echo(f"Error: Lockfile exists at {l_path} but manifest {m_path} is missing.", err=True)
        return 1

    # --assets-dir wins; otherwise the manifest's assets_dir, else "assets",
    # both relative to the manifest's folder.
    assert manifest is not None
    a_dir = Path(assets_dir) if assets_dir else m_path.parent / (manifest.assets_dir or DEFAULT_ASSETS_DIR)

    # --flutter opts in; after that the block it leaves in pubspec.yaml keeps every install
    # (a teammate's, CI's) updating it. Check the pubspec before downloading anything.
    pubspec = m_path.parent / flutter_pubspec.PUBSPEC
    if flutter is None:
        flutter = flutter_pubspec.has_managed_block(pubspec)
    if flutter:
        flutter_pubspec.check_pubspec(pubspec)

    client = RegistryClient(base_url=registry_url, api_key=api_key)
    downloader = AssetDownloader(assets_dir=a_dir)

    resolved_payloads: list[ResolvedAssetPayload] = []

    if state == LockfileState.FRESH and not force:
        assert lockfile is not None
        assert manifest is not None
        click.echo("Lockfile is FRESH. Installing locked versions...")
        # In FRESH mode, we query the registry with the locked exact pins
        resolved_payloads = client.resolve_manifest(_locked_requests(manifest, lockfile))
    else:
        # MISSING or STALE or force: Resolve against declared constraints
        assert manifest is not None
        if state == LockfileState.STALE:
            click.echo("Lockfile is STALE. Re-resolving against manifest...")
        else:
            click.echo("Resolving declared assets against package registry...")

        resolved_payloads = client.resolve_manifest(manifest.registry_requests)

        # Build the new lockfile in memory — do NOT write it yet.
        # We only commit the lockfile after every asset has been downloaded
        # successfully. This ensures the lockfile always reflects reality:
        # if a download fails halfway, the old lockfile is preserved.
        new_lock_entries: dict[str, LockfileEntry] = {}
        for item in resolved_payloads:
            declared = manifest.assets[item.entry_name]
            new_lock_entries[item.entry_name] = LockfileEntry(
                slug=item.entry_name,
                constraint=declared.version,
                version=item.resolved_version,
                asset=declared.asset if declared.asset != item.entry_name else None,
                language=declared.language,
                shelf=declared.shelf,
            )

        new_lockfile = AssetLockfile(
            lockfile_version=1,
            manifest_schema_version=manifest.schema_version,
            assets=new_lock_entries,
        )
        pending_lockfile_bytes = serialize_lockfile(new_lockfile)

    _warn_withdrawn(resolved_payloads)
    _warn_community(resolved_payloads)

    # --- Materialize assets BEFORE writing the lockfile ---
    # If any download fails, we raise immediately and the lockfile is untouched.
    click.echo(f"Materializing {len(resolved_payloads)} asset(s) into {a_dir}...")
    download_summary = []
    show_progress = progress.enabled(no_progress)

    for index, item in enumerate(resolved_payloads, start=1):
        bar = None
        if show_progress:
            bar = progress.DownloadProgress(
                f"({index}/{len(resolved_payloads)}) {item.entry_name} [{item.resolved_version}]"
            )
        try:
            res = downloader.materialize_asset(item, force=force, on_progress=bar)
        finally:
            if bar:
                bar.clear()
        status_str = "downloaded" if res.downloaded else "cached (up-to-date)"
        click.echo(f"  * {res.slug} [{res.version}]{shelves.label(item.shelf)}: {status_str} -> {res.target_path}")
        download_summary.append(res)

    # --- All downloads succeeded: now atomically write the lockfile ---
    if state != LockfileState.FRESH or force:
        # Write to a sibling temp file then rename — prevents a partial write
        # from leaving a corrupt lockfile if the process is interrupted.
        tmp_fd, tmp_path_str = __import__("tempfile").mkstemp(
            prefix=".quran_assets_lock_",
            suffix=".tmp",
            dir=l_path.parent,
        )
        tmp_lock = Path(tmp_path_str)
        try:
            with open(tmp_fd, "wb") as f:
                f.write(pending_lockfile_bytes)
            os.replace(tmp_lock, l_path)
            click.echo(f"Updated lockfile at {l_path}")
        except Exception:
            try:
                tmp_lock.unlink()
            except OSError:
                pass
            raise

    # The manifest's `# quran-pm:columns` notes follow what was actually installed. Only
    # those lines change: the file keeps its line endings, and a failure here only warns
    # (the assets and the lockfile are already in place).
    _refresh_column_notes(m_path, resolved_payloads)

    if flutter:
        folders = flutter_pubspec.asset_folders(pubspec.parent, [a_dir / res.slug for res in download_summary])
        if flutter_pubspec.update_pubspec(pubspec, folders, names.comment_prefix(m_path)):
            click.echo(f"Updated {pubspec}: {len(folders)} asset folder(s) under flutter: assets:")
        else:
            click.echo(f"{pubspec} already lists the asset folders.")

    if changelog_file:
        locked = {name: entry.version for name, entry in lockfile.assets.items()} if lockfile else {}
        _write_changelog(Path(changelog_file), client, m_path, locked, resolved_payloads)

    click.echo(f"Success! {len(download_summary)} asset(s) materialized successfully.")
    if not manifest.assets:
        click.echo(f"{m_path.name} has no assets yet: run `quran-pm browse` to add some, or uncomment its examples.")
    _notify_updates(resolved_payloads, manifest)
    return 0


def _write_changelog(
    path: Path,
    client: RegistryClient,
    m_path: Path,
    locked: dict[str, str],
    payloads: list[ResolvedAssetPayload],
) -> None:
    """Write the pull request body for what this install changed: a table of the updates and
    their release notes. Without the notes (an older registry, a network error) the table is
    still written; a failure here only warns, as the install itself has succeeded."""
    changes = changelog.changes_between(
        locked,
        {
            item.entry_name: (item.resolved_version, item.slug, item.language, item.asset_name, item.shelf)
            for item in payloads
        },
    )
    notes = None
    if changes:
        try:
            notes = client.changelog(changes)
        except QuranPmError as exc:
            click.echo(f"Warning: release notes left out of {path}: {exc.message}", err=True)
    body = changelog.render_pr_body(changes, notes, manifest_name=m_path.name)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body + "\n", encoding="utf-8")
    except OSError as exc:
        click.echo(f"Warning: could not write {path}: {exc}", err=True)
        return
    click.echo(f"Wrote the changes to {path}")


def _refresh_column_notes(m_path: Path, payloads: list[ResolvedAssetPayload]) -> None:
    """Rewrite the manifest's column notes to match ``payloads``, atomically."""
    raw = m_path.read_bytes()
    newline = "\r\n" if b"\r\n" in raw else "\n"
    text = raw.decode("utf-8").replace("\r\n", "\n")
    try:
        refreshed = refresh_blocks(text, payloads, names.comment_prefix(m_path) + "columns")
    except ManifestError as exc:
        click.echo(f"Warning: Could not update column notes in {m_path.name}: {exc.message}", err=True)
        return
    if refreshed == text:
        return
    tmp_fd, tmp_name = tempfile.mkstemp(prefix=".quran_assets_manifest_", suffix=".tmp", dir=m_path.parent)
    try:
        with open(tmp_fd, "wb") as f:
            f.write(refreshed.replace("\n", newline).encode("utf-8"))
        os.replace(tmp_name, m_path)
    except Exception:
        Path(tmp_name).unlink(missing_ok=True)
        raise
    click.echo(f"Updated column notes in {m_path.name}")


def _locked_requests(manifest: AssetManifest, lockfile: AssetLockfile) -> dict[str, dict[str, str]]:
    """Registry requests pinned to the lockfile's versions."""
    return {slug: manifest.assets[slug].to_request(version=entry.version) for slug, entry in lockfile.assets.items()}


def _notify_updates(resolved_payloads: list[ResolvedAssetPayload], manifest: AssetManifest) -> None:
    """Say, in a line or two, that newer versions exist. Withdrawn versions are
    left out: their warning already says to update. QURAN_PM_NO_UPDATE_NOTICE=1
    turns it off."""
    if (names.env("NO_UPDATE_NOTICE") or "").strip() not in ("", "0"):
        return
    current = [item for item in resolved_payloads if not item.withdrawn]
    for line in updates.summary_lines(updates.find_updates(current, manifest.raw_constraints)):
        click.echo(line)


@cli.command("install", short_help="Download the manifest's assets and write the lockfile.")
@click.option(
    "--manifest",
    "-m",
    "manifest_path",
    default=names.default_manifest,
    show_default=names.MANIFEST,
    help="Path to the manifest.",
)
@click.option(
    "--lockfile",
    "-l",
    "lockfile_path",
    default=names.default_lockfile,
    show_default=names.LOCKFILE,
    help="Path to the lockfile.",
)
@click.option(
    "--assets-dir",
    "-d",
    "assets_dir",
    default=None,
    help="Target directory for downloaded assets. Overrides the manifest's assets_dir "
    f"(default: '{DEFAULT_ASSETS_DIR}' next to the manifest).",
)
@click.option(
    "--registry-url",
    envvar=names.env_names("REGISTRY_URL"),
    default=DEFAULT_REGISTRY_URL,
    show_default=True,
    help="URL of the Fanar package registry API.",
)
@click.option(
    "--api-key",
    envvar=names.env_names("API_KEY"),
    default=None,
    help="API key for authentication & metrics attribution.",
)
@click.option(
    "--force",
    "-f",
    is_flag=True,
    default=False,
    help="Force re-resolution and re-download of assets.",
)
@click.option(
    "--flutter/--no-flutter",
    default=None,
    help="List the installed asset folders under `flutter: assets:` in the pubspec.yaml next to the manifest. "
    "Once used, later installs keep that list up to date without the flag.",
)
@click.option(
    "--no-progress",
    is_flag=True,
    default=False,
    help="Don't draw download progress. It's only drawn in a terminal, and not when TERM=dumb.",
)
@click.option(
    "--changelog-file",
    default=None,
    metavar="PATH",
    help="Write what the install changed, with each update's release notes, to PATH as Markdown "
    "(a pull request body; `quran-pm autoupdate`'s workflow uses it).",
)
def install_command(
    manifest_path: str,
    lockfile_path: str,
    assets_dir: str | None,
    registry_url: str,
    api_key: str | None,
    force: bool,
    flutter: bool | None = None,
    no_progress: bool = False,
    changelog_file: str | None = None,
) -> None:
    """Install the assets declared in the manifest (quran-assets.yaml)."""
    api_key = _api_key(api_key, registry_url)
    try:
        exit_code = _run_install(
            manifest_path=manifest_path,
            lockfile_path=lockfile_path,
            assets_dir=assets_dir,
            registry_url=registry_url,
            api_key=api_key,
            force=force,
            flutter=flutter,
            no_progress=no_progress,
            changelog_file=changelog_file,
        )
        sys.exit(exit_code)
    except QuranPmError as exc:
        click.echo(f"Error: {exc.message}", err=True)
        # A rejected key fails every catalog call too, so there is nothing more to explain.
        if isinstance(exc, RegistryApiError) and exc.status_code in (401, 403) and exc.error_name != INVALID_API_KEY:
            _explain_access(Path(manifest_path), registry_url, api_key)
        sys.exit(exc.exit_code)
    except Exception as exc:
        click.echo(f"Unexpected error: {exc}", err=True)
        sys.exit(1)


def _warn_withdrawn(resolved_payloads: list[ResolvedAssetPayload]) -> None:
    """Warn about versions the publisher withdrew by going back to an earlier one:
    they still install from an exact pin, but new resolutions skip them."""
    for item in resolved_payloads:
        if not item.withdrawn:
            continue
        reason = f": {item.withdrawal_reason}" if item.withdrawal_reason else "."
        click.secho(
            f"Warning: {item.entry_name} {item.resolved_version} was withdrawn by its publisher{reason}\n"
            "  Run `quran-pm install --force` to move to a supported version "
            "(or change its version in your manifest if it is pinned there).",
            fg="yellow",
            err=True,
        )


def _warn_community(resolved_payloads: list[ResolvedAssetPayload]) -> None:
    """Say which packages come from shelves, once per install."""
    community = sorted({item.shelf for item in resolved_payloads if item.shelf})
    if community:
        click.secho(
            f"Note: {len([i for i in resolved_payloads if i.shelf])} community package(s) from "
            f"{', '.join(community)}. {shelves.COMMUNITY_NOTICE}",
            fg="yellow",
            err=True,
        )


def _interactive_terminal() -> bool:
    """Whether a person is at the keyboard to answer prompts."""
    return sys.stdin.isatty() and sys.stdout.isatty()


def _api_key(api_key: str | None, registry_url: str) -> str | None:
    """--api-key / QURAN_PM_API_KEY when given, else the key `quran-pm login` saved for this registry."""
    if api_key:
        return api_key
    try:
        return credentials.load_api_key(registry_url)
    except QuranPmError as exc:
        click.echo(f"Warning: {exc.message}", err=True)
        return None


def _explain_access(m_path: Path, registry_url: str, api_key: str | None) -> None:
    """After a 401/403, name the manifest's assets the caller can't install
    and where to request access. Best effort: stays quiet if it can't tell."""
    try:
        manifest = load_manifest(m_path)
        catalog = {p.slug: p for p in RegistryClient(base_url=registry_url, api_key=api_key).list_all_packages()}
    except QuranPmError:
        return
    declared = {entry.asset or entry.slug for entry in manifest.assets.values()}
    for line in browse.access_footer([catalog[slug] for slug in sorted(declared) if slug in catalog], bool(api_key)):
        click.echo(line, err=True)


# Alias: `quran-pm sync` runs `install`
sync_command = copy.copy(install_command)
sync_command.short_help = "Same as `quran-pm install`."
cli.add_command(sync_command, name="sync")


@cli.command("outdated", short_help="List installed assets that have newer versions.")
@click.option(
    "--manifest",
    "-m",
    "manifest_path",
    default=names.default_manifest,
    show_default=names.MANIFEST,
    help="Path to the manifest.",
)
@click.option(
    "--lockfile",
    "-l",
    "lockfile_path",
    default=names.default_lockfile,
    show_default=names.LOCKFILE,
    help="Path to the lockfile.",
)
@click.option("--json", "as_json", is_flag=True, default=False, help="Print the list as JSON.")
@click.option(
    "--registry-url",
    envvar=names.env_names("REGISTRY_URL"),
    default=DEFAULT_REGISTRY_URL,
    show_default=True,
    help="URL of the Fanar package registry API.",
)
@click.option(
    "--api-key",
    envvar=names.env_names("API_KEY"),
    default=None,
    help="API key for authentication & metrics attribution.",
)
def outdated_command(
    manifest_path: str, lockfile_path: str, as_json: bool, registry_url: str, api_key: str | None
) -> None:
    """List the locked assets that have newer versions.

    "In range" is the newest version the manifest's range allows, which
    `quran-pm install --force` installs. "Latest" is the newest version overall;
    when the range doesn't allow it, change the range in the manifest to get it.
    Downloads nothing and changes no files.
    """
    m_path = Path(manifest_path)
    state, manifest, lockfile = evaluate_lockfile_state(m_path, Path(lockfile_path))
    if state != LockfileState.FRESH:
        reasons = {
            LockfileState.ABSENT: f"No manifest found at {m_path}.",
            LockfileState.INVALID: "Manifest or lockfile is invalid or malformed.",
            LockfileState.ORPHAN: f"Lockfile exists but manifest {m_path} is missing.",
            LockfileState.MISSING: "No lockfile yet: run `quran-pm install` first.",
            LockfileState.STALE: "The lockfile doesn't match the manifest: run `quran-pm install` first.",
        }
        click.echo(f"Error: {reasons[state]}", err=True)
        sys.exit(1)
    assert manifest is not None and lockfile is not None

    api_key = _api_key(api_key, registry_url)
    try:
        client = RegistryClient(base_url=registry_url, api_key=api_key)
        payloads = client.resolve_manifest(_locked_requests(manifest, lockfile)) if lockfile.assets else []
    except QuranPmError as exc:
        click.echo(f"Error: {exc.message}", err=True)
        sys.exit(exc.exit_code)

    found = updates.find_updates(payloads, manifest.raw_constraints)
    if as_json:
        click.echo(
            json.dumps(
                [
                    {
                        "name": u.name,
                        "installed": u.installed,
                        "in_range": u.in_range,
                        "latest": u.beyond_range or u.in_range,
                    }
                    for u in found
                ],
                indent=2,
            )
        )
    elif found:
        click.echo(updates.render_table(found))
    elif payloads and all(item.latest_version is None for item in payloads):
        click.echo("The registry didn't report newer versions; it may not support this yet.")
    else:
        click.echo("All assets are up to date.")


@cli.command("init", short_help="Create quran-assets.yaml with example assets.")
@click.option(
    "--manifest",
    "-m",
    "manifest_path",
    default=names.default_manifest,
    show_default=names.MANIFEST,
    help="Path of the manifest to create.",
)
@click.option(
    "--assets-dir",
    "-d",
    "assets_dir",
    default=DEFAULT_ASSETS_DIR,
    show_default=True,
    help="Folder, relative to the manifest, that `quran-pm install` downloads into.",
)
@click.option(
    "--registry-url",
    envvar=names.env_names("REGISTRY_URL"),
    default=DEFAULT_REGISTRY_URL,
    show_default=True,
    help="URL of the Fanar package registry API.",
)
@click.option(
    "--api-key",
    envvar=names.env_names("API_KEY"),
    default=None,
    help="API key; without one, only open-access assets are suggested.",
)
@click.option("--force", "-f", is_flag=True, default=False, help="Overwrite an existing manifest.")
def init_command(manifest_path: str, assets_dir: str, registry_url: str, api_key: str | None, force: bool) -> None:
    """Create quran-assets.yaml with commented-out example assets.

    The examples are real assets from the registry, or placeholders when it
    can't be reached. Uncomment the ones you want, or add assets with
    `quran-pm browse`, which init offers to run when used in a terminal.
    """
    m_path = Path(manifest_path)
    if m_path.exists() and not force:
        click.echo(f"Error: {m_path} already exists. Use --force to overwrite it.", err=True)
        sys.exit(1)

    api_key = _api_key(api_key, registry_url)
    try:
        validate_assets_dir(assets_dir)
        client = RegistryClient(base_url=registry_url, api_key=api_key)
        packages = client.list_packages(open_access=None if api_key else True)
        samples = pick_samples([p for p in packages if browse.can_install(p, has_api_key=bool(api_key))])
        if samples:
            content = render_from_catalog(samples, assets_dir)
        else:
            click.echo("Warning: the registry has no installable assets yet; writing commented examples.", err=True)
            content = render_fallback(assets_dir, reason="The registry had no installable assets,")
    except RegistryApiError as exc:
        click.echo(f"Warning: Could not reach the registry ({exc.message}); writing commented examples.", err=True)
        samples = []
        content = render_fallback(assets_dir, reason="Could not reach the registry,")
    except QuranPmError as exc:
        click.echo(f"Error: {exc.message}", err=True)
        sys.exit(exc.exit_code)

    parse_manifest_content(content.encode("utf-8"))  # never write a manifest `install` would reject
    m_path.parent.mkdir(parents=True, exist_ok=True)
    m_path.write_text(content, encoding="utf-8")
    examples = f" with {len(samples)} commented-out example asset(s)" if samples else " with commented-out examples"
    click.echo(f"Created {m_path}{examples}.")
    if _interactive_terminal():
        import questionary

        if questionary.confirm("Run `quran-pm browse` now to pick assets to add?", default=True).ask():
            browse_command.callback(
                query=None,
                category=None,
                tag=None,
                manifest_path=str(m_path),
                lockfile_path=names.default_lockfile(),
                interactive=True,
                as_json=False,
                registry_url=registry_url,
                api_key=api_key,
            )
            return
    click.echo("Next, run `quran-pm browse` to find assets and add them to it, or uncomment the examples.")
    if flutter_pubspec.is_flutter_project(m_path.parent / flutter_pubspec.PUBSPEC):
        click.echo(
            f"Then run `quran-pm install --flutter` to download them and list them in {flutter_pubspec.PUBSPEC}."
        )
    else:
        click.echo("Then run `quran-pm install` to download them.")


@cli.command("browse", short_help="Search the catalog and add assets to the manifest.")
@click.argument("query", required=False)
@click.option("--category", "-c", default=None, help="Only assets of this category (mushaf, font, text, ...).")
@click.option("--tag", "-t", default=None, help="Only text assets with this tag (tafsir, translation, ...).")
@click.option(
    "--manifest",
    "-m",
    "manifest_path",
    default=names.default_manifest,
    show_default=names.MANIFEST,
    help="Manifest to add the picked assets to; created if missing.",
)
@click.option(
    "--lockfile",
    "-l",
    "lockfile_path",
    default=names.default_lockfile,
    show_default=names.LOCKFILE,
    help="Lockfile used if you choose to install right away.",
)
@click.option(
    "--interactive/--no-interactive",
    default=None,
    help="Pick assets to add (default when run in a terminal) or just print the list.",
)
@click.option(
    "--json", "as_json", is_flag=True, default=False, help="Print the list as JSON (implies --no-interactive)."
)
@click.option(
    "--registry-url",
    envvar=names.env_names("REGISTRY_URL"),
    default=DEFAULT_REGISTRY_URL,
    show_default=True,
    help="URL of the Fanar package registry API.",
)
@click.option(
    "--api-key",
    envvar=names.env_names("API_KEY"),
    default=None,
    help="API key; without one, assets that need access approval can't be picked.",
)
def browse_command(
    query: str | None,
    category: str | None,
    tag: str | None,
    manifest_path: str,
    lockfile_path: str,
    interactive: bool | None,
    as_json: bool,
    registry_url: str,
    api_key: str | None,
) -> None:
    """Browse installable assets and add them to the manifest.

    QUERY searches names, slugs, descriptions, publishers and tags on the registry;
    without it, every asset is listed and you can filter by typing in the picker.
    """
    if interactive is None:
        interactive = _interactive_terminal()
    if as_json:
        interactive = False
    m_path = Path(manifest_path)
    api_key = _api_key(api_key, registry_url)

    try:
        manifest = load_manifest(m_path) if m_path.exists() else None
        targets = browse.manifest_targets(manifest)
        client = RegistryClient(base_url=registry_url, api_key=api_key)
        packages = client.list_all_packages(search=query, category=category, tag=tag)
        # Then the community packages of the shelves the manifest subscribed to.
        for address in manifest.shelves if manifest is not None else ():
            try:
                packages += client.list_all_packages(search=query, category=category, tag=tag, shelf=address)
            except RegistryApiError as exc:
                click.echo(f"Warning: skipped the shelf {address}: {exc.message}", err=True)
    except QuranPmError as exc:
        click.echo(f"Error: {exc.message}", err=True)
        sys.exit(exc.exit_code)

    if as_json:
        click.echo(json.dumps(browse.to_json(packages, targets), ensure_ascii=False, indent=2))
        return
    if not packages:
        click.echo("No assets match." if query or category or tag else "The registry has no installable assets yet.")
        return
    if not interactive:
        click.echo(browse.render_table(packages, targets))
        if targets:
            click.echo(f"\n* already in {m_path}")
        for line in browse.access_footer(packages, has_api_key=bool(api_key)):
            click.echo(line)
        return

    picked = browse.pick_packages(packages, targets, has_api_key=bool(api_key))
    if not picked:
        click.echo("Nothing added.")
        return
    click.echo(f"Picked: {', '.join(package.slug for package in picked)}")
    picks: list[tuple[CatalogPackage, CatalogLanguage]] = []
    for package in picked:
        languages = browse.pick_languages(package, targets)
        if languages is None:  # Ctrl-C
            click.echo("Nothing added.")
            return
        if len(browse.missing_languages(targets, package)) > 1:
            click.echo(f"  {package.slug}: {', '.join(lang.language or 'source' for lang in languages) or 'none'}")
        picks += [(package, language) for language in languages]

    try:
        added = _add_to_manifest(m_path, manifest, picks)
    except QuranPmError as exc:
        click.echo(f"Error: {exc.message}", err=True)
        sys.exit(exc.exit_code)
    if not added:
        click.echo("Nothing added.")
        return
    click.echo(f"Added {len(added)} asset(s) to {m_path}: {', '.join(added)}")

    import questionary

    # In a Flutter project, offer the install that also lists the folders in pubspec.yaml;
    # the question names --flutter, so saying yes is the opt-in.
    flutter = flutter_pubspec.is_flutter_project(m_path.parent / flutter_pubspec.PUBSPEC)
    command = "quran-pm install --flutter" if flutter else "quran-pm install"
    if questionary.confirm(f"Run `{command}` now?", default=True).ask():
        install_command.callback(
            manifest_path=str(m_path),
            lockfile_path=lockfile_path,
            assets_dir=None,
            registry_url=registry_url,
            api_key=api_key,
            force=False,
            flutter=True if flutter else None,
        )
    else:
        click.echo(f"Run `{command}` when you're ready to download them.")


def _add_to_manifest(
    m_path: Path, manifest: AssetManifest | None, picks: list[tuple[CatalogPackage, CatalogLanguage]]
) -> list[str]:
    """Write the picked assets into the manifest (creating it if needed) and
    return the new entry names."""
    entries, warnings = browse.plan_entries(picks, manifest)
    for warning in warnings:
        click.echo(f"Warning: {warning}", err=True)
    if not entries:
        return []
    content = m_path.read_text(encoding="utf-8") if manifest is not None else render_header(DEFAULT_ASSETS_DIR)
    updated = browse.add_entries(content, entries, names.comment_prefix(m_path) + "columns")
    for shelf in dict.fromkeys(entry.package.shelf for entry in entries if entry.package.shelf):
        updated = shelves.add_shelf(updated, shelf)
    m_path.parent.mkdir(parents=True, exist_ok=True)
    m_path.write_text(updated, encoding="utf-8")
    return [entry.name for entry in entries]


@cli.command("add", short_help="Add assets to the manifest and install them.")
@click.argument("specs", nargs=-1, required=True, metavar="ASSET[@RANGE]...")
@click.option(
    "--language", "-L", default=None, help="Language to add, such as `en`. Default: each asset's source language."
)
@click.option(
    "--install/--no-install",
    default=True,
    show_default=True,
    help="Install right after editing the manifest, or only edit it.",
)
@click.option(
    "--manifest",
    "-m",
    "manifest_path",
    default=names.default_manifest,
    show_default=names.MANIFEST,
    help="Manifest to add the assets to; created if missing.",
)
@click.option(
    "--lockfile",
    "-l",
    "lockfile_path",
    default=names.default_lockfile,
    show_default=names.LOCKFILE,
    help="Path to the lockfile.",
)
@click.option(
    "--registry-url",
    envvar=names.env_names("REGISTRY_URL"),
    default=DEFAULT_REGISTRY_URL,
    show_default=True,
    help="URL of the Fanar package registry API.",
)
@click.option(
    "--api-key",
    envvar=names.env_names("API_KEY"),
    default=None,
    help="API key; needed for assets that need access approval.",
)
def add_command(
    specs: tuple[str, ...],
    language: str | None,
    install: bool,
    manifest_path: str,
    lockfile_path: str,
    registry_url: str,
    api_key: str | None,
) -> None:
    """Add assets to the manifest, then install them.

    ASSET is the asset's name in the catalog, as `quran-pm browse` shows it. Add
    @RANGE to choose which versions it accepts, as in `tafsir-jalalayn@~2.1`;
    without it, the entry accepts the newest version and later compatible ones
    (`^`). An asset already in the manifest gets the new range. The manifest is
    created if missing.

    A community package from a shelf is named `<owner>/<shelf>/<slug>`; adding one
    also adds its shelf to the manifest. A bare name is an official package, or else
    a package on one of the manifest's shelves.
    """
    m_path = Path(manifest_path)
    api_key = _api_key(api_key, registry_url)
    try:
        requested = [add.parse_spec(spec) for spec in specs]
        manifest = load_manifest(m_path) if m_path.exists() else None
        content = m_path.read_text(encoding="utf-8") if manifest is not None else render_header(DEFAULT_ASSETS_DIR)
        client = RegistryClient(base_url=registry_url, api_key=api_key)

        picks: list[tuple[CatalogPackage, CatalogLanguage]] = []
        constraints: dict[tuple[str, str], str] = {}
        blocked: list[CatalogPackage] = []
        changed: list[str] = []
        for slug, constraint in requested:
            package = _find_package(client, slug, manifest.shelves if manifest is not None else ())
            if not browse.can_install(package, has_api_key=bool(api_key)):
                blocked.append(package)
                continue
            rendition = add.pick_language(package, language)
            existing = add.existing_entry(manifest, package, rendition)
            if existing is None:
                picks.append((package, rendition))
                if constraint:
                    constraints[(package.slug, rendition.language)] = constraint
            elif constraint and manifest.assets[existing].version != constraint:
                content = add.set_entry_version(content, existing, constraint)
                changed.append(f"{existing} → {constraint}")
            else:
                click.echo(f"{existing} is already in {m_path.name}.")
        if blocked:
            slugs = ", ".join(package.slug for package in blocked)
            click.echo(f"Error: You don't have access to {slugs}.", err=True)
            for line in browse.access_footer(blocked, has_api_key=bool(api_key)):
                click.echo(line, err=True)
            sys.exit(1)

        entries, warnings = browse.plan_entries(picks, manifest)
        for warning in warnings:
            click.echo(f"Warning: {warning}", err=True)
        entries = [
            dataclasses.replace(entry, constraint=constraints.get((entry.package.slug, entry.language.language)))
            for entry in entries
        ]
        if entries:
            content = browse.add_entries(content, entries, names.comment_prefix(m_path) + "columns")
            # `add <owner>/<shelf>/<slug>` subscribes to the shelf, like `brew install user/tap/formula`.
            for shelf in dict.fromkeys(entry.package.shelf for entry in entries if entry.package.shelf):
                content = shelves.add_shelf(content, shelf)
        if entries or changed:
            m_path.parent.mkdir(parents=True, exist_ok=True)
            m_path.write_text(content, encoding="utf-8")
    except QuranPmError as exc:
        click.echo(f"Error: {exc.message}", err=True)
        sys.exit(exc.exit_code)

    if entries:
        click.echo(f"Added to {m_path}: {', '.join(entry.name for entry in entries)}")
        community = [browse.package_name(entry.package) for entry in entries if entry.package.shelf]
        if community:
            click.secho(f"Community package(s): {', '.join(community)}. {shelves.COMMUNITY_NOTICE}", fg="yellow")
    if changed:
        click.echo(f"Updated in {m_path}: {', '.join(changed)}")
    if not install:
        click.echo("Run `quran-pm install` when you're ready to download them.")
        return
    install_command.callback(
        manifest_path=str(m_path),
        lockfile_path=lockfile_path,
        assets_dir=None,
        registry_url=registry_url,
        api_key=api_key,
        force=False,
    )


def _find_package(client: RegistryClient, name: str, manifest_shelves: tuple[str, ...] = ()) -> CatalogPackage:
    """The catalog asset named ``name``: ``<owner>/<shelf>/<slug>`` names a community
    package; a bare slug is looked up among the official packages first, then on the
    manifest's shelves, so official packages win on name clashes.

    Raises:
        QuranPmError when there is no installable asset by that name, or a bare slug is
            on several of the manifest's shelves.
    """
    shelf, slug = shelves.split_package(name)
    if shelf is not None:
        package = next((p for p in client.list_all_packages(search=slug, shelf=shelf) if p.slug == slug), None)
        if package is None:
            raise QuranPmError(f"The shelf {shelf} has no installable package named {slug!r}.")
        return package
    package = next((p for p in client.list_all_packages(search=slug) if p.slug == slug), None)
    if package is not None:
        return package
    found: list[CatalogPackage] = []
    for address in manifest_shelves:
        try:
            found += [p for p in client.list_all_packages(search=slug, shelf=address) if p.slug == slug]
        except RegistryApiError as exc:
            click.echo(f"Warning: skipped the shelf {address}: {exc.message}", err=True)
    if len(found) == 1:
        click.echo(f"{slug} isn't an official package; using the community package {browse.package_name(found[0])}.")
        return found[0]
    if found:
        options = ", ".join(browse.package_name(p) for p in found)
        raise QuranPmError(f"{slug!r} is on several of your shelves; name the one you want: {options}.")
    raise QuranPmError(f"No installable asset named {slug!r}. Search for it with `quran-pm browse {slug}`.")


_MANIFEST_OPTION = click.option(
    "--manifest",
    "-m",
    "manifest_path",
    default=names.default_manifest,
    show_default=names.MANIFEST,
    help="Path to the manifest.",
)
_REGISTRY_OPTION = click.option(
    "--registry-url",
    envvar=names.env_names("REGISTRY_URL"),
    default=DEFAULT_REGISTRY_URL,
    show_default=True,
    help="URL of the Fanar package registry API.",
)


@cli.group("shelf", short_help="Add, list and remove shelves (community package sources).")
def shelf_group() -> None:
    """Shelves are community package sources, like Homebrew taps or apt PPAs.

    A publisher on Fanar releases packages on its own shelf without Itqan review.
    Add a shelf to find its packages with `quran-pm browse` and `quran-pm add <slug>`,
    or add one package directly as `quran-pm add <owner>/<shelf>/<slug>`. Official
    packages always win on name clashes.
    """


@shelf_group.command("add", short_help="Add a shelf to the manifest.")
@click.argument("address", metavar="OWNER/SHELF")
@_MANIFEST_OPTION
@_REGISTRY_OPTION
def shelf_add_command(address: str, manifest_path: str, registry_url: str) -> None:
    """Check that the shelf OWNER/SHELF exists and add it to the manifest (created if missing)."""
    m_path = Path(manifest_path)
    try:
        address = shelves.parse_address(address)
        info = RegistryClient(base_url=registry_url).get_shelf(address)
        content = m_path.read_text(encoding="utf-8") if m_path.exists() else render_header(DEFAULT_ASSETS_DIR)
        updated = shelves.add_shelf(content, address)
    except QuranPmError as exc:
        click.echo(f"Error: {exc.message}", err=True)
        sys.exit(exc.exit_code)
    if updated == content and m_path.exists():
        click.echo(f"{address} is already in {m_path.name}.")
        return
    m_path.parent.mkdir(parents=True, exist_ok=True)
    m_path.write_text(updated, encoding="utf-8")
    click.echo(f"Added the shelf {address} ({info.name}, by {info.publisher_name}) to {m_path}.")
    click.secho(shelves.COMMUNITY_NOTICE, fg="yellow")
    click.echo(f"Find its packages with `quran-pm browse`, or add one with `quran-pm add {address}/<slug>`.")


@shelf_group.command("list", short_help="List the manifest's shelves, or every shelf.")
@click.option("--all", "show_all", is_flag=True, default=False, help="List every shelf on the registry.")
@click.option("--json", "as_json", is_flag=True, default=False, help="Print the list as JSON.")
@_MANIFEST_OPTION
@_REGISTRY_OPTION
def shelf_list_command(show_all: bool, as_json: bool, manifest_path: str, registry_url: str) -> None:
    """List the shelves the manifest uses, with how many of its entries come from each."""
    m_path = Path(manifest_path)
    try:
        client = RegistryClient(base_url=registry_url)
        if show_all:
            found = client.list_shelves()
            rows = [(info.address, str(info.package_count or 0), info.name, info.publisher_name) for info in found]
            header = ("SHELF", "PACKAGES", "NAME", "PUBLISHER")
            data = [dataclasses.asdict(info) for info in found]
        else:
            manifest = load_manifest(m_path) if m_path.exists() else None
            addresses = list(manifest.shelves) if manifest is not None else []
            for entry in manifest.assets.values() if manifest is not None else ():
                if entry.shelf and entry.shelf not in addresses:
                    addresses.append(entry.shelf)  # an entry naming a shelf the list lacks
            rows, data = [], []
            for address in addresses:
                used = len(shelves.entries_using(manifest, address))
                try:
                    info = client.get_shelf(address)
                    name, publisher, status = info.name, info.publisher_name, "ok"
                except RegistryApiError as exc:
                    name, publisher = "-", "-"
                    status = exc.error_name or "unreachable"
                rows.append((address, str(used), name, publisher, status))
                data.append(
                    {"address": address, "entries": used, "name": name, "publisher": publisher, "status": status}
                )
            header = ("SHELF", "ENTRIES", "NAME", "PUBLISHER", "STATUS")
    except QuranPmError as exc:
        click.echo(f"Error: {exc.message}", err=True)
        sys.exit(exc.exit_code)
    if as_json:
        click.echo(json.dumps(data, ensure_ascii=False, indent=2))
        return
    if not rows:
        click.echo(
            "No shelves yet."
            if show_all
            else f"{m_path.name} uses no shelves. Add one with `quran-pm shelf add <owner>/<shelf>`."
        )
        return
    table = [header, *rows]
    widths = [max(len(row[col]) for row in table) for col in range(len(header) - 1)]
    for row in table:
        click.echo("  ".join([cell.ljust(width) for cell, width in zip(row, widths)] + [row[-1]]))
    click.echo(f"\n{shelves.COMMUNITY_NOTICE}")


@shelf_group.command("remove", short_help="Remove a shelf from the manifest.")
@click.argument("address", metavar="OWNER/SHELF")
@_MANIFEST_OPTION
def shelf_remove_command(address: str, manifest_path: str) -> None:
    """Remove OWNER/SHELF from the manifest's shelves. Remove the entries that install
    its packages first; the command lists them."""
    m_path = Path(manifest_path)
    try:
        address = shelves.parse_address(address)
        if not m_path.exists():
            raise QuranPmError(f"No manifest found at {m_path}.")
        content = m_path.read_text(encoding="utf-8")
        manifest = parse_manifest_content(content.encode("utf-8"))
        using = shelves.entries_using(manifest, address)
        if using:
            raise QuranPmError(
                f"{', '.join(using)} still install(s) packages from {address}; remove those entries first."
            )
        if address not in manifest.shelves:
            raise QuranPmError(f"{m_path.name} has no shelf {address}.")
        m_path.write_text(shelves.remove_shelf(content, address), encoding="utf-8")
    except QuranPmError as exc:
        click.echo(f"Error: {exc.message}", err=True)
        sys.exit(exc.exit_code)
    click.echo(f"Removed the shelf {address} from {m_path}.")


@cli.command("autoupdate", short_help="Add a GitHub Actions workflow that opens pull requests for asset updates.")
@click.option(
    "--manifest",
    "-m",
    "manifest_path",
    default=names.default_manifest,
    show_default=names.MANIFEST,
    help="Path to the manifest.",
)
@click.option(
    "--lockfile",
    "-l",
    "lockfile_path",
    default=names.default_lockfile,
    show_default=names.LOCKFILE,
    help="Path to the lockfile.",
)
@click.option(
    "--schedule",
    default=autoupdate.DEFAULT_SCHEDULE,
    show_default=True,
    help="When the workflow runs, as a cron expression in UTC.",
)
@click.option(
    "--flutter/--no-flutter",
    default=None,
    help="Run the install with --flutter so pubspec.yaml stays in step. "
    "Default: on when a Flutter pubspec.yaml is next to the manifest.",
)
@click.option(
    "--output",
    "-o",
    "output_path",
    default=None,
    help=f"Where to write the workflow. Default: .github/workflows/{autoupdate.WORKFLOW_FILE} in the repository root.",
)
@click.option("--force", "-f", is_flag=True, default=False, help="Overwrite an existing workflow file.")
def autoupdate_command(
    manifest_path: str,
    lockfile_path: str,
    schedule: str,
    flutter: bool | None,
    output_path: str | None,
    force: bool,
) -> None:
    """Add a GitHub Actions workflow that keeps your assets up to date.

    On a schedule, the workflow runs `quran-pm install --force`, which picks the
    newest versions your manifest allows, and opens a pull request (or updates
    the open one) when that changes the lockfile. It runs from the current
    folder with the --manifest and --lockfile given here.
    """
    cwd = Path.cwd().resolve()
    m_path = Path(manifest_path)
    try:
        schedule = autoupdate.validate_schedule(schedule)
        if not m_path.is_file():
            raise ManifestError(f"No manifest found at {m_path}. Run `quran-pm init` or `quran-pm add` first.")
        root = autoupdate.find_repo_root(cwd)
        if root is None:
            click.echo("Warning: not in a git repository; treating the current folder as its root.", err=True)
            root = cwd
        workdir = autoupdate.relative_to_root(cwd, root, "current folder")
        install_args = ["--force"]
        for flag, value, defaults in (
            ("-m", manifest_path, (names.MANIFEST, names.OLD_MANIFEST)),
            ("-l", lockfile_path, (names.LOCKFILE, names.OLD_LOCKFILE)),
        ):
            autoupdate.relative_to_root(cwd / value, root, "file")  # the runner only has the repository
            relative = Path(os.path.relpath((cwd / value).resolve(), cwd)).as_posix()
            if relative not in defaults:  # `quran-pm install` finds either name by itself
                install_args += [flag, relative]
        if flutter is None:
            flutter = flutter_pubspec.is_flutter_project(m_path.parent / flutter_pubspec.PUBSPEC)
        if flutter:
            install_args.append("--flutter")
        out = Path(output_path) if output_path else root / ".github" / "workflows" / autoupdate.WORKFLOW_FILE
        # A workflow written under the old name is replaced by the new one, not run alongside it.
        old = None if output_path else root / ".github" / "workflows" / autoupdate.OLD_WORKFLOW_FILE
        existing = out if out.exists() else old if old is not None and old.exists() else None
        if existing is not None and not force:
            raise QuranPmError(f"{existing} already exists. Use --force to overwrite it.")
        content = autoupdate.render_workflow(
            install_args=install_args, working_directory=str(workdir), schedule=schedule
        )
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(content, encoding="utf-8")
        if old is not None and old.exists():
            old.unlink()
            click.echo(f"Removed {old.relative_to(root)}, the workflow's old name.")
    except QuranPmError as exc:
        click.echo(f"Error: {exc.message}", err=True)
        sys.exit(exc.exit_code)
    except OSError as exc:
        click.echo(f"Error: Could not write the workflow: {exc}", err=True)
        sys.exit(1)

    shown = out.resolve().relative_to(root) if out.resolve().is_relative_to(root) else out
    click.echo(f"Created {shown}.")
    click.echo("Next:")
    click.echo("  1. Commit it and push it to your default branch; schedules only run from there.")
    click.echo("  2. Turn on Settings > Actions > General > Allow GitHub Actions to create and approve pull requests.")
    click.echo("  3. If any asset needs access approval, add your key as the QURAN_PM_API_KEY repository secret.")
    click.echo(
        "Pull requests opened with the default GITHUB_TOKEN don't start your other workflows; give the "
        "create-pull-request step a `token:` from a GitHub App or a personal access token if you want CI on them."
    )


# Where users create API keys in the CMS web app.
API_KEYS_PAGE = "https://cms.itqan.dev/account/api-keys"


@cli.command("login", short_help="Save your API key for assets that need approval.")
@click.option(
    "--registry-url",
    envvar=names.env_names("REGISTRY_URL"),
    default=DEFAULT_REGISTRY_URL,
    show_default=True,
    help="Registry the key is for.",
)
@click.option("--api-key", default=None, help="The key; prompted for (hidden) when omitted.")
def login_command(registry_url: str, api_key: str | None) -> None:
    """Save your API key so commands can install assets you have approved access to.

    The key is checked against the registry first, then saved for that registry
    in your user config folder, readable only by you. --api-key or QURAN_PM_API_KEY
    on another command still take precedence over the saved key.
    """
    if not api_key:
        click.echo(f"Create an API key at {API_KEYS_PAGE}")
        api_key = click.prompt("API key", hide_input=True).strip()
    try:
        account = RegistryClient(base_url=registry_url, api_key=api_key).whoami()
    except RegistryApiError as exc:
        if exc.status_code == 401:
            click.echo(f"Error: {registry_url} did not accept that API key. Nothing was saved.", err=True)
            sys.exit(1)
        if exc.status_code != 404:
            click.echo(f"Error: {exc.message}", err=True)
            sys.exit(exc.exit_code)
        account = None  # a registry without the key check: save the key unverified
        click.echo(f"Warning: {registry_url} can't check API keys; saving it unverified.", err=True)
    except QuranPmError as exc:
        click.echo(f"Error: {exc.message}", err=True)
        sys.exit(exc.exit_code)
    try:
        path = credentials.save_api_key(registry_url, api_key)
    except QuranPmError as exc:
        click.echo(f"Error: {exc.message}", err=True)
        sys.exit(exc.exit_code)
    if account is None:
        who = ""
    elif account.name and account.name != account.email:
        who = f" as {account.name} <{account.email}>"
    else:
        who = f" as {account.email}"
    click.echo(f"Logged in to {registry_url}{who}. Key saved in {path}.")


@cli.command("request-access", short_help="Ask a publisher for access to an asset that needs approval.")
@click.argument("slug")
@click.option(
    "--intended-use",
    "-u",
    type=click.Choice(["commercial", "non-commercial"]),
    default=None,
    help="How you will use the asset; asked for in a terminal when omitted.",
)
@click.option("--purpose", "-p", default=None, help="Why you need it; the publisher sees this. Optional.")
@click.option(
    "--registry-url",
    envvar=names.env_names("REGISTRY_URL"),
    default=DEFAULT_REGISTRY_URL,
    show_default=True,
    help="URL of the Fanar package registry API.",
)
@click.option(
    "--api-key",
    envvar=names.env_names("API_KEY"),
    default=None,
    help="API key; the one from `quran-pm login` by default.",
)
def request_access_command(
    slug: str, intended_use: str | None, purpose: str | None, registry_url: str, api_key: str | None
) -> None:
    """Request access to SLUG, an asset its publisher approves developer by developer.

    Needs an API key (`quran-pm login`). Asking again while a request is pending
    does nothing new; it only reports the status. Once the publisher approves,
    `quran-pm install` can download the asset.
    """
    api_key = _api_key(api_key, registry_url)
    if not api_key:
        click.echo("Error: Requesting access needs an API key. Run `quran-pm login` first.", err=True)
        sys.exit(1)
    if intended_use is None:
        if not _interactive_terminal():
            click.echo("Error: Say how you will use it with --intended-use commercial|non-commercial.", err=True)
            sys.exit(1)
        intended_use = click.prompt(
            "Intended use", type=click.Choice(["commercial", "non-commercial"]), default="non-commercial"
        )
    try:
        result = RegistryClient(base_url=registry_url, api_key=api_key).request_access(
            slug, intended_use=intended_use, purpose=purpose
        )
    except RegistryApiError as exc:
        if exc.error_name == "access_not_required":
            click.echo(f"{slug} is open access; no request is needed. Add it with `quran-pm add {slug}`.")
            return
        if exc.error_name == INVALID_API_KEY:
            click.echo(f"Error: {exc.message}", err=True)
        elif exc.status_code == 401:
            click.echo(f"Error: {registry_url} did not accept the API key. Run `quran-pm login` again.", err=True)
        elif exc.status_code == 404:
            click.echo(
                f"Error: No asset named {slug!r} on {registry_url}. Search for it with `quran-pm browse {slug}`.",
                err=True,
            )
        else:
            click.echo(f"Error: {exc.message}", err=True)
        sys.exit(exc.exit_code)
    except QuranPmError as exc:
        click.echo(f"Error: {exc.message}", err=True)
        sys.exit(exc.exit_code)

    if result.status == "approved":
        click.echo(f"Access to {slug} is approved. Run `quran-pm add {slug}` to install it.")
        return
    if result.created:
        click.echo(f"Requested access to {slug}; the publisher will review it.")
    else:
        click.echo(f"You already asked for access to {slug}; it is still {result.status}.")
    if result.access_request_url:
        click.echo(f"Follow it at {result.access_request_url}")
    click.echo("Check the status with `quran-pm browse`; once it shows `granted`, run `quran-pm install`.")


# Hidden from the command list: only projects made before 0.10.0 need it (see MIGRATING.md).
@cli.command("migrate", hidden=True, short_help="Switch this project from the itqan-cli names to the quran-pm ones.")
@click.option("--dry-run", is_flag=True, help="Only show what would change.")
@click.option("--yes", "-y", is_flag=True, help="Don't ask before changing files (needed outside a terminal).")
def migrate_command(dry_run: bool, yes: bool) -> None:
    """Rename itqan-assets.yaml / .lock to quran-assets.yaml / .lock and move the rest of the
    project to the quran-pm names: comment markers in the manifest and pubspec.yaml, version
    markers, and the update workflow (`quran-pm autoupdate`).

    Run it in the folder with the manifest. It shows the changes first and asks before making
    them; git-tracked files are renamed with `git mv`. Old names keep working without it, so
    migrate when everyone working on the project has quran-pm.
    """
    try:
        steps = migrate.plan(Path.cwd())
    except QuranPmError as exc:
        click.echo(f"Error: {exc.message}", err=True)
        sys.exit(exc.exit_code)

    click.echo("This will:")
    for description, _ in steps.steps:
        click.echo(f"  - {description}")
    if steps.leftovers:
        click.echo("These lines elsewhere still use the old names; update them yourself:")
        for line in steps.leftovers:
            click.echo(f"  {line}")
    if dry_run:
        return
    if not yes:
        if not _interactive_terminal():
            click.echo("Error: Pass --yes to make these changes outside a terminal.", err=True)
            sys.exit(1)
        if not click.confirm("Make these changes?", default=True):
            click.echo("Nothing changed.")
            return
    try:
        migrate.apply(steps)
    except (OSError, subprocess.CalledProcessError) as exc:
        click.echo(f"Error: Could not finish migrating: {exc}. Check `git status` for what changed.", err=True)
        sys.exit(1)
    click.echo("Done. Commit the changes. Then:")
    for follow_up in steps.follow_ups:
        click.echo(f"  - {follow_up}")


@cli.command("logout", short_help="Remove the saved API key.")
@click.option(
    "--registry-url",
    envvar=names.env_names("REGISTRY_URL"),
    default=DEFAULT_REGISTRY_URL,
    show_default=True,
    help="Registry whose saved key to remove.",
)
def logout_command(registry_url: str) -> None:
    """Remove the API key `quran-pm login` saved for the registry."""
    try:
        removed = credentials.delete_api_key(registry_url)
    except QuranPmError as exc:
        click.echo(f"Error: {exc.message}", err=True)
        sys.exit(exc.exit_code)
    click.echo(f"Removed the saved key for {registry_url}." if removed else f"No key saved for {registry_url}.")


# The command's names before the rename to quran-pm. Started under one of them (a Homebrew
# symlink, or the last itqan-cli release), the CLI works as usual after a one-line notice.
OLD_COMMAND_NAMES = ("itqan", "itqan-cli")
RENAME_NOTICE = (
    "Note: itqan-cli is now quran-pm, and the `itqan` command is now `quran-pm`. "
    "`itqan` still works for now. See https://github.com/Itqan-community/quran-pm/blob/main/MIGRATING.md"
)


def command_name(argv0: str) -> str:
    """The name the CLI was started under: `/usr/local/bin/itqan.exe` -> `itqan`."""
    name = Path(argv0).name.lower()
    for ext in (".exe", ".bat", ".cmd", ".js", ".py"):
        name = name.removesuffix(ext)
    return name


def legacy_cli() -> None:
    """Entry point for the old `itqan` command: the rename notice, then the CLI."""
    click.echo(RENAME_NOTICE, err=True)
    cli()


def run() -> None:
    """Run the CLI, with the rename notice when started under an old command name."""
    if command_name(sys.argv[0]) in OLD_COMMAND_NAMES:
        legacy_cli()
    else:
        cli()


if __name__ == "__main__":
    run()

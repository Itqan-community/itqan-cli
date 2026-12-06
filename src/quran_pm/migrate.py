"""`quran-pm migrate`: move a project from the itqan-cli names to the quran-pm ones.

Everything here keeps working without it (see ``names``); migrating only makes the project use
the new names, so nothing prints rename notes any more. The plan is worked out first and shown
before anything changes. Files tracked by git are renamed with `git mv`, so their history
follows them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import subprocess

from quran_pm import names
from quran_pm.autoupdate import OLD_WORKFLOW_FILE, PR_BRANCH, WORKFLOW_FILE, find_repo_root
from quran_pm.exceptions import QuranPmError
from quran_pm.flutter import PUBSPEC
from quran_pm.manifest import load_manifest

# Text rewrites inside the old update workflow, so local edits to it survive the move.
_WORKFLOW_REWRITES: tuple[tuple[str, str], ...] = (
    ("itqan-community/setup-itqan@", "itqan-community/setup-quran-pm@"),
    ("${{ secrets.ITQAN_API_KEY }}", "${{ secrets.QURAN_PM_API_KEY || secrets.ITQAN_API_KEY }}"),
    ("ITQAN_API_KEY:", "QURAN_PM_API_KEY:"),
    ("itqan/update-assets", PR_BRANCH),
    ("Update Itqan assets", "Update Quran assets"),
    ("update Itqan assets", "update Quran assets"),
    (OLD_WORKFLOW_FILE, WORKFLOW_FILE),
    (names.OLD_MANIFEST, names.MANIFEST),
    (names.OLD_LOCKFILE, names.LOCKFILE),
)
_OLD_COMMAND_RE = re.compile(r"(?<![-\w./])itqan(?= )")
_OLD_MARKER_RE = re.compile(r"^(\s*)# itqan:(columns|start|end)\b", re.MULTILINE)
# What the scan for leftovers looks for in the rest of the repository.
_LEFTOVER_RE = re.compile(
    r"itqan-assets\.(?:yaml|lock)|\bITQAN_[A-Z_]+|setup-itqan|update-itqan-assets|(?<![-\w./])itqan (?:install|add|browse|init|login|outdated|sync|autoupdate)\b"
)
_MAX_LEFTOVERS = 50


@dataclass
class Plan:
    """What `migrate` would do, as (description, action) steps, plus what it can't do itself."""

    steps: list[tuple[str, object]] = field(default_factory=list)
    follow_ups: list[str] = field(default_factory=list)
    leftovers: list[str] = field(default_factory=list)

    def add(self, description: str, action) -> None:
        self.steps.append((description, action))


def plan(project: Path) -> Plan:
    """The plan for the project in ``project``, the folder with the manifest.

    Raises:
        QuranPmError when there is nothing to migrate or a new name is already taken.
    """
    project = project.resolve()
    root = find_repo_root(project)
    result = Plan()
    old_manifest, new_manifest = project / names.OLD_MANIFEST, project / names.MANIFEST
    old_lock, new_lock = project / names.OLD_LOCKFILE, project / names.LOCKFILE

    for old, new in ((old_manifest, new_manifest), (old_lock, new_lock)):
        if not old.exists():
            continue
        if new.exists():
            raise QuranPmError(f"Both {old.name} and {new.name} exist; remove the one you don't use, then run this again.")
        result.add(f"Rename {_shown(old, root)} to {new.name}", _rename(old, new, root))

    manifest = old_manifest if old_manifest.exists() else new_manifest
    if manifest.exists():
        text = manifest.read_text(encoding="utf-8")
        if _OLD_MARKER_RE.search(text):
            result.add(f"Change `# itqan:columns` notes to `# quran-pm:columns` in {new_manifest.name}", _rewrite_markers(new_manifest))
        assets_dir = project / (load_manifest(manifest).assets_dir or "assets")
        old_markers, new_markers = assets_dir / names.OLD_MARKER_DIR, assets_dir / names.MARKER_DIR
        if old_markers.is_dir() and not new_markers.exists():
            result.add(f"Rename {_shown(old_markers, root)} to {names.MARKER_DIR}", _rename(old_markers, new_markers, None))

    pubspec = project / PUBSPEC
    if pubspec.is_file() and _OLD_MARKER_RE.search(pubspec.read_text(encoding="utf-8")):
        result.add(f"Change the `# itqan:start` / `# itqan:end` block markers in {_shown(pubspec, root)}", _rewrite_markers(pubspec))

    workflows = (root or project) / ".github" / "workflows"
    old_workflow, new_workflow = workflows / OLD_WORKFLOW_FILE, workflows / WORKFLOW_FILE
    if old_workflow.is_file():
        if new_workflow.exists():
            raise QuranPmError(f"Both {OLD_WORKFLOW_FILE} and {WORKFLOW_FILE} exist; remove the one you don't use, then run this again.")
        result.add(
            f"Rename {_shown(old_workflow, root)} to {WORKFLOW_FILE} and switch it to quran-pm",
            _move_workflow(old_workflow, new_workflow, root),
        )
        result.follow_ups += [
            "Rename the ITQAN_API_KEY repository secret to QURAN_PM_API_KEY (Settings > Secrets and variables > "
            "Actions); the workflow reads either until then.",
            f"Close any open pull request from the old `itqan/update-assets` branch; new ones come from `{PR_BRANCH}`.",
        ]

    if not result.steps:
        raise QuranPmError("Nothing to migrate: this project already uses the quran-pm names.")
    result.follow_ups.append(
        "Teammates and CI need quran-pm (or the last itqan-cli release, which installs it): older itqan-cli "
        f"versions can't read {names.MANIFEST}."
    )
    result.leftovers = _leftovers(root or project, skip={old_manifest, old_lock, old_workflow, pubspec})
    return result


def apply(steps: Plan) -> None:
    for _, action in steps.steps:
        action()


def _shown(path: Path, root: Path | None) -> str:
    try:
        return path.relative_to(root).as_posix() if root else path.name
    except ValueError:
        return str(path)


def _is_tracked(path: Path, root: Path | None) -> bool:
    if root is None:
        return False
    result = subprocess.run(
        ["git", "ls-files", "--error-unmatch", str(path)], cwd=root, capture_output=True, check=False
    )
    return result.returncode == 0


def _rename(old: Path, new: Path, root: Path | None):
    def run() -> None:
        if _is_tracked(old, root):
            subprocess.run(["git", "mv", str(old), str(new)], cwd=root, check=True, capture_output=True)
        else:
            os.replace(old, new)

    return run


def _rewrite_markers(path: Path):
    def run() -> None:
        text = path.read_text(encoding="utf-8")
        path.write_text(_OLD_MARKER_RE.sub(r"\1# quran-pm:\2", text), encoding="utf-8")

    return run


def _move_workflow(old: Path, new: Path, root: Path | None):
    def run() -> None:
        _rename(old, new, root)()
        text = new.read_text(encoding="utf-8")
        for before, after in _WORKFLOW_REWRITES:
            text = text.replace(before, after)
        text = _OLD_COMMAND_RE.sub("quran-pm", text)
        new.write_text(text, encoding="utf-8")

    return run


def _leftovers(root: Path, skip: set[Path]) -> list[str]:
    """`path:line` of other files in the repository that still name the old files or variables."""
    found: list[str] = []
    for path in _project_files(root):
        if path in skip or path.suffix in {".lock", ".csv", ".json"} and path.name != "package.json":
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for number, line in enumerate(text.splitlines(), start=1):
            if _LEFTOVER_RE.search(line):
                found.append(f"{_shown(path, root)}:{number}: {line.strip()[:100]}")
                if len(found) >= _MAX_LEFTOVERS:
                    return found
    return found


def _project_files(root: Path) -> list[Path]:
    """The repository's tracked files, or (outside git) the files under ``root``, smallest first."""
    if (root / ".git").exists():
        result = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, check=False)
        if result.returncode == 0:
            files = [root / name for name in result.stdout.decode("utf-8", "replace").split("\0") if name]
            return [f for f in files if f.is_file() and f.stat().st_size < 1_000_000]
    return [
        p
        for p in root.rglob("*")
        if p.is_file() and not any(part.startswith(".") or part == "node_modules" for part in p.relative_to(root).parts[:-1])
        and p.stat().st_size < 1_000_000
    ]

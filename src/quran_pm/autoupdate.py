"""`quran-pm autoupdate`: write a GitHub Actions workflow that opens a pull request for asset updates.

The workflow runs `quran-pm install --force` on a schedule, from the same folder and with the same
manifest and lockfile options the user would use locally, and hands any lockfile change to
peter-evans/create-pull-request, which opens the pull request or updates the open one. The pull
request's body lists the updates with their release notes, from `install --changelog-file`.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath
import re
import shlex

from quran_pm.exceptions import QuranPmError

DEFAULT_SCHEDULE = "0 6 * * 1"  # every Monday at 06:00 UTC
WORKFLOW_FILE = "update-quran-assets.yml"
# Written by itqan-cli; `quran-pm autoupdate --force` replaces it with WORKFLOW_FILE.
OLD_WORKFLOW_FILE = "update-itqan-assets.yml"
PR_BRANCH = "quran-pm/update-assets"
# The pull request body `install --changelog-file` writes, outside the checkout so it isn't committed.
PR_BODY_FILE = "${{ runner.temp }}/quran-pm-pr-body.md"

_CRON_FIELD_RE = re.compile(r"^[0-9A-Za-z*/,\-]+$")


def find_repo_root(start: Path) -> Path | None:
    """The nearest folder at or above ``start`` with a `.git` (a folder, or a file in a worktree)."""
    start = start.resolve()
    for folder in (start, *start.parents):
        if (folder / ".git").exists():
            return folder
    return None


def validate_schedule(schedule: str) -> str:
    """A five-field cron expression, as GitHub's `on.schedule` takes it."""
    fields = schedule.split()
    if len(fields) != 5 or not all(_CRON_FIELD_RE.match(f) for f in fields):
        raise QuranPmError(
            f"--schedule must be a cron expression with five fields, such as {DEFAULT_SCHEDULE!r}; got {schedule!r}."
        )
    return " ".join(fields)


def relative_to_root(path: Path, root: Path, what: str) -> PurePosixPath:
    """``path`` as a forward-slash path relative to the repository root, which is what a workflow sees."""
    try:
        return PurePosixPath(path.resolve().relative_to(root).as_posix())
    except ValueError:
        raise QuranPmError(f"The {what} {path} is outside the repository at {root}.") from None


def _quote(value: str) -> str:
    """A double-quoted YAML scalar."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def render_workflow(*, install_args: list[str], working_directory: str, schedule: str) -> str:
    """The workflow file's text.

    ``install_args`` follow `quran-pm install`, ``working_directory`` is the folder (relative to the
    repository root) the command runs in, "." for the root.
    """
    command = shlex.join(["quran-pm", "install", *install_args, "--changelog-file", PR_BODY_FILE])
    workdir = "" if working_directory == "." else f"        working-directory: {_quote(working_directory)}\n"
    return f"""\
# Written by `quran-pm autoupdate`. Runs `quran-pm install --force` on a schedule and opens a pull
# request (or updates the open one) when that picks newer versions allowed by the manifest.
name: Update Quran assets

on:
  schedule:
    - cron: {_quote(schedule)}
  workflow_dispatch:  # and whenever you run it by hand

permissions:
  contents: write
  pull-requests: write

jobs:
  update:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: itqan-community/setup-quran-pm@v1
      - run: {_quote(command)}
{workdir}        env:
          # Only needed for assets that need access approval. ITQAN_API_KEY is the secret's old name.
          QURAN_PM_API_KEY: ${{{{ secrets.QURAN_PM_API_KEY || secrets.ITQAN_API_KEY }}}}
      - uses: peter-evans/create-pull-request@v8
        with:
          branch: {PR_BRANCH}
          commit-message: "chore: update Quran assets"
          title: "Update Quran assets"
          body-path: {_quote(PR_BODY_FILE)}
"""

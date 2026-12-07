# Moving a project from itqan-cli to quran-pm

This tool used to be called itqan-cli, with the command `itqan`. Since 0.10.0 it is quran-pm, with
the command `quran-pm` (alias `quran`), and everything it creates has a quran-pm name. Everything with the old name
keeps working, so you can switch whenever you like:

| Old name | New name | What happens with the old one |
|---|---|---|
| `itqan` command, `itqan-cli` package | `quran-pm` command (alias `quran`), `quran-pm` package | Still works through the last itqan-cli release (see the end of this page), with a one-line note |
| `itqan-assets.yaml`, `itqan-assets.lock` | `quran-assets.yaml`, `quran-assets.lock` | Used when the new file isn't there, with a note on how to rename it |
| `# itqan:columns`, `# itqan:start` / `# itqan:end` | `# quran-pm:columns`, `# quran-pm:start` / `# quran-pm:end` | Recognised. Kept while the manifest is `itqan-assets.yaml`, so teammates still on itqan-cli aren't broken; written with the new name once it is `quran-assets.yaml` |
| `ITQAN_API_KEY`, `ITQAN_REGISTRY_URL` and the other `ITQAN_*` variables | `QURAN_PM_*` | Read when the new variable isn't set |
| Config folder `~/.config/itqan` | `~/.config/quran-pm` | Saved keys and the install ID are read from it and copied to the new folder |
| `<assets>/.itqan/` version markers | `<assets>/.quran-pm/` | Moved on the next install, without downloading again |
| `.github/workflows/update-itqan-assets.yml`, branch `itqan/update-assets` | `update-quran-assets.yml`, branch `quran-pm/update-assets` | Keeps running. `quran-pm autoupdate --force` replaces it with the new one |
| `ITQAN_API_KEY` repository secret | `QURAN_PM_API_KEY` | The new workflow uses `QURAN_PM_API_KEY`, else `ITQAN_API_KEY` |
| `uses: itqan-community/setup-itqan@v1` | `uses: itqan-community/setup-quran-pm@v1` | Redirects to the new action |

To switch a project, run this in the folder with the manifest:

```bash
quran-pm migrate --dry-run    # see what would change
quran-pm migrate              # do it, after asking
```

It renames `itqan-assets.yaml` / `.lock` (with `git mv` when they are tracked), changes the
comment markers in the manifest and `pubspec.yaml`, moves the `.itqan/` version markers, and
moves the update workflow to its new name and setup action, keeping your own edits to it. It also
lists other files in the repository that still name the old files or variables, such as scripts,
`.gitignore` or CI files, for you to update. Afterwards, rename the `ITQAN_API_KEY` repository
secret or variable to `QURAN_PM_API_KEY`, close any open pull request from the old
`itqan/update-assets` branch, and commit.

Migrate once everyone working on the project has quran-pm (or the last itqan-cli release, which
installs it): older itqan-cli versions can't read `quran-assets.yaml`.

To switch your installation:

| Installed with | Switch with |
|---|---|
| npm | `npm uninstall itqan-cli && npm install --save-dev quran-pm` |
| Dart | `dart pub global deactivate itqan_cli && dart pub global activate quran_pm` |
| Homebrew | `brew update && brew upgrade` moves you to `quran-pm` by itself |
| Python | `pipx uninstall itqan-cli && pipx install quran-pm` |
| GitHub Actions | `uses: itqan-community/setup-quran-pm@v1`, then `run: quran-pm install` |

Until you switch, the old command keeps working: the last itqan-cli release on PyPI, npm and
pub.dev installs quran-pm and keeps an `itqan` command, and Homebrew's `quran-pm` also links
`itqan`. Old links to the GitHub repository and `setup-itqan` redirect to the new ones.

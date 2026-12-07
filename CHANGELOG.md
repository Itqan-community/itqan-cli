## v0.10.0 (2026-12-07)

itqan-cli is now **quran-pm**, the Quran package manager. Install it as `quran-pm` from PyPI, npm
(`npx quran-pm`), pub.dev (`quran_pm`) and Homebrew (`brew install itqan-community/tap/quran-pm`).
Everything that worked under the old names keeps working.

### Feat

- The command is `quran-pm`, with `quran` as a shorter alias. The last `itqan-cli` releases on PyPI,
  npm and pub.dev install quran-pm and keep an `itqan` command that prints a one-line note about the
  new name; Homebrew links `itqan` too.
- New names for files and variables: `quran-assets.yaml` / `quran-assets.lock`,
  `QURAN_PM_API_KEY`, `QURAN_PM_REGISTRY_URL`, `QURAN_PM_CONFIG_DIR`, `QURAN_PM_NO_TELEMETRY`,
  the `quran-pm` config folder, the `.quran-pm/` marker folder and `# quran-pm:` comments. The old
  `itqan-*` files, `ITQAN_*` variables, `itqan` folder and `# itqan:` comments are still read, and
  a project that still has `itqan-assets.yaml` keeps getting `# itqan:` comments, so teammates on an
  older itqan-cli aren't broken. A saved login and install ID carry over.
- `quran-pm migrate` moves a project to the new names: it renames the manifest, lockfile, marker
  folder and update workflow (with `git mv` when tracked), rewrites the comment markers in the
  manifest and `pubspec.yaml`, and lists other files that still name the old ones. `--dry-run` shows
  the plan; it asks before changing anything (`--yes` skips the question).
- `quran-pm autoupdate` writes `.github/workflows/update-quran-assets.yml`, which uses
  `itqan-community/setup-quran-pm@v1`, opens PRs from `quran-pm/update-assets` and reads the
  `QURAN_PM_API_KEY` secret, falling back to `ITQAN_API_KEY`. It replaces an existing
  `update-itqan-assets.yml`.
- The Dart launcher reads `QURAN_PM_CACHE_DIR` and `QURAN_PM_DOWNLOAD_URL`, falling back to the
  `ITQAN_` names.
- A website at https://quran-pm.dev, in Arabic and English, with the docs built from this README and
  changelog.

## v0.9.0 (2026-12-01)

### Feat

- `itqan request-access <asset>` asks a publisher for access to an asset that needs approval, with
  `--intended-use` and `--purpose`. It needs an API key and is safe to repeat: a pending request is
  reported, not duplicated. It needs a registry that has `POST /packages/{slug}/request-access/`.
- When `itqan install`, `itqan add` or `itqan browse` list assets you can't download yet, they now
  also show the `itqan request-access` command for those you haven't requested.

## v0.8.0 (2026-11-29)

### Feat

- `itqan browse` shows a recitation's timing level when the registry sends it: the CATEGORY column
  reads `recitation (ayah timing)`, and `--json` includes `"timing_level"`. Nothing changes when
  the registry doesn't send the field.

### Fix

- when the registry rejects your API key (not valid, revoked or expired), every command now says
  so in one message and tells you to run `itqan login` with a new key, or `itqan logout` (and drop
  `--api-key` / `ITQAN_API_KEY`) to continue without one. A failed `itqan install` no longer makes
  a second catalog call that would fail on the same key.
- "Cannot satisfy version constraints" is now picked from the registry's error name, so it still
  shows when the registry reports these errors with status 400 instead of 422.

## v0.7.0 (2026-11-14)

### BREAKING CHANGE

- the registry now reports tafsirs and translations as category `text` with tags such as `tafsir`
  or `translation`. `itqan browse --category tafsir` and `--category translation` now fail with
  the registry's `category_renamed` error; use `--tag` instead.

### Feat

- `itqan browse` shows each package's tags, in the table and in `--json` output.
- `itqan browse --tag/-t <tag>` filters the catalog by tag, for example `itqan browse --tag tafsir`.

## v0.6.0 (2026-11-03)

### Feat

- `itqan autoupdate` writes `.github/workflows/update-itqan-assets.yml`, a GitHub Actions workflow
  that runs `itqan install --force` on a schedule and opens a pull request (or updates the open
  one) when that picks newer versions allowed by the manifest. It runs from the folder you ran it
  in with the same `--manifest` and `--lockfile`, and adds `--flutter` in a Flutter project.
  `--schedule` takes a cron expression (default every Monday at 06:00 UTC), `--output` writes the
  file elsewhere and `--force` overwrites an existing one.
- for translations and tafsirs with several text columns, `itqan add` writes a
  `# itqan:columns` note above the entry saying what the downloaded CSV holds: what one row is,
  the header, and each column's English and Arabic label. `itqan install` keeps the note in line
  with the version it installs. Only lines starting with `# itqan:columns` are ever changed.

### Fix

- the column notes keep the manifest's line endings, and a label with line breaks is written on
  one line.
- `itqan add name@range --no-install` no longer writes a note for the newest version when the
  range accepts only older ones; `itqan install` adds the right one.
- an asset whose column layout the registry sends malformed no longer fails the command; it just
  gets no note.

## v0.5.0 (2026-10-21)

### Feat

- every request, including asset downloads, sends `User-Agent: itqan-cli/<version>`, a random
  install ID (`X-Itqan-Install-Id`, kept in `<config dir>/install-id`) and the command's name
  (`X-Itqan-Command`), so the registry can count CLI installs and usage. `DO_NOT_TRACK=1` or
  `ITQAN_NO_TELEMETRY=1` leaves out the ID and command and creates no `install-id` file.

## v0.4.0 (2026-10-18)

### Feat

- **install**: `itqan install` shows each download's progress in a terminal: bytes done and total,
  percent, rate and time left, or a running byte count when the size isn't known. Piped and CI
  output stays the same; `--no-progress` or `TERM=dumb` turns it off.
- **init**: `itqan init` asks whether to run `itqan browse` once it has written the manifest, so
  you can pick assets straight away.
- **browse**: in a Flutter project, `itqan browse` offers to run `itqan install --flutter`, so the
  installed asset folders get listed in `pubspec.yaml`.

## v0.3.0 (2026-10-18)

### Feat

- `itqan add ASSET[@RANGE]...` adds assets to `itqan-assets.yaml` (creating it if missing) and
  installs them. Without a range it accepts the newest version (`^`); `--language` picks another
  language and `--no-install` only edits the manifest. Unknown assets, assets you don't have access
  to and unavailable languages fail before anything is written.
- `itqan install` says when your locked assets have newer versions, split into those your range
  allows (`itqan install --force`) and those it doesn't. `ITQAN_NO_UPDATE_NOTICE=1` turns it off.
  The new `itqan outdated` command lists them, or prints them as JSON with `--json`.
- warn when a locked version was withdrawn by its publisher: `itqan install` still installs it and
  shows the publisher's reason and how to move off it. A version removed by an Itqan admin fails
  with an explanation and suggests `itqan install --force`.
- **init**: `itqan init` writes the example assets commented out instead of installing them right
  away, and suggests `itqan browse` to find assets.

### Fix

- **cli**: `itqan --help` shows each command's full description instead of cutting it off with
  `...`.

## v0.2.0 (2026-10-12)

### Feat

- publish to pub.dev as `itqan_cli`: `dart pub global activate itqan_cli` installs `itqan` without
  Python. It downloads the program for your computer on first use, checks it against the
  release's `SHA256SUMS`, and keeps it for later runs.
- **flutter**: `itqan install --flutter` lists the installed asset folders under `flutter: assets:`
  in `pubspec.yaml`, inside an `# itqan:start` / `# itqan:end` block. Later installs keep the block
  in sync without the flag, and the rest of the file is never changed.
- **ci**: the [setup-itqan](https://github.com/Itqan-community/setup-itqan) GitHub Action installs
  `itqan` on Linux, macOS and Windows runners: `uses: itqan-community/setup-itqan@v1`.

### Fix

- keep version markers out of the asset folders, where Flutter bundled them into apps. They now
  live in `<assets_dir>/.itqan/`. Existing installs are moved over on the next `itqan install`
  without downloading again.

### Docs

- rewrite the README around what you want to do: pick an install method for your project, get
  started, use the assets in a web or Flutter app, update them, and set up CI.

## v0.1.3 (2026-10-11)

### Fix

- **release**: publish npm tarballs by ./ path

## v0.1.2 (2026-10-11)

### Feat

- publish to npm as itqan-cli

## v0.1.1 (2026-10-11)

### Feat

- publish a Homebrew formula on each release

### Fix

- **browse**: say when an asset has no published version yet

## v0.1.0 (2026-10-11)

### Feat

- attach standalone binaries to each GitHub Release
- show which gated assets need access and where to request it
- add `itqan login` / `logout` to save an API key
- also install the CLI as `itqan-cli`
- add `itqan browse` to search the catalog and add assets

### Fix

- **browse**: Enter adds the highlighted asset when none is selected
- **browse**: fit picker rows to the terminal and summarize the picks

## v0.1.0rc1 (2026-10-08)

### Feat

- **package-manager**: add `itqan init` to create a starter manifest
- **package-manager**: let the manifest choose the assets folder
- **package-manager**: resolve per language and generate missing files on download
- **package-manager**: add itqan install CLI (ITQ-22) (#503)

### Fix

- default to the public API host, api.cms.itqan.dev
- report the real CLI version in the User-Agent
- **package-manager**: default the CLI to the production registry

### Refactor

- **package-manager**: move the itqan CLI into a standalone package

# quran-pm

[![CI](https://github.com/Itqan-community/quran-pm/actions/workflows/ci.yml/badge.svg)](https://github.com/Itqan-community/quran-pm/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Itqan-community/quran-pm)](https://github.com/Itqan-community/quran-pm/releases/latest)
[![PyPI](https://img.shields.io/pypi/v/quran-pm)](https://pypi.org/project/quran-pm/)
[![Python](https://img.shields.io/pypi/pyversions/quran-pm)](https://pypi.org/project/quran-pm/)
[![npm](https://img.shields.io/npm/v/quran-pm)](https://www.npmjs.com/package/quran-pm)
[![pub.dev](https://img.shields.io/pub/v/quran_pm)](https://pub.dev/packages/quran_pm)
[![Homebrew](https://img.shields.io/badge/homebrew-itqan--community%2Ftap-orange)](https://github.com/Itqan-community/homebrew-tap)
[![GitHub Action](https://img.shields.io/github/v/release/Itqan-community/setup-quran-pm?label=setup-quran-pm)](https://github.com/Itqan-community/setup-quran-pm)
[![npm downloads](https://img.shields.io/npm/dm/quran-pm?label=npm%20downloads)](https://www.npmjs.com/package/quran-pm)
[![PyPI downloads](https://img.shields.io/pypi/dm/quran-pm?label=PyPI%20downloads)](https://pypi.org/project/quran-pm/)
[![License: MIT](https://img.shields.io/github/license/Itqan-community/quran-pm)](LICENSE)

**quran-pm, the Quran package manager** (formerly itqan-cli, see [Renamed from itqan-cli](#renamed-from-itqan-cli))

`quran` adds Quranic data from [Fanar](https://cms.itqan.dev), Itqan's Quranic data registry, such as mushafs, tafsirs,
translations and fonts, to your app's project, the way npm or pub adds code libraries.

1. You list the assets you want, and which versions you accept, in `quran-assets.yaml`.
2. `quran install` downloads them into a folder in your project.
3. It records the exact versions it installed in `quran-assets.lock`, so your teammates and your
   CI get exactly the same files.

It works for any kind of project (web, React Native, Flutter, Python or anything else) on macOS,
Linux and Windows.

**Contents:** [Install](#install) · [Quick start](#quick-start) ·
[Use the assets in your app](#use-the-assets-in-your-app) · [The manifest](#the-manifest) ·
[Updating assets](#updating-assets) · [Assets that need access approval](#assets-that-need-access-approval) ·
[CI](#ci) · [Commands](#commands) · [Configuration](#configuration) ·
[Troubleshooting](#troubleshooting) · [Renamed from itqan-cli](#renamed-from-itqan-cli)

## Install

Pick the line for the tools you already have. Each one gives you the same `quran` command.

| You work with | Install | Needs Python? |
|---|---|---|
| JavaScript, TypeScript, React Native | `npm install --save-dev quran-pm` (or just `npx quran-pm ...`) | No |
| Dart or Flutter | `dart pub global activate quran_pm` | No |
| macOS or Linux, with Homebrew | `brew install itqan-community/tap/quran-pm` | No |
| Python 3.11 or newer | `pipx install quran-pm` or `uv tool install quran-pm` | Yes |
| GitHub Actions | `uses: itqan-community/setup-quran-pm@v1` (see [CI](#ci)) | No |
| None of these | [Download the program](#download-the-program-directly) | No |

Check that it works:

```bash
quran --version
```

The options that don't need Python run a ready-made `quran` program for your computer. It exists
for macOS (Apple Silicon and Intel), Linux (x86_64 and arm64, with glibc) and Windows (x86_64).
On any other system, such as Windows on ARM or Alpine Linux, install with Python.

### npm

Add it to your project, so everyone on the team gets the same version:

```bash
npm install --save-dev quran-pm
```

Then run it with `npx quran ...`, or from a script in `package.json`:

```json
{
  "scripts": {
    "assets": "quran install"
  }
}
```

To try it without installing anything, use `npx quran-pm init` and `npx quran-pm install`.

### Dart and Flutter

```bash
dart pub global activate quran_pm
```

If `quran` isn't found afterwards, add pub's folder to your `PATH`. `dart pub global activate`
prints the folder to add.

The package version is the CLI version: `dart pub global activate quran_pm 0.2.0` gives you
quran 0.2.0. The first time you run `quran`, it downloads the program for your computer from the
[GitHub Release](https://github.com/Itqan-community/quran-pm/releases), checks it against the
release's `SHA256SUMS` file, and keeps it for later runs.

### Homebrew

```bash
brew install itqan-community/tap/quran-pm
brew upgrade quran-pm    # later, to update
```

### Python

```bash
pipx install quran-pm        # or: uv tool install quran-pm
```

This installs `quran`, and the same command again under the name `quran-pm`.

### Download the program directly

Each [GitHub Release](https://github.com/Itqan-community/quran-pm/releases) has the program for
each system, named `quran-<version>-<os>-<arch>` (with `.exe` on Windows), and a `SHA256SUMS`
file to check it with. Download yours, check it, and put it on your `PATH` as `quran`. On an Apple
Silicon Mac, for example:

```bash
v=0.2.0   # the release you want
curl -fLO "https://github.com/Itqan-community/quran-pm/releases/download/v$v/quran-$v-macos-arm64"
curl -fLO "https://github.com/Itqan-community/quran-pm/releases/download/v$v/SHA256SUMS"
shasum -a 256 --check --ignore-missing SHA256SUMS     # Linux: sha256sum --check --ignore-missing SHA256SUMS
chmod +x "quran-$v-macos-arm64"
sudo mv "quran-$v-macos-arm64" /usr/local/bin/quran
```

On Windows, download `quran-<version>-windows-x86_64.exe`, rename it to `quran.exe`, and put it in
a folder on your `PATH`.

## Quick start

Run these in your project's folder:

```bash
quran init        # 1. create quran-assets.yaml, with commented-out example assets
quran browse      # 2. search the catalog and add the assets you want (init offers to run it for you)
quran install     # 3. download them and write quran-assets.lock
```

You now have:

```
your-project/
├── quran-assets.yaml     # what you asked for: edit this, and commit it
├── quran-assets.lock     # what was installed: don't edit it, but commit it
└── assets/
    ├── english-translation/
    │   └── tr-ab-en_hilali.csv
    ├── tafsir-jalalayn/
    │   └── ...
    └── .quran-pm/           # the CLI's own bookkeeping, not part of any asset
```

Commit `quran-assets.yaml` and `quran-assets.lock`. You can commit the `assets/` folder too, or
add it to `.gitignore` and run `quran install` after cloning (and in CI), which downloads exactly
the versions in the lockfile.

Already know the asset you want? `quran add` puts it in the manifest and installs it in one step,
like `uv add` or `npm install <package>`:

```bash
quran add tafsir-jalalayn                  # the source language, accepting ^ the newest version
quran add tafsir-jalalayn --language en    # another language of the same asset
quran add tafsir-jalalayn@~2.1             # your own version range
```

The asset's name is the one `quran browse` and each asset's page in the
[asset library](https://cms.itqan.dev) show. `--no-install` only edits the manifest.

In `quran browse`, type to filter the list, press Enter to add the highlighted asset, or press
Space on several and then Enter. `quran browse tafsir` starts with a search, and
`quran browse --tag translation` shows one kind of text asset (`--category font` does the same
for the other categories).

## Use the assets in your app

Each asset goes into its own folder, `<assets_dir>/<entry name>/`. `assets_dir` is `assets` unless
your manifest says otherwise (see [The manifest](#the-manifest)). Point it at the folder your
framework already serves or bundles.

### Web apps (Vite, Next.js, Create React App, and others)

Install into the `public/` folder, which these tools serve as-is:

```yaml
# quran-assets.yaml
assets_dir: "public/quran"
```

The files are then served from `/quran/`:

```js
const csv = await fetch("/quran/english-translation/tr-ab-en_hilali.csv").then((r) => r.text());
```

### Flutter

Flutter only bundles the folders listed in `pubspec.yaml`, and listing a folder doesn't include
its subfolders. `quran` can keep that list for you. Put `quran-assets.yaml` next to
`pubspec.yaml`, and install once with `--flutter`:

```bash
quran install --flutter
```

This adds every folder with installed files to `flutter: assets:`, inside a block that `quran`
manages:

```yaml
flutter:
  assets:
    - images/            # your own entries are left alone
    # quran-pm:start (managed by `quran install`, do not edit)
    - assets/english-translation/
    - assets/tafsir-jalalayn/
    # quran-pm:end
```

Commit `pubspec.yaml` with the block. From then on, every `quran install` (yours, a teammate's,
CI's) keeps the block in step with the manifest, with no flag needed. Nothing else in
`pubspec.yaml` is changed, and the file isn't touched at all when nothing changed. Load the files
with `rootBundle`:

```dart
import 'package:flutter/services.dart';

final csv = await rootBundle.loadString('assets/english-translation/tr-ab-en_hilali.csv');
```

To stop, delete the block, including both marker lines. To skip it for one run, pass
`--no-flutter`.

### React Native, Python and everything else

The assets are plain files in `<assets_dir>/<entry name>/`. Read them, bundle them or copy them
the way your platform handles any other data file.

## The manifest

`quran-assets.yaml` lists the assets you want. `quran init` writes one for you, with comments
explaining each part and a few real assets from the catalog as commented-out examples, one of
them with a `language:`. A fuller example:

```yaml
schema_version: 1

# Where to download the assets, relative to this file. Optional, defaults to "assets".
assets_dir: "public/quran"

assets:
  # The entry's name is the asset's name in the catalog (as `quran browse` shows it).
  tafsir-jalalayn:
    version: "^2.0.0"

  # The same asset in English. Each language is its own entry with its own folder, so it needs its
  # own name and has to say which asset it is.
  tafsir-jalalayn-en:
    asset: tafsir-jalalayn
    language: en
    version: "~1.3"
```

Which versions an entry accepts:

| `version:` | Accepts | Example |
|---|---|---|
| `"^2.1.0"` | any newer version that keeps the same first number | 2.1.0, 2.4.3, not 3.0.0 |
| `"~2.1"` | only fixes to 2.1 | 2.1.0, 2.1.7, not 2.2.0 |
| `"2.1.0"` | exactly this version | 2.1.0 only |

Use `^` unless you have a reason not to. A publisher changes the first number when an update
could break apps that use the asset. Below 1.0 the second number plays that role, so `"^0.3.0"`
accepts 0.3.x only.

Each language of an asset has its own version history. That's why `tafsir-jalalayn` above is on
2.x while its English translation is on 1.3.x. Leave out `language` to get the asset's original
language.

Some translations and tafsirs have several text columns, such as a question and an answer for
each ayah. For those, `quran add` writes a note above the entry saying what the downloaded CSV
holds:

```yaml
assets:
  # quran-pm:columns CSV, one row per ayah: surah, ayah, question, answer
  # quran-pm:columns   question: Question / السؤال
  # quran-pm:columns   answer: Answer / الجواب
  ayah-qa:
    version: "^1.2.0"
```

`quran install` keeps the note in line with the version it installs, for example when a newer
version adds a column. It only ever changes lines starting with `# quran-pm:columns`, and keeps your
own comments and the file's line endings. Assets with a single text column get no note, and
`quran add name@range --no-install` leaves it to `quran install` when the range doesn't accept the
newest version (the note would describe a version the entry won't install).

The full format, including every rule and error, is specified in
[ASSET_MANIFEST.md](https://github.com/Itqan-community/cms-backend/blob/main/docs/ASSET_MANIFEST.md).

## Updating assets

- **Add an asset:** `quran add <asset>`, or `quran browse` to search for one.
- **Add or remove an asset, or change a `version:` range:** edit `quran-assets.yaml` and run
  `quran install`. It sees that the lockfile no longer matches the manifest, picks the newest
  versions the manifest allows, and rewrites the lockfile.
- **Get newer versions within the ranges you already have:** `quran install --force`.
- **Install what the lockfile says, for example after cloning or in CI:** `quran install`.
- **See which assets have newer versions:** `quran outdated`. It lists each locked asset that has a
  newer version, with the newest one your manifest's range allows ("In range", what
  `quran install --force` gets) and the newest one overall ("Latest", which needs a range change
  when it's outside the range). `--json` prints the same list as JSON. It downloads nothing.

`quran install` also ends with a line saying how many assets have newer versions, if any. Set
`QURAN_PM_NO_UPDATE_NOTICE=1` to turn it off.

`quran install` writes the lockfile only after every download succeeded, so a failed install
never leaves a lockfile that doesn't match your files.

## Assets that need access approval

Some publishers approve each developer before their assets can be downloaded.

1. Create an API key at [cms.itqan.dev/account/api-keys](https://cms.itqan.dev/account/api-keys)
   and save it:

   ```bash
   quran login
   ```

2. `quran browse` lists these assets too, marked `request access`, `access pending` or
   `access rejected`. Ask for access from the terminal:

   ```bash
   quran request-access tafsir-jalalayn --intended-use non-commercial --purpose "Study app"
   ```

   It asks for the intended use (`commercial` or `non-commercial`) when you leave the flag out.
   Running it again while the request is pending only reports its status. You can also request
   access on the asset's page on cms.itqan.dev.
3. Once the publisher approves (some approve at once), the asset shows as `granted` in
   `quran browse`, and `quran install` can download it.

If `quran install` hits an asset you can't download yet, it says which one, where to request
access and the `quran request-access` command to run. In CI, pass the key in the `QURAN_PM_API_KEY` environment variable instead of
`quran login`.

## CI

Run `quran install` in CI to download the exact versions in `quran-assets.lock`. On a pull
request that updates an asset, this also checks that the new version installs.

### GitHub Actions

The [setup-quran-pm](https://github.com/Itqan-community/setup-quran-pm) action installs `quran` on
Linux, macOS and Windows runners:

```yaml
steps:
  - uses: actions/checkout@v7
  - uses: itqan-community/setup-quran-pm@v1
    with:
      version: latest       # or a fixed version, such as 0.2.0
  - run: quran install
    env:
      QURAN_PM_API_KEY: ${{ secrets.QURAN_PM_API_KEY }}   # only needed for assets that need access approval
```

Pass `install: true` to have the action run `quran install` itself. The
[action's README](https://github.com/Itqan-community/setup-quran-pm#readme) lists all its options.

### Get a pull request when assets have new versions

Dependabot and similar tools don't read `quran-assets.yaml`. To get the same kind of pull request,
add a workflow that runs `quran install --force` on a schedule. It picks the newest versions your
manifest allows, and when that changes the lockfile, it opens a pull request (or updates the open
one). Run `quran autoupdate` to write it to `.github/workflows/update-quran-assets.yml`:

```bash
quran autoupdate                          # every Monday at 06:00 UTC
quran autoupdate --schedule "0 3 * * *"   # or every day at 03:00 UTC
```

It runs `quran install` from the folder you ran `quran autoupdate` in, with the same `--manifest`
and `--lockfile`, and adds `--flutter` in a [Flutter](#flutter) project. `--output` writes the file
somewhere else and `--force` overwrites an existing one. The workflow it writes looks like this:

```yaml
# .github/workflows/update-quran-assets.yml
name: Update Quran assets

on:
  schedule:
    - cron: "0 6 * * 1"   # every Monday at 06:00 UTC
  workflow_dispatch:      # and whenever you run it by hand

permissions:
  contents: write
  pull-requests: write

jobs:
  update:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: itqan-community/setup-quran-pm@v1
      - run: quran install --force
        env:
          # Only needed for assets that need access approval. ITQAN_API_KEY is the secret's old name.
          QURAN_PM_API_KEY: ${{ secrets.QURAN_PM_API_KEY || secrets.ITQAN_API_KEY }}
      - uses: peter-evans/create-pull-request@v8
        with:
          branch: quran-pm/update-assets
          commit-message: "chore: update Quran assets"
          title: "Update Quran assets"
          body: "`quran install --force` found newer versions allowed by `quran-assets.yaml`."
```

The pull request includes `quran-assets.lock`, and the asset files too if you commit them. Add
`--flutter` to the install if you use [Flutter](#flutter), so `pubspec.yaml` stays in step.

Two GitHub settings to know about:

- Turn on **Settings > Actions > General > Allow GitHub Actions to create and approve pull
  requests**, or the last step fails.
- Pull requests opened with the default `GITHUB_TOKEN` don't start your other workflows, so CI
  won't run on them by itself. To have it run, give the step a `token:` from a GitHub App or a
  personal access token, or close and reopen the pull request.

It only moves within the ranges in your manifest. To go to a new major version, change the
`version:` range yourself.

### Other CI systems

Install `quran` with whichever method from [Install](#install) suits your build image. For
example, `npm ci` for a project with `quran-pm` in its `devDependencies`, or
`pipx install quran-pm`. Then run `quran install`, with `QURAN_PM_API_KEY` set if you need it.

## Commands

| Command | What it does |
|---|---|
| `quran init` | Create `quran-assets.yaml` with a few assets from the catalog as commented-out examples (placeholder examples when offline), then offers to run `quran browse` when run in a terminal. `--assets-dir` sets where assets go; `--force` overwrites an existing manifest. |
| `quran browse [SEARCH]` | Search the catalog, pick assets, add them to `quran-assets.yaml` (created if missing), and optionally install them. `--category` limits it to one kind of asset; `--no-interactive` prints a table (the default when not in a terminal); `--json` prints JSON. |
| `quran add ASSET[@RANGE]...` | Add assets to `quran-assets.yaml` (created if missing) and install them. Without `@RANGE` an entry accepts `^` the newest version; an asset already in the manifest gets the new range. `--language` picks a language other than the source; `--no-install` only edits the manifest. |
| `quran install` | Download the assets and write `quran-assets.lock`. Uses the lockfile's exact versions while it matches the manifest. `--force` picks the newest allowed versions and downloads again. `--flutter` keeps `pubspec.yaml` up to date (see [Flutter](#flutter)). `--assets-dir` overrides the manifest's folder for one run. In a terminal it shows each download's progress; `--no-progress` turns that off. |
| `quran sync` | Same as `quran install`. |
| `quran autoupdate` | Write a GitHub Actions workflow that opens a pull request when `quran install --force` finds newer allowed versions (see [Get a pull request when assets have new versions](#get-a-pull-request-when-assets-have-new-versions)). `--schedule` sets when it runs; `--force` overwrites an existing workflow. |
| `quran outdated` | List the locked assets that have newer versions: the newest your range allows and the newest overall. `--json` prints JSON. |
| `quran login` | Save your API key for the registry, after checking it. `--api-key` passes the key without the prompt. |
| `quran request-access ASSET` | Ask the publisher for access to an asset that needs approval; needs a key from `quran login`. `--intended-use` (`commercial` or `non-commercial`, asked for in a terminal when omitted) and `--purpose` go to the publisher. Safe to repeat: a pending request is not duplicated. |
| `quran logout` | Remove the saved key. |
| `quran --version` | Print the CLI version. |

Add `--help` to any command for all its options. `install` and `browse` read the manifest from
`quran-assets.yaml` in the current folder; `--manifest` (or `-m`) points them elsewhere.

## Configuration

| Option | Environment variable | Default |
|---|---|---|
| `--api-key` | `QURAN_PM_API_KEY` | The key saved by `quran login`, if any. |
| `--registry-url` | `QURAN_PM_REGISTRY_URL` | `https://api.cms.itqan.dev`, the public registry. |
| | `QURAN_PM_NO_UPDATE_NOTICE` | Set to `1` to stop `quran install` saying that newer versions exist. |
| | `DO_NOT_TRACK`, `QURAN_PM_NO_TELEMETRY` | Set to `1` to send no install ID or command name with requests (see below). |
| | `QURAN_PM_CONFIG_DIR` | Where `quran login` saves keys and the install ID: `~/.config/quran-pm` (`%APPDATA%\quran-pm` on Windows). |
| | `QURAN_PM_CACHE_DIR` | Dart package only. Where the downloaded program is kept: `~/Library/Caches/quran-pm` (macOS), `~/.cache/quran-pm` (Linux), `%LOCALAPPDATA%\quran-pm` (Windows). |
| | `QURAN_PM_DOWNLOAD_URL` | Dart package only. A folder (`https://` or `file://`) with a release's programs and `SHA256SUMS`, such as a mirror, used instead of the GitHub Release. |

A key passed with `--api-key` or `QURAN_PM_API_KEY` is used instead of the saved one. The saved key
file is readable only by you.

Every variable is also read under its itqan-cli name (`ITQAN_API_KEY`, `ITQAN_REGISTRY_URL`, and
so on) when the `QURAN_PM_` one isn't set, so existing CI secrets and shell settings keep working.

**Usage counts.** Every request sends the CLI version (`User-Agent`), a random install ID kept in the config folder's `install-id` file, and the running command's name, so the registry can count installs; nothing else about you or your project is sent.
Set `DO_NOT_TRACK=1` or `QURAN_PM_NO_TELEMETRY=1` to send only the version: no install ID or command, and no `install-id` file is created.

## Troubleshooting

**"command not found: quran".** The folder `quran` was installed into isn't on your `PATH`. For
pipx, run `pipx ensurepath`. For Dart, add the folder `dart pub global activate` printed. For npm,
run it through `npx quran`.

**macOS says the program can't be opened.** Programs downloaded with a browser are blocked
because they aren't notarized by Apple. Allow it with
`xattr -d com.apple.quarantine /usr/local/bin/quran`. Downloads made with `curl`, Homebrew, npm
or Dart aren't affected.

**npm: "@itqan-community/cli-... is not installed".** npm installs the program for your computer
as an optional dependency of `quran-pm`. Reinstall without `--omit=optional` or
`--no-optional`.

**"There is no quran binary for ..." or "no prebuilt binary".** Your system isn't one of those
listed under [Install](#install). Install with Python instead: `pipx install quran-pm`.

**`quran install` says an asset needs access, or returns 401 or 403.** See
[Assets that need access approval](#assets-that-need-access-approval). In CI, check that
`QURAN_PM_API_KEY` is set.

**"Warning: ... was withdrawn by its publisher".** Your lockfile pins a version the publisher
has since withdrawn by going back to an earlier version, usually because of a mistake in it; the
warning shows the reason they gave. It still installs, so your build
keeps working, but new installs no longer get it. Run `quran install --force` to move to the
newest supported version in your range, or change the version in `quran-assets.yaml` if you
pinned it there.

**"Version removed from the registry" (410).** The publisher removed that version, for example because
its licence was revoked, and it can't be downloaded any more. Run `quran install --force` to
resolve another version, or change the version in `quran-assets.yaml`.

**Flutter: "Unable to load asset".** Make sure the manifest sits next to `pubspec.yaml`, run
`quran install --flutter`, and then restart the app fully. Hot reload doesn't pick up new assets.

## Renamed from itqan-cli

This tool used to be called itqan-cli, with the command `itqan`. Since 0.10.0 it is quran-pm, with
the command `quran`, and everything it creates has a quran-pm name. Everything with the old name
keeps working, so you can switch whenever you like:

| Old name | New name | What happens with the old one |
|---|---|---|
| `itqan` command, `itqan-cli` package | `quran` command, `quran-pm` package | Still works through the last itqan-cli release (see below), with a one-line note |
| `itqan-assets.yaml`, `itqan-assets.lock` | `quran-assets.yaml`, `quran-assets.lock` | Used when the new file isn't there, with a note on how to rename it |
| `# itqan:columns`, `# itqan:start` / `# itqan:end` | `# quran-pm:columns`, `# quran-pm:start` / `# quran-pm:end` | Recognised. Kept while the manifest is `itqan-assets.yaml`, so teammates still on itqan-cli aren't broken; written with the new name once it is `quran-assets.yaml` |
| `ITQAN_API_KEY`, `ITQAN_REGISTRY_URL` and the other `ITQAN_*` variables | `QURAN_PM_*` | Read when the new variable isn't set |
| Config folder `~/.config/itqan` | `~/.config/quran-pm` | Saved keys and the install ID are read from it and copied to the new folder |
| `<assets>/.itqan/` version markers | `<assets>/.quran-pm/` | Moved on the next install, without downloading again |
| `.github/workflows/update-itqan-assets.yml`, branch `itqan/update-assets` | `update-quran-assets.yml`, branch `quran-pm/update-assets` | Keeps running. `quran autoupdate --force` replaces it with the new one |
| `ITQAN_API_KEY` repository secret | `QURAN_PM_API_KEY` | The new workflow uses `QURAN_PM_API_KEY`, else `ITQAN_API_KEY` |
| `uses: itqan-community/setup-itqan@v1` | `uses: itqan-community/setup-quran-pm@v1` | Redirects to the new action |

To switch a project:

```bash
git mv itqan-assets.yaml quran-assets.yaml
git mv itqan-assets.lock quran-assets.lock
quran install                 # rewrites the comment markers with the new name
quran autoupdate --force      # only if you use the update workflow
```

Then rename the `ITQAN_API_KEY` secret or variable to `QURAN_PM_API_KEY` where you set it, and
update the paths if your `.gitignore` or scripts name the old files.

To switch your installation:

| Installed with | Switch with |
|---|---|
| npm | `npm uninstall itqan-cli && npm install --save-dev quran-pm` |
| Dart | `dart pub global deactivate itqan_cli && dart pub global activate quran_pm` |
| Homebrew | `brew update && brew upgrade` moves you to `quran-pm` by itself |
| Python | `pipx uninstall itqan-cli && pipx install quran-pm` |
| GitHub Actions | `uses: itqan-community/setup-quran-pm@v1`, then `run: quran install` |

Until you switch, the old command keeps working: the last itqan-cli release on PyPI, npm and
pub.dev installs quran-pm and keeps an `itqan` command, and Homebrew's `quran-pm` also links
`itqan`. Old links to the GitHub repository and `setup-itqan` redirect to the new ones.

## Development

```bash
uv sync
uv run pytest
uv build
uv run --group binary pyinstaller --onefile --name quran --copy-metadata quran-pm --specpath build src/quran_pm/__main__.py  # dist/quran
```

The npm package is built from [npm/](npm) and the pub.dev package lives in [dart/](dart) (tested
with `dart test`). Releases are published from version tags; see [RELEASING.md](RELEASING.md).

# quran_pm

Install and pin Quranic assets from [Fanar](https://cms.itqan.dev) (mushafs, tafsirs, translations,
fonts) in your Dart or Flutter project, the way a package manager does for code.

```bash
dart pub global activate quran_pm
quran-pm init        # create quran-assets.yaml
quran-pm install     # download the assets it declares and write quran-assets.lock
```

In a Flutter app, run `quran-pm install --flutter` to also list the installed asset folders in
`pubspec.yaml`, so Flutter bundles them.

The package version is the version of the CLI it runs: `dart pub global activate quran_pm 0.2.0`
runs quran-pm 0.2.0. On first use it downloads the standalone `quran-pm` binary for your machine
(macOS arm64/x64, Linux arm64/x64 with glibc, Windows x64) from the
[GitHub Release](https://github.com/Itqan-community/quran-pm/releases), checks it against the
release's `SHA256SUMS`, and keeps it in your cache folder. Python isn't needed.

| Variable | Use |
|---|---|
| `QURAN_PM_CACHE_DIR` | Where to keep downloaded binaries, instead of `~/Library/Caches/quran-pm` (macOS), `$XDG_CACHE_HOME/quran-pm` or `~/.cache/quran-pm` (Linux), `%LOCALAPPDATA%\quran-pm` (Windows). |
| `QURAN_PM_DOWNLOAD_URL` | A folder (`https://` or `file://`) holding the release's binaries and `SHA256SUMS`, such as a mirror, instead of the GitHub Release. |

See the [quran-pm README](https://github.com/Itqan-community/quran-pm#readme) for the commands
and the manifest format.

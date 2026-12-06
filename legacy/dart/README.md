# itqan_cli is now quran_pm

This package was renamed to [quran_pm](https://pub.dev/packages/quran_pm), and its command from
`itqan` to `quran-pm` (alias `quran`). This last release installs quran-pm and keeps `itqan` working, with a note
about the new name. Switch with:

```bash
dart pub global deactivate itqan_cli && dart pub global activate quran_pm
```

Your `itqan-assets.yaml`, `itqan-assets.lock` and saved API keys keep working unchanged. See
[Renamed from itqan-cli](https://github.com/Itqan-community/quran-pm#renamed-from-itqan-cli).

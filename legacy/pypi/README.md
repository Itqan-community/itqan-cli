# itqan-cli is now quran-pm

This package was renamed to [quran-pm](https://pypi.org/project/quran-pm/), and its command from
`itqan` to `quran-pm` (alias `quran`). This last release installs quran-pm and keeps `itqan` working, with a note
about the new name. Switch with:

```bash
pipx uninstall itqan-cli && pipx install quran-pm
```

Your `itqan-assets.yaml`, `itqan-assets.lock` and saved API keys keep working unchanged. See
[Renamed from itqan-cli](https://github.com/Itqan-community/quran-pm#renamed-from-itqan-cli).

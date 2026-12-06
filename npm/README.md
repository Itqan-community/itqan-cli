# quran-pm

Install and pin Quranic assets from [Fanar](https://cms.itqan.dev), Itqan's Quranic data registry, in your project.

```bash
npx quran-pm init       # create quran-assets.yaml
npx quran-pm install    # download the assets it declares
```

Or add it to your project and call `quran-pm` (or its alias `quran`) from `package.json` scripts:

```bash
npm install --save-dev quran-pm
```

```json
{
  "scripts": {
    "assets": "quran-pm install"
  }
}
```

This package runs the standalone `quran-pm` binary for your platform (macOS arm64/x64, Linux
arm64/x64 with glibc, Windows x64), so Python isn't needed. See the
[quran-pm README](https://github.com/Itqan-community/quran-pm#readme) for the commands and the
manifest format.

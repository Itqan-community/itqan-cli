# quran-pm

Install and pin [Itqan](https://github.com/Itqan-community) Quranic assets in your project.

```bash
npx quran-pm init       # create itqan-assets.yaml
npx quran-pm install    # download the assets it declares
```

Or add it to your project and call `quran` from `package.json` scripts:

```bash
npm install --save-dev quran-pm
```

```json
{
  "scripts": {
    "assets": "quran install"
  }
}
```

This package runs the standalone `quran` binary for your platform (macOS arm64/x64, Linux
arm64/x64 with glibc, Windows x64), so Python isn't needed. See the
[quran-pm README](https://github.com/Itqan-community/quran-pm#readme) for the commands and the
manifest format.

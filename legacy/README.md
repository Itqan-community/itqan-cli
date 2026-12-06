# Last releases of the old package names

itqan-cli was renamed to quran-pm in 0.10.0. These folders hold the last release of each old
package. Each one installs quran-pm and keeps the old `itqan` command, which prints a one-line
rename notice and then runs `quran-pm`. So `pipx upgrade itqan-cli`, `npm update itqan-cli` and
`dart pub global activate itqan_cli` keep people's scripts working while pointing them at the new
name.

| Folder | Package | Depends on |
|---|---|---|
| `pypi/` | PyPI `itqan-cli` | PyPI `quran-pm` |
| `npm/` | npm `itqan-cli` | npm `quran-pm` |
| `dart/` | pub.dev `itqan_cli` | pub.dev `quran_pm` |

Homebrew needs no package: the tap's `formula_renames.json` moves `itqan` to `quran-pm`, whose
formula also links `itqan`.

They are published once, by hand, after quran-pm 0.10.0 is out: see
[RELEASING.md](../RELEASING.md#renaming-from-itqan-cli-one-time). They are not part of the regular
release.

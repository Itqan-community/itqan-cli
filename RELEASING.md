# Releasing

Releases are published by [`.github/workflows/release.yml`](.github/workflows/release.yml) when a
version tag is pushed. It runs the tests, builds the package and the standalone binaries
([`binaries.yml`](.github/workflows/binaries.yml)), publishes the package to
[PyPI](https://pypi.org/project/quran-pm/) and creates the GitHub Release with the package, the
binaries and a `SHA256SUMS` file, then publishes the npm packages
([`npm.yml`](.github/workflows/npm.yml)) and the pub.dev package
([`dart.yml`](.github/workflows/dart.yml)) and updates the Homebrew tap. Nothing is published unless
every binary builds and passes its smoke test (`--version`, `--help`, `init` and `install` against
the public registry), and the npm and Dart packages install and run on every platform.

## Steps

1. On a branch with a PR, let [commitizen](https://commitizen-tools.github.io/commitizen/) pick
   the next version from the [Conventional Commits](https://www.conventionalcommits.org/) since
   the last tag, then refresh the lock file:

   ```bash
   uv run cz bump --files-only --yes                    # e.g. 0.2.0
   uv run cz bump --files-only --yes --prerelease rc    # or a pre-release, e.g. 0.2.0rc1
   uv lock
   ```

   This bumps `version` in `pyproject.toml` and moves the `Unreleased` entries in
   [`CHANGELOG.md`](CHANGELOG.md) under the new version. `--files-only` stops it from committing
   or tagging, since the tag belongs on `main` (step 2). Edit the changelog wording if it needs it.
   Use `uv run cz bump --dry-run` to preview, or `uv run cz changelog` to regenerate the
   `Unreleased` section between releases.
2. Once it's merged, tag `main` with the same version and push the tag:

   ```bash
   git switch main && git pull
   git tag v0.2.0
   git push origin v0.2.0
   ```

3. Approve the `pypi` deployment in the workflow run if the environment requires approval.

If the tag doesn't match `pyproject.toml`, the workflow stops before publishing anything. Delete
the tag (`git push --delete origin v0.2.0 && git tag -d v0.2.0`), fix, and tag again.

Versions with `a`, `b` or `rc` (e.g. `0.2.0rc1`) are marked as pre-releases. `pipx install
quran-pm` skips them unless asked for explicitly: `pipx install quran-pm==0.2.0rc1`.

## One-time setup

- **PyPI:** under the project (or, before the first release, under *Your account →
  Publishing → Add a pending publisher*), add a GitHub trusted publisher:
  - Project name: `quran-pm`
  - Owner: `Itqan-community`
  - Repository: `quran-pm`
  - Workflow: `release.yml`
  - Environment: `pypi`
- **GitHub:** create an environment named `pypi` under *Settings → Environments*. Adding required
  reviewers makes every release wait for a maintainer's approval.
- **Homebrew:** after a final (not pre-) release, the `homebrew` job regenerates
  `Formula/quran-pm.rb` in [`Itqan-community/homebrew-tap`](https://github.com/Itqan-community/homebrew-tap)
  with [`scripts/homebrew_formula.py`](scripts/homebrew_formula.py) and pushes it. It pushes with
  an SSH deploy key, so no personal token is stored:

  ```bash
  ssh-keygen -t ed25519 -N "" -C "quran-pm release" -f tap_key
  gh repo deploy-key add tap_key.pub --repo Itqan-community/homebrew-tap --allow-write --title "quran-pm release"
  gh secret set HOMEBREW_TAP_DEPLOY_KEY --repo Itqan-community/quran-pm < tap_key
  rm tap_key tap_key.pub
  ```

  If the job fails, the release is still out on PyPI and GitHub; fix the cause and re-run the job.
- **npm:** the `publish-npm` job publishes `quran-pm` and the platform packages
  `@itqan-community/cli-{darwin-arm64,darwin-x64,linux-arm64,linux-x64,win32-x64}` with
  [trusted publishing](https://docs.npmjs.com/trusted-publishers), so no token is stored. npm only
  lets you set that up for a package that already exists, so publish the first version by hand:
  1. Create the `itqan-community` organization on [npmjs.com](https://www.npmjs.com/org/create)
     (free for public packages). You need two-factor authentication on your npm account.
  2. Build the packages from the latest release and publish them (platform packages first):

     ```bash
     v=0.1.1   # the latest release
     gh release download "v$v" --pattern "quran-pm-$v-*" --dir /tmp/itqan-bin
     python3 scripts/npm_packages.py "$v" /tmp/itqan-bin /tmp/itqan-npm
     npm login
     for p in /tmp/itqan-npm/cli-* /tmp/itqan-npm/quran-pm; do npm publish "$p" --access public; done
     ```

  3. Trust this repository's release workflow for each package (npm 11.10+):

     ```bash
     for p in quran-pm @itqan-community/cli-{darwin-arm64,darwin-x64,linux-arm64,linux-x64,win32-x64}; do
       npm trust github "$p" --repo Itqan-community/quran-pm --file release.yml --env npm --yes
       sleep 2
     done
     ```

  4. Create an environment named `npm` under *Settings → Environments*.

  If the job fails, the release is still out on PyPI and GitHub; fix the cause and re-run the job.
  It skips packages already published at that version.
- **pub.dev:** the `publish-pub` job publishes `quran_pm` with
  [automated publishing](https://dart.dev/tools/pub/automated-publishing), so no token is stored.
  Pre-releases are skipped: pub.dev needs the tag to read `v<pub version>`, and `v0.2.0rc1` isn't
  `v0.2.0-rc.1`. As with npm, the first version has to be published by hand:
  1. Optionally, create a [verified publisher](https://pub.dev/create-publisher) for `quran-pm.dev`
     (needs a DNS TXT record on the domain), so the package shows as published by it.
  2. Build the package from the latest final release and publish it:

     ```bash
     v=0.2.0   # the latest final release
     python3 scripts/dart_package.py "$v" /tmp/itqan-dart
     cd /tmp/itqan-dart && dart pub get && dart pub publish
     ```

     If you created the publisher, move the package to it under *Admin* on its pub.dev page.
  3. Under *Admin → Automated publishing* on the package's pub.dev page, enable publishing from
     GitHub Actions with repository `Itqan-community/quran-pm` and tag pattern `v{{version}}`.
     Tick *Require GitHub Actions environment* and enter `pub.dev`.
  4. Create an environment named `pub.dev` under *Settings → Environments*.

  If the job fails, the release is still out everywhere else; fix the cause and re-run the job.
  It skips a version that's already published.
- **Website** (https://quran-pm.dev): the `Website` workflow builds [site/](site/README.md)
  and deploys it to GitHub Pages from `main`. Releases don't touch it; it redeploys whenever
  `README.md`, `CHANGELOG.md` or `site/` change on `main`. To set it up:
  1. Turn on Pages with GitHub Actions as the source (*Settings → Pages → Build and deployment →
     Source: GitHub Actions*), or:

     ```bash
     gh api -X POST repos/Itqan-community/quran-pm/pages -f build_type=workflow
     ```

  2. In the DNS for `quran-pm.dev` (its Cloudflare zone, or the registrar's DNS), point the domain
     at GitHub Pages. A root domain can't be a `CNAME`, so it gets GitHub's addresses; in
     Cloudflare set every record to **DNS only** (grey cloud), because GitHub can only issue the
     HTTPS certificate when it sees its own servers behind the name:

     | Type | Name | Content |
     |---|---|---|
     | `A` | `@` | `185.199.108.153` |
     | `A` | `@` | `185.199.109.153` |
     | `A` | `@` | `185.199.110.153` |
     | `A` | `@` | `185.199.111.153` |
     | `AAAA` | `@` | `2606:50c0:8000::153` |
     | `AAAA` | `@` | `2606:50c0:8001::153` |
     | `AAAA` | `@` | `2606:50c0:8002::153` |
     | `AAAA` | `@` | `2606:50c0:8003::153` |
     | `CNAME` | `www` | `itqan-community.github.io` |

     GitHub redirects `www.quran-pm.dev` to `quran-pm.dev` once both resolve.
  3. Verify the domain for the organization, so no other GitHub account can serve a site on it:
     *Organization settings → Pages → Add a domain*, enter `quran-pm.dev`, and add the `TXT`
     record it shows. Then click *Verify*.
  4. Set the custom domain on the repository. With a workflow deployment GitHub ignores the
     `CNAME` file in the build, so this setting is what counts:

     ```bash
     gh api -X PUT repos/Itqan-community/quran-pm/pages -f cname=quran-pm.dev
     ```

  5. Run the workflow once (*Actions → Website → Run workflow*). When *Settings → Pages* says the
     DNS check passed and the certificate is ready (minutes to an hour), tick *Enforce HTTPS*, or:

     ```bash
     gh api -X PUT repos/Itqan-community/quran-pm/pages -F https_enforced=true
     ```

## Renaming from itqan-cli (one time)

0.10.0 is the first release as quran-pm. Before tagging it, in this order:

1. **Backend:** deploy the backend change that accepts the quran-pm names as well as the itqan
   ones: `quran-pm/<version>` user agents, the `X-Quran-Pm-Install-Id` / `X-Quran-Pm-Command`
   headers, and `quran-assets.yaml` / `quran-assets.lock` (with `# quran-pm:columns`) in
   Dependabot. The Cloudflare Logpush job must also log the `x-quran-pm-install-id` request
   header, or installs from quran-pm go uncounted in the logs.
2. **GitHub:** rename the repository `Itqan-community/itqan-cli` to `quran-pm` (Settings →
   General). GitHub redirects the old URLs, including old release downloads.
3. **Trusted publishers:** add the new names under the steps above: PyPI pending publisher for
   `quran-pm` (repository `quran-pm`), npm `npm trust github quran-pm ...` (the `@itqan-community/cli-*`
   platform packages keep their names, so update their trust entries to repository `quran-pm`),
   and pub.dev automated publishing for `quran_pm`. New packages can't be trusted before they
   exist: publish the first npm and pub.dev versions by hand as described above.
4. **Setup action:** rename `setup-itqan` to `setup-quran-pm` and release a version that
   downloads `quran-pm-<version>-<platform>` binaries for 0.10.0 and later (and `itqan-*` before
   that), puts `quran-pm`, `quran` and `itqan` on the `PATH`, takes `QURAN_PM_*` inputs and variables
   (still reading `ITQAN_*`), runs `quran-pm install`, and moves the `v1` tag. `quran-pm autoupdate`
   writes workflows that use `setup-quran-pm@v1`.
5. **Tag** `v0.10.0` as usual.

After quran-pm 0.10.0 is on every registry:

6. **Old packages:** publish the last releases in [`legacy/`](legacy/) by hand. Each installs
   quran-pm and keeps an `itqan` command that prints a rename notice.

   ```bash
   (cd legacy/pypi && uv build && uv publish)      # PyPI itqan-cli 0.10.0
   (cd legacy/npm && npm publish)                  # npm itqan-cli 0.10.0
   (cd legacy/dart && dart pub publish)            # pub.dev itqan_cli 0.10.0
   npm deprecate itqan-cli "Renamed to quran-pm: npm install quran-pm"
   ```

   On pub.dev, mark `itqan_cli` as discontinued, replaced by `quran_pm` (package Admin page).
7. **Homebrew:** in `Itqan-community/homebrew-tap`, delete `Formula/itqan.rb` and add
   `formula_renames.json` with `{"itqan": "quran-pm"}`, so `brew upgrade` moves people to
   `quran-pm` (which also links `itqan`).

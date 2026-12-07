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
     gh release download "v$v" --pattern "quran-pm-$v-*" --dir /tmp/qpm-bin
     python3 scripts/npm_packages.py "$v" /tmp/qpm-bin /tmp/qpm-npm
     npm login
     for p in /tmp/qpm-npm/cli-* /tmp/qpm-npm/quran-pm; do npm publish "$p" --access public; done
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
     python3 scripts/dart_package.py "$v" /tmp/qpm-dart
     cd /tmp/qpm-dart && dart pub get && dart pub publish
     ```

     If you created the publisher, move the package to it under *Admin* on its pub.dev page.
  3. Under *Admin → Automated publishing* on the package's pub.dev page, enable publishing from
     GitHub Actions with repository `Itqan-community/quran-pm` and tag pattern `v{{version}}`.
     Tick *Require GitHub Actions environment* and enter `pub.dev`.
  4. Create an environment named `pub.dev` under *Settings → Environments*.

  If the job fails, the release is still out everywhere else; fix the cause and re-run the job.
  It skips a version that's already published.
- **Website** (https://quran-pm.dev): the `Website` workflow builds [site/](site/README.md) and
  deploys it with Wrangler as the static-assets Worker `quran-pm` ([`wrangler.jsonc`](wrangler.jsonc)):
  production on every push to `main` that changes `README.md`, `CHANGELOG.md`, `site/` or
  `wrangler.jsonc`, and a preview version for each pull request from this repository (its URL is
  in the job summary). Releases don't touch it. Nothing has to be created in Cloudflare first: the
  first deploy creates the Worker and attaches `quran-pm.dev` and `www.quran-pm.dev` (the `routes`
  in `wrangler.jsonc`), with their DNS records and certificate. To set it up:
  1. In the Cloudflare account that holds the `quran-pm.dev` zone, create an API token:
     *My Profile → API Tokens → Create Token → Edit Cloudflare Workers* template. Under *Account
     Resources* pick that account, under *Zone Resources* pick `quran-pm.dev`, and add the
     permission *Zone → DNS → Edit* (for the custom domains' records).
  2. Store it and the account ID (on the account's *Workers & Pages* overview page):

     ```bash
     gh secret set CLOUDFLARE_API_TOKEN --repo Itqan-community/quran-pm
     gh secret set CLOUDFLARE_ACCOUNT_ID --repo Itqan-community/quran-pm
     ```

  3. Remove any existing `A`/`AAAA`/`CNAME` records for `quran-pm.dev` and `www.quran-pm.dev`, or
     the first deploy stops on a conflict.
  4. After the first deploy from `main` (or *Actions → Website → Run workflow*), send `www` to the
     bare domain: *Rules → Redirect Rules → Create rule → Redirect from WWW to root* in the zone.

  Leave Cloudflare Access off: the site is public.

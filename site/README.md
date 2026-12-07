# The quran-pm website

The site at https://quran-pm.dev: an Arabic home page (`/`), an English one (`/en/`), and the
docs (`/docs/`), which are built from the repository's `README.md` (one page per `##` section) and
`CHANGELOG.md`. Edit the README and the docs follow; there is no second copy to keep in step.

| Path | What it is |
|---|---|
| `build.py` | Builds everything into `site/dist` (or `--out <folder>`) |
| `templates/home.ar.html`, `templates/home.en.html` | The home pages: title, `---`, description, `---`, body. `{{root}}` is the relative path to the site root |
| `ds/` | A copy of [ITQAN DS](https://claude.ai/artifact/ABbKrpG6j9jYxPAcg3KuYD): its component styles (`bundle.css`), its tokens (`tokens.json`, turned into `assets/ds/tokens.css` by the build) and the icons the site uses (`icons.json`, rendered from its `Icon` component) |
| `static/` | Copied as-is: the page layout (`assets/site.css`), JavaScript, the favicon, `robots.txt` |

The `Website` workflow (`../.github/workflows/site.yml`) deploys it as a static-assets Cloudflare Worker ([`wrangler.jsonc`](../wrangler.jsonc)): production from `main`, a preview version per pull request. The settings are in [RELEASING.md](../RELEASING.md) under "Website".

Build and look at it locally:

```bash
uv run --group site python site/build.py
python3 -m http.server -d site/dist 8000    # then open http://localhost:8000
```

`tests/test_site.py` builds the site and checks that every link between its pages, and every
`#anchor`, exists. A new `##` section in the README gets a docs page by itself; add its slug to
`DOC_GROUPS` in `build.py` to place it in the sidebar (otherwise it is listed under "More").

The site is built on ITQAN DS. Its pages use the system's components as static HTML (the markup
its React components render): Navbar, LanguageSwitch, Hero, SectionHeader, Tabs, Button,
CTABanner, SideNav, Breadcrumb and Footer, styled by the system's own `bundle.css`.
`assets/site.css` only lays them out on the page and styles the code samples and the docs prose,
with the system's tokens and no colours of its own; `tests/test_site.py` checks that. To pick up
a new version of the system, copy its `components/bundle.css` and `tokens.json` into `ds/`.

The Thmanyah fonts are licensed to the Itqan team only, so the site names them first in its font
stacks but never serves them; visitors get IBM Plex Sans Arabic, Noto Naskh Arabic and JetBrains
Mono from Google Fonts.

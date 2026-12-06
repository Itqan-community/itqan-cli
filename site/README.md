# The quran-pm website

The site at https://quran-pm.itqan.dev: an Arabic home page (`/`), an English one (`/en/`), and the
docs (`/docs/`), which are built from the repository's `README.md` (one page per `##` section) and
`CHANGELOG.md`. Edit the README and the docs follow; there is no second copy to keep in step.

| Path | What it is |
|---|---|
| `build.py` | Builds everything into `site/dist` (or `--out <folder>`) |
| `templates/home.ar.html`, `templates/home.en.html` | The home pages: title, `---`, description, `---`, body. `{{root}}` is the relative path to the site root |
| `static/` | Copied as-is: CSS, JavaScript, the favicon, `robots.txt` |
| `../.github/workflows/site.yml` | Builds on pull requests, deploys to GitHub Pages from `main` |

Build and look at it locally:

```bash
uv run --group site python site/build.py
python3 -m http.server -d site/dist 8000    # then open http://localhost:8000
```

`tests/test_site.py` builds the site and checks that every link between its pages, and every
`#anchor`, exists. A new `##` section in the README gets a docs page by itself; add its slug to
`DOC_GROUPS` in `build.py` to place it in the sidebar (otherwise it is listed under "More").

The design follows ITQAN DS, technical side (navy, blue, mint), as in the Fanar landing pages. The
Thmanyah fonts are licensed to the Itqan team only, so the site names them first in its font stacks
but never serves them; visitors get IBM Plex Sans Arabic, Noto Naskh Arabic and JetBrains Mono from
Google Fonts.

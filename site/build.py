"""Build the quran-pm website into a folder of static files.

The landing pages come from ``site/templates``; the docs come from the repository's README.md (one
page per ``##`` section) and CHANGELOG.md, so the site never drifts from them. Every link between
pages is relative, so the output works at https://quran-pm.itqan.dev/ and under a project path such
as https://itqan-community.github.io/quran-pm/ alike.

    uv run --group site python site/build.py            # writes site/dist
    uv run --group site python site/build.py --out _site
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import datetime as dt
import html
from pathlib import Path
import posixpath
import re
import shutil
import unicodedata

import markdown

SITE = Path(__file__).resolve().parent
REPO_ROOT = SITE.parent
DOMAIN = "quran-pm.itqan.dev"
BASE_URL = f"https://{DOMAIN}/"
REPO_URL = "https://github.com/Itqan-community/quran-pm"

# Docs sidebar groups, by the README's ## headings (their GitHub slugs). A section that isn't listed
# here still gets a page, under "More", so a new README section never disappears from the site.
DOC_GROUPS = [
    ("Start", ["overview", "install", "quick-start", "use-the-assets-in-your-app"]),
    ("Guides", ["the-manifest", "updating-assets", "assets-that-need-access-approval", "ci"]),
    ("Reference", ["commands", "configuration", "troubleshooting", "renamed-from-itqan-cli", "changelog"]),
    ("Contributing", ["development"]),
]

_FENCE = re.compile(r"^\s*(```|~~~)")
_TAG = re.compile(r"<[^>]+>")
_SPECIAL = {"’": "", "'": ""}


def github_slug(text: str, separator: str = "-") -> str:
    """The id GitHub gives a heading, so README anchors (#install, #ci...) keep working."""
    text = _TAG.sub("", html.unescape(text)).strip().lower()
    for k, v in _SPECIAL.items():
        text = text.replace(k, v)
    out = []
    for ch in text:
        if ch.isalnum() or ch in "-_":
            out.append(ch)
        elif ch == " ":
            out.append(separator)
        elif unicodedata.category(ch).startswith("M"):
            out.append(ch)
    return "".join(out)


@dataclass
class Page:
    slug: str  # "" for the docs index
    title: str
    body_md: str
    html: str = ""
    ids: set[str] = field(default_factory=set)
    toc: list[tuple[str, str]] = field(default_factory=list)  # (id, title) of the page's ## headings

    @property
    def path(self) -> str:
        """Output folder, relative to the site root."""
        return "docs/" if self.slug == "overview" else f"docs/{self.slug}/"


def split_readme(text: str) -> list[Page]:
    """The README as pages: the introduction (after the badges and title) and one per ## section."""
    lines = text.splitlines()
    sections: list[tuple[str, list[str]]] = [("Overview", [])]
    in_fence = False
    for line in lines:
        if _FENCE.match(line):
            in_fence = not in_fence
        if not in_fence and line.startswith("## "):
            sections.append((line[3:].strip(), []))
            continue
        sections[-1][1].append(line)

    pages = []
    for title, body in sections:
        if title == "Overview":
            # Drop the H1, the badges and the in-page contents line: the site has its own navigation.
            intro = "\n".join(ln for ln in body if not ln.startswith(("# ", "[![")))
            intro = re.sub(r"\*\*Contents:\*\*.*?(\n\s*\n|\Z)", "", intro, flags=re.S).strip()
            # "**quran-pm, the Quran package manager** (formerly ...)": the h1 says the first part.
            intro = re.sub(
                r"^\*\*[^*]+\*\*[ \t]*\((.*?)\)[ \t]*$",
                lambda m: m.group(1)[:1].upper() + m.group(1)[1:] + ".",
                intro,
                count=1,
                flags=re.M,
            )
            pages.append(Page("overview", "Overview", intro))
            continue
        pages.append(Page(github_slug(title), title, shift_headings("\n".join(body)).strip()))
    return pages


def shift_headings(text: str) -> str:
    """### becomes ##, #### becomes ###: the section title is the page's h1."""
    out, in_fence = [], False
    for line in text.splitlines():
        if _FENCE.match(line):
            in_fence = not in_fence
        if not in_fence and re.match(r"^#{3,6} ", line):
            line = line[1:]
        out.append(line)
    return "\n".join(out)


def render_markdown(text: str) -> tuple[str, list[tuple[str, str]], set[str]]:
    md = markdown.Markdown(
        extensions=["tables", "fenced_code", "toc", "sane_lists"],
        extension_configs={"toc": {"slugify": github_slug, "permalink": False}},
    )
    body = md.convert(text)
    toc = [(t["id"], html.unescape(t["name"])) for t in md.toc_tokens if t["level"] == 2]
    ids = set(re.findall(r'\sid="([^"]+)"', body))
    body = body.replace("<table>", '<div class="table-wrap"><table>').replace("</table>", "</table></div>")
    return body, toc, ids


def rel(from_dir: str, to: str) -> str:
    """Relative link from an output folder ("docs/ci/") to a site folder ("docs/install/#npm")."""
    path, _, fragment = to.partition("#")
    link = posixpath.relpath(path or ".", from_dir or ".")
    link = "./" if link == "." else link + "/"
    return link + ("#" + fragment if fragment else "")


def rewrite_links(page: Page, anchor_page: dict[str, Page]) -> str:
    def fix(m: re.Match[str]) -> str:
        href = html.unescape(m.group(1))
        if href.startswith("#"):
            anchor = href[1:]
            target = anchor_page.get(anchor)
            if target is None or target is page:
                return m.group(0)
            if anchor == target.slug:
                return f'href="{rel(page.path, target.path)}"'
            return f'href="{rel(page.path, target.path)}#{anchor}"'
        if re.match(r"^[a-z][a-z0-9+.-]*:", href):  # http:, https:, mailto:
            return m.group(0)
        # A file in the repository (LICENSE, RELEASING.md, npm/...): link to it on GitHub.
        return f'href="{REPO_URL}/blob/main/{href.lstrip("./")}"'

    return re.sub(r'href="([^"]*)"', fix, page.html)


# ----------------------------------------------------------------------------------- page chrome

STRINGS = {
    "ar": {
        "dir": "rtl",
        "skip": "انتقل إلى المحتوى",
        "nav_label": "أقسام الموقع",
        "nav": [("#start", "البدء"), ("#apps", "في تطبيقك"), ("#ci", "التكامل المستمر"), ("#commands", "الأوامر")],
        "docs": "التوثيق",
        "other_lang": ("English", "en/"),
        "footer_about": "أداة مفتوحة المصدر بترخيص MIT، من مجتمع إتقان.",
        "f_tool": "الأداة",
        "f_repo": "المستودع على GitHub",
        "f_releases": "الإصدارات",
        "f_changelog": "سجلّ التغييرات",
        "f_packages": "الحزم",
        "f_itqan": "إتقان",
        "f_fanar": "فنار",
        "f_community": "مجتمع إتقان",
    },
    "en": {
        "dir": "ltr",
        "skip": "Skip to content",
        "nav_label": "Site sections",
        "nav": [("#start", "Get started"), ("#apps", "In your app"), ("#ci", "CI"), ("#commands", "Commands")],
        "docs": "Docs",
        "other_lang": ("العربية", ""),
        "footer_about": "Open source under the MIT licence, from the Itqan community.",
        "f_tool": "The tool",
        "f_repo": "Repository on GitHub",
        "f_releases": "Releases",
        "f_changelog": "Changelog",
        "f_packages": "Packages",
        "f_itqan": "Itqan",
        "f_fanar": "Fanar",
        "f_community": "Itqan community",
    },
}

MARK_SVG = (
    '<svg width="{s}" height="{s}" viewBox="0 0 26 26" aria-hidden="true">'
    '<polygon points="13,1.5 16.37,4.87 21.13,4.87 21.13,9.63 24.5,13 21.13,16.37 21.13,21.13 16.37,21.13 '
    '13,24.5 9.63,21.13 4.87,21.13 4.87,16.37 1.5,13 4.87,9.63 4.87,4.87 9.63,4.87" fill="none" stroke="#86ccac" '
    'stroke-width="1.6" stroke-linejoin="round"/><path d="M10 9.5 13.5 13 10 16.5" fill="none" stroke="#fff" '
    'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/><path d="M14.5 16.5h2.5" stroke="#86ccac" '
    'stroke-width="1.8" stroke-linecap="round"/></svg>'
)
GITHUB_ICON = (
    '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 4c-2 0-2 2-2 4s-2 4-2 4 2 2 2 4 '
    '0 4 2 4M16 4c2 0 2 2 2 4s2 4 2 4-2 2-2 4 0 4-2 4"/></svg>'
)
FONTS = (
    '<link rel="preconnect" href="https://fonts.googleapis.com">\n'
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
    '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Arabic:wght@400;500;700'
    '&amp;family=JetBrains+Mono:wght@400;500;700&amp;family=Noto+Naskh+Arabic:wght@500&amp;display=swap">'
)


def header(lang: str, out_dir: str, home: bool, current_docs: bool = False) -> str:
    s = STRINGS[lang]
    home_path = "" if lang == "ar" else "en/"
    home_href = rel(out_dir, home_path)
    nav = []
    for href, label in s["nav"]:
        nav.append(f'<a href="{href if home else home_href + href}">{label}</a>')
    current = ' aria-current="page"' if current_docs else ""
    nav.append(f'<a href="{rel(out_dir, "docs/")}"{current}>{s["docs"]}</a>')
    other_label, other_path = s["other_lang"]
    other_lang = "en" if lang == "ar" else "ar"
    return f"""<a class="skip" href="#main">{s["skip"]}</a>
<header class="site-header">
<div class="wrap">
<a class="brand" href="{home_href}">{MARK_SVG.format(s=34)}<span class="wordmark">quran<span>-pm</span></span></a>
<nav class="site-nav" aria-label="{s["nav_label"]}">{"".join(nav)}</nav>
<div class="header-end">
<a href="{REPO_URL}">{GITHUB_ICON}<span>GitHub</span></a>
<a href="{rel(out_dir, other_path)}" lang="{other_lang}" hreflang="{other_lang}">{other_label}</a>
</div>
</div>
</header>"""


def footer(lang: str, out_dir: str) -> str:
    s = STRINGS[lang]
    return f"""<footer class="site-footer">
<div class="wrap">
<div class="about"><span class="wordmark" style="color:#fff">quran<span>-pm</span></span><p>{s["footer_about"]}</p></div>
<nav aria-label="{s["f_tool"]}"><b>{s["f_tool"]}</b><a href="{REPO_URL}">{s["f_repo"]}</a>\
<a href="{REPO_URL}/releases">{s["f_releases"]}</a><a href="{rel(out_dir, "docs/changelog/")}">{s["f_changelog"]}</a></nav>
<nav aria-label="{s["f_packages"]}"><b>{s["f_packages"]}</b><a href="https://pypi.org/project/quran-pm/">PyPI</a>\
<a href="https://www.npmjs.com/package/quran-pm">npm</a><a href="https://pub.dev/packages/quran_pm">pub.dev</a>\
<a href="https://github.com/Itqan-community/homebrew-tap">Homebrew</a>\
<a href="https://github.com/Itqan-community/setup-quran-pm">setup-quran-pm</a></nav>
<nav aria-label="{s["f_itqan"]}"><b>{s["f_itqan"]}</b><a href="https://cms.itqan.dev">{s["f_fanar"]}</a>\
<a href="https://community.itqan.dev">{s["f_community"]}</a></nav>
</div>
</footer>"""


def layout(
    *,
    lang: str,
    out_dir: str,
    title: str,
    description: str,
    body: str,
    home: bool = False,
    alternates: dict[str, str] | None = None,
    current_docs: bool = False,
) -> str:
    s = STRINGS[lang]
    assets = rel(out_dir, "assets/")
    canonical = BASE_URL + out_dir
    alt = "".join(
        f'<link rel="alternate" hreflang="{code}" href="{BASE_URL + path}">\n'
        for code, path in (alternates or {}).items()
    )
    return f"""<!doctype html>
<html lang="{lang}" dir="{s["dir"]}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(description)}">
<link rel="canonical" href="{canonical}">
{alt}<meta property="og:type" content="website">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(description)}">
<meta property="og:url" content="{canonical}">
<meta name="theme-color" content="#0b2833">
<link rel="icon" href="{assets}mark.svg" type="image/svg+xml">
{FONTS}
<link rel="stylesheet" href="{assets}site.css">
<script src="{assets}site.js" defer></script>
</head>
<body>
{header(lang, out_dir, home, current_docs)}
{body}
{footer(lang, out_dir)}
</body>
</html>
"""


# --------------------------------------------------------------------------------------- pages


def build_home(out: Path, lang: str, out_dir: str) -> None:
    src = (SITE / "templates" / f"home.{lang}.html").read_text(encoding="utf-8")
    title, description, body = src.split("\n---\n", 2)
    body = body.replace("{{root}}", rel(out_dir, ""))
    page = layout(
        lang=lang,
        out_dir=out_dir,
        title=title.strip(),
        description=description.strip(),
        body=body,
        home=True,
        alternates={"ar": "", "en": "en/", "x-default": ""},
    )
    write(out / out_dir / "index.html", page)


ARIA_CURRENT = ' aria-current="page"'


def docs_nav(pages: dict[str, Page], current: Page) -> str:
    listed = {slug for _, slugs in DOC_GROUPS for slug in slugs}
    groups = [(g, [pages[s] for s in slugs if s in pages]) for g, slugs in DOC_GROUPS]
    extra = [p for s, p in pages.items() if s not in listed]
    if extra:
        groups.append(("More", extra))
    parts = []
    for name, items in groups:
        if not items:
            continue
        links = "".join(
            f'<li><a href="{rel(current.path, p.path)}"{ARIA_CURRENT if p is current else ""}>'
            f"{html.escape(p.title)}</a></li>"
            for p in items
        )
        parts.append(f'<p class="group">{name}</p><ul>{links}</ul>')
    return (
        '<nav class="docs-nav" aria-label="Documentation"><details open><summary>Contents</summary>'
        + "".join(parts)
        + "</details></nav>"
    )


def build_docs(out: Path) -> list[str]:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    pages_list = split_readme(readme)
    cl_body = re.sub(r"^# .*\n", "", changelog, count=1)
    pages_list.append(Page("changelog", "Changelog", cl_body))

    for p in pages_list:
        p.html, p.toc, p.ids = render_markdown(p.body_md)
        p.ids.add(p.slug)

    anchor_page: dict[str, Page] = {}
    for p in pages_list:
        for i in sorted(p.ids):
            anchor_page.setdefault(i, p)
    # The page slugs themselves win: "#ci" always means the CI page.
    for p in pages_list:
        anchor_page[p.slug] = p

    pages = {p.slug: p for p in pages_list}
    order = [s for _, slugs in DOC_GROUPS for s in slugs if s in pages] + [
        s for s in pages if s not in {x for _, sl in DOC_GROUPS for x in sl}
    ]

    written = []
    for idx, slug in enumerate(order):
        p = pages[slug]
        body_html = rewrite_links(p, anchor_page)
        prev_p = pages[order[idx - 1]] if idx > 0 else None
        next_p = pages[order[idx + 1]] if idx + 1 < len(order) else None
        pager = '<nav class="pager" aria-label="Previous and next">'
        if prev_p:
            pager += f'<a href="{rel(p.path, prev_p.path)}"><span>Previous</span><b>{html.escape(prev_p.title)}</b></a>'
        if next_p:
            pager += (
                f'<a class="next" href="{rel(p.path, next_p.path)}"><span>Next</span>'
                f"<b>{html.escape(next_p.title)}</b></a>"
            )
        pager += "</nav>"
        toc = ""
        if len(p.toc) > 1:
            toc = (
                '<aside class="docs-toc" aria-label="On this page"><b>On this page</b>'
                + "".join(f'<a href="#{i}">{html.escape(t)}</a>' for i, t in p.toc)
                + "</aside>"
            )
        edit = REPO_URL + "/blob/main/" + ("CHANGELOG.md" if slug == "changelog" else "README.md")
        title = "quran-pm docs" if slug == "overview" else f"{p.title} · quran-pm docs"
        h1 = "quran-pm, the Quran package manager" if slug == "overview" else p.title
        body = f"""<div class="wrap docs">
{docs_nav(pages, p)}
<main id="main" class="docs-main prose">
<h1 id="{p.slug}">{html.escape(h1)}</h1>
{body_html}
<p class="docs-note">This page is built from <a href="{edit}">{edit.rsplit("/", 1)[1]}</a> in the repository.</p>
{pager}
</main>
{toc}
</div>"""
        description = first_sentence(p.body_md) or "Documentation for quran-pm, the Quran package manager."
        write(
            out / p.path / "index.html",
            layout(lang="en", out_dir=p.path, title=title, description=description, body=body, current_docs=True),
        )
        written.append(p.path)
    return written


def first_sentence(md_text: str) -> str:
    for block in md_text.split("\n\n"):
        block = block.strip()
        if block and not block.startswith(("```", "|", "#", "-", "1.")):
            plain = re.sub(r"[`*_]|\[([^\]]*)\]\([^)]*\)", r"\1", block).replace("\n", " ")
            return (plain.split(". ")[0] + ".")[:200]
    return ""


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def build(out: Path) -> list[str]:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(SITE / "static", out)
    build_home(out, "ar", "")
    build_home(out, "en", "en/")
    paths = ["", "en/"] + build_docs(out)
    (out / "CNAME").write_text(DOMAIN + "\n", encoding="utf-8")
    today = dt.date.today().isoformat()
    urls = "".join(f"<url><loc>{BASE_URL + p}</loc><lastmod>{today}</lastmod></url>" for p in paths)
    write(
        out / "sitemap.xml",
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f"{urls}</urlset>\n",
    )
    write(
        out / "404.html",
        layout(
            lang="en",
            out_dir="",
            title="Page not found · quran-pm",
            description="This page does not exist.",
            body='<main id="main" class="wrap section stack"><h1 class="display-2">Page not found</h1>'
            '<p class="muted">The page may have moved. Start from the <a href="/">home page</a> or the '
            '<a href="/docs/">docs</a>.</p></main>',
        ),
    )
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=SITE / "dist", help="output folder (replaced)")
    args = parser.parse_args()
    paths = build(args.out)
    print(f"Built {len(paths)} pages into {args.out}")


if __name__ == "__main__":
    main()

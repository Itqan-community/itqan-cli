"""Build the quran-pm website into a folder of static files.

The landing pages come from ``site/templates``; the docs come from the repository's README.md (one
page per ``##`` section) and CHANGELOG.md, so the site never drifts from them. Every link between
pages is relative, so the output works at https://quran-pm.dev/ and at a Cloudflare preview URL
alike.

    uv run --group site python site/build.py            # writes site/dist
    uv run --group site python site/build.py --out _site
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import datetime as dt
import html
import json
from pathlib import Path
import posixpath
import re
import shutil
import unicodedata

import markdown

SITE = Path(__file__).resolve().parent
REPO_ROOT = SITE.parent
DOMAIN = "quran-pm.dev"
BASE_URL = f"https://{DOMAIN}/"
REPO_URL = "https://github.com/Itqan-community/quran-pm"

# Docs sidebar groups, by the README's ## headings (their GitHub slugs). A section that isn't listed
# here still gets a page, under "More", so a new README section never disappears from the site.
DOC_GROUPS = [
    ("Start", ["overview", "install", "quick-start", "use-the-assets-in-your-app"]),
    ("Guides", ["the-manifest", "updating-assets", "assets-that-need-access-approval", "ci"]),
    ("Reference", ["commands", "configuration", "troubleshooting", "changelog"]),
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
#
# The look comes from ITQAN DS (https://claude.ai/artifact/ABbKrpG6j9jYxPAcg3KuYD): site/ds holds a
# copy of its component styles (bundle.css), its tokens (tokens.json) and the icons the site uses
# (icons.json, rendered from its Icon component). The markup below is what its React components
# (Navbar, LanguageSwitch, Button, SideNav, Breadcrumb, Footer...) render, written out as static
# HTML so the site needs no JavaScript framework. site/static/assets/site.css only lays the
# components out on the page; it uses the system's tokens, never its own colours.

DS = SITE / "ds"
ICONS: dict[str, str] = json.loads((DS / "icons.json").read_text(encoding="utf-8"))

# Thmanyah is licensed to the Itqan team only, so the site names it first but never serves it.
FONT_FALLBACKS = {
    "display": '"Thmanyah Serif Display", "Noto Naskh Arabic", Georgia, serif',
    "text": '"Thmanyah Serif Text", "Noto Naskh Arabic", Georgia, serif',
    "body": '"Thmanyah Sans", "IBM Plex Sans Arabic", system-ui, -apple-system, "Segoe UI", sans-serif',
}


def icon(name: str) -> str:
    return ICONS[name]


def tokens_css() -> str:
    """The DS tokens as CSS custom properties (light theme), as its design-system runtime defines them."""
    tokens = json.loads((DS / "tokens.json").read_text(encoding="utf-8"))
    ref = re.compile(r"\{([a-z0-9_-]+)\}")

    def value(v: object) -> str:
        if isinstance(v, dict):
            v = v.get("light")
        return ref.sub(lambda m: f"var(--{m.group(1)})", str(v))

    lines = [f"--{t['name']}: {value(t['value'])};" for t in tokens["color"]["tokens"]]
    for group in ("spacing", "radius", "width"):
        lines += [f"--{t['name']}: {t['value']};" for t in tokens[group]["tokens"]]
    for name, stack in FONT_FALLBACKS.items():
        lines.append(f"--font-{name}: {stack};")
    for group in tokens["type"]["groups"]:
        family = f"var(--font-{group['family']})"
        for s in group["styles"]:
            name = s["name"] if s["name"].startswith("text-") else "text-" + s["name"]  # --text-display-lg-medium
            lines.append(f"--{name}: {s['fontWeight']} {s['fontSize']}/{s['lineHeight']} {family};")
    return (
        "/* Generated by site/build.py from site/ds/tokens.json (ITQAN DS). */\n:root {\n  "
        + "\n  ".join(lines)
        + "\n}\n"
    )


STRINGS = {
    "ar": {
        "dir": "rtl",
        "skip": "انتقل إلى المحتوى",
        "nav_label": "التنقّل الرئيسي",
        "nav": [("#start", "البدء"), ("#apps", "في تطبيقك"), ("#ci", "التكامل المستمر"), ("#commands", "الأوامر")],
        "docs": "التوثيق",
        "lang_label": "اللغة",
        "footer_about": "مدير حزم القرآن: يضيف المصاحف والتفاسير والترجمات والخطوط من فنار إلى مشروعك.",
        "legal": "مفتوح المصدر بترخيص MIT، من مجتمع إتقان.",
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
        "nav_label": "Main navigation",
        "nav": [("#start", "Get started"), ("#apps", "In your app"), ("#ci", "CI"), ("#commands", "Commands")],
        "docs": "Docs",
        "lang_label": "Language",
        "footer_about": "The Quran package manager: adds mushafs, tafsirs, translations and fonts from Fanar to your project.",
        "legal": "Open source under the MIT licence, from the Itqan community.",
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

FONTS = (
    '<link rel="preconnect" href="https://fonts.googleapis.com">\n'
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
    '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Arabic:wght@300;400;500;700'
    '&amp;family=JetBrains+Mono:wght@400;500;700&amp;family=Noto+Naskh+Arabic:wght@500;700&amp;display=swap">'
)
ARIA_CURRENT = ' aria-current="page"'
LTR = ' dir="ltr"'


def wordmark(size: str = "md") -> str:
    return f'<span class="wordmark wordmark--{size}" dir="ltr">quran<span>-pm</span></span>'


def button(
    label: str, href: str, hierarchy: str = "primary", size: str = "md", trailing: str = "", extra: str = ""
) -> str:
    """ItqanDS Button rendered as a link."""
    icon_html = f'<span class="uui-btn__icon" aria-hidden="true">{icon(trailing)}</span>' if trailing else ""
    return (
        f'<a class="uui uui-btn uui-btn--{size} uui-btn--{hierarchy}" href="{href}"{extra}>'
        f"<span>{label}</span>{icon_html}</a>"
    )


def language_switch(lang: str, out_dir: str, alt_path: str | None) -> str:
    """ItqanDS LanguageSwitch (segmented). alt_path: the page in the other language, if there is one."""
    s = STRINGS[lang]
    if alt_path is None:
        return ""
    ar_href = rel(out_dir, alt_path) if lang == "en" else rel(out_dir, out_dir)
    en_href = rel(out_dir, alt_path) if lang == "ar" else rel(out_dir, out_dir)
    on_ar = ' aria-current="true" class="uui-lang__opt is-on"' if lang == "ar" else ' class="uui-lang__opt"'
    on_en = ' aria-current="true" class="uui-lang__opt is-on"' if lang == "en" else ' class="uui-lang__opt"'
    return (
        f'<div role="group" aria-label="{s["lang_label"]}" class="uui uui-lang uui-lang--segmented">'
        f'<a href="{ar_href}" lang="ar" hreflang="ar"{on_ar}>ع</a>'
        f'<a href="{en_href}" lang="en" hreflang="en"{on_en}>EN</a></div>'
    )


def header(lang: str, out_dir: str, home: bool, current_docs: bool = False, alt_path: str | None = None) -> str:
    """ItqanDS Navbar (solid), with the LanguageSwitch and a GitHub button as its actions."""
    s = STRINGS[lang]
    home_href = rel(out_dir, "" if lang == "ar" else "en/")
    links = [
        f'<li class="nav-section"><a class="uui-nav__link" href="{href if home else home_href + href}">{label}</a></li>'
        for href, label in s["nav"]
    ]
    docs_cls = "uui-nav__link is-on" if current_docs else "uui-nav__link"
    current = ARIA_CURRENT if current_docs else ""
    links.append(f'<li><a class="{docs_cls}" href="{rel(out_dir, "docs/")}"{current}>{s["docs"]}</a></li>')
    github = button("GitHub", REPO_URL, "secondary", "md", extra=' dir="ltr"')
    return f"""<a class="skip" href="#main">{s["skip"]}</a>
<header class="site-header">
<nav aria-label="{s["nav_label"]}" class="uui uui-nav uui-nav--solid">
<a class="brand" href="{home_href}">{wordmark()}</a>
<ul class="uui-nav__links">{"".join(links)}</ul>
<div class="uui-nav__actions">{language_switch(lang, out_dir, alt_path)}{github}</div>
</nav>
</header>"""


def footer(lang: str, out_dir: str) -> str:
    """ItqanDS Footer (full)."""
    s = STRINGS[lang]
    columns = [
        (
            s["f_tool"],
            [
                (s["f_repo"], REPO_URL, False),
                (s["f_releases"], REPO_URL + "/releases", False),
                (s["f_changelog"], rel(out_dir, "docs/changelog/"), False),
            ],
        ),
        (
            s["f_packages"],
            [
                ("PyPI", "https://pypi.org/project/quran-pm/", True),
                ("npm", "https://www.npmjs.com/package/quran-pm", True),
                ("pub.dev", "https://pub.dev/packages/quran_pm", True),
                ("Homebrew", "https://github.com/Itqan-community/homebrew-tap", True),
                ("setup-quran-pm", "https://github.com/Itqan-community/setup-quran-pm", True),
            ],
        ),
        (
            s["f_itqan"],
            [(s["f_fanar"], "https://cms.itqan.dev", False), (s["f_community"], "https://community.itqan.dev", False)],
        ),
    ]
    cols = "".join(
        f'<nav aria-label="{title}" class="uui-footer__col"><h2>{title}</h2>'
        + "".join(f'<a href="{href}"{LTR if ltr else ""}>{label}</a>' for label, href, ltr in links)
        + "</nav>"
        for title, links in columns
    )
    return f"""<footer class="site-footer">
<div class="uui uui-footer">
<div class="uui-footer__grid">
<div class="uui-footer__brand">{wordmark("lg")}<p>{s["footer_about"]}</p></div>
{cols}
</div>
<div class="uui-footer__legal"><span>{s["legal"]}</span><span class="uui-footer__note">{icon("code-01")}<span dir="ltr">{DOMAIN}</span></span></div>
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
    alt_path: str | None = None,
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
<link rel="stylesheet" href="{assets}ds/tokens.css">
<link rel="stylesheet" href="{assets}ds/bundle.css">
<link rel="stylesheet" href="{assets}site.css">
<script src="{assets}site.js" defer></script>
</head>
<body class="uui">
{header(lang, out_dir, home, current_docs, alt_path)}
{body}
{footer(lang, out_dir)}
</body>
</html>
"""


# --------------------------------------------------------------------------------------- pages

_ICON_TAG = re.compile(r"\{\{icon:([a-z0-9-]+)\}\}")


def build_home(out: Path, lang: str, out_dir: str) -> None:
    src = (SITE / "templates" / f"home.{lang}.html").read_text(encoding="utf-8")
    title, description, body = src.split("\n---\n", 2)
    body = body.replace("{{root}}", rel(out_dir, ""))
    body = _ICON_TAG.sub(lambda m: icon(m.group(1)), body)
    page = layout(
        lang=lang,
        out_dir=out_dir,
        title=title.strip(),
        description=description.strip(),
        body=body,
        home=True,
        alternates={"ar": "", "en": "en/", "x-default": ""},
        alt_path="en/" if lang == "ar" else "",
    )
    write(out / out_dir / "index.html", page)


def docs_nav(pages: dict[str, Page], current: Page) -> str:
    """ItqanDS SideNav, inside a <details> so it folds away on a phone."""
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
            f'<li><a href="{rel(current.path, p.path)}"'
            + (f'{ARIA_CURRENT} class="uui-side__item is-on"' if p is current else ' class="uui-side__item"')
            + f'><span class="uui-side__label">{html.escape(p.title)}</span></a></li>'
            for p in items
        )
        parts.append(
            f'<div class="uui-side__section"><span class="uui-side__heading">{name}</span><ul>{links}</ul></div>'
        )
    return (
        '<aside class="docs-nav"><details open><summary>Contents</summary>'
        '<nav aria-label="Documentation" class="uui uui-side">' + "".join(parts) + "</nav></details></aside>"
    )


def breadcrumb(page: Page) -> str:
    """ItqanDS Breadcrumb: home, Docs, this page."""
    sep = f'<span class="uui-crumbs__sep" aria-hidden="true">{CHEVRON}</span>'
    items = [f'<li><a href="{rel(page.path, "en/")}">Home</a></li>']
    if page.slug == "overview":
        items.append(f'<li>{sep}<span aria-current="page" class="uui-crumbs__current">Docs</span></li>')
    else:
        items.append(f'<li>{sep}<a href="{rel(page.path, "docs/")}">Docs</a></li>')
        items.append(
            f'<li>{sep}<span aria-current="page" class="uui-crumbs__current">{html.escape(page.title)}</span></li>'
        )
    return f'<nav aria-label="Breadcrumb" class="uui uui-crumbs"><ol>{"".join(items)}</ol></nav>'


CHEVRON = (
    '<svg viewBox="0 0 24 24" width="1.25em" height="1.25em" fill="none" aria-hidden="true" class="uui-icon">'
    '<path d="M9 6C9 6 15 10.42 15 12C15 13.58 9 18 9 18" stroke="currentColor" stroke-width="1.5" '
    'stroke-linecap="round" stroke-linejoin="round"></path></svg>'
)


def build_docs(out: Path) -> list[str]:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    pages_list = split_readme(readme)
    cl_body = re.sub(r"^# .*\n", "", changelog, count=1)
    # The site lists quran-pm's own releases; the ones from before the rename stay in CHANGELOG.md.
    first_release = cl_body.find("\n## v0.9.0")
    if first_release != -1:
        cl_body = cl_body[:first_release].rstrip() + (
            f"\n\nEarlier releases are in [CHANGELOG.md]({REPO_URL}/blob/main/CHANGELOG.md).\n"
        )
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
            pager += (
                f'<a class="pager__link" href="{rel(p.path, prev_p.path)}"><span>Previous</span>'
                f"<b>{html.escape(prev_p.title)}</b></a>"
            )
        if next_p:
            pager += (
                f'<a class="pager__link pager__link--next" href="{rel(p.path, next_p.path)}"><span>Next</span>'
                f"<b>{html.escape(next_p.title)}</b></a>"
            )
        pager += "</nav>"
        toc = ""
        if len(p.toc) > 1:
            toc = (
                '<aside class="docs-toc"><nav aria-label="On this page" class="uui uui-side">'
                '<div class="uui-side__section"><span class="uui-side__heading">On this page</span><ul>'
                + "".join(
                    f'<li><a class="uui-side__item" href="#{i}"><span class="uui-side__label">{html.escape(t)}</span></a></li>'
                    for i, t in p.toc
                )
                + "</ul></div></nav></aside>"
            )
        edit = REPO_URL + "/blob/main/" + ("CHANGELOG.md" if slug == "changelog" else "README.md")
        title = "quran-pm docs" if slug == "overview" else f"{p.title} · quran-pm docs"
        h1 = "quran-pm, the Quran package manager" if slug == "overview" else p.title
        body = f"""<div class="wrap docs">
{docs_nav(pages, p)}
<main id="main" class="docs-main">
{breadcrumb(p)}
<article class="prose">
<h1 id="{p.slug}">{html.escape(h1)}</h1>
{body_html}
<p class="docs-note">This page is built from <a href="{edit}">{edit.rsplit("/", 1)[1]}</a> in the repository.</p>
</article>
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
    (out / "assets" / "ds").mkdir(parents=True, exist_ok=True)
    shutil.copy(DS / "bundle.css", out / "assets" / "ds" / "bundle.css")
    write(out / "assets" / "ds" / "tokens.css", tokens_css())
    build_home(out, "ar", "")
    build_home(out, "en", "en/")
    paths = ["", "en/"] + build_docs(out)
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
            body='<main id="main" class="wrap section stack"><h1 class="display-title">Page not found</h1>'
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

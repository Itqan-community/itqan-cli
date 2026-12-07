"""The website builds, and every link inside it lands on a page and anchor that exist."""

from html.parser import HTMLParser
import importlib.util
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

import pytest

pytest.importorskip("markdown")

ROOT = Path(__file__).resolve().parent.parent


def _load_build():
    spec = importlib.util.spec_from_file_location("site_build", ROOT / "site" / "build.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look the module up
    spec.loader.exec_module(module)
    return module


build = _load_build()


class _Collect(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: list[str] = []
        self.ids: set[str] = set()
        self.html_attrs: dict[str, str | None] = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.html_attrs = a
        if "id" in a:
            self.ids.add(a["id"])
        for key in ("href", "src"):
            if a.get(key):
                self.links.append(a[key])


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    out = tmp_path_factory.mktemp("site")
    build.build(out)
    pages = {}
    for path in out.rglob("*.html"):
        parser = _Collect()
        parser.feed(path.read_text(encoding="utf-8"))
        pages[path] = parser
    return out, pages


def test_builds_the_expected_pages(site):
    out, _ = site
    assert not (out / "CNAME").exists()  # GitHub Pages only; Cloudflare takes the domain from wrangler.jsonc
    for page in ["index.html", "en/index.html", "docs/index.html", "docs/changelog/index.html", "404.html"]:
        assert (out / page).is_file(), page
    # Every ## section of the README has its own docs page.
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    in_fence = False
    for line in readme.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        if not in_fence and line.startswith("## "):
            slug = build.github_slug(line[3:])
            assert (out / "docs" / slug / "index.html").is_file(), slug
    assert "https://quran-pm.dev/docs/ci/" in (out / "sitemap.xml").read_text()


def test_language_and_direction(site):
    out, pages = site
    assert pages[out / "index.html"].html_attrs == {"lang": "ar", "dir": "rtl"}
    assert pages[out / "en" / "index.html"].html_attrs == {"lang": "en", "dir": "ltr"}
    assert pages[out / "docs" / "install" / "index.html"].html_attrs == {"lang": "en", "dir": "ltr"}


def test_every_internal_link_resolves(site):
    out, pages = site
    broken = []
    for path, parser in pages.items():
        if path.name == "404.html":  # served at any URL, so it links from the root
            continue
        for link in parser.links:
            parts = urlsplit(link)
            if parts.scheme or link.startswith(("//", "mailto:")):
                continue
            target = (path.parent / parts.path).resolve() if parts.path else path
            if target.is_dir():
                target = target / "index.html"
            if not target.exists():
                broken.append(f"{path.relative_to(out)} -> {link}")
                continue
            if parts.fragment and target.suffix == ".html":
                ids = pages[target].ids if target in pages else set()
                if parts.fragment not in ids:
                    broken.append(f"{path.relative_to(out)} -> {link} (no #{parts.fragment})")
    assert not broken, "\n".join(broken)


def test_no_template_leftovers(site):
    out, _ = site
    for path in out.rglob("*.html"):
        text = path.read_text(encoding="utf-8")
        assert "{{root}}" not in text, path
        assert not re.search(r'href="(?:\.\./)*README\.md', text), path


@pytest.mark.parametrize(
    "heading, slug",
    [
        ("Web apps (Vite, Next.js, Create React App, and others)", "web-apps-vite-nextjs-create-react-app-and-others"),
        ("Get a pull request when assets have new versions", "get-a-pull-request-when-assets-have-new-versions"),
        ("React Native, Python and everything else", "react-native-python-and-everything-else"),
        ("Assets that need access approval", "assets-that-need-access-approval"),
    ],
)
def test_github_slug_matches_github(heading, slug):
    assert build.github_slug(heading) == slug


def test_styles_use_only_the_design_system_tokens(site):
    """site.css lays out ITQAN DS components: no colours of its own, and every token it uses exists."""
    out, _ = site
    css = (ROOT / "site" / "static" / "assets" / "site.css").read_text(encoding="utf-8")
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", css), "use a token from assets/ds/tokens.css"
    defined = set(re.findall(r"(--[\w-]+)\s*:", css))
    for name in ("tokens.css", "bundle.css"):
        defined |= set(re.findall(r"(--[\w-]+)\s*:", (out / "assets" / "ds" / name).read_text(encoding="utf-8")))
    used = set(re.findall(r"var\((--[\w-]+)", css))
    assert used <= defined, sorted(used - defined)


def test_pages_use_the_design_system_components(site):
    out, _ = site
    home = (out / "index.html").read_text(encoding="utf-8")
    for cls in ("uui-nav", "uui-hero", "uui-shead", "uui-tabs", "uui-cta", "uui-footer"):
        assert cls in home, cls
    docs = (out / "docs" / "install" / "index.html").read_text(encoding="utf-8")
    for cls in ("uui-side", "uui-crumbs"):
        assert cls in docs, cls
    assert "{{icon:" not in home

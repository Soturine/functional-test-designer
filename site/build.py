"""Build the GitHub Pages site: python site/build.py [output folder]

Standard library only. `page.html` holds both languages side by side, as [[English||Português]].
Facts written as {{name}} come from the repository itself (see `facts` in site.json), so the site
follows `main` by itself. The build fails when a fact, a translation, a file or an anchor is
missing: a broken page is never deployed.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from html.parser import HTMLParser
from pathlib import Path

SITE = Path(__file__).resolve().parent
ROOT = SITE.parent
PAIR = re.compile(r"\[\[((?:(?!\]\]).)*?)\|\|(.*?)\]\]", re.S)
PAGES = {"en": Path("index.html"), "pt": Path("pt/index.html")}


def facts(spec: dict) -> dict[str, str]:
    """Read each fact from the repository: the first match of a pattern, or how many there are."""
    out = {}
    for name, rule in spec.items():
        texts = [
            p.read_text(encoding="utf-8") for g in rule["files"] for p in sorted(ROOT.glob(g)) if p.is_file()
        ]
        found = [m for text in texts for m in re.findall(rule["find"], text, re.M)]
        if not found:
            raise SystemExit(f"fact {name}: nothing in {rule['files']} matches {rule['find']}")
        out[name] = str(len(found)) if rule.get("count") else found[0]
    return out


def fill(text: str, lang: str, values: dict[str, str]) -> str:
    text = PAIR.sub(lambda m: m[1] if lang == "en" else m[2], text)
    for name, value in values.items():
        text = text.replace("{{" + name + "}}", value)
    left = re.search(r"\{\{[\w>.-]+\}\}|\[\[.*?\|\||\|\|.*?\]\]", text)
    if left:
        raise SystemExit(f"{lang}: unresolved {left[0][:80]}")
    return text


class Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()
        self.refs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for name, value in attrs:
            if name == "id" and value:
                self.ids.add(value)
            elif name in ("href", "src", "data-src") and value:
                self.refs.append(value)


def check(out: Path) -> None:
    pages = {p: Links() for p in PAGES.values()}
    for page, links in pages.items():
        links.feed((out / page).read_text(encoding="utf-8"))
    for page, links in pages.items():
        for ref in links.refs:
            if re.match(r"[a-z]+:", ref):
                continue
            path, _, anchor = ref.partition("#")
            target = ((out / page).parent / path).resolve() if path else (out / page).resolve()
            if target.is_dir():
                target = target / "index.html"
            if not target.is_file():
                raise SystemExit(f"{page}: {ref} does not exist")
            known = next((other.ids for p, other in pages.items() if (out / p).resolve() == target), None)
            if anchor and known is not None and anchor not in known:
                raise SystemExit(f"{page}: {ref} points to no element")


def build(out: Path) -> None:
    config = json.loads((SITE / "site.json").read_text(encoding="utf-8"))
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(SITE / "assets", out / "assets")
    for source, target in config["copy"].items():
        (out / target).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / source, out / target)
    values = {**config["values"], **facts(config["facts"])}
    page = (SITE / "layout.html").read_text(encoding="utf-8")
    page = page.replace("{{>page}}", (SITE / "page.html").read_text(encoding="utf-8"))
    demo = (SITE / "demo.js").read_text(encoding="utf-8")
    for lang, path in PAGES.items():
        deep = path.parent != Path(".")
        local = {**values, "root": "../" if deep else "", "here": values["url"] + ("pt/" if deep else "")}
        (out / path).parent.mkdir(parents=True, exist_ok=True)
        for name, text in ((path.name, page), ("demo.js", demo)):
            (out / path.parent / name).write_text(fill(text, lang, local), encoding="utf-8", newline="\n")
    urls = "".join(f"<url><loc>{values['url']}{'pt/' if lang == 'pt' else ''}</loc></url>" for lang in PAGES)
    (out / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n',
        encoding="utf-8",
    )
    (out / ".nojekyll").write_text("", encoding="utf-8")
    check(out)
    print(f"site written to {out}")


if __name__ == "__main__":
    build(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else SITE / "_out")

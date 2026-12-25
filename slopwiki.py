#!/usr/bin/env python3
"""Build a flat, offline wiki from UTF-8 text files."""

import argparse
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
import re
import sys
from unicodedata import normalize
from wiki_io import check_html, publish, read
from wiki_theme import NAME, labels, load_theme, menu, navigation

ROOT = Path(__file__).resolve().parent
THEME = ROOT / "theme"
INLINE = re.compile(
    r"`([^`]+)`|\*\*([^*]+)\*\*|\[\[([^\[\]]*)\]\]|\[\[|"
    r"\[([^\[\]]+)\]\((https?://)"
)
TABLE_TOKEN = re.compile(INLINE.pattern + r"|\|")


@dataclass
class Page:
    path: Path
    title: str
    blocks: list = field(default_factory=list)
    sections: dict = field(default_factory=dict)
    backlinks: set = field(default_factory=set)
    toc: bool | None = None

    @property
    def name(self):
        return self.path.stem


def parse(path):
    """Collect headings before resolving any links, including forward references."""
    lines = read(path).splitlines()
    if not lines or not lines[0].startswith("# ") or not lines[0][2:].strip():
        raise ValueError(f"{path}:1: oczekiwano tytułu: # Tytuł")
    page = Page(path, lines[0][2:].strip())
    rows = iter(enumerate(lines[1:], 2))
    for number, line in rows:
        if line.startswith("```"):
            code = []
            for _, text in rows:
                if text.rstrip() == "```":
                    break
                code.append(text)
            else:
                raise ValueError(f"{path}:{number}: niezamknięty blok kodu")
            page.blocks.append(("console" if line.strip() == "```console" else "pre", code))
            continue
        line = line.strip()
        if not line:
            continue
        if line in ("__TOC__", "__NOTOC__"):
            page.toc = line == "__TOC__"
            continue
        heading = re.fullmatch(r"(##|###) +(.+)", line)
        if heading:
            level, title = heading.groups()
            stem = re.sub(r"[^\w]+", "-", normalize("NFC", title.lower())).strip("-") or "sekcja"
            anchor = stem
            n = 1
            while anchor in page.sections:
                n += 1
                anchor = f"{stem}-{n}"
            page.sections[anchor] = title
            page.blocks.append((f"h{len(level)}", anchor))
            continue
        if line.startswith("- "):
            tag, text = "ul", line[2:]
        elif re.match(r"\d+\. ", line):
            tag, text = "ol", line.split(" ", 1)[1]
        elif line.startswith("> "):
            tag, text = "blockquote", line[2:]
        elif line.startswith("|") and line.endswith("|") and len(line) > 1:
            tag, text = "table", line[1:-1]
        else:
            tag, text = "p", line
        if not page.blocks or page.blocks[-1][0] != tag or not lines[number - 2].strip():
            page.blocks.append((tag, []))
        page.blocks[-1][1].append((number, text))
    return page


def link(name, label, fragment=""):
    return f'<a href="{escape(name + ".html" + fragment)}">{escape(label)}</a>'


def tokens(text, page, number, pattern=INLINE):
    pos = 0
    while match := pattern.search(text, pos):
        pos = match.end()
        url = match.groups()[-1]
        if url:
            depth = 1
            while pos < len(text) and not text[pos].isspace():
                depth += (text[pos] == "(") - (text[pos] == ")")
                pos += 1
                if not depth:
                    break
            if depth or pos <= match.end() + 1:
                raise ValueError(f"{page.path}:{number}: błędny URL")
            url = text[match.start(5):pos - 1]
        yield match, pos, url


def inline(text, page, pages, number):
    result = []
    end = 0
    for match, pos, url in tokens(text, page, number):
        if match[0] == "[[":
            raise ValueError(f"{page.path}:{number}: niezamknięty odsyłacz")
        result.append(escape(text[end:match.start()]))
        end = pos
        code, strong, ref, label, _ = match.groups()
        if code:
            result.append(f"<code>{escape(code)}</code>")
        elif strong:
            result.append(f"<strong>{escape(strong)}</strong>")
        elif url:
            result.append(f'<a href="{escape(url)}">{escape(label)}</a>')
        else:
            target, _, label = ref.partition("|")
            name, marker, anchor = target.strip().partition("#")
            anchor = normalize("NFC", anchor)
            if not name and marker:
                name = page.name
            dest = pages.get(name)
            if not dest or (marker and anchor not in dest.sections):
                raise ValueError(f"{page.path}:{number}: nieznany odsyłacz [[{ref}]]")
            if dest is not page:
                dest.backlinks.add(page.name)
            title = dest.sections[anchor] if marker else dest.title
            result.append(link(name, label.strip() or title, marker + anchor))
    result.append(escape(text[end:]))
    return "".join(result)


def table_rows(data, page, pages):
    """Split only at bars outside links, code and other inline markup."""
    width = None
    for i, (number, line) in enumerate(data):
        cells = []
        start = 0
        for token, _, _ in tokens(line, page, number, TABLE_TOKEN):
            if token[0] == "|":
                cells.append(line[start:token.start()].strip())
                start = token.end()
        cells.append(line[start:].strip())
        if i == 0:
            width = len(cells)
        if len(cells) != width:
            raise ValueError(f"{page.path}:{number}: oczekiwano {width} kolumn")
        if i == 1 and all(re.fullmatch(r"-+", c) for c in cells):
            continue
        tag = "td" if i else "th"
        row = "".join(f"<{tag}>{inline(c, page, pages, number)}</{tag}>" for c in cells)
        yield f"<tr>{row}</tr>"


def contents(page, label):
    if not page.sections or page.toc is False or (page.toc is None and len(page.sections) < 3):
        return ""
    groups = []
    for tag, key in page.blocks:
        if tag in ("h2", "h3"):
            item = f'<a href="#{key}">{escape(page.sections[key])}</a>'
            if tag == "h2" or not groups:
                groups.append((item, []))
            else:
                groups[-1][1].append(item)

    def listing(items):
        return "<ol>" + "".join(f"<li>{item}</li>" for item in items) + "</ol>"

    rows = listing(item + (listing(sub) if sub else "") for item, sub in groups)
    return f'<details class="toc" open><summary>{escape(label)}</summary>{rows}</details>'


def render(page, pages, ui):
    html = []
    toc = contents(page, ui["contents"])
    for tag, data in page.blocks:
        if tag in ("h2", "h3"):
            if toc:
                html.append(toc)
                toc = ""
            title = escape(page.sections[data])
            html.append(f'<{tag} id="{data}"><a href="#{data}">{title}</a></{tag}>')
        elif tag == "pre":
            code = "\n".join(escape(line) for line in data)
            html.append(f"<pre><code>{code}</code></pre>")
        elif tag == "console":
            code = "\n".join(f"<span>{escape(line)}</span>" for line in data)
            html.append(f'<pre class="console"><code>{code}</code></pre>')
        elif tag == "table":
            rows = "".join(table_rows(data, page, pages))
            html.append(f'<div class="table"><table>{rows}</table></div>')
        else:
            items = [inline(line, page, pages, n) for n, line in data]
            if tag in ("ul", "ol"):
                items = [f"<li>{item}</li>" for item in items]
            html.append(f"<{tag}>" + " ".join(items) + f"</{tag}>")
    return "\n".join(html)


def build(source, theme=THEME, *, lang="pl"):
    ui = labels(source, lang)
    pages = {}
    for path in sorted(source.glob("*.md")):
        if path.is_symlink() or not path.is_file() or not NAME.fullmatch(path.stem) or path.stem == "indeks":
            raise ValueError(f"{path}: niedozwolona nazwa lub typ pliku")
        pages[path.stem] = parse(path)
    if "index" not in pages:
        raise ValueError(f"{source}: brak index.md")
    order = sorted(pages, key=lambda name: pages[name].title.casefold())
    pages["indeks"] = Page(Path("indeks.md"), ui["all"])
    groups = menu(source, pages, order, ui)
    bodies = {key: render(pages[key], pages, ui) for key in order}
    bodies["indeks"] = '<ul class="index">' + "".join(
        f"<li>{link(name, pages[name].title)}</li>" for name in order
    ) + "</ul>"
    files = {}
    template, fields, icons = load_theme(theme, files, ui)
    strings = {key: escape(value) for key, value in ui.items()}
    for name, body in bodies.items():
        page = pages[name]
        related = ""
        if page.backlinks:
            refs = [link(k, pages[k].title) for k in sorted(page.backlinks, key=lambda k: (pages[k].title.casefold(), k))]
            related = f'<aside><b>{strings["backlinks"]}</b> ' + " · ".join(refs) + "</aside>"
        html = template.substitute(
            site=escape(pages["index"].title),
            title=escape(page.title),
            nav=navigation(groups, name, icons) if "nav" in fields else "", body=body, related=related,
            kind="home" if name == "index" else "article",
            **strings,
        )
        files[name + ".html"] = html.encode("utf-8")
    check_html(files)
    return files


def main():
    parser = argparse.ArgumentParser(description="Generuj statyczną wiki z plików UTF-8.")
    parser.add_argument("source", type=Path, nargs="?", default=Path("pages"),
                        help="katalog z plikami .md (domyślnie pages/)")
    parser.add_argument("-o", "--output", type=Path, default=Path("build/site"),
                        help="katalog wynikowy (domyślnie build/site/)")
    parser.add_argument("--theme", type=Path, default=Path("theme") if Path("theme").is_dir() else THEME,
                        help="motyw (domyślnie lokalny theme/ lub motyw generatora)")
    parser.add_argument("--check", action="store_true", help="sprawdź wiki bez zapisywania plików")
    parser.add_argument("--lang", default="pl", help="język witryny (pl, en lub własny kod)")
    args = parser.parse_args()
    try:
        files = build(args.source, args.theme, lang=args.lang)
        if not args.check:
            if args.output.resolve() == args.source.resolve():
                raise ValueError("źródła i wynik wymagają osobnych katalogów")
            publish(files, args.output)
    except (ValueError, OSError, KeyError) as exc:
        sys.exit(f"slopwiki: {exc}")
    print("OK" if args.check else args.output / "index.html")


if __name__ == "__main__":
    main()

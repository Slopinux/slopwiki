#!/usr/bin/env python3
"""Build a flat, offline wiki from UTF-8 text files."""

import argparse
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
import re
from string import Template
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
THEME = ROOT / "theme"
NAME = re.compile(r"[a-z0-9][a-z0-9_-]*")
INLINE = re.compile(
    r"`([^`]+)`|\*\*([^*]+)\*\*|\[\[([^\[\]]*)\]\]|\[\[|"
    r"\[([^\[\]]+)\]\((https?://[^\s()]+)\)"
)
TABLE_TOKEN = re.compile(INLINE.pattern + r"|\|")


@dataclass
class Page:
    path: Path
    title: str
    blocks: list = field(default_factory=list)
    sections: dict = field(default_factory=dict)
    backlinks: set = field(default_factory=set)

    @property
    def name(self):
        return self.path.stem


def parse(path):
    """Collect headings before resolving any links, including forward references."""
    lines = path.read_text(encoding="utf-8").splitlines()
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
        heading = re.fullmatch(r"(##|###) +(.+)", line)
        if heading:
            level, title = heading.groups()
            stem = re.sub(r"[^\w]+", "-", title.lower()).strip("-") or "sekcja"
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


def inline(text, page, pages, number):
    result = []
    end = 0
    for match in INLINE.finditer(text):
        if match[0] == "[[":
            raise ValueError(f"{page.path}:{number}: niezamknięty odsyłacz")
        result.append(escape(text[end:match.start()]))
        end = match.end()
        code, strong, ref, label, url = match.groups()
        if code:
            result.append(f"<code>{escape(code)}</code>")
        elif strong:
            result.append(f"<strong>{escape(strong)}</strong>")
        elif url:
            result.append(f'<a href="{escape(url)}">{escape(label)}</a>')
        else:
            target, _, label = ref.partition("|")
            name, marker, anchor = target.strip().partition("#")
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
        for token in TABLE_TOKEN.finditer(line):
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


def render(page, pages):
    html = []
    for tag, data in page.blocks:
        if tag in ("h2", "h3"):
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


def menu(source, pages, order):
    path = source / "menu.txt"
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"{path}: wymagany zwykły plik")
    groups = [("Strony", [])]
    seen = set()
    if path.exists():
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            line = line.strip()
            if line.startswith("# "):
                groups.append((line[2:], []))
            elif line:
                name, _, title = line.partition(" ")
                if name not in pages or name in seen:
                    raise ValueError(f"{path}:{n}: nieznana lub powtórzona strona: {name}")
                groups[-1][1].append((name, title.strip() or pages[name].title))
                seen.add(name)
    rest = [(name, pages[name].title) for name in order if name not in seen]
    groups.append(("Pozostałe" if seen else "Strony", rest))
    return [(title, items) for title, items in groups if items]


def navigation(groups, current, icons):
    result = []
    for group, items in groups:
        result.append(f"<h2>{escape(group)}</h2>")
        for name, title in items:
            active = ' aria-current="page"' if current == name else ""
            icon = icons.get(name, icons["default"])
            result.append(f'<a href="{name}.html"{active}><svg aria-hidden="true" '
                          f'viewBox="0 0 24 24"><path d="{icon}"/></svg>{escape(title)}</a>')
    return "\n".join(result)


def build(source, theme=THEME):
    pages = {}
    for path in sorted(source.glob("*.md")):
        if path.is_symlink() or not path.is_file() or not NAME.fullmatch(path.stem) or path.stem == "indeks":
            raise ValueError(f"{path}: niedozwolona nazwa lub typ pliku")
        pages[path.stem] = parse(path)
    if "index" not in pages:
        raise ValueError(f"{source}: brak index.md")
    order = sorted(pages, key=lambda name: pages[name].title.casefold())
    groups = menu(source, pages, order)
    bodies = {key: render(page, pages) for key, page in pages.items()}
    bodies["indeks"] = '<ul class="index">' + "".join(
        f"<li>{link(name, pages[name].title)}</li>" for name in order
    ) + "</ul>"
    template = Template((theme / "page.html").read_text(encoding="utf-8"))
    icons = dict(line.split(" ", 1) for line in (theme / "icons.txt").read_text(encoding="utf-8").splitlines())
    if "default" not in icons:
        raise ValueError(f"{theme}/icons.txt: brak ikony default")
    files = {"style.css": (theme / "style.css").read_bytes()}
    for path in sorted(theme.glob("*.svg")):
        if path.is_symlink() or not path.is_file() or not NAME.fullmatch(path.stem):
            raise ValueError(f"{path}: niedozwolona nazwa lub typ pliku")
        files[path.name] = path.read_bytes()
    for name, body in bodies.items():
        page = pages.get(name)
        related = ""
        if page and page.backlinks:
            refs = [link(k, pages[k].title) for k in order if k in page.backlinks]
            related = '<aside><b>Linkują tutaj</b> ' + " · ".join(refs) + "</aside>"
        html = template.substitute(
            site=escape(pages["index"].title),
            title=escape(page.title) if page else "Indeks stron",
            nav=navigation(groups, name, icons), body=body, related=related,
            kind="home" if name == "index" else "article",
        )
        files[name + ".html"] = html.encode("utf-8")
    return files


def publish(files, output):
    """Only replace files listed in this directory's previous build."""
    if output.is_symlink():
        raise ValueError(f"{output}: katalog wyjściowy jest dowiązaniem")
    output.mkdir(parents=True, exist_ok=True)
    manifest = output / ".slopwiki"
    if manifest.is_symlink() or (manifest.exists() and not manifest.is_file()):
        raise ValueError(f"{manifest}: wymagany zwykły plik")
    old = set(manifest.read_text(encoding="utf-8").splitlines()) if manifest.exists() else set()
    for name in old:
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*\.(html|css|svg)", name):
            raise ValueError(f"{manifest}: nieprawidłowa nazwa pliku")
    for name in files.keys() | old:
        path = output / name
        if path.is_symlink() or (path.exists() and (name not in old or not path.is_file())):
            raise ValueError(f"{path}: odmowa nadpisania pliku")
    with TemporaryDirectory(dir=output) as temp:
        stage = Path(temp)
        for name, content in files.items():
            (stage / name).write_bytes(content)
        (stage / manifest.name).write_text("".join(f"{n}\n" for n in sorted(files)), encoding="utf-8")
        for name in files:
            (stage / name).replace(output / name)
        for name in old - files.keys():
            (output / name).unlink(missing_ok=True)
        (stage / manifest.name).replace(manifest)


def main():
    parser = argparse.ArgumentParser(description="Generuj statyczną wiki z plików UTF-8.")
    parser.add_argument("source", type=Path, nargs="?", default=Path("pages"),
                        help="katalog z plikami .md (domyślnie pages/)")
    parser.add_argument("-o", "--output", type=Path, default=Path("build/site"),
                        help="katalog wynikowy (domyślnie build/site/)")
    parser.add_argument("--theme", type=Path, default=Path("theme") if Path("theme").is_dir() else THEME,
                        help="motyw (domyślnie lokalny theme/ lub motyw generatora)")
    parser.add_argument("--check", action="store_true", help="sprawdź wiki bez zapisywania plików")
    args = parser.parse_args()
    try:
        files = build(args.source, args.theme)
        if not args.check:
            if args.output.resolve() == args.source.resolve():
                raise ValueError("źródła i wynik wymagają osobnych katalogów")
            publish(files, args.output)
    except (ValueError, OSError, KeyError) as exc:
        sys.exit(f"slopwiki: {exc}")
    print("OK" if args.check else args.output / "index.html")


if __name__ == "__main__":
    main()

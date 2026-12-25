"""The line-oriented article format. Resolve references only after parsing all pages."""

from dataclasses import dataclass, field
from html import escape
from pathlib import Path
import re
from unicodedata import normalize
from wiki_io import read, regular

INLINE = re.compile(
    r"`(?P<code>[^`]+)`|\*\*(?P<strong>[^*]+)\*\*|"
    r"(?<!\*)\*(?P<em>[^\s*](?:[^*]*[^\s*])?)\*(?!\*)|"
    r"\[\[(?P<ref>[^\[\]]*)\]\]|\[\[|"
    r"!\[(?P<alt>[^\[\]]*)\]\((?P<image>[^)]*)\)|!\[|"
    r"\[(?P<label>[^\[\]]+)\]\((?P<url>https?://)|"
    r"\[\^(?P<note>[\w-]+)\]"
)
TABLE_TOKEN = re.compile(INLINE.pattern + r"|\|")


@dataclass
class Page:
    path: Path
    title: str
    blocks: list = field(default_factory=list)
    sections: dict = field(default_factory=dict)
    backlinks: set = field(default_factory=set)
    outgoing: set = field(default_factory=set)
    aliases: list = field(default_factory=list)
    categories: list = field(default_factory=list)
    definitions: dict = field(default_factory=dict)
    citations: dict = field(default_factory=dict)
    redirect: str = ""
    toc: bool | None = None

    @property
    def name(self):
        return self.path.stem


def slug(title):
    return re.sub(r"[^\w]+", "-", normalize("NFC", title.lower())).strip("-") or "sekcja"


def expand(path, lines):
    """Include plain Markdown fragments once; diagnostics point at the call site."""
    fenced = False
    for n, line in enumerate(lines, 2):
        if fenced:
            fenced = line.rstrip() != "```"
        elif line.startswith("```"):
            fenced = True
        elif match := re.fullmatch(r"\{\{([a-z0-9][a-z0-9_-]*)\}\}", line.strip()):
            folder = path.parent / "templates"
            if folder.is_symlink():
                raise ValueError(f"{folder}: niedozwolone dowiązanie")
            template = folder / (match[1] + ".md")
            yield n, ""
            for i, text in enumerate(read(template).splitlines(), 1):
                if not fenced and text.strip().startswith("{{"):
                    raise ValueError(f"{template}:{i}: zagnieżdżony szablon")
                if fenced:
                    fenced = text.rstrip() != "```"
                elif text.startswith("```"):
                    fenced = True
                yield n, text
            if fenced:
                raise ValueError(f"{template}: niezamknięty blok kodu")
            yield n, ""
            continue
        elif line.strip().startswith("{{"):
            raise ValueError(f"{path}:{n}: błędna nazwa szablonu")
        yield n, line


def parse(path):
    """Collect headings before resolving any links, including forward references."""
    lines = read(path).splitlines()
    if lines and (redirect := re.fullmatch(r"#REDIRECT +\[\[([^|\[\]]+)\]\]", lines[0].strip())):
        if path.stem == "index" or any(line.strip() for line in lines[1:]):
            raise ValueError(f"{path}:1: niedozwolone przekierowanie")
        return Page(path, path.stem, redirect=redirect[1])
    if not lines or not lines[0].startswith("# ") or not lines[0][2:].strip():
        raise ValueError(f"{path}:1: oczekiwano tytułu: # Tytuł")
    page = Page(path, lines[0][2:].strip())
    rows = expand(path, lines[1:])
    separate = True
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
        indent = len(line) - len(line.lstrip(" "))
        line = line.strip()
        if not line:
            separate = True
            continue
        if line.startswith(":::infobox "):
            entries = []
            for n, row in rows:
                row = row.strip()
                if row == ":::" and entries:
                    break
                if not row.startswith("|") or not row.endswith("|") or len(row) < 3:
                    raise ValueError(f"{path}:{n}: oczekiwano | pole | wartość |")
                entries.append((n, row[1:-1]))
            else:
                raise ValueError(f"{path}:{number}: niezamknięty infoboks")
            page.blocks.append(("info", (line.split(maxsplit=1)[1], entries)))
            continue
        if definition := re.fullmatch(r"\[\^([\w-]+)\]:\s*(.+)", line):
            if definition[1] in page.definitions:
                raise ValueError(f"{path}:{number}: powtórzony przypis")
            page.definitions[definition[1]] = number, definition[2]
            continue
        if line in ("__TOC__", "__NOTOC__"):
            page.toc = line == "__TOC__"
            continue
        meta = re.fullmatch(r"\[\[(Category|Alias):([^\[\]#|]+)\]\]", line)
        if meta:
            value = normalize("NFC", meta[2].strip())
            if not value:
                raise ValueError(f"{path}:{number}: pusta nazwa")
            entries = page.categories if meta[1] == "Category" else page.aliases
            if value not in entries:
                entries.append(value)
            continue
        heading = re.fullmatch(r"(##|###) +(.+)", line)
        if heading:
            level, title = heading.groups()
            stem = slug(title)
            anchor = stem
            n = 1
            while anchor in page.sections:
                n += 1
                anchor = f"{stem}-{n}"
            page.sections[anchor] = title
            page.blocks.append((f"h{len(level)}", anchor))
            continue
        if item := re.match(r"(-|\d+\.) +(.+)", line):
            if indent % 2 or indent > 32:
                raise ValueError(f"{path}:{number}: błędne wcięcie listy")
            tag, text = "list", (indent // 2, "ul" if item[1] == "-" else "ol", item[2])
        elif line.startswith("> "):
            tag, text = "blockquote", line[2:]
        elif line.startswith("|") and line.endswith("|") and len(line) > 1:
            tag, text = "table", line[1:-1]
        else:
            tag, text = "p", line
        if separate or not page.blocks or page.blocks[-1][0] != tag:
            page.blocks.append((tag, []))
        page.blocks[-1][1].append((number, text))
        separate = False
    return page


def link(name, label, fragment=""):
    return f'<a href="{escape(name + ".html" + fragment)}">{escape(label)}</a>'


def tokens(text, page, number, pattern=INLINE):
    pos = 0
    while match := pattern.search(text, pos):
        pos = match.end()
        url = match["url"]
        if url:
            depth = 1
            while pos < len(text) and not text[pos].isspace():
                depth += (text[pos] == "(") - (text[pos] == ")")
                pos += 1
                if not depth:
                    break
            if depth or pos <= match.end() + 1:
                raise ValueError(f"{page.path}:{number}: błędny URL")
            url = text[match.start("url"):pos - 1]
        yield match, pos, url


def image(src, alt, page, site, number):
    if not re.fullmatch(r"images/[a-z0-9][a-z0-9_-]*\.(png|jpe?g|webp)", src):
        raise ValueError(f"{page.path}:{number}: błędna ścieżka obrazu: {src}")
    path = page.path.parent / src
    if path.parent.is_symlink():
        raise ValueError(f"{path.parent}: niedozwolone dowiązanie")
    if path.name not in site.images:
        data = regular(path).read_bytes()
        if path.suffix == ".png":
            valid = data.startswith(b"\x89PNG\r\n\x1a\n")
        elif path.suffix == ".webp":
            valid = data.startswith(b"RIFF") and data[8:12] == b"WEBP"
        else:
            valid = data.startswith(b"\xff\xd8\xff")
        if not valid:
            raise ValueError(f"{path}: błędny nagłówek obrazu")
        site.images[path.name] = data
    return f'<img src="{path.name}" alt="{escape(alt)}" loading="lazy">'


def inline(text, page, pages, number, *, in_note=False):
    result = []
    end = 0
    for match, pos, url in tokens(text, page, number):
        if match[0] == "[[":
            raise ValueError(f"{page.path}:{number}: niezamknięty odsyłacz")
        result.append(escape(text[end:match.start()]))
        end = pos
        tag = match.lastgroup
        if tag in ("code", "strong", "em"):
            result.append(f"<{tag}>{escape(match[tag])}</{tag}>")
        elif match[0] == "![":
            raise ValueError(f"{page.path}:{number}: błędny obraz")
        elif tag == "image":
            result.append(image(match["image"], match["alt"], page, pages, number))
        elif tag == "note":
            note = match["note"]
            if in_note or note not in page.definitions:
                raise ValueError(f"{page.path}:{number}: błędny przypis: {note}")
            num, count = page.citations.get(note, (len(page.citations) + 1, 0))
            page.citations[note] = num, count + 1
            result.append(f'<sup id="ref:{num}:{count + 1}"><a href="#note:{num}">[{num}]</a></sup>')
        elif url:
            result.append(f'<a href="{escape(url)}">{escape(match["label"])}</a>')
        else:
            target, _, label = match["ref"].partition("|")
            dest, anchor = pages.resolve(target, page, number)
            if dest is not page:
                dest.backlinks.add(page.name)
                page.outgoing.add(dest.name)
            title = dest.sections[anchor] if anchor else dest.title
            result.append(link(dest.name, label.strip() or title, "#" + anchor if anchor else ""))
    result.append(escape(text[end:]))
    return "".join(result)


def table_rows(data, page, pages, *, info=False):
    """Split only at bars outside links, code and other inline markup."""
    width = 2 if info else None
    for i, (number, line) in enumerate(data):
        cells = []
        start = 0
        for token, _, _ in tokens(line, page, number, TABLE_TOKEN):
            if token[0] == "|":
                cells.append(line[start:token.start()].strip())
                start = token.end()
        cells.append(line[start:].strip())
        if width is None:
            width = len(cells)
        if len(cells) != width:
            raise ValueError(f"{page.path}:{number}: oczekiwano {width} kolumn")
        if not info and i == 1 and all(re.fullmatch(r"-+", c) for c in cells):
            continue
        row = ""
        for column, cell in enumerate(cells):
            tag = "th" if (column if info else i) == 0 else "td"
            row += f"<{tag}>{inline(cell, page, pages, number)}</{tag}>"
        yield f"<tr>{row}</tr>"


def lists(data, page, site):
    parts = []
    stack = []
    for n, (depth, tag, text) in data:
        if depth > len(stack):
            raise ValueError(f"{page.path}:{n}: brak nadrzędnego elementu listy")
        while len(stack) > depth + 1:
            parts.append(f"</li></{stack.pop()}>")
        if len(stack) > depth and stack[-1] != tag:
            parts.append(f"</li></{stack.pop()}>")
        if len(stack) == depth:
            parts.append(f"<{tag}>")
            stack.append(tag)
        else:
            parts.append("</li> ")
        parts.append("<li>" + inline(text, page, site, n))
    return "".join(parts + [f"</li></{tag}>" for tag in reversed(stack)])


def references(page, site, label):
    for name, (n, _) in page.definitions.items():
        if name not in page.citations:
            raise ValueError(f"{page.path}:{n}: nieużywany przypis: {name}")
    rows = []
    for name, (num, count) in page.citations.items():
        n, text = page.definitions[name]
        body = inline(text, page, site, n, in_note=True)
        links = " ".join(f'<a href="#ref:{num}:{i}">↑{i}</a>' for i in range(1, count + 1))
        rows.append(f'<li id="note:{num}">{body} {links}</li>')
    return f'<section><h2>{escape(label)}</h2><ol>{"".join(rows)}</ol></section>'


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
        elif tag == "info":
            title, entries = data
            rows = "".join(table_rows(entries, page, pages, info=True))
            html.append(f'<table class="infobox"><caption>{escape(title)}</caption>{rows}</table>')
        elif tag == "list":
            html.append(lists(data, page, pages))
        else:
            items = [inline(line, page, pages, n) for n, line in data]
            html.append(f"<{tag}>" + " ".join(items) + f"</{tag}>")
    if page.definitions:
        html.append(references(page, pages, ui["references"]))
    return "\n".join(html)

"""The line-oriented article format. Resolve references only after parsing all pages."""

from dataclasses import dataclass, field
from html import escape
from pathlib import Path
import re
from unicodedata import normalize
from wiki_io import read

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
    outgoing: set = field(default_factory=set)
    aliases: list = field(default_factory=list)
    categories: list = field(default_factory=list)
    redirect: str = ""
    toc: bool | None = None

    @property
    def name(self):
        return self.path.stem


def slug(title):
    return re.sub(r"[^\w]+", "-", normalize("NFC", title.lower())).strip("-") or "sekcja"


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
            dest, anchor = pages.resolve(target, page, number)
            if dest is not page:
                dest.backlinks.add(page.name)
                page.outgoing.add(dest.name)
            title = dest.sections[anchor] if anchor else dest.title
            result.append(link(dest.name, label.strip() or title, "#" + anchor if anchor else ""))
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

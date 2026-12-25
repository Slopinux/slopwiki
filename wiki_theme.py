"""Site labels and trusted theme files."""

from html import escape
import re
from string import Template

from wiki_io import read, regular


NAME = re.compile(r"[a-z0-9][a-z0-9_-]*")
LABELS = {
    "pages": ("Strony", "Pages"),
    "rest": ("Pozostałe", "Other pages"),
    "all": ("Indeks stron", "All pages"),
    "backlinks": ("Linkują tutaj", "What links here"),
    "skip": ("Przejdź do treści", "Skip to content"),
    "top": ("Na górę", "Back to top"),
    "contents": ("Spis treści", "Contents"),
    "categories": ("Kategorie", "Categories"),
    "search": ("Szukaj w tytułach i aliasach", "Search titles and aliases"),
    "fulltext": ("Szukaj w artykułach", "Search articles"),
    "references": ("Przypisy", "References"),
    "history": ("Historia zmian", "Revision history"),
}


def labels(source, lang):
    if not re.fullmatch(r"[a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8})*", lang):
        raise ValueError(f"--lang: {lang}")
    index = 0 if lang.lower().split("-")[0] == "pl" else 1
    result = {k: values[index] for k, values in LABELS.items()}
    path = source / "labels.txt"
    seen = set()
    for n, line in enumerate(read(path, optional=True).splitlines(), 1):
        if not line.strip():
            continue
        key, _, value = line.partition("=")
        if key not in LABELS or not value.strip() or key in seen:
            raise ValueError(f"{path}:{n}: nieprawidłowa etykieta: {key}")
        result[key] = value.strip()
        seen.add(key)
    return dict(result, lang=lang)


def menu(source, pages, order, ui):
    path = source / "menu.txt"
    groups = [(ui["pages"], [])]
    seen = set()
    compact = len(order) > 30
    for n, line in enumerate(read(path, optional=True).splitlines(), 1):
        line = line.strip()
        if n == 1 and line in ("@only", "@all"):
            compact = line == "@only"
        elif line.startswith("# "):
            groups.append((line[2:], []))
        elif line:
            name, _, title = line.partition(" ")
            if name not in pages or name in seen:
                raise ValueError(f"{path}:{n}: nieznana lub powtórzona strona: {name}")
            groups[-1][1].append((name, title.strip() or pages[name].title))
            seen.add(name)
    remaining = order
    if compact:
        remaining = [] if seen else ["index", "indeks"]
    rest = [(name, pages[name].title) for name in remaining if name not in seen]
    groups.append((ui["rest"] if seen else ui["pages"], rest))
    return [(title, items) for title, items in groups if items]


def navigation(groups, current, icons):
    result = []
    for group, items in groups:
        result.append(f"<h2>{escape(group)}</h2>")
        for name, title in items:
            active = ' aria-current="page"' if current == name else ""
            icon = icons.get(name, icons.get("default"))
            svg = (f'<svg aria-hidden="true" viewBox="0 0 24 24">'
                   f'<path d="{escape(icon)}"/></svg>') if icon else ""
            result.append(f'<a href="{name}.html"{active}>{svg}{escape(title)}</a>')
    return "\n".join(result)


def load_theme(theme, files, ui):
    path = theme / "page.html"
    template = Template(read(path))
    fields = set()
    for match in template.pattern.finditer(template.template):
        key = match["named"] or match["braced"]
        if match["escaped"]:
            continue
        if key not in ui and key not in {"site", "title", "nav", "body", "related", "kind"}:
            line = template.template.count("\n", 0, match.start()) + 1
            raise ValueError(f"{path}:{line}: nieznane pole: {match[0]}")
        fields.add(key)
    icons = {}
    if "nav" in fields:
        path = theme / "icons.txt"
        for n, line in enumerate(read(path, optional=True).splitlines(), 1):
            if not line.strip():
                continue
            pair = line.split(maxsplit=1)
            if len(pair) != 2 or pair[0] in icons or not NAME.fullmatch(pair[0]):
                raise ValueError(f"{path}:{n}: wymagane unikalne ID i ścieżka SVG")
            icons[pair[0]] = pair[1]
    files["style.css"] = regular(theme / "style.css").read_bytes()
    for path in sorted(theme.glob("*.svg")):
        if not NAME.fullmatch(path.stem):
            raise ValueError(f"{path}: niedozwolona nazwa pliku")
        files[path.name] = regular(path).read_bytes()
    return template, fields, icons

"""Canonical targets, generated category pages and the offline index."""

from collections import defaultdict
from hashlib import sha256
from html import escape, unescape
import os
from pathlib import Path
import re
import subprocess
from unicodedata import normalize

from wiki_io import read
from wiki_markup import Page, link, parse, render, slug
from wiki_theme import NAME


def key(text):
    return normalize("NFC", text.strip().casefold())


def add_history(source, site, bodies):
    """Read the local log once. Only export dates, short IDs and subjects."""
    result = subprocess.run(
        ["git", "-C", source, "--no-pager", "log", "--no-show-signature", "--no-notes",
         "--no-renames", "--relative", "--format=@%H %cs %s", "--name-only", "--", "*.md"],
        text=True, encoding="utf-8", errors="replace", capture_output=True,
        env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0"),
    )
    if result.returncode:
        raise ValueError(f"{source}: git log: {result.stderr.strip()}")
    changes = {name + ".md": [] for name in site.order}
    row = None
    for line in result.stdout.split("\n"):
        if match := re.fullmatch(r"@([a-f0-9]+) (\d{4}-\d\d-\d\d) (.*)", line):
            row = f"<li>{match[2]} · <code>{match[1][:10]}</code> {escape(match[3])}</li>"
        elif row and line in changes and len(changes[line]) < 10:
            changes[line].append(row)
    title = escape(site.ui["history"])
    for path, items in changes.items():
        if items:
            bodies[path[:-3]] += (f'<details class="history"><summary>{title}</summary>'
                                  f'<ol>{"".join(items)}</ol></details>')


class Site:
    def __init__(self, source, ui):
        self.ui = ui
        self.pages = {}
        self.images = {}
        self.names = defaultdict(set)
        self.redirects = {}
        self.categories = {}
        self.members = defaultdict(list)
        for path in sorted(source.glob("*.md")):
            if not NAME.fullmatch(path.stem) or path.stem == "indeks":
                raise ValueError(f"{path}: niedozwolona nazwa pliku")
            self.pages[path.stem] = parse(path)
        if "index" not in self.pages:
            raise ValueError(f"{source}: brak index.md")
        self.order = sorted((n for n, p in self.pages.items() if not p.redirect), key=self.sort_key)
        self.special("indeks", ui["all"])
        for name in self.order:
            page = self.pages[name]
            for label in [page.title, *page.aliases]:
                self.names[key(label)].add(name)
            for label in page.categories:
                cat = key(label)
                if cat not in self.categories:
                    suffix = slug(cat)
                    if not NAME.fullmatch(suffix) or len(suffix) > 100:
                        suffix = sha256(cat.encode()).hexdigest()[:16]
                    identifier = "category-" + suffix
                    self.special(identifier, label)
                    self.categories[cat] = identifier
                members = self.members[self.categories[cat]]
                if not members or members[-1] != name:
                    members.append(name)
        if self.categories:
            self.special("categories", ui["categories"])
        for name, page in self.pages.items():
            if page.redirect:
                self.resolve(name, page, 1)

    def special(self, name, title):
        if name in self.pages:
            raise ValueError(f"{name}.md: kolizja z generowaną stroną: {title}")
        self.pages[name] = Page(Path(name + ".md"), title)

    def sort_key(self, name):
        return key(self.pages[name].title), name

    def report(self):
        pages = [self.pages[name] for name in self.order]
        print(f"Artykuły: {len(pages)}, sekcje: {sum(len(p.sections) for p in pages)}, "
              f"kategorie: {len(self.categories)}, przekierowania: {len(self.redirects)}, "
              f"obrazy: {len(self.images)}, połączenia: {sum(len(p.outgoing) for p in pages)}")
        for label, names in [
            ("Osierocone", [p.name for p in pages if not p.backlinks and p.name != "index"]),
            ("Bez odsyłaczy wychodzących", [p.name for p in pages if not p.outgoing]),
        ]:
            print(f"{label} ({len(names)}): " + ", ".join(names))

    def resolve(self, target, page, number):
        where = f"{page.path}:{number}"
        trail = {}
        while True:
            raw, marker, section = target.strip().partition("#")
            name = raw.strip()
            if not name and marker:
                name = page.name
            elif name.startswith((":Category:", "Category:")):
                name = self.categories.get(key(name.split("Category:", 1)[1]))
            elif name not in self.pages:
                candidates = self.names.get(key(name), set())
                if len(candidates) > 1:
                    raise ValueError(f"{where}: niejednoznaczny odsyłacz: {name}")
                name = next(iter(candidates), None)
            if name not in self.pages or (marker and not section.strip()):
                raise ValueError(f"{where}: nieznany odsyłacz [[{target}]]")
            dest = self.pages[name]
            if name in self.redirects:
                dest, default = self.redirects[name]
                break
            if not dest.redirect:
                default = ""
                break
            if name in trail:
                raise ValueError(f"{where}: cykl przekierowań: {name}")
            trail[name] = section
            where = f"{dest.path}:1"
            target = dest.redirect
            page = dest

        def fragment(value, fallback):
            if not value:
                return fallback
            anchor = normalize("NFC", value.strip())
            if anchor not in dest.sections:
                anchor = slug(anchor)
            if anchor not in dest.sections:
                raise ValueError(f"{where}: nieznana sekcja: {value}")
            return anchor

        anchor = fragment(section, default)
        for name, override in reversed(trail.items()):
            self.redirects[name] = dest, anchor
            anchor = fragment(override, anchor)
        return dest, anchor

    def redirect_files(self):
        for name, (dest, anchor) in self.redirects.items():
            fragment = "#" + anchor if anchor else ""
            url = escape(dest.name + ".html" + fragment)
            html = (f'<!doctype html><html lang="{self.ui["lang"]}"><meta charset="utf-8">'
                    f'<meta http-equiv="refresh" content="0;url={url}">'
                    f'<title>{escape(dest.title)}</title><p>{link(dest.name, dest.title, fragment)}</p></html>')
            yield name + ".html", html.encode()

    def listing(self, names, bodies=None, search=None):
        rows = []
        for name in names:
            page = self.pages[name]
            extra = ""
            if search:
                terms = [name, *page.aliases, *page.categories]
                if search == "full":
                    terms.append(unescape(re.sub(r"<[^>]*>", " ", bodies[name])))
                extra = f' data-terms="{escape(" ".join(terms))}"'
            rows.append(f"<li{extra}>{link(name, page.title)}</li>")
        return '<ul class="index">' + "".join(rows) + "</ul>"

    def articles(self, search):
        bodies = {}
        for name in self.order:
            page = self.pages[name]
            body = render(page, self, self.ui)
            if page.categories:
                targets = dict.fromkeys(self.categories[key(c)] for c in page.categories)
                refs = [link(k, self.pages[k].title) for k in targets]
                body += f'<p>{link("categories", self.ui["categories"])}: ' + " · ".join(refs) + "</p>"
            bodies[name] = body
        index = ""
        if self.categories:
            bodies["categories"] = self.listing(sorted(self.members, key=self.sort_key))
            for cat, members in self.members.items():
                bodies[cat] = link("categories", self.ui["categories"]) + self.listing(members)
            index = f'<p>{link("categories", self.ui["categories"])}</p>'
        if search:
            label = escape(self.ui["search" if search == "titles" else "fulltext"])
            index += (f'<label hidden id="wiki:search">{label} <input type="search"> '
                      '<output aria-live="polite"></output></label>')
        index += self.listing(self.order, bodies, search)
        if search:
            index += "<script>" + read(Path(__file__).with_name("search.js")) + "</script>"
        bodies["indeks"] = index
        return bodies

#!/usr/bin/env python3
"""Build a flat, offline wiki from UTF-8 text files."""

import argparse
from html import escape
from pathlib import Path
import sys

from wiki_io import check_html, publish
from wiki_markup import link
from wiki_site import Site, add_history
from wiki_theme import labels, load_theme, menu, navigation

ROOT = Path(__file__).resolve().parent
THEME = ROOT / "theme"


def build(source, theme=THEME, *, lang="pl", search=None, history=False, report=False):
    ui = labels(source, lang)
    site = Site(source, ui)
    pages = site.pages
    groups = menu(source, pages, site.order, ui)
    bodies = site.articles(search)
    if history:
        add_history(source, site, bodies)
    files = dict(site.redirect_files())
    files.update(site.images)
    template, fields, icons = load_theme(theme, files, ui)
    strings = {key: escape(value) for key, value in ui.items()}
    for name, body in bodies.items():
        page = pages[name]
        related = ""
        if page.backlinks:
            refs = [link(k, pages[k].title) for k in sorted(page.backlinks, key=site.sort_key)]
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
    if report:
        site.report()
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
    parser.add_argument("--search", choices=["titles", "full"], help="wyszukiwanie offline na stronie indeksu")
    parser.add_argument("--history", action="store_true", help="dodaj do artykułów 10 ostatnich zmian z Git")
    parser.add_argument("--report", action="store_true", help="wypisz statystyki i strony bez odsyłaczy")
    args = parser.parse_args()
    try:
        files = build(args.source, args.theme, lang=args.lang, search=args.search,
                      history=args.history, report=args.report)
        if not args.check:
            if args.output.resolve() == args.source.resolve():
                raise ValueError("źródła i wynik wymagają osobnych katalogów")
            publish(files, args.output)
    except (ValueError, OSError) as exc:
        sys.exit(f"slopwiki: {exc}")
    print("OK" if args.check else args.output / "index.html")


if __name__ == "__main__":
    main()

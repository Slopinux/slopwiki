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


def build(source, theme=THEME, *, lang="en", search=None, history=False, report=False):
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
    parser = argparse.ArgumentParser(description="Build a static wiki from UTF-8 text files.")
    parser.add_argument("source", type=Path, nargs="?", default=Path("pages"),
                        help="directory containing .md files (default: pages/)")
    parser.add_argument("-o", "--output", type=Path, default=Path("build/site"),
                        help="output directory (default: build/site/)")
    parser.add_argument("--theme", type=Path, default=Path("theme") if Path("theme").is_dir() else THEME,
                        help="theme directory (default: local theme/, or the generator theme)")
    parser.add_argument("--check", action="store_true", help="validate the wiki without writing files")
    parser.add_argument("--lang", default="en", help="site language (en, pl, or a custom code)")
    parser.add_argument("--search", choices=["titles", "full"], help="enable offline search on the index page")
    parser.add_argument("--history", action="store_true", help="show the last 10 Git changes on each article")
    parser.add_argument("--report", action="store_true", help="print statistics and orphaned/unlinked pages")
    args = parser.parse_args()
    try:
        files = build(args.source, args.theme, lang=args.lang, search=args.search,
                      history=args.history, report=args.report)
        if not args.check:
            if args.output.resolve() == args.source.resolve():
                raise ValueError("source and output must be separate directories")
            publish(files, args.output)
    except (ValueError, OSError) as exc:
        sys.exit(f"slopwiki: {exc}")
    print("OK" if args.check else args.output / "index.html")


if __name__ == "__main__":
    main()

# slopwiki decisions

## slopwiki-001 — Standalone static site (2026-12-24)

The wiki should be easy to build locally and read offline. Use the existing
host Python 3 standard library to read a small Markdown subset. Collect page
titles and heading IDs before resolving references so forward and cyclic
links work, and reject broken targets before writing. Each document has a
flat, relative `.html` URL. The shared stylesheet and SVG files travel with
the site. No server, client script or distribution package is required.

## slopwiki-002 — Separate generator and content (2026-12-24)

Run the generator from the wiki's own directory. Read `pages/` and write
`build/site/` there. Use the project's `theme/` when present, otherwise the
generator's built-in theme. `--theme` selects an explicit trusted directory.
The generator has no dependency on a specific wiki or its branding.

## slopwiki-003 — Restartable directory updates (2026-12-25)

Preserve unrelated files and existing `.slopwiki` manifests. Before replacing
or retiring individual files, atomically install an intermediate manifest with
SHA-256 digests for arriving and retiring names. A retry accepts only matching
files at those names, then refreshes ownership before changing any more bytes.
Finish with the ordinary sorted name list. This permits restarts and changed
inputs with one writer in a trusted directory. Readers can see mixed versions
during an update. This is not a crash-durable whole-directory transaction.

## slopwiki-004 — Stable links and bounded automatic navigation (2026-12-25)

Resolve exact file IDs first, then unambiguous Unicode-normalized titles and
aliases. Resolve redirects before rendering; collect backlinks at canonical
destinations. Reserve generated names when needed so generated-page links and
themes keep working (the index page name is updated in slopwiki-006).
Generate a full article index once, and stop appending unlisted pages to each
menu above 30 articles. Explicit menu entries and `@all` remain under the
author's control.

## slopwiki-005 — Local, optional enhancements (2026-12-25)

Keep the Markdown subset and single CLI, with small Python modules for markup,
site structure, themes and file handling. Include only local raster illustrations
and one level of plain Markdown snippets from articles. Themes remain trusted.
An optional inline script filters the existing HTML index, including on `file:`
URLs; the unfiltered list works without scripts. Full text duplicates searchable
content once in the index. Git history is opt-in because it exposes commit
subjects and requires a trusted local Git checkout. No database or package
installation is needed.

## slopwiki-006 — English documentation and defaults (2026-12-25)

Make English the default documentation language, example content language, UI
language, CLI help, and diagnostic language. Keep the Polish label pack as an
opt-in `--lang pl` locale. Generate the article index as `all.html` under the
reserved `all` page name so the public URL and navigation label are English.

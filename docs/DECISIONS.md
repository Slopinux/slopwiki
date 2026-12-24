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

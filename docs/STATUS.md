# slopwiki

Standalone host tool. See [usage](../README.md)
and [decisions](DECISIONS.md).

- **State:** UNIT-TESTED. The generator ships a neutral theme. Pages, site
  branding and the offline site test belong to the separate wiki project.
- **Checks (2026-12-24):** `make check` passed 13 tests, including the CLI
  in an independent directory, both theme paths, markup, escaping, links,
  fragment resolution and rebuilds.
- **Limits:** one source directory, a small Markdown subset, all navigation
  entries repeated on every page. External URLs are never fetched or checked.
  Use a dedicated, trusted output directory with one writer.

## In progress

| Agent / model | Since | Task |
|---|---|---|

## Next tasks

No deployment or integration with the distribution build is scheduled.

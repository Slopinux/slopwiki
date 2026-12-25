# slopwiki

Standalone host tool. See [usage](../README.md)
and [decisions](DECISIONS.md).

- **State:** INTEGRATION-TESTED. One Python 3.10+ CLI with standard-library
  modules, a neutral theme and a small English [example](../example/index.md).
  Site-specific content, branding and consumer tests live separately.
- **Checks (2026-12-25):** `make check` passed 37 tests and validated the
  example with full search. The 500-title fixture produced 543,337 bytes.
  `make -C ../slopinux-wiki check` passed the deterministic offline build
  and link test for the translated 22-article site. The English default and
  Polish locale paths are both covered.
- **Scope:** English diagnostics, UI labels, docs and example content; the
  Polish label pack remains available through `--lang pl`.
- **Dependencies:** Python only for normal use. Optional `--history` and
  its integration test use Git; `make` wraps the example and test commands.
  Optional index filtering uses browser JavaScript. No server is required.
- **Limits:** flat article directory, small Markdown subset, one level of
  snippets, flat categories. Output is held in memory. Full search increases
  the index size; manually selecting every page for the menu still duplicates
  it. No external URL, image decoding or CSS resource checks. Use trusted
  themes and a dedicated trusted output directory with one writer. Rerun
  after an interrupted build to finish updating the site.

## In progress

| Agent / model | Since | Task |
|---|---|---|

## Next tasks

Keep the generator independent. Recheck the example, the 500-page size bound
and the English consumer site when changing links or themes. No deployment is scheduled.

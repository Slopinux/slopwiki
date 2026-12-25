# slopwiki

A small static wiki generator built from Markdown files and `[[wiki]]` links.
It needs Python 3.10+ with the standard library. The generated site can be
read without a server, internet connection, or JavaScript. Optional search
runs locally in the browser.

License: [MIT](LICENSE).

## Example

In the `slopwiki` directory, run `make example` and open `build/example/index.html`.
[The Night Sky Atlas](example/index.md) shows categories, a redirect,
[an infobox and a footnote](example/moon.md), and a
[shared snippet](example/templates/observations.md).
In the index, search for `morning star` to find Venus by its alias.
Without `make`: `./slopwiki.py example --search full -o build/example`.

## Running

Keep the entire generator directory together with the `wiki_*.py` modules,
`theme/`, and `search.js`. In a separate wiki directory, create `pages/index.md`
whose first line is `# Wiki title`. If the generator is next to the wiki
directory, run:

```sh
../slopwiki/slopwiki.py
```

Open `build/site/index.html` in a browser. After changing source files, run
the generator again and refresh the page. You can copy the entire `build/site/`
directory to another computer or a static file server. Links are relative.

```sh
../slopwiki/slopwiki.py --check                   # validate links without writing
../slopwiki/slopwiki.py --check --report          # statistics and orphaned pages
../slopwiki/slopwiki.py --search titles           # optional title/alias filter
../slopwiki/slopwiki.py --search full --history   # full text and local Git history
../slopwiki/slopwiki.py pages -o build/preview    # custom output directory
make -C ../slopwiki check                         # generator tests
```

Paths are relative to the current directory. Before writing, the generator
checks wiki links, local `href` and `src` attributes in HTML, and identifier
uniqueness. It never fetches external URLs. The check does not inspect URLs
inside CSS or scripts.

Use a separate, trusted output directory and only one writer at a time. The
generator stores the list of its files in `.slopwiki`, replaces them, and
removes stale files. If an update is interrupted, rerun the same command.
Until then the directory may contain pages from two versions. Do not edit
output files or the manifest. If an overwrite is refused, keep the foreign
files and use a clean directory with `-o`.

## Pages

Each UTF-8 file `pages/*.md` becomes one HTML page. `index.md` is required.
Start a name with a lowercase letter `a`–`z` or a digit; you may also use `-`
and `_` after that. The name `all` is reserved for the generated page index.
Articles live in one flat directory. Example `pages/guide.md`:

````md
# First session
[[Alias:Introduction]]
[[Category:Guides]]

Start from the [[index|home page]].

## Commands

1. Open a terminal.[^terminal]
2. Type the command:

```console
ls /bin | sort
```

Return to the section [[#commands]] or go to the [[all|page index]].

[^terminal]: A note from the [[index|home page]] is useful here too.
````

This is a small subset of Markdown syntax with wiki links:

- `# Title` on the first line, then `## Section` and `### Subsection`.
  Headings contain plain text. Clicking a heading shows its URL. Three or
  more section headings automatically produce a collapsible table of contents.
  A line containing only `__TOC__` enables it for shorter articles, and
  `__NOTOC__` disables it.
- `[[page]]` uses the page title, `[[page#section]]` the section title,
  `[[#section]]` points to the current page, and `[[page|label]]` changes the
  label. Anchors keep Unicode letters, replace whitespace with `-`, and use
  lowercase. Duplicates get suffixes `-2`, `-3`, and so on. Backlinks come from
  article content. You may also link by title, for example
  `[[First session#Commands]]`.
- A blank line separates paragraphs. Supported formatting includes
  `**bold**`, `*italic*`, inline code in single backticks,
  `[label](https://example.org/wiki/Name_(term))`, quotations `> `, and tables
  `| column | column |` with a header in the first row. Inline formatting is
  single-level; table cells can contain inline markup. HTML is displayed as text.
- `- ` and `1. ` lists can be mixed. Each nesting level uses two spaces of
  indentation, up to 16 levels below the top-level list.
- Three backticks at the start of a line open and close a code block. The
  `console` suffix adds a visual prompt. Inside code, link syntax is shown
  literally.
- `[^name]` refers to a one-line footnote defined as `[^name]: Text`. Numbers
  follow order of use, and one footnote may be cited repeatedly. Missing,
  duplicate, nested, and unused definitions are errors.

## Aliases, redirects, and categories

Exact file names without `.md` are checked first, then titles and aliases after
Unicode normalization and case folding. If several pages match, use the file
name. `[[Alias:Introduction]]` on a line of its own lets you write
`[[Introduction]]`; an alias does not create a separate URL.

To keep an old URL, leave its previous file name in place with one redirect line:

```md
#REDIRECT [[guide#commands]]
```

Internal wiki links go straight to the target. The old HTML URL redirects the
reader and displays an ordinary link. The generator rejects cycles, missing
targets, and redirects of the home page.

Put `[[Category:Guides]]` on a line of its own to add a page to a category.
You can add several lines. Use `[[:Category:Guides]]` to point to the category
itself or `[[categories]]` for the category index. Pages `categories` and
`category-…` are generated only when needed. A collision with an article name
stops generation. The complete article index is always available as `[[all]]`.

## Images, snippets, and infoboxes

`![Image description](images/diagram.png)` includes `pages/images/diagram.png`.
Supported formats are PNG, JPEG (`.jpg` and `.jpeg`), and WebP. File names follow
the same rules as pages. For decoration, an empty description `![](...)` is
allowed. The generator checks the path and file signature, and copies used
files to the output directory unchanged. It does not decode or repair images.

A line `{{notice}}` inserts the Markdown fragment `pages/templates/notice.md`.
Fragments do not need a title. Templates take no parameters, execute no code,
and cannot nest other templates. Links are resolved in the context of the page
that includes the fragment.

An infobox is a named two-column table:

```md
:::infobox Handbook
| Level | Beginner |
| Introduction | [[guide]] |
:::
```

## Search and editorial checks

- `--search titles` adds a filter to `all.html` for titles, file names, aliases,
  and categories. `--search full` also includes article text, which makes the
  index larger. All query words must appear in the matching entry. The filter
  uses a small inline script in HTML and works over `file://`. With JavaScript
  disabled, the full list remains visible. Without `--search`, no script is
  added to the output.
- `--report` prints statistics, orphaned pages (other than the home page), and
  pages with no outgoing links. It counts unique pairs of pages connected by
  explicit wiki links in article content, ignoring self-links and automatic
  menus. Combine with `--check` to report without writing the site.
- `--history` requires a local trusted Git repository with history. It adds
  dates, shortened IDs, and **commit subjects** of up to 10 most recent changes
  under each current file name. Check that the subjects can be made public
  before publishing the page. Git is not invoked by default.

## Menu and appearance

An optional `pages/menu.txt` contains groups `# Group name` and page IDs, one
per line. After a space you may add a shorter label. With up to 30 articles,
remaining pages are appended automatically. Above 30, only the chosen entries
remain; if there are none, the home page and index remain. A first line `@only`
forces the compact menu, while `@all` keeps the full menu. A large menu is
repeated on every page. Example:

```text
@only
# Getting started
index Start
guide
all All pages
```

The default UI language is English (`--lang en`). `--lang pl` enables the Polish
labels. Other codes, such as `de`, use English labels as their base. Add
custom translations to `pages/labels.txt`, one `key=Text` per line, for
example `backlinks=Linked from here`. Available keys are `pages`, `rest`,
`all`, `backlinks`, `skip`, `top`, `contents`, `categories`, `search`,
`fulltext`, `references`, and `history`. Tool diagnostics are English only.

The generator chooses `theme/` in the current directory; if it is missing, it
uses its own simple theme. You can point to another directory with
`--theme DIRECTORY`. Use trusted themes. A theme contains:

- `page.html` — a template with fields `$site` (home-page title), `$title`,
  `$nav`, `$body`, `$related`, `$kind` (`home` or `article`), `$lang`, and the
  label fields such as `$all`. Include `$body` in the document. Write `$$` for
  a literal `$`.
- `style.css` — a stylesheet.
- Optional `icons.txt` — one page ID and SVG path per line, separated by a
  space. `default` sets the icon for other pages.
- Optional `*.svg` files, copied to the output directory.

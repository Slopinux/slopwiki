from base64 import b64decode
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
import unicodedata

import slopwiki as wiki


class WikiTest(unittest.TestCase):
    def setUp(self):
        work = wiki.ROOT / "build"
        work.mkdir(exist_ok=True)
        tmp = tempfile.TemporaryDirectory(dir=work)
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name)
        self.output = self.source / "out"
        self.write("index.md", "# Start")

    def write(self, name, text):
        (self.source / name).write_text(text, encoding="utf-8")

    def generate(self, *args):
        return subprocess.run(
            [sys.executable, wiki.__file__, self.source, "-o", self.output, *args],
            text=True, capture_output=True, timeout=10,
        )

    def test_standalone(self):
        pages = self.source / "pages"
        pages.mkdir()
        self.write("pages/index.md", "# A & B\n[[other]]")
        self.write("pages/other.md", "# Other")
        subprocess.run([sys.executable, wiki.__file__], cwd=self.source,
                       check=True, capture_output=True, timeout=10)
        out = self.source / "build/site"
        self.assertEqual({p.name for p in out.iterdir()},
                         {"index.html", "other.html", "all.html", "style.css", ".slopwiki"})
        self.assertIn('href="index.html">A &amp; B</a>', (out / "other.html").read_text())

    def test_custom_theme(self):
        theme = self.source / "custom"
        theme.mkdir()
        self.write("custom/page.html", "$site / $title: $body")
        self.write("custom/icons.txt", "default M0 0")
        self.write("custom/style.css", "body {}")
        self.write("custom/mark.svg", "<svg/>")
        result = self.generate("--theme", theme)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.output / "index.html").read_text(), "Start / Start: ")
        self.assertEqual((self.output / "mark.svg").read_text(), "<svg/>")

    def test_references(self):
        self.write("index.md", "# Start\n[[shell]] [[shell#result-2|see]]")
        self.write("shell.md", "# Shell\n## Result!\n### Result\n[[#result]] [[index]]")
        files = wiki.build(self.source)
        self.assertIn('<a href="shell.html#result-2">see</a>', files["index.html"].decode())
        shell = files["shell.html"].decode()
        self.assertIn('<a href="shell.html#result">Result!</a>', shell)
        refs = shell.split("<aside>")[1].split("</aside>")[0]
        self.assertEqual(refs.count("index.html"), 1)
        self.assertNotIn("shell.html", refs)

    def test_code_and_escaping(self):
        self.write("index.md", """# A & B
<script> **<a>** `[[nothing]]` [x](javascript:alert)

```html
  <img> & [[unknown]]
```
[link](https://example.org/?a=1&b=2)
""")
        html = wiki.build(self.source)["index.html"].decode()
        self.assertIn("<h1>A &amp; B</h1>", html)
        self.assertIn("&lt;script&gt; <strong>&lt;a&gt;</strong>", html)
        self.assertIn("<code>[[nothing]]</code>", html)
        self.assertIn("<pre><code>  &lt;img&gt; &amp; [[unknown]]</code></pre>", html)
        self.assertIn('href="https://example.org/?a=1&amp;b=2"', html)
        self.assertNotIn('href="javascript:', html)

    def test_lists_and_paragraphs(self):
        self.write("index.md", "# A\na\nb\n\nc\n- one\n- two\n1. three\n> four")
        html = wiki.build(self.source)["index.html"].decode()
        self.assertIn("<p>a b</p>\n<p>c</p>", html)
        self.assertIn("<ul><li>one</li> <li>two</li></ul>", html)
        self.assertIn("<ol><li>three</li></ol>", html)
        self.assertIn("<blockquote>four</blockquote>", html)

    def test_table(self):
        self.write("index.md", "# A\n|a|b|\n|---|---|\n|[[index|home]]|`x | y`|")
        html = wiki.build(self.source)["index.html"].decode()
        self.assertIn('<td><a href="index.html">home</a></td><td><code>x | y</code></td>', html)

    def test_bad_markup(self):
        for text, line in [("A", 1), ("# A\n```\n", 2), ("# A\n[[x]]", 2),
                           ("# A\n\n[[#missing]]", 3), ("# A\n[[oops", 2),
                           ("# A\n|a|b|\n|a|", 3)]:
            with self.subTest(text=text):
                self.write("index.md", text)
                with self.assertRaisesRegex(ValueError, f"index.md:{line}:"):
                    wiki.build(self.source)

    def test_names_and_menu(self):
        self.write("new.md", "# New")
        self.write("menu.txt", "# Section\nindex Home")
        html = wiki.build(self.source)["index.html"].decode()
        self.assertIn("Home</a>", html)
        self.assertIn("New</a>", html)
        for menu in ("index\nindex", "index\nbad"):
            self.write("menu.txt", menu)
            with self.assertRaisesRegex(ValueError, "menu.txt:2:"):
                wiki.build(self.source)
        self.write("menu.txt", "")
        for name in ("all.md", "a b.md", "#x.md"):
            self.write(name, "# A")
            with self.assertRaises(ValueError):
                wiki.build(self.source)
            (self.source / name).unlink()
        (self.source / "index.md").unlink()
        with self.assertRaisesRegex(ValueError, "missing index.md"):
            wiki.build(self.source)

    def test_cli(self):
        self.assertEqual(self.generate("--check").returncode, 0)
        self.assertFalse(self.output.exists())
        self.assertEqual(self.generate().returncode, 0)
        previous = (self.output / "index.html").read_bytes()
        self.write("index.md", "# New\n[[missing]]")
        result = self.generate()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("index.md:2:", result.stderr)
        self.assertEqual(previous, (self.output / "index.html").read_bytes())

    def test_rebuild(self):
        self.write("extra.md", "# Extra")
        wiki.publish(wiki.build(self.source), self.output)
        self.assertTrue((self.output / "extra.html").exists())
        (self.source / "extra.md").unlink()
        other = self.output / "other.html"
        other.write_text("test")
        wiki.publish(wiki.build(self.source), self.output)
        self.assertFalse((self.output / "extra.html").exists())
        self.write("other.md", "# Other")
        with self.assertRaises(ValueError):
            wiki.publish(wiki.build(self.source), self.output)
        self.assertEqual(other.read_text(), "test")

    def test_output_symlink(self):
        self.output.mkdir()
        (self.output / "index.html").symlink_to(self.source / "index.md")
        with self.assertRaises(ValueError):
            wiki.publish(wiki.build(self.source), self.output)
        self.assertEqual((self.source / "index.md").read_text(), "# Start")

    def test_menu_symlink(self):
        self.write("other.txt", "index Label")
        (self.source / "menu.txt").symlink_to(self.source / "other.txt")
        with self.assertRaisesRegex(ValueError, "menu.txt"):
            wiki.build(self.source)

    def test_manifest_paths(self):
        self.output.mkdir()
        self.write("keep.html", "test")
        (self.output / ".slopwiki").write_text("../keep.html\n")
        with self.assertRaises(ValueError):
            wiki.publish(wiki.build(self.source), self.output)
        self.assertEqual((self.source / "keep.html").read_text(), "test")

    def test_interrupted_publish(self):
        baseline = {"index.html": b"old", "old.html": b"old"}
        new = {"index.html": b"new", "a.html": b"new"}
        replace = Path.replace
        for fail in ("index.html", "a.html", ".slopwiki"):
            wiki.publish(baseline, self.output)
            def interrupt(path, target):
                if path.name == fail and (fail != ".slopwiki" or (self.output / "a.html").exists()):
                    raise OSError("interrupted")
                return replace(path, target)
            with patch.object(Path, "replace", interrupt), self.assertRaises(OSError):
                wiki.publish(new, self.output)
            wiki.publish(new, self.output)
            self.assertEqual({p.name: p.read_bytes() for p in self.output.glob("*.html")}, new)

    def test_interrupted_delete(self):
        wiki.publish({"old.html": b""}, self.output)
        with patch.object(Path, "unlink", side_effect=OSError), self.assertRaises(OSError):
            wiki.publish({"new.html": b""}, self.output)
        wiki.publish({"other.html": b""}, self.output)
        self.assertEqual(list(self.output.glob("*.html")), [self.output / "other.html"])

    def test_interrupted_foreign_file(self):
        new = {"new.html": b"new"}
        replace = Path.replace
        def interrupt(path, target):
            if path.name == "new.html":
                raise OSError("interrupted")
            return replace(path, target)
        with patch.object(Path, "replace", interrupt), self.assertRaises(OSError):
            wiki.publish(new, self.output)
        foreign = self.output / "new.html"
        foreign.write_bytes(b"keep")
        with self.assertRaises(ValueError):
            wiki.publish(new, self.output)
        self.assertEqual(foreign.read_bytes(), b"keep")

    def test_interrupted_retry_with_edited_source(self):
        replace = Path.replace
        def interrupt(path, target):
            if path.name == ".slopwiki":
                raise OSError("interrupted")
            return replace(path, target)
        for content in [b"first", b"second"]:
            with patch.object(Path, "replace", interrupt), self.assertRaises(OSError):
                wiki.publish({"index.html": content}, self.output)
        wiki.publish({"index.html": b"last"}, self.output)
        self.assertEqual((self.output / "index.html").read_bytes(), b"last")

    def test_unicode_and_generated_links(self):
        nfd = unicodedata.normalize("NFD", "Café")
        self.write("index.md", f"# Test\n## {nfd}\n## Café\n[[#café]] [[#{nfd.lower()}-2]]")
        self.write("a.md", "# A\n[[all]] [[all|All]] [[index#café-2]]")
        html = wiki.build(self.source)["a.html"].decode()
        self.assertIn('href="index.html#café-2"', html)
        self.assertIn('href="all.html">All</a>', html)

    def test_external_url(self):
        url = "https://example.org/wiki/Test_(a_(b))?x=1&y=2#link"
        self.write("index.md", f"# Test\n[test]({url}).")
        self.assertIn(f'href="{url.replace("&", "&amp;")}">test</a>.',
                      wiki.build(self.source)["index.html"].decode())

    def test_input_errors(self):
        (self.source / "a.md").write_bytes(b"# A\n\xff")
        self.assertIn("a.md:2:", self.generate("--check").stderr)
        (self.source / "a.md").unlink()
        self.write("page.html", "$missing")
        self.write("style.css", "")
        self.write("icons.txt", "default M0\n\n")
        def error():
            return self.generate("--check", "--theme", self.source).stderr
        self.assertRegex(error(), "page.html.*missing")
        self.write("page.html", "$nav $body")
        for icons in ["default X\nbad", "default X\ndefault Y"]:
            self.write("icons.txt", icons)
            self.assertIn("icons.txt:2:", error())

    def test_final_html(self):
        self.write("style.css", "")
        self.write("icons.txt", "default M0")
        for bad in ['<a href="#bad">', '<img src="absent.svg">', '<i id="x"><b id="x">',
                    '<a href="../index.html">', '<a href="all.html#bad">']:
            self.write("page.html", bad + "$body")
            with self.assertRaisesRegex(ValueError, "index.html"):
                wiki.build(self.source, self.source)

    def test_large_wiki(self):
        for i in range(499):
            self.write(f"a{i}.md", f"# Article {i}")
        files = wiki.build(self.source)
        self.assertLess(sum(map(len, files.values())), 1_500_000)
        self.assertIn(b"a498.html", files["all.html"])
        self.assertNotIn(b"a498.html", files["index.html"])

    def test_compact_menu_and_labels(self):
        self.write("a.md", "# Article\n[[index]]")
        self.write("menu.txt", "@only\nindex")
        self.write("labels.txt", "backlinks=See & read")
        files = wiki.build(self.source, lang="en")
        text = files["index.html"].decode()
        self.assertIn('lang="en"', text)
        self.assertIn('href="#wiki:content"', text)
        self.assertIn("See &amp; read", text)
        self.assertNotIn("Article", text.split("</nav>")[0])
        self.assertIn(b"Article", files["all.html"])
        self.assertIn("All pages", text)
        self.assertEqual(self.generate("--lang", "en", "--check").returncode, 0)

    def test_polish_locale(self):
        self.write("index.md", "# Start\n[[other]]")
        self.write("other.md", "# Other")
        files = wiki.build(self.source, lang="pl")
        text = files["index.html"].decode()
        self.assertIn('lang="pl"', text)
        self.assertIn(">Strony</label>", text)
        self.assertIn("Indeks stron</a>", text)
        result = self.generate("--lang", "pl", "--check")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_toc(self):
        self.write("index.md", "# Test\n## A\n### A-2\n## A\n### A")
        html = wiki.build(self.source)["index.html"].decode()
        self.assertIn('href="#a">A</a><ol><li>', html)
        self.assertIn('href="#a-4"', html)
        self.write("index.md", "# Test\n__NOTOC__\n## A\n### A-2\n## A\n### A")
        self.assertNotIn(b"<details", wiki.build(self.source)["index.html"])

    def test_theme_selection(self):
        (self.source / "theme").mkdir()
        self.write("theme/page.html", "$lang:$nav:$body")
        self.write("theme/style.css", "")
        args = [sys.executable, wiki.__file__, self.source, "-o", self.output]
        subprocess.run(args, cwd=self.source, check=True, capture_output=True)
        page = self.output / "index.html"
        self.assertTrue(page.read_text().startswith("en:"))
        self.assertNotIn("<svg", page.read_text())
        subprocess.run(args + ["--theme", wiki.THEME], cwd=self.source, check=True, capture_output=True)
        self.assertIn("<svg", page.read_text())

    def test_title_alias_and_redirect_chain(self):
        self.write("index.md", "# Start\n[[My Page]] [[Synonym]] [[old]] [[old#New part|new]]")
        self.write("a.md", "# My Page\n[[Alias:Synonym]]\n## First part\n## New part")
        self.write("old.md", "#REDIRECT [[older]]")
        self.write("older.md", "#REDIRECT [[My page#First part]]")
        files = wiki.build(self.source)
        html = files["index.html"].decode().split("<main")[1]
        self.assertEqual(html.count('href="a.html">My Page'), 2)
        self.assertIn('href="a.html#first-part">First part', html)
        self.assertIn('href="a.html#new-part">new', html)
        self.assertIn(b"<aside>", files["a.html"])
        for name in ("old", "older"):
            self.assertIn(b'content="0;url=a.html#first-part"', files[name + ".html"])
            self.assertIn(b'href="a.html#first-part"', files[name + ".html"])
            self.assertNotIn(f"{name}.html".encode(), files["all.html"])

    def test_conflicts_and_redirect_errors(self):
        self.write("a.md", "# Same")
        self.write("b.md", "# Same")
        self.write("index.md", "# Start\n[[Same]]")
        with self.assertRaisesRegex(ValueError, "index.md:2: ambiguous"):
            wiki.build(self.source)
        self.write("index.md", "# Start\n[[a]] [[b]]")
        wiki.build(self.source)
        self.write("a.md", "#REDIRECT [[b]]")
        for redirect in ["a", "missing", "index#missing", "b"]:
            self.write("b.md", f"#REDIRECT [[{redirect}]]")
            with self.assertRaisesRegex(ValueError, "b.md:1:"):
                wiki.build(self.source)

    def test_categories(self):
        self.write("index.md", "# Start\n[[:Category:Native trees|Trees]] [[categories]]")
        self.write("a.md", "# Oak\n[[Category:Native trees]]\n[[Category:Deciduous]]")
        self.write("b.md", "# Ash\n[[Category:native trees]]")
        files = wiki.build(self.source, lang="en")
        self.assertEqual(files, wiki.build(self.source, lang="en"))
        self.assertIn(b'category-native-trees.html">Trees', files["index.html"])
        self.assertIn("Deciduous", files["categories.html"].decode())
        self.assertIn(b'categories.html">Categories', files["a.html"])
        listing = files["category-native-trees.html"].split(b'<ul class="index">')[1]
        self.assertLess(listing.index(b"Ash"), listing.index(b"Oak"))
        self.write("category-native-trees.md", "# Collision")
        with self.assertRaisesRegex(ValueError, "collides"):
            wiki.build(self.source)

    def test_search(self):
        self.write("index.md", '# Home\n[[Alias:Other]]\nSecret </script><script>1</script>')
        self.assertNotIn(b"<script>", wiki.build(self.source)["all.html"])
        titles = wiki.build(self.source, search="titles")["all.html"]
        self.assertIn(b'data-terms="index Other"', titles)
        self.assertNotIn(b"Secret", titles)
        full = wiki.build(self.source, search="full")["all.html"]
        self.assertIn(b"Secret", full)
        self.assertEqual(full.count(b"<script>"), 1)
        self.assertNotIn(b"fetch(", full)
        self.assertEqual(self.generate("--search", "full", "--check").returncode, 0)

    def test_lists_emphasis_and_console(self):
        self.write("index.md", """# Home
- *one*
  1. two
    - three
  2. four
- five
```console
echo <x>

{{not-a-call}}
```
""")
        html = wiki.build(self.source)["index.html"].decode()
        self.assertIn("<ul><li><em>one</em><ol><li>two<ul><li>three</li></ul></li> "
                      "<li>four</li></ol></li> <li>five</li></ul>", html)
        self.assertIn("<span>echo &lt;x&gt;</span>\n<span></span>\n<span>{{not-a-call}}</span>", html)
        for bad in ["  - orphan", "- x\n    - gap", "- x\n - odd"]:
            self.write("index.md", "# Test\n" + bad)
            with self.assertRaisesRegex(ValueError, "index.md:"):
                wiki.build(self.source)

    def test_references_and_bibliography(self):
        self.write("index.md", """# Sources
Oak[^tree] and ash[^tree].[^paper]

[^paper]: [Paper](https://example.org/a_(b))
[^tree]: [[tree|A & B]]
""")
        self.write("tree.md", "# Tree")
        files = wiki.build(self.source, lang="en")
        html = files["index.html"].decode()
        self.assertIn('<li id="note:1"><a href="tree.html">A &amp; B</a>', html)
        self.assertIn('href="#ref:1:2"', html)
        self.assertIn('<li id="note:2"><a href="https://example.org/a_(b)">Paper', html)
        self.assertIn(b"<aside>", files["tree.html"])
        for text in ["[^a]", "[^a]: unused", "[^a]\n[^a]: a\n[^a]: b", "[^a]\n[^a]: [^a]"]:
            self.write("index.md", "# Home\n" + text)
            with self.assertRaisesRegex(ValueError, "index.md:"):
                wiki.build(self.source)

    def test_templates_and_infobox(self):
        (self.source / "templates").mkdir()
        self.write("templates/notice.md", "> **Note**: [[index|main]]")
        self.write("index.md", """# Home
{{notice}}
:::infobox Fruit & trees
| Kind | [[index|apple]] |
| Count | `a|b` |
:::
""")
        html = wiki.build(self.source)["index.html"].decode()
        self.assertIn('<blockquote><strong>Note</strong>: <a href="index.html">main', html)
        self.assertIn("<caption>Fruit &amp; trees</caption>", html)
        self.assertIn('<th>Kind</th><td><a href="index.html">apple</a></td>', html)
        self.assertIn("<th>Count</th><td><code>a|b</code></td>", html)
        self.write("templates/notice.md", "{{notice}}")
        for text in ["{{notice}}", "{{../other}}", "{{missing}}",
                     ":::infobox Test\n| only |\n:::", ":::infobox Test\n| a | b |"]:
            self.write("index.md", "# Home\n" + text)
            with self.assertRaises(ValueError):
                wiki.build(self.source)

    def test_images(self):
        (self.source / "images").mkdir()
        pixel = b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
                          "+A8AAQUBAScY42YAAAAASUVORK5CYII=")
        (self.source / "images/pixel.png").write_bytes(pixel)
        self.write("index.md", '# Image\n![" &](images/pixel.png) ![](images/pixel.png)')
        files = wiki.build(self.source)
        self.assertEqual(files["pixel.png"], pixel)
        self.assertIn(b'src="pixel.png" alt="&quot; &amp;"', files["index.html"])
        wiki.publish(files, self.output)
        self.write("index.md", "# Image")
        wiki.publish(wiki.build(self.source), self.output)
        self.assertFalse((self.output / "pixel.png").exists())
        self.write("images/fake.jpg", "text")
        (self.source / "images/link.png").symlink_to("pixel.png")
        for bad in ["../pixel.png", "images/../pixel.png", "images/link.png", "images/no.webp",
                    "images/fake.jpg", "images/x.svg", "https://example.org/img.png"]:
            self.write("index.md", f"# Image\n![alt]({bad})")
            with self.assertRaises(ValueError):
                wiki.build(self.source)

    def test_symlinks_and_removed_asset(self):
        self.write("page.html", "$body")
        self.write("style.css", "body{}")
        self.write("mark.svg", "<svg/>")
        wiki.publish(wiki.build(self.source, self.source), self.output)
        wiki.publish(wiki.build(self.source), self.output)
        self.assertFalse((self.output / "mark.svg").exists())
        for name in ("extra.md", "extra.svg"):
            path = self.source / name
            path.symlink_to("index.md")
            with self.assertRaises(ValueError):
                wiki.build(self.source, self.source)
            path.unlink()

    def test_report(self):
        self.write("index.md", "# Home\n[[a]] [[a]] [[index]]")
        self.write("a.md", "# A")
        self.write("b.md", "# B\n[[a]]")
        result = self.generate("--report", "--check")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Articles: 3", result.stdout)
        self.assertIn("links: 2", result.stdout)
        self.assertIn("Orphans (1): b", result.stdout)
        self.assertIn("No outgoing links (1): a", result.stdout)
        self.assertFalse(self.output.exists())

    @unittest.skipUnless(shutil.which("git"), "optional Git history")
    def test_git_history(self):
        def git(*args):
            subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                            "-c", "commit.gpgSign=false", *args], cwd=self.source,
                           capture_output=True, check=True, timeout=10)
        git("init")
        pages = self.source / "pages"
        pages.mkdir()
        self.write("pages/index.md", "# Start")
        git("add", "pages")
        git("commit", "-m", "<First> & more")
        self.write("pages/new.md", "# New")
        git("add", "pages")
        git("commit", "-m", "New page")
        files = wiki.build(pages, history=True)
        self.assertIn(b"&lt;First&gt; &amp; more", files["index.html"])
        self.assertNotIn(b"New page", files["index.html"])
        self.assertNotIn(b"test@example.org", files["new.html"])
        self.assertIn(b"New page", files["new.html"])
        self.assertNotIn(b"New page", wiki.build(pages)["new.html"])

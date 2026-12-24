from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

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
                         {"index.html", "other.html", "indeks.html", "style.css", ".slopwiki"})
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
        self.write("index.md", "# Start\n[[shell]] [[shell#żółć-2|zobacz]]")
        self.write("shell.md", "# Powłoka\n## Żółć!\n### Żółć\n[[#żółć]] [[index]]")
        files = wiki.build(self.source)
        self.assertIn('<a href="shell.html#żółć-2">zobacz</a>', files["index.html"].decode())
        shell = files["shell.html"].decode()
        self.assertIn('<a href="shell.html#żółć">Żółć!</a>', shell)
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
        self.write("new.md", "# Nowa")
        self.write("menu.txt", "# Sekcja\nindex Dom")
        html = wiki.build(self.source)["index.html"].decode()
        self.assertIn("Dom</a>", html)
        self.assertIn("Nowa</a>", html)
        for menu in ("index\nindex", "index\nbad"):
            self.write("menu.txt", menu)
            with self.assertRaisesRegex(ValueError, "menu.txt:2:"):
                wiki.build(self.source)
        self.write("menu.txt", "")
        for name in ("indeks.md", "a b.md", "#x.md"):
            self.write(name, "# A")
            with self.assertRaises(ValueError):
                wiki.build(self.source)
            (self.source / name).unlink()
        (self.source / "index.md").unlink()
        with self.assertRaisesRegex(ValueError, "brak index.md"):
            wiki.build(self.source)

    def test_cli(self):
        self.assertEqual(self.generate("--check").returncode, 0)
        self.assertFalse(self.output.exists())
        self.assertEqual(self.generate().returncode, 0)
        previous = (self.output / "index.html").read_bytes()
        self.write("index.md", "# Nowa\n[[missing]]")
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

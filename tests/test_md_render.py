# coding: utf-8
"""mdLite: the one markdown renderer for the preview, board, notes, answers (share/office/team.html)."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json, os, re, shutil, subprocess, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = """# H1
## H2
### H3

Text *it* and ~~del~~ [ok](https://x.dev/a) [bad](javascript:alert(1)) [rel](../a.md)
<script>alert(1)</script>

| a | b |
|---|---|
| 1 | 2 |

```
<b>x</b>
```

1. one
   - nested
2. two
- [x] done

> quote

---
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class MdRender(unittest.TestCase):
    def render(self, text, base="docs/p/x.md"):
        s = open(os.path.join(ROOT, "share/office/team.html"), encoding="utf-8").read()
        a, b = s.index("function mdLite(text, base) {"), s.index("// the role a question came from")
        esc = s[s.index("const esc = s =>"):].split("\n")[0]
        js = esc + "\nconst tr = (a, b) => b;\n" + s[a:b] + "\nconsole.log(JSON.stringify(mdLite(%s, %s)));" % (json.dumps(text), json.dumps(base))
        out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout
        return json.loads(out)

    def test_fixture(self):
        h = self.render(FIX)
        for tag in ("<h1", "<h3", "<table>", "<pre><code>", "<ol>", "<blockquote>", "<hr>", '<a href="https://x.dev/a"', "<i>it</i>", "<s>del</s>", 'type="checkbox"'):
            self.assertIn(tag, h)
        self.assertNotIn("<script", h)
        self.assertIn("&lt;script&gt;", h)
        self.assertNotIn('href="javascript', h)
        self.assertIn("[bad](javascript:alert(1))", h)
        self.assertIn('data-p="docs/a.md"', h)   # relative link resolves against the file's folder
        for line in re.sub(r"<[^>]+>", "\n", h).split("\n"):
            self.assertFalse(line.startswith(("#", "|", "```", ">")), line)

    def test_no_raw_html_in_attrs(self):
        h = self.render('[x](https://a.b/"onmouseover=alert(1))\n<img src=x onerror=alert(1)>')
        self.assertNotIn("<img", h)
        self.assertNotIn('"onmouseover', h)

    def test_path_code_marked_and_opens_in_drawer(self):
        h = self.render("see `bin/hivemux-team` and `x.md` and `a b.md` and `v1.2` and `foo()`")
        self.assertIn('<code class="path" data-act="qprev" data-p="bin/hivemux-team"', h)
        self.assertIn('data-p="x.md"', h)
        self.assertEqual(h.count('class="path"'), 2)
        self.assertNotIn("ansMd", open(os.path.join(ROOT, "share/office/team.html"), encoding="utf-8").read())

    def test_emphasis_never_enters_a_url(self):
        h = self.render("[x](https://h/_a_/b) [y](https://h/**z**/q) and _it_")
        self.assertIn('href="https://h/_a_/b"', h)
        self.assertIn('href="https://h/**z**/q"', h)
        self.assertNotIn("<i>a</i>", h)
        self.assertIn("<i>it</i>", h)

    def test_table_cell_escaped_pipe(self):
        h = self.render("| a | b |\n|---|---|\n| x\\|y | z |")
        self.assertEqual(h.count("<td"), 2)
        self.assertIn("x|y", h)

    def test_board_cards_are_fence_blind_no_more(self):
        s = open(os.path.join(ROOT, "share/office/team.html"), encoding="utf-8").read()
        a, b = s.index("function boardCards(text) {"), s.index("function boardBar(t)")
        a0, b0 = s.index("function mdLite(text, base) {"), s.index("// the role a question came from")
        esc = s[s.index("const esc = s =>"):].split("\n")[0]
        src = "\n## Now\n\n```sh\n# install\n## x\nnpm ci\n```\n\nafter\n"
        js = (esc + "\nconst tr = (a, b) => b; const boardHead = h => h;\n" + s[a0:b0] + s[a:b]
              + "\nconsole.log(JSON.stringify(boardCards(%s)));" % json.dumps(src))
        h = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(h.count('<div class="card'), 1)
        self.assertIn("# install", h)
        self.assertIn("## x", h)
        self.assertIn("after", h)

    def test_path_colour_is_not_only_for_answers(self):
        css = open(os.path.join(ROOT, "share/office/design.css"), encoding="utf-8").read()
        self.assertRegex(css, r"(?m)^\.md code\.path \{")

    def test_old_behaviour_kept(self):
        h = self.render("- a\n- **b** `c`\n[막음] x")
        self.assertIn("<ul><li>a</li><li><b>b</b> <code>c</code></li></ul>", h)
        self.assertIn('<span class="blk">[막음]</span>', h)


if __name__ == "__main__":
    unittest.main()

"""QA 12-20 on the redesign: the top bar (themes B, C, G) sheds words instead of overflowing, theme C light keeps 4.5:1 on
the Answers count, Stop team and the Send key hint, and the project picker follows a switch at once."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, re, unittest
OFFICE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "share", "office")
read = lambda n: open(os.path.join(OFFICE, n), encoding="utf-8").read()


def lum(h):
    c = [int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    a, b = lum(a), lum(b)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def blend(fg, alpha, bg):
    f = [int(fg[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(bg[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join("%02x" % round(alpha * x + (1 - alpha) * y) for x, y in zip(f, b))


def tokens(css, sel):
    m = re.search(re.escape(sel) + r" \{([^}]*)\}", css)
    return dict(re.findall(r"(--[a-z0-9-]+):\s*(#[0-9A-Fa-f]{6})", m.group(1)))


class TopBar(unittest.TestCase):
    def test_bar_sheds_words_when_it_does_not_fit(self):
        js, css = read("shell.js"), read("skins.css")
        self.assertIn("rail.scrollWidth > rail.clientWidth", js)
        self.assertIn("rail.dataset.fit", js)
        self.assertIn("new ResizeObserver(fit).observe(rail)", js)
        self.assertIn("new MutationObserver(fit).observe(rail", js)
        self.assertRegex(css, r'\.rail\[data-fit\] \.hm-turnbtn > span \{ display: none; \}')
        self.assertRegex(css, r'\.rail\[data-fit="2"\] nav\.seg\.nav > \* \{[^}]*font-size: 0')
        self.assertRegex(css, r"\.rail \.picker \{ flex: 0 1 auto; min-width: 140px; \}")


class SkinCContrast(unittest.TestCase):
    def setUp(self):
        self.css = read("skins.css")
        self.light = tokens(self.css, 'html[data-skin="c"][data-mode="light"], html[data-skin="c"]')
        self.dark = tokens(self.css, 'html[data-skin="c"][data-mode="dark"]')

    def test_answers_count(self):
        self.assertIn('html[data-skin="c"][data-mode="light"] .hm-turnbtn.ans .c { background: var(--run-fg); }', self.css)
        self.assertGreaterEqual(ratio(self.light["--run-fg"], self.light["--btn-fg"]), 4.5)

    def test_stop_team(self):
        m = re.search(r'html\[data-skin="c"\]\[data-mode="light"\] \.hdr #topact \.btn\[data-act="tdown"\][^{]*\{ color: (#[0-9A-Fa-f]{6}); \}', self.css)
        self.assertTrue(m)
        self.assertGreaterEqual(ratio(m.group(1), blend("#C4361F", .1, self.light["--bg"])), 4.5)

    def test_send_key_hint_full_strength(self):
        self.assertIn('html[data-skin="c"] .btn kbd { opacity: 1; }', self.css)
        self.assertGreaterEqual(ratio(self.light["--btn"], self.light["--btn-fg"]), 4.5)
        self.assertGreaterEqual(ratio(self.dark["--btn"], self.dark["--btn-fg"]), 4.5)


class PickerFollows(unittest.TestCase):
    def test_url_sets_the_picker(self):
        html = read("team.html")
        body = html[html.index("function url() {"):]
        body = body[:body.index("\n}\n")]
        self.assertIn("D.projects.findIndex(same)", body)
        self.assertIn("toggleAttribute('selected'", body)


if __name__ == "__main__":
    unittest.main()

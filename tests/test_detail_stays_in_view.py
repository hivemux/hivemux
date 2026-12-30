"""Every list+detail screen (My turn, Answers, Config) uses one sticky-detail path: .sdgrid / .sdetail, --stick measured in JS.
Browser check: .hivemux/work/core/detail-in-view.mjs and .hivemux/work/qa/pw/detail-header-qa.mjs."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, re, unittest

T = open(os.path.join(os.path.dirname(__file__), "..", "share", "office", "team.html"), encoding="utf-8").read()


class DetailInView(unittest.TestCase):
    def test_shared_rule(self):
        m = re.search(r"\n\.sdetail \{([^}]*)\}", T)
        self.assertIn("position: sticky", m.group(1))
        self.assertIn("var(--stick", m.group(1))
        self.assertIn("var(--tail", m.group(1))
        self.assertIn("overflow: auto", m.group(1))
        self.assertIn(".sdetail.sd-stacked", T)

    def test_tall_tray_below_cannot_squeeze_the_card(self):
        # a long answers tray under the block once shrank the card to its 240px floor while the list was ~1000px tall
        m = re.search(r"\n\.sdetail \{([^}]*)\}", T).group(1)
        self.assertIn("min(var(--tail, 0px), 28vh)", m)
        self.assertNotIn("- var(--tail, 0px))", m)
        self.assertIn(".sdetail::-webkit-scrollbar", T)   # the card's own scroll bar stays visible: a scrolling card never looks cut

    def test_browser_long_card(self):
        # tests/browser/detail_long_card.mjs against a preview: HX_DETAIL_BASE=http://127.0.0.1:<port> HX_DETAIL_PROJECT=<name>
        import subprocess
        base = os.environ.get("HX_DETAIL_BASE")
        if not base:
            self.skipTest("set HX_DETAIL_BASE to a preview server to run the browser check")
        r = subprocess.run(["node", os.path.join(os.path.dirname(__file__), "browser", "detail_long_card.mjs"), base, os.environ.get("HX_DETAIL_PROJECT", "hivemux")], capture_output=True, text=True, timeout=180)
        if r.returncode == 3:
            self.skipTest(r.stdout.strip())
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_every_list_detail_screen_uses_it(self):
        for needle in ('class="tgrid sdgrid"', 'class="tdetail sdetail"', 'class="orgwrap sdgrid', 'class="card sheet3 sdetail"',
                       'class="agrid sdgrid"', 'class="card athread sdetail"'):
            self.assertIn(needle, T)

    def test_no_second_sticky_detail_path(self):
        # no other rule makes a detail panel sticky or static by itself
        for line in T.splitlines():
            if re.match(r"\s*(\.tdetail|\.tgrid > \.tdetail|\.orgwrap \.sheet3 |\.athread)\s*\{", line) or ".orgwrap .sheet3 { position" in line:
                self.assertNotIn("sticky", line)
                self.assertNotIn("position: static", line)

    def test_stacked_config_title_sticks_under_the_header(self):
        self.assertIn(".orgwrap .sheet3.sd-stacked > .shh { top: var(--stick, 0px); }", T)

    def test_header_bottom_measured_and_reveal(self):
        self.assertIn("getBoundingClientRect().bottom", T)
        self.assertIn("'--stick'", T)
        self.assertIn("window.sdReveal", T)
        self.assertGreaterEqual(T.count("sdReveal("), 3)   # used by turn, answers, config


if __name__ == "__main__":
    unittest.main()

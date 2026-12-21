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

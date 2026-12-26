import tests  # noqa: F401  guard
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OFFICE = ROOT / "share" / "office"


class HqTopBar(unittest.TestCase):
    def test_ext_tab_mac_has_own_class(self):
        js = (OFFICE / "ext.js").read_text(encoding="utf-8")
        self.assertNotIn("m.className = 'mac'", js)
        self.assertIn("ext-mac", js)

    def test_no_bare_mac_selector_in_design_css(self):
        css = (OFFICE / "design.css").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"nav\.seg\.nav \.mac\b|\.hm-more > a \.mac\b", css))

    def test_ext_tab_shows_short_name_only(self):
        js = (OFFICE / "ext.js").read_text(encoding="utf-8")
        self.assertIn("split('@').pop().split('.')[0]", js)
        self.assertIn("a.title = p.mac", js)

    def test_label_follows_page_language(self):
        js = (OFFICE / "ext.js").read_text(encoding="utf-8")
        self.assertIn("MutationObserver", js)

    def test_top_bar_hides_rail_label(self):
        html = (OFFICE / "building.html").read_text(encoding="utf-8")
        self.assertIn(".seg.nav .navlabel { display: none; }", html)

    def test_settings_segment_span_rule_skips_nav(self):
        html = (OFFICE / "building.html").read_text(encoding="utf-8")
        self.assertNotIn("\n.seg span {", html)
        self.assertIn(".seg label > span {", html)


if __name__ == "__main__":
    unittest.main()

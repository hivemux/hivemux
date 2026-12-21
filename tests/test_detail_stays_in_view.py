"""List+detail screens keep the detail in view while the page scrolls (browser check: .hivemux/work/core/detail-in-view.mjs)."""
import os, re, unittest

T = open(os.path.join(os.path.dirname(__file__), "..", "share", "office", "team.html"), encoding="utf-8").read()


class DetailInView(unittest.TestCase):
    def test_my_turn_detail_sticky(self):
        self.assertRegex(T, r"\.tgrid > \.tdetail \{[^}]*position: sticky[^}]*overflow: auto")

    def test_org_detail_sticky_uses_set_offsets(self):
        m = re.search(r"\.orgwrap \.sheet3 \{([^}]*)\}", T)
        self.assertIn("position: sticky", m.group(1))
        self.assertIn("var(--stick", m.group(1))
        self.assertNotIn("--hdrh", m.group(1))  # never set on this page

    def test_header_bottom_measured(self):
        # the sticky offset is the header's measured bottom, not a constant (the title slid under the header)
        self.assertIn("getBoundingClientRect().bottom", T)
        self.assertIn("'--stick'", T)
        self.assertRegex(T, r"\.tgrid > \.tdetail \{[^}]*top: calc\(var\(--stick[^}]*max-height: calc\(100vh - var\(--stick")


if __name__ == "__main__":
    unittest.main()

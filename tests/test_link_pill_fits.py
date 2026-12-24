"""A question card's link pill (.bq .lk) wraps and never grows past its card: at 390 wide a name plus two buttons made the My turn page scroll sideways."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, re, unittest

HTML = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "share", "office", "team.html"), encoding="utf-8").read()


def rule(sel):
    m = re.search(r"^" + re.escape(sel) + r" \{([^}]*)\}", HTML, re.M)
    assert m, sel
    return m.group(1)


class LinkPill(unittest.TestCase):
    def test_pill_wraps_and_is_capped_to_its_card(self):
        lk = rule(".bq .lk")
        self.assertIn("flex-wrap: wrap", lk)
        self.assertIn("max-width: 100%", lk)

    def test_name_shrinks_below_its_28ch_cap(self):
        lkn = rule(".bq .lk .lkn")
        self.assertIn("max-width: 28ch", lkn)
        self.assertNotIn("min(", lkn)  # a % cap does not resolve in min-content sizing
        self.assertIn("min-width: 0", lkn)


if __name__ == "__main__":
    unittest.main()

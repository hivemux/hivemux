"""The Delivered card has its own inner padding and the list's label style."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, re, unittest

CSS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "share", "office", "design.css")


class Pad(unittest.TestCase):
    def test_delivered_card_has_inner_padding(self):
        with open(CSS, encoding="utf-8") as f:
            css = f.read()
        self.assertIn("padding: 12px 16px", re.search(r"\.tsent \.srow \{[^}]*\}", css).group(0))
        self.assertIn("padding: 14px 16px 10px", re.search(r"\.tsent \.lbl \{[^}]*\}", css).group(0))


if __name__ == "__main__":
    unittest.main()

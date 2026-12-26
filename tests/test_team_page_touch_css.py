import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, re, unittest

PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "share", "office", "team.html")
with open(PAGE, encoding="utf-8") as _f:
    SRC = _f.read()


def rule(selector):
    m = re.search(r"(?m)^\s*" + re.escape(selector) + r"\s*\{([^}]*)\}", SRC)
    return m.group(1) if m else ""


class TouchCss(unittest.TestCase):
    def test_cols_grid_column_can_shrink(self):
        self.assertIn("grid-template-columns: minmax(0, 1fr)", rule(".cols"))     # an auto column grows to its widest content

    def test_touch_inputs_are_16px_so_ios_does_not_zoom(self):
        m = re.search(r"body\.hm-touch\s+select#project[^{]*\{([^}]*)\}", SRC)
        self.assertTrue(m and "font-size: 16px" in m.group(1))
        self.assertIn("textarea#goal", m.group(0).split("{")[0])

    def test_remote_class_hides_the_header_links(self):
        m = re.search(r"\.hm-remote\s+#nav\s*\{([^}]*)\}", SRC)
        self.assertTrue(m and "display: none" in m.group(1))


if __name__ == "__main__":
    unittest.main()

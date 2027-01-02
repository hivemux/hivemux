import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, re, sys, unittest
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
lo = importlib.machinery.SourceFileLoader("hmoffice_cols", os.path.join(BIN, "hivemux-office"))
O = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmoffice_cols", lo)); lo.exec_module(O)


class ColsShrink(unittest.TestCase):
    def test_served_team_page_cols_column_is_minmax_0_1fr(self):
        # the page as the office serves it: the .cols grid column must be able to shrink to the screen (an auto column grows to its widest content)
        html = O.self_contained_page().decode()
        rules = re.findall(r"(?m)^\s*\.cols\s*\{([^}]*)\}", html)
        self.assertTrue(rules)
        decl = re.sub(r"\s+", "", rules[0])
        self.assertIn("grid-template-columns:minmax(0,1fr)", decl)


if __name__ == "__main__":
    unittest.main()

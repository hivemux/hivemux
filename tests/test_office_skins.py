"""Each office skin (share/office/skins.css) fills every colour token the pages and the extensions' frames read, in light and dark;
B is dark only. The names are design.css's."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, re, unittest
OFFICE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "share", "office")
need = ["--bg", "--panel", "--soft", "--hover", "--line", "--edge", "--fg", "--fg2", "--muted", "--accent", "--run", "--run-fg", "--run-bg",
        "--wait", "--wait-fg", "--wait-bg", "--done", "--done-fg", "--done-bg", "--alert", "--btn", "--btn-fg", "--code-bg", "--code-fg", "--r1", "--r2"]


class Skins(unittest.TestCase):
    def blocks(self):
        css = open(os.path.join(OFFICE, "skins.css"), encoding="utf-8").read()
        out = {}
        for m in re.finditer(r"^([^{\n]+)\{([^}]*)\}", css, re.M):
            out.setdefault(m.group(1), set()).update(re.findall(r"(--[a-z0-9-]+):", m.group(2)))
        return out

    def test_every_skin_has_every_token_in_both_modes(self):
        b = self.blocks()
        for k in "acdg":
            light = next(v for sel, v in b.items() if sel.strip().endswith(f'html[data-skin="{k}"]'))
            dark = next(v for sel, v in b.items() if f'html[data-skin="{k}"][data-mode="dark"]' in sel)
            for n in need:
                self.assertIn(n, light, f"{k} light {n}")
                self.assertIn(n, light | dark, f"{k} dark {n}")
        dark_b = [v for sel, v in b.items() if sel.startswith('html[data-skin="b"][data-mode="dark"]')]
        self.assertTrue(dark_b and all(n in dark_b[0] for n in need))

    def test_the_extension_token_list_is_covered(self):
        ext = open(os.path.join(OFFICE, "ext.html"), encoding="utf-8").read()
        names = re.findall(r"'(--[a-z0-9-]+)'", ext[ext.index("const TOKENS"):ext.index("const tokens")])
        design = open(os.path.join(OFFICE, "design.css"), encoding="utf-8").read()
        for n in names:
            self.assertIn(n + ":", design, n)


if __name__ == "__main__":
    unittest.main()

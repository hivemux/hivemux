"""Switching project puts every scroller back at the top (user 12-29: a long My turn scrolled down, then a short project showed a blank page)."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, re, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = open(os.path.join(ROOT, "share", "office", "team.html"), encoding="utf-8").read()


class ProjectSwitchScroll(unittest.TestCase):
    def test_every_project_change_goes_through_one_path(self):
        # the only direct assignments of S.project are the shared switch and the "project is gone" fallback (which also flags the top)
        lines = [l for l in HTML.splitlines() if re.search(r"\bS\.project = (?!=)", l) and "function switchProject" not in l and "const S = " not in l]
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("S.top = true", lines[0])
        for needle in ("hmProject.onchange(p => {", "$('#project').addEventListener('change'", "pgo: b =>"):
            row = next(l for l in HTML.splitlines() if needle in l)
            self.assertIn("switchProject(", row)

    def test_the_top_is_applied_before_the_draw_not_by_a_poll(self):
        # before the draw, so what the draw places itself (chat newest message, thread end) is not zeroed again
        i = HTML.index("if (S.top) { S.top = false; scrollAllTop(); }")
        self.assertLess(i, HTML.index("render(); } else live();"))
        sw = HTML[HTML.index("function switchProject"):]
        self.assertIn("S.top = true", sw[:sw.index("\n")])
        # only a switch sets the flag, so a poll of the same project keeps its place (cb8bb63)
        self.assertEqual(len(re.findall(r"S\.top = true", HTML)), 2)

    def test_an_answer_for_the_old_project_is_dropped(self):
        load = HTML[HTML.index("async function load()"):]
        load = load[:load.index("\n}\n")]
        self.assertIn("const asked = S.project + '|' + S.ssh;", load)
        self.assertLess(load.index("if (asked !== S.project + '|' + S.ssh) return;"), load.index("D = d;"))

    def test_it_resets_the_page_the_pinned_height_and_inner_lists(self):
        body = HTML[HTML.index("function scrollAllTop()"):]
        body = body[:body.index("\n}\n")]
        self.assertIn("hmPinH('')", body)
        self.assertIn("e.scrollTop = 0", body)
        self.assertIn("querySelectorAll('#main *')", body)   # the page's lists, not a dialog's log
        self.assertIn("window.scrollTo(0, 0)", body)


if __name__ == "__main__":
    unittest.main()

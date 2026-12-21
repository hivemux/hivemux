"""HQ user bugs 12-21: popovers/panels keep their scroll and freeze the page behind, the preview panel resize follows the UI
scale, the sidebar My turn / Answers buttons open the tab for the selected project. Browser check: .hivemux/work/core/hq-scroll.mjs."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, re, unittest
OFFICE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "share", "office")
read = lambda n: open(os.path.join(OFFICE, n), encoding="utf-8").read()


class HqBugs(unittest.TestCase):
    def test_overlays_contain_scroll_and_freeze_page(self):
        css = read("design.css")
        self.assertRegex(css, r"\.hm-dd-list[^{]*\.qprev[^{]*\{ overscroll-behavior: contain; \}")
        self.assertRegex(css, r"html:has\(.*\.qprev:not\(\[hidden\]\).*\) \{ overflow: hidden; \}")

    def test_ai_panel_and_answers_at_390(self):
        css = read("design.css")
        self.assertRegex(css, r"\.aipanel, \.ailog[^{]*\{ overscroll-behavior: contain; \}")
        self.assertIn(".aipanel:not([hidden])) { overflow: hidden; }", css)
        self.assertIn(".answ { display: flex; flex-direction: column; gap: 16px; min-width: 0; max-width: 100%; }", css)
        self.assertIn(".answ .alist { width: 400px; max-width: 100%;", css)

    def test_bulk_send_hint_full_width_at_390(self):
        self.assertIn(".bbar #b-info { flex: 1 1 100%; }", read("design.css"))

    def test_panel_resize_divides_by_ui_scale(self):
        html = read("team.html")
        self.assertIn("const qpK = ", html)
        self.assertIn("innerWidth * .95 / qpK()", html)
        self.assertIn("(x0 - ev.clientX) / k", html)

    def test_panel_drag_ends_however_the_press_ends(self):
        html = read("team.html")
        for n in ("'lostpointercapture'", "if (!ev.buttons) up()", "addEventListener('blur', up)"):
            self.assertIn(n, html)

    def test_sidebar_buttons_use_selected_project(self):
        js = read("shell.js")
        self.assertIn("openTab('turn', w, 'turn', here)", js)
        self.assertIn("openTab('answers', w, 'ans', here)", js)
        self.assertRegex(js, r"here \? \{ name: cur\.name")
        self.assertNotIn("location.href = '/team';", js)


if __name__ == "__main__":
    unittest.main()

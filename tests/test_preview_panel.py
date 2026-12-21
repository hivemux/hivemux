"""The file preview panel: drag its left edge to resize (kept per browser), and Open in the browser is a server route, not window.open."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, sys, unittest
from unittest import mock

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(R, "bin"))
def rd(*p):
    with open(os.path.join(R, *p), encoding="utf-8") as f:
        return f.read()
l = importlib.machinery.SourceFileLoader("hmoffice_pp", os.path.join(R, "bin", "hivemux-office"))
O = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmoffice_pp", l)); l.exec_module(O)


class PreviewPanel(unittest.TestCase):
    def test_page_has_handle_width_memory_and_open_button(self):
        h = rd("share", "office", "team.html")
        for s in ("qpg", "hivemux-qprev-w", "QPW_MIN = 420", "* .95", "dblclick", "/team/file/open", 'data-act="qopen"'):
            self.assertIn(s, h)
        self.assertNotIn("새 탭에서 열기", h)
        self.assertNotIn("Open in a new tab", h)

    def test_handle_sits_inside_the_panel(self):
        # the panel clips what is outside it: a handle with a negative left would let the edge press hit the backdrop and close it
        h = rd("share", "office", "team.html")
        self.assertRegex(h, r"\.qprev \.qpg \{ position: absolute; left: 0;")

    def test_open_url_goes_to_the_default_app_and_only_http(self):
        with mock.patch.object(O.subprocess, "run") as run, mock.patch.object(O, "lang", return_value="en"):
            self.assertEqual(O.team_post("file/open", {"url": "file:///etc/passwd"})["ok"], False)
            run.assert_not_called()
            self.assertTrue(O.team_post("file/open", {"url": "https://example.com/a"})["ok"])
            self.assertEqual(run.call_args[0][0][1:], ["open", "https://example.com/a"])

    def test_open_file_checks_like_the_preview_then_opens_a_copy(self):
        import base64
        got = {"name": "m.html", "ctype": "text/html", "size": 1, "b64": base64.b64encode(b"<p>x").decode()}
        with mock.patch.object(O, "team_call", return_value=(True, got)), mock.patch.object(O.subprocess, "run") as run:
            r = O.team_post("file/open", {"project": "p", "path": "docs/m.html"})
            self.assertTrue(r["ok"])
            f = run.call_args[0][0][2]
            self.assertTrue(f.endswith("m.html"))
            with open(f, "rb") as fh:
                self.assertEqual(fh.read(), b"<p>x")
        with mock.patch.object(O, "team_call", return_value=(False, "outside")), mock.patch.object(O.subprocess, "run") as run:
            r = O.team_post("file/open", {"project": "p", "path": "/etc/passwd"})
            self.assertFalse(r["ok"]); run.assert_not_called()


if __name__ == "__main__":
    unittest.main()

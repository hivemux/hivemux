import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.util, os, re, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")
sys.path.insert(0, BIN)
os.environ.setdefault("HIVEMUX_LANG", "en")
spec = importlib.util.spec_from_file_location("hivemux_sidebar_view", os.path.join(BIN, "hivemux_sidebar_view.py"))
sv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sv)


def text_of(lines):
    return re.sub(r"\x1b\[[0-9;]*m", "", "".join(str(x) for x in lines))


class NoticeMark(unittest.TestCase):
    def test_mark_by_the_project_name(self):
        folder = os.path.realpath(tempfile.mkdtemp())
        items = [{"pane_id": "%1", "session_name": "proj", "@claude_state": "run", "@claude_state_at": str(int(time.time())),
                  "pane_title": "", "window_name": "w"}]
        sv.project_folder = lambda sess: folder
        sv._NOTICE_FOLDERS.clear()
        sv.hivemux_notice.load = lambda: {}
        self.assertNotIn("?", text_of(sv.render(items, "", 40, 30)[0]).split("proj")[1][:4])
        sv.hivemux_notice.load = lambda: {folder: {"ask": True, "text": "", "from": ["autopilot"]}}
        self.assertIn("proj ?", text_of(sv.render(items, "", 40, 30)[0]))
        sv.hivemux_notice.load = lambda: {folder: {"ask": False, "text": "", "from": ["autopilot"]}}
        self.assertIn("proj ◆", text_of(sv.render(items, "", 40, 30)[0]))
        sv.hivemux_notice.load = lambda: {folder: {"ask": True, "text": "", "mark": "✈", "from": ["autopilot"]}}
        self.assertIn("proj ✈?", text_of(sv.render(items, "", 40, 30)[0]))

    def test_hover_tip_shows_who_and_what_and_only_for_a_notice(self):
        folder = os.path.realpath(tempfile.mkdtemp())
        items = [{"pane_id": "%1", "session_name": "proj", "@claude_state": "run", "@claude_state_at": str(int(time.time())),
                  "pane_title": "", "window_name": "w"}]
        sv.project_folder = lambda sess: folder
        sv._NOTICE_FOLDERS.clear()
        sv.hivemux_notice.load = lambda: {folder: {"ask": True, "text": "확인할 변경 5개", "mark": "A", "label": "오토파일럿", "from": ["autopilot"]}}
        sv.TIP.update(sess="proj", y=1, x=10, at=time.time())
        try:
            out = text_of(sv.render(items, "", 40, 30)[0])
            self.assertIn("오토파일럿 asks", out)
            self.assertIn("확인할 변경 5개", out)
            self.assertNotIn("확인할 변경 5개", text_of(sv.render(items, "", 40, 30, menu=False)[0]))   # not in frames for other sidebars
            sv.hivemux_notice.load = lambda: {}
            self.assertNotIn("오토파일럿", text_of(sv.render(items, "", 40, 30)[0]))
        finally:
            sv.TIP.clear()

    def test_hover_only_on_the_name_row(self):
        items = [{"pane_id": "%1", "session_name": "proj", "@claude_state": "run", "@claude_state_at": str(int(time.time())),
                  "pane_title": "", "window_name": "w"}]
        sv.hivemux_notice.load = lambda: {}
        _, (targets, heads) = sv.render(items, "", 40, 30)
        rows = text_of_rows = [r for r in sorted(heads) if sv.name_at(heads, r, 5)]
        self.assertEqual(len(rows), 1)                  # not the band above, the line under, nor the cards
        lines = sv.render(items, "", 40, 30)[0]
        self.assertIn("proj", text_of([lines[rows[0]]]))
        self.assertIsNone(sv.name_at(heads, max(targets), 5))


if __name__ == "__main__":
    unittest.main()


class TrustWait(unittest.TestCase):
    def test_a_project_whose_claude_waits_on_the_trust_dialog_says_so(self):
        sv.hivemux_notice.load = lambda: {}
        sv.TRUST_WAIT = set()
        out = text_of(sv.render([], "", 50, 30, "", [("proj", 2, "%1")])[0])
        self.assertIn("no Claude", out)
        sv.TRUST_WAIT = {"proj"}
        out = text_of(sv.render([], "", 50, 30, "", [("proj", 2, "%1")])[0])
        self.assertIn("trust the folder", out)
        self.assertNotIn("no Claude", out)
        sv.TRUST_WAIT = set()

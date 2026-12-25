"""`hivemux team ask` writes a question the one way the Board reads it, so roles do not each invent a form."""
import unittest.mock
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, io, os, shutil, sys, tempfile, unittest
from contextlib import redirect_stdout
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmteam_ask", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_ask", l)); l.exec_module(T)


class Ask(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        os.makedirs(os.path.join(self.d, ".hivemux"))
        self.saved = (T.project, T.load, T.tmux, T.lang)
        self.addCleanup(lambda: setattr(T, "project", self.saved[0]) or setattr(T, "load", self.saved[1]) or setattr(T, "tmux", self.saved[2]) or setattr(T, "lang", self.saved[3]))
        T.project = lambda s: ("p", self.d)
        T.load = lambda d, **k: {"role": [{"id": "planner", "name": "기획"}, {"id": "dev", "name": "개발"}]}
        T.tmux = lambda *a: "1\n" if a[-1] == "#{pid}" else "planner\n"
        T.lang = lambda: "ko"

    def run_ask(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            T.ask_cmd(None, list(args))
        return open(os.path.join(self.d, ".hivemux", "questions.md"), encoding="utf-8").read()

    def test_choices_and_links_in_the_form_the_board_reads(self):
        patcher = unittest.mock.patch.dict(os.environ, {"TMUX_PANE": "%1", "TMUX": "/x,1,0"})
        patcher.start()
        self.addCleanup(patcher.stop)
        page = os.path.join(self.d, "a", "b.html")  # links must sit inside the project folder
        os.makedirs(os.path.dirname(page))
        open(page, "w").close()
        txt = self.run_ask("지금 올릴까요?", "--option", "올림 — 바로", "--option", "보류 — 나중에", "--recommend", "a", "--link", "시안|" + page)
        self.assertIn("## 기획 · ", txt)
        self.assertIn("(waiting for an answer)", txt)
        self.assertIn("(recommended) A. 올림 — 바로", txt)
        self.assertIn("\nB. 보류 — 나중에", txt)
        self.assertIn("[시안](" + page + ")", txt)

    def test_an_open_question_has_no_choices_and_two_questions_are_two_headings(self):
        txt = self.run_ask("--role", "dev", "이름을 알려 주세요")
        txt = self.run_ask("--role", "dev", "날짜는요?")
        self.assertEqual(txt.count("## 개발 · "), 2)
        self.assertNotIn("A. ", txt)

    def test_one_choice_or_a_bad_recommendation_is_refused(self):
        for args in (("q", "--option", "only one"), ("q", "--option", "a", "--option", "b", "--recommend", "C"), ()):
            with self.assertRaises(SystemExit):
                with redirect_stdout(io.StringIO()):
                    T.ask_cmd(None, ["--role", "dev", *args])


if __name__ == "__main__":
    unittest.main()

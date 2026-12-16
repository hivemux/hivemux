"""A user sees a role's open question on the Board tab and answers it: the answer is written under that question, the question is
marked answered (no longer open), and the role that asked is typed the answer; another role's question stays open."""
import importlib.machinery, importlib.util, io, os, shutil, sys, tempfile, unittest
from contextlib import redirect_stdout
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmteam_qa", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_qa", l)); l.exec_module(T)

TEAM = {"role": [{"id": "planner", "name": "기획", "lead": True}, {"id": "dev", "name": "개발", "lead": False}]}


class AnswerFromBoard(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        os.makedirs(os.path.join(self.d, ".hivemux"))
        names = ("project", "load", "panes", "prompt_free", "type_in", "lang")
        saved = {n: getattr(T, n) for n in names}
        self.addCleanup(lambda: [setattr(T, n, v) for n, v in saved.items()])
        self.typed = []
        T.project = lambda s: ("p", self.d)
        T.load = lambda d: TEAM
        T.lang = lambda: "en"
        T.panes = lambda s: [{"pane": "%1", "role": "planner", "cmd": "claude"}, {"pane": "%2", "role": "dev", "cmd": "claude"}]
        T.prompt_free = lambda p: True
        T.type_in = lambda pane, msg: self.typed.append((pane, msg))
        with open(os.path.join(self.d, ".hivemux", "questions.md"), "w", encoding="utf-8") as f:
            f.write("## 개발 · 10:00 (waiting for an answer)\nWhich name?\nA. one\nB. two\n\n"
                    "## 기획 · 10:05 (waiting for an answer)\nWhat date?\n")

    def test_answer_closes_the_question_and_reaches_the_role(self):
        qs = T.open_questions(self.d)
        self.assertEqual([q["role"] for q in qs], ["dev", "planner"])
        dev = qs[0]
        with redirect_stdout(io.StringIO()) as out:
            T.question_answer(None, [{"index": dev["i"], "head": dev["head"], "text": "B please"}])
        self.assertIn("Sent to", out.getvalue())
        self.assertEqual([q["role"] for q in T.open_questions(self.d)], ["planner"])
        txt = open(os.path.join(self.d, ".hivemux", "questions.md"), encoding="utf-8").read()
        self.assertIn("**The user's answer (team page)**: B please", txt)
        self.assertIn("(answered", txt.split("## 기획")[0])
        self.assertIn("## 기획 · 10:05 (waiting for an answer)", txt)
        self.assertEqual(len(self.typed), 1)
        self.assertEqual(self.typed[0][0], "%2")
        self.assertIn("B please", self.typed[0][1])


if __name__ == "__main__":
    unittest.main()

"""Every question has its own id: one role's questions in the same minute share a heading, and the page, the answer, Mark answered,
refresh and the roles' commands all tell them apart by the id (an older question gets a stand-in from its role, heading and text)."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, io, os, shutil, sys, tempfile, unittest
from contextlib import redirect_stdout
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(R, "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmteam_qids", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_qids", l)); l.exec_module(T)


class QuestionIds(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        os.makedirs(os.path.join(self.d, ".hivemux"))
        saved = {n: getattr(T, n) for n in ("project", "load", "tmux", "lang", "send_msg", "panes", "prompt_free")}
        self.addCleanup(lambda: [setattr(T, n, v) for n, v in saved.items()])
        self.sent = []
        T.project = lambda s: ("p", self.d)
        T.load = lambda d: {"role": [{"id": "lead", "name": "리더", "lead": True}, {"id": "plan", "name": "기획"}]}
        T.tmux = lambda *a: ""
        T.lang = lambda: "ko"
        T.send_msg = lambda s, to, text, frm="", kind="action": self.sent.append((to, text)) or (1, True)

    def ask(self, q):
        with redirect_stdout(io.StringIO()):
            T.ask_cmd(None, [q, "--role", "plan", "--again"])

    def mark(self, *args):
        with redirect_stdout(io.StringIO()):
            T.ask_cmd(None, list(args))

    def test_same_minute_questions_get_different_ids(self):
        for n in (367, 368, 369):
            self.ask(f"PR {n} 합칠까요?")
        qs = T.open_questions(self.d)
        self.assertEqual(len({q["id"] for q in qs}), 3)

    def test_old_questions_without_an_id_still_differ_and_stay_put(self):
        p = os.path.join(self.d, ".hivemux", "questions.md")
        with open(p, "w", encoding="utf-8") as f:
            f.write("## 기획 · 16:52 (waiting for an answer)\nPR 367?\n\n## 기획 · 16:52 (waiting for an answer)\nPR 368?\n\n## 기획 · 16:52 (waiting for an answer)\nPR 368?\n")
        a = [q["id"] for q in T.open_questions(self.d)]
        self.assertEqual(len(set(a)), 3)
        self.assertEqual(a, [q["id"] for q in T.open_questions(self.d)])

    def test_mark_by_id_hits_one_card_and_the_id_survives_an_update(self):
        for n in (367, 368, 369):
            self.ask(f"PR {n} 합칠까요?")
        qs = T.open_questions(self.d)
        mid = qs[1]["id"]
        self.mark("--checked", mid)
        self.assertEqual([bool(q.get("checked")) for q in T.open_questions(self.d)], [False, True, False])
        self.mark("PR 368 새 질문", "--role", "plan", "--update", mid, "--changed", "x")
        after = T.open_questions(self.d)
        self.assertEqual([q["id"] for q in after], [q["id"] for q in qs])
        self.assertIn("새 질문", after[1]["body"])
        self.mark("--withdraw", mid, "필요 없음")
        self.assertEqual([q["id"] for q in T.open_questions(self.d)], [qs[0]["id"], qs[2]["id"]])

    def test_old_question_keeps_its_id_through_an_update(self):
        p = os.path.join(self.d, ".hivemux", "questions.md")
        with open(p, "w", encoding="utf-8") as f:
            f.write("## 기획 · 16:52 (waiting for an answer)\nPR 367?\n\n## 기획 · 16:52 (waiting for an answer)\nPR 368?\n")
        old = [q["id"] for q in T.open_questions(self.d)]
        self.mark("PR 368 바뀜", "--role", "plan", "--update", old[1])
        self.assertEqual([q["id"] for q in T.open_questions(self.d)], old)

    def test_mark_answered_and_refresh_by_id(self):
        for n in (1, 2):
            self.ask(f"질문 {n}")
        qs = T.open_questions(self.d)
        T.question_done(None, qs[1]["i"], qs[1]["head"], qs[1]["id"])
        self.assertEqual([q["id"] for q in T.open_questions(self.d)], [qs[0]["id"]])
        T.question_refresh(None, [qs[0]["id"]])
        self.assertTrue(T.open_questions(self.d)[0].get("refreshing"))

    def test_page_uses_the_id_as_the_key(self):
        with open(os.path.join(R, "share", "office", "team.html"), encoding="utf-8") as f:
            h = f.read()
        self.assertIn("const qKey = q => q.id ||", h)


if __name__ == "__main__":
    unittest.main()

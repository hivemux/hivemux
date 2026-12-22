"""Question refresh: a role checks its open questions against the situation now and keeps (--checked), rewrites in the same card
(--update) or withdraws with a reason (--withdraw); one message per role; the daily pass takes only questions open over a day."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, io, os, shutil, sys, tempfile, time, unittest
from contextlib import redirect_stdout
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmteam_qrefresh", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_qrefresh", l)); l.exec_module(T)


class QuestionRefresh(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        os.makedirs(os.path.join(self.d, ".hivemux"))
        names = ("project", "load", "tmux", "lang", "send_msg")
        saved = {n: getattr(T, n) for n in names}
        self.addCleanup(lambda: [setattr(T, n, v) for n, v in saved.items()])
        self.sent = []
        T.project = lambda s: ("p", self.d)
        T.load = lambda d: {"role": [{"id": "lead", "name": "리더", "lead": True}, {"id": "dev", "name": "개발"}, {"id": "qa", "name": "QA"}]}
        T.tmux = lambda *a: ""
        T.lang = lambda: "ko"
        T.send_msg = lambda s, to, text, frm="", kind="action": self.sent.append((to, text)) or (1, True)

    def ask(self, role, q, *a):
        with redirect_stdout(io.StringIO()):
            T.ask_cmd(None, [q, "--role", role, "--again", *a])

    def mark(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            T.ask_cmd(None, list(args))
        return out.getvalue()

    def qs(self):
        return T.open_questions(self.d)

    def test_refresh_is_one_message_per_role_and_marks_the_cards(self):
        self.ask("dev", "PR 130 합칠까요?", "--option", "예 — 끝남", "--option", "아니오 — 더")
        self.ask("dev", "다른 질문")
        self.ask("qa", "QA 질문")
        T.question_refresh(None)
        self.assertEqual(sorted(t for t, _ in self.sent), ["dev", "qa"])
        self.assertTrue(all(q.get("refreshing") for q in self.qs()))
        self.assertNotIn("hx", self.qs()[0]["body"])

    def test_update_keeps_the_key_and_withdraw_goes_to_past_with_the_reason(self):
        self.ask("dev", "처음 질문", "--option", "예 — a", "--option", "아니오 — b")
        head = self.qs()[0]["head"]
        self.mark("새 질문", "--option", "하나 — x", "--option", "둘 — y", "--update", head, "--changed", "선택지가 바뀜")
        q = self.qs()[0]
        self.assertEqual(q["head"], head)                   # same card, same key
        self.assertIn("새 질문", q["body"])
        self.assertEqual(q["changed"], "선택지가 바뀜")
        self.mark("--checked", head)
        self.assertTrue(self.qs()[0]["checked"])
        self.mark("--withdraw", head, "PR #130 이미 합쳐짐")
        self.assertEqual(self.qs(), [])
        past = T.past_questions(self.d)
        self.assertEqual(past[0]["withdrawn"], "PR #130 이미 합쳐짐")

    def test_daily_pass_takes_only_questions_open_over_a_day_once_a_day(self):
        self.ask("dev", "오래된 질문")
        self.ask("qa", "새 질문")
        path = os.path.join(self.d, ".hivemux", "questions.md")
        old = int(time.time()) - 2 * 86400
        txt = open(path, encoding="utf-8").read()
        first = txt.index("<!--hx asked=")
        end = txt.index("-->", first)
        open(path, "w", encoding="utf-8").write(txt[:first] + f"<!--hx asked={old}" + txt[end:])
        real = T.time.localtime
        T.time.localtime = lambda *a: real(time.mktime((2026, 12, 21, 9, 0, 0, 0, 0, -1)))
        self.addCleanup(setattr, T.time, "localtime", real)
        T.question_refresh(None, auto=True)
        self.assertEqual([t for t, _ in self.sent], ["dev"])
        self.sent.clear()
        T.question_refresh(None, auto=True)                 # the same day: nothing more
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()

"""Answers tab data: an answer keeps its line breaks (lists, code), past answers come in full and can be reopened,
and the office counts answers apart from My turn."""
import unittest.mock
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, io, os, shutil, sys, tempfile, unittest
from contextlib import redirect_stdout
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmteam_answers", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_answers", l)); l.exec_module(T)


class Answers(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        os.makedirs(os.path.join(self.d, ".hivemux"))
        names = ("project", "load", "tmux", "lang", "panes", "prompt_free", "type_in")
        saved = {n: getattr(T, n) for n in names}
        self.addCleanup(lambda: [setattr(T, n, v) for n, v in saved.items()])
        self.typed = []
        T.project = lambda s: ("p", self.d)
        T.load = lambda d, **k: {"role": [{"id": "lead", "name": "리더", "lead": True}, {"id": "dev", "name": "개발"}]}
        T.tmux = lambda *a: "1\n" if a[-1] == "#{pid}" else "dev\n"
        T.lang = lambda: "ko"
        T.panes = lambda s: [{"role": "dev", "pane": "%2", "cmd": "claude"}]
        T.prompt_free = lambda p: True
        T.type_in = lambda p, m: self.typed.append((p, m))
        patcher = unittest.mock.patch.dict(os.environ, {"TMUX_PANE": "%2", "TMUX": "/x,1,0"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def say(self, fn, *a):
        with redirect_stdout(io.StringIO()):
            fn(*a)

    def test_line_breaks_are_kept_and_the_pane_gets_one_line(self):
        self.say(T.reply_cmd, None, ["원인은?", "**찾았습니다.**\n\n- 하나   \n- 둘\n\n\n\n```\nnpm run x\n```"])
        a = T.answers_list(self.d)[0]
        self.assertEqual(a["thread"][1]["text"], "**찾았습니다.**\n\n- 하나\n- 둘\n\n```\nnpm run x\n```")
        self.assertEqual(a["name"], "개발")
        self.say(T.reply_ask, None, a["id"], "지우기 전에\n먼저 보여 줘")
        self.assertEqual(T.answers_list(self.d)[0]["thread"][-1]["text"], "지우기 전에\n먼저 보여 줘")
        self.assertNotIn("\n", self.typed[0][1])

    def test_past_answers_come_in_full_and_reopen(self):
        self.say(T.reply_cmd, None, ["q1", "a1"])
        rid = T.answers_list(self.d)[0]["id"]
        self.say(T.reply_cmd, None, ["--to", rid, "a2"])
        self.say(T.reply_done, None, rid)
        self.assertEqual(T.answers_list(self.d), [])
        past = T.answers_list(self.d, past=True)
        self.assertEqual([m["text"] for m in past[0]["thread"]], ["q1", "a1", "a2"])
        self.assertTrue(past[0]["done_at"])
        self.say(T.reply_reopen, None, rid)
        self.assertEqual(T.answers_list(self.d)[0]["id"], rid)
        self.assertEqual(T.answers_list(self.d, past=True), [])
        with self.assertRaises(SystemExit):
            self.say(T.reply_reopen, None, rid)        # open already

    def test_done_answers_stay_30_days_at_most_200_open_ones_always(self):
        now, day = int(T.time.time()), 86400
        old = [{"id": f"o{i}", "state": "done", "done_at": now - 31 * day, "thread": []} for i in range(3)]
        done = [{"id": f"d{i}", "state": "done", "done_at": now - day + i, "thread": []} for i in range(T.REPLY_KEEP)]
        opn = [{"id": f"n{i}", "state": "open", "at": now - 90 * day, "thread": []} for i in range(5)]
        T._replies_put(self.d, {"items": opn + old + done})
        ids = [i["id"] for i in T._replies(self.d)["items"]]
        self.assertEqual(T.REPLY_DAYS, 30)
        self.assertEqual(len(ids), T.REPLY_KEEP)
        self.assertEqual(ids[:5], [f"n{i}" for i in range(5)])          # open ones never go
        self.assertNotIn("o0", ids)                                       # past 30 days
        self.assertNotIn("d0", ids)                                       # oldest done over the cap
        self.assertIn(f"d{T.REPLY_KEEP - 1}", ids)

    def test_past_answers_list_cuts_at_30_days(self):
        now = int(T.time.time())
        T._put(T.replies_path(self.d), T.json.dumps({"items": [{"id": "x", "role": "dev", "state": "done", "done_at": now - 31 * 86400, "thread": []},
                                                               {"id": "y", "role": "dev", "state": "done", "done_at": now - 29 * 86400, "thread": []}]}))
        self.assertEqual([a["id"] for a in T.answers_list(self.d, past=True)], ["y"])


class PastQuestions(unittest.TestCase):
    """My turn's 지난 것 lists answered questions (answers have their own tab), lead 12-19"""
    def test_answered_stamps_read_in_both_languages(self):
        now = T.time.mktime((2026, 12, 19, 12, 0, 0, 0, 0, -1))
        at = T.answered_at("## 리드 · 15:18 (답변함 · 12월 17일 15:39)", now)
        self.assertEqual(T.time.localtime(at)[:5], (2026, 12, 17, 15, 39))
        self.assertEqual(T.time.localtime(T.answered_at("## lead · 1 (answered · Dec 18 09:05)", now))[:5], (2026, 12, 18, 9, 5))
        self.assertEqual(T.time.localtime(T.answered_at("## lead · (answered · Dec 30 09:05)", now))[0], 2025)   # ahead: last year
        self.assertIsNone(T.answered_at("## 리드 · 15:53 (answered)", now))
        self.assertIsNone(T.answered_at("## 리드 · 15:53 (답변 받음)", now))

    def test_past_lists_answered_questions_of_the_last_7_days(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        os.makedirs(os.path.join(d, ".hivemux"))
        today = T.time.strftime("%m월 %d일 %H:%M").lstrip("0")
        long_ago = T.time.strftime("%m월 %d일 %H:%M", T.time.localtime(T.time.time() - 20 * 86400))
        open(os.path.join(d, ".hivemux", "questions.md"), "w").write(
            f"## 개발 · 1 (답변함 · {today})\n배포할까요?\n- **사용자 답 (팀 화면)**: 네\n\n"
            f"## 개발 · 2 (답변함 · {long_ago})\n옛 질문\n\n## 개발 · 3 (답을 기다림)\n열린 질문\n\n## 리드 · 4 (answered)\n손으로\n")
        team = {"role": [{"id": "lead", "name": "리더", "lead": True}, {"id": "dev", "name": "개발"}]}
        got = T.past_questions(d, team)
        self.assertEqual([(q["role"], q["body"]) for q in got], [("dev", "배포할까요?\n- **사용자 답 (팀 화면)**: 네")])

    def test_roles_are_told_to_stamp_the_answered_heading_qa_12_19(self):
        src = open(os.path.join(BIN, "hivemux-team"), encoding="utf-8").read()
        self.assertIn("to (answered · <the time now as Dec 19 15:39>)", src)
        self.assertIsNotNone(T.answered_at("## 개발 · 1 (answered · Dec 19 15:39)"))

    def test_team_page_sends_past_questions_not_replies(self):
        src = open(os.path.join(BIN, "hivemux-team"), encoding="utf-8").read()
        self.assertIn('"past": past_questions(folder, team)', src)
        self.assertNotIn("def past_replies", src)


class OfficeCounts(unittest.TestCase):
    def test_my_turn_counts_questions_and_answers_count_apart(self):
        lo = importlib.machinery.SourceFileLoader("hmoffice_answers", os.path.join(BIN, "hivemux-office"))
        O = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmoffice_answers", lo)); lo.exec_module(O)
        saved = (O.teams.open_questions, O.teams.open_replies)
        self.addCleanup(lambda: (setattr(O.teams, "open_questions", saved[0]), setattr(O.teams, "open_replies", saved[1])))
        O.teams.open_questions = lambda f: [1, 2]
        O.teams.open_replies = lambda f: [1, 2, 3]
        self.assertEqual(O.my_turn("/x"), 2)
        self.assertEqual(O.my_answers("/x"), 3)


if __name__ == "__main__":
    unittest.main()

"""Answers tab data: an answer keeps its line breaks (lists, code), past answers come in full and can be reopened,
and the office counts answers apart from My turn."""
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
        T.load = lambda d: {"role": [{"id": "lead", "name": "리더", "lead": True}, {"id": "dev", "name": "개발"}]}
        T.tmux = lambda *a: "dev\n"
        T.lang = lambda: "ko"
        T.panes = lambda s: [{"role": "dev", "pane": "%2", "cmd": "claude"}]
        T.prompt_free = lambda p: True
        T.type_in = lambda p, m: self.typed.append((p, m))
        os.environ["TMUX_PANE"] = "%2"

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

"""`hivemux team reply` keeps the answer to what the user asked on the Board until they mark it read; a follow-up joins the thread."""
import importlib.machinery, importlib.util, io, os, shutil, sys, tempfile, unittest
from contextlib import redirect_stdout
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmteam_reply", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_reply", l)); l.exec_module(T)


class Reply(unittest.TestCase):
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
        T.tmux = lambda *a: "lead\n"
        T.lang = lambda: "ko"
        T.panes = lambda s: [{"role": "lead", "pane": "%1", "cmd": "claude"}]
        T.prompt_free = lambda p: True
        T.type_in = lambda p, m: self.typed.append((p, m))
        os.environ["TMUX_PANE"] = "%1"

    def say(self, fn, *a):
        with redirect_stdout(io.StringIO()):
            fn(*a)

    def test_answer_stays_until_marked_read_and_follow_ups_stack(self):
        self.say(T.reply_cmd, None, ["배포 됐어?", "네, 12시에 나갔습니다"])
        got = T.open_replies(self.d)
        self.assertEqual(len(got), 1)
        self.assertEqual([m["who"] for m in got[0]["thread"]], ["user", "role"])
        rid = got[0]["id"]
        self.say(T.reply_ask, None, rid, "롤백은?")
        self.assertIn(f"[reply {rid}]", self.typed[0][1])
        self.say(T.reply_cmd, None, ["--to", rid, "롤백은 필요 없습니다"])
        self.assertEqual([m["who"] for m in T.open_replies(self.d)[0]["thread"]], ["user", "role", "user", "role"])
        self.say(T.reply_done, None, rid)
        self.assertEqual(T.open_replies(self.d), [])

    def test_a_follow_up_is_refused_when_the_role_is_busy(self):
        self.say(T.reply_cmd, None, ["q", "a"])
        rid = T.open_replies(self.d)[0]["id"]
        T.prompt_free = lambda p: False
        with self.assertRaises(SystemExit):
            self.say(T.reply_ask, None, rid, "more")
        self.assertEqual(len(T.open_replies(self.d)[0]["thread"]), 2)
        self.assertEqual(self.typed, [])

    def test_bad_usage_is_refused(self):
        for args in ([], ["only one"], ["--to", "x", "a", "b"]):
            with self.assertRaises(SystemExit):
                self.say(T.reply_cmd, None, args)


if __name__ == "__main__":
    unittest.main()

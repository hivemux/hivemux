"""`hivemux team reply` keeps the answer to what the user asked on the Board until they mark it read; a follow-up joins the thread."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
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
        names = ("project", "load", "tmux", "lang", "panes", "prompt_free", "type_in", "last_answer")
        saved = {n: getattr(T, n) for n in names}
        self.addCleanup(lambda: [setattr(T, n, v) for n, v in saved.items()])
        self.typed = []
        T.project = lambda s: ("p", self.d)
        T.load = lambda d, **k: {"role": [{"id": "lead", "name": "리더", "lead": True}, {"id": "dev", "name": "개발"}]}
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

    def keep(self, opts, lead=True, answer="네, 12시에 나갔습니다", rid="lead"):
        opts = dict(opts)

        def fake_tmux(*a):
            if a[0] == "show":
                return opts.get(a[-1], "") + "\n"
            if a[0] == "set" and "-pu" in a:
                opts.pop(a[-1], None)
            return ""
        T.tmux = fake_tmux
        T.last_answer = lambda t: answer
        T.keep_answer("%1", self.d, {"id": rid, "lead": lead}, "/x")
        return opts

    def test_the_leads_answer_is_kept_without_being_told_to(self):
        opts = self.keep({"@hivemux-lastq": "배포 됐어?", "@hivemux-lastq-at": "100"})
        got = T.open_replies(self.d)
        self.assertEqual([m["text"] for m in got[0]["thread"]], ["배포 됐어?", "네, 12시에 나갔습니다"])
        self.assertTrue(got[0]["auto"])
        self.assertNotIn("@hivemux-lastq", opts)           # one prompt, one answer

    def test_every_roles_answer_is_kept_lead_12_19(self):
        self.keep({"@hivemux-lastq": "테스트 다 돌았어?", "@hivemux-lastq-at": "100"}, lead=False, rid="dev")
        got = T.open_replies(self.d)
        self.assertEqual((got[0]["role"], got[0]["thread"][0]["text"]), ("dev", "테스트 다 돌았어?"))

    def test_nothing_is_kept_for_empty_answers_or_no_prompt(self):
        self.keep({"@hivemux-lastq": "q", "@hivemux-lastq-at": "100"}, answer="")
        self.keep({})
        self.assertEqual(T.open_replies(self.d), [])

    def test_a_nod_and_a_short_reply_is_no_card(self):
        self.keep({"@hivemux-lastq": "오케 .", "@hivemux-lastq-at": "100"}, answer="네, 이어 하겠습니다.")
        self.keep({"@hivemux-lastq": "로긴 완료", "@hivemux-lastq-at": "100"}, answer="고맙습니다. 이어 갑니다.")
        self.assertEqual(T.open_replies(self.d), [])
        self.keep({"@hivemux-lastq": "지금 상황 보고해", "@hivemux-lastq-at": "100"}, answer="상황: " + "가" * 400)
        self.assertEqual(len(T.open_replies(self.d)), 1)        # a long answer is kept

    def test_a_turn_the_lead_kept_itself_is_not_kept_twice(self):
        self.say(T.reply_cmd, None, ["배포 됐어?", "네"])
        self.keep({"@hivemux-lastq": "배포 됐어?", "@hivemux-lastq-at": "0"})
        self.assertEqual(len(T.open_replies(self.d)), 1)


if __name__ == "__main__":
    unittest.main()

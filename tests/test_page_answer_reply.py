"""A role's reply to an answer typed on the team page is kept on the Answers tab (as for anything the user types); a teammate's [m<id>] message never is."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, json, os, shutil, sys, tempfile, unittest
from unittest import mock
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmteam_par", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_par", l)); l.exec_module(T)
import hivemux_inbox

ANSWER = "[m1a2] from user: " + T.PAGE_ANSWER_HEAD + "[개발(앱) · 14:10 · “봇 이름은?”] 그러면 acme-bot 이라 해야 하나요?"


class PageAnswer(unittest.TestCase):
    def setUp(self):
        self.d, self.d2 = tempfile.mkdtemp(), tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.addCleanup(shutil.rmtree, self.d2, True)
        self.opts = {}                                       # the pane's tmux options
        names = ("tmux", "role_of", "was_typed", "log_prompt", "last_answer")
        saved = {n: getattr(T, n) for n in names}
        self.addCleanup(lambda: [setattr(T, n, v) for n, v in saved.items()])

        def tmux(*a):
            if a[0] == "show":
                return self.opts.get(a[-1], "") + "\n"
            if a[0] == "set" and "-pu" in a:
                self.opts.pop(a[-1], None)
            elif a[0] == "set":
                self.opts[a[-2]] = a[-1]
            return ""
        T.tmux = tmux
        T.role_of = lambda pane: ("s", self.d, {}, {"id": "dev", "lead": False})
        T.was_typed = lambda pane, text: True                # hivemux typed it
        T.log_prompt = lambda *a: None

    def stop(self, answer="네, 이름을 정해 주세요. 끝나면 '완료' 라고 말씀해 주세요."):
        T.last_answer = lambda t: answer
        T.keep_answer("%1", self.d, {"id": "dev", "lead": False}, "/x")
        return T.open_replies(self.d)

    def test_reply_to_a_page_answer_is_kept_with_the_page_text(self):
        T.on_prompt("%1", ANSWER)
        got = self.stop()
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["role"], "dev")
        self.assertIn("acme-bot", got[0]["thread"][0]["text"])
        self.assertIn("봇 이름은?", got[0]["thread"][0]["text"])
        self.assertEqual(got[0]["thread"][1]["who"], "role")

    def test_a_long_answer_delivered_as_a_file_is_read_from_it(self):
        ib = hivemux_inbox.Inbox(self.d)
        mid = ib.send("dev", "user", T.PAGE_ANSWER_HEAD + "[Q] " + "가나다 " * 200)
        T.on_prompt("%1", f"[m{mid}] from user: read {ib.path('dev', mid, 'msg')}")
        got = self.stop()
        self.assertEqual(len(got), 1)
        self.assertIn("가나다", got[0]["thread"][0]["text"])

    def ride(self, bodies):
        """Messages held while the role was busy, typed as one turn (the newest, the older ones riding on it)"""
        ib = hivemux_inbox.Inbox(self.d)
        for i, b in enumerate(bodies):
            ib.send("dev", "user", b, at=1000 + i)
        typed = []
        ib.deliver("dev", lambda role, txt: typed.append(txt) or True, now=2000)
        self.assertEqual(len(typed), 1)
        T.on_prompt("%1", typed[0])
        return self.stop()

    def test_answers_riding_on_one_turn_are_kept_one_card_each_with_their_full_text(self):
        H = T.PAGE_ANSWER_HEAD
        short = H + "[Q1?] the bee icon"
        long_ = H + "[Q2?] " + " ".join("w%03d" % i for i in range(80))
        wake = "(hivemux team page) The user's answer does not look handled yet. Read the line in questions.md and carry on."
        for bodies, texts in (([short, long_], ("bee icon", "w079")), ([short, H + "[Q3?] serif"], ("bee icon", "serif")), ([short, wake], ("bee icon",))):
            with self.subTest(bodies=[b[:30] for b in bodies]):
                self.opts.clear()
                shutil.rmtree(os.path.join(self.d, ".hivemux"), True)
                got = self.ride(bodies)
                self.assertEqual(len(got), len(texts))
                joined = " ".join(g["thread"][0]["text"] for g in got)
                for t in texts:
                    self.assertIn(t, joined)
                self.assertNotIn("also read", joined)

    def test_a_file_outside_the_roles_inbox_is_not_read(self):
        other = os.path.join(self.d2, "x.msg")
        open(other, "w").write("from: user\n---\n" + T.PAGE_ANSWER_HEAD + "[Q] secret")
        T.on_prompt("%1", f"[m1] from user: read {other}")
        self.assertEqual(self.stop(), [])

    def test_role_that_ran_team_reply_is_not_kept_twice(self):
        T.on_prompt("%1", ANSWER)
        self.opts["@hivemux-lastq-at"] = "100"
        T.last_answer = lambda t: "x" * 400
        os.makedirs(os.path.join(self.d, ".hivemux"), exist_ok=True)
        json.dump({"items": [{"id": "r1", "role": "dev", "at": 200, "state": "open", "thread": []}]}, open(os.path.join(self.d, ".hivemux", "replies.json"), "w"))
        T.keep_answer("%1", self.d, {"id": "dev", "lead": False}, "/x")
        self.assertEqual(len(T.open_replies(self.d)), 1)

    def test_an_earlier_auto_card_of_the_same_second_does_not_block_the_next_turn(self):
        T.on_prompt("%1", ANSWER)
        self.opts["@hivemux-lastq-at"] = "100"
        T.last_answer = lambda t: "x" * 400
        os.makedirs(os.path.join(self.d, ".hivemux"), exist_ok=True)
        json.dump({"items": [{"id": "r1", "role": "dev", "at": 200, "state": "open", "auto": True, "thread": []}]}, open(os.path.join(self.d, ".hivemux", "replies.json"), "w"))
        T.keep_answer("%1", self.d, {"id": "dev", "lead": False}, "/x")
        self.assertEqual(len(T.open_replies(self.d)), 2)

    def test_teammate_diet_and_wake_pointer_keep_nothing(self):
        for text in ("[m1a2] from dev2: read /x/y.msg", "[m1a3] from lead: please look", "[m1a4] from user: (hivemux team page) The user's answer does not look handled yet. Read it",
                     "(hivemux diet) write your notes"):
            self.opts.clear()
            T.was_typed = lambda pane, t: False               # even when the typed mark was lost
            T.on_prompt("%1", text)
            self.assertNotIn("@hivemux-lastq", self.opts, text)
        self.assertEqual(self.stop(), [])

    def test_two_teams_only_the_answering_one_changes(self):
        T.on_prompt("%1", ANSWER)
        self.stop()
        self.assertEqual(T.open_replies(self.d2), [])


if __name__ == "__main__":
    unittest.main()

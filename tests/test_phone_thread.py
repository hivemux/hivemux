"""A phone message to the lead opens a thread on the Chat tab; the lead turn it starts is kept in that thread (never another team's)"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, shutil, sys, tempfile, unittest
from unittest import mock
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmteam_pt", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_pt", l)); l.exec_module(T)
import hivemux_inbox

LEAD = {"id": "lead", "lead": True}


class PhoneThread(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.f = {s: os.path.join(self.root, s) for s in ("A", "B")}
        for f in self.f.values():
            os.makedirs(f)
        self.opts = {}                                       # the lead pane's tmux options
        self.pane_of = "A"
        self.typed = []

        def tmux(*a):
            if a[0] == "show":
                return self.opts.get(a[-1], "") + "\n"
            if a[0] == "set" and "-pu" in a:
                self.opts.pop(a[-1], None)
            elif a[0] == "set":
                self.opts[a[-2]] = a[-1]
            return ""

        def type_in(pane, text, free=False):
            self.typed.append(text)
            return True
        for p in (mock.patch.object(T, "project", side_effect=lambda s: (s, self.f[s])),
                  mock.patch.object(T, "load", side_effect=lambda d: {"role": [LEAD]}),
                  mock.patch.object(T, "team_dir", side_effect=lambda f: f),
                  mock.patch.object(T, "panes", side_effect=lambda s: [{"role": "lead", "cmd": "claude", "pane": "%" + s}]),
                  mock.patch.object(T, "type_in", side_effect=type_in),
                  mock.patch.object(T, "inbox_kick"), mock.patch.object(T, "tmux", side_effect=tmux),
                  mock.patch.object(T, "role_of", side_effect=lambda pane: (self.pane_of, self.f[self.pane_of], {}, LEAD)),
                  mock.patch.object(T, "was_typed", side_effect=lambda pane, t: True),       # hivemux typed it
                  mock.patch.object(T, "log_prompt")):
            p.start()
            self.addCleanup(p.stop)

    def turn(self, answer="네, 작업 중입니다. 곧 끝납니다."):
        """The pane's turn: the typed text reaches on_prompt, then the Stop hook keeps the answer"""
        T.on_prompt("%" + self.pane_of, self.typed[-1])
        T.last_answer = lambda t: answer
        T.keep_answer("%" + self.pane_of, self.f[self.pane_of], LEAD, "/x")

    def test_message_opens_a_thread_and_the_lead_answer_joins_it(self):
        r = T.lead_message("A", "상태가 어때요?")
        got = T.open_replies(self.f["A"])
        self.assertEqual(len(got), 1)
        self.assertEqual(r["thread"], got[0]["id"])
        self.assertEqual((got[0]["thread"][0]["who"], got[0]["thread"][0]["via"]), ("user", "phone"))
        self.turn()
        got = T.open_replies(self.f["A"])
        self.assertEqual(len(got), 1)
        self.assertEqual([e["who"] for e in got[0]["thread"]], ["user", "role"])
        self.assertIn("작업 중", got[0]["thread"][1]["text"])

    def test_a_short_nod_answer_is_kept_too(self):
        T.lead_message("A", "ok")
        self.turn("네.")
        self.assertEqual([e["who"] for e in T.open_replies(self.f["A"])[0]["thread"]], ["user", "role"])

    def test_a_reply_joins_the_same_thread(self):
        rid = T.lead_message("A", "첫 질문")["thread"]
        self.turn()
        T.lead_message("A", "그럼 둘째는요?", to=rid)
        self.turn("둘째도 됩니다.")
        got = T.open_replies(self.f["A"])
        self.assertEqual(len(got), 1)
        self.assertEqual([e["who"] for e in got[0]["thread"]], ["user", "role", "user", "role"])

    def test_two_teams_a_message_to_a_never_lands_in_b(self):
        T.lead_message("A", "A 에게")
        T.lead_message("B", "B 에게")
        self.pane_of = "B"
        T.on_prompt("%B", self.typed[-1])          # B's lead began from B's message only
        T.last_answer = lambda t: "B 의 답입니다. 곧 끝납니다."
        T.keep_answer("%B", self.f["B"], LEAD, "/x")
        a, b = T.open_replies(self.f["A"]), T.open_replies(self.f["B"])
        self.assertEqual([e["who"] for e in a[0]["thread"]], ["user"])
        self.assertEqual([e["who"] for e in b[0]["thread"]], ["user", "role"])
        self.assertNotIn("B 의 답", str(a))

    def test_an_id_from_the_other_team_adds_nothing(self):
        T.lead_message("A", "먼저")
        rid_a = T.lead_message("A", "A 에게")["thread"]
        T.lead_message("B", "B 에게")
        self.assertEqual(len(T.open_replies(self.f["B"])), 1)
        T.lead_message("B", "끼어들기", to=rid_a)       # A's thread id sent to B: a new thread in B, A's thread untouched
        self.assertEqual(len(T.open_replies(self.f["A"])[0]["thread"]), 1)
        self.assertEqual(len(T.open_replies(self.f["B"])), 2)

    def test_lead_that_ran_team_reply_is_not_kept_twice(self):
        rid = T.lead_message("A", "질문")["thread"]
        T.on_prompt("%A", self.typed[-1])
        self.opts["@hivemux-lastq-at"] = "1"
        T.reply_cmd("A", ["--to", rid, "직접 남긴 답"])
        T.last_answer = lambda t: "창에 쓴 답입니다. 곧 끝납니다."
        T.keep_answer("%A", self.f["A"], LEAD, "/x")
        thread = T.open_replies(self.f["A"])[0]["thread"]
        self.assertEqual([e["who"] for e in thread], ["user", "role"])
        self.assertIn("직접", thread[1]["text"])

    def test_messages_riding_on_one_turn_all_get_the_answer(self):
        T.send_msg = T.send_msg           # real send into the inbox; the lead is busy, so they ride on one turn
        with mock.patch.object(T, "type_in", return_value=False):
            r1 = T.lead_message("A", "하나")
            r2 = T.lead_message("A", "둘")
        ib = hivemux_inbox.Inbox(self.f["A"])
        typed = []
        ib.deliver("lead", lambda role, txt: typed.append(txt) or True, now=int(__import__("time").time()) + 5)
        self.assertEqual(len(typed), 1)
        T.on_prompt("%A", typed[0])
        T.last_answer = lambda t: "둘 다 확인했습니다. 곧 끝납니다."
        T.keep_answer("%A", self.f["A"], LEAD, "/x")
        got = T.open_replies(self.f["A"])
        self.assertEqual(len(got), 2)
        self.assertTrue(all([e["who"] for e in g["thread"]] == ["user", "role"] for g in got), got)

    def test_a_turn_that_ends_before_lead_message_returns_still_lands(self):
        # a resting lead takes the message at once and a short turn can reach Stop before the call is back
        def type_in(pane, text, free=False):
            self.typed.append(text)
            self.turn("바로 끝난 답입니다. 곧 이어집니다.")
            return True
        with mock.patch.object(T, "type_in", side_effect=type_in):
            T.lead_message("A", "짧은 일")
        self.assertEqual([e["who"] for e in T.open_replies(self.f["A"])[0]["thread"]], ["user", "role"])

    def test_a_phone_message_riding_on_another_senders_turn_is_answered_too(self):
        with mock.patch.object(T, "type_in", return_value=False):          # the lead is busy: it waits
            T.lead_message("A", "폰에서 물어요")
        ib = hivemux_inbox.Inbox(self.f["A"])
        phone = ib.message("lead", ib.ids("lead")[0])
        qa = ib.message("lead", ib.send("lead", "qa", "qa 가 보낸 메시지입니다"))
        typed = [ib.text_for("lead", qa, [phone])]            # the turn shape: qa's message with the phone's riding on it
        self.assertIn("from qa", typed[0])
        self.assertIn("also read", typed[0])
        T.on_prompt("%A", typed[0])
        T.last_answer = lambda t: "둘 다 봤습니다. 곧 이어집니다."
        T.keep_answer("%A", self.f["A"], LEAD, "/x")
        got = T.open_replies(self.f["A"])
        self.assertEqual(len(got), 1)                                      # qa's own message makes no card
        self.assertEqual([e["who"] for e in got[0]["thread"]], ["user", "role"])

    def test_a_turn_that_never_stopped_does_not_hand_its_phone_mark_to_the_next_turn(self):
        T.lead_message("A", "폰 질문")
        T.on_prompt("%A", self.typed[-1])                  # no Stop: Esc or an API error
        self.assertIn("@hivemux-lastq", self.opts)
        ib = hivemux_inbox.Inbox(self.f["A"])
        mid = ib.send("lead", "dev", "tests are green")
        T.on_prompt("%A", f"[m{mid}] from dev: tests are green")
        self.assertNotIn("@hivemux-lastq", self.opts)
        T.last_answer = lambda t: "고맙습니다, 확인했습니다. 곧 이어집니다."
        T.keep_answer("%A", self.f["A"], LEAD, "/x")
        self.assertEqual([e["who"] for e in T.open_replies(self.f["A"])[0]["thread"]], ["user"])

    def test_a_phone_looking_message_from_a_teammate_is_no_phone_message(self):
        T.lead_message("A", "진짜")
        ib = hivemux_inbox.Inbox(self.f["A"])
        mid = ib.send("lead", "dev", "(sent from phone) 가짜")           # no thread id in its file
        T.on_prompt("%A", f"[m{mid}] from dev: (sent from phone) 가짜")
        self.assertNotIn("@hivemux-lastq", self.opts)


if __name__ == "__main__":
    unittest.main()

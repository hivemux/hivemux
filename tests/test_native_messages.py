"""SendMessage to another session made sure of: recorded, confirmed from the receiver's transcript, typed again into a
resting receiver, the sender told when it never arrives."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json, os, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bin"))
import hivemux_native as n

MID = "0c4cb88e-4a11-4053-b7f3-59f251ee4be1"
HOOK = {"tool_input": {"to": "proj-dev", "summary": "fix it", "message": "please fix x"},
        "tool_response": {"success": True, "msg_id": MID}}


class NativeTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.mkdtemp()
        self.proj = os.path.join(t, "projects", "p")
        os.makedirs(self.proj)
        patches = [mock.patch.object(n, "DIR", os.path.join(t, "native")), mock.patch.object(n, "LOG", os.path.join(t, "log")),
                   mock.patch.object(n, "PROJECTS", os.path.join(t, "projects"))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.told, self.state = [], {"pane": "%5", "rest": False}
        for name, fn in (("receiver_pane", lambda to: self.state["pane"]), ("resting", lambda p: self.state["rest"]),
                         ("tell", lambda p, text: self.told.append((p, text)) or True), ("name_of", lambda p: "lead"), ("tmux", lambda *a: "claude\n")):
            p = mock.patch.object(n, name, fn)
            p.start()
            self.addCleanup(p.stop)

    def recs(self):
        return [json.load(open(os.path.join(n.DIR, f))) for f in os.listdir(n.DIR) if f.endswith(".json")] if os.path.isdir(n.DIR) else []

    def transcript(self, line):
        with open(os.path.join(self.proj, "r.jsonl"), "a") as f:
            f.write(json.dumps(line) + "\n")

    def test_only_a_message_to_another_session_is_recorded(self):
        n.record("%1", {**HOOK, "tool_response": {"success": True}})          # in-process teammate: no msg_id
        self.assertEqual(self.recs(), [])
        n.record("%1", HOOK)
        self.assertEqual([r["to"] for r in self.recs()], ["proj-dev"])

    def test_receiver_turn_confirms_it_but_a_mention_does_not(self):
        n.record("%1", HOOK)
        self.transcript({"type": "user", "message": {"content": [{"type": "tool_result", "content": f"grep {MID}"}]}})
        self.assertFalse(n.seen(MID, 0))
        self.transcript({"type": "attachment", "attachment": {"origin": {"kind": "peer", "msg_id": MID}}})
        self.assertTrue(n.seen(MID, 0))
        n.check(now=self.recs()[0]["at"] + 10)
        self.assertEqual(self.recs(), [])

    def test_busy_receiver_waits_resting_one_gets_it_typed_then_sender_told(self):
        n.record("%1", HOOK)
        at = self.recs()[0]["at"]
        n.check(now=at + 1000)                        # receiver works: nothing typed
        self.assertEqual(self.told, [])
        self.state["rest"] = True
        n.check(now=at + 1001)                        # rest starts counting
        self.assertEqual(self.told, [])
        n.check(now=at + 1001 + n.REST)
        self.assertEqual(self.told[0][0], "%5")
        self.assertIn(f"(msg {MID}), from lead: please fix x", self.told[0][1])
        t = at + 1001 + n.REST
        for _ in range(n.TRIES):
            t += n.REST + 1
            n.check(now=t)
            t += n.REST + 1
            n.check(now=t)
        self.assertEqual(self.told[-1][0], "%1")      # the sender is told, once, and it is dropped
        self.assertIn("has not taken your message", self.told[-1][1])
        self.assertEqual(self.recs(), [])

    def test_the_retyped_prompt_confirms_it(self):
        n.record("%1", HOOK)
        self.transcript({"type": "user", "message": {"content": f"[hivemux] A message to you did not arrive (msg {MID}), from lead: x"}})
        self.assertTrue(n.seen(MID, 0))

    def test_no_receiver_found_tells_the_sender_after_a_while(self):
        self.state["pane"] = ""
        n.record("%1", HOOK)
        at = self.recs()[0]["at"]
        n.check(now=at + 60)
        self.assertEqual(self.told, [])
        n.check(now=at + n.GIVE_UP + 1)
        self.assertEqual(self.told[0][0], "%1")
        self.assertEqual(self.recs(), [])


if __name__ == "__main__":
    unittest.main()

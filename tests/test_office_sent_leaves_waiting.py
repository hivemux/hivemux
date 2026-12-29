"""My turn: an answer that went through leaves the waiting list at once (user 12-29) and the next waiting question is shown;
a failed send keeps its question with the text. One page for the team page, HQ and the phone (it wraps team.html)."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, unittest
T = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "share", "office", "team.html"), encoding="utf-8").read()
fn = lambda name: T[T.index(name):T.index("\n}\n", T.index(name))]


class SentLeavesWaiting(unittest.TestCase):
    def test_only_a_successful_send_hides_the_question(self):
        self.assertIn("(s.st === 'sent' || s.st === 'done')", T)
        items = fn("function turnItems(t)")
        self.assertIn("qs.filter(q => !sentOk(qKey(q))).forEach(q => out.push(item(q, false)));", items)
        # the ghost row of a closed question is kept only while it is still going out; a failed send is not a ghost either (it is in the file)
        self.assertIn("(s.st === 'ready' || s.st === 'sending'))", items)
        self.assertIn("!sentOk(S.tsel.slice(2))", items)   # no "closed" card for the question just sent

    def test_a_failed_send_stays_with_its_text(self):
        flush = fn("async function flushSends")
        self.assertIn("s.st = no ? 'failed' : 'sent'", flush)
        self.assertIn("if (!no) { delete S.picks[k]; delete S.drafts[k]; }", flush)   # drafts are dropped only on success

    def test_the_next_waiting_one_is_shown(self):
        live = T[T.index("if (!its.some(x => x.id === S.tsel)) {\n    // the picked one left"):]
        live = live[:live.index("if (scope === 'all')")]
        self.assertIn("ord.slice(at + 1)", live)
        self.assertIn("S.tord = its.map(x => x.id);", live)
        # nothing left: tsel becomes undefined and the list and detail show the empty state
        self.assertIn("Nothing is waiting.", T)


if __name__ == "__main__":
    unittest.main()

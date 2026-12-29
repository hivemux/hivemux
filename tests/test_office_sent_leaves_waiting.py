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
        # a send in flight is never put back into the waiting list (qa F2: a stale index skipped a question)
        self.assertNotIn("s.st === 'sending'", items)
        self.assertNotIn("s.ord", items)
        self.assertIn("!sentHeld(S.tsel.slice(2))", items)   # no "closed" card for a question whose answer is on its way
        self.assertIn("qs.filter(q => !sentOk(qKey(q))).forEach((q, n) => { S.seenQ", items)   # its place counts drawn cards only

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

    def test_a_delivered_answer_stays_reachable_outside_the_waiting_list(self):
        # qa F5 / lead: a delivered answer has no card; its wait reason, Wake and Open window sit in a row of its own
        rows = fn("function sentRows(t)")
        self.assertIn("!s.kind && s.st === 'sent' && s.q && s.pk === PK()", T)
        self.assertIn("sendLine(t, q, s)", rows)
        self.assertIn('data-act="qwake"', rows)
        self.assertIn('data-act="goto"', rows)
        self.assertIn("Date.now() - s.at > STUCK_MS", rows)
        self.assertIn("const sr = sentRows(t); put('#t-sent', sr); $('#t-sent').hidden = !sr;", T)
        self.assertIn('id="t-sent"', T)
        # the board-bar "Delivered n" is a button only when there is somewhere to go, and goes to the row
        self.assertIn("sendJumpItem(t) || sentList(t).length ? `<button", fn("function boardBar(t)"))
        self.assertIn("e.scrollIntoView", T[T.index("sendjump:"):T.index("note: b =>")])


if __name__ == "__main__":
    unittest.main()

"""My turn's answer send flow: questions are told apart by role + heading (not file position), each send has its own
state, and the list row and the detail say the same. Browser check: .hivemux/work/core/send-flow.mjs <url>."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, re, unittest

T = open(os.path.join(os.path.dirname(__file__), "..", "share", "office", "team.html"), encoding="utf-8").read()


class AnswerSendFlow(unittest.TestCase):
    def test_key_is_not_a_position(self):
        self.assertIn("const qKey = q => q.id || (q.role || '') + '|' + q.head;", T)
        self.assertNotIn("'q:' + q.i", T)
        self.assertNotRegex(T, r"S\.(drafts|picks)\[q\.i\]")

    def test_changed_warning_counts_a_pick_and_failed_send_redraws(self):
        self.assertIn("((S.drafts[k] || '').trim() || S.picks[k]) && !q.refreshing", T)
        self.assertIn("S.akey = null; ansLive(team()); ANS.allAt = 0; load();", T)

    def test_narrow_cards_set_the_viewed_one_when_touched(self):
        self.assertIn('data-item="${esc(x.id)}"', T)
        self.assertIn("['pointerdown', 'focusin', 'input'].forEach(ev => document.addEventListener(ev, narrowView, true));", T)
        self.assertIn("S.tsel = c.dataset.item; sendPurge();", T)

    def test_no_single_undo_slot(self):
        self.assertNotIn("S.undo", T)
        self.assertIn("S.sends = {}", T)

    def test_each_state_has_words_and_row_uses_them(self):
        for st in ("ready", "sending", "sent", "done", "failed"):
            self.assertIn(f"s.st === '{st}'" if st != "failed" else "못 보냄", T)
        self.assertIn("${sendRow(t, x)}", T)

    def test_selection_survives_closing(self):
        # a sent question that closed stays in the list (ghost) and the selection fallback needs it gone first
        self.assertIn("ghost", T)
        self.assertIn("sendPurge", T)

    def test_answers_reply_shows_its_state_in_the_row(self):
        self.assertIn("const ansSend = k => S.sends['a:' + k];", T)
        self.assertIn("ansUndo", T)
        self.assertNotIn("ANSFAIL", T)


if __name__ == "__main__":
    unittest.main()

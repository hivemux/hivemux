# coding: utf-8
"""The request box on the team page (Progress tab): in the phone shell it goes by lead/message (goal is not allowed there);
both screens call it a new request for the lead"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, re, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin"))
import hivemux_remote_seam as seam

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = open(os.path.join(ROOT, "share", "office", "team.html"), encoding="utf-8").read()


class GoalBox(unittest.TestCase):
    def test_goal_is_not_phone_allowed_but_lead_message_is(self):
        self.assertNotIn("goal", seam.POST_ALLOW)
        self.assertIn("lead/message", seam.POST_ALLOW)

    def test_shell_submit_posts_lead_message_and_plain_page_posts_goal(self):
        m = re.search(r"const r = (HM_SHELL \? await post\('/team/lead/message'.*?: await post\('/team/goal'.*?\));", HTML)
        self.assertTrue(m, "submit must pick lead/message in the shell and goal otherwise")
        self.assertIn("text: goal", m.group(1))
        self.assertIn("...P()", m.group(1))             # the project always rides along: no other team is reached

    def test_forms_send_from_click_and_enter_not_the_submit_event(self):
        # a sandboxed frame (Chromium phone shell) blocks native form submit before onsubmit runs
        self.assertNotRegex(HTML, r"#(goal|ai|add)form'\)\.onsubmit")
        self.assertNotIn("requestSubmit", HTML)
        for f in ("#goalform", "#aiform", "#addform"):
            self.assertIn(f"bindSend($('{f}')", HTML)
        self.assertNotRegex(HTML, r'<button[^>]*type="submit"')

    def test_every_bindsend_has_a_send_button_that_exists(self):
        calls = re.findall(r"bindSend\(\$\('#(\w+)'\), (\$\('#(\w+)'\)|null)", HTML)
        self.assertEqual(len(calls), 3)
        for form, _, btn in calls:
            self.assertTrue(btn, form + " needs a send button: a click must send")
            self.assertRegex(HTML, r'<button[^>]*id="%s"[^>]*type="button"|<button[^>]*type="button"[^>]*id="%s"' % (btn, btn))

    def test_request_box_is_tall_enough_for_the_wrapped_placeholder_on_a_phone(self):
        m = re.search(r"@media \(max-width: 520px\) \{ \.goal textarea \{ min-height: (\d+)px", HTML)
        self.assertTrue(m and int(m.group(1)) >= 90)

    def test_grow_measures_the_placeholder_of_an_empty_box(self):
        js = open(os.path.join(ROOT, "share", "office", "shell.js"), encoding="utf-8").read()
        self.assertIn("t.value = t.placeholder", js)   # WebKit leaves the placeholder out of scrollHeight

    def test_mdlite_words_the_pc_only_marker_not_a_chip(self):
        # in-project link -> chip (qprev); outside-project marker from the seam -> visible text, never an empty target
        self.assertIn("raw === 'pc-only:'", HTML)
        self.assertLess(HTML.index("raw === 'pc-only:'"), HTML.index('data-act="qprev" data-p="${esc(rel(raw))}"'))
        self.assertEqual(seam.PC_ONLY, "pc-only:")

    def test_qshort_leaves_a_link_target_whole(self):
        self.assertIn("p[0] === ']' ? p :", HTML)

    def test_label_reads_new_request_for_the_lead(self):
        self.assertIn("A new request for the lead", HTML)
        self.assertNotIn("A goal for the lead'", HTML)


if __name__ == "__main__":
    unittest.main()

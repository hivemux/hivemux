"""The team page's Wake: an answer stuck 10 minutes gets a pointer to the answer under its question, sent to the role it came from."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, unittest

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rd = lambda *p: open(os.path.join(R, *p), encoding="utf-8").read()


class QuestionWake(unittest.TestCase):
    def test_server_route_and_function(self):
        self.assertIn('action == "question/wake"', rd("bin", "hivemux-office"))
        t = rd("bin", "hivemux-team")
        body = t[t.index("def question_wake"):t.index("def question_answer")]
        self.assertIn("send_msg(session, str(role)", body)
        self.assertIn("questions.md", body)

    def test_button_posts_to_it(self):
        h = rd("share", "office", "team.html")
        self.assertIn("data-act=\"qwake\"", h)
        self.assertIn("/team/question/wake", h)


if __name__ == "__main__":
    unittest.main()

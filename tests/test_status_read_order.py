"""status() reads the questions before the role holds: the answer reaches the inbox before the file says answered, so a poll that sees
a question gone always sees the hold (the page needs no timer)."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class ReadOrder(unittest.TestCase):
    def test_status_reads_questions_before_holds(self):
        with open(os.path.join(ROOT, "bin", "hivemux-team"), encoding="utf-8") as f:
            src = f.read()
        fn = src[src.index("def status(session):"):src.index("# the notes' first two sections")]
        self.assertIn("questions = open_questions(folder, team)", fn)
        self.assertLess(fn.index("questions = open_questions(folder, team)"), fn.index("hold_of(folder"))
        self.assertNotIn('"questions": open_questions', fn)


if __name__ == "__main__":
    unittest.main()

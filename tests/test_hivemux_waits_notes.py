import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.util, os, tempfile, time, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("hivemux_waits", os.path.join(ROOT, "bin", "hivemux_waits.py"))
hw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hw)


class WaitsReadNotes(unittest.TestCase):
    def test_waiting_and_korean_lines_found_ref_notes_skipped(self):
        now = time.mktime((2026, 1, 15, 15, 0, 0, 0, 0, -1))
        with tempfile.TemporaryDirectory() as d:
            def put(name, text):
                with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                    f.write(text)
            put("dev.md", "notes\nWaiting: lead — the review (since 14:10)\n")
            put("qa.md", "기다림: dev — 수정 (14:30 부터)\n")
            put("dev.ref.md", "Waiting: lead — ignored (since 14:00)\n")
            got = hw.waits(d, now)
        at = lambda h, m: time.mktime((2026, 1, 15, h, m, 0, 0, 0, -1))
        self.assertEqual(got, [("dev", "lead", "the review", at(14, 10)),
                               ("qa", "dev", "수정", at(14, 30))])


if __name__ == "__main__":
    unittest.main()

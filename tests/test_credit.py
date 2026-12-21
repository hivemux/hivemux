"""API key credit ledger (bin/hivemux_credit.py): run-out written once, recharge by topup or the first paid answer after
it, the count starting there, and the words the account screen and SDK status line show."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, sys, tempfile, time, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin"))
import hivemux_credit as C

KO = lambda ko, en: ko


class Credit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.dict(os.environ, {"XDG_DATA_HOME": self.tmp.name})
        p.start()
        self.addCleanup(p.stop)
        C._cache.clear()

    def ledger(self, *lines):
        os.makedirs(C.costs(), exist_ok=True)
        with open(C.path("k"), "w") as f:
            f.writelines("\t".join(map(str, l)) + "\n" for l in lines)

    def kinds(self):
        return [l.split("\t")[1] for l in open(C.path("k")).read().splitlines()]

    def test_no_ledger(self):
        self.assertIsNone(C.read("k"))
        self.assertEqual(C.words("k", KO), "")
        C.usable("k")                         # nothing ran out: no topup line
        self.assertFalse(os.path.exists(C.path("k")))

    def test_spent_since_the_ledger_began(self):
        t = int(time.mktime((2026, 12, 1, 12, 0, 0, 0, 0, -1)))
        self.ledger((t, "1.200000", "s1"), (t + 60, "2.000000", "s2"))
        r = C.read("k")
        self.assertAlmostEqual(r["spent"], 3.2)
        self.assertEqual((r["start"], r["last"], r["since"], r["out"]), (t, t + 60, None, None))
        self.assertEqual(C.words("k", KO), "12-01 부터 이 컴퓨터 $3.20")

    def test_ran_out_once_then_topup_starts_the_count(self):
        C.add("k", 5.0, "s1")
        C.ran_out("k")
        C.ran_out("k")                        # a second refusal is the same run-out
        C.usable("k")
        C.usable("k")                         # usable again is not another topup
        C.add("k", 0.25, "s2")
        self.assertEqual(self.kinds(), ["5.000000", "reset", "topup", "0.250000"])
        r = C.read("k")
        self.assertAlmostEqual(r["spent"], 0.25)
        self.assertIsNone(r["out"])
        self.assertIsNotNone(r["since"])
        self.assertIn(" · 이 컴퓨터 $0.25", C.words("k", KO))

    def test_out_until_recharged(self):
        t = int(time.mktime((2026, 12, 19, 9, 0, 0, 0, 0, -1)))
        self.ledger((t - 100, "4.000000", "s1"), (t, "reset", "-"))
        self.assertEqual(C.read("k")["out"], t)
        self.assertEqual(C.words("k", KO), "소진 12-19")
        self.assertEqual(C.words("k", lambda ko, en: en), "ran out 12-19")

    def test_first_paid_answer_after_run_out_is_the_recharge(self):
        t = int(time.mktime((2026, 12, 7, 9, 0, 0, 0, 0, -1)))
        self.ledger((t - 500, "9.000000", "s1"), (t - 400, "reset", "-"), (t, "1.500000", "s2"))
        r = C.read("k")
        self.assertEqual((r["since"], r["out"]), (t, None))
        self.assertAlmostEqual(r["spent"], 1.5)
        self.assertEqual(C.words("k", KO), "충전 확인 12-07 · 이 컴퓨터 $1.50")

    def test_bad_lines_and_free_answers_are_skipped(self):
        self.ledger(("x", "1.0", "s"), (100, "oops", "s"), (200, "0.500000", "s"))
        C.add("k", 0, "s")                    # free answer: no line
        self.assertAlmostEqual(C.read("k")["spent"], 0.5)
        self.assertEqual(len(self.kinds()), 3)


if __name__ == "__main__":
    unittest.main()

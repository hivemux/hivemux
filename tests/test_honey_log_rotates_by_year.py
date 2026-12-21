import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, shutil, sys, tempfile, time, unittest
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
import hivemux_logs as L


class HoneyYearly(unittest.TestCase):
    def test_old_years_move_to_files_nothing_lost_current_only_for_normal_reads(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        path = os.path.join(d, "honey.log")
        now = time.time()
        y = time.localtime(now).tm_year

        def epoch(year):
            return int(time.mktime((year, 6, 15, 12, 0, 0, 0, 0, -1)))
        e1, e2, e3 = epoch(y - 2), epoch(y - 1), int(now)
        with open(path, "w") as f:
            for e, tag in ((e1, "a"), (e2, "b"), (e3, "c")):
                f.write(f"{e}\t{tag}\n")

        # a normal read (since now) sees only this year's line
        self.assertEqual([l.split()[1] for l in L.lines(path, since=now)], ["c"])
        # earlier years were moved to per-year files, not deleted
        self.assertTrue(os.path.exists(L.archive(path, y - 2)))
        self.assertTrue(os.path.exists(L.archive(path, y - 1)))
        self.assertEqual([yr for yr, _ in L.archives(path)], [y - 2, y - 1])
        with open(path) as f:
            self.assertEqual(f.read(), f"{e3}\tc\n")
        # a report over past periods reads the yearly files too, oldest first
        self.assertEqual([l.split()[1] for l in L.lines(path, since=e1)], ["a", "b", "c"])
        self.assertEqual([l.split()[1] for l in L.lines(path)], ["a", "b", "c"])
        # a report from last year on skips the year before
        self.assertEqual([l.split()[1] for l in L.lines(path, since=e2)], ["b", "c"])


if __name__ == "__main__":
    unittest.main()

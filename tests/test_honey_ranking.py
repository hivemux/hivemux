import datetime, json, os, shutil, subprocess, sys, tempfile, time, unittest

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")


class HoneyRanking(unittest.TestCase):
    def test_ranks_show_most_honey_today_this_week_and_this_month(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        os.makedirs(os.path.join(d, "hivemux"))
        now = int(time.time())
        t = datetime.datetime.fromtimestamp(now)
        day = datetime.datetime(t.year, t.month, t.day)
        before_today = int(day.timestamp()) - 1                     # yesterday evening
        before_month = int(datetime.datetime(t.year, t.month, 1).timestamp()) - 1
        in_week = t.weekday() != 0      # yesterday is still this week unless today is Monday
        in_month = t.day != 1           # yesterday is still this month unless today is the 1st
        rows = [(now, "proj/busy")] * 3 + [(now, "proj/slow")] + [(before_today, "proj/slow")] * 4 \
            + [(before_month, "proj/old")] * 9
        with open(os.path.join(d, "hivemux", "honey.log"), "w") as f:
            for e, bee in rows:
                f.write(f"{e} {bee} sess\n")

        env = {"PATH": os.environ.get("PATH", ""), "XDG_DATA_HOME": d, "HOME": d}
        out = subprocess.run([sys.executable, "-I", os.path.join(BIN, "hivemux-bees"), "ranks"],
                             env=env, capture_output=True, text=True, check=True).stdout
        got = json.loads(out)

        self.assertEqual(got["day"], [{"id": "proj/busy", "honey": 3}, {"id": "proj/slow", "honey": 1}])
        slow = 1 + (4 if in_week else 0)
        self.assertEqual(got["week"], sorted([{"id": "proj/busy", "honey": 3}, {"id": "proj/slow", "honey": slow}],
                                             key=lambda e: (-e["honey"], e["id"])))
        slow = 1 + (4 if in_month else 0)
        self.assertEqual(got["month"], sorted([{"id": "proj/busy", "honey": 3}, {"id": "proj/slow", "honey": slow}],
                                              key=lambda e: (-e["honey"], e["id"])))
        # honey from before this month never shows
        for k in got:
            self.assertNotIn("proj/old", [e["id"] for e in got[k]])


if __name__ == "__main__":
    unittest.main()

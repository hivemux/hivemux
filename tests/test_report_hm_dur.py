"""The report's "Xh Ym": minutes are rounded first, so 3590 s reads 1h 0m, never "0h 60m" (qa 12-19)."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import shutil
import subprocess
import unittest

HTML = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "share", "office", "team.html")


@unittest.skipUnless(shutil.which("node"), "node is needed to run the page's helper")
class HmDur(unittest.TestCase):
    def test_minutes_carry_into_hours(self):
        src = open(HTML, encoding="utf-8").read()
        line = next(l for l in src.splitlines() if l.startswith("const hmDur = "))
        r = subprocess.run(["node", "-e", line + "\nconsole.log([0, 29, 3570, 3590, 3600, 22790, 7199].map(hmDur).join('|'))"],
                           capture_output=True, text=True, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "0h 0m|0h 0m|1h 0m|1h 0m|1h 0m|6h 20m|2h 0m")


if __name__ == "__main__":
    unittest.main()

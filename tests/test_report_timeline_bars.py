"""The report timeline's bars on a phone: tiny bars get 3 px and stop before the next bar of their lane, so the centre of each is its own
hit target (qa 12-24, 08:36 covered by 08:38 at 390 px)."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json
import os
import shutil
import subprocess
import unittest

HTML = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "share", "office", "team.html")

JS = r"""
let created = 0;
global.ResizeObserver = class { constructor(f) { this.f = f; } observe() {} disconnect() {} };
const W = 860, mk = (left, width, top) => ({ style: { left, width, top }, dataset: {} });
const bars = %s.map(([l, w, t]) => mk(l, w, t));
const plot = { offsetWidth: W, querySelectorAll: () => bars };
const $ = sel => sel === '.plot' ? plot : null;
%s
fitSegs();
console.log(JSON.stringify(bars.map(b => [b.style.top, parseFloat(b.style.left) / 100 * W, parseFloat(b.style.width)])));
"""


@unittest.skipUnless(shutil.which("node"), "node is needed to run the page's helper")
class TimelineBars(unittest.TestCase):
    def run_fit(self, bars):
        src = open(HTML, encoding="utf-8").read()
        a = src.index("let segRO = null;")
        b = src.index("\n}\n", src.index("function fitSegs()")) + 3
        r = subprocess.run(["node", "-e", JS % (json.dumps(bars), src[a:b])], capture_output=True, text=True, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_a_short_bar_keeps_its_centre_and_never_runs_under_the_next(self):
        # two bars 2.4 px apart (2 min on a long day at 390 px), the first 0.8 px wide, the second 1 min; a third in another lane
        out = self.run_fit([["40.00%", "0.10%", "26px"], ["40.28%", "0.15%", "26px"], ["40.00%", "0.10%", "78px"]])
        lane1 = sorted(x for x in out if x[0] == "26px")
        (_, l1, w1), (_, l2, w2) = lane1
        self.assertGreaterEqual(w1, 1)
        self.assertLess(l1 + w1, l2)                       # the first ends before the second starts
        self.assertLess(l1 + w1 / 2, l2)                   # so its centre is its own
        self.assertGreaterEqual(w2, 3)                     # the last one is at least 3 px
        other = [x for x in out if x[0] == "78px"][0]
        self.assertGreaterEqual(other[2], 3)               # another lane is not trimmed by the first


if __name__ == "__main__":
    unittest.main()

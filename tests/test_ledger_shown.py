"""watch add: the team's open fails / not-yets are shown and recorded as shown-not-linked / linked / new; another team's are never shown."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json, os, shutil, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin"))
import hivemux_ledger as hl


class WatchShownTest(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)

    def team(self, n):
        d = os.path.join(self.t, n, ".hivemux")
        os.makedirs(os.path.join(d, "watches"))
        return d

    def watch(self, d, name, how, fail=True):
        w = {"name": name, "last": {"how": how, "line": f"{name} line"}, "fail_since": 5 if fail else 0}
        json.dump(w, open(os.path.join(d, "watches", name + ".json"), "w"))

    def log(self, d):
        return [l.split("\t") for l in open(os.path.join(d, "watch-adds.log")).read().splitlines()]

    def test_shown_and_recorded_not_linked(self):
        d = self.team("a")
        self.watch(d, "old-smoke", "fail")
        self.watch(d, "old-tabs", "not-yet", fail=False)
        self.watch(d, "fine", "pass", fail=False)
        lines = hl.watch_added(d, "new-smoke")
        text = "\n".join(lines)
        self.assertIn("old-smoke — fail: old-smoke line   → --replaces old-smoke", text)
        self.assertIn("old-tabs — not-yet", text)
        self.assertNotIn("fine", text)
        self.assertIn("--new", text)
        self.assertEqual(self.log(d)[-1][1:], ["new-smoke", "shown-not-linked", "", "old-smoke,old-tabs"])

    def test_replaces_and_new_show_nothing(self):
        d = self.team("a")
        self.watch(d, "old-smoke", "fail")
        self.assertEqual(hl.watch_added(d, "n1", replaces="old-smoke"), [])
        self.assertEqual(self.log(d)[-1][1:], ["n1", "linked", "old-smoke", ""])
        self.assertEqual(hl.watch_added(d, "n2", new=True), [])
        self.assertEqual(self.log(d)[-1][1:], ["n2", "new", "", ""])

    def test_same_name_and_replaced_ones_are_not_shown(self):
        d = self.team("a")
        self.watch(d, "same", "fail")
        self.watch(d, "gone", "replaced")
        self.assertEqual(hl.watch_added(d, "same"), [])
        self.assertEqual(self.log(d)[-1][2], "linked")

    def test_replaced_ones_are_not_shown(self):
        d = self.team("a")
        self.watch(d, "gone", "replaced")
        self.assertEqual(hl.watch_added(d, "n"), [])
        self.assertEqual(self.log(d)[-1][2], "none")

    def test_same_name_readd_hides_other_fails_too(self):
        d = self.team("a")
        self.watch(d, "same", "fail")
        self.watch(d, "other", "fail")
        self.assertEqual(hl.watch_added(d, "same"), [])
        self.assertEqual(self.log(d)[-1][1:], ["same", "linked", "", ""])

    def test_two_teams(self):
        a, b = self.team("a"), self.team("b")
        self.watch(b, "theirs", "fail")
        self.assertEqual(hl.watch_added(a, "mine"), [])
        self.assertEqual(self.log(a)[-1][2:], ["none", "", ""])
        self.assertFalse(os.path.exists(os.path.join(b, "watch-adds.log")))
        self.assertNotIn("theirs", open(os.path.join(a, "watch-adds.log")).read())

    def test_no_watch_dir_is_fine(self):
        d = os.path.join(self.t, "x", ".hivemux")
        self.assertEqual(hl.watch_added(d, "n"), [])


if __name__ == "__main__":
    unittest.main()

import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import re
import subprocess
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")


def read(*p):
    return open(os.path.join(ROOT, *p), encoding="utf-8").read()


class HqName(unittest.TestCase):
    def test_hq_command_and_old_alias_run_the_same_program(self):
        w = os.path.join(ROOT, "bin", "hivemux-hq")
        self.assertTrue(os.access(w, os.X_OK))
        a = subprocess.run([w, "--help"], capture_output=True, text=True).stdout
        b = subprocess.run([os.path.join(ROOT, "bin", "hivemux-office"), "--help"], capture_output=True, text=True).stdout
        self.assertEqual(a, b)
        self.assertRegex(read("bin", "hivemux"), r"office\|hq\) shift; exec \"\$HM_BIN/hivemux-hq\"")

    def test_shown_name_is_hq_only_the_bee_scene_keeps_office(self):
        for f in os.listdir(os.path.join(ROOT, "bin")):
            p = os.path.join(ROOT, "bin", f)
            if os.path.isfile(p):
                try:
                    s = open(p, encoding="utf-8").read()
                except UnicodeDecodeError:
                    continue
                self.assertEqual(re.findall(r"(?<!벌 )사무실", s), [], f)
        self.assertEqual(re.findall(r"(?<!벌 )사무실", read("README.md")), [])
        for f in ("team.html", "ext.html", "artifacts.html", "building.html"):
            s = read("share", "office", f)
            self.assertIn('data-t="벌집|Hive"', s)       # the first nav tab is the Hive; the app as a whole stays HQ
            self.assertNotIn('data-t="본부|HQ"', s)


if __name__ == "__main__":
    unittest.main()

import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import shutil
import importlib.util
import os
import sys
import tempfile
import time
import unittest

_BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
os.environ["HIVEMUX_LANG"] = "en"
sys.path.insert(0, _BIN)
_spec = importlib.util.spec_from_file_location("hivemux_sidebar_view_ext_t", os.path.join(_BIN, "hivemux_sidebar_view.py"))
view = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(view)

FAKES = {
    "good": 'printf "swarm: send work\\ton\\t/x/hivemux-good off %s\\nstatus\\t-\\twindow:/x/hivemux-good status\\n" "$2"',
    # first in PATH order: the ones after it still count / PATH 순서로 맨 앞: 뒤의 것들도 그대로 친다
    "a-slow": "sleep 5; printf 'late\\t-\\ttrue\\n'",
    "old": "echo 'unknown command menu' >&2; exit 2",
    "junk": "echo 'Usage: hivemux-junk [options]'",
}


class ExtensionMenuTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hivemux-ext-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for name, body in FAKES.items():
            p = os.path.join(self.tmp, "hivemux-" + name)
            with open(p, "w") as f:
                f.write("#!/bin/sh\n" + body + "\n")
            os.chmod(p, 0o755)
        self.path = os.environ["PATH"]
        os.environ["PATH"] = self.tmp + ":/usr/bin:/bin"
        os.environ["HIVEMUX_NO_LOCAL_BIN"] = "1"

    def tearDown(self):
        os.environ["PATH"] = self.path
        os.environ.pop("HIVEMUX_NO_LOCAL_BIN", None)
        view.MENU = None

    def test_parse(self):
        self.assertEqual(view.ext_parse("a\ton\tcmd one\n\nb\t-\twindow:x\n"), [("a", "on", "cmd one"), ("b", "-", "window:x")])
        self.assertEqual(view.ext_parse(""), [])
        self.assertIsNone(view.ext_parse("Usage: x"))
        self.assertIsNone(view.ext_parse("a\tmaybe\tcmd"))
        self.assertIsNone(view.ext_parse("a\ton\t"))
        self.assertIsNone(view.ext_parse("a\t-\twindow:"))
        self.assertEqual(view.ext_parse("\x1b[31mred\x07\toff\tc")[0][0], "[31mred")

    def test_only_good_answers_in_time(self):
        # more time than the menu gives, for a slow test machine; the sleeper still runs out of it
        # 메뉴가 주는 것보다 긴 시간: 느린 시험 기계를 위해. 잠자는 확장은 그래도 시간이 다 된다
        t = time.time()
        got = view.ext_items(self.tmp, wait=1.5)
        self.assertLess(time.time() - t, 3.5)
        self.assertEqual(got, [("swarm: send work", "on", "/x/hivemux-good off " + self.tmp),
                               ("status", "-", "window:/x/hivemux-good status")])

    def test_hivemux_own_tools_are_not_extensions(self):
        os.environ["PATH"] = os.path.abspath(_BIN) + ":/usr/bin:/bin"
        self.assertEqual(view.ext_items(self.tmp, wait=1.5), [])

    def test_rows_join_the_open_menu_keeping_the_selection(self):
        rows = view.ext_rows([("swarm: send work", "on", "c"), ("off one", "off", "c"), ("status", "-", "c")], "s", "/", "")
        self.assertEqual([r[0] for r in rows[1:4]], ["● swarm: send work", "○ off one", "status"])
        self.assertEqual([r[1] for r in rows[1:4]], ["1", "2", "3"])
        self.assertIsNone(rows[0][1])          # the heading first: no key / 머리글이 먼저: 키 없음
        view.MENU = {"rows": [("A", "a", None), None, ("B", "b", None)], "y": 0, "x": 1, "sel": 2, "title": "p",
                     "at": {}, "press": None, "kind": "project", "ext_at": 2, "ext": rows}
        lines = [view.Line(40, view.C["bg"]).put(" ").fill(40) for _ in range(12)]
        view.draw_menu(lines, 40, 12)
        self.assertEqual(view.MENU["rows"][view.MENU["sel"]][0], "B")
        self.assertEqual(view.MENU["rows"][3][0], "● swarm: send work")
        self.assertNotIn("ext", view.MENU)


if __name__ == "__main__":
    unittest.main()

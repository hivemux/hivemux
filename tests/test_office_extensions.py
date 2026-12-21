import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import shutil
import json
import os
import sys
import tempfile
import time
import unittest

_BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, _BIN)
import hivemux_ext  # noqa: E402


class CleanOfficeTest(unittest.TestCase):
    """What the office takes from an extension's "office" answer"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hivemux-ext-office-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.page = os.path.join(self.tmp, "page.html")
        with open(self.page, "w") as f:
            f.write("<p>hi</p>")

    def test_keeps_the_good_parts(self):
        o = hivemux_ext.clean_office({
            "label": "Swarm", "page": self.page, "data": {"x": 1},
            "annexes": [{"id": "mac-1", "name": "Mac 1", "on": True, "load": 3, "jobs": 2, "note": "fine\x1b[31m"},
                        {"id": "bad id!", "name": "x"}, {"id": "mac-1", "name": "twice"}, "junk"],
            "away": [{"pane": "%12", "annex": "mac-1", "what": "cargo test", "since": 9},
                     {"pane": "12", "annex": "mac-1"}, {"pane": "%13", "annex": "nowhere"}],
        })
        self.assertEqual(o["label"], "Swarm")
        self.assertEqual(o["page"], self.page)
        self.assertEqual(o["data"], {"x": 1})
        self.assertEqual(o["annexes"], [{"id": "mac-1", "name": "Mac 1", "on": True, "load": 1.0, "jobs": 2, "note": "fine[31m", "floors": 1}])
        self.assertEqual(o["away"], [{"pane": "%12", "annex": "mac-1", "what": "cargo test", "since": 9}])

    def test_a_page_must_be_a_local_html_file_and_have_a_name(self):
        self.assertEqual(hivemux_ext.clean_office({"label": "X", "page": "relative.html"})["page"], "")
        self.assertEqual(hivemux_ext.clean_office({"label": "X", "page": self.tmp})["page"], "")
        self.assertEqual(hivemux_ext.clean_office({"page": self.page})["page"], "")
        self.assertIsNone(hivemux_ext.clean_office(["not", "an", "object"]))

    def test_too_many_annexes_and_too_much_data(self):
        o = hivemux_ext.clean_office({"annexes": [{"id": f"m{k}"} for k in range(20)], "data": "x" * (hivemux_ext.DATA_MAX + 1)})
        self.assertEqual(len(o["annexes"]), hivemux_ext.ANNEXES)
        self.assertIsNone(o["data"])


FAKES = {
    "good": 'printf \'{"label": "Good", "annexes": [{"id": "a", "on": true}]}\\n\'',
    "old": "echo 'unknown command office' >&2; exit 2",
    "slow": "sleep 5; echo '{}'",
    "junk": "echo 'Usage: hivemux-junk [options]'",
}


class AskOfficesTest(unittest.TestCase):
    """Every extension is asked together; a slow, old or chatty one gives nothing and holds nothing up"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hivemux-ext-offices-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.rec = os.path.join(self.tmp, "asked")
        self.exts = []
        for name, body in FAKES.items():
            p = os.path.join(self.tmp, "hivemux-" + name)
            with open(p, "w") as f:
                f.write("#!/bin/sh\necho \"$*\" >> '%s'\n%s\n" % (self.rec, body))
            os.chmod(p, 0o755)
            self.exts.append((name, p))

    def test_offices(self):
        t = time.time()
        got = hivemux_ext.offices(self.exts, wait=3.0)   # room for a busy machine; the slow one needs 5
        self.assertLess(time.time() - t, 4.5)
        self.assertEqual(got["good"]["label"], "Good")
        self.assertEqual([a["id"] for a in got["good"]["annexes"]], ["a"])
        self.assertIsNone(got["old"])
        self.assertIsNone(got["slow"])
        self.assertIsNone(got["junk"])
        with open(self.rec) as f:
            self.assertEqual(set(f.read().split()), {"office"})


if __name__ == "__main__":
    unittest.main()


class ActTest(unittest.TestCase):
    """A page's call to its extension: one JSON in, one JSON object out; anything else is "not ok" """

    def ext(self, body):
        tmp = tempfile.mkdtemp(prefix="hivemux-ext-act-")
        self.addCleanup(shutil.rmtree, tmp, True)
        p = os.path.join(tmp, "hivemux-x")
        with open(p, "w") as f:
            f.write("#!/bin/sh\n" + body + "\n")
        os.chmod(p, 0o755)
        return p

    def test_the_extension_gets_the_request_and_answers(self):
        p = self.ext('[ "$1" = act ] && printf \'{"ok": true, "got": %s}\' "$(cat)"')
        self.assertEqual(hivemux_ext.act(p, {"action": "answer", "id": 3}), {"ok": True, "got": {"action": "answer", "id": 3}})

    def test_failing_slow_or_odd_answers_are_not_ok(self):
        for body in ("exit 3", "echo not json", "echo '[1]'", "sleep 5; echo '{}'"):
            self.assertEqual(hivemux_ext.act(self.ext(body), {"a": 1}, wait=1.0), {"ok": False}, body)

    def test_a_big_request_is_not_sent(self):
        self.assertEqual(hivemux_ext.act(self.ext("echo '{}'"), {"a": "x" * (hivemux_ext.ACT_IN + 1)}), {"ok": False})
        self.assertEqual(hivemux_ext.act(self.ext("echo '{}'"), ["not", "an", "object"]), {"ok": False})


class MarksTest(unittest.TestCase):
    def test_marks_keep_only_absolute_folders_with_a_label(self):
        got = hivemux_ext.clean_office({"label": "X", "marks": [
            {"folder": "/a/b", "label": "Autopilot"}, {"folder": "relative", "label": "x"}, {"folder": "/c", "label": ""},
            {"folder": "/d", "label": "L" * 40}, "junk", {"folder": 3, "label": "x"}]})
        self.assertEqual([(m["folder"], len(m["label"])) for m in got["marks"]], [("/a/b", 9), ("/d", 14)])

    def test_no_marks_is_an_empty_list(self):
        self.assertEqual(hivemux_ext.clean_office({"label": "X"})["marks"], [])

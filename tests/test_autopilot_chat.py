import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, json, os, stat, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "bin"))


def load():
    p = os.path.join(ROOT, "bin", "hivemux-autopilot-ui")
    l = importlib.machinery.SourceFileLoader("ap_ui", p)
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("ap_ui", l))
    l.exec_module(m)
    return m


class AutopilotChat(unittest.TestCase):
    def test_parse_skips_blank_other_projects_and_bad_lines(self):
        m = load()
        self.assertIsNone(m.parse("", "a"))
        self.assertIsNone(m.parse("not json", "a"))
        self.assertIsNone(m.parse(json.dumps({"text": "  "}), "a"))
        self.assertEqual(m.parse(json.dumps({"text": "hi  there", "project": "a"}), "a")[0::2], ("ap", "hi there"))
        self.assertEqual(m.parse(json.dumps({"text": "q?", "code": "asking"}), "a")[0], "ask")
        # "asked" echoes the person's own question: never shown as Autopilot's
        self.assertEqual(m.parse(json.dumps({"kind": "asked", "text": "q", "code": "asking"}), "a")[0], "me")
        self.assertEqual(m.parse(json.dumps({"kind": "answer", "text": "a"}), "a")[0], "ap")
        self.assertEqual(m.parse(json.dumps({"kind": "now", "code": "waiting_person", "text": "w"}), "a")[0], "ask")

    def test_waiting_line_is_what_the_notice_says(self):
        m = load()
        d = os.path.realpath(tempfile.mkdtemp())
        m.hivemux_notice.load = lambda: {d: {"ask": True, "text": "올릴까요?", "from": ["autopilot"]}}
        self.assertEqual(m.waiting(d), "? 올릴까요?")
        m.hivemux_notice.load = lambda: {}
        self.assertEqual(m.waiting(d), "")

    def test_wrap_keeps_wide_letters_inside(self):
        m = load()
        for r in m.wrap("가나다라마바사아자차", 7):
            self.assertLessEqual(m.width(r), 7)

    def test_say_modes(self):
        m = load()
        d = tempfile.mkdtemp()
        fake = os.path.join(d, "ap")
        log = os.path.join(d, "log")
        with open(fake, "w") as f:
            f.write('#!/bin/sh\necho "$@" >> %s\necho \'{"ok":true,"code":"asked"}\'\n' % log)
        os.chmod(fake, 0o755)
        m.BIN = fake
        self.assertEqual(m.say(d, "hello"), "")
        self.assertEqual(m.say(d, "/do fix it"), "")
        self.assertEqual(open(log).read().splitlines(), ["say --project %s --ask hello" % d, "say --project %s --do fix it" % d])
        m.BIN = os.path.join(d, "missing")
        self.assertNotEqual(m.say(d, "x"), "")


if __name__ == "__main__":
    unittest.main()

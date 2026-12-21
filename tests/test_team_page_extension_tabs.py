import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import shutil
import os
import sys
import tempfile
import time
import unittest

_BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, _BIN)
import hivemux_ext  # noqa: E402

FAKES = {
    "good": 'printf "Autopilot\\thttp://127.0.0.1:47820/?t=abc\\n"',
    # an address on another computer is not a page of this one
    "far": 'printf "Elsewhere\\thttps://example.com/\\n"',
    "slow": "sleep 5; printf 'Late\\thttp://127.0.0.1:1/\\n'",
    "old": "echo 'unknown command page' >&2; exit 2",
    "junk": "echo 'Usage: hivemux-junk [options]'",
}


class ExtensionPagesTest(unittest.TestCase):
    """The team page's extra tabs: pages extensions give for a project, on this computer only"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hivemux-ext-pages-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.rec = os.path.join(self.tmp, "asked")
        for name, body in FAKES.items():
            p = os.path.join(self.tmp, "hivemux-" + name)
            with open(p, "w") as f:
                f.write("#!/bin/sh\necho \"$*\" >> '%s'\n%s\n" % (self.rec, body))
            os.chmod(p, 0o755)
        self.path = os.environ["PATH"]
        os.environ["PATH"] = self.tmp + ":/usr/bin:/bin"

    def tearDown(self):
        os.environ["PATH"] = self.path

    def test_parse(self):
        self.assertEqual(hivemux_ext.parse("A\thttp://localhost:8/x\nB\thttp://10.0.0.1:8/\nC\tftp://127.0.0.1:1/\nbad line\n"), [("A", "http://localhost:8/x")])

    def test_only_local_pages_and_nothing_waits_long(self):
        t = time.time()
        got = hivemux_ext.pages("/some/project", wait=3.0)   # room for a busy machine; the slow one needs 5
        self.assertLess(time.time() - t, 4.5)
        self.assertEqual(got, [("Autopilot", "http://127.0.0.1:47820/?t=abc")])
        with open(self.rec) as f:
            self.assertIn("page /some/project", f.read())


if __name__ == "__main__":
    unittest.main()

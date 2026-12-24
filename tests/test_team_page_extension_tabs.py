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


class ShellHidesExtensionsTest(unittest.TestCase):
    """In the phone app's shell no extension entry is drawn: ext.js stays out and the page hides any left over."""

    @unittest.skipUnless(shutil.which("node"), "node is needed to run the page's script")
    def test_ext_js_does_nothing_in_the_shell(self):
        import subprocess
        share = os.path.join(_BIN, "..", "share", "office")
        js = ("const vm=require('vm'),fs=require('fs');let used=0;const sb={URLSearchParams,location:{search:'?shell=1',pathname:'/team'},window:{name:''},"
              "document:{documentElement:{lang:'en'},querySelector(){used++;return null}},localStorage:{getItem(){used++;return null},setItem(){}},"
              "fetch(){used++;return Promise.reject()},setTimeout(){used++}};sb.globalThis=sb;vm.createContext(sb);"
              "vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),sb);console.log(used)")
        r = subprocess.run(["node", "-e", js, os.path.join(share, "ext.js")], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.stdout.strip(), "0", r.stderr)

    def test_the_page_hides_extension_entries_in_caps_mode(self):
        with open(os.path.join(_BIN, "..", "share", "office", "team.html"), encoding="utf-8") as f:
            self.assertIn("body.hm-caps [data-ext]", f.read())


if __name__ == "__main__":
    unittest.main()

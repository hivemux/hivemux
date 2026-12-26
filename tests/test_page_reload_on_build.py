import tests  # noqa: F401  guard
import json
import os
import subprocess
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class BuildEndpoint(unittest.TestCase):
    def test_build_served_and_pages_watch_it(self):
        src = (ROOT / "bin" / "hivemux-office").read_text(encoding="utf-8")
        self.assertIn('path == "/build"', src)
        js = (ROOT / "share" / "office" / "ext.js").read_text(encoding="utf-8")
        self.assertIn("fetch('/build'", js)
        self.assertIn("!typed()", js)
        self.assertIn("get('shell') !== '1' && window.name !== 'hm-shell') watch();", js)   # no polling in the phone shell
        self.assertIn("edited.add(e.target)", js)   # boxes the page filled itself do not hold the reload
        self.assertIn("hmFrameTyped", js)
        self.assertIn("hivemux-typed", (ROOT / "share" / "office" / "ext.html").read_text(encoding="utf-8"))
        self.assertIn("hivemux-typed", src)   # the extension frame reports typed text to the page
        # every office page loads ext.js
        for page in ("team", "building", "artifacts", "ext"):
            self.assertIn("ext.js", (ROOT / "share" / "office" / (page + ".html")).read_text(encoding="utf-8"))

    def test_build_answers_over_http(self):
        d = tempfile.mkdtemp()
        port = 47561
        env = dict(os.environ, HIVEMUX_OFFICE_PORT=str(port), HIVEMUX_OFFICE_DIR=d)
        p = subprocess.Popen(["python3", str(ROOT / "bin" / "hivemux-office"), "serve"], env=env,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            body = None
            for _ in range(40):
                try:
                    body = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/build", timeout=1))
                    break
                except Exception:
                    time.sleep(0.5)
            self.assertTrue(body and body.get("build"))
        finally:
            p.terminate()
            p.wait(5)


if __name__ == "__main__":
    unittest.main()

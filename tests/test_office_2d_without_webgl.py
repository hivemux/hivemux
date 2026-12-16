import importlib.machinery
import importlib.util
import os
import sys
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_office_2d", os.path.join(BIN, "hivemux-office"))
office = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(office)

class Office2dTest(unittest.TestCase):
    """A computer with no WebGL 2 opens the office at /2d (or /): the server hands it the page and the scripts that
    draw the flat office, and the page script chooses the flat drawing when WebGL 2 is missing"""

    def get(self, path):
        """Ask the office's own request handler for a page, with no socket"""
        h = office.Handler.__new__(office.Handler)
        h.path = path
        h.headers = {"Host": "127.0.0.1:7777"}
        h.server = type("S", (), {"server_port": 7777})()
        got = {}
        h.send = lambda code, body, ctype="application/json", headers=(): got.update(code=code, body=body)
        h.do_GET()
        body = got["body"]
        return got["code"], body.decode() if isinstance(body, bytes) else body

    def test_2d_address_serves_the_office_with_its_flat_drawing(self):
        status, page = self.get("/2d")
        self.assertEqual(status, 200)
        self.assertIn('src="/building.js"', page)
        self.assertIn('src="/bees2d.js"', page)
        self.assertIn("no 3D graphics (WebGL 2)", page)       # the note shown when the office is in 2D
        for script in ("/building.js", "/bees2d.js"):
            code, body = self.get(script)
            self.assertEqual(code, 200, script)
            self.assertTrue(body.strip(), script)
        _, js = self.get("/building.js")
        self.assertIn("const FLAT = !GL2 ||", js)             # no WebGL 2 -> flat office
        self.assertIn("getContext('webgl2')", js)


if __name__ == "__main__":
    unittest.main()

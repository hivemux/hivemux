import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import http.server
import importlib.machinery
import importlib.util
import json
import os
import sys
import threading
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_office_reuse", os.path.join(BIN, "hivemux-office"))
office = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(office)


def stub(state):
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, body):
            b = json.dumps(body).encode()
            self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

        def do_GET(self):
            self.reply({"seen": state["seen"], "nav": state["nav"]})

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            state["asked"] = json.loads(self.rfile.read(n))["path"]
            state["nav"] = True
            if state["takes"]:
                state["nav"] = False
            self.reply({})
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envprobe  # noqa: E402


@unittest.skipUnless(envprobe.loopback(), "this environment does not allow a server on 127.0.0.1")
class ReuseWindowTest(unittest.TestCase):
    def setUp(self):
        self.saved = (office.secret, office.front_browser)
        office.secret = lambda make=False: "x"
        office.front_browser = lambda port: None

    def tearDown(self):
        office.secret, office.front_browser = self.saved

    def run_with(self, go=True, home=False, **st):
        state = {"seen": None, "nav": False, "takes": False, **st}
        srv = stub(state)
        try:
            return office.reuse_window(srv.server_port, "/team", go, home), state
        finally:
            srv.shutdown()

    def test_open_window_takes_the_page_and_no_other_opens(self):
        ok, st = self.run_with(seen=3.0, takes=True)
        self.assertTrue(ok)
        self.assertEqual(st["asked"], "/team")

    def test_the_office_button_brings_the_window_forward_and_leaves_its_page(self):
        ok, st = self.run_with(go=False, seen=3.0, takes=True)
        self.assertTrue(ok)
        self.assertNotIn("asked", st)       # the team page stays a team page

    def test_the_office_button_on_this_computers_screen_sends_home(self):
        # a page about another computer (the connect window opened it) goes to this computer's building
        ok, st = self.run_with(go=False, home=True, seen=3.0, takes=True)
        self.assertTrue(ok)
        self.assertEqual(st["asked"], "home")

    def test_no_page_has_asked_lately_means_none_is_open(self):
        for seen in (None, office.PAGE_ALIVE + 1):
            ok, st = self.run_with(seen=seen)
            self.assertFalse(ok)
            self.assertNotIn("asked", st)

    def test_a_window_started_a_moment_ago_is_waited_for_not_doubled(self):
        import tempfile, time
        state = {"seen": None, "nav": False, "takes": True}
        srv = stub(state)
        with tempfile.TemporaryDirectory() as d:
            saved = (office.OPENING, office.OFFICE_DIR)
            office.OPENING, office.OFFICE_DIR = os.path.join(d, "opening"), d
            try:
                self.assertFalse(office.opening_now())
                office.opened_now()
                self.assertTrue(office.opening_now())
                self.assertFalse(office.opening_now(time.time() + office.OPENING_FOR + 1))
                threading.Timer(1.0, lambda: state.update(seen=0.5)).start()     # its page loads and asks
                self.assertTrue(office.reuse_window(srv.server_port, "/team"))
                self.assertEqual(state["asked"], "/team")
            finally:
                office.OPENING, office.OFFICE_DIR = saved
                srv.shutdown()


if __name__ == "__main__":
    unittest.main()

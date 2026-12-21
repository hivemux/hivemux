"""A server left running from before a change to the office's code is told apart ("old") from the current one
("ours"), so the next open replaces it."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import http.server, importlib.machinery, importlib.util, os, socket, subprocess, sys, threading, time, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envprobe  # noqa: E402
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmoffice_p", os.path.join(BIN, "hivemux-office"))
O = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmoffice_p", l)); l.exec_module(O)


def serve(body):
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.end_headers(); self.wfile.write(body.encode())
        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


class PingStamp(unittest.TestCase):
    def check(self, body):
        srv = serve(body)
        self.addCleanup(srv.shutdown)
        self.addCleanup(srv.server_close)
        return O.ping(srv.server_port)

    @unittest.skipUnless(envprobe.loopback(), "this environment does not allow loopback networking")
    def test_same_code_is_ours(self):
        self.assertEqual(self.check(f"hivemux-office {O.SHARE} {O.STAMP} id={O.mac_id()}"), "ours")

    @unittest.skipUnless(envprobe.loopback(), "this environment does not allow loopback networking")
    def test_older_code_or_no_stamp_is_old(self):
        self.assertEqual(self.check(f"hivemux-office {O.SHARE} 0.0.0.1"), "old")
        self.assertEqual(self.check(f"hivemux-office {O.SHARE}"), "old")
        self.assertEqual(self.check(f"hivemux-office {O.SHARE} {O.STAMP}"), "old")      # before ids / id 이전

    @unittest.skipUnless(envprobe.loopback(), "this environment does not allow loopback networking")
    def test_another_macs_office_is_other(self):
        # hivemux-ports forwarded the other Mac's office to this port: same install and code, its own id
        other = O.mac_id("x" * 64)
        self.assertNotEqual(other, O.mac_id())
        self.assertEqual(self.check(f"hivemux-office {O.SHARE} {O.STAMP} id={other}"), "other")


class StopOld(unittest.TestCase):
    @unittest.skipUnless(envprobe.loopback(), "this environment does not allow loopback networking")
    def test_a_listener_that_is_not_an_office_is_left(self):
        # the ssh forwarding another Mac's older office (it answers with no id): stopping it cut the connection
        s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
        p = subprocess.Popen([sys.executable, "-c", "import http.server, sys; h = http.server.ThreadingHTTPServer(('127.0.0.1', int(sys.argv[1])), http.server.BaseHTTPRequestHandler); h.serve_forever()", str(port)])
        self.addCleanup(p.kill)
        for _ in range(50):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close(); break
            except OSError:
                time.sleep(.1)
        O.stop_old(port)
        self.assertIsNone(p.poll())

    def test_stamp_follows_the_newest_file(self):
        self.assertRegex(O.STAMP, r"^[^.]*\.?[\d.]*\.\d+$")
        self.assertGreater(int(O.STAMP.rsplit(".", 1)[1]), 1_700_000_000)


if __name__ == "__main__":
    unittest.main()


class WithDesign(unittest.TestCase):
    """An extension's page gets the office's colours and base, before </head>, whatever it already has"""

    def test_design_goes_before_the_end_of_head(self):
        out = O.with_design(b"<html><head><style>:root{--bg:red}</style></head><body>x</body></html>").decode()
        self.assertLess(out.index('id="hm-design"'), out.index("</head>"))
        self.assertGreater(out.index('id="hm-design"'), out.index("--bg:red"))     # after the page's own: it wins
        self.assertIn("--accent", out)
        self.assertIn('data-theme="dark"', out)

    def test_a_page_with_no_head_still_gets_it(self):
        out = O.with_design(b"<p>x</p>").decode()
        self.assertTrue(out.startswith("<style"))

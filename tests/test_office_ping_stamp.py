"""A server left running from before a change to the office's code is told apart ("old") from the current one
("ours"), so the next open replaces it."""
import http.server, importlib.machinery, importlib.util, os, sys, threading, unittest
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
        self.assertEqual(self.check(f"hivemux-office {O.SHARE} {O.STAMP}"), "ours")

    @unittest.skipUnless(envprobe.loopback(), "this environment does not allow loopback networking")
    def test_older_code_or_no_stamp_is_old(self):
        self.assertEqual(self.check(f"hivemux-office {O.SHARE} 0.0.0.1"), "old")
        self.assertEqual(self.check(f"hivemux-office {O.SHARE}"), "old")

    def test_stamp_follows_the_newest_file(self):
        self.assertRegex(O.STAMP, r"^[^.]*\.?[\d.]*\.\d+$")
        self.assertGreater(int(O.STAMP.rsplit(".", 1)[1]), 1_700_000_000)


if __name__ == "__main__":
    unittest.main()

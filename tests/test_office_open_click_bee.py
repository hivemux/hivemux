"""The 3D bee office: opening it lists every Claude session as a bee (GET /state), and clicking a bee (the page's
POST /goto with that bee's pane, share/office/building.js) takes the terminal to that session."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_office_open", os.path.join(BIN, "hivemux-office"))
office = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(office)

PORT = 4567


def pane(pid, session, state, name):
    f = dict.fromkeys(office.FIELDS, "")
    f.update(pane_id=pid, session_name=session, window_index="0", window_name="claude", pane_current_command="node",
             **{"@claude_session": "sid-" + pid, "@claude_state": state, "@claude_name": name})
    return office.US.join(f[k] for k in office.FIELDS)


PANES = "\n".join([pane("%1", "alpha", "run", "build"), pane("%2", "beta", "wait", "review"), pane("%3", "beta", "idle", "docs")])


def fake_tmux(*a):
    return PANES + "\n" if a[:1] == ("list-panes",) else ""


class Wire:
    """One request through office.Handler, with no socket"""
    def __init__(self, method, path, body=None):
        h = office.Handler.__new__(office.Handler)
        raw = json.dumps(body).encode() if body is not None else b""
        h.headers = {"Host": "127.0.0.1:%d" % PORT, "Origin": "http://127.0.0.1:%d" % PORT, "Content-Length": str(len(raw)),
                     "Sec-Fetch-Site": "same-origin"}
        h.path, h.rfile, h.wfile = path, io.BytesIO(raw), io.BytesIO()
        h.server = mock.Mock(server_port=PORT)
        h.request_version, h.command, h.client_address, h.requestline = "HTTP/1.1", method, ("127.0.0.1", 1), ""
        getattr(h, "do_" + method)()
        head, _, rest = h.wfile.getvalue().partition(b"\r\n\r\n")
        self.status = int(head.split()[1])
        self.json = json.loads(rest)


class OfficeOpenTest(unittest.TestCase):
    def test_every_session_is_a_bee_and_clicking_one_jumps_to_its_pane(self):
        with tempfile.TemporaryDirectory() as d:
            ext = mock.Mock(); ext.state.return_value = []
            remotes = mock.Mock(); remotes.list.return_value = []
            weather = mock.Mock(); weather.state.return_value = None
            stack = contextlib.ExitStack()
            self.addCleanup(stack.close)
            po = lambda obj, name, val: stack.enter_context(mock.patch.object(obj, name, val))
            po(office, "tmux", fake_tmux); po(office.bees, "tmux", fake_tmux)
            po(office.bees, "ROSTER", os.path.join(d, "bees.json")); po(office.bees, "LEDGER", os.path.join(d, "honey.log"))
            po(office.bees, "DATA", d); po(office.bees, "ranks", lambda: {})
            po(office, "DATA", d); po(office, "ORDER_FILE", os.path.join(d, "order"))
            po(office, "letters", lambda: []); po(office, "limits", lambda: {}); po(office, "team_of", lambda p: {})
            po(office, "lang", lambda: "en"); po(office, "display_name", lambda: "mac"); po(office, "update_info", lambda: None)
            po(office, "place_setting", lambda: ""); po(office, "merged_ext", lambda *a: []); po(office, "take_nav", lambda: None)
            front, goto = mock.Mock(), mock.Mock(return_value=True)
            po(office, "front_terminal", front); po(office, "goto", goto)
            for k, v in dict(exts=ext, remotes=remotes, weather=weather, secret="s").items():
                po(office.Handler, k, v)
            if True:
                state = Wire("GET", "/state")
                self.assertEqual(state.status, 200)
                sessions = state.json["offices"][0]["sessions"]
                bees = state.json["offices"][0]["bees"]
                self.assertEqual([s["pane"] for s in sessions], ["%1", "%2", "%3"])
                self.assertEqual([s["bee"] for s in sessions], ["alpha/build", "beta/review", "beta/docs"])
                self.assertEqual([s["state"] for s in sessions], ["run", "wait", "idle"])
                self.assertEqual(set(bees), {"alpha/build", "beta/review", "beta/docs"})

                clicked = sessions[1]        # the page posts the clicked bee's pane
                res = Wire("POST", "/goto", {"pane": clicked["pane"], "ssh": None})
                self.assertEqual((res.status, res.json), (200, {"ok": True}))
                goto.assert_called_once_with("%2")
                front.assert_called_once()


if __name__ == "__main__":
    unittest.main()

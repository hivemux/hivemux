"""`team send --replaces`: only the named messages are settled; older-hash detection is a printed hint and closes nothing."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import contextlib, importlib.machinery, importlib.util, io, os, subprocess, sys, tempfile, unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
import hivemux_inbox as hi
loader = importlib.machinery.SourceFileLoader("hivemux_team_rp", os.path.join(BIN, "hivemux-team"))
spec = importlib.util.spec_from_loader("hivemux_team_rp", loader)
team = importlib.util.module_from_spec(spec)
loader.exec_module(team)


def repo():
    d = tempfile.mkdtemp()
    g = lambda *a: subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t", *a], capture_output=True, text=True, check=True).stdout.strip()
    g("init", "-q")
    out = []
    for n in "ab":
        open(os.path.join(d, n), "w").write(n)
        g("add", "."); g("commit", "-q", "-m", n)
        out.append(g("rev-parse", "--short", "HEAD"))
    return d, out


class Replaces(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ)          # these model a plain terminal, not a Claude window
        env.start()
        self.addCleanup(env.stop)
        for k in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID"):
            os.environ.pop(k, None)
        self.d, (self.a, self.b) = repo()
        self.ib = hi.Inbox(self.d)
        self.saved = (team.inbox_of, team.send_msg, team._my_pane, team._foreign_caller)
        team.inbox_of = lambda s=None: (self.ib, "S", self.d)
        team.send_msg = lambda session, to, text, frm="", kind="action", at=0: (self.ib.send(to, frm or "user", text, kind, at), False)
        team._my_pane = lambda: None
        team._foreign_caller = lambda s: ""

    def tearDown(self):
        team.inbox_of, team.send_msg, team._my_pane, team._foreign_caller = self.saved

    def send(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            team.tell_cmd("S", list(args))
        return out.getvalue()

    def gone(self, mid):
        return os.path.exists(self.ib.path("qa", mid, "closed")) or self.ib.state("qa", mid) == "withdrawn"

    def test_newer_hash_without_replaces_closes_nothing_and_hints(self):
        old = self.ib.send("qa", "user", f"check {self.a}")
        out = self.send("qa", f"check {self.b}")
        self.assertFalse(self.gone(old))
        self.assertIn(f"m{old}", out)
        self.assertIn("--replaces", out)

    def test_replaces_settles_only_the_named_ids(self):
        withdrawn = self.ib.send("qa", "user", "one")
        typed = self.ib.send("qa", "user", "two")
        self.ib.deliver("qa", lambda r, t: True)       # the first two are typed now
        third = self.ib.send("qa", "user", "three")    # never typed
        keep = self.ib.send("qa", "user", "four")
        out = self.send("qa", "new", "--replaces", f"m{typed},{third}")
        self.assertTrue(self.gone(typed) and self.gone(third))
        self.assertFalse(self.gone(keep))
        self.assertEqual(self.ib.state("qa", third), "withdrawn")
        self.assertIn(f"m{typed}", out); self.assertIn(f"m{third}", out)

    def test_receiver_text_names_the_replaced_ids_only_with_replaces(self):
        old = self.ib.send("qa", "user", "old")
        self.send("qa", "plain")
        self.send("qa", "new", "--replaces", f"m{old}")
        bodies = [self.ib.message("qa", i)["body"] for i in self.ib.ids("qa")]
        self.assertFalse(any("replaces" in b or "대체" in b for b in bodies[1:2]))
        self.assertTrue(any(f"m{old}" in b and ("replaces" in b or "대체" in b) for b in bodies[2:]))

    def test_id_from_another_sender_or_team_is_refused_and_nothing_sent(self):
        theirs = self.ib.send("qa", "lead", "from lead")
        before = self.ib.ids("qa")
        with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()):
            self.send("qa", "new", "--replaces", f"m{theirs}")
        self.assertNotEqual(e.exception.code, 0)
        other = hi.Inbox(tempfile.mkdtemp()).send("qa", "user", "other team")
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            self.send("qa", "new", "--replaces", f"m{other}")
        self.assertEqual(self.ib.ids("qa"), before)
        self.assertFalse(self.gone(theirs))

    def test_multi_job_old_message_is_untouched_and_not_hinted(self):
        old = self.ib.send("qa", "user", f"(A) core {self.a} (B) remote ba2b388")
        out = self.send("qa", f"check {self.b}")
        self.assertFalse(self.gone(old))
        self.assertNotIn(f"m{old}", out)


if __name__ == "__main__":
    unittest.main()

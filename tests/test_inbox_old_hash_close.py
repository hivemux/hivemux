"""A newer per-hash check request from the same sender closes the older one for a descendant commit (and only then)."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, subprocess, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bin"))
import hivemux_inbox as hi


def repo():
    d = tempfile.mkdtemp()
    g = lambda *a: subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t", *a], capture_output=True, text=True, check=True).stdout.strip()
    g("init", "-q")
    out = []
    for n in "abc":
        open(os.path.join(d, n), "w").write(n)
        g("add", "."); g("commit", "-q", "-m", n)
        out.append(g("rev-parse", "--short", "HEAD"))
    g("checkout", "-q", "-b", "side", out[0])
    open(os.path.join(d, "x"), "w").write("x")
    g("add", "."); g("commit", "-q", "-m", "x")
    return d, out, g("rev-parse", "--short", "HEAD")


class OldHashCloseTest(unittest.TestCase):
    def closed(self, ib, mid):
        return os.path.exists(ib.path("qa", mid, "closed")) or ib.state("qa", mid) == "withdrawn"

    def test_descendant_request_closes_older_same_sender_only(self):
        d, (a, b, c), side = repo()
        ib = hi.Inbox(d)
        old = ib.send("qa", "lead", f"check {a} full suite")
        other = ib.send("qa", "core", f"check {a} too")
        unrelated = ib.send("qa", "lead", f"check {side} on a side branch")
        plain = ib.send("qa", "lead", "no hash here")
        new = ib.send("qa", "lead", f"check {c} full suite")
        self.assertTrue(self.closed(ib, old))
        self.assertTrue(self.closed(ib, unrelated) is False)
        self.assertFalse(self.closed(ib, other))
        self.assertFalse(self.closed(ib, plain))
        self.assertFalse(self.closed(ib, new))

    def test_same_hash_or_older_hash_does_not_close(self):
        d, (a, b, c), side = repo()
        ib = hi.Inbox(d)
        m1 = ib.send("qa", "lead", f"check {c}")
        ib.send("qa", "lead", f"check {c} again")
        ib.send("qa", "lead", f"check {a}")
        self.assertFalse(self.closed(ib, m1))

    def test_other_team_folder_is_untouched(self):
        d, (a, b, c), _ = repo()
        e = tempfile.mkdtemp()
        theirs = hi.Inbox(e).send("qa", "lead", f"check {a}")
        hi.Inbox(d).send("qa", "lead", f"check {a}")
        hi.Inbox(d).send("qa", "lead", f"check {c}")
        self.assertFalse(os.path.exists(hi.Inbox(e).path("qa", theirs, "closed")))


if __name__ == "__main__":
    unittest.main()

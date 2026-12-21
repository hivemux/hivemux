"""A team role resting (Stop) or starting kicks the inbox runner, only when an action message still waits."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, re, subprocess, tempfile, time, unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "hivemux-hook")


class KickTest(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.t, ".hivemux", "inbox", "dev"))
        os.makedirs(os.path.join(self.t, "bin"))
        self.kicked = os.path.join(self.t, "kicked")
        for name, body in (("tmux", f'case "$*" in *teamdir*) echo {self.t}/.hivemux;; *session_name*) echo sess;; esac'),
                           ("hivemux-team", f'echo "$*" >> {self.kicked}')):
            p = os.path.join(self.t, "bin", name)
            open(p, "w").write("#!/bin/sh\n" + body + "\n")
            os.chmod(p, 0o755)
        fn = re.search(r"^inbox_kick\(\) \{.*?^\}", open(HOOK).read(), re.S | re.M).group(0)
        self.script = fn.replace('$(dirname "$0")', os.path.join(self.t, "bin")) + "\ninbox_kick\n"

    def msg(self, kind="action", ext=None):
        p = os.path.join(self.t, ".hivemux", "inbox", "dev", "aa.msg")
        open(p, "w").write(f"from: lead\nkind: {kind}\nat: 1\n---\nhi\n")
        if ext:
            open(p[:-3] + ext, "w").close()

    def kick(self, expect=False):
        subprocess.run(["bash", "-c", self.script], env=dict(os.environ, TMUX_BIN=os.path.join(self.t, "bin", "tmux"), TMUX_PANE="%1"))
        # the runner starts in the background: wait for it when one is expected, else give it a moment to wrongly start
        end = time.time() + (10 if expect else 0.3)
        while time.time() < end and not (os.path.exists(self.kicked) and os.path.getsize(self.kicked)):
            time.sleep(0.02)
        return open(self.kicked).read() if os.path.exists(self.kicked) else ""

    def test_a_waiting_message_starts_the_runner(self):
        self.msg()
        self.assertEqual(self.kick(expect=True).strip(), "-s sess inbox run")

    def test_acked_stuck_or_fyi_only_start_nothing(self):
        for kind, ext in (("action", "acked"), ("action", "stuck"), ("fyi", None)):
            self.msg(kind, ext)
            self.assertEqual(self.kick(), "", (kind, ext))
            for n in os.listdir(os.path.join(self.t, ".hivemux", "inbox", "dev")):
                os.remove(os.path.join(self.t, ".hivemux", "inbox", "dev", n))


if __name__ == "__main__":
    unittest.main()

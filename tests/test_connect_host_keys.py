import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import pty
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CONNECT = os.path.join(HERE, "..", "bin", "hivemux-connect")


def keygen(d, name):
    path = os.path.join(d, name)
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", path], check=True)
    return open(path + ".pub").read().split()[:2]       # type, base64


class Sandbox:
    """HOME + data dir + a fake ssh that logs its args and answers by a mode file; a fake ssh-keyscan."""

    def __init__(self, case):
        self.d = tempfile.mkdtemp()
        case.addCleanup(lambda: subprocess.run(["rm", "-rf", self.d]))
        os.makedirs(os.path.join(self.d, ".ssh"))
        self.log = os.path.join(self.d, "ssh.log")
        self.mode = os.path.join(self.d, "mode")
        self.scan = os.path.join(self.d, "scan")
        self.port = os.path.join(self.d, "port")
        self.ssh = os.path.join(self.d, "fakessh")
        with open(self.ssh, "w") as f:
            f.write('#!/bin/sh\n'
                    'for a in "$@"; do [ "$a" = -G ] && { echo "hostname 192.0.2.4"; echo "port $(cat "%s" 2>/dev/null || echo 22)"; exit 0; }; done\n'
                    'echo "$@" >> "%s"\n'
                    'case "$(cat "%s" 2>/dev/null)" in\n'
                    '  changed) echo "@@@ WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED! @@@" >&2; exit 255 ;;\n'
                    '  unknown) echo "Host key verification failed." >&2; exit 255 ;;\n'
                    '  *) echo "hivemux 0.1.126"; exit 0 ;;\n'
                    'esac\n' % (self.port, self.log, self.mode))
        os.chmod(self.ssh, 0o755)
        self.keyscan = os.path.join(self.d, "fakescan")
        with open(self.keyscan, "w") as f:
            f.write('#!/bin/sh\ncat "%s" 2>/dev/null\n' % self.scan)
        os.chmod(self.keyscan, 0o755)
        self.env = {"PATH": "/usr/bin:/bin", "HOME": self.d, "XDG_DATA_HOME": self.d, "TMPDIR": self.d,
                    "HIVEMUX_LANG": "en", "HIVEMUX_PORTS": "0", "LANG": "C",
                    "HIVEMUX_SSH": self.ssh, "HIVEMUX_KEYSCAN": self.keyscan}
        self.known = os.path.join(self.d, "hivemux", "known_hosts")
        self.user_known = os.path.join(self.d, ".ssh", "known_hosts")

    def set_mode(self, m):
        open(self.mode, "w").write(m)

    def set_scan(self, host, key):
        open(self.scan, "w").write("%s %s %s\n" % (host, key[0], key[1]))

    def run(self, *args, tty_input=None):
        if tty_input is None:
            return subprocess.run(["/bin/bash", CONNECT, *args], env=self.env, cwd=self.d, stdin=subprocess.DEVNULL,
                                  capture_output=True, text=True, timeout=30)
        master, slave = pty.openpty()
        os.write(master, tty_input.encode())
        r = subprocess.run(["/bin/bash", CONNECT, *args], env=self.env, cwd=self.d, stdin=slave,
                           capture_output=True, text=True, timeout=30)
        os.close(master)
        os.close(slave)
        return r


class ConnectHostKeysTest(unittest.TestCase):
    def test_add_pins_key_to_own_file_and_takes_over_the_user_file_lines(self):
        sb = Sandbox(self)
        k = keygen(sb.d, "a")
        open(sb.user_known, "w").write("192.0.2.4 %s %s\n" % tuple(k))
        r = sb.run("--add", "host-a")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        args = open(sb.log).read()
        self.assertIn("HostKeyAlias=host-a", args)
        self.assertIn("UserKnownHostsFile=" + sb.known, args)
        self.assertIn("host-a %s %s" % tuple(k), open(sb.known).read())
        # the user's file is not touched
        self.assertEqual(open(sb.user_known).read(), "192.0.2.4 %s %s\n" % tuple(k))

    def test_non_22_port_is_stored_under_the_bare_alias(self):
        sb = Sandbox(self)
        k = keygen(sb.d, "a")
        open(sb.port, "w").write("22022")
        open(sb.user_known, "w").write("[192.0.2.4]:22022 %s %s\n" % tuple(k))
        r = sb.run("--add", "host-a")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("host-a %s %s" % tuple(k), open(sb.known).read())
        self.assertNotIn("[host-a]", open(sb.known).read())

    def test_losing_the_user_file_does_not_matter_afterwards(self):
        sb = Sandbox(self)
        k = keygen(sb.d, "a")
        open(sb.user_known, "w").write("192.0.2.4 %s %s\n" % tuple(k))
        sb.run("--add", "host-a")
        os.remove(sb.user_known)
        r = sb.run("--hostkey-opts", "host-a")
        self.assertIn("UserKnownHostsFile=" + sb.known, r.stdout.split())
        self.assertIn("host-a %s %s" % tuple(k), open(sb.known).read())

    def test_changed_key_new_one_is_explained_and_never_advises_keygen_R(self):
        sb = Sandbox(self)
        a, b = keygen(sb.d, "a"), keygen(sb.d, "b")
        os.makedirs(os.path.dirname(sb.known))
        open(sb.known, "w").write("host-a %s %s\n" % tuple(a))
        sb.set_mode("changed")
        sb.set_scan("192.0.2.4", b)
        r = sb.run("--add", "host-a")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertNotIn("ssh-keygen -R", r.stdout + r.stderr)
        self.assertIn("never saved before", r.stderr)
        self.assertIn("hivemux connect --trust host-a", r.stderr)      # no terminal: how to trust it
        self.assertIn(a[1], open(sb.known).read())                    # nothing replaced

    def test_changed_key_seen_under_another_name_says_so(self):
        sb = Sandbox(self)
        a, b = keygen(sb.d, "a"), keygen(sb.d, "b")
        os.makedirs(os.path.dirname(sb.known))
        open(sb.known, "w").write("host-a %s %s\nmini %s %s\n" % (*a, *b))
        sb.set_mode("changed")
        sb.set_scan("192.0.2.4", b)
        r = sb.run("--add", "host-a")
        self.assertIn("another name (mini)", r.stderr)

    def test_trust_asks_and_replaces_only_after_yes(self):
        sb = Sandbox(self)
        a, b = keygen(sb.d, "a"), keygen(sb.d, "b")
        os.makedirs(os.path.dirname(sb.known))
        open(sb.known, "w").write("host-a %s %s\nmini %s %s\n" % (*a, *a))
        sb.set_scan("192.0.2.4", b)
        r = sb.run("--trust", "host-a", tty_input="n\n")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(a[1], open(sb.known).read())
        self.assertNotIn(b[1], open(sb.known).read())
        r = sb.run("--trust", "host-a", tty_input="y\n")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = open(sb.known).read()
        self.assertIn("host-a %s %s" % tuple(b), text)
        self.assertIn("mini %s %s" % tuple(a), text)                  # other names kept
        self.assertTrue(os.path.exists(sb.known + ".bak"))

    def test_unknown_host_in_batch_is_a_clear_message(self):
        sb = Sandbox(self)
        sb.set_mode("unknown")
        r = sb.run("--add", "h1")
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("host key of this computer is not trusted yet", r.stderr)
        self.assertNotIn("verification failed", r.stderr)


if __name__ == "__main__":
    unittest.main()

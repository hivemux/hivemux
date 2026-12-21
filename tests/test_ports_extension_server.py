import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os
import re
import subprocess
import sys
import tempfile
import unittest
import importlib.util
from importlib.machinery import SourceFileLoader

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
# load_module() is gone from newer Python (the CI's macOS has one); exec_module works on every version
_spec = importlib.util.spec_from_loader("hivemux_ports", SourceFileLoader("hivemux_ports", os.path.join(BIN, "hivemux-ports")))
ports = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ports)

FAKE_TMUX = r'''#!/bin/sh
[ "$1" = display ] && echo 999
exit 0
'''

# One process, 200: detached (parent 1), or inside the tmux tree (parent 999, the tmux server) with FAKE_PPID=999
FAKE_PS = r'''#!/bin/sh
case "$*" in
  *"-o uid="*) echo "200 ${FAKE_PPID:-1} $(id -u) $FAKE_COMM" ;;
  *"pid= -o command="*) echo "200 $FAKE_ARGS" ;;
  *command=*) echo "$FAKE_ARGS" ;;
  *) echo "200 ${FAKE_PPID:-1}" ;;
esac
'''

FAKE_LSOF = r'''#!/bin/sh
case "$*" in
  *cwd*) printf 'p200\nn%s\n' "${FAKE_CWD:-$HOME/project}" ;;
  *LISTEN*) case "$*" in *200*) printf 'p200\nc%s\nn127.0.0.1:%s\n' "${FAKE_COMM##*/}" "${FAKE_PORT:-47820}" ;; esac ;;
esac
'''


class DetachedServerTest(unittest.TestCase):
    def listed(self, comm, args, ppid="1", port="47820", cwd=None):
        with tempfile.TemporaryDirectory() as tmp:
            for name, body in (("tmux", FAKE_TMUX), ("ps", FAKE_PS), ("lsof", FAKE_LSOF), ("pgrep", "#!/bin/sh\n")):
                with open(os.path.join(tmp, name), "w") as f:
                    f.write(body)
                os.chmod(os.path.join(tmp, name), 0o755)
            # the script puts Homebrew first in PATH: keep the fakes ahead of it
            script = ports.REMOTE.replace("PATH=/opt/homebrew/bin:/usr/local/bin:$PATH", "PATH=$PATH", 1)
            # other tests may leave XDG_DATA_HOME set: the worktree folder is under HOME here
            env = dict({k: v for k, v in os.environ.items() if k != "XDG_DATA_HOME"}, HOME=tmp, PATH=tmp + os.pathsep + os.environ.get("PATH", ""),
                       FAKE_COMM=comm, FAKE_ARGS=args, FAKE_PPID=ppid, FAKE_PORT=port,
                       FAKE_CWD=(cwd or "$HOME/project").replace("$HOME", tmp))
            out = subprocess.run(["/bin/sh", "-c", script], env=env, capture_output=True, text=True, timeout=60).stdout
            return any(l.startswith(port + " ") for l in out.splitlines())

    def test_an_extension_program_is_listed(self):
        self.assertTrue(self.listed("/x/target/release/hivemux-autopilot", "/x/target/release/hivemux-autopilot inbox /p"))
        self.assertTrue(self.listed("/h/.cargo/bin/hivemux-autopilot", "/h/.cargo/bin/hivemux-autopilot inbox /p"))

    def test_hivemux_own_servers_are_not(self):
        self.assertFalse(self.listed("/usr/bin/python3", "python3 /h/bin/hivemux-office --serve", port="47380"))
        self.assertFalse(self.listed("hivemux-office", "python3 /h/bin/hivemux-office --serve", port="47380"))
        self.assertFalse(self.listed("Python", "Python bin/hivemux-office serve", port="47381"))
        self.assertFalse(self.listed("Python", "Python bin/hivemux-switch", port="47820"))

    def test_office_preview_is_forwarded(self):
        # HIVEMUX_OFFICE_PORT=47500 nohup bin/hivemux-office serve & from a worktree (dot folder): the other Mac sees it
        wt = "$HOME/.local/share/hivemux/worktrees/hivemux/team-core"
        self.assertTrue(self.listed("Python", "Python bin/hivemux-office serve", port="47500", cwd=wt))
        self.assertTrue(self.listed("Python", "/x/Python /h/bin/hivemux-office serve", port="47510", cwd=wt.replace("worktrees", "worktrees.noindex")))
        self.assertFalse(self.listed("Python", "Python bin/hivemux-office serve", port="47380", cwd=wt))
        # other dot folders stay out; unknowable when the fake HOME sits under /tmp (forwarded on purpose)
        if not re.match(r"/(private/)?tmp(/|$)", os.path.realpath(tempfile.gettempdir())):
            self.assertFalse(self.listed("node", "node /h/.cache/x/server.js", cwd="$HOME/.cache/x"))

    def test_office_started_inside_tmux_is_not_forwarded(self):
        # started from a pane (its parent alive): the other Mac got this office on its own localhost:47380
        self.assertFalse(self.listed("Python", "/x/Python /h/bin/hivemux-office serve", ppid="999", port="47380"))
        self.assertTrue(self.listed("/x/target/release/hivemux-autopilot", "/x/target/release/hivemux-autopilot inbox /p", ppid="999"))
        self.assertTrue(self.listed("node", "node /h/project/node_modules/.bin/vite", ppid="999"))


if __name__ == "__main__":
    unittest.main()

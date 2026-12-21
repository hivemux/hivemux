import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, subprocess, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PANES = os.path.join(HERE, "..", "bin", "hivemux-panes")

# A fake tmux driven by files in $FAKE_DIR: live (list-panes rows), ready (@hivemux-ready value), cmd (the pane's command),
# window (rows of list-panes -t <window>), missing (the pane number does not exist)
FAKE = r'''#!/bin/bash
# bin/hivemux_type.py send: `if -F ... ; send-keys ...` counts as the send-keys after ';'; "#{pane_id} #{pane_current_command}"
# is answered from this fake's own pane_current_command answer
case "$1" in if|if-shell) while [ $# -gt 0 ] && [ "$1" != ";" ]; do shift; done; [ $# -gt 0 ] || exit 0; shift; exec "$0" "$@" ;; esac
case "$*" in *'#{pane_id} #{pane_current_command}'*)
  t=; p=; for a; do [ "$p" = -t ] && t="$a"; p="$a"; done
  c="$("$0" display -p -t "$t" '#{pane_current_command}')" || exit 1
  [ -n "$c" ] || exit 0
  case "$t" in %*) echo "$t $c" ;; *) echo "%$t $c" ;; esac; exit 0 ;;   # stand-in id: % and the target
esac
d="$FAKE_DIR"
case "$1" in
  list-panes)
    case "$*" in
      *claude_session*) cat "$d/live" 2>/dev/null ;;
      *"-t "*) cat "$d/window" 2>/dev/null ;;
    esac ;;
  display-message|display)
    case "$*" in
      *pane_current_command*) [ -e "$d/missing" ] && case "$*" in *"main:0.5"*|*"main:0.6"*) exit 1 ;; esac; cat "$d/cmd" 2>/dev/null || echo zsh ;;
      *pane_id*) [ -e "$d/gone" ] && exit 1; case "$*" in *"-t %"*) a="$*"; echo "${a##*-t }" | cut -d' ' -f1 ;; *) echo %9 ;; esac ;;
      *) echo 4242 ;;
    esac ;;
  send-keys) shift; printf '%s\n' "$*" >> "$d/typed" ;;
  set) printf 'set %s\n' "$*" >> "$d/sets" ;;
  show) case "$*" in *hivemux-ready*) cat "$d/ready" 2>/dev/null ;; *resurrect-dir*) echo "$d/res" ;; *) exit 1 ;; esac ;;
  show-environment) exit 1 ;;
esac
exit 0
'''


class Env:
    def __init__(self, t):
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, "bin"))
        with open(os.path.join(self.tmp, "bin", "tmux"), "w") as f:
            f.write(FAKE)
        os.chmod(os.path.join(self.tmp, "bin", "tmux"), 0o755)
        self.data = os.path.join(self.tmp, "data")
        proj = os.path.join(self.tmp, "home", ".claude", "projects", "p")
        os.makedirs(proj)
        with open(os.path.join(proj, "sidA.jsonl"), "w") as f:
            f.write('{"type":"user","message":"hi"}\n')
        self.env = {"PATH": os.path.join(self.tmp, "bin") + os.pathsep + os.environ["PATH"], "HOME": os.path.join(self.tmp, "home"),
                    "XDG_DATA_HOME": self.data, "FAKE_DIR": self.tmp, "TMPDIR": self.tmp, "HIVEMUX_PANE_PIDS": ""}

    def w(self, name, text):
        with open(os.path.join(self.tmp, name), "w") as f:
            f.write(text)

    def run(self, arg):
        return subprocess.run(["bash", PANES, arg], env=self.env, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)

    def read(self, rel):
        try:
            with open(os.path.join(self.tmp, rel)) as f:
                return f.read()
        except OSError:
            return ""

    def tsv(self):
        return self.read("data/hivemux/panes.tsv")


class Restore(unittest.TestCase):
    def test_team_role_without_a_conversation_is_kept_with_its_role(self):
        e = Env(self)
        e.w("live", "main:0.1\t\t/work\t\tplanner\nmain:1.1\t\t\t\t\n")
        e.run("save")
        self.assertIn("main:0.1\tnone-planner\t/work\t\tplanner", e.tsv())
        self.assertEqual(len(e.tsv().strip().splitlines()), 1)

    def test_restore_puts_the_role_back_and_a_failed_pane_stays_in_the_map(self):
        e = Env(self)
        e.w("live", "main:0.1\tsidA\t/work\t\tplanner\n")
        e.run("save")
        e.w("live", "")                      # after the restart: nothing marked
        e.run("restore")
        self.assertIn("-p -t main:0.1 @hivemux-role planner", e.read("sets"))
        self.assertIn("claude --resume sidA", e.read("typed"))
        e.run("save")                        # the pane is still a shell: its row must survive
        self.assertIn("main:0.1\tsidA", e.tsv())
        e.w("live", "main:0.1\tsidA\t/work\t\tplanner\n")   # it came back
        e.run("save")
        self.assertEqual(e.read("data/hivemux/owed.tsv"), "")

    def test_a_pane_that_is_gone_is_given_up(self):
        e = Env(self)
        e.w("live", "main:0.1\tsidA\t/work\t\t\n")
        e.run("save"); e.w("live", ""); e.run("restore")
        e.w("gone", "")
        e.run("save")
        self.assertEqual(e.tsv(), "")

    def test_a_running_server_is_not_restored_into(self):
        e = Env(self)
        e.w("live", "main:0.1\tsidA\t/work\t\t\n")
        e.run("save"); e.w("ready", "1\n")
        e.run("restore")
        self.assertEqual(e.read("typed"), "")
        self.assertIn("server already running", e.read("data/hivemux/panes.log"))

    def test_a_moved_pane_number_finds_the_windows_idle_shell(self):
        e = Env(self)
        e.w("live", "main:0.5\tsidA\t/work\t\t\n")
        e.run("save"); e.w("live", "")
        e.w("missing", ""); e.w("window", "%7 hivemux-sidebar dash\n%8 esteban@host:~ zsh\n")
        e.run("restore")
        self.assertIn("-t %8", e.read("typed"))

    def test_two_moved_entries_do_not_share_the_windows_one_idle_shell(self):
        e = Env(self)
        e.w("live", "main:0.5\tsidA\t/work\t\t\nmain:0.6\tsidB\t/work\t\t\n")
        e.run("save"); e.w("live", "")
        e.w("missing", ""); e.w("window", "%7 hivemux-sidebar dash\n%8 esteban@host:~ zsh\n")
        e.run("restore")
        self.assertEqual(e.read("typed").count("-t %8"), 1)

    def test_a_tiny_snapshot_does_not_replace_the_last_good_one(self):
        e = Env(self)
        res = os.path.join(e.tmp, "res")
        os.makedirs(res)
        for name, n in (("tmux_resurrect_20261215T100000.txt", 30), ("tmux_resurrect_20261215T100500.txt", 2)):
            with open(os.path.join(res, name), "w") as f:
                f.write("pane\tx\n" * n)
        os.symlink("tmux_resurrect_20261215T100500.txt", os.path.join(res, "last"))
        e.run("save")
        self.assertEqual(os.readlink(os.path.join(res, "last")), "tmux_resurrect_20261215T100000.txt")
        # a second small save must not move it to the first small one
        with open(os.path.join(res, "tmux_resurrect_20261215T101000.txt"), "w") as f:
            f.write("pane\tx\n" * 1)
        os.remove(os.path.join(res, "last"))
        os.symlink("tmux_resurrect_20261215T101000.txt", os.path.join(res, "last"))
        e.run("save")
        self.assertEqual(os.readlink(os.path.join(res, "last")), "tmux_resurrect_20261215T100000.txt")


if __name__ == "__main__":
    unittest.main()


class Orphan(unittest.TestCase):
    def test_a_conversation_held_by_a_paneless_claude_is_not_typed_into_a_pane(self):
        e = Env(self)
        holder = subprocess.Popen(["bash", "-c", "exec -a 'claude --resume sidHeld' sleep 30"])
        try:
            r = subprocess.run([os.path.join(HERE, "..", "bin", "hivemux-resume"), "%1", "sidHeld", "", os.path.join(e.tmp, "log")],
                               env=e.env, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
            self.assertEqual(r.returncode, 4)
            self.assertEqual(e.read("typed"), "")
            self.assertIn("waiting", e.read("log"))
        finally:
            holder.kill()

    def test_the_pane_comes_back_by_itself_when_the_holder_ends(self):
        import time
        e = Env(self)
        holder = subprocess.Popen(["bash", "-c", "exec -a 'claude --resume sidA' sleep 60"])
        try:
            r = subprocess.run([os.path.join(HERE, "..", "bin", "hivemux-resume"), "%1", "sidA", "", os.path.join(e.tmp, "log")],
                               env=e.env, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
            self.assertEqual(r.returncode, 4)
            self.assertEqual(e.read("typed"), "")
            holder.kill(); holder.wait()
            for _ in range(120):          # up to 60 s: the waiter is slow on a loaded Mac (qa saw 15 s fail at load 25)
                if e.read("typed"):
                    break
                time.sleep(0.5)
            self.assertIn("--resume sidA", e.read("typed"))
        finally:
            holder.kill()


    def test_a_claude_in_a_pane_is_not_a_holder(self):
        e = Env(self)
        holder = subprocess.Popen(["bash", "-c", "exec -a 'claude --resume sidPane' sleep 30"])
        try:
            env = dict(e.env, HIVEMUX_PANE_PIDS=str(holder.pid))
            r = subprocess.run(["python3", os.path.join(HERE, "..", "bin", "hivemux_procs.py"), "holder", "sidPane"], env=env,
                               capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 1, r.stdout)
            r = subprocess.run(["python3", os.path.join(HERE, "..", "bin", "hivemux_procs.py"), "holder", "sidPane"], env=e.env,
                               capture_output=True, text=True, timeout=30)
            self.assertEqual(r.stdout.strip(), str(holder.pid))
        finally:
            holder.kill()

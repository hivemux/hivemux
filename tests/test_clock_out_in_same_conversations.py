"""Clock out and in (bin/hivemux-shift): Claudes are stopped for the night and come back with
`claude --resume <same session id>`. Run against a stateful fake tmux and a fake ps (both only on the script's PATH);
the "Claudes" are real sleeping processes, so the script really stops them with SIGTERM.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")

FAKE_TMUX = r'''#!/usr/bin/env python3
import json, os, re, subprocess, sys
D = os.environ["FAKE_DIR"]
S = os.path.join(D, "state.json")
st = json.load(open(S))
a = sys.argv[1:]
def save(): json.dump(st, open(S, "w"))
def alive(pid):
    try: os.kill(int(pid), 0); return True
    except (OSError, ValueError): return False
def opt(p, k): return st["panes"].get(p, {}).get("opts", {}).get(k, "")
def val(p, k):
    pane = st["panes"][p]
    if k.startswith("@"): return opt(p, k)
    if k == "pane_current_command":
        rec = opt(p, "@claude_pid").split(" ")[0]
        return "claude" if rec and alive(rec) else "bash"
    return {"pane_id": p, "pane_pid": str(pane["shell"]), "session_name": pane["session"], "window_index": "0",
            "pane_index": p[1:], "pid": "4242", "pane_current_path": "/"}.get(k, "")
def fmt(p, f):
    f = re.sub(r"#\{\?(@\w+),#\{@\w+\},([^}]*)\}", lambda m: opt(p, m.group(1)) or m.group(2), f)
    return re.sub(r"#\{(@?\w+)\}", lambda m: val(p, m.group(1)), f)
def parse(args):
    fl, rest, i, t, f = "", [], 0, None, None
    while i < len(args):
        if args[i] == "-t": t = args[i + 1]; i += 2
        elif args[i] == "-F": f = args[i + 1]; i += 2
        elif args[i].startswith("-") and len(args[i]) > 1: fl += args[i][1:]; i += 1
        else: rest.append(args[i]); i += 1
    return fl, rest, t, f
if not a: sys.exit(0)
cmd = a[0]
fl, rest, t, f = parse(a[1:])
if cmd == "display":
    print(fmt(t, rest[0]) if t in st["panes"] else rest[0].replace("#{pid}", "4242") if not t else "")
    sys.exit(0 if not t or t in st["panes"] else 1)
elif cmd == "show":
    if t in st["panes"]: print(opt(t, rest[0]))
elif cmd == "set":
    if t in st["panes"]:
        o = st["panes"][t]["opts"]
        if "u" in fl: o.pop(rest[0], None)
        else: o[rest[0]] = rest[1] if len(rest) > 1 else ""
        save()
elif cmd == "list-panes":
    for p in st["panes"]: print(fmt(p, f))
elif cmd == "send-keys":
    open(os.path.join(D, "typed"), "a").write("%s %s\n" % (t, rest[0].strip()))
    if re.search(r"claude --resume \S+", rest[0]):
        pid = subprocess.check_output(["sh", "-c", "sleep 300 >/dev/null 2>&1 & echo $!"]).decode().strip()
        st["panes"][t]["opts"]["@claude_pid"] = pid + " Mon Jan 1 00:00:00 2026"
        save()
'''

# ps only answers "when did this process start" (a fixed text while it lives); the sandbox of a check may have none
FAKE_PS = r'''#!/bin/sh
while [ $# -gt 0 ]; do [ "$1" = -p ] && pid="$2"; shift; done
kill -0 "$pid" 2>/dev/null && echo "Mon Jan 1 00:00:00 2026"
exit 0
'''

# nohup only keeps the watcher from hanging up; where there is no terminal to detach from it fails instead
FAKE_NOHUP = """#!/bin/sh
exec "$@"
"""


def alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError):
        return False


class ClockOutInTest(unittest.TestCase):
    def test_project_then_everyone_clock_out_and_back_in_same_conversations(self):
        with tempfile.TemporaryDirectory() as tmp:
            fakebin = os.path.join(tmp, "fakebin")
            os.makedirs(fakebin)
            for name, body in (("tmux", FAKE_TMUX), ("ps", FAKE_PS), ("nohup", FAKE_NOHUP)):
                with open(os.path.join(fakebin, name), "w") as f:   # run by the very Python running this test
                    f.write(body.replace("#!/usr/bin/env python3", "#!" + sys.executable))
                os.chmod(os.path.join(fakebin, name), 0o755)
            # The script's watcher keeps its lock under /tmp. Where /tmp cannot be written (a locked-down sandbox) the
            # watcher would quit at once and nobody would stop the Claudes, so a copy of bin/ keeps the lock in tmp.
            bin_dir = BIN
            try:
                probe = tempfile.mkdtemp(prefix="hivemux-shift-probe-", dir="/tmp")
                os.rmdir(probe)
            except OSError:
                bin_dir = os.path.join(tmp, "bin")
                shutil.copytree(BIN, bin_dir)
                path = os.path.join(bin_dir, "hivemux-shift")
                with open(path) as f:
                    text = f.read()
                with open(path, "w") as f:
                    f.write(text.replace('lock="/tmp/hivemux-shift-', 'lock="' + tmp + '/hivemux-shift-'))
            home = os.path.join(tmp, "home")
            os.makedirs(home)
            sids = {"%1": "sid-one", "%2": "sid-two", "%3": "sid-three"}
            sessions = {"%1": "alpha", "%2": "alpha", "%3": "beta"}
            # a conversation with messages for each, so that clocking in resumes it instead of starting fresh
            proj = os.path.join(home, ".claude", "projects", "x")
            os.makedirs(proj)
            for sid in sids.values():
                with open(os.path.join(proj, sid + ".jsonl"), "w") as f:
                    f.write('{"type":"user","message":"hi"}\n')
            panes = {}
            for p, sid in sids.items():
                pid = subprocess.check_output(["sh", "-c", "sleep 300 >/dev/null 2>&1 & echo $!"]).decode().strip()
                self.addCleanup(lambda pid=pid: alive(pid) and os.kill(int(pid), signal.SIGKILL))
                panes[p] = {"session": sessions[p], "shell": 1, "opts": {
                    "@claude_session": sid, "@claude_state": "idle", "@claude_cwd": home,
                    "@claude_pid": pid + " Mon Jan 1 00:00:00 2026"}}
            with open(os.path.join(tmp, "state.json"), "w") as f:
                json.dump({"panes": panes}, f)
            env = dict(os.environ, HOME=home, XDG_DATA_HOME=os.path.join(home, "data"), FAKE_DIR=tmp,
                       HIVEMUX_LANG="en", HIVEMUX_CLAUDE="claude", PATH=fakebin + os.pathsep + os.environ["PATH"])
            env.pop("TMUX", None)

            def shift(*args):
                r = subprocess.run(["bash", os.path.join(bin_dir, "hivemux-shift"), *args], env=env, check=True,
                                   stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
                return r.stdout

            def state():
                with open(os.path.join(tmp, "state.json")) as f:
                    return json.load(f)["panes"]

            def running(p):
                rec = state()[p]["opts"].get("@claude_pid", "").split(" ")[0]
                return bool(rec) and alive(rec)

            def gone(*panes):   # the stopping is done by the watcher the script leaves running in the background
                end = time.time() + 60
                while time.time() < end and any(running(p) for p in panes):
                    time.sleep(0.2)

            def typed():
                try:
                    with open(os.path.join(tmp, "typed")) as f:
                        return f.read().splitlines()
                except FileNotFoundError:
                    return []

            # one project out for the night: its Claudes stop, the other project keeps working
            self.assertIn("Clocked out: 2 Claude(s)", shift("off", "--project", "alpha"))
            gone("%1", "%2")
            self.assertFalse(running("%1"))
            self.assertFalse(running("%2"))
            self.assertTrue(running("%3"))

            # and back in: each comes back in its own conversation, the other project is not touched
            self.assertIn("Clocked in: 2 Claude(s) back in the same conversations", shift("on", "--project", "alpha"))
            self.assertTrue(running("%1") and running("%2") and running("%3"))
            self.assertEqual(sorted(l.split(" ", 1)[0] for l in typed()), ["%1", "%2"])
            self.assertTrue(any(l.startswith("%1 ") and l.endswith("claude --resume sid-one") for l in typed()))
            self.assertTrue(any(l.startswith("%2 ") and l.endswith("claude --resume sid-two") for l in typed()))

            # everyone out, then everyone in
            self.assertIn("Clocked out: 3 Claude(s)", shift("off"))
            gone(*sids)
            self.assertFalse(any(running(p) for p in sids))
            self.assertTrue(shift("status").startswith("off "))
            self.assertIn("Clocked in: 3 Claude(s) back in the same conversations", shift("on"))
            self.assertTrue(all(running(p) for p in sids))
            self.assertTrue(shift("status").startswith("on "))
            resumed = [l.split(" ", 1) for l in typed()[2:]]
            self.assertEqual(sorted((p, l.rsplit(" ", 1)[1]) for p, l in resumed),
                             [("%1", "sid-one"), ("%2", "sid-two"), ("%3", "sid-three")])
            for p in sids:
                self.assertEqual(state()[p]["opts"]["@claude_session"], sids[p])
                self.assertNotIn("@claude_offwork", state()[p]["opts"])
            # stop what the test started (the fake Claudes are sleeping processes)
            for p in sids:
                os.kill(int(state()[p]["opts"]["@claude_pid"].split(" ")[0]), signal.SIGKILL)


if __name__ == "__main__":
    unittest.main()

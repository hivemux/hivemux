"""The mod's hold on a run state follows hivemux_type.turn_state: only background shells left = the turn is over, deliver."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests
import sys, os, re, shutil, subprocess, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = open(os.path.join(ROOT, "share", "claude-mod", "hooks", "register.tsx"), encoding="utf-8").read()


def hold(state, bg):
    """Run the mod's own rule lines (extracted from register.tsx) in node: True = the file is held"""
    m = re.search(r"(  let state = .*?\n)(  if \(state === 'run' \|\| state === 'wait'\))", SRC, re.S)
    assert m, "rule not found in register.tsx"
    body = m.group(1)
    js = ("const w={id:'%x'};const st={exitCode:0,stdout:%r};const bgr={exitCode:0,stdout:%r};"
          "const tmux=async(_,a)=>a.includes('@claude_bg')?bgr:st;(async()=>{const $=0;" % (1, state, bg)
          + body.replace("st && st.exitCode", "st && st.exitCode").replace(": string", "")
          + "console.log(state==='run'||state==='wait')})()")
    js = re.sub(r"\bconst \[agents = 0, shells = 0\]", "const [agents = 0, shells = 0]", js)
    js = re.sub(r"\(x\) =>|\(x: string\)", "(x)", js)
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip() == "true"


@unittest.skipUnless(shutil.which("node"), "needs node")
class ModShell(unittest.TestCase):
    def test_rule_matches_turn_state(self):
        sys.path.insert(0, os.path.join(ROOT, "bin")); import hivemux_type as t
        for state, bg in [("run", ""), ("run", "0 0"), ("run", "0 2"), ("run", "1 0"), ("run", "1 2"), ("wait", "0 2"), ("idle", "0 2")]:
            want = t.turn_state(state, bg) in ("run", "wait")
            self.assertEqual(hold(state, bg), want, (state, bg))

    def test_only_shells_is_delivered(self):
        self.assertFalse(hold("run", "0 3"))
        self.assertTrue(hold("run", "1 3"))
        self.assertTrue(hold("wait", "0 3"))


if __name__ == "__main__":
    unittest.main()

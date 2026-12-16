"""Start the team (`hivemux team up`), then send the lead a goal (`hivemux team goal`): the lead's pane gets the goal
worded as a task to plan and hand out, and only the lead's.
팀을 시작하고 (`team up`) 리드에게 목표를 보낸다 (`team goal`): 목표는 리드의 칸에만, 계획을 세우고 나누라는 말로 들어간다."""
import importlib.machinery, importlib.util, io, os, shutil, sys, tempfile, unittest
from contextlib import redirect_stdout
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmteam_sg", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_sg", l)); l.exec_module(T)
TEMPLATE = os.path.join(os.path.dirname(BIN), "share", "teams", "web-app")


class FakeTmux:
    """Just enough of a tmux server: windows that start as a shell, options on panes and the session, send-keys that
    start claude in a shell / 셸로 시작하는 창, 칸과 세션의 옵션, 셸에서 claude 를 시작하는 send-keys"""
    def __init__(self):
        self.panes, self.session_opts, self.n = {}, {}, 0

    def __call__(self, *a):
        a = list(a)
        if a[0] == "new-window":
            self.n += 1
            pane = "%%%d" % self.n
            self.panes[pane] = {"window": a[a.index("-n") + 1], "cmd": "zsh", "opts": {}, "keys": []}
            return pane + "\n"
        if a[0] == "set" and "-p" in a[1]:
            if "-u" not in a[1]:
                self.panes[a[a.index("-t") + 1]]["opts"][a[-2]] = a[-1]
            return ""
        if a[0] == "set":
            self.session_opts[a[-2]] = a[-1]
            return ""
        if a[0] == "send-keys":
            p = self.panes[a[a.index("-t") + 1]]
            p["keys"].append(a[a.index("-t") + 2])
            if " claude " in p["keys"][-1] or "claude" in p["keys"][-1].split():
                p["cmd"] = "claude"
            return ""
        if a[0] == "list-panes":
            return "".join("\t".join([k, p["window"], p["opts"].get("@hivemux-role", ""), "", p["cmd"], "", "0",
                                      p["opts"].get("@hivemux-role-at", ""), "", "", "", ""]) + "\n"
                           for k, p in self.panes.items())
        return ""        # show-environment, capture-pane ... / 그 밖은 빈 답


class StartAndSendGoal(unittest.TestCase):
    def test_up_starts_every_role_and_goal_reaches_only_the_lead(self):
        folder = tempfile.mkdtemp()
        cfg = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        self.addCleanup(shutil.rmtree, cfg, True)
        dst = os.path.join(folder, ".hivemux")
        os.makedirs(dst)
        shutil.copy(os.path.join(TEMPLATE, "team.toml"), dst)
        shutil.copytree(os.path.join(TEMPLATE, "roles"), os.path.join(dst, "roles"), ignore=shutil.ignore_patterns(".base"))
        fake, typed = FakeTmux(), []
        names = ("project", "tmux", "type_in", "prompt_free", "needs_trust", "offwork")
        saved = {n: getattr(T, n) for n in names}
        self.addCleanup(lambda: [setattr(T, n, v) for n, v in saved.items()])
        old_env = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(old_env)))
        for k in ("CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY", "TMUX", "TMUX_PANE", "HIVEMUX_CLAUDE"):
            os.environ.pop(k, None)
        os.environ["CLAUDE_CONFIG_DIR"] = cfg
        T.project = lambda s: ("proj", folder)
        T.tmux = fake
        T.type_in = lambda pane, text, **kw: typed.append((pane, text)) or True
        T.prompt_free = lambda pane: True
        T.needs_trust = lambda pane: False
        T.offwork = lambda pane: False
        team = T.load(dst)
        lead = next(r for r in team["role"] if r["lead"])
        self.assertGreater(len(team["role"]), 1)

        with redirect_stdout(io.StringIO()):
            started = T.up("proj")
        self.assertEqual(started, len(team["role"]))
        self.assertEqual({p["opts"]["@hivemux-role"] for p in fake.panes.values()}, {r["id"] for r in team["role"]})
        self.assertTrue(all(p["cmd"] == "claude" for p in fake.panes.values()))

        out = io.StringIO()
        with redirect_stdout(out):
            T.kickoff("proj", "  Build   a todo\napp  ")
        lead_pane = next(k for k, p in fake.panes.items() if p["opts"]["@hivemux-role"] == lead["id"])
        self.assertEqual([x[0] for x in typed], [lead_pane])
        self.assertTrue(typed[0][1].startswith("Team goal: Build a todo app"), typed[0][1])
        self.assertIn("You are the lead", typed[0][1])
        self.assertIn("Sent to", out.getvalue())
        self.assertTrue(fake.session_opts["@hivemux-kickoff"].endswith("\tBuild a todo app"))


if __name__ == "__main__":
    unittest.main()

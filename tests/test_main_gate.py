# coding: utf-8
"""Main gate (bin/hivemux_gate.py + hivemux-team pass/go/gate): a reference-transaction hook keeps the base branch for qa-passed, lead-approved commits."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import contextlib, importlib.machinery, importlib.util, io, os, shutil, subprocess, sys, tempfile, unittest
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(R, "bin")
sys.path.insert(0, BIN)
import hivemux_gate as G
l = importlib.machinery.SourceFileLoader("hmteam_gate", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_gate", l)); l.exec_module(T)


def git(cwd, *a, check=True):
    p = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=cwd, capture_output=True, text=True)
    if check and p.returncode:
        raise AssertionError(p.stderr)
    return p


class Gate(unittest.TestCase):
    def make(self, name, chained=False, on=True):
        d = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        main = os.path.join(d, name)
        os.makedirs(os.path.join(main, ".hivemux"))
        git(main, "init", "-q", "-b", "main")
        with open(os.path.join(main, ".git", "info", "exclude"), "a") as f:
            f.write(".hivemux/\n")
        open(os.path.join(main, "a.txt"), "w").write("0")
        os.makedirs(os.path.join(main, "docs"))
        git(main, "add", "-A")
        git(main, "commit", "-q", "-m", "base")
        if chained:
            h = os.path.join(main, ".git", "hooks", "reference-transaction")
            open(h, "w").write("#!/bin/sh\ncat >/dev/null\n[ \"$1\" = prepared ] && echo ran >> '%s/chain.log'\nexit 0\n" % d)
            os.chmod(h, 0o755)
        if on:
            G.sync(os.path.join(main, ".hivemux"), main, {"main": True, "base": "main"})
        return main

    def commit_on(self, main, path, text="1"):
        git(main, "checkout", "-q", "-b", "wt" + os.urandom(3).hex())
        os.makedirs(os.path.dirname(os.path.join(main, path)), exist_ok=True)
        open(os.path.join(main, path), "w").write(text)
        git(main, "add", "-A")
        git(main, "commit", "-q", "-m", "work")
        h = git(main, "rev-parse", "HEAD").stdout.strip()
        git(main, "checkout", "-q", "main")
        return h

    def ff(self, main, h):
        return git(main, "merge", "--ff-only", h, check=False)

    def head(self, main):
        return git(main, "rev-parse", "main").stdout.strip()

    def test_1_refused_without_pass(self):
        m = self.make("a")
        before = self.head(m)
        h = self.commit_on(m, "bin/x", "1")
        p = self.ff(m, h)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn(h[:12], p.stderr)
        self.assertEqual(self.head(m), before)

    def test_2_pass_and_go_open_it(self):
        m = self.make("a")
        td = os.path.join(m, ".hivemux")
        h = self.commit_on(m, "bin/x")
        G.add_record(td, "pass", h, "qa")
        self.assertNotEqual(self.ff(m, h).returncode, 0)          # a pass alone is not enough
        G.add_record(td, "go", h, "lead")
        self.assertEqual(self.ff(m, h).returncode, 0)
        self.assertEqual(self.head(m), h)

    def test_4_docs_exempt_code_not(self):
        m = self.make("a")
        h = self.commit_on(m, "docs/n.md")
        self.assertEqual(self.ff(m, h).returncode, 0)
        m2 = self.make("b")
        h2 = self.commit_on(m2, "bin/y")
        self.assertNotEqual(self.ff(m2, h2).returncode, 0)

    def test_5_off_unchanged(self):
        m = self.make("a", on=False)
        h = self.commit_on(m, "bin/x")
        self.assertEqual(self.ff(m, h).returncode, 0)
        m = self.make("c")
        G.sync(os.path.join(m, ".hivemux"), m, {"main": False})   # turned off again: hook stays, passes all
        h = self.commit_on(m, "bin/x")
        self.assertEqual(self.ff(m, h).returncode, 0)

    def test_6_other_team_not_opened(self):
        a, b = self.make("a"), self.make("b")
        ha, hb = self.commit_on(a, "bin/x"), self.commit_on(b, "bin/x")
        for k in ("pass", "go"):
            G.add_record(os.path.join(a, ".hivemux"), k, ha, "qa" if k == "pass" else "lead")
        self.assertEqual(self.ff(a, ha).returncode, 0)
        self.assertNotEqual(self.ff(b, hb).returncode, 0)

    def test_7_existing_hook_chained(self):
        m = self.make("a", chained=True)
        h = self.commit_on(m, "docs/n.md")
        self.assertEqual(self.ff(m, h).returncode, 0)
        self.assertTrue(os.path.exists(os.path.join(os.path.dirname(m), "chain.log")))
        h2 = self.commit_on(m, "bin/z")
        self.assertNotEqual(self.ff(m, h2).returncode, 0)

    def test_bypass_is_logged_and_user_only(self):
        m = self.make("a")
        td = os.path.join(m, ".hivemux")
        h = self.commit_on(m, "bin/x")
        G.lift(td, "user", "hotfix")
        self.assertEqual(self.ff(m, h).returncode, 0)
        self.assertEqual([r[1] for r in G.records(td)], ["bypass"])


class Roles(unittest.TestCase):
    """pass only by qa, go only by the lead (3)"""
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        os.makedirs(os.path.join(self.d, ".hivemux"))
        git(self.d, "init", "-q", "-b", "main")
        git(self.d, "commit", "-q", "--allow-empty", "-m", "x")
        self.h = git(self.d, "rev-parse", "HEAD").stdout.strip()
        saved = {n: getattr(T, n) for n in ("project", "load", "tmux", "lang", "_my_pane", "role_of")}
        self.addCleanup(lambda: [setattr(T, n, v) for n, v in saved.items()])
        self.roles = [{"id": "lead", "lead": True}, {"id": "qa"}, {"id": "core"}]
        T.project = lambda s: ("p", self.d)
        T.load = lambda d, **k: {"role": self.roles, "gate": {"main": True}}
        T.lang = lambda: "en"
        T._my_pane = lambda: "%1"
        self.me = None
        T.role_of = lambda pane: (("p", self.d, {}, next(r for r in self.roles if r["id"] == self.me)) if self.me else None)

    def run_cmd(self, who, *a):
        self.me = who
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            try:
                T.gate_cmd(None, list(a[1:]), a[0])
            except SystemExit as e:
                return e.code
        return 0

    def test_3_roles(self):
        self.assertNotEqual(self.run_cmd("core", "pass", self.h, "r.md"), 0)
        self.assertNotEqual(self.run_cmd("qa", "go", self.h), 0)
        self.assertNotEqual(self.run_cmd(None, "pass", self.h, "r.md"), 0)
        self.assertEqual(self.run_cmd("qa", "pass", self.h, "r.md"), 0)
        self.assertEqual(self.run_cmd("lead", "go", self.h), 0)
        self.assertEqual({r[1] for r in G.records(os.path.join(self.d, ".hivemux"))}, {"pass", "go"})
        self.assertNotEqual(self.run_cmd("lead", "bypass", "--reason", "x"), 0)   # a role cannot lift the gate
        self.assertEqual(self.run_cmd(None, "bypass", "--reason", "x"), 0)


if __name__ == "__main__":
    unittest.main()

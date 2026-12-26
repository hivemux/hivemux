# coding: utf-8
"""Main gate (bin/hivemux_gate.py + hivemux-team pass/go/gate): a reference-transaction hook keeps the base branch for qa-passed, lead-approved commits."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
from unittest import mock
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


class Base(unittest.TestCase):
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

class Gate(Base):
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


class Review(Base):
    """lead review of 8de43b2: each case with real git"""
    def test_case_variant_ref(self):
        m = self.make("a")
        h = self.commit_on(m, "bin/x")
        p = git(m, "update-ref", "refs/heads/MAIN", h, check=False)
        self.assertNotEqual(p.returncode, 0) if git(m, "config", "--type=bool", "core.ignorecase").stdout.strip() == "true" else None
        self.assertNotEqual(git(m, "rev-parse", "main").stdout.strip(), h)

    def test_pack_refs_gc_update_ref_without_old(self):
        m = self.make("a")
        for cmd in (("pack-refs", "--all"), ("gc", "-q")):
            self.assertEqual(git(m, *cmd, check=False).returncode, 0, cmd)
        tip = self.head(m)
        self.assertEqual(git(m, "update-ref", "refs/heads/main", tip, check=False).returncode, 0)   # no move

    def test_rename_out_of_bin_not_docs_only(self):
        m = self.make("a")
        git(m, "checkout", "-q", "-b", "r")
        os.makedirs(os.path.join(m, "bin"))
        with open(os.path.join(m, "bin", "x"), "w") as f:
            f.write("same\n" * 20)
        git(m, "add", "-A"); git(m, "commit", "-q", "-m", "x")
        h0 = git(m, "rev-parse", "HEAD").stdout.strip()
        G.add_record(os.path.join(m, ".hivemux"), "pass", h0, "qa"); G.add_record(os.path.join(m, ".hivemux"), "go", h0, "lead")
        git(m, "checkout", "-q", "main"); self.assertEqual(self.ff(m, h0).returncode, 0)
        git(m, "checkout", "-q", "-b", "r2")
        git(m, "mv", "bin/x", "docs/x"); git(m, "commit", "-q", "-m", "mv")
        h = git(m, "rev-parse", "HEAD").stdout.strip()
        git(m, "checkout", "-q", "main")
        self.assertNotEqual(self.ff(m, h).returncode, 0)

    def test_non_ascii_docs_path_exempt(self):
        m = self.make("a")
        h = self.commit_on(m, "docs/\ud55c\uae00.md")
        self.assertEqual(self.ff(m, h).returncode, 0)

    def test_hooks_path_honoured(self):
        m = self.make("a", on=False)
        os.makedirs(os.path.join(m, ".husky"))
        git(m, "config", "core.hooksPath", ".husky")
        G.sync(os.path.join(m, ".hivemux"), m, {"main": True, "base": "main"})
        self.assertTrue(G.active(os.path.join(m, ".hivemux"), m))
        h = self.commit_on(m, "bin/x")
        self.assertNotEqual(self.ff(m, h).returncode, 0)

    def test_dead_interpreter_or_code_refuses_only_base(self):
        m = self.make("a")
        td = os.path.join(m, ".hivemux")
        os.remove(os.path.join(td, "gate", "hivemux_gate.py"))
        h = self.commit_on(m, "bin/x")                      # branch creation + commit on other refs still work
        p = self.ff(m, h)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("gate sync", p.stderr)

    def test_backward_reset_refused(self):
        m = self.make("a")
        old = self.head(m)
        h = self.commit_on(m, "docs/n.md")
        self.assertEqual(self.ff(m, h).returncode, 0)
        p = git(m, "reset", "--hard", old, check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(self.head(m), h)

    def test_corrupt_config_fails_loud(self):
        m = self.make("a")
        with open(os.path.join(m, ".hivemux", "gate", "on.json"), "w") as f:
            f.write("{nope")
        h = self.commit_on(m, "docs/n.md")
        p = self.ff(m, h)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("cannot be read", p.stderr)

    def test_patch_id_match_after_rebuild(self):
        m = self.make("a")
        td = os.path.join(m, ".hivemux")
        h = self.commit_on(m, "bin/x", "1")
        G.add_record(td, "pass", h, "qa"); G.add_record(td, "go", h, "lead")
        git(m, "checkout", "-q", "-b", "q", "main")
        # a later committer date, so the hash differs even inside one second
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "cherry-pick", h], cwd=m, check=True,
                       capture_output=True, env=dict(os.environ, GIT_COMMITTER_DATE="2030-01-01T00:00:00"))
        h2 = git(m, "rev-parse", "HEAD").stdout.strip()
        git(m, "checkout", "-q", "main")
        self.assertNotEqual(h2, h)
        self.assertEqual(self.ff(m, h2).returncode, 0)

    def test_many_records_fast(self):
        import time
        m = self.make("a")
        td = os.path.join(m, ".hivemux")
        for i in range(150):
            G.add_record(td, "pass", "%040x" % i, "qa")
        h = self.commit_on(m, "bin/x")
        G.add_record(td, "pass", h, "qa"); G.add_record(td, "go", h, "lead")
        t = time.time()
        self.assertEqual(self.ff(m, h).returncode, 0)
        self.assertLess(time.time() - t, 5)


class GuardRules(unittest.TestCase):
    def test_role_cannot_touch_gate(self):
        import hivemux_guard as gd
        for c in ("echo x >> .hivemux/gate/records.tsv", "rm /p/.hivemux/gate/on.json", "TMUX_PANE=%3 hivemux team pass abc", "git -c core.hooksPath=/dev/null merge x",
                  "hivemux team gate bypass --reason x", "cp x .git/hooks/reference-transaction"):
            self.assertIsNotNone(gd.judge_bash(c, "/p", "core", {}, {}, "/q", "/m", gate_on=True), c)
            self.assertIsNone(gd.judge_bash(c, "/p", "core", {}, {}, "/q", "/m", gate_on=False), c)
        self.assertIsNotNone(gd.judge_write("/p/.hivemux/gate/on.json", "/p", "core", {}, gate_on=True))
        self.assertIsNone(gd.judge_bash("hivemux team gate status", "/p", "core", {}, {}, "/q", "/m", gate_on=True))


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
        self.assertNotEqual(self.run_cmd(None, "bypass", "--reason", "x"), 0)     # no terminal: not the person
        with mock.patch.object(sys.stdin, "isatty", return_value=True):
            self.assertEqual(self.run_cmd(None, "bypass", "--reason", "x"), 0)


if __name__ == "__main__":
    unittest.main()

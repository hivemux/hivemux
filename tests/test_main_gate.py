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
        self.assertIn("git reset --hard HEAD", p.stderr)          # the way back if git moved the files first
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
        hp = os.path.join(m, ".git", "myhooks")
        os.makedirs(hp)
        git(m, "config", "core.hooksPath", hp)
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


class Round2(Base):
    """lead round 2 on 165a236: every repro with real git"""
    def td(self, m):
        return os.path.join(m, ".hivemux")

    def fold(self, m):
        return G._fold(G._common(m))

    def test_packed_only_case_variant_refused(self):
        m = self.make("a")
        h = self.commit_on(m, "bin/x")
        git(m, "pack-refs", "--all")
        before = self.head(m)
        for cmd in (("update-ref", "refs/heads/MAIN", h), ("branch", "-f", "Main", h)):
            p = git(m, *cmd, check=False)
            if self.fold(m):
                self.assertNotEqual(p.returncode, 0, cmd)
        self.assertEqual(self.head(m), before)

    def test_ignorecase_override_does_not_open_variant(self):
        m = self.make("a")
        h = self.commit_on(m, "bin/x")
        git(m, "-c", "core.ignorecase=false", "update-ref", "refs/heads/MAIN", h, check=False)
        self.assertNotEqual(self.head(m), h)

    def test_pack_refs_spoof_cannot_delete_then_recreate(self):
        m = self.make("a")
        h = self.commit_on(m, "bin/x")
        before = self.head(m)
        self.assertNotEqual(git(m, "-c", "pack-refs.x=1", "update-ref", "-d", "refs/heads/main", check=False).returncode, 0)   # loose only: a real delete
        self.assertEqual(self.head(m), before)
        git(m, "pack-refs", "--all")                          # now packed-refs holds it: delete+recreate must still not reach h
        git(m, "-c", "pack-refs.x=1", "update-ref", "-d", "refs/heads/main", check=False)
        git(m, "update-ref", "refs/heads/main", h, check=False)
        self.assertNotEqual(git(m, "rev-parse", "-q", "--verify", "refs/heads/main", check=False).stdout.strip(), h)

    def test_state_missing_or_empty_refuses_base_but_not_other_refs(self):
        for how in ("gone", "dir", "empty"):
            m = self.make("a")
            h = self.commit_on(m, "bin/x")
            g = os.path.join(self.td(m), "gate")
            if how == "gone":
                os.remove(os.path.join(g, "on.json"))
            elif how == "dir":
                shutil.rmtree(g)
            else:
                open(os.path.join(g, "on.json"), "w").write("{}")
            self.assertNotEqual(self.ff(m, h).returncode, 0, how)
            self.assertEqual(git(m, "tag", "t-" + how, check=False).returncode, 0)

    def test_git_clean_fdx_cannot_open_it(self):
        m = self.make("a")
        h = self.commit_on(m, "bin/x")
        git(m, "clean", "-fdxq")
        self.assertNotEqual(self.ff(m, h).returncode, 0)

    def test_explicit_off_passes(self):
        m = self.make("a")
        G.sync(self.td(m), m, {"main": False})
        self.assertEqual(open(os.path.join(self.td(m), "gate", "on.json")).read(), '{"main": false}')
        h = self.commit_on(m, "bin/x")
        self.assertEqual(self.ff(m, h).returncode, 0)

    def test_no_path_to_cat(self):
        m = self.make("a")
        h = self.commit_on(m, "bin/x")
        p = subprocess.run(["/usr/bin/git", "merge", "--ff-only", h], cwd=m, capture_output=True, text=True, env=dict(os.environ, PATH="/nonexistent"))
        self.assertNotEqual(p.returncode, 0)
        self.assertNotEqual(self.head(m), h)

    def test_empty_transaction_passes(self):
        m = self.make("a")
        r = subprocess.run(["/bin/sh", G.hook_path(m), "prepared"], cwd=m, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_shared_hooks_folder_does_not_judge_other_repo(self):
        a, b = self.make("a"), self.make("b", on=False)
        shutil.copyfile(G.hook_path(a), G.hook_path(b))                 # a hook folder shared by two repos
        os.chmod(G.hook_path(b), 0o755)
        h = self.commit_on(b, "bin/x")
        self.assertEqual(self.ff(b, h).returncode, 0)                   # b is not a's team repo

    def test_turn_on_refused_for_relative_global_and_outside_hooks_path(self):
        m = self.make("a", on=False)
        td = self.td(m)
        git(m, "config", "core.hooksPath", ".husky")
        with self.assertRaises(ValueError):
            G.sync(td, m, {"main": True, "base": "main"})
        self.assertFalse(os.path.exists(os.path.join(m, ".husky")))     # nothing added to the tree
        self.assertFalse(os.path.exists(os.path.join(td, "gate", "on.json")))
        git(m, "config", "core.hooksPath", os.path.join(os.path.dirname(m), "shared"))
        with self.assertRaises(ValueError):
            G.sync(td, m, {"main": True, "base": "main"})
        git(m, "config", "--unset", "core.hooksPath")
        gc = os.path.join(os.path.dirname(m), "gitconfig")
        open(gc, "w").write("[core]\n\thooksPath = %s\n" % os.path.join(os.path.dirname(m), "g"))
        with mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": gc}):
            with self.assertRaises(ValueError):
                G.sync(td, m, {"main": True, "base": "main"})

    def test_linked_worktree_cannot_move_main(self):
        m = self.make("a")
        h = self.commit_on(m, "bin/x")
        wt = os.path.join(os.path.dirname(m), "wt")
        git(m, "worktree", "add", "-q", "-b", "w1", wt, "main")
        self.assertNotEqual(git(wt, "update-ref", "refs/heads/main", h, check=False).returncode, 0)

    def test_whitespace_only_change_is_not_the_approved_patch(self):
        m = self.make("a")
        h = self.commit_on(m, "bin/p", "if a:\n    run(x)\n")
        G.add_record(self.td(m), "pass", h, "qa"); G.add_record(self.td(m), "go", h, "lead")
        h2 = self.commit_on(m, "bin/p", "if a:\nrun(x)\n")
        self.assertNotEqual(self.ff(m, h2).returncode, 0)

    def test_newest_approved_patch_wins_over_hash_order(self):
        m = self.make("a")
        hs = []
        for i in range(52):
            hs.append(self.commit_on(m, "bin/f%d" % i, "v%d\n" % i))
        with open(os.path.join(self.td(m), "gate", "records.tsv"), "w") as f:
            for i, h in enumerate(hs):
                f.write("%d\tpass\t%s\tqa\t\n%d\tgo\t%s\tlead\t\n" % (1000 + i, h, 1000 + i, h))
        git(m, "checkout", "-q", "-b", "q", "main")
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "cherry-pick", hs[-1]], cwd=m, check=True, capture_output=True,
                       env=dict(os.environ, GIT_COMMITTER_DATE="2031-01-01T00:00:00"))
        h2 = git(m, "rev-parse", "HEAD").stdout.strip()
        git(m, "checkout", "-q", "main")
        self.assertNotEqual(h2, hs[-1])
        self.assertEqual(self.ff(m, h2).returncode, 0)

    def test_many_real_approved_records_fast(self):
        import time
        m = self.make("a")
        git(m, "checkout", "-q", "-b", "chain")
        with open(os.path.join(self.td(m), "gate", "records.tsv"), "w") as f:
            for i in range(150):
                git(m, "commit", "-q", "--allow-empty", "-m", "c%d" % i)
                h = git(m, "rev-parse", "HEAD").stdout.strip()
                f.write("%d\tpass\t%s\tqa\t\n%d\tgo\t%s\tlead\t\n" % (1000 + i, h, 1000 + i, h))
        tip = git(m, "rev-parse", "HEAD").stdout.strip()
        git(m, "commit", "-q", "--allow-empty", "-m", "unapproved")
        bad = git(m, "rev-parse", "HEAD").stdout.strip()
        git(m, "checkout", "-q", "main")
        t = time.time()
        self.assertEqual(self.ff(m, tip).returncode, 0)
        self.assertNotEqual(self.ff(m, bad).returncode, 0)
        self.assertLess(time.time() - t, 8)

    def test_many_refs_do_not_start_python(self):
        import time
        m = self.make("a")
        tip = self.head(m)
        subprocess.run(["git", "update-ref", "--stdin"], cwd=m, check=True, input="".join("create refs/tags/t%d %s\n" % (i, tip) for i in range(300)), text=True)
        t = time.time()
        self.assertEqual(git(m, "pack-refs", "--all", check=False).returncode, 0)
        self.assertEqual(git(m, "gc", "-q", check=False).returncode, 0)
        self.assertLess(time.time() - t, 20)

    def test_detector_flags_commit_that_got_past(self):
        m = self.make("a")
        td = self.td(m)
        self.assertEqual(G.unapproved(td, m), [])
        h = self.commit_on(m, "bin/x")
        G.lift(td, "user", "hotfix")
        self.assertEqual(self.ff(m, h).returncode, 0)
        self.assertEqual(G.unapproved(td, m), [h[:12]])
        G.add_record(td, "pass", h, "qa"); G.add_record(td, "go", h, "lead")
        self.assertEqual(G.unapproved(td, m), [])

    def test_base_origin_prefix_means_the_branch(self):
        m = self.make("a", on=False)
        G.sync(self.td(m), m, {"main": True, "base": "origin/main"})
        h = self.commit_on(m, "bin/x")
        self.assertNotEqual(self.ff(m, h).returncode, 0)


class Round3(Base):
    """lead round 3 (brief-core-maingate-r3): ordinary git, same repo, identity, loud, reads"""
    def td(self, m):
        return os.path.join(m, ".hivemux")

    def with_origin(self, m):
        bare = os.path.join(os.path.dirname(m), "origin.git")
        git(os.path.dirname(m), "clone", "-q", "--bare", m, bare)
        git(m, "remote", "add", "origin", bare)
        git(m, "fetch", "-q", "origin")
        git(m, "branch", "-q", "--set-upstream-to=origin/main", "main")

    def test_ordinary_git_with_gate_on_and_off(self):
        for on in (True, False):
            m = self.make("a", on=on)
            if not on:
                G.sync(self.td(m), m, {"main": False})
            self.with_origin(m)
            for cmd in (("fetch",), ("fetch", "-q", "origin", "main"), ("pull", "--ff-only"), ("pack-refs", "--all"), ("pack-refs", "--all"),
                        ("maintenance", "run", "--task=pack-refs"), ("gc", "-q"), ("clone", "-q", m, m + "-clone"),
                        ("worktree", "add", "-q", "-b", "w9", m + "-wt", "main"), ("worktree", "remove", "--force", m + "-wt")):
                p = git(m, *cmd, check=False)
                self.assertEqual(p.returncode, 0, (on, cmd, p.stderr))

    def test_same_repo_by_inode_not_by_spelling(self):
        m = self.make("a")
        h = self.commit_on(m, "bin/x")
        f = os.path.join(self.td(m), "gate", "on.json")
        c = G.config(self.td(m))
        c["common"] = c["common"] + "/../" + os.path.basename(m) + "/.git"      # same repo, other spelling
        open(f, "w").write(__import__("json").dumps(c))
        self.assertNotEqual(self.ff(m, h).returncode, 0)

    def test_symlinked_hooks_folder_refused_turn_on(self):
        m = self.make("a", on=False)
        shared = os.path.join(os.path.dirname(m), "shared-hooks")
        os.makedirs(shared)
        shutil.rmtree(os.path.join(m, ".git", "hooks"))
        os.symlink(shared, os.path.join(m, ".git", "hooks"))
        with self.assertRaises(ValueError) as e:
            G.sync(self.td(m), m, {"main": True, "base": "main"})
        self.assertNotIn("unset", str(e.exception).lower())                       # no hint that disables husky
        self.assertEqual(os.listdir(shared), [])

    def test_hook_text_runs_isolated_python_and_no_replace_objects(self):
        m = self.make("a")
        t = open(G.hook_path(m)).read()
        self.assertIn('-I ', t)
        self.assertIn("GIT_NO_REPLACE_OBJECTS=1", t)

    def test_no_pane_is_not_the_person(self):
        d = self.make("a")
        saved = {n: getattr(T, n) for n in ("project", "load", "lang", "_my_pane", "role_of", "send_msg")}
        self.addCleanup(lambda: [setattr(T, n, v) for n, v in saved.items()])
        sent = []
        T.project = lambda s: ("p", d)
        T.load = lambda td, **k: {"role": [{"id": "lead", "lead": True}], "gate": {"main": self.knob}}
        T.lang = lambda: "en"
        T._my_pane = lambda: ""
        T.role_of = lambda pane: None
        T.send_msg = lambda session, to, text, frm="", kind="action", at=0: sent.append((to, text))
        td = self.td(d)

        def run(*a, tty=False):
            err = io.StringIO()
            with mock.patch.object(sys.stdin, "isatty", return_value=tty), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                try:
                    T.gate_cmd(None, list(a[1:]), a[0])
                except SystemExit as e:
                    return e.code
            return 0
        self.knob = False                                       # turning off is the person's
        self.assertNotEqual(run("sync"), 0)
        self.assertTrue(G.is_on(G.config(td)))
        self.assertEqual(run("sync", tty=True), 0)
        self.assertFalse(G.is_on(G.config(td)))
        self.assertIn("off", [r[1] for r in G.records(td)])
        self.assertTrue(any("off" in t for _, t in sent))
        self.knob = True
        self.assertEqual(run("sync"), 0)                        # turning on is not
        self.assertNotEqual(run("sync", "--ack"), 0)
        self.assertEqual(run("sync", "--ack", tty=True), 0)
        self.assertIn("ack", [r[1] for r in G.records(td)])
        self.assertNotEqual(run("bypass", "--reason", "x"), 0)
        self.assertEqual(run("bypass", "--reason", "x", tty=True), 0)
        self.assertIn("bypass", [r[1] for r in G.records(td)])
        self.assertTrue(any("bypass" in t for _, t in sent))

    def test_detector_cases(self):
        d = self.make("a")
        saved = {n: getattr(T, n) for n in ("project", "load", "lang", "_my_pane", "role_of")}
        self.addCleanup(lambda: [setattr(T, n, v) for n, v in saved.items()])
        T.project = lambda s: ("p", d)
        T.load = lambda td, **k: {"role": [], "gate": {"main": self.knob}}
        T.lang = lambda: "en"
        T._my_pane = lambda: ""
        T.role_of = lambda pane: None
        td, g = self.td(d), os.path.join(self.td(d), "gate", "on.json")

        def status():
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                try:
                    T.gate_cmd(None, [], "status")
                except SystemExit as e:
                    return e.code, out.getvalue()
            return 0, out.getvalue()
        self.knob = True
        self.assertEqual(status()[0], 0)
        c = G.config(td)
        open(g, "w").write("{}")                                # {} with the knob off
        self.knob = False
        self.assertNotEqual(status()[0], 0)
        self.knob = True
        c["since"] = ""                                         # on before the base branch existed
        open(g, "w").write(__import__("json").dumps(c))
        self.assertNotEqual(status()[0], 0)
        c["since"] = G._base_tip(d, "main", False)
        open(g, "w").write(__import__("json").dumps(c))
        self.assertEqual(status()[0], 0)
        git(d, "branch", "-q", "other")
        git(d, "checkout", "-q", "other")
        git(d, "update-ref", "-d", "refs/heads/main", check=False)   # the hook refuses; force the gate off to delete
        G.lift(td, "user", "x")
        git(d, "branch", "-D", "main", check=False)
        G.add_record(td, "bypass", "-", "user", "t")
        self.assertNotEqual(status()[0], 0)                     # main deleted
        self.knob = False                                       # knob off + sync: status says off
        self.assertEqual(G.sync(td, d, {"main": False}), False)
        code, out = status()
        self.assertEqual(code, 0, out)
        self.assertIn("gate off", out)


class Round4(Base):
    """lead round 4: commits the remote already holds, corrupt state, big transactions, off before the read loop"""
    def td(self, m):
        return os.path.join(m, ".hivemux")

    def test_pull_of_commits_already_on_origin_passes(self):
        m = self.make("a")
        bare = os.path.join(os.path.dirname(m), "origin.git")
        git(os.path.dirname(m), "clone", "-q", "--bare", m, bare)
        git(m, "remote", "add", "origin", bare)
        git(m, "fetch", "-q", "origin")
        git(m, "branch", "-q", "--set-upstream-to=origin/main", "main")
        other = os.path.join(os.path.dirname(m), "other")
        git(os.path.dirname(m), "clone", "-q", bare, other)
        open(os.path.join(other, "bin.txt"), "w").write("x")
        git(other, "add", "-A"); git(other, "commit", "-q", "-m", "someone else")
        git(other, "push", "-q", "origin", "main")
        p = git(m, "pull", "--ff-only", "-q", check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.head(m), git(other, "rev-parse", "HEAD").stdout.strip())
        h = self.commit_on(m, "bin/mine")                         # a local commit is still judged
        self.assertNotEqual(self.ff(m, h).returncode, 0)

    def _remote(self, m, name, track=False):
        bare = os.path.join(os.path.dirname(m), name + ".git")
        git(os.path.dirname(m), "clone", "-q", "--bare", m, bare)
        git(m, "remote", "add", name, bare)
        git(m, "fetch", "-q", name)
        if track:
            git(m, "branch", "-q", "--set-upstream-to=%s/main" % name, "main")
        other = os.path.join(os.path.dirname(m), "other-" + name)
        git(os.path.dirname(m), "clone", "-q", bare, other)
        open(os.path.join(other, "bin.txt"), "w").write(name)
        git(other, "add", "-A"); git(other, "commit", "-q", "-m", "from " + name)
        git(other, "push", "-q", "origin", "main")
        return other

    def test_fork_remote_fast_forward_is_refused(self):
        m = self.make("a")
        self._remote(m, "origin", track=True)
        self._remote(m, "fork")
        git(m, "fetch", "-q", "fork")
        p = git(m, "merge", "--ff-only", "fork/main", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn(git(m, "rev-parse", "--short=12", "fork/main").stdout.strip()[:7], p.stderr)

    def test_main_tracking_upstream_still_pulls(self):
        m = self.make("a")
        other = self._remote(m, "upstream", track=True)
        p = git(m, "pull", "--ff-only", "-q", check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.head(m), git(other, "rev-parse", "HEAD").stdout.strip())

    def test_no_tracking_config_uses_origin(self):
        m = self.make("a")
        other = self._remote(m, "origin")
        git(m, "fetch", "-q", "origin")
        p = git(m, "merge", "--ff-only", "origin/main", check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.head(m), git(other, "rev-parse", "HEAD").stdout.strip())

    def test_reset_back_to_origin_is_refused(self):
        m = self.make("a")
        bare = os.path.join(os.path.dirname(m), "origin.git")
        git(os.path.dirname(m), "clone", "-q", "--bare", m, bare)
        git(m, "remote", "add", "origin", bare)
        git(m, "fetch", "-q", "origin")
        h = self.commit_on(m, "bin/mine")
        G.add_record(self.td(m), "pass", h, "qa"); G.add_record(self.td(m), "go", h, "lead")
        self.assertEqual(self.ff(m, h).returncode, 0)             # approved, ahead of origin
        self.assertNotEqual(git(m, "reset", "--hard", "origin/main", check=False).returncode, 0)
        self.assertEqual(self.head(m), h)

    def test_sync_with_corrupt_state_has_no_traceback_and_fixes_it(self):
        m = self.make("a")
        open(os.path.join(self.td(m), "gate", "on.json"), "w").write("{not json")
        saved = {n: getattr(T, n) for n in ("project", "load", "lang", "_my_pane", "role_of", "send_msg")}
        self.addCleanup(lambda: [setattr(T, n, v) for n, v in saved.items()])
        T.project = lambda s: ("p", m)
        T.load = lambda td, **k: {"role": [], "gate": {"main": True, "base": "main"}}
        T.lang = lambda: "en"
        T._my_pane = lambda: ""
        T.role_of = lambda pane: None
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            T.gate_cmd(None, [], "sync")
        self.assertTrue(G.is_on(G.config(self.td(m))))

    def test_big_transaction_with_base_has_no_broken_pipe(self):
        m = self.make("a")
        h = self.commit_on(m, "bin/x")
        G.add_record(self.td(m), "pass", h, "qa"); G.add_record(self.td(m), "go", h, "lead")
        tip = self.head(m)
        inp = "start\nupdate refs/heads/main %s %s\n" % (h, tip) + "".join("create refs/tags/t%d %s\n" % (i, tip) for i in range(4000)) + "prepare\ncommit\n"
        p = subprocess.run(["git", "update-ref", "--stdin"], cwd=m, input=inp, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr[-300:])
        self.assertNotIn("Broken pipe", p.stderr)
        self.assertNotIn("write error", p.stderr)
        self.assertEqual(self.head(m), h)

    def test_off_never_starts_python(self):
        m = self.make("a")
        g = os.path.join(self.td(m), "gate")
        G.sync(self.td(m), m, {"main": False})
        mark = os.path.join(m, "started")
        open(os.path.join(g, "hivemux_gate.py"), "w").write("open(%r, 'w').write('x')\n" % mark)
        tip = self.head(m)
        subprocess.run(["git", "update-ref", "--stdin"], cwd=m, check=True, input="".join("create refs/tags/t%d %s\n" % (i, tip) for i in range(1000)), text=True)
        self.assertEqual(git(m, "pack-refs", "--all", check=False).returncode, 0)
        h = self.commit_on(m, "bin/x")
        self.assertEqual(self.ff(m, h).returncode, 0)
        self.assertFalse(os.path.exists(mark))


class GuardRules(unittest.TestCase):
    def test_role_cannot_touch_gate(self):
        import hivemux_guard as gd
        for c in ("echo x >> .hivemux/gate/records.tsv", "rm /p/.hivemux/gate/on.json", "TMUX_PANE=%3 hivemux team pass abc", "git -c core.hooksPath=/dev/null merge x",
                  "hivemux team gate bypass --reason x", "cp x .git/hooks/reference-transaction"):
            self.assertIsNotNone(gd.judge_bash(c, "/p", "core", {}, {}, "/q", "/m", gate_on=True), c)
            self.assertIsNone(gd.judge_bash(c, "/p", "core", {}, {}, "/q", "/m", gate_on=False), c)
        self.assertIsNotNone(gd.judge_write("/p/.hivemux/gate/on.json", "/p", "core", {}, gate_on=True))
        self.assertIsNone(gd.judge_bash("hivemux team gate status", "/p", "core", {}, {}, "/q", "/m", gate_on=True))

    def test_guard_denies_the_overrides_and_lets_reading_pass(self):
        import hivemux_guard as gd
        for c in ("git -c core.hookspath=/dev/null merge --ff-only x", "GIT_CONFIG_COUNT=1 git merge x", "GIT_CONFIG_GLOBAL=/x git merge y",
                  "git config core.hookspath x", "PATH=/x git merge a", "env -u TMUX hivemux team pass a", "rm .git/hooks/reference-transaction"):
            self.assertIsNotNone(gd.judge_bash(c, "/p", "core", {}, {}, "/q", "/m", gate_on=True), c)
        for c in ("grep -rn reference-transaction bin/", "git log -S reference-transaction", "ls .git/hooks", "cat .hivemux/gate/records.tsv",
                  'git commit -m "mentions core.hooksPath and gate bypass"', "env -u TMUX python3 -m unittest", "TMUX_PANE=%1 python3 x.py"):
            self.assertIsNone(gd.judge_bash(c, "/p", "core", {}, {}, "/q", "/m", gate_on=True), c)
        for c in ("git config --get core.hooksPath", "git config --get-all core.hooksPath", "git config --show-scope --get-all core.hooksPath",
                  "sed -n 1,5p .git/hooks/reference-transaction", "find .git/hooks -type f", "cat .git/hooks/reference-transaction", "bat .git/hooks/reference-transaction"):
            self.assertIsNone(gd.judge_bash(c, "/p", "core", {}, {}, "/q", "/m", gate_on=True), c)
        for c in ("git config core.hooksPath x", "git config --unset core.hooksPath", "sed -i s/a/b/ .git/hooks/reference-transaction", "find .git/hooks -delete"):
            self.assertIsNotNone(gd.judge_bash(c, "/p", "core", {}, {}, "/q", "/m", gate_on=True), c)
        for pth in ("/p/docs/reference-transaction.md", "/p/.hivemux/gate-notes.md"):
            self.assertIsNone(gd.judge_write(pth, "/p", "core", {}, gate_on=True), pth)
        self.assertIsNotNone(gd.judge_write("/p/.git/config", "/p", "core", {}, gate_on=True))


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
        self.assertNotEqual(self.run_cmd(None, "bypass", "--reason", "x"), 0)     # no pane id is not the person
        with mock.patch.object(sys.stdin, "isatty", return_value=True):
            self.assertEqual(self.run_cmd(None, "bypass", "--reason", "x"), 0)    # a terminal is
        self.assertNotEqual(self.run_cmd("lead", "sync"), 0)                       # sync is the person's too
        self.assertNotEqual(self.run_cmd("core", "sync"), 0)


if __name__ == "__main__":
    unittest.main()

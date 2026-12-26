"""tidy (T1/T7): a clean, idle worktree whose HEAD is in the default branch goes by itself; anything else stays with the reason; a dry run is the
same plan with nothing removed; a run for project A never touches project B."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, json, os, shutil, subprocess, sys, tempfile, time, unittest

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
os.environ["HIVEMUX_LANG"] = "en"
loader = importlib.machinery.SourceFileLoader("hivemux_worktree_td", os.path.join(BIN, "hivemux-worktree"))
wt = importlib.util.module_from_spec(importlib.util.spec_from_loader("hivemux_worktree_td", loader))
loader.exec_module(wt)
ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}


def sh(*a, cwd=None, date=None):
    r = subprocess.run(a, cwd=cwd, env={**ENV, "GIT_COMMITTER_DATE": date, "GIT_AUTHOR_DATE": date} if date else ENV, capture_output=True, text=True)
    assert r.returncode == 0, (a, r.stderr)
    return r.stdout.strip()


class Tidy(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)
        self.root0 = wt.ROOT
        self.auto0 = {k: getattr(wt, k) for k in ("DATA", "TIDY_STATE", "known_repos", "tidy_run", "free_pct", "tell_lead", "big_outside")}
        self.saved = {k: getattr(wt, k) for k in ("busy_paths", "registry", "keep_read", "notify_owner", "project_name")}
        self.busy, self.reg, self.keeps, self.fyi = {}, {}, {}, []
        self.data0, wt.DATA = wt.DATA, os.path.join(self.t, "data0")           # never the real merged-cache / 진짜 데이터 폴더는 건드리지 않는다
        self.addCleanup(setattr, wt, "DATA", self.data0)
        wt.busy_paths = lambda: self.busy
        wt.registry = lambda: self.reg
        wt.keep_read = lambda: self.keeps
        wt.notify_owner = lambda main, row, text: self.fyi.append((main, row["role"], text))
        wt.project_name = lambda main: os.path.basename(main)
        self.addCleanup(lambda: [setattr(wt, k, v) for k, v in self.saved.items()])
        os.environ["HIVEMUX_SCRATCH"] = os.path.join(self.t, "no-scratch")      # scratch is on by default: never read the real /tmp of this Mac
        self.addCleanup(os.environ.pop, "HIVEMUX_SCRATCH", None)
        self.a, self.b = self.repo("a"), self.repo("b")

    def repo(self, n):
        d = os.path.join(self.t, n)
        os.makedirs(d)
        sh("git", "init", "-q", "-b", "main", d)
        open(os.path.join(d, "f"), "w").write("1\n")
        sh("git", "-C", d, "add", "f")
        sh("git", "-C", d, "commit", "-qm", "one")
        return d

    def add(self, main, name, commit=False, old=True):
        p = os.path.join(self.t, "wt", os.path.basename(main) + "-" + name)
        sh("git", "-C", main, "worktree", "add", "-q", "-b", name, p)
        if commit:
            open(os.path.join(p, "new"), "w").write("x\n")
            sh("git", "-C", p, "add", "new")
            sh("git", "-C", p, "commit", "-qm", "work", date="2020-01-01T00:00:00" if old else None)
        if old:
            gd = sh("git", "-C", p, "rev-parse", "--absolute-git-dir")
            for f in ("HEAD", "logs/HEAD"):
                os.utime(os.path.join(gd, f), (time.time() - 86400, time.time() - 86400))
        return os.path.realpath(p)

    def plan(self, main, dry=True, **conf):
        c = wt.tidy_conf(main)
        c.update(conf)
        return {os.path.realpath(r["path"]): r for r in wt.tidy_run(main, c, dry)}

    def test_conf_is_on_by_default_mac_file_then_project_override(self):
        saved = wt.DATA
        wt.DATA = os.path.join(self.t, "data")
        self.addCleanup(setattr, wt, "DATA", saved)
        self.assertTrue(wt.tidy_conf(self.a)["enabled"])
        os.makedirs(wt.DATA)
        open(os.path.join(wt.DATA, "tidy.toml"), "w").write("[tidy]\nenabled = false\nmerged_hours = 9\n")
        c = wt.tidy_conf(self.a)
        self.assertEqual((c["enabled"], c["merged_hours"]), (False, 9))
        os.makedirs(os.path.join(self.a, ".hivemux"))
        open(os.path.join(self.a, ".hivemux", "team.toml"), "w").write('[tidy]\nenabled = true\nmerged_hours = 2\nidle_days = "x"\n')
        c = wt.tidy_conf(self.a)
        self.assertEqual((c["enabled"], c["merged_hours"], c["idle_days"]), (True, 2, 3))
        self.assertFalse(wt.tidy_conf(self.b)["enabled"])                 # B has no team.toml: it follows the Mac file

    def test_merged_clean_idle_goes_and_the_owner_hears(self):
        p = self.add(self.a, "done1")
        self.reg[p] = {"pane": "%1", "role": "dev", "at": int(time.time()) - 86400}
        rows = self.plan(self.a, dry=False)
        self.assertEqual(rows[p]["action"], "removed")
        self.assertFalse(os.path.exists(p))
        self.assertEqual([(m, r) for m, r, _ in self.fyi], [(self.a, "dev")])
        self.assertIn(p, self.fyi[0][2])
        line = [l for l in open(os.path.join(self.a, ".hivemux", "cleanup.log")).read().splitlines() if "tidy merged" in l][0]
        self.assertIn("ancestor of ", line)                            # the log says how it counts as merged, the size stays last
        self.assertTrue(line.split("\t")[-1].endswith("G"))
        self.assertIn("ancestor of ", self.fyi[0][2])

    def test_what_is_not_safe_stays_with_its_reason(self):
        un = self.add(self.a, "unmerged", commit=True)
        dirty = self.add(self.a, "dirty")
        open(os.path.join(dirty, "scrap"), "w").write("x")
        run = self.add(self.a, "running")
        self.busy = {run: ["node"]}
        kept = self.add(self.a, "kept")
        self.keeps = {kept: {"role": "qa", "until": int(time.time()) + 3600, "reason": ""}}
        fresh = self.add(self.a, "fresh", old=False)
        team = self.add(self.a, "team/x")
        rows = self.plan(self.a, dry=False)
        for p, why in ((un, "not merged"), (dirty, "not committed"), (run, "running"), (kept, "kept"), (fresh, "touched"), (team, "team role")):
            self.assertEqual(rows[p]["action"], "keep", p)
            self.assertIn(why, rows[p]["why"], p)
            self.assertTrue(os.path.isdir(p), p)
        self.assertEqual(self.fyi, [])

    def test_dry_run_is_the_same_plan_and_removes_nothing(self):
        p = self.add(self.a, "done1")
        q = self.add(self.a, "unmerged", commit=True)
        dry = self.plan(self.a, dry=True)
        self.assertEqual((dry[p]["action"], dry[q]["action"]), ("remove", "keep"))
        self.assertTrue(os.path.isdir(p) and self.fyi == [])
        real = self.plan(self.a, dry=False)
        self.assertEqual({k: ("remove" if v["action"] == "removed" else v["action"]) for k, v in real.items()}, {k: v["action"] for k, v in dry.items()})

    def test_a_run_for_a_never_touches_b(self):
        pa, pb = self.add(self.a, "done1"), self.add(self.b, "done1")
        rows = self.plan(self.a, dry=False)
        self.assertNotIn(pb, rows)
        self.assertTrue(os.path.isdir(pb))
        self.assertFalse(os.path.isdir(pa))
        self.assertFalse(os.path.exists(os.path.join(self.b, ".hivemux", "cleanup.log")))
        self.assertTrue(all(m == self.a for m, _, _ in self.fyi))

    def build_dirs(self, p, tracked=False):
        for n in ("node_modules", "target", "dist"):
            os.makedirs(os.path.join(p, n))
            open(os.path.join(p, n, "x"), "w").write("y" * 2000)
        open(os.path.join(p, ".gitignore"), "w").write("node_modules/\ntarget/\n" + ("" if tracked else "dist/\n"))
        sh("git", "-C", p, "add", ".gitignore")
        sh("git", "-C", p, "commit", "-qm", "ignore", date="2020-01-01T00:00:00")
        if tracked:
            sh("git", "-C", p, "add", "-f", "dist/x")
            sh("git", "-C", p, "commit", "-qm", "dist tracked", date="2020-01-01T00:00:00")

    def old(self, p, days=5):
        t = time.time() - days * 86400
        gd = sh("git", "-C", p, "rev-parse", "--absolute-git-dir")
        for f in ("HEAD", "logs/HEAD"):
            os.utime(os.path.join(gd, f), (t, t))
        for dp, dns, fs in os.walk(p, topdown=True):
            if ".git" in dp.split(os.sep):
                continue
            dns[:] = [x for x in dns if x != ".git"]
            for f in fs + dns + [""]:                                 # folders too: a delete or move shows in the folder's time / 폴더도
                os.utime(os.path.join(dp, f), (t, t))

    def test_idle_unmerged_loses_only_its_ignored_build_folders(self):
        p = self.add(self.a, "wip", commit=True)
        self.build_dirs(p)
        self.old(p)
        before = (sh("git", "-C", p, "status", "--porcelain"), sh("git", "-C", p, "log", "--format=%H"))
        rows = self.plan(self.a, dry=True)
        self.assertEqual(rows[p]["action"], "trim")
        self.assertTrue(os.path.isdir(os.path.join(p, "node_modules")))
        rows = self.plan(self.a, dry=False)
        self.assertEqual(rows[p]["action"], "trimmed")
        self.assertEqual([n for n in ("node_modules", "target", "dist") if os.path.exists(os.path.join(p, n))], [])
        self.assertEqual(before, (sh("git", "-C", p, "status", "--porcelain"), sh("git", "-C", p, "log", "--format=%H")))
        self.assertTrue(os.path.isfile(os.path.join(p, "new")))
        self.assertEqual(self.fyi[-1][1], "")                       # no registered owner here: nobody to tell, no crash

    def test_recent_work_running_tracked_or_linked_build_folders_stay(self):
        recent = self.add(self.a, "recent", commit=True)
        self.build_dirs(recent)
        run = self.add(self.a, "run", commit=True)
        self.build_dirs(run)
        self.old(run)
        self.busy = {run: ["node"]}
        tracked = self.add(self.a, "trk", commit=True)
        self.build_dirs(tracked, tracked=True)
        self.old(tracked)
        link = self.add(self.a, "lnk", commit=True)
        os.symlink(recent, os.path.join(link, "node_modules"))
        self.old(link)
        rows = self.plan(self.a, dry=False)
        self.assertEqual(rows[recent]["action"], "keep")
        self.assertEqual(rows[run]["action"], "keep")
        self.assertTrue(os.path.isdir(os.path.join(run, "node_modules")))
        self.assertEqual(rows[tracked]["trim"], ["node_modules", "target"])      # dist holds tracked files: it stays
        self.assertTrue(os.path.isfile(os.path.join(tracked, "dist", "x")))
        self.assertEqual(rows[link]["action"], "keep")                           # a link is not a real install
        self.assertTrue(os.path.isdir(os.path.join(recent, "node_modules")))

    def test_trim_of_a_never_touches_b(self):
        pa, pb = self.add(self.a, "wip", commit=True), self.add(self.b, "wip", commit=True)
        for p in (pa, pb):
            self.build_dirs(p)
            self.old(p)
        self.plan(self.a, dry=False)
        self.assertFalse(os.path.exists(os.path.join(pa, "node_modules")))
        self.assertTrue(os.path.isdir(os.path.join(pb, "node_modules")))

    def dirty(self, main, name, old=True):
        """a merged worktree with a changed tracked file, a deleted one and a new untracked one"""
        p = self.add(main, name)
        open(os.path.join(p, "f"), "w").write("changed\n")
        open(os.path.join(p, "g-" + name), "w").write("will go\n")
        sh("git", "-C", p, "add", "g-" + name)
        sh("git", "-C", p, "commit", "-qm", "g", date="2020-01-01T00:00:00")
        sh("git", "-C", main, "merge", "-q", "--no-edit", name, date="2020-01-01T00:00:00")
        os.remove(os.path.join(p, "g-" + name))
        open(os.path.join(p, "untracked.txt"), "w").write("new\n")
        if old:
            self.old(p, days=10)
        return p

    def test_merged_dirty_idle_is_saved_removed_and_restored_the_same(self):
        p = self.dirty(self.a, "dirty1")
        self.reg[p] = {"pane": "%1", "role": "dev", "at": int(time.time()) - 86400 * 10}
        want = sh("git", "-C", p, "status", "--porcelain")
        self.dirty_branch = sh("git", "-C", p, "branch", "--show-current")
        rows = self.plan(self.a, dry=True)
        self.assertEqual(rows[p]["action"], "save")
        self.assertTrue(os.path.isdir(p))
        rows = self.plan(self.a, dry=False)
        self.assertEqual(rows[p]["action"], "saved")
        self.assertFalse(os.path.exists(p))
        self.assertIn("worktree restore a-dirty1", self.fyi[-1][2])
        self.assertIn("merged (ancestor of ", self.fyi[-1][2])
        self.assertEqual([x[0] for x in wt.saved_refs(self.a)], [wt.SAVED + "a-dirty1"])
        wt.ROOT = os.path.join(self.t, "place")
        self.assertEqual(wt.cmd_restore(["a-dirty1", self.a]), 0)
        back = os.path.join(wt.ROOT, wt.project_name(self.a), "a-dirty1")
        self.assertEqual(sh("git", "-C", back, "status", "--porcelain"), want)
        self.assertEqual(open(os.path.join(back, "f")).read(), "changed\n")
        self.assertEqual(open(os.path.join(back, "untracked.txt")).read(), "new\n")
        self.assertFalse(os.path.exists(os.path.join(back, "g-dirty1")))
        self.assertEqual(wt.saved_refs(self.a), [])
        self.assertTrue(rows[p]["why"].startswith("merged (ancestor of "), rows[p]["why"])         # the log says how it counts as merged
        self.assertEqual(sh("git", "-C", back, "branch", "--show-current"), self.dirty_branch)    # the deleted branch is made again, not a detached HEAD
        self.assertEqual(wt.cmd_restore(["a-dirty1", self.a]), 1)

    def test_dirty_that_was_touched_lately_or_runs_or_is_not_merged_stays(self):
        recent = self.dirty(self.a, "recent", old=False)
        run = self.dirty(self.a, "run")
        self.busy = {run: ["node"]}
        un = self.add(self.a, "un", commit=True)
        open(os.path.join(un, "f"), "w").write("edit\n")
        self.old(un, days=10)
        rows = self.plan(self.a, dry=False)
        for p in (recent, run, un):
            self.assertEqual(rows[p]["action"] in ("keep", "trim"), True, p)
            self.assertTrue(os.path.isdir(p), p)
        self.assertEqual(wt.saved_refs(self.a), [])

    def test_saved_ones_expire_and_a_never_touches_b(self):
        pa, pb = self.dirty(self.a, "d1"), self.dirty(self.b, "d1")
        self.plan(self.a, dry=False)
        self.assertTrue(os.path.isdir(pb))
        self.assertEqual(wt.saved_refs(self.b), [])
        self.assertEqual(len(wt.saved_refs(self.a)), 1)
        ref = wt.saved_refs(self.a)[0][0]
        c = dict(wt.tidy_conf(self.a), saved_days=0.0001) if False else wt.tidy_conf(self.a)
        c["saved_days"] = 1
        self.assertEqual(wt.expire_saved(self.a, c), [])                     # still within its days
        sh("git", "-C", self.a, "update-ref", ref, sh("git", "-C", self.a, "commit-tree", sh("git", "-C", self.a, "rev-parse", "HEAD^{tree}"), "-m", "old", date="2020-01-01T00:00:00"))
        self.assertEqual(wt.expire_saved(self.a, c), [ref])

    def test_dirty_with_env_local_is_kept_and_the_owner_hears_once(self):
        p = self.dirty(self.a, "envy")
        self.reg[p] = {"pane": "%1", "role": "dev", "at": int(time.time()) - 86400 * 10}
        open(os.path.join(self.a, ".gitignore"), "a").write(".env.local\n__pycache__/\n")
        sh("git", "-C", self.a, "add", ".gitignore")
        sh("git", "-C", self.a, "commit", "-qm", "ignore", date="2020-01-01T00:00:00")
        sh("git", "-C", p, "merge", "-q", "main")
        open(os.path.join(p, ".env.local"), "w").write("SECRET=1\n")
        os.makedirs(os.path.join(p, "__pycache__"))
        open(os.path.join(p, "__pycache__", "x.pyc"), "w").write("x")
        self.old(p, days=10)
        row = self.plan(self.a, dry=True)[p]
        self.assertEqual(row["action"], "keep")
        self.assertIn("ignored files not regenerable: .env.local", row["why"])
        self.assertEqual(self.fyi, [])                                     # a dry run tells nobody
        self.plan(self.a, dry=False)
        self.plan(self.a, dry=False)
        self.assertTrue(os.path.isfile(os.path.join(p, ".env.local")))
        self.assertEqual(wt.saved_refs(self.a), [])
        self.assertEqual(len(self.fyi), 1)                                 # once, not every run
        os.remove(os.path.join(p, ".env.local"))
        self.old(p, days=10)
        self.assertEqual(self.plan(self.a, dry=True)[p]["action"], "save")  # __pycache__ alone is regenerable


    def lockwt(self, main, name, lock="L2\n"):
        p = self.add(main, name)
        open(os.path.join(p, "package-lock.json"), "w").write(lock)
        sh("git", "-C", p, "add", "package-lock.json")
        sh("git", "-C", p, "commit", "-qm", "lock " + name, date="2020-01-01T00:00:00")
        os.makedirs(os.path.join(p, "node_modules", "pkg"))
        open(os.path.join(p, "node_modules", "pkg", "i.js"), "w").write(name)
        self.old(p, 2)                                                        # pooled only once idle >= pool_idle_days (1), before trim's 3
        return p

    def test_same_lockfile_shares_one_install_and_removing_one_keeps_the_other(self):
        wt.ROOT = os.path.join(self.t, "place")
        self.addCleanup(setattr, wt, "ROOT", self.root0)
        open(os.path.join(self.a, ".gitignore"), "w").write("node_modules/\n")
        open(os.path.join(self.a, "package-lock.json"), "w").write("L1\n")                 # main's lockfile differs from the two below
        sh("git", "-C", self.a, "add", ".gitignore", "package-lock.json")
        sh("git", "-C", self.a, "commit", "-qm", "ignore")
        w1, w2 = self.lockwt(self.a, "w1"), self.lockwt(self.a, "w2")
        rows = self.plan(self.a, dry=True)
        self.assertEqual((rows[w1]["action"], rows[w2]["action"]), ("pool", "pool"))
        self.assertFalse(os.path.islink(os.path.join(w1, "node_modules")))        # a dry run changes nothing
        self.plan(self.a, dry=False)
        l1, l2 = os.path.join(w1, "node_modules"), os.path.join(w2, "node_modules")
        self.assertTrue(os.path.islink(l1) and os.path.islink(l2))
        self.assertEqual(os.path.realpath(l1), os.path.realpath(l2))
        self.assertTrue(os.path.realpath(l1).startswith(os.path.realpath(wt.ROOT)))   # under the place, not in a worktree
        self.assertFalse(os.path.realpath(l1).startswith(w1) or os.path.realpath(l1).startswith(w2))
        self.assertTrue(os.path.isfile(os.path.join(l2, "pkg", "i.js")))
        self.assertEqual(sh("git", "-C", w1, "status", "--porcelain"), "")
        self.assertTrue(wt.remove(w1)[0])
        self.assertTrue(os.path.isfile(os.path.join(l2, "pkg", "i.js")))          # w2 still works
        self.plan(self.a, dry=False)
        self.assertTrue(os.path.isdir(os.path.dirname(os.path.realpath(l2))))     # still linked: not collected

    def test_new_worktree_links_the_pool_and_another_project_never_shares(self):
        wt.ROOT = os.path.join(self.t, "place")
        self.addCleanup(setattr, wt, "ROOT", self.root0)
        for m in (self.a, self.b):
            open(os.path.join(m, ".gitignore"), "w").write("node_modules/\n")
            sh("git", "-C", m, "add", ".gitignore")
            sh("git", "-C", m, "commit", "-qm", "ignore")
        w1 = self.lockwt(self.a, "w1")
        self.plan(self.a, dry=False)
        w3 = self.add(self.a, "w3")
        open(os.path.join(w3, "package-lock.json"), "w").write("L2\n")
        self.assertEqual(os.path.realpath(wt.share_node_modules(self.a, w3)), os.path.dirname(os.path.realpath(os.path.join(w1, "node_modules"))))
        self.assertEqual(os.path.realpath(os.path.join(w3, "node_modules")), os.path.realpath(os.path.join(w1, "node_modules")))
        wb = self.lockwt(self.b, "wb")                       # same lock content, other project: its own install
        self.plan(self.b, dry=False)
        self.assertNotEqual(os.path.realpath(os.path.join(wb, "node_modules")), os.path.realpath(os.path.join(w1, "node_modules")))
        self.assertTrue(os.path.islink(os.path.join(w1, "node_modules")))

    def test_running_worktree_and_unlisted_pool_are_left_alone(self):
        wt.ROOT = os.path.join(self.t, "place")
        self.addCleanup(setattr, wt, "ROOT", self.root0)
        open(os.path.join(self.a, ".gitignore"), "w").write("node_modules/\n")
        sh("git", "-C", self.a, "add", ".gitignore")
        sh("git", "-C", self.a, "commit", "-qm", "ignore")
        w1 = self.lockwt(self.a, "w1")
        self.busy = {w1: ["node"]}
        self.assertNotEqual(self.plan(self.a, dry=False)[w1]["action"], "moved")
        self.assertFalse(os.path.islink(os.path.join(w1, "node_modules")))        # an install may be running in it


    def test_scratch_of_a_gone_session_goes_a_live_ones_fresh_folder_stays_and_b_is_untouched(self):
        base = self.scratch_env(live=["live1"])
        for sid, m in (("gone1", self.a), ("live1", self.a), ("gone2", self.b)):
            self.transcript(sid, m)
        old = time.time() - 3 * 86400

        def mk(main, sid, *subs):
            d = os.path.join(base, wt.encode_cwd(main), sid)
            for n in subs or ("x",):
                os.makedirs(os.path.join(d, n))
                open(os.path.join(d, n, "f"), "w").write("1")
                os.utime(os.path.join(d, n, "f"), (old, old))
                os.utime(os.path.join(d, n), (old, old))
            os.utime(d, (old, old))
            return os.path.realpath(d)
        gone, live, other = mk(self.a, "gone1"), mk(self.a, "live1", "stale", "fresh"), mk(self.b, "gone2")
        open(os.path.join(live, "fresh", "g"), "w").write("new")              # modified just now
        for r in (os.path.join(live, "fresh"),):
            os.utime(os.path.join(r, "f"), None)
        self.assertEqual(self.plan(self.a, dry=True, scratch=False), {})     # the knob can turn it off
        rows = self.plan(self.a, dry=True, scratch=True)
        self.assertEqual(rows[gone]["action"], "scratch")
        self.assertEqual(rows[os.path.join(live, "stale")]["action"], "scratch")
        self.assertNotIn(os.path.join(live, "fresh"), rows)
        self.assertNotIn(other, rows)
        self.assertTrue(os.path.isdir(gone))                                   # a dry run removes nothing
        self.busy = {os.path.join(live, "stale"): ["node"]}
        self.assertNotIn(os.path.join(live, "stale"), self.plan(self.a, dry=True, scratch=True))   # something runs in it
        self.busy = {}
        self.plan(self.a, dry=False, scratch=True)
        self.assertFalse(os.path.isdir(gone))
        self.assertFalse(os.path.isdir(os.path.join(live, "stale")))
        self.assertTrue(os.path.isdir(os.path.join(live, "fresh")))
        self.assertTrue(os.path.isdir(other))
        wt.live_sessions = lambda: None                                        # tmux silent: never read as "all gone"
        self.assertNotIn(os.path.join(live, "fresh"), self.plan(self.a, dry=True, scratch=True))


    def test_auto_runs_when_due_skips_disabled_and_low_disk_asks_the_lead_once(self):
        wt.DATA = os.path.join(self.t, "data")
        wt.TIDY_STATE = os.path.join(wt.DATA, "tidy-state")
        self.addCleanup(lambda: [setattr(wt, k, v) for k, v in self.auto0.items()])
        os.makedirs(os.path.join(self.b, ".hivemux"))
        open(os.path.join(self.b, ".hivemux", "team.toml"), "w").write("[tidy]\nenabled = false\n")
        wt.known_repos = lambda: [self.a, self.b]
        calls, told, free = [], [], [50.0]
        wt.tidy_run = lambda main, conf, dry=True: calls.append(main) or []
        wt.free_pct = lambda path: free[0]
        wt.tell_lead = lambda main, text: told.append((main, text))
        wt.big_outside = lambda limit=4: [(59.0, "~/Library/Developer")]
        self.assertEqual(wt.tidy_auto(now=1000), [self.a])                 # first run; b is off
        self.assertEqual(wt.tidy_auto(now=1100), [])                       # nothing moved, not yet merged_hours
        open(os.path.join(self.a, "g"), "w").write("2\n")
        sh("git", "-C", self.a, "add", "g")
        sh("git", "-C", self.a, "commit", "-qm", "two")
        self.assertEqual(wt.tidy_auto(now=1200), [self.a])                 # the default branch moved
        self.assertEqual(wt.tidy_auto(now=1200 + 6 * 3600), [self.a])      # merged_hours passed
        free[0] = 5.0
        self.assertEqual(wt.tidy_auto(now=1200 + 6 * 3600 + 3600), [self.a])  # low disk: tidied (at most hourly)
        self.assertEqual(len(told), 1)
        self.assertIn("Library/Developer", told[0][1])
        self.assertIn("Library/Developer", open(os.path.join(self.a, ".hivemux", "disk-low.md")).read())
        self.assertEqual(wt.tidy_auto(now=1200 + 6 * 3600 + 3700), [])      # still low, less than an hour later: not again
        self.assertEqual(wt.tidy_auto(now=1200 + 6 * 3600 + 7300), [self.a])  # an hour on: tidies, but does not ask again
        self.assertEqual(len(told), 1)
        free[0] = 20.0                                                      # above the knob plus a margin
        wt.tidy_auto(now=1200 + 6 * 3600 + 7400)
        self.assertFalse(os.path.exists(os.path.join(self.a, ".hivemux", "disk-low.md")))
        free[0] = 5.0
        wt.tidy_auto(now=1200 + 6 * 3600 + 20000)
        self.assertEqual(len(told), 2)                                     # a new episode
        self.assertNotIn(self.b, calls)


    def test_clean_merged_with_env_local_is_kept_and_the_owner_hears_once(self):
        open(os.path.join(self.a, ".gitignore"), "w").write(".env.local\n")
        sh("git", "-C", self.a, "add", ".gitignore")
        sh("git", "-C", self.a, "commit", "-qm", "ignore", date="2020-01-01T00:00:00")
        p = self.add(self.a, "clean1")
        self.reg[p] = {"role": "dev", "at": 0}
        open(os.path.join(p, ".env.local"), "w").write("SECRET=1\n")
        row = self.plan(self.a, dry=True)[p]
        self.assertEqual(row["action"], "keep")
        self.assertIn("ignored files not regenerable: .env.local", row["why"])
        self.assertEqual(self.fyi, [])
        self.plan(self.a, dry=False)
        self.plan(self.a, dry=False)
        self.assertTrue(os.path.isfile(os.path.join(p, ".env.local")))
        self.assertEqual(len(self.fyi), 1)
        os.remove(os.path.join(p, ".env.local"))
        self.assertEqual(self.plan(self.a, dry=True)[p]["action"], "remove")


    # ---- review 9ec54e5 ----
    def transcript(self, sid, cwd, days=3):
        """The session's conversation file, as Claude Code writes it: where it ran, and when it last changed"""
        f = os.path.join(wt.HOME, ".claude", "projects", "p", sid + ".jsonl")
        os.makedirs(os.path.dirname(f), exist_ok=True)
        open(f, "w").write(json.dumps({"type": "user", "cwd": cwd}) + "\n")
        os.utime(f, (time.time() - days * 86400,) * 2)

    def scratch_env(self, live=()):
        base = os.path.join(self.t, "scratch")
        self.addCleanup(setattr, wt, "HOME", wt.HOME)
        wt.HOME = os.path.join(self.t, "home")
        os.environ["HIVEMUX_SCRATCH"] = base
        self.addCleanup(os.environ.pop, "HIVEMUX_SCRATCH", None)
        self.addCleanup(setattr, wt, "live_sessions", wt.live_sessions)
        wt.live_sessions = lambda: set(live)
        return base

    def mk_scratch(self, base, main, sid, files, days=3):
        d = os.path.join(base, wt.encode_cwd(main), sid)
        self.transcript(sid, main, days)
        old = time.time() - days * 86400
        for f in files:
            fp = os.path.join(d, f)
            os.makedirs(os.path.dirname(fp), exist_ok=True)
            open(fp, "w").write("x")
            os.utime(fp, (old, old))
        for dp, dns, _ in os.walk(d):
            for x in dns + [""]:
                os.utime(os.path.join(dp, x), (old, old))
        return os.path.realpath(d)

    def test_b1_scratch_holding_a_git_checkout_is_kept(self):
        base = self.scratch_env()
        d = self.mk_scratch(base, self.a, "gone1", ["scratchpad/c/wip.txt"])
        sh("git", "init", "-q", os.path.join(d, "scratchpad", "c"))
        for x in (d, os.path.join(d, "scratchpad"), os.path.join(d, "scratchpad", "c")):
            os.utime(x, (time.time() - 3 * 86400,) * 2)
        self.plan(self.a, dry=False, scratch=True)
        self.assertTrue(os.path.isfile(os.path.join(d, "scratchpad", "c", "wip.txt")))

    def test_b2_scratch_too_big_to_judge_is_kept(self):
        base = self.scratch_env(live=["live1"])
        d = self.mk_scratch(base, self.a, "live1", ["scratchpad/clone/%d" % i for i in range(60)])
        orig = wt.walk_facts
        self.addCleanup(setattr, wt, "walk_facts", orig)
        wt.walk_facts = lambda x: orig(x, cap=20)
        self.assertEqual(self.plan(self.a, dry=True, scratch=True), {})
        wt.walk_facts = orig
        self.assertIn(os.path.join(d, "scratchpad"), self.plan(self.a, dry=True, scratch=True))     # judged when small enough

    def test_b3_scratch_of_a_project_with_the_same_name_prefix_is_not_touched(self):
        base = self.scratch_env()
        proj, other = self.repo("proj"), self.repo("proj-autopilot")
        d = self.mk_scratch(base, other, "gone9", ["scratchpad/f"])
        self.assertEqual(wt.scratch_plan(proj, dict(wt.tidy_conf(proj), scratch=True), {}), [])
        self.assertEqual([os.path.realpath(r["path"]) for r in wt.scratch_plan(other, dict(wt.tidy_conf(other), scratch=True), {})], [d])
        self.assertEqual(wt.encode_cwd("/a_b/c.d"), "-a-b-c-d")

    def test_b4_same_folder_name_in_two_places_never_shares_or_loses_an_install(self):
        wt.ROOT = os.path.join(self.t, "place")
        self.addCleanup(setattr, wt, "ROOT", self.root0)
        x, y = self.repo("x/app") if False else None, None
        xr, yr = os.path.join(self.t, "x", "app"), os.path.join(self.t, "y", "app")
        for r in (xr, yr):
            os.makedirs(r)
            sh("git", "init", "-q", "-b", "main", r)
            open(os.path.join(r, ".gitignore"), "w").write("node_modules/\n")
            open(os.path.join(r, "f"), "w").write("1\n")
            sh("git", "-C", r, "add", "-A")
            sh("git", "-C", r, "commit", "-qm", "one")
        wy = self.lockwt(yr, "wb")
        wx = self.lockwt(xr, "wa")
        self.plan(yr, dry=False)
        link = os.path.join(wy, "node_modules")
        pool = os.path.dirname(os.path.realpath(link))
        os.utime(pool, (time.time() - 2 * 86400,) * 2)
        self.plan(xr, dry=False)
        self.assertTrue(os.path.isfile(os.path.join(link, "pkg", "i.js")))     # x's run never reaches y's pool
        self.assertNotEqual(os.path.realpath(os.path.join(wx, "node_modules")), os.path.realpath(link))

    def test_b5_save_refuses_nested_repo_and_staged_only_content_and_keeps_the_tree(self):
        p = self.dirty(self.a, "n1")
        sh("git", "init", "-q", os.path.join(p, "vendor"))
        open(os.path.join(p, "vendor", "x"), "w").write("1")
        sh("git", "-C", os.path.join(p, "vendor"), "add", "x")
        sh("git", "-C", os.path.join(p, "vendor"), "commit", "-qm", "v")
        self.old(p, days=10)
        os.utime(os.path.join(p, "vendor"), (time.time() - 10 * 86400,) * 2)
        row = self.plan(self.a, dry=False)[p]
        self.assertEqual(row["action"], "keep")
        self.assertIn("nested repository", row["why"])
        self.assertTrue(os.path.isfile(os.path.join(p, "vendor", "x")))
        self.assertEqual(wt.saved_refs(self.a), [])
        q = self.dirty(self.a, "n2")                                           # staged version differs from the disk
        open(os.path.join(q, "f"), "w").write("staged version\n")
        sh("git", "-C", q, "add", "f")
        open(os.path.join(q, "f"), "w").write("on disk\n")
        self.old(q, days=10)
        row = self.plan(self.a, dry=False)[q]
        self.assertEqual(row["action"], "keep")
        self.assertIn("staged content", row["why"])
        self.assertTrue(os.path.isdir(q))

    def test_b6_edit_among_many_changes_or_with_a_non_ascii_name_keeps_the_tree_in_use(self):
        p = self.dirty(self.a, "k1")
        for i in range(301):
            open(os.path.join(p, "a%03d.txt" % i), "w").write("x")
        self.old(p, days=10)
        open(os.path.join(p, "zz-now.txt"), "w").write("now")
        self.assertEqual(self.plan(self.a, dry=True)[p]["action"], "keep")
        q = self.dirty(self.a, "k2")
        open(os.path.join(q, "\uba54\ubaa8.md"), "w").write("now")           # edited a minute ago, Korean name
        self.assertEqual(self.plan(self.a, dry=True)[q]["action"], "keep")
        self.assertGreater(wt.newest_change(q), time.time() - 60)

    def test_b7_skip_worktree_edit_is_a_change_and_the_tree_stays(self):
        p = self.add(self.a, "h1")
        sh("git", "-C", p, "update-index", "--skip-worktree", "f")
        open(os.path.join(p, "f"), "w").write("local config edit\n")
        self.assertEqual(sh("git", "-C", p, "status", "--porcelain"), "")
        row = self.plan(self.a, dry=False)[p]
        self.assertEqual(row["action"], "keep")
        self.assertEqual(open(os.path.join(p, "f")).read(), "local config edit\n")

    def test_b8_a_tick_has_a_time_budget_and_low_disk_runs_at_most_hourly(self):
        wt.DATA = os.path.join(self.t, "data")
        wt.TIDY_STATE = os.path.join(wt.DATA, "tidy-state")
        self.addCleanup(lambda: [setattr(wt, k, v) for k, v in self.auto0.items()])
        self.addCleanup(setattr, wt, "TIDY_BUDGET", wt.TIDY_BUDGET)
        wt.known_repos = lambda: [self.a, self.b]
        calls = []
        wt.tidy_run = lambda main, conf, dry=True: calls.append(main) or []
        wt.TIDY_BUDGET = -1
        self.assertEqual(wt.tidy_auto(now=1000), [])                           # budget spent: waits for the next tick
        wt.TIDY_BUDGET = 60
        self.assertEqual(sorted(wt.tidy_auto(now=1000)), sorted([self.a, self.b]))

    def test_b1b_scratch_with_a_bare_repo_is_kept_and_a_checkout_made_after_the_plan_too(self):
        base = self.scratch_env()
        d = self.mk_scratch(base, self.a, "gone2", ["scratchpad/notes.txt"])
        sh("git", "init", "-q", "--bare", os.path.join(d, "scratchpad", "remote.git"))
        for x in (d, os.path.join(d, "scratchpad"), os.path.join(d, "scratchpad", "remote.git")):
            os.utime(x, (time.time() - 3 * 86400,) * 2)
        self.plan(self.a, dry=False, scratch=True)
        self.assertTrue(os.path.isdir(os.path.join(d, "scratchpad", "remote.git", "objects")))
        e = self.mk_scratch(base, self.a, "gone3", ["scratchpad/n.txt"])             # planned, then a checkout appears before the removal
        orig = wt.scratch_plan
        self.addCleanup(setattr, wt, "scratch_plan", orig)
        def late(main, conf, busy):
            rows = orig(main, conf, busy)
            sh("git", "init", "-q", os.path.join(e, "scratchpad", "late"))
            return rows
        wt.scratch_plan = late
        self.plan(self.a, dry=False, scratch=True)
        self.assertTrue(os.path.isdir(os.path.join(e, "scratchpad", "late", ".git")))

    def test_t2b_an_older_cache_entry_is_not_shown_as_merged_merged(self):
        p = self.add(self.a, "pg")
        heads = [sh("git", "-C", p, "rev-parse", "HEAD"), sh("git", "-C", p, "rev-parse", "main^{commit}")]
        os.makedirs(wt.DATA, exist_ok=True)
        json.dump({",".join(heads): True}, open(os.path.join(wt.DATA, "merged-cache.json"), "w"))
        self.assertEqual(wt.merged_how(p, ["main"]), "judged earlier, how not recorded")

    def test_t2c_restore_goes_detached_when_git_refuses_the_branch_name(self):
        p = self.dirty(self.a, "dirty2")
        self.reg[p] = {"pane": "%1", "role": "dev", "at": int(time.time()) - 86400 * 10}
        self.assertEqual(self.plan(self.a, dry=False)[p]["action"], "saved")
        sh("git", "-C", self.a, "branch", "dirty2/x")                 # "dirty2" can not be made again while "dirty2/x" exists
        wt.ROOT = os.path.join(self.t, "place")
        self.assertEqual(wt.cmd_restore(["a-dirty2", self.a]), 0)
        back = os.path.join(wt.ROOT, wt.project_name(self.a), "a-dirty2")
        self.assertEqual(open(os.path.join(back, "f")).read(), "changed\n")
        self.assertEqual(wt.saved_refs(self.a), [])

    def test_t2_merged_by_other_commits_says_so_in_its_reason(self):
        p = self.add(self.a, "pe", commit=True)
        sh("git", "-C", self.a, "cherry-pick", "pe")                  # same change, a different commit on main
        wt.MERGED_DEADLINE[0] = 0
        how = wt.merged_how(p, ["main"])
        self.assertTrue(how.startswith("patch-equal in main"), how)
        self.assertIn("in main as other commits", how)
        tip = sh("git", "-C", self.a, "commit-tree", "main^{tree}", "-p", "main", "-m", "e")       # another ref with another tip
        sh("git", "-C", self.a, "update-ref", "refs/heads/trunk", tip)
        self.assertIn("in trunk as other commits", wt.merged_how(p, ["trunk"]))
        self.assertTrue(wt.merged_into(p, ["main"]))
        p2 = self.add(self.a, "pf")
        self.assertTrue(wt.merged_how(p2, ["main"]).startswith("ancestor of main"))

    def test_b3b_two_repos_whose_paths_encode_alike_the_session_cwd_picks_the_owner(self):
        base = self.scratch_env()
        h1, h2 = os.path.join(self.t, "hm", "auto-x"), os.path.join(self.t, "hm-auto", "x")
        for r in (h1, h2):
            os.makedirs(r)
            sh("git", "init", "-q", "-b", "main", r)
            open(os.path.join(r, "f"), "w").write("1")
            sh("git", "-C", r, "add", "f")
            sh("git", "-C", r, "commit", "-qm", "one")
        self.assertEqual(wt.encode_cwd(h1), wt.encode_cwd(h2))
        d = self.mk_scratch(base, h2, "gone4", ["scratchpad/notes.md"])
        self.addCleanup(setattr, wt, "known_repos", wt.known_repos)
        wt.known_repos = lambda: [h1, h2]
        conf = lambda m: dict(wt.tidy_conf(m), scratch=True)
        self.assertEqual(wt.scratch_plan(h1, conf(h1), {}), [])                       # the session ran in h2, not h1
        rows = wt.scratch_plan(h2, conf(h2), {})                                      # and h2's own scratch is no longer left to leak
        self.assertEqual([os.path.realpath(r["path"]) for r in rows], [os.path.realpath(d)])
        self.assertTrue(os.path.isfile(os.path.join(d, "scratchpad", "notes.md")))

    def test_b5b_submodule_work_is_never_force_removed(self):
        sub = self.repo("subsrc")
        p = self.add(self.a, "s1")
        sh("git", "-C", p, "-c", "protocol.file.allow=always", "submodule", "add", "-q", sub, "sub")
        sh("git", "-C", p, "commit", "-qm", "sub")
        sh("git", "-C", self.a, "merge", "-q", "--no-edit", "s1")
        open(os.path.join(p, "sub", "notes.txt"), "w").write("only here\n")              # untracked file inside the submodule
        open(os.path.join(p, "f"), "w").write("top edit\n")
        ref, why = wt.save_changes(p, "s1")                                    # the save itself refuses: --force would delete the submodule's own files and refs
        self.assertEqual(ref, "")
        self.assertIn("submodule", why)
        self.old(p, days=10)
        row = self.plan(self.a, dry=False)[p]
        self.assertEqual(row["action"], "keep")
        self.assertTrue(os.path.isfile(os.path.join(p, "sub", "notes.txt")))
        self.assertEqual(wt.saved_refs(self.a), [])

    def test_b6b_a_delete_or_move_just_now_keeps_the_tree_in_use(self):
        p = self.dirty(self.a, "d1")
        self.old(p, days=10)
        self.assertEqual(self.plan(self.a, dry=True)[p]["action"], "save")      # control: nothing recent
        os.remove(os.path.join(p, "f"))                                         # deleted a minute ago, the only recent change
        self.assertEqual(self.plan(self.a, dry=True)[p]["action"], "keep")
        q = self.dirty(self.a, "d2")
        self.old(q, days=10)
        os.makedirs(os.path.join(q, "newdir"))
        os.rename(os.path.join(q, "untracked.txt"), os.path.join(q, "newdir", "untracked.txt"))
        self.assertEqual(self.plan(self.a, dry=True)[q]["action"], "keep")

    def test_b8b_merged_judgment_is_remembered_and_a_slow_one_waits_for_the_next_run(self):
        wt.DATA = os.path.join(self.t, "data")
        self.addCleanup(lambda: setattr(wt, "DATA", self.auto0["DATA"]))
        p = self.add(self.a, "m1", commit=True)
        calls = []
        orig = wt.git
        self.addCleanup(setattr, wt, "git", orig)
        wt.git = lambda d, *a, **k: (calls.append(a[0]), orig(d, *a, **k))[1]
        wt.MERGED_DEADLINE[0] = time.time() - 1                                  # out of time: unknown = not merged, nothing remembered
        self.addCleanup(wt.MERGED_DEADLINE.__setitem__, 0, 0.0)
        self.assertFalse(wt.merged_into(p, ["main"]))
        self.assertNotIn("cherry", calls)
        wt.MERGED_DEADLINE[0] = 0.0
        self.assertFalse(wt.merged_into(p, ["main"]))
        self.assertIn("cherry", calls)
        calls.clear()
        self.assertFalse(wt.merged_into(p, ["main"]))
        self.assertNotIn("cherry", calls)                                        # remembered by HEAD and the ref tip

    def test_b8c_a_new_low_disk_episode_runs_at_once_even_after_a_recent_run(self):
        wt.DATA = os.path.join(self.t, "data")
        wt.TIDY_STATE = os.path.join(wt.DATA, "tidy-state")
        self.addCleanup(lambda: [setattr(wt, k, v) for k, v in self.auto0.items()])
        wt.known_repos = lambda: [self.a]
        calls = []
        wt.tidy_run = lambda main, conf, dry=True: calls.append(main) or []
        wt.free_pct = lambda m: 50
        wt.tell_lead = lambda *a: None
        wt.big_outside = lambda: []
        self.assertEqual(wt.tidy_auto(now=1000), [self.a])
        wt.free_pct = lambda m: 3                                               # the disk fills 10 minutes later
        self.assertEqual(wt.tidy_auto(now=1600), [self.a])
        self.assertEqual(wt.tidy_auto(now=1900), [])                            # same episode: hourly
        self.assertEqual(wt.tidy_auto(now=1600 + 3600), [self.a])

    def test_scratch_is_on_by_default_and_a_project_can_turn_it_off(self):
        self.assertTrue(wt.tidy_conf(self.a)["scratch"])
        os.makedirs(os.path.join(self.a, ".hivemux"))
        open(os.path.join(self.a, ".hivemux", "team.toml"), "w").write("[tidy]\nscratch = false\n")
        self.assertFalse(wt.tidy_conf(self.a)["scratch"])

    def test_every_row_of_a_plan_says_its_reason(self):
        self.add(self.a, "w1")
        self.add(self.a, "w2", commit=True)
        p = self.add(self.a, "w3")
        open(os.path.join(p, "dirty"), "w").write("x\n")
        rows = wt.tidy_plan(self.a, wt.tidy_conf(self.a), {})
        self.assertGreaterEqual(len(rows), 3)
        for r in rows:
            self.assertTrue(r["why"].strip(), r)                       # a kept row names why, in dry run and log alike
        self.assertTrue(all(r["rule"] or r["action"] == "keep" for r in rows))

    def test_b8e_real_ticks_stop_at_the_box_and_the_next_tick_goes_on_where_it_stopped(self):
        wt.DATA = os.path.join(self.t, "data")
        wt.TIDY_STATE = os.path.join(wt.DATA, "tidy-state")
        self.addCleanup(lambda: [setattr(wt, k, v) for k, v in self.auto0.items()])
        self.addCleanup(setattr, wt, "TIDY_PROJECT", wt.TIDY_PROJECT)
        self.addCleanup(setattr, wt, "git", wt.git)
        self.addCleanup(wt.PLAN_CURSOR.__setitem__, 0, 0)
        n = 12
        for i in range(n):
            self.add(self.a, "e%d" % i, commit=True)                    # not merged: each one costs a (slow) cherry
        wt.known_repos = lambda: [self.a]
        wt.free_pct = lambda m: 50
        wt.tell_lead = lambda *a: None
        wt.big_outside = lambda: []
        orig, looked = wt.state, []
        self.addCleanup(setattr, wt, "state", orig)

        def slow(d, *a, **k):                                           # every tree costs 0.3 s to look at
            looked.append(os.path.realpath(d))
            time.sleep(0.3)
            return orig(d, *a, **k)
        wt.state = slow
        wt.TIDY_PROJECT = 1.0
        ticks, seen = [], set()
        for i in range(14):
            looked.clear()
            t0 = time.time()
            ran = wt.tidy_auto(now=1000 + i * 10)
            ticks.append((round(time.time() - t0, 2), len(looked), len(ran)))
            seen |= set(looked)
            if not ran:
                break
        self.assertLess(ticks[0][0], 1.0 + 2.5, ticks)                 # the box (1 s) plus the tree in flight and the rest of the tick, not 12 x 0.3 s
        self.assertLess(ticks[0][1], n, ticks)                         # it did not look at them all
        self.assertGreater(len(ticks), 2, ticks)                       # so there were more ticks
        self.assertEqual(len(seen), n, (ticks, seen))                  # and between them every tree was looked at
        self.assertEqual(ticks[-1][2], 0, ticks)                       # then it is quiet

    def test_r1_a_tracked_folder_deleted_just_now_makes_the_tree_recent(self):
        p = self.add(self.a, "r1")
        os.makedirs(os.path.join(p, "sub", "deep"))
        open(os.path.join(p, "sub", "deep", "x"), "w").write("1\n")
        sh("git", "-C", p, "add", "sub")
        sh("git", "-C", p, "commit", "-qm", "sub", date="2020-01-01T00:00:00")
        old = time.time() - 20 * 86400
        for x in (p, os.path.join(p, "sub"), os.path.join(p, "sub", "deep")):
            os.utime(x, (old, old))
        self.assertGreater(time.time() - wt.newest_change(p), 20 * 86400)         # nothing changed: as old as the commit (2020)
        shutil.rmtree(os.path.join(p, "sub"))                                     # the whole folder goes just now
        self.assertLess(time.time() - wt.newest_change(p), 60)

    def test_r2_a_session_is_judged_by_where_it_ran_not_by_the_folders_name(self):
        base = self.scratch_env()
        c = self.repo("a-auto")                                                   # t/a-auto and t/a/auto encode alike
        os.makedirs(os.path.join(self.a, "auto"))
        d = os.path.join(base, wt.encode_cwd(c), "gone7")
        os.makedirs(os.path.join(d, "scratchpad"))
        open(os.path.join(d, "scratchpad", "f"), "w").write("x")
        for x in (os.path.join(d, "scratchpad", "f"), os.path.join(d, "scratchpad"), d):
            os.utime(x, (time.time() - 3 * 86400,) * 2)
        self.transcript("gone7", os.path.join(self.a, "auto"))                    # it ran in repo a
        conf = dict(wt.tidy_conf(c), scratch=True)
        self.assertEqual(wt.scratch_plan(c, conf, {}), [])                        # a-auto must not plan it
        self.transcript("gone7", c)                                               # had it run in a-auto it is a-auto's
        self.assertEqual([os.path.realpath(r["path"]) for r in wt.scratch_plan(c, conf, {})], [os.path.realpath(d)])

    def test_r3_a_session_outside_every_pane_is_kept_unless_known_idle_and_idle_is_read_again_before_removing(self):
        base = self.scratch_env()
        d = self.mk_scratch(base, self.a, "nopane", ["scratchpad/f"])
        os.remove(os.path.join(wt.HOME, ".claude", "projects", "p", "nopane.jsonl"))      # no conversation file found: unknown
        self.plan(self.a, dry=False, scratch=True)
        self.assertTrue(os.path.isdir(d))
        self.transcript("nopane", self.a, days=0)                                 # used just now
        self.plan(self.a, dry=False, scratch=True)
        self.assertTrue(os.path.isdir(d))
        self.transcript("nopane", self.a, days=3)                                 # known idle: planned
        orig = wt.scratch_plan
        self.addCleanup(setattr, wt, "scratch_plan", orig)

        def used_after_the_plan(*a, **k):
            r = orig(*a, **k)
            self.transcript("nopane", self.a, days=0)
            return r
        wt.scratch_plan = used_after_the_plan
        self.plan(self.a, dry=False, scratch=True)
        self.assertTrue(os.path.isdir(d))                                         # touched between plan and removal: stays
        wt.scratch_plan = orig
        self.transcript("nopane", self.a, days=3)
        self.plan(self.a, dry=False, scratch=True)
        self.assertFalse(os.path.isdir(d))

    def test_r5_a_live_sessions_subfolder_is_judged_by_where_it_ran(self):
        base = self.scratch_env(live=("live5",))
        c = self.repo("a-auto")
        os.makedirs(os.path.join(self.a, "auto"))
        d = os.path.join(base, wt.encode_cwd(c), "live5")
        sub = os.path.join(d, "sub")
        os.makedirs(sub)
        open(os.path.join(sub, "f"), "w").write("x")
        for x in (os.path.join(sub, "f"), sub):
            os.utime(x, (time.time() - 3 * 86400,) * 2)
        self.transcript("live5", os.path.join(self.a, "auto"))                    # a live session of repo a
        conf = dict(wt.tidy_conf(c), scratch=True)
        self.assertEqual(wt.scratch_plan(c, conf, {}), [])
        self.transcript("live5", c)
        self.assertEqual([os.path.realpath(r["path"]) for r in wt.scratch_plan(c, conf, {})], [os.path.realpath(sub)])

    def test_r6_a_folder_written_after_its_conversation_last_changed_is_kept(self):
        base = self.scratch_env()
        d = self.mk_scratch(base, self.a, "bgout", ["scratchpad/f"], days=3)
        self.transcript("bgout", self.a, days=5)                                  # conversation quiet 5 d, folder written 3 d ago: used by something else
        conf = dict(wt.tidy_conf(self.a), scratch=True)
        self.assertEqual(wt.scratch_plan(self.a, conf, {}), [])
        self.transcript("bgout", self.a, days=2)                                  # folder older than the conversation: gone
        self.assertEqual([os.path.realpath(r["path"]) for r in wt.scratch_plan(self.a, conf, {})], [d])
        orig = wt.scratch_plan
        self.addCleanup(setattr, wt, "scratch_plan", orig)

        def written_after_the_plan(*a, **k):
            r = orig(*a, **k)
            open(os.path.join(d, "scratchpad", "late"), "w").write("y")
            return r
        wt.scratch_plan = written_after_the_plan
        self.plan(self.a, dry=False, scratch=True)
        self.assertTrue(os.path.isdir(d))                                         # written between plan and removal: stays

    def test_r7_a_worktree_in_use_is_not_pooled(self):
        wt.ROOT = os.path.join(self.t, "place")
        self.addCleanup(setattr, wt, "ROOT", self.root0)
        open(os.path.join(self.a, ".gitignore"), "w").write("node_modules/\n")
        sh("git", "-C", self.a, "add", ".gitignore")
        sh("git", "-C", self.a, "commit", "-qm", "ignore")
        w = self.lockwt(self.a, "w1")
        self.assertEqual(self.plan(self.a, dry=True)[w]["action"], "pool")
        open(os.path.join(w, "edit.txt"), "w").write("now")                       # worked on just now
        self.assertNotEqual(self.plan(self.a, dry=True)[w]["action"], "pool")

    def test_r4_acting_and_the_scratch_walk_are_boxed_in_a_tick_and_the_rest_waits(self):
        base = self.scratch_env()
        ds = [self.mk_scratch(base, self.a, "g%d" % i, ["scratchpad/f"]) for i in range(3)]
        p = self.add(self.a, "r4")
        self.addCleanup(setattr, wt, "TIDY_PROJECT", wt.TIDY_PROJECT)
        self.addCleanup(wt.AUTO_BOX.__setitem__, 0, False)
        wt.TIDY_PROJECT, wt.AUTO_BOX[0] = -1, True                                # no time at all: one item still goes (progress)
        rows = self.plan(self.a, dry=False)
        self.assertLess(wt.SCRATCH_DONE[0], wt.SCRATCH_TOTAL[0])
        self.assertGreater(wt.ACT_SKIPPED[0], 0)
        self.assertEqual(len([x for x in ds if os.path.isdir(x)]), 3 - 0 if wt.ACT_SKIPPED[0] else 2)
        self.assertTrue(any(r["why"].startswith("out of time") for r in rows.values()))
        wt.AUTO_BOX[0] = False
        self.plan(self.a, dry=False)
        self.assertFalse(any(os.path.isdir(x) for x in ds))                       # without the box all go

    def test_b8d_a_project_run_out_of_time_goes_on_where_it_stopped(self):
        ps = [self.add(self.a, "t%d" % i) for i in range(4)]
        wt.MERGED_DEADLINE[0] = time.time() - 1                                 # no time at all: still one tree is looked at (progress)
        self.addCleanup(wt.MERGED_DEADLINE.__setitem__, 0, 0.0)
        rows = wt.tidy_plan(self.a, wt.tidy_conf(self.a), {})
        self.assertEqual((len(rows), wt.PLAN_DONE[0]), (1, 1))
        wt.PLAN_CURSOR[0] = 1
        self.addCleanup(wt.PLAN_CURSOR.__setitem__, 0, 0)
        nxt = wt.tidy_plan(self.a, wt.tidy_conf(self.a), {})
        self.assertNotEqual(rows[0]["path"], nxt[0]["path"])
        wt.MERGED_DEADLINE[0] = 0.0
        self.assertEqual(len(wt.tidy_plan(self.a, wt.tidy_conf(self.a), {})), 4)   # all looked at

    def test_m1_unknown_busy_means_held(self):
        p = self.add(self.a, "u1", commit=True)
        self.busy = None
        self.assertTrue(wt.inside(p, None))
        self.assertEqual(self.plan(self.a, dry=False)[p]["action"], "keep")

    def test_m2_ignored_files_unlistable_means_keep(self):
        p = self.add(self.a, "i1")
        self.addCleanup(setattr, wt, "nonregenerable", wt.nonregenerable)
        wt.nonregenerable = lambda d: None
        row = self.plan(self.a, dry=False)[p]
        self.assertEqual(row["action"], "keep")
        self.assertTrue(os.path.isdir(p))

    def test_m7_workspace_links_are_not_pooled(self):
        wt.ROOT = os.path.join(self.t, "place")
        self.addCleanup(setattr, wt, "ROOT", self.root0)
        open(os.path.join(self.a, ".gitignore"), "w").write("node_modules/\n")
        sh("git", "-C", self.a, "add", ".gitignore")
        sh("git", "-C", self.a, "commit", "-qm", "ignore")
        w = self.lockwt(self.a, "ws")
        os.makedirs(os.path.join(w, "shell"))
        os.symlink("../../shell", os.path.join(w, "node_modules", "pkg", "shell")) if False else os.makedirs(os.path.join(w, "node_modules", "@x"), exist_ok=True)
        os.symlink("../../shell", os.path.join(w, "node_modules", "@x", "shell"))
        self.assertNotEqual(self.plan(self.a, dry=True)[w]["action"], "pool")
        self.plan(self.a, dry=False)
        self.assertFalse(os.path.islink(os.path.join(w, "node_modules")))

    def test_m8_enabled_that_is_not_a_bool_or_a_broken_file_means_off(self):
        os.makedirs(os.path.join(self.a, ".hivemux"))
        f = os.path.join(self.a, ".hivemux", "team.toml")
        for body in ('[tidy]\nenabled = "false"\n', '[tidy]\nenabled = 0\n', '[tidy\n'):
            open(f, "w").write(body)
            self.assertFalse(wt.tidy_conf(self.a)["enabled"], body)

    def test_m9_locked_and_paused_rebase_trees_stay(self):
        p = self.add(self.a, "lk")
        sh("git", "-C", self.a, "worktree", "lock", p)
        self.assertEqual(self.plan(self.a, dry=False)[p]["action"], "keep")
        sh("git", "-C", self.a, "worktree", "unlock", p)
        os.makedirs(os.path.join(sh("git", "-C", p, "rev-parse", "--absolute-git-dir"), "rebase-merge"))
        row = self.plan(self.a, dry=False)[p]
        self.assertEqual(row["action"], "keep")
        self.assertTrue(os.path.isdir(p))


if __name__ == "__main__":
    unittest.main()

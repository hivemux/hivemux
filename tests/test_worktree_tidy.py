"""tidy (T1/T7): a clean, idle worktree whose HEAD is in the default branch goes by itself; anything else stays with the reason; a dry run is the
same plan with nothing removed; a run for project A never touches project B."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, shutil, subprocess, sys, tempfile, time, unittest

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
        self.saved = {k: getattr(wt, k) for k in ("busy_paths", "registry", "keep_read", "notify_owner", "project_name")}
        self.busy, self.reg, self.keeps, self.fyi = {}, {}, {}, []
        wt.busy_paths = lambda: self.busy
        wt.registry = lambda: self.reg
        wt.keep_read = lambda: self.keeps
        wt.notify_owner = lambda main, row, text: self.fyi.append((main, row["role"], text))
        wt.project_name = lambda main: os.path.basename(main)
        self.addCleanup(lambda: [setattr(wt, k, v) for k, v in self.saved.items()])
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
        self.assertIn("tidy merged", open(os.path.join(self.a, ".hivemux", "cleanup.log")).read())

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
        for dp, _, fs in os.walk(p):
            if ".git" in dp.split(os.sep):
                continue
            for f in fs:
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
        rows = self.plan(self.a, dry=True)
        self.assertEqual(rows[p]["action"], "save")
        self.assertTrue(os.path.isdir(p))
        rows = self.plan(self.a, dry=False)
        self.assertEqual(rows[p]["action"], "saved")
        self.assertFalse(os.path.exists(p))
        self.assertIn("worktree restore a-dirty1", self.fyi[-1][2])
        self.assertEqual([x[0] for x in wt.saved_refs(self.a)], [wt.SAVED + "a-dirty1"])
        wt.ROOT = os.path.join(self.t, "place")
        self.assertEqual(wt.cmd_restore(["a-dirty1", self.a]), 0)
        back = os.path.join(wt.ROOT, wt.project_name(self.a), "a-dirty1")
        self.assertEqual(sh("git", "-C", back, "status", "--porcelain"), want)
        self.assertEqual(open(os.path.join(back, "f")).read(), "changed\n")
        self.assertEqual(open(os.path.join(back, "untracked.txt")).read(), "new\n")
        self.assertFalse(os.path.exists(os.path.join(back, "g-dirty1")))
        self.assertEqual(wt.saved_refs(self.a), [])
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


if __name__ == "__main__":
    unittest.main()

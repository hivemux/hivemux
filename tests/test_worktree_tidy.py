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


def sh(*a, cwd=None):
    r = subprocess.run(a, cwd=cwd, env=ENV, capture_output=True, text=True)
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
            sh("git", "-C", p, "commit", "-qm", "work")
        if old:
            gd = sh("git", "-C", p, "rev-parse", "--absolute-git-dir")
            for f in ("HEAD", "logs/HEAD"):
                os.utime(os.path.join(gd, f), (time.time() - 86400, time.time() - 86400))
        return os.path.realpath(p)

    def plan(self, main, dry=True, **conf):
        c = wt.tidy_conf(main)
        c.update(conf)
        return {os.path.realpath(r["path"]): r for r in wt.tidy_run(main, c, dry)}

    def test_conf_is_off_by_default_and_reads_the_table(self):
        self.assertFalse(wt.tidy_conf(self.a)["enabled"])
        os.makedirs(os.path.join(self.a, ".hivemux"))
        open(os.path.join(self.a, ".hivemux", "team.toml"), "w").write('[tidy]\nenabled = true\nmerged_hours = 2\nidle_days = "x"\n')
        c = wt.tidy_conf(self.a)
        self.assertEqual((c["enabled"], c["merged_hours"], c["idle_days"]), (True, 2, 3))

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


if __name__ == "__main__":
    unittest.main()

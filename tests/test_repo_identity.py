"""A project is its repository (remote id, else `git config hivemux.id`), not its folder: marks follow the id."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, shutil, subprocess, sys, tempfile, unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
import hivemux_repo  # noqa: E402


def git(cwd, *a):
    subprocess.run(["git", "-C", cwd, *a], check=True, capture_output=True,
                   env=dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t"))


class RemoteId(unittest.TestCase):
    def test_every_form_of_one_remote_is_one_id(self):
        want = "github.com__hivemux__hivemux"
        for u in ("git@github.com:hivemux/hivemux.git", "https://github.com/hivemux/hivemux", "ssh://git@GitHub.com:22/hivemux/hivemux.git/",
                  "https://user:pw@github.com:443/hivemux/hivemux.git"):
            self.assertEqual(hivemux_repo.remote_id(u), want, u)

    def test_groups_keep_case_and_odd_characters_become_underscores(self):
        self.assertEqual(hivemux_repo.remote_id("https://gitlab.com/Group/sub/Re po.git"), "gitlab.com__Group_sub__Re_po")

    def test_a_local_path_names_no_identity(self):
        for u in ("/srv/x.git", "file:///x/y", "", "https://host/onlyone"):
            self.assertEqual(hivemux_repo.remote_id(u), "", u)


class Resolve(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        hivemux_repo._cache.clear()

    def repo(self, name, remote=None, hid=None):
        d = os.path.join(self.tmp, name)
        os.makedirs(d)
        git(d, "init", "-q")
        if remote:
            git(d, "remote", "add", "origin", remote)
        if hid:
            git(d, "config", "--local", "hivemux.id", hid)
        return d

    def test_remote_first_then_the_written_id(self):
        a = self.repo("a", remote="git@github.com:o/a.git", hid="here__x__a")
        b = self.repo("b", hid="here__0123abcd__b")
        self.assertEqual(hivemux_repo.repo_id(a)[0], "github.com__o__a")
        self.assertEqual(hivemux_repo.repo_id(b)[0], "here__0123abcd__b")

    def test_no_git_or_no_identity_is_empty(self):
        d = os.path.join(self.tmp, "plain")
        os.makedirs(d)
        self.assertEqual(hivemux_repo.repo_id(d), ("", ""))
        self.assertEqual(hivemux_repo.repo_id(self.repo("bare")), ("", ""))

    def test_a_renamed_folder_keeps_the_id(self):
        a = self.repo("a", remote="https://github.com/o/a")
        before = hivemux_repo.repo_id(a)[0]
        moved = os.path.join(self.tmp, "moved")
        os.rename(a, moved)
        self.assertEqual(hivemux_repo.repo_id(moved)[0], before)

    def test_a_worktree_is_the_same_project_a_copy_is_not(self):
        a = self.repo("a", remote="https://github.com/o/a")
        git(a, "commit", "-q", "--allow-empty", "-m", "x")
        wt = os.path.join(self.tmp, "wt")
        git(a, "worktree", "add", "-q", wt)
        copy = os.path.join(self.tmp, "copy")
        shutil.copytree(a, copy)
        # worktree beside its repository: both get the id
        self.assertEqual(set(hivemux_repo.unique_ids([a, wt])), {a, wt})
        # a copy of the repository (same remote, another git dir): nobody gets it
        self.assertEqual(hivemux_repo.unique_ids([a, copy]), {})
        self.assertEqual(hivemux_repo.unique_ids([a])[a], "github.com__o__a")


class MarksByIdInTheOffice(unittest.TestCase):
    def setUp(self):
        loader = importlib.machinery.SourceFileLoader("hivemux_office_marks", os.path.join(BIN, "hivemux-office"))
        self.office = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(self.office)
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        hivemux_repo._cache.clear()

    def test_id_marks_find_the_renamed_folder_and_folder_marks_still_work(self):
        a = os.path.join(self.tmp, "renamed")
        os.makedirs(a)
        git(a, "init", "-q")
        git(a, "remote", "add", "origin", "git@github.com:O/a.git")
        plain = os.path.join(self.tmp, "plain")
        os.makedirs(plain)
        ex = self.office.Extensions.__new__(self.office.Extensions)
        import threading
        ex.lock = threading.Lock()
        ex.got = {"autopilot": {"marks": [
            {"folder": "/old/place/a", "label": "Autopilot", "id": "GitHub.com__O__a"},
            {"folder": plain, "label": "Swarm", "id": ""}]}}
        got = ex.marks_for([a, plain])
        self.assertEqual(got[a], ["Autopilot"])
        self.assertEqual(got[plain], ["Swarm"])

    def test_one_repo_marked_twice_shows_once(self):
        # Autopilot marked the main folder and a worktree of the same repo: the picker showed "Autopilot Autopilot" and squeezed the name out
        a = os.path.join(self.tmp, "repo")
        os.makedirs(a)
        git(a, "init", "-q")
        git(a, "remote", "add", "origin", "git@github.com:O/a.git")
        ex = self.office.Extensions.__new__(self.office.Extensions)
        import threading
        ex.lock = threading.Lock()
        ex.got = {"autopilot": {"marks": [
            {"folder": a, "label": "Autopilot", "id": "GitHub.com__O__a"},
            {"folder": "/wt/a-fix", "label": "Autopilot", "id": "GitHub.com__O__a"},
            {"folder": a, "label": "Autopilot", "id": ""}]}}
        self.assertEqual(ex.marks_for([a])[a], ["Autopilot"])


if __name__ == "__main__":
    unittest.main()

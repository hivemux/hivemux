import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, subprocess, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
loader = importlib.machinery.SourceFileLoader("npui", os.path.join(ROOT, "bin", "hivemux-new-project-ui"))
spec = importlib.util.spec_from_loader("npui", loader)
npui = importlib.util.module_from_spec(spec)
loader.exec_module(npui)


class CloneTest(unittest.TestCase):
    def test_repo_name(self):
        for url, want in [("https://github.com/o/app.git", "app"), ("git@github.com:o/app.git", "app"),
                          ("https://x/o/app/", "app"), ("", ""), ("a b", "")]:
            self.assertEqual(npui.repo_name(url), want, url)

    def test_clone_goes_under_the_folder_and_refuses_existing(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "app.git")
            subprocess.run(["git", "init", "-q", src], check=True)
            subprocess.run(["git", "-C", src, "-c", "user.name=a", "-c", "user.email=a@b", "commit", "-q", "--allow-empty", "-m", "x"], check=True)
            dest_parent = os.path.join(d, "projects")
            os.mkdir(dest_parent)
            dest, why = npui.clone(src, dest_parent)
            self.assertEqual((dest, why), (os.path.join(dest_parent, "app"), ""))
            self.assertTrue(os.path.isdir(os.path.join(dest, ".git")))
            self.assertEqual(npui.clone(src, dest_parent)[0], "")      # the folder is there now
            dest, why = npui.clone(os.path.join(d, "missing.git"), dest_parent)
            self.assertEqual(dest, "")
            self.assertTrue(why)
            self.assertFalse(os.path.exists(os.path.join(dest_parent, "missing")))


if __name__ == "__main__":
    unittest.main()

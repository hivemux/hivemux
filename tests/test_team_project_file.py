import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import shutil
import base64, importlib.machinery, importlib.util, os, sys, tempfile, unittest
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmteam_f", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_f", l)); l.exec_module(T)


class ProjectFile(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.folder = os.path.join(self.d, "proj")
        os.makedirs(os.path.join(self.folder, "docs"))
        open(os.path.join(self.folder, "docs", "a.html"), "w").write("<p>hi</p>")
        open(os.path.join(self.folder, "docs", "run.sh"), "w").write("x")
        open(os.path.join(self.d, "secret.txt"), "w").write("s")
        os.symlink(os.path.join(self.d, "secret.txt"), os.path.join(self.folder, "docs", "link.txt"))
        self.saved = T.project
        T.project = lambda s: ("p", self.folder)

    def tearDown(self):
        T.project = self.saved

    def test_reads_a_file_by_relative_or_absolute_path(self):
        for p in ("docs/a.html", os.path.join(self.folder, "docs", "a.html")):
            r = T.project_file("p", p)
            self.assertEqual((r["name"], r["ctype"]), ("a.html", "text/html"))
            self.assertEqual(base64.b64decode(r["b64"]), b"<p>hi</p>")

    def test_outside_the_project_a_symlink_out_and_other_kinds_are_refused(self):
        for p in ("../secret.txt", os.path.join(self.d, "secret.txt"), "docs/link.txt", "docs/run.sh", "docs/none.html", "/etc/hosts"):
            with self.assertRaises(SystemExit, msg=p):
                T.project_file("p", p)


if __name__ == "__main__":
    unittest.main()

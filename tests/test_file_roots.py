"""A link in a question may point outside the project folder only into a folder the team lists as [files] roots (read-only):
refused at ask time and at read time otherwise, and the page shows the server's reason."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import contextlib, time, importlib.machinery, importlib.util, io, os, shutil, sys, tempfile, unittest
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(R, "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmteam_roots", os.path.join(BIN, "hivemux-team"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmteam_roots", l)); l.exec_module(T)


class FileRoots(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.folder = os.path.join(self.d, "proj")
        self.other = os.path.join(self.d, "other")
        for p in (os.path.join(self.folder, ".hivemux"), os.path.join(self.other, "docs"), os.path.join(self.d, "private")):
            os.makedirs(p)
        for p in (os.path.join(self.folder, "a.md"), os.path.join(self.other, "docs", "plan.md"), os.path.join(self.d, "private", "s.md")):
            open(p, "w").write("x")
        os.symlink(os.path.join(self.d, "private", "s.md"), os.path.join(self.other, "docs", "esc.md"))
        self.roots = []
        saved = {n: getattr(T, n) for n in ("project", "load", "tmux", "lang", "send_msg")}
        self.addCleanup(lambda: [setattr(T, n, v) for n, v in saved.items()])
        self.sent = []
        T.project = lambda s: ("p", self.folder)
        T.load = lambda d, **k: {"role": [{"id": "plan", "name": "기획"}], "files": {"roots": self.roots}}
        T.tmux = lambda *a: ""
        T.lang = lambda: "en"
        T.send_msg = lambda s, to, text, frm="", kind="action": self.sent.append((to, text)) or (1, True)

    def ask(self, link):
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            try:
                T.ask_cmd(None, ["Which plan?", "--role", "plan", "--link", link])
            except SystemExit as e:
                return e.code, err.getvalue()
        return 0, ""

    def cards(self):
        return len(T.open_questions(self.folder))

    def test_inside_the_project_is_read_and_asked(self):
        self.assertEqual(T.project_file("p", "a.md")["name"], "a.md")
        self.assertEqual(self.ask("note|a.md")[0], 0)
        self.assertEqual(self.cards(), 1)

    def test_outside_is_refused_at_ask_with_the_rule_and_the_knob_and_no_card(self):
        code, err = self.ask("plan|" + os.path.join(self.other, "docs", "plan.md"))
        self.assertEqual(code, 1)
        self.assertIn("outside the project folder", err)
        self.assertIn("[files] roots", err)
        self.assertEqual(self.cards(), 0)

    def test_outside_is_refused_at_read(self):
        with contextlib.redirect_stderr(io.StringIO()) as e, self.assertRaises(SystemExit):
            T.project_file("p", os.path.join(self.other, "docs", "plan.md"))
        self.assertIn("[files] roots", e.getvalue())

    def test_a_listed_root_is_ok_at_ask_and_at_read(self):
        self.roots = [self.other]
        p = os.path.join(self.other, "docs", "plan.md")
        self.assertEqual(T.project_file("p", p)["name"], "plan.md")
        self.assertEqual(self.ask("plan|" + p)[0], 0)
        self.assertEqual(self.cards(), 1)

    def test_dotdot_and_symlink_escape_out_of_a_root_are_refused(self):
        self.roots = [os.path.join(self.other, "docs")]
        for p in (os.path.join(self.other, "docs", "..", "..", "private", "s.md"), os.path.join(self.other, "docs", "esc.md")):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit, msg=p):
                T.project_file("p", p)
            self.assertEqual(self.ask("x|" + p)[0], 1)

    def test_a_root_that_is_not_absolute_or_a_prefix_of_a_sibling_opens_nothing(self):
        self.roots = ["other", self.other[:-2]]          # relative; "…/ot" is a text prefix of "…/other"
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            T.project_file("p", os.path.join(self.other, "docs", "plan.md"))

    def test_addresses_are_not_checked_as_paths(self):
        self.assertEqual(self.ask("site|https://example.com/x")[0], 0)

    def test_the_page_shows_the_servers_reason_for_every_preview_kind_and_the_seam_has_no_file_read(self):
        h = open(os.path.join(R, "share", "office", "team.html"), encoding="utf-8").read()
        self.assertIn("r.text().then(x => Promise.reject(x))", h)
        self.assertIn("const own = $('#qprevfr')", h)                  # the app shell too
        self.assertIn("if (!own.isConnected) return;", h)
        self.assertIn("gone = () => !el.isConnected", h)      # a slower earlier preview never writes into the next one
        self.assertIn(".catch(() => bad(''))", h)             # a network error shows text, not an empty box
        self.assertIn("if (isFrame || isImg)", h)
        seam = open(os.path.join(BIN, "hivemux_remote_seam.py"), encoding="utf-8").read()
        self.assertNotIn("project_file", seam)
        self.assertNotIn("roots", seam)


class TeamCallParallel(unittest.TestCase):
    def test_parallel_calls_each_keep_their_own_die_text(self):
        import threading
        lo = importlib.machinery.SourceFileLoader("hmoffice_tc", os.path.join(BIN, "hivemux-office"))
        O = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmoffice_tc", lo)); lo.exec_module(O)
        def fn(i):
            time.sleep(0.02)          # all threads are inside before any prints
            print("reason %d" % i, file=sys.stderr)
            sys.exit(1)
        got = {}
        def run(i):
            got[i] = O.team_call(fn, i)
        ts = [threading.Thread(target=run, args=(i,)) for i in range(30)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(got, {i: (False, "reason %d" % i) for i in range(30)})

    def test_nested_team_call_keeps_the_outer_output(self):
        lo = importlib.machinery.SourceFileLoader("hmoffice_tn", os.path.join(BIN, "hivemux-office"))
        O = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmoffice_tn", lo)); lo.exec_module(O)
        def inner():
            print("inner")
        def outer():
            print("before")
            O.team_call(inner)
            print("after")
        self.assertEqual(O.team_call(outer), (True, "before\nafter"))


if __name__ == "__main__":
    unittest.main()

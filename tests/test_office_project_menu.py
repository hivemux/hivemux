"""Right-click on a project in the office: the items extensions give (the sidebar menu's), asked when it opens; only what
was offered can be run."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, os, shutil, sys, tempfile, time, unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_office_menu", os.path.join(BIN, "hivemux-office"))
office = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(office)


class ProjectMenu(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        office.MENUS.clear()
        self.items = [("Install bot", "-", "touch ran-%s" % os.getpid()), None, ("Swarm", "on", "window:echo hi"),
                      ("Docs", "-", "url:echo http://127.0.0.1:4100/x"), ("Evil", "-", "url:echo file:///etc/passwd")]
        self.patches = [mock.patch.object(office.teams, "folders", lambda: {"proj": self.tmp}),
                        mock.patch.object(office.hivemux_ext, "menu_items", lambda d, wait=0, lang="": self.items if d == self.tmp else [])]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    def test_menu_lists_label_and_state_without_separators(self):
        self.assertEqual(office.project_menu("proj"), {"items": [{"label": "Install bot", "state": "-"}, {"label": "Swarm", "state": "on"},
                                                                  {"label": "Docs", "state": "-"}, {"label": "Evil", "state": "-"}]})

    def test_unknown_project_or_no_items_is_empty(self):
        self.assertEqual(office.project_menu("nope"), {"items": []})
        self.items = []
        self.assertEqual(office.project_menu("proj"), {"items": []})

    def test_a_shell_item_runs_in_the_project_folder(self):
        office.project_menu("proj")
        self.assertEqual(office.project_menu_run("proj", 0), {"ok": True})
        for _ in range(50):
            if os.path.exists(os.path.join(self.tmp, "ran-%s" % os.getpid())):
                break
            time.sleep(0.1)
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "ran-%s" % os.getpid())))

    def test_window_item_opens_a_tmux_window_of_the_project(self):
        office.project_menu("proj")
        seen = []
        with mock.patch.object(office, "tmux", lambda *a: seen.append(a) or ""):
            self.assertEqual(office.project_menu_run("proj", 1), {"ok": True})
        self.assertEqual(seen[0][:5], ("new-window", "-t", "=proj:", "-c", self.tmp))
        self.assertEqual(seen[0][5], "echo hi")

    def test_url_item_hands_back_a_local_or_https_address_only(self):
        office.project_menu("proj")
        self.assertEqual(office.project_menu_run("proj", 2), {"ok": True, "url": "http://127.0.0.1:4100/x"})
        self.assertEqual(office.project_menu_run("proj", 3), {"ok": False})

    def test_only_what_was_offered_and_not_stale_can_run(self):
        self.assertEqual(office.project_menu_run("proj", 0), {"ok": False})       # never offered
        office.project_menu("proj")
        for bad in (-1, 9, "0", None, True):
            self.assertEqual(office.project_menu_run("proj", bad), {"ok": False})
        office.MENUS["proj"] = (time.time() - 3600, self.tmp, ["true"])
        self.assertEqual(office.project_menu_run("proj", 0), {"ok": False})


if __name__ == "__main__":
    unittest.main()

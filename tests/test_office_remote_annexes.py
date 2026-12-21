import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import sys
import unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_office_annex", os.path.join(BIN, "hivemux-office"))
office = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(office)


class RemoteAnnexesTest(unittest.TestCase):
    """The extensions installed on the Mac the office is connected to show in the office too (Autopilot, Swarm beside the building)"""

    def remotes(self, ext):
        r = office.Remotes()
        r.ext = ext
        return r

    def test_other_macs_annexes_join_this_ones_and_their_panes_carry_the_mac(self):
        local = {"annexes": [{"id": "own", "name": "Own"}], "away": []}
        r = self.remotes({"studio": {"annexes": [{"id": "ap", "name": "Autopilot"}],
                                     "away": [{"pane": "%3", "annex": "ap", "what": "x", "since": 9}, {"pane": "%4", "annex": "gone"}]}})
        got = office.merged_ext(local, r)
        self.assertEqual([a["id"] for a in got["annexes"]], ["own", "studio:ap"])
        self.assertEqual(got["annexes"][1]["name"], "Autopilot (studio)")
        self.assertEqual(office.short_host("esteban@eungons-mac-studio.tail51657b.ts.net"), "eungons-mac-studio")
        self.assertEqual(got["away"], [{"pane": "%3", "annex": "studio:ap", "what": "x", "since": 9, "ssh": "studio"}])

    def test_asking_is_on_only_while_a_page_wants_it(self):
        r = self.remotes({})
        with mock.patch.object(office, "remote_run") as run:
            r.poll_ext("studio", "/sock")
            run.assert_not_called()
            r.want_ext()
            run.return_value = mock.Mock(returncode=0, stdout='{"annexes": [], "away": []}')
            r.poll_ext("studio", "/sock")
            run.assert_called_once()
        self.assertEqual(r.annexes(), {"studio": {"annexes": [], "away": []}})

    def test_other_macs_pages_get_their_own_menu_entries(self):
        r = self.remotes({"studio": {"annexes": [], "away": [], "pages": [{"name": "autopilot", "label": "Autopilot"}, {"bad": 1}]}})
        self.assertEqual(r.pages(), [{"name": "autopilot", "label": "Autopilot (studio)", "mac": "studio"}])

    def test_a_page_is_fetched_from_that_mac_and_its_html_kept_for_the_frame(self):
        r = self.remotes({})
        with mock.patch.object(office, "connections", return_value=[("studio", "/sock")]), mock.patch.object(office, "remote_run") as run:
            run.return_value = mock.Mock(returncode=0, stdout='{"ok": true, "label": "A", "data": {"x": 1}, "html": "PGI+"}')
            got = r.page("studio", "autopilot")
            self.assertEqual(got["data"], {"x": 1})
            self.assertEqual(run.call_args[0][2], ["--ext-page", "autopilot"])
            self.assertEqual(r.html[("studio", "autopilot")], "PGI+")
            run.return_value = mock.Mock(returncode=0, stdout='{"ok": true}')
            self.assertEqual(r.act("studio", "autopilot", {"a": 1}), {"ok": True})
            self.assertEqual(run.call_args[0][2][:2], ["--ext-act", "autopilot"])
        with mock.patch.object(office, "connections", return_value=[]):
            self.assertIsNone(r.page("gone", "autopilot"))
            self.assertEqual(r.act("gone", "autopilot", {}), {"ok": False})

    def test_the_ssh_commands_find_extensions_installed_in_local_bin(self):
        with mock.patch.dict(os.environ, {"PATH": "/usr/bin:/bin"}):
            office.ext_path()
            path = os.environ["PATH"].split(":")
        self.assertEqual(path[:2], ["/usr/bin", "/bin"])
        self.assertIn(os.path.expanduser("~/.local/bin"), path)


if __name__ == "__main__":
    unittest.main()

"""The HQ switch for which projects show on the phone: runs the Remote add-on's `project on|off|list <name>` and keeps no copy"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, json, os, stat, sys, tempfile, unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
lo = importlib.machinery.SourceFileLoader("hmoffice_ph", os.path.join(BIN, "hivemux-office"))
O = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmoffice_ph", lo)); lo.exec_module(O)
import hivemux_phone

STUB = """#!/bin/bash
# stub add-on: records argv, keeps the list in $STUB_DIR/enabled
echo "$*" >> "$STUB_DIR/argv"
[ "$1" = project ] || exit 2
case "$2" in
  list) cat "$STUB_DIR/enabled" 2>/dev/null; exit 0 ;;
  on) grep -qx "$3" "$STUB_DIR/enabled" 2>/dev/null || echo "$3" >> "$STUB_DIR/enabled" ;;
  off) grep -vx "$3" "$STUB_DIR/enabled" > "$STUB_DIR/e2" 2>/dev/null; mv "$STUB_DIR/e2" "$STUB_DIR/enabled" ;;
esac
"""


class Phone(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.bin = os.path.join(self.d, "bin"); os.makedirs(self.bin)
        self.stub = os.path.join(self.bin, "hivemux-remote-team")
        open(self.stub, "w").write(STUB); os.chmod(self.stub, 0o755)
        env = {"PATH": self.bin + os.pathsep + os.environ["PATH"], "STUB_DIR": self.d}
        p = mock.patch.dict(os.environ, env); p.start(); self.addCleanup(p.stop)
        f = mock.patch.object(O.teams, "folders", return_value={"acme": "/x/acme", "dev2": "/x/dev2"}); f.start(); self.addCleanup(f.stop)

    def argv(self):
        p = os.path.join(self.d, "argv")
        return open(p).read().splitlines() if os.path.exists(p) else []

    def test_on_runs_the_command_once_with_the_exact_name_and_list_shows_it(self):
        r = O._team_post("phone", {"project": "acme", "value": "on"})
        self.assertEqual((r["ok"], r["on"]), (True, True))
        self.assertEqual([a for a in self.argv() if a.startswith("project on")], ["project on acme"])
        self.assertEqual(hivemux_phone.state("acme"), {"ok": True, "on": True})

    def test_off_and_two_teams_stay_apart(self):
        O._team_post("phone", {"project": "acme", "value": "on"})
        O._team_post("phone", {"project": "dev2", "value": "on"})
        r = O._team_post("phone", {"project": "acme", "value": "off"})
        self.assertEqual(r["on"], False)
        self.assertEqual(hivemux_phone.state("dev2")["on"], True)
        self.assertEqual(hivemux_phone.state("acme")["on"], False)

    def test_without_the_add_on_nothing_is_offered(self):
        os.remove(self.stub)
        with mock.patch.dict(os.environ, {"PATH": "/usr/bin:/bin", "HIVEMUX_NO_LOCAL_BIN": "1"}):
            self.assertEqual(hivemux_phone.state("acme"), {"ok": False, "none": True})
            self.assertFalse(O._team_post("phone", {"project": "acme", "value": "on"})["ok"])

    def test_unknown_project_or_value_runs_nothing(self):
        self.assertFalse(O._team_post("phone", {"project": "nope", "value": "on"})["ok"])
        self.assertFalse(O._team_post("phone", {"project": "acme", "value": "maybe"})["ok"])
        self.assertFalse(O._team_post("phone", {"project": "", "value": "on"})["ok"])
        self.assertEqual([a for a in self.argv() if a != "project list"], [])

    def test_a_failing_command_shows_its_message(self):
        open(self.stub, "w").write(STUB.replace("  on)", "  on) echo 'disk full' >&2; exit 1 ;;\n  xon)"))
        r = O._team_post("phone", {"project": "acme", "value": "on"})
        self.assertEqual((r["ok"], r["say"]), (False, "disk full"))

    def test_the_phone_cannot_reach_it(self):
        r = O.remote_api(["post", "phone", json.dumps({"project": "acme", "value": "on", "via": "remote", "dev": "ph"})], ["acme"])
        self.assertFalse(r["ok"])
        self.assertEqual([a for a in self.argv() if a.startswith("project on")], [])


class PageRowNoRedraw(unittest.TestCase):
    """The Keeper card arrives late (the add-on is asked): it fills its own slot, the Setup page is not drawn twice"""
    def page(self):
        return open(os.path.join(BIN, "..", "share", "office", "team.html"), encoding="utf-8").read()

    def test_load_patches_the_slot_and_never_redraws_the_page(self):
        s = self.page()
        body = s[s.index("async function keeperLoad()"):s.index("function keeperInner()")]
        self.assertNotIn("load()", body)
        self.assertNotIn("S.sig", body)
        self.assertIn("keeperslot", body)

    def test_the_slot_takes_no_room_when_empty(self):
        self.assertIn(".keeperslot { display: contents; }", self.page())


if __name__ == "__main__":
    unittest.main()

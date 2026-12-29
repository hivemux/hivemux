# coding: utf-8
"""HQ Keeper settings: the page's actions run only the add-on's `--json` commands (hq-keeper-seam-proposal §3); a stub add-on records argv"""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery, importlib.util, json, os, sys, tempfile, unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
lo = importlib.machinery.SourceFileLoader("hmoffice_kp", os.path.join(BIN, "hivemux-office"))
O = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmoffice_kp", lo)); lo.exec_module(O)
import hivemux_keeper as K

STUB = r"""#!/bin/bash
echo "$*" >> "$STUB_DIR/argv"
[ -f "$STUB_DIR/exit" ] && { echo '{"ok":false,"code":"connector-not-running","msg":"down"}'; exit "$(cat "$STUB_DIR/exit")"; }
case "$1 $2" in
  "project list") echo acme; exit 0 ;;
  "status "*|"status") echo '{"ok":true,"on":true,"running":true,"relay":"up","paired":1,"plan":{"kind":"trial","daysLeft":9}}' ;;
  "devices "*|"devices") echo '{"ok":true,"devices":[{"id":"d1","label":"Phone","paired":"Dec 1"}]}' ;;
  "pair start") echo '{"ok":true,"pairId":"p1","link":"https://x/p1","qr":{"n":2,"rows":["01","10"]}}' ;;
  "pair poll") echo '{"ok":true,"state":"claimed","sas":"123456"}' ;;
  "pair approve") echo '{"ok":true,"devId":"d2"}' ;;
  "fail "*) exit 1 ;;
  *) echo '{"ok":true}' ;;
esac
"""


class Keeper(unittest.TestCase):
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
        return [a for a in (open(p).read().splitlines() if os.path.exists(p) else []) if a not in ("project list",)]

    def post(self, action, **req):
        return O.team_post(action, req)

    def test_without_the_add_on_nothing_runs(self):
        os.remove(self.stub)
        with mock.patch.dict(os.environ, {"PATH": "/usr/bin:/bin"}):
            self.assertEqual(K.state({"acme": "x"}), {"ok": True, "installed": False})
            r = self.post("keeper/on")
        self.assertEqual((r["ok"], r.get("none")), (False, True))
        self.assertEqual(self.argv(), [])

    def test_state_reads_status_devices_and_the_project_list(self):
        s = K.state({"acme": "/x/acme", "dev2": "/x/dev2"})
        self.assertEqual((s["installed"], s["on"], s["running"], s["paired"]), (True, True, True, 1))
        self.assertEqual(s["plan"], {"kind": "trial", "daysLeft": 9})
        self.assertEqual(s["devices"], [{"id": "d1", "label": "Phone", "paired": "Dec 1"}])
        self.assertEqual(s["projects"], [{"name": "acme", "on": True}, {"name": "dev2", "on": False}])

    def test_on_and_off_run_once_each(self):
        self.assertTrue(self.post("keeper/on")["ok"])
        self.assertEqual(self.argv(), ["on --json"])
        self.assertTrue(self.post("keeper/off")["ok"])
        self.assertEqual(self.argv(), ["on --json", "off --json"])

    def test_pair_steps_share_one_id_and_approve_sends_the_digits(self):
        r = self.post("keeper/pair-start")
        self.assertEqual((r["ok"], r["pairId"], r["qr"]), (True, "p1", ["01", "10"]))
        p = self.post("keeper/pair-poll", pairId="p1")
        self.assertEqual((p["state"], p["sas"]), ("sas", "123456"))
        self.assertTrue(self.post("keeper/pair-approve", pairId="p1", sas="123456")["ok"])
        self.assertEqual(self.argv(), ["pair start --json", "pair poll --json -- p1", "pair approve --sas 123456 --json -- p1"])

    def test_approve_without_digits_runs_nothing(self):
        self.assertFalse(self.post("keeper/pair-approve", pairId="p1")["ok"])
        self.assertFalse(self.post("keeper/pair-approve", pairId="p1", sas="-1 --x")["ok"])
        self.assertEqual(self.argv(), [])

    def test_revoke_runs_once_with_the_listed_id(self):
        self.assertTrue(self.post("keeper/revoke", device="d1")["ok"])
        self.assertEqual(self.argv(), ["revoke --json -- d1"])

    def test_ids_go_after_a_bare_dashdash_so_a_leading_dash_or_underscore_is_safe(self):
        # ~1/32 of random ids start with - or _ (review F3): they must be revocable and a pairing must poll
        for i in ("-abc", "--all", "_d9", "--json"):
            self.assertTrue(self.post("keeper/revoke", device=i)["ok"], i)
        self.assertTrue(self.post("keeper/pair-poll", pairId="-p1")["ok"])
        self.assertTrue(self.post("keeper/pair-cancel", pairId="_p2")["ok"])
        self.assertEqual(self.argv(), ["revoke --json -- -abc", "revoke --json -- --all", "revoke --json -- _d9", "revoke --json -- --json",
                                       "pair poll --json -- -p1", "pair cancel --json -- _p2"])

    def test_ids_with_spaces_or_odd_characters_and_a_bad_invite_run_nothing(self):
        for a, kw in (("keeper/revoke", {"device": "a b"}), ("keeper/revoke", {"device": ""}), ("keeper/pair-poll", {"pairId": "p;1"}),
                      ("keeper/pair-cancel", {"pairId": "p 1"}), ("keeper/pair-start", {"invite": "--evil"}), ("keeper/nope", {})):
            self.assertFalse(self.post(a, **kw)["ok"], a)
        self.assertEqual(self.argv(), [])

    def test_every_core_refusal_has_a_code_the_page_translates(self):
        page = open(os.path.join(BIN, "..", "share", "office", "team.html"), encoding="utf-8").read()
        os.remove(self.stub)
        with mock.patch.dict(os.environ, {"PATH": "/usr/bin:/bin"}):
            # every call stays inside the narrow PATH: outside it the developer's real add-on would answer (and reach the live relay)
            said = [self.post("keeper/on"), self.post("keeper/nope"), self.post("keeper/revoke", device="a b"),
                    self.post("keeper/pair-poll", pairId="-x"), self.post("keeper/pair-approve", pairId="p1")]
        for r in said:
            self.assertFalse(r["ok"])
            self.assertTrue(r["code"] and "'%s'" % r["code"] in page, r)

    def test_the_page_never_shows_the_add_ons_raw_english_and_has_a_pairing_start_step(self):
        page = open(os.path.join(BIN, "..", "share", "office", "team.html"), encoding="utf-8").read()
        self.assertIn("/[가-힣]/.test(r.say", page)
        self.assertNotIn("esc(k.say", page)
        self.assertIn("p.step === 0) body", page)                       # starting: not the "done" step
        self.assertIn("pair-cancel', { pairId: r.pairId }", page)       # Esc while starting still cancels once the add-on answers
        css = open(os.path.join(BIN, "..", "share", "office", "design.css"), encoding="utf-8").read()
        self.assertIn(":not(.tab):not(.ksw) { min-height: 44px; }", css)

    def test_exit_69_is_connector_not_running(self):
        open(os.path.join(self.d, "exit"), "w").write("69")
        r = self.post("keeper/on")
        self.assertEqual((r["ok"], r["code"]), (False, "connector-not-running"))

    def test_the_phone_and_a_remote_id_cannot_change_keeper(self):
        r = O.remote_api(["post", "keeper/on", json.dumps({"project": "acme", "via": "remote"})], ["acme"])
        self.assertFalse(r["ok"])
        for extra in ({"via": "remote"}, {"rid": "r1"}, {"dev": "ph"}, {"ssh": "h"}):
            self.assertFalse(self.post("keeper/off", **extra)["ok"], extra)
        self.assertEqual(self.argv(), [])


if __name__ == "__main__":
    unittest.main()

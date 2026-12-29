"""A sent answer the role still holds is not marked Handled: a poll between the server's file write and its inbox put sees no hold, so the
POST's own held answer counts for a while. The Delivered card has its own inner padding."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json, os, re, shutil, subprocess, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(ROOT, "share", "office", "team.html")
CSS = os.path.join(ROOT, "share", "office", "design.css")


@unittest.skipUnless(shutil.which("node"), "node is needed to run the page's code")
class Settle(unittest.TestCase):
    def settle(self, send, role_hold):
        with open(HTML, encoding="utf-8") as f:
            src = f.read()
        fn = src[src.index("function sendSettle(t) {"):src.index("// a handled question goes quietly")]
        js = ("const qKey = q => q.id, PK = () => 'p', sendsSave = () => {}; const qRole = (t, q) => ({ hold: process.argv[2] });\n"
              "const S = { sends: { a: JSON.parse(process.argv[1]) } }; S.sends.a.at = Date.now() - (S.sends.a.age || 0);\n" + fn +
              "\nsendSettle({ questions: [] }); console.log(S.sends.a.st)")
        r = subprocess.run(["node", "-e", js, json.dumps(send), role_hold], capture_output=True, text=True, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_post_held_keeps_it_delivered_when_the_poll_saw_no_hold(self):
        self.assertEqual(self.settle({"st": "sent", "pk": "p", "q": {"id": "a"}, "hold": "busy"}, ""), "sent")

    def test_old_post_hold_does_not_keep_it_forever(self):
        self.assertEqual(self.settle({"st": "sent", "pk": "p", "q": {"id": "a"}, "hold": "busy", "age": 20000}, ""), "done")

    def test_no_hold_anywhere_is_handled(self):
        self.assertEqual(self.settle({"st": "sent", "pk": "p", "q": {"id": "a"}, "hold": ""}, ""), "done")

    def test_role_still_holding_keeps_it(self):
        self.assertEqual(self.settle({"st": "sent", "pk": "p", "q": {"id": "a"}, "hold": ""}, "busy"), "sent")


class Pad(unittest.TestCase):
    def test_delivered_card_has_inner_padding(self):
        with open(CSS, encoding="utf-8") as f:
            css = f.read()
        row = re.search(r"\.tsent \.srow \{[^}]*\}", css).group(0)
        lbl = re.search(r"\.tsent \.lbl \{[^}]*\}", css).group(0)
        self.assertIn("padding: 12px 16px", row)
        self.assertIn("padding: 14px 16px 10px", lbl)


if __name__ == "__main__":
    unittest.main()

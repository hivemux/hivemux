import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json, os, re, shutil, subprocess, tempfile, unittest

PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "share", "office", "team.html")
with open(PAGE, encoding="utf-8") as _f:
    SRC = _f.read()
NET = SRC[SRC.index("/*hmNet-begin*/"):SRC.index("/*hmNet-end*/")]

DRIVER = r"""
const vm = require('vm'), fs = require('fs');
const sent = [], listeners = {}, parentWin = { postMessage: m => sent.push(m) };
const classes = new Set();
const sb = { URLSearchParams, setTimeout, clearTimeout, setInterval: () => 0, Event: class { constructor(t) { this.type = t; } },
  location: { search: '?shell=1' }, parent: parentWin,
  document: { body: { classList: { add: c => classes.add(c), toggle: (c, on) => on ? classes.add(c) : classes.delete(c) } }, addEventListener() {} },
  addEventListener: (t, f) => { (listeners[t] = listeners[t] || []).push(f); }, dispatchEvent() {},
  localStorage: { getItem() { throw new Error('opaque'); }, setItem() { throw new Error('opaque'); } },
  sessionStorage: { getItem() { throw new Error('opaque'); }, setItem() { throw new Error('opaque'); } },
  fetch: () => { throw new Error('page fetched in shell mode'); }, navigator: {}, console };
sb.window = sb; sb.window.name = '';
vm.createContext(sb);
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8') + '\n;this.hmNet = hmNet; this.hmLocal = hmLocal; this.hmAllowed = hmAllowed; this.caps = () => HM_CAPS;', sb);
const deliver = (src, m) => (listeners.message || []).forEach(f => f({ source: src, data: m }));
(async () => {
  const out = {};
  out.capsReq = sent.shift();                                        // asked once at load
  const p = sb.hmNet('GET', '/team/state?project=p');
  out.req = sent.shift();
  deliver({ other: 1 }, { t: 'hm-res', id: out.req.id, ok: true, status: 200, json: { evil: 1 } });      // another window: ignored
  let settled = false; p.then(() => { settled = true; });
  await new Promise(r => setTimeout(r, 20));
  out.ignored = !settled;
  deliver(parentWin, { t: 'hm-res', id: out.req.id, ok: true, status: 200, json: { ok: true, n: 3 } });
  out.res = await (await p).json();
  deliver({ other: 1 }, { t: 'hm-init', lang: 'en', touch: true });
  out.initFromOther = classes.has('hm-touch');
  deliver(parentWin, { t: 'hm-init', lang: 'en', touch: true });
  out.initFromParent = classes.has('hm-touch');
  sb.hmLocal.set('k', 'v');
  out.mem = sb.hmLocal.get('k');                                     // storage that throws falls back to memory
  deliver(parentWin, { t: 'hm-res', id: out.capsReq.id, ok: true, status: 200, json: { actions: ['question/answer'] } });
  await new Promise(r => setTimeout(r, 20));
  out.caps = sb.caps();
  out.allowAnswer = sb.hmAllowed('/team/question/answer');
  out.allowDisband = sb.hmAllowed('/team/disband');
  console.log(JSON.stringify(out));
  process.exit(0);
})();
"""


class TeamPageShellTest(unittest.TestCase):
    def test_a_no_network_call_outside_hmnet(self):
        rest = SRC.replace(NET, "")
        for word in ("fetch(", "EventSource", "sendBeacon", "XMLHttpRequest", "WebSocket", "window.open", "localStorage", "sessionStorage"):
            self.assertNotIn(word, rest, word)
        self.assertEqual(len(re.findall(r"'/heartbeat'", SRC)), 1)
        self.assertIn("hm-shell", NET)

    @unittest.skipUnless(shutil.which("node"), "node is needed to run the page's script")
    def test_b_shell_mode_with_a_fake_shell(self):
        tmp = tempfile.mkdtemp(prefix="hivemux-shell-")
        self.addCleanup(shutil.rmtree, tmp, True)
        net, drv = os.path.join(tmp, "net.js"), os.path.join(tmp, "drv.js")
        with open(net, "w") as f:
            f.write(NET.replace("/*hmNet-begin*/", ""))
        with open(drv, "w") as f:
            f.write(DRIVER)
        r = subprocess.run(["node", drv, net], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        o = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(o["req"]["t"], "hm-req")
        self.assertTrue(o["ignored"], "a reply from another window must be ignored")
        self.assertEqual(o["res"], {"ok": True, "n": 3})
        self.assertFalse(o["initFromOther"])
        self.assertTrue(o["initFromParent"])
        self.assertEqual(o["mem"], "v")
        self.assertEqual(o["capsReq"]["path"], "/caps")
        self.assertEqual(o["caps"], ["question/answer"])
        self.assertTrue(o["allowAnswer"])
        self.assertFalse(o["allowDisband"])


if __name__ == "__main__":
    unittest.main()


class TeamPageLayoutTest(unittest.TestCase):
    """Check 8c, the parts a file can show: on a phone the tabs scroll in the header and every target is 44 px"""

    def phone_css(self):
        i = SRC.index("@media (max-width: 640px) {\n  .top")
        return SRC[i:SRC.index("/* ── progress", i)]

    def test_phone_tabs_stay_in_the_header_and_targets_are_44px(self):
        css = self.phone_css()
        self.assertNotIn(".tabs { position: fixed", css)              # the office rail owns the bottom edge: fixed tabs sat under it (qa 4aada27)
        self.assertIn("body .btn.small { min-height: 44px; }", css)    # beats design.css's 36 px small button
        self.assertIn("min-height: 44px", SRC[SRC.index(".btn {"):SRC.index(".btn {") + 200])

    def test_last_row_clears_the_fixed_bar(self):
        self.assertIn("calc(72px + env(safe-area-inset-bottom))", self.phone_css())

    def test_no_hover_only_action(self):
        self.assertNotRegex(SRC, r":hover\s*\{[^}]*display:\s*(?!none)")

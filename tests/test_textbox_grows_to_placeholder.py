# coding: utf-8
"""An empty text box (the request box) grows to its wrapped placeholder: WebKit leaves the placeholder out of
scrollHeight, so the box was cut. shell.js runs here in node on a fake textarea that measures like WebKit."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, subprocess, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHELL = os.path.join(ROOT, "share", "office", "shell.js")

JS = r"""
const fs = require('fs'), vm = require('vm');
const handlers = {};
const mk = () => ({ addEventListener(){}, });
// WebKit: scrollHeight counts the value's lines only, never the placeholder
const ta = {
  isConnected: true, classList: { contains: () => false }, style: {}, value: '',
  placeholder: 'line one\nline two\nline three', offsetHeight: 10, clientHeight: 10,
  get scrollHeight() { return 20 * Math.max(1, this.value.split('\n').length); },
  matches: s => s === 'textarea', tagName: 'TEXTAREA',
};
const doc = {
  readyState: 'loading', documentElement: { classList: { add(){}, contains: () => false }, lang: 'en' },
  addEventListener: (n, f) => { handlers[n] = f; }, querySelectorAll: () => [],
};
const win = { document: doc, innerHeight: 2000, addEventListener(){}, setTimeout: () => 0 };
const ctx = vm.createContext(Object.assign(win, {
  MutationObserver: class { observe(){} }, ResizeObserver: class { observe(){} },
  Event: class {}, console, setTimeout: () => 0, getComputedStyle: () => ({}),
  innerWidth: 1000, fetch: async () => ({}), location: {}, globalThis: undefined,
}));
ctx.window = ctx; ctx.globalThis = ctx;
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), ctx);
handlers.input({ target: ta });
const empty = ta.style.height;
const valueAfter = ta.value;
ta.value = 'a\nb'; handlers.input({ target: ta });
console.log(JSON.stringify({ empty, valueAfter, typed: ta.style.height }));
"""


class PlaceholderGrow(unittest.TestCase):
    def test_empty_box_is_as_tall_as_its_placeholder(self):
        r = subprocess.run(["node", "-e", JS, SHELL], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        import json
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["empty"], "60px")      # three placeholder lines of 20px
        self.assertEqual(out["valueAfter"], "")     # the placeholder is not left in the box
        self.assertEqual(out["typed"], "40px")      # typed text still sizes it


if __name__ == "__main__":
    unittest.main()

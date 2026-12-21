"""The office button on this computer's own screen sends "home": a page about another computer goes to this
computer's building, the rest stay. The other computer's press (hivemux-ports) does not send it."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, re, shutil, subprocess, unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SHARE = os.path.join(ROOT, "share", "office")

FOLLOW = r'''
const store = {}; globalThis.localStorage = { getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = v; } };
globalThis.location = { pathname: '/team', search: '?project=p&ssh=studio', href: '' };
globalThis.addEventListener = () => {}; globalThis.dispatchEvent = () => {};
require(process.argv[1]);
const out = [];
const go = (nav, away) => { location.href = ''; const r = away === undefined ? hmProject.follow(nav) : hmProject.follow(nav, away); out.push([r, location.href]); };
hmProject.set('p', 'studio'); go({ home: true });   // a page about another Mac: home
go({ home: true }, false);                           // the building: stays
hmProject.set('p', ''); go({ home: true });          // a page about this Mac: stays
go({ nav: '/team?project=q' });                      // a path: goes
go({ nav: null });                                   // nothing
console.log(JSON.stringify(out));
'''


class NavHome(unittest.TestCase):
    def test_every_page_follows_through_one_place(self):
        for name in os.listdir(SHARE):
            if name.endswith((".html", ".js")) and name != "project.js":
                src = open(os.path.join(SHARE, name), encoding="utf-8").read()
                self.assertNotRegex(src, r"location\.href\s*=\s*d\.nav", name)
                if "d.nav" in src:
                    self.assertIn("hmProject.follow(d", src, name)
        self.assertIn('src="/project.js"', open(os.path.join(SHARE, "building.html"), encoding="utf-8").read())

    @unittest.skipUnless(shutil.which("node"), "no node")
    def test_follow(self):
        r = subprocess.run(["node", "-e", FOLLOW, os.path.join(SHARE, "project.js")], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), '[[true,"/"],[false,""],[false,""],[true,"/team?project=q"],[false,""]]')

    def test_home_is_a_field_of_its_own(self):
        # a page from before this follows any nav as a path: "home" there went to /home, a page that does not exist
        import importlib.machinery, importlib.util, sys
        sys.path.insert(0, os.path.join(ROOT, "bin"))
        l = importlib.machinery.SourceFileLoader("hmoffice_nav", os.path.join(ROOT, "bin", "hivemux-office"))
        O = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmoffice_nav", l)); l.exec_module(O)
        import time
        O.Handler.nav = ("home", time.time())
        self.assertEqual(O.take_nav(), {"nav": None, "home": True})
        O.Handler.nav = ("/team?project=p", time.time())
        self.assertEqual(O.take_nav(), {"nav": "/team?project=p"})
        self.assertEqual(O.take_nav(), {"nav": None})

    def test_the_press_from_the_other_computer_is_not_home(self):
        ports = open(os.path.join(ROOT, "bin", "hivemux-ports"), encoding="utf-8").read()
        self.assertIn('else ["--from", self.host]', ports)
        office = open(os.path.join(ROOT, "bin", "hivemux-office"), encoding="utf-8").read()
        self.assertRegex(office, r'argv\[:1\] == \["--from"\]:[^\n]*\n\s+open_window\(go=False\)\n')
        self.assertRegex(office, r'elif not argv:[^\n]*\n\s+open_window\(go=False, home=True\)')


if __name__ == "__main__":
    unittest.main()

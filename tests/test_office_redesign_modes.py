"""Office redesign in every mode (qa 12-19): print is paper and ink in any skin, an extension's frame ends above the header and
bars, the icon rail's fixed theme width stays out of the top-bar skins, text on honey uses the skin's own ink, the top-bar picker
fits its 52px bar. Browser checks: .hivemux/work/qa/pw/modes-sweep.mjs, topbar-check.mjs, skin-check.mjs."""
import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, re, unittest
OFFICE = os.environ.get("HM_OFFICE_DIR") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "share", "office")
TOP = 'html:is([data-skin="b"], [data-skin="c"], [data-skin="g"])'


def css(name):
    return open(os.path.join(OFFICE, name), encoding="utf-8").read()


def media(text, query):
    """Bodies of every @media block whose query contains `query`."""
    out = []
    for m in re.finditer(r"@media([^{]*)\{", text):
        if query not in m.group(1):
            continue
        i, depth = m.end(), 1
        while depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        out.append(text[m.end():i - 1])
    return out


class Modes(unittest.TestCase):
    def test_print_sets_light_tokens_for_every_skin(self):
        body = "".join(media(css("skins.css"), "print"))
        for name, val in (("--bg", "#FFFFFF"), ("--fg", "#1B1A17"), ("--btn-fg", "#1B1A17")):
            self.assertRegex(body, rf"html\s*\{{[^}}]*{name}: {val} !important", name)
        self.assertRegex(body, r"\.list \.item \.acts \.btn\.primary[^{]*\{[^}]*color: var\(--fg\)")

    def test_extension_frame_leaves_room_for_the_header(self):
        d, s = css("design.css"), css("skins.css")
        frames = re.findall(r"html\.hm-ext[^{]*#frame \{[^}]*height: calc\(([^;]*)\);", d + s)
        self.assertGreaterEqual(len(frames), 3)
        for f in frames:
            self.assertIn("var(--hdrh, 0px)", f)
        narrow = "".join(media(d, "max-width: 767px"))
        self.assertIn("html.hm-ext .rail { zoom: 1; height: 64px; }", narrow)
        self.assertIn("100vh - 140px", narrow)

    def test_icon_rail_theme_width_not_in_top_bar_skins(self):
        mid = "".join(media(css("skins.css"), "max-width: 1199px"))
        self.assertIn(f"{TOP} .rail .foot .hm-theme {{ width: auto; }}", mid)

    def test_honey_ink_follows_the_skin(self):
        self.assertIn("--honey-ink: var(--honey-fg,", css("design.css"))

    def test_top_bar_picker_fits_the_bar(self):
        self.assertRegex(css("design.css"), re.escape(f"{TOP} .rail .hm-dd-btn {{") + r"[^}]*padding-top: 4px; padding-bottom: 4px;")


if __name__ == "__main__":
    unittest.main()

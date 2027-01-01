import tests  # noqa: F401  guard
import re
import unittest
from pathlib import Path

PAGE = Path(__file__).resolve().parent.parent / "share" / "office" / "building.html"

# the nav's current-page item: <nav class="seg nav"><span aria-current="page">..</span>
CHAIN = [("html", set()), ("body", set()), ("nav", {"seg", "nav"}), ("span", set())]


def _compound_matches(compound, node):
    tag, classes = node
    m = re.match(r"^([a-zA-Z][\w-]*)?((?:\.[\w-]+)*)(\[[^\]]*\])*$", compound)
    if not m:
        return False
    if m.group(1) and m.group(1) != tag:
        return False
    need = set(c for c in m.group(2).split(".") if c)
    if "[" in compound:
        return "aria-current" in compound and tag == "span"
    return need <= classes


def _selector_matches_last(selector, chain):
    toks = re.findall(r"[>]|[^\s>]+", selector.strip())
    parts = []  # (compound, combinator-to-its-right)
    comb = " "
    for t in reversed(toks):
        if t == ">":
            comb = ">"
            continue
        parts.append((t, comb))
        comb = " "
    idx = len(chain) - 1
    if not _compound_matches(parts[0][0], chain[idx]):
        return False

    def rest(i, pos, comb):
        if i == len(parts):
            return True
        if comb == ">":
            return pos - 1 >= 0 and _compound_matches(parts[i][0], chain[pos - 1]) and rest(i + 1, pos - 1, parts[i][1])
        return any(_compound_matches(parts[i][0], chain[p]) and rest(i + 1, p, parts[i][1]) for p in range(pos - 1, -1, -1))

    return rest(1, idx, parts[0][1])


class NavSpanNotSegmentChip(unittest.TestCase):
    def test_no_segment_chip_rule_hits_nav_span(self):
        html = PAGE.read_text(encoding="utf-8")
        css = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", html, re.S))
        css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        hits = []
        for sel, body in re.findall(r"([^{}@]+)\{([^{}]*)\}", css):
            if "border-radius: 7px" not in body or "cursor: pointer" not in body:
                continue
            for s in sel.split(","):
                if s.strip() and _selector_matches_last(s, CHAIN):
                    hits.append(s.strip())
        self.assertEqual(hits, [], "settings segment chip style leaks onto the top-bar nav span")


if __name__ == "__main__":
    unittest.main()

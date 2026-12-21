import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import textwrap
import unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
SDK = os.path.join(BIN, "hivemux-sdk")


def load_sdk(data_home):
    loader = importlib.machinery.SourceFileLoader("sdk_cost_under_test", SDK)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    with mock.patch.dict(os.environ, {"XDG_DATA_HOME": data_home}), mock.patch.object(sys, "path", [BIN] + sys.path):
        loader.exec_module(mod)
    return mod


class CostTest(unittest.TestCase):
    def test_turn_cost_is_increase_and_key_total_sums_turns(self):
        with open(SDK, encoding="utf-8") as f:
            lines = f.read().splitlines()
        # the ResultMessage handler: from the cumulative reading to the ledger write
        start = next(i for i, l in enumerate(lines) if "so_far = m.total_cost_usd" in l)
        end = next(i for i in range(start, len(lines)) if lines[i].strip() == "add_cost(key, cost, sid)")
        snippet = textwrap.dedent("\n".join(lines[start:end + 1]))
        # the toolbar under the input shows the per-key total
        self.assertTrue(any("hivemux_credit.words(key, tr)" in l for l in lines))

        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"XDG_DATA_HOME": tmp}):
            sdk = load_sdk(tmp)
            st = {"conn_cost": 0.0, "total": 0.0}
            turns = []

            def add_cost(key, cost, sid):
                turns.append(cost)
                sdk.add_cost(key, cost, sid)

            # the connection's running total after each of three turns
            for cumulative in (0.10, 0.25, 0.40):
                m = mock.Mock(total_cost_usd=cumulative)
                exec(snippet, {"m": m, "st": st, "key": "k1", "sid": "s1", "add_cost": add_cost})
            self.assertEqual([round(c, 6) for c in turns], [0.10, 0.15, 0.15])
            self.assertAlmostEqual(st["total"], 0.40)
            # the per-key total across sessions is the sum of per-turn costs, not of cumulative values
            sdk.add_cost("k1", 0.05, "other-session")
            self.assertAlmostEqual(sdk.hivemux_credit.read("k1")["spent"], 0.45, places=5)


if __name__ == "__main__":
    unittest.main()

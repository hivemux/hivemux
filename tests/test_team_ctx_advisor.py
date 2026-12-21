import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import json
import os
import tempfile
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")
sys.path.insert(0, BIN)
path = os.path.join(BIN, "hivemux-team")
loader = importlib.machinery.SourceFileLoader("hivemux_team_ctx", path)
spec = importlib.util.spec_from_loader("hivemux_team_ctx", loader)
team = importlib.util.module_from_spec(spec)
loader.exec_module(team)


class CtxAdvisorTest(unittest.TestCase):
    def test_context_is_last_main_step(self):
        usage = {
            "input_tokens": 200, "cache_read_input_tokens": 200000,
            "cache_creation_input_tokens": 17000, "output_tokens": 800,
            "iterations": [
                {"type": "message", "input_tokens": 100, "cache_read_input_tokens": 100000,
                 "cache_creation_input_tokens": 7000, "output_tokens": 400},
                {"type": "advisor_message", "input_tokens": 50, "cache_read_input_tokens": 0,
                 "cache_creation_input_tokens": 0, "output_tokens": 100},
                {"type": "message", "input_tokens": 100, "cache_read_input_tokens": 100000,
                 "cache_creation_input_tokens": 7500, "output_tokens": 400},
            ],
        }
        rec = {"type": "assistant", "message": {"role": "assistant", "id": "m1", "usage": usage}}
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "t.jsonl")
            with open(p, "w") as f:
                f.write(json.dumps(rec) + "\n")
            self.assertEqual(team.ctx_tokens(p), 100 + 100000 + 7500 + 400)


if __name__ == "__main__":
    unittest.main()

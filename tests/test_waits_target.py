import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.util
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("hivemux_waits", os.path.join(HERE, "..", "bin", "hivemux_waits.py"))
waits = importlib.util.module_from_spec(spec)
spec.loader.exec_module(waits)

ROLES = [
    {"id": "dev", "label": "Developer", "lead": False},
    {"id": "boss", "label": "⭐ Chief", "lead": True},
    {"id": "qa", "label": "Tester", "lead": False},
]


class TargetTest(unittest.TestCase):
    def test_by_id(self):
        self.assertEqual(waits.target("qa", ROLES, "proj")["id"], "qa")

    def test_by_session_and_id(self):
        self.assertEqual(waits.target("proj-dev", ROLES, "proj")["id"], "dev")

    def test_by_name(self):
        self.assertEqual(waits.target("@Tester", ROLES, "proj")["id"], "qa")

    def test_unknown_name_is_no_role_not_the_lead(self):
        self.assertIsNone(waits.target("ghost", ROLES, "proj"))


if __name__ == "__main__":
    unittest.main()

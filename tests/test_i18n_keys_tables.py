import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.util
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("i18n_keys", os.path.join(HERE, "..", "packaging", "i18n-keys.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class TableKeysTest(unittest.TestCase):
    def setUp(self):
        mod.keys.clear()

    def test_python_list_table(self):
        mod.python_file("x.py", "LEVELS = [['careful', '꼼꼼히', 'Careful']]\n")
        self.assertEqual(mod.keys.get("Careful"), "꼼꼼히")

    def test_js_array_table(self):
        mod.js_file("x.js", "const L = [['light', '가볍게', 'Light']];\nconst S = { run: ['일함', 'Working'] };\n")
        self.assertEqual(mod.keys.get("Light"), "가볍게")
        self.assertEqual(mod.keys.get("Working"), "일함")


if __name__ == "__main__":
    unittest.main()

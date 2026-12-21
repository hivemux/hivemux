import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS_UI = os.path.join(HERE, "..", "bin", "hivemux-settings-ui")


def load(data_home):
    """Load bin/hivemux-settings-ui (no .py suffix) with its data folder inside data_home"""
    with mock.patch.dict(os.environ, {"XDG_DATA_HOME": data_home}):
        loader = importlib.machinery.SourceFileLoader("hivemux_settings_ui_under_test", SETTINGS_UI)
        spec = importlib.util.spec_from_loader(loader.name, loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
    return mod


class ThemePickTest(unittest.TestCase):
    def test_picking_prism_then_graphite_in_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            ui = load(tmp)
            options = {}                    # a stand-in for tmux's global @options

            def fake_tmux(*a):
                if a[:2] == ("set", "-g"):
                    options[a[2]] = a[3]
                    return ""
                if a[:2] == ("show", "-gqv"):
                    return options.get(a[2], "") + "\n"
                return ""

            def theme_row():
                return next(r for r in ui.settings() if r[0] == "theme")

            with mock.patch.object(ui, "tmux", fake_tmux), mock.patch.object(ui, "computer_name", return_value="test-mac"), mock.patch.object(ui.subprocess, "Popen") as popen, \
                    mock.patch.dict(os.environ, {"HIVEMUX_LANG": "en"}):
                key, _, values, now = theme_row()
                self.assertEqual([v for v, _ in values], ["graphite", "prism"])
                self.assertEqual(values[now][0], "graphite")      # the default

                ui.apply("theme", "prism")
                self.assertEqual(options["@hivemux-theme"], "prism")
                self.assertEqual(ui.read("theme"), "prism")        # kept for the next tmux start
                self.assertEqual(theme_row()[2][theme_row()[3]][0], "prism")
                self.assertTrue(popen.called)                      # the sidebars restart to pick it up

                ui.apply("theme", "graphite")
                self.assertEqual(options["@hivemux-theme"], "graphite")
                self.assertEqual(ui.read("theme"), "graphite")
                self.assertEqual(theme_row()[2][theme_row()[3]][0], "graphite")


if __name__ == "__main__":
    unittest.main()

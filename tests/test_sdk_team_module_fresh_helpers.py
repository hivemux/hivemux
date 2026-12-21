import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import shutil
import sys
import tempfile
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")


class SdkTeamModuleTest(unittest.TestCase):
    def test_newer_team_script_gets_newer_helpers(self):
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copy(os.path.join(BIN, "hivemux-sdk"), tmp)
            shutil.copy(os.path.join(BIN, "hivemux_i18n.py"), tmp)
            put = lambda name, body, t: (open(os.path.join(tmp, name), "w").write(body),
                                         os.utime(os.path.join(tmp, name), (t, t)))
            put("hivemux_fakehelp.py", "def old(): return 1\n", 1000)
            put("hivemux-team", "import hivemux_fakehelp\nVALUE = hivemux_fakehelp.old()\n", 1000)
            saved_path, saved_mods = list(sys.path), set(sys.modules)
            sys.path.insert(0, tmp)
            try:
                loader = importlib.machinery.SourceFileLoader("sdk_under_test", os.path.join(tmp, "hivemux-sdk"))
                sdk = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
                loader.exec_module(sdk)
                self.assertEqual(sdk.team_module().VALUE, 1)
                # hivemux updates under the running process: helper and team script both change
                put("hivemux_fakehelp.py", "def old(): return 1\ndef wait_free(): return 2\n", 2000)
                put("hivemux-team", "import hivemux_fakehelp\nVALUE = hivemux_fakehelp.wait_free()\n", 2000)
                self.assertEqual(sdk.team_module().VALUE, 2)
            finally:
                sys.path[:] = saved_path
                for k in set(sys.modules) - saved_mods:
                    del sys.modules[k]

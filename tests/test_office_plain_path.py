import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import subprocess
import sys
import unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)


def load(path):
    old = os.environ["PATH"]
    os.environ["PATH"] = path
    try:
        loader = importlib.machinery.SourceFileLoader("hivemux_office_plain", os.path.join(BIN, "hivemux-office"))
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(mod)
        return mod
    finally:
        os.environ["PATH"] = old


class PlainPathTest(unittest.TestCase):
    """The window hivemux connect starts runs with /usr/bin:/bin: lsof (/usr/sbin) was not found, `ss` does not exist on a Mac,
    and the office stopped without a word when a server of older code was running"""

    def test_path_gets_the_places_a_plain_one_lacks(self):
        saved = os.environ["PATH"]
        try:
            load("/usr/bin:/bin")
            parts = os.environ["PATH"].split(os.pathsep)
        finally:
            os.environ["PATH"] = saved
        self.assertIn("/usr/sbin", parts)
        self.assertIn("/opt/homebrew/bin", parts)

    def test_stopping_an_old_server_does_not_need_lsof_on_the_path(self):
        saved = os.environ["PATH"]
        try:
            office = load("/usr/bin:/bin")
        finally:
            os.environ["PATH"] = saved
        calls = []

        def run(cmd, *a, **k):
            calls.append(cmd[0])
            if cmd[0] == "ss":
                raise FileNotFoundError("ss")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        with mock.patch.object(office.shutil, "which", return_value=None), \
             mock.patch.object(office.subprocess, "run", side_effect=run), \
             mock.patch.object(office, "ping", return_value=None):
            office.stop_old(1)          # must not raise
        self.assertNotIn("ss", calls) if os.path.exists("/usr/sbin/lsof") else None


if __name__ == "__main__":
    unittest.main()

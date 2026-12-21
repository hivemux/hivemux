import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import importlib.machinery
import importlib.util
import os
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import envprobe  # noqa: E402
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_ports_evict", os.path.join(BIN, "hivemux-ports"))
ports = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(ports)


def keg(root, version):
    d = os.path.join(root, version, "libexec", "bin")
    os.makedirs(d)
    if version != "gone":
        open(os.path.join(d, "hivemux"), "w").write(f'#!/bin/sh\nVERSION="{version}"\n')
    return os.path.join(d, "hivemux-ports")


class EvictOlderTest(unittest.TestCase):
    def test_older_or_removed_keg_counts_as_older(self):
        with tempfile.TemporaryDirectory() as d:
            old, new, gone = keg(d, "0.1.116"), keg(d, "0.1.117"), keg(d, "gone")
            self.assertTrue(ports.runs_older(f"python {old} host", "0.1.117"))
            self.assertFalse(ports.runs_older(f"python {new} host", "0.1.117"))
            self.assertFalse(ports.runs_older(f"python {new} host", "0.1.116"))
            self.assertTrue(ports.runs_older(f"python {gone} host", "0.1.117"))
            self.assertFalse(ports.runs_older("python something-else", "0.1.117"))
            self.assertTrue(ports.runs_older(f"python {keg(d, '0.1.99')} host", "0.1.117"))   # numbers, not text

    @unittest.skipUnless(envprobe.ps() and envprobe.lsof(), "this environment does not allow ps and lsof")
    def test_the_older_holder_of_the_lock_is_asked_to_end(self):
        with tempfile.TemporaryDirectory() as d:
            old, new = keg(d, "0.0.1"), keg(d, "9.9.9")
            lock = os.path.join(d, "host.lock")
            hold = "import fcntl,sys,time\nf=open(sys.argv[1],'a');fcntl.flock(f,2);print('x',flush=True);time.sleep(30)"
            procs = [subprocess.Popen([sys.executable, "-c", hold, lock, p], stdout=subprocess.PIPE) for p in (old, new)]
            try:
                # the second one cannot lock it: only one holds it; take them one at a time
                procs[0].stdout.readline()
                ports.evict_older(lock)
                self.assertEqual(procs[0].wait(timeout=5), -15)
            finally:
                for p in procs:
                    p.kill()


if __name__ == "__main__":
    unittest.main()

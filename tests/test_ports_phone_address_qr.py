import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
_loader = importlib.machinery.SourceFileLoader("hivemux_ports_ui_phone", os.path.join(BIN, "hivemux-ports-ui"))
ui = importlib.util.module_from_spec(importlib.util.spec_from_loader(_loader.name, _loader))
_loader.exec_module(ui)

# a stand-in for qrencode: prints the text it was asked to encode, so the test can see what the code is for
FAKE_QRENCODE = '#!/bin/sh\nfor last; do :; done\necho "QR[$last]"\n'


class PhoneAddressAndQrTest(unittest.TestCase):
    def test_p_opens_a_forwarded_dev_server_for_a_phone_with_address_and_qr(self):
        with tempfile.TemporaryDirectory() as tmp:
            data, lan, bindir = (os.path.join(tmp, n) for n in ("ports", "ports-lan", "bin"))
            os.makedirs(data)
            os.makedirs(bindir)
            # this Mac is connected to host "devbox", whose port 3000 is forwarded here as 3000
            with open(os.path.join(data, "devbox"), "w") as f:
                f.write(f"# {os.getpid()}\n3000 3000 npm run dev\n")
            q = os.path.join(bindir, "qrencode")
            with open(q, "w") as f:
                f.write(FAKE_QRENCODE)
            os.chmod(q, 0o755)

            with mock.patch.object(ui, "DATA", data), mock.patch.object(ui, "LAN", lan), \
                    mock.patch.object(ui, "tmux", lambda *a: ""), \
                    mock.patch.object(ui, "lan_ip", lambda: "192.168.1.20"), \
                    mock.patch.dict(os.environ, {"PATH": bindir + os.pathsep + os.environ.get("PATH", "")}):
                (item,) = ui.ports()
                self.assertEqual(item["url"], "http://localhost:3000")
                self.assertEqual(item["phone"], "")          # not opened for a phone yet

                ui.phone(item)                               # the user presses p
                (item,) = ui.ports()
                self.assertEqual(item["phone"], "http://192.168.1.20:3000")
                self.assertEqual(ui.qr(item["phone"]), ["QR[http://192.168.1.20:3000]"])

                ui.phone(item)                               # p again closes it
                (item,) = ui.ports()
                self.assertEqual(item["phone"], "")


if __name__ == "__main__":
    unittest.main()

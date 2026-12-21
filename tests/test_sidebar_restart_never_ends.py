import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import os, sys, unittest
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bin"))
import hivemux_sidebar_view as v


class SidebarRestartNeverEnds(unittest.TestCase):
    def test_fifth_quick_crash_waits_and_starts_again(self):
        # a broken edit makes every sidebar crash at once; ending them all closed windows and choked the server
        os.environ["HIVEMUX_SIDEBAR_CRASHES"] = "4"
        slept = []
        try:
            with mock.patch.object(v, "STARTED", v.time.time(), create=True), mock.patch.object(v.time, "sleep", slept.append), \
                    mock.patch.object(v.os, "execv", side_effect=SystemExit(0)), mock.patch.object(v, "CRASH_LOG", os.devnull):
                try:
                    raise ValueError("x")
                except ValueError:
                    try:
                        v.restart()
                    except SystemExit as e:
                        self.assertEqual(e.code, 0)      # reached the re-exec, not sys.exit(1)
            self.assertEqual(slept[0], 15)
        finally:
            os.environ.pop("HIVEMUX_SIDEBAR_CRASHES", None)


if __name__ == "__main__":
    unittest.main()

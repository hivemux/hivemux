"""Tests never reach a terminal server someone is using. Before any test module loads, the current
session's variables are dropped and tmux's socket folder moves to a fresh temporary folder, so even a
test that ends up calling the real tmux talks to a server of its own, never the developer's.
The folder, and any tmux server started in it, is removed when the run ends."""
import atexit
import os
import shutil
import subprocess
import tempfile

for _k in ("TMUX", "TMUX_PANE"):
    os.environ.pop(_k, None)
_TMUX_DIR = tempfile.mkdtemp(prefix="hivemux-tests-tmux-")
os.environ["TMUX_TMPDIR"] = _TMUX_DIR


def _cleanup():
    try:
        subprocess.run(["tmux", "kill-server"], env=dict(os.environ, TMUX_TMPDIR=_TMUX_DIR),
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
    except Exception:
        pass
    shutil.rmtree(_TMUX_DIR, ignore_errors=True)


atexit.register(_cleanup)

# a test never starts a real watch runner (it would live on after the run)
os.environ["HIVEMUX_NO_RUNNER"] = "1"
os.environ["HIVEMUX_TEST"] = "1"      # HIVEMUX_TIME_SCALE counts only in tests (bin/hivemux-team time_scale)
# The dispatcher appends the real ~/.local/bin to PATH (so launchd agents find add-ons). A test that narrows PATH to hide add-ons would
# otherwise reach the developer's live ones, so the suite switches that off for every process it starts. Tests of it pass an own env.
os.environ["HIVEMUX_NO_LOCAL_BIN"] = "1"

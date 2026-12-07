"""Tests never reach a terminal server someone is using. Before any test module loads, the current
session's variables are dropped and tmux's socket folder moves to a fresh temporary folder, so even a
test that ends up calling the real tmux talks to a server of its own, never the developer's."""
import os
import tempfile

for _k in ("TMUX", "TMUX_PANE"):
    os.environ.pop(_k, None)
os.environ["TMUX_TMPDIR"] = tempfile.mkdtemp(prefix="hivemux-tests-tmux-")

import importlib.machinery, importlib.util, os, sys, tempfile, time, unittest
BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin")
sys.path.insert(0, BIN)
l = importlib.machinery.SourceFileLoader("hmshow_open_t", os.path.join(BIN, "hivemux-show"))
S = importlib.util.module_from_spec(importlib.util.spec_from_loader("hmshow_open_t", l)); l.exec_module(S)


class RemoteOpenFile(unittest.TestCase):
    def test_open_on_remote_screen_hands_the_file_to_the_laptop(self):
        # `hivemux open shot.png` in a pane seen from a laptop queues the file for that laptop and reports it
        opts = {"@hivemux-remote-from": "/dev/ttys270 MacBook-Pro",
                "@hivemux-seen-MacBook-Pro": str(int(time.time())), "@hivemux-name-MacBook-Pro": "MacBook"}
        seen = []

        def tmux(*a):
            if a[0] == "set" and a[1] == "-g":
                opts[a[2]] = a[3]
            elif a[0] == "set" and a[1] == "-gu":
                opts.pop(a[2], None)
            elif a[0] == "show":
                return opts.get(a[-1], "")
            return ""

        def wake(cmd, *a, **k):          # the laptop's hivemux-ports takes the request and clears it
            seen.append(opts.get("@hivemux-show-MacBook-Pro"))
            opts.pop("@hivemux-show-MacBook-Pro", None)
            class R: returncode = 0
            return R()

        saved = (S.tmux, S.remote_clients, S.subprocess.run)
        S.tmux, S.remote_clients, S.subprocess.run = tmux, (lambda: {"/dev/ttys270"}), wake
        try:
            with tempfile.TemporaryDirectory() as d:
                f = os.path.join(d, "shot.png")
                open(f, "wb").write(b"png")
                os.environ["HIVEMUX_LANG"] = "en"
                import io, contextlib
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    rc = S.main(["--client", "/dev/ttys270", f])
        finally:
            S.tmux, S.remote_clients, S.subprocess.run = saved
        self.assertEqual(rc, 0)
        self.assertEqual(len(seen), 1)
        lines = seen[0].split("\n")
        self.assertEqual(lines[0].split(" ", 1)[1], "/dev/ttys270")
        self.assertEqual(lines[1:], [os.path.abspath(f)])
        self.assertIn("Opening on MacBook", out.getvalue())


if __name__ == "__main__":
    unittest.main()

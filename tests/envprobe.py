"""What a test may need from the machine it runs on. A test that cannot run because the environment forbids it
(a sandbox without loopback, ps, lsof or a tmux server of its own) is skipped with the reason; it still runs on a normal
Mac, on Linux and on GitHub's runners. Each probe tries the one thing once and remembers the answer.
테스트가 기대는 것이 돌려 보는 환경에서 막혀 있으면 (루프백, ps, lsof, 자기 tmux 서버가 없는 샌드박스) 이유와 함께 건너뛴다.
평소의 Mac, Linux, GitHub 에서는 그대로 돈다. 확인은 한 번만 해 보고 답을 기억한다."""
import functools
import os
import socket
import subprocess


@functools.lru_cache(None)
def loopback():
    try:
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        s.close()
        return True
    except OSError:
        return False


def _runs(cmd, ok=(0,)):
    try:
        return subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=20).returncode in ok
    except (OSError, subprocess.SubprocessError):
        return False


@functools.lru_cache(None)
def ps():
    return _runs(["ps", "-o", "ppid=", "-p", str(os.getpid())])


@functools.lru_cache(None)
def lsof():
    return _runs(["lsof", "-a", "-d", "cwd", "-Fpn"], ok=(0, 1)) or os.path.isdir("/proc/self")


@functools.lru_cache(None)
def tmux_server():
    """Can a tmux server of its own be started (a socket of its own, short path)? / 자기 소켓의 tmux 서버를 띄울 수 있나"""
    env = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMPDIR", "TMUX_TMPDIR")}
    sock = "hmprobe-%d" % os.getpid()
    try:
        ok = subprocess.run(["tmux", "-L", sock, "new-session", "-d", "-s", "x"], env=env, capture_output=True,
                            stdin=subprocess.DEVNULL, timeout=20).returncode == 0
        subprocess.run(["tmux", "-L", sock, "kill-server"], env=env, capture_output=True, stdin=subprocess.DEVNULL, timeout=20)
        return ok
    except (OSError, subprocess.SubprocessError):
        return False

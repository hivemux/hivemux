"""Panes a test still runs for after their turn ended, also one sent off with nohup: found by TMUX_PANE in the test's
environment, two ps calls in all. The team page, the start file and the office show them as "test" (waiting on a test)."""
import re
import subprocess

TEST_CMD = re.compile(r"(?:^|[\s/'\"])(?:python[\d.]*\s+(?:-\S+\s+)*-m\s+(?:unittest|pytest)|pytest|py\.test|jest|vitest|mocha|playwright\s+test"
                      r"|(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?test|cargo\s+(?:test|nextest)|go\s+test|rspec|phpunit|tox|swift\s+test"
                      r"|(?:gradlew?|mvn|xcodebuild)\s.*\btest\b|make\s+(?:test|check))(?=[\s:;'\"]|$)", re.I)

WATCH = re.compile(r"(?:^|\s)(?:--watch(?:All)?|watch)(?=\s|=|$)")


def panes_testing(panes):
    """The ones of these pane ids ("%12") a test runs for / 이 칸들 가운데 테스트가 도는 칸"""
    panes = set(panes)
    if not panes:
        return set()
    try:
        ps = subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True, errors="replace", timeout=5).stdout
        # a watch mode never ends: not something a role waits on / 감시 모드는 끝나지 않는다
        pids = [f[0] for f in (l.split(None, 1) for l in ps.splitlines()) if len(f) == 2 and TEST_CMD.search(f[1]) and not WATCH.search(f[1])]
        if not pids:
            return set()
        env = subprocess.run(["ps", "-wwE", "-o", "command=", "-p", ",".join(pids)], capture_output=True, text=True, errors="replace", timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return set(re.findall(r"(?:^|\s)TMUX_PANE=(%\d+)(?=\s|$)", env, re.M)) & panes

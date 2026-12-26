"""Which checkout a worktree belongs to. A project's worktrees, queue tip and pool sit under <root>/<label>/, and the label
is a session name or a folder's name: two folders can share it. A label already used by another repo gets a suffix
(from the folder's path), and a reused directory is checked to be this repo's / 워크트리 자리 이름이 겹칠 때 구별한다"""
import hashlib, os, re, shutil, subprocess, sys

_TMUX = shutil.which("tmux") or "/opt/homebrew/bin/tmux"


def stale_context(tmux=None):
    """True when this process runs under a tmux server that is no longer the live one (its TMUX names another server pid):
    every pane id it holds or was given may now be another pane's, so it must not type or send to one. No TMUX at all
    (cron, a plain shell) is not stale / 이 프로세스가 이미 없어진 tmux 서버 밑에서 돈다: 가진 칸 번호는 다른 칸의 것일 수 있다"""
    parts = os.environ.get("TMUX", "").split(",")
    if len(parts) < 2:
        return False
    try:
        out = tmux("display", "-p", "#{pid}") if tmux else subprocess.run(
            [_TMUX, "display", "-p", "#{pid}"], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return True
    return parts[1] != out.strip()


def my_pane(tmux=None, daemon=False):
    """The caller's own pane id, "" when it has none or the id is stale. The ONE place bin/ reads TMUX_PANE (a lint test
    checks); `tmux` is the caller's own runner (tests fake it); `daemon` lets a background job use the fallback with a runner too: after a tmux restart an inherited %N is another pane. TMUX field 2 (server pid) must be the live server's"""
    pane = os.environ.get("TMUX_PANE", "")
    parts = os.environ.get("TMUX", "").split(",")
    if not pane and not parts[0]:
        # a background-daemon job has neither: needs its own conversation id, never a guess
        try:
            return pane_of_daemon_job(os.environ.get("CLAUDE_CODE_SESSION_ID", "")) if tmux is None or daemon else ""
        except (OSError, subprocess.SubprocessError):
            return ""
    if not pane or len(parts) < 2:
        return ""
    try:
        out = tmux("display", "-p", "#{pid}") if tmux else subprocess.run(
            [_TMUX, "display", "-p", "#{pid}"], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    live = out.strip()
    return pane if parts[1] == live else ""


def common_dir(path):
    """The main checkout's git dir of the worktree at `path`, real path, or "" / path 의 주 체크아웃 git 폴더"""
    try:
        r = subprocess.run(["git", "-C", path, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ""
    return os.path.realpath(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else ""


def repo_of(folder):
    return common_dir(folder)


def same_repo(path, folder):
    """True when the worktree at `path` is a worktree of the repository of `folder`; a non-git folder: no claim, True"""
    mine = repo_of(folder)
    return not mine or common_dir(path) == mine


def unique_label(label, folder, roots):
    """`label`, or label-<hash> when a directory under <root>/<label>/ is a worktree of another repo"""
    mine = repo_of(folder)
    if not mine:
        return label
    for root in roots:
        d = os.path.join(root, label)
        try:
            names = sorted(os.listdir(d))
        except OSError:
            continue
        for n in names:
            if n.startswith("team-") or n == "queue-tip":
                theirs = common_dir(os.path.join(d, n))
                if theirs and theirs != mine:
                    return label + "-" + hashlib.sha1(os.path.realpath(folder).encode()).hexdigest()[:6]
    return label


def _ps_table():
    out = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,args="], capture_output=True, text=True, errors="replace",
                         stdin=subprocess.DEVNULL, timeout=20).stdout
    table = {}
    for line in out.splitlines():
        m = re.match(r"\s*(\d+)\s+(\d+)\s+(.*)", line)
        if m:
            table[int(m.group(1))] = (int(m.group(2)), m.group(3))
    return table


def _ancestors(pid, table):
    seen = []
    while pid > 1 and pid in table and len(seen) < 64:
        seen.append(pid)
        pid = table[pid][0]
    return seen


def daemon_spawner(pid, table):
    """The pid of the Claude a background-daemon job was spawned by (`daemon run ... "pid":N` among pid's ancestors), 0 if none"""
    for p in _ancestors(pid, table):
        args = table[p][1]
        if " daemon run " in args:
            m = re.search(r'"pid":(\d+)', args)
            return int(m.group(1)) if m else 0
    return 0


def pane_of_daemon_job(sid, pid=None, table=None, panes=None, also=""):
    """The pane of a conversation Claude Code moved into its background daemon, "" unless exactly one. The pane's shell must be
    an ancestor of the Claude that spawned the daemon AND its @claude_session must be `sid` (or `also`) or an id they went on
    from (hivemux_session.in_chain). One daemon serves jobs of several panes: no id, or a pane of another conversation, is
    nothing. `panes` = [(pane_id, pane_pid, claude_session)]"""
    if not sid:
        return ""
    table = table if table is not None else _ps_table()
    spawner = daemon_spawner(os.getpid() if pid is None else pid, table)
    if not spawner:
        return ""
    if panes is None:
        out = subprocess.run([_TMUX, "list-panes", "-a", "-F", "#{pane_id} #{pane_pid} #{@claude_session}"],
                             capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=10).stdout
        panes = []
        for line in out.splitlines():
            f = line.split(" ")
            if len(f) >= 2 and f[1].isdigit():
                panes.append((f[0], int(f[1]), f[2] if len(f) > 2 else ""))
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import hivemux_session
    up = set(_ancestors(spawner, table))
    ids = [x for x in (sid, also) if x]
    hits = [pid_ for pid_, pp, held in panes if pp in up and held and any(hivemux_session.in_chain(held, x) for x in ids)]
    return hits[0] if len(hits) == 1 else ""


if __name__ == "__main__":
    # hivemux_ident.py daemon-pane <pid> <session id> [resumed id]: the pane of a background-daemon job (bin/hivemux-hook adopt)
    if len(sys.argv) >= 4 and sys.argv[1] == "daemon-pane":
        print(pane_of_daemon_job(sys.argv[3], int(sys.argv[2]), also=sys.argv[4] if len(sys.argv) > 4 else ""))

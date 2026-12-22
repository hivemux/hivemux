"""Which checkout a worktree belongs to. A project's worktrees, queue tip and pool sit under <root>/<label>/, and the label
is a session name or a folder's name: two folders can share it. A label already used by another repo gets a suffix
(from the folder's path), and a reused directory is checked to be this repo's / 워크트리 자리 이름이 겹칠 때 구별한다"""
import hashlib, os, shutil, subprocess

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


def my_pane(tmux=None):
    """The caller's own pane id, "" when it has none or the id is stale. The ONE place bin/ reads TMUX_PANE (a lint test
    checks); `tmux` is the caller's own runner (tests fake it): after a tmux restart an inherited %N is another pane. TMUX field 2 (server pid) must be the live server's /
    부른 쪽의 칸 번호. 낡은 번호(다른 서버의 것)면 ''. bin/ 에서 TMUX_PANE 을 읽는 유일한 곳"""
    pane = os.environ.get("TMUX_PANE", "")
    parts = os.environ.get("TMUX", "").split(",")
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

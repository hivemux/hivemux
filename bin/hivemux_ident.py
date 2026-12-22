"""Which checkout a worktree belongs to. A project's worktrees, queue tip and pool sit under <root>/<label>/, and the label
is a session name or a folder's name: two folders can share it. A label already used by another repo gets a suffix
(from the folder's path), and a reused directory is checked to be this repo's / 워크트리 자리 이름이 겹칠 때 구별한다"""
import hashlib, os, subprocess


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

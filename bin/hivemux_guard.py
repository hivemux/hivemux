"""PreToolUse guards of a team role (bin/hivemux-team guard, called by bin/hivemux-hook): refuse what instructions alone
failed to stop. Nothing here names a project, a host or a branch: the base branch and whether the queue is on come from
team.toml, who owns a folder from the worktree registry.
 - E owner lock: another role's checkout/switch/reset/stash/clean/rebase/restore, or Edit/Write, inside a registered worktree;
   the owner's own branch switch with uncommitted changes is refused once
 - K1 merge gate: queue on + [queue] merge_gate = true: `git merge` into the base branch, `git push <remote> <base>` and
   `gh pr merge` are refused ("queue submit"); the lead's `team queue bypass --reason R` lifts it for a few minutes
팀 역할의 PreToolUse 막이: 글로 한 약속이 지켜지지 않은 것을 코드로 막는다. 프로젝트, 호스트, 브랜치 이름은 모른다.
 - E 주인 잠금: 등록된 작업 폴더 안에서 다른 역할의 checkout/switch/reset/stash/clean/rebase/restore 나 Edit/Write.
   주인이 커밋 안 한 변경이 있는데 브랜치를 바꾸면 한 번 막는다
 - K1 합치기 관문: 줄(queue) 이 켜져 있고 merge_gate = true 면 기본 브랜치로의 git merge, git push <원격> <기본>,
   gh pr merge 를 막는다 ("queue submit"). 리드의 `team queue bypass --reason R` 은 몇 분 풀어 준다
"""
import hashlib, json, os, re, shlex, subprocess, time

OWNED = {"checkout", "switch", "reset", "stash", "clean", "rebase", "restore", "merge", "pull", "cherry-pick", "revert", "am", "apply"}
SWITCH = {"checkout", "switch"}
BYPASS_SECS = 600
WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}


def git(d, *a):
    try:
        r = subprocess.run(["git", "-C", d, *a], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=20)
        return r.returncode, r.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def segments(cmd):
    """Simple commands of a shell line as word lists, with the folder a `cd` moved to ("" = the start folder).
    Text after the command position (messages, heredocs) is not judged / 셸 줄의 단순 명령들 (cd 로 옮긴 폴더와 함께)"""
    out, cwd = [], ""
    for part in re.split(r"\n|;|&&|\|\||\||&(?!>)", cmd):
        try:
            w = shlex.split(part, comments=False)
        except ValueError:
            continue
        while w and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w[0]):
            w = w[1:]
        while w and w[0] in ("sudo", "nohup", "command", "exec", "time", "env"):
            w = w[1:]
        if not w:
            continue
        if w[0] == "cd" and len(w) > 1:
            cwd = w[1]
            continue
        out.append((w, cwd))
    return out


def git_call(w):
    """(folder given by -C or "", subcommand, args) of a git command, else None / git 명령이면 (-C 폴더, 하위 명령, 인자)"""
    if not w or os.path.basename(w[0]) != "git":
        return None
    i, c = 1, ""
    while i < len(w) and w[i].startswith("-"):
        if w[i] == "-C" and i + 1 < len(w):
            c, i = w[i + 1], i + 2
        elif w[i] in ("-c", "--git-dir", "--work-tree", "--namespace") and i + 1 < len(w):
            i += 2
        else:
            i += 1
    return (c, w[i], w[i + 1:]) if i < len(w) else None


def resolve(cwd, step, given):
    d = os.path.join(cwd, os.path.expanduser(step)) if step else cwd
    if given:
        d = os.path.join(d, os.path.expanduser(given))
    return os.path.realpath(d)


def owner_of(path, reg):
    """(worktree folder, role) of the registered worktree holding path, else ("", "") / path 를 품은 등록 작업 폴더와 주인"""
    real = os.path.realpath(path)
    best = ""
    for d in reg:
        if (real == d or real.startswith(d.rstrip("/") + "/")) and len(d) > len(best):
            best = d
    return (best, reg[best]) if best else ("", "")


GATE_PATH = re.compile(r"\.hivemux/gate(/|$)|\.git/(hooks(/|$)|config$)|(^|/)reference-transaction(\.chained)?$")
READ_ONLY = {"grep", "egrep", "fgrep", "rg", "ag", "ls", "cat", "head", "tail", "less", "more", "wc", "stat", "file", "diff", "echo", "printf", "bat", "batcat"}
GATE_MSG = ("메인 관문의 파일, 훅, 칸 번호, core.hooksPath 는 역할이 바꾸지 않습니다. 합치려면 qa 의 pass 와 리드의 go 를 받으십시오.",
            "The main gate's files, its hook, the pane identity and core.hooksPath are not changed by a role. To merge, get qa's pass and the lead's go.")
READ_FLAGS = ("--get", "--get-all", "--get-regexp", "--show-scope", "--show-origin", "--list", "-l")
WRITE_FLAGS = ("--unset", "--unset-all", "--add", "--replace-all", "--edit", "-e", "--remove-section", "--rename-section")
ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


def _gate_segment(part):
    """True when one simple command writes the gate's files or hook, forges the pane or hooksPath, or lifts the gate. Reading (grep,
    ls, cat, git log, a message that only names them) passes. Best-effort: the hook itself holds the hard line
    한 명령이 관문을 건드리는가. 읽기와 메시지 속 이름은 통과. 하드 방어선은 훅"""
    try:
        w = shlex.split(part, comments=False)
    except ValueError:
        return False
    if any(GATE_PATH.search(t) for t in re.findall(r">>?\s*([^\s;|&<>]+)", part)):
        return True
    pre, no_tmux = [], False
    while w and (ASSIGN.match(w[0]) or w[0] in ("sudo", "nohup", "command", "exec", "time", "env")):
        i = 1
        if w[0] == "env":                          # env -u NAME / env -i ...: options before the command
            while i < len(w) and w[i].startswith("-"):
                if w[i] == "-u" and i + 1 < len(w):
                    no_tmux = no_tmux or w[i + 1].startswith("TMUX")
                    i += 1
                i += 1
        elif ASSIGN.match(w[0]):
            pre.append(w[0])
        w = w[i:]
    if not w:
        return False
    prog = os.path.basename(w[0])
    if prog in ("hivemux", "hivemux-team"):
        if no_tmux or any(re.match(r"^(TMUX|TMUX_PANE|PATH)=", x) for x in pre):
            return True
        return any(x == "gate" and w[i + 1:i + 2] and w[i + 1] in ("bypass", "sync") for i, x in enumerate(w))
    if prog == "git":
        if any(re.match(r"^(GIT_CONFIG_(COUNT|KEY_\d+|VALUE_\d+|GLOBAL|SYSTEM|PARAMETERS)|PATH)=", x) for x in pre):
            return True
        for i, x in enumerate(w):
            m = re.match(r"^(-c)?core\.hookspath", x.lower())
            if m and (m.group(1) or w[i - 1] == "-c" or "config" in w[:i]):
                if not m.group(1) and w[i - 1] != "-c" and any(r in w for r in READ_FLAGS) and not any(x in w for x in WRITE_FLAGS):
                    continue                       # git config --get core.hooksPath: reading
                return True
        return False
    if prog in READ_ONLY:
        return False
    if prog == "sed" and not any(re.match(r"^(--in-place|-[A-Za-z]*i)", x) for x in w[1:]):
        return False                               # sed without -i only reads
    if prog == "find" and not any(x in ("-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprintf", "-fls") for x in w[1:]):
        return False
    return any(GATE_PATH.search(x) for x in w[1:])


def gate_deny(text, tr, path=False):
    """The main gate's own files, its hook, the pane identity and core.hooksPath are not for a role's hands / 관문 파일, 훅, 칸 번호, hooksPath 는 역할이 건드리지 않는다"""
    hit = bool(GATE_PATH.search(text)) if path else any(_gate_segment(x) for x in re.split(r"\n|;|&&|\|\||\||&(?!>)", text))
    return deny(tr(*GATE_MSG)) if hit else None


def deny(reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}


def base_names(base):
    """Branch names the base ref goes by: origin/main -> main, origin/main / ref 로 불리는 이름들"""
    b = (base or "").strip()
    return {b, b.split("/", 1)[-1], b.rsplit("/", 1)[-1]} - {""}


def bypassed(queue_dir, now=None):
    try:
        with open(os.path.join(queue_dir, "bypass.json")) as f:
            t = json.load(f)
        return (now or time.time()) < float(t.get("until", 0))
    except (OSError, ValueError, TypeError):
        return False


def judge_bash(cmd, cwd, me, reg, cfg, queue_dir, mark_dir, lead=False, tr=lambda ko, en: en, gate_on=False, main_check=None):
    """A deny decision (dict) for a role's Bash command, else None. reg: {worktree path: owner role id}; cfg: the [queue] table"""
    if gate_on:
        d = gate_deny(cmd, tr)
        if d:
            return d
    gate = bool(cfg) and bool(cfg.get("merge_gate"))
    names = base_names(cfg.get("base")) if cfg else set()
    for w, step in segments(cmd):
        g = git_call(w)
        if g:
            given, sub, args = g
            d = resolve(cwd, step, given)
            wt, owner = owner_of(d, reg)
            if sub in OWNED and owner and owner != me:
                return deny(tr(f"{wt} 은(는) 역할 {owner} 의 작업 폴더입니다. 거기서 git {sub} 를 하지 마십시오: 자기 작업 폴더를 만드십시오 (hivemux worktree add <이름>). 그 일을 이어받아야 하면 {owner} 나 리드에게 먼저 물으십시오.",
                               f"{wt} is the work folder of role {owner}. Do not run git {sub} there: make your own (hivemux worktree add <name>). If you must take the work over, ask {owner} or the lead first."))
            if sub in SWITCH and owner == me and owner and not any(a == "--" for a in args) and git(d, "status", "--porcelain")[1]:
                key = hashlib.sha1((d + git(d, "status", "--porcelain")[1]).encode()).hexdigest()[:16]
                f = os.path.join(mark_dir, "switch-" + key)
                if not os.path.exists(f):
                    os.makedirs(mark_dir, exist_ok=True)
                    open(f, "w").close()
                    return deny(tr(f"{d} 에 커밋하지 않은 변경이 있습니다. 브랜치를 바꾸면 그 일이 섞이거나 사라집니다. 커밋하거나 되돌린 뒤에 바꾸십시오. 정말 바꿔야 하면 같은 명령을 한 번 더.",
                                   f"{d} has uncommitted changes. Switching branch mixes or loses that work. Commit or discard it first. If you really must, run the same command once more."))
            if gate_on and main_check and sub in ("merge", "reset"):
                reason = main_move(sub, args, d, main_check)
                if reason:
                    return deny(tr(f"{reason} 아무것도 바뀌지 않았습니다 (git 이 작업 트리를 먼저 옮기지 않도록 미리 막았습니다).",
                                   f"{reason} Nothing was changed (refused before git touches the work tree)."))
            if gate and not bypassed(queue_dir):
                reason = merge_gate(sub, args, d, names)
                if reason:
                    return deny(tr(f"{reason} 기본 브랜치로 직접 합치지 않습니다: `hivemux team queue submit` 으로 넣으십시오 (queue submit). 리드는 `hivemux team queue bypass --reason <이유>`.",
                                   f"{reason} Do not merge into the base branch directly: use `hivemux team queue submit` (queue submit). The lead may `hivemux team queue bypass --reason <why>`."))
        elif gate and not bypassed(queue_dir) and os.path.basename(w[0]) == "gh" and w[1:3] == ["pr", "merge"]:
            return deny(tr("gh pr merge 는 막혀 있습니다. 기본 브랜치로 직접 합치지 않습니다: `hivemux team queue submit` 으로 넣으십시오 (queue submit). 리드는 `hivemux team queue bypass --reason <이유>`.",
                           "gh pr merge is blocked. Do not merge into the base branch directly: use `hivemux team queue submit` (queue submit). The lead may `hivemux team queue bypass --reason <why>`."))
    return None


def main_move(sub, args, d, main_check):
    """Pre-check for `git merge <rev>` / `git reset --hard|--merge <rev>`: git moves the work tree before the ref hook can refuse,
    so the main gate is asked first. main_check(dir, new full hash) -> a refusal or "" / git 은 ref 훅보다 먼저 작업 트리를 옮기므로 미리 묻는다"""
    if sub == "merge" and {"--abort", "--continue", "--quit"} & set(args):
        return ""
    if sub == "reset" and not {"--hard", "--merge", "--keep"} & set(args):
        return ""
    pos, skip = [], False                       # an option's separate value (-m msg) is not the commit
    for a in args:
        if skip:
            skip = False
        elif a in ("-m", "-F", "-s", "-X", "--message", "--file", "--strategy", "--strategy-option", "--into-name"):
            skip = True
        elif not a.startswith("-"):
            pos.append(a)
    if not pos:
        return ""
    rc, new = git(d, "rev-parse", "--verify", "-q", pos[-1] + "^{commit}")
    return main_check(d, new) if rc == 0 and new else ""


def merge_gate(sub, args, d, names):
    pos = [a for a in args if not a.startswith("-")]
    if sub == "merge" and not {"--abort", "--continue", "--quit"} & set(args):
        rc, cur = git(d, "rev-parse", "--abbrev-ref", "HEAD")
        if rc == 0 and cur in names:
            return f"`git merge` on {cur} is blocked."
    if sub == "push" and len(pos) >= 2:
        for ref in pos[1:]:
            dst = ref.split(":")[-1].lstrip("+")
            if dst.removeprefix("refs/heads/") in names:
                return f"`git push {pos[0]} {dst}` is blocked."
        return None
    if sub == "push" and len(pos) == 1:
        rc, cur = git(d, "rev-parse", "--abbrev-ref", "HEAD")
        if rc == 0 and cur in names:
            return f"`git push` of {cur} is blocked."
    return None


def judge_write(path, cwd, me, reg, tr=lambda ko, en: en, gate_on=False):
    """A deny decision for a role's Edit/Write inside another role's registered worktree / 다른 역할의 작업 폴더 안 쓰기"""
    if not path:
        return None
    if gate_on:
        d = gate_deny(os.path.realpath(os.path.expanduser(path)) if os.path.isabs(os.path.expanduser(path)) else path, tr, path=True)
        if d:
            return d
    p = os.path.expanduser(path)
    p = p if os.path.isabs(p) else os.path.join(cwd, p)
    wt, owner = owner_of(os.path.dirname(os.path.realpath(p)) if not os.path.isdir(p) else p, reg)
    if owner and owner != me:
        return deny(tr(f"{wt} 은(는) 역할 {owner} 의 작업 폴더입니다. 거기 파일을 고치지 않습니다: 자기 작업 폴더를 만드십시오 (hivemux worktree add <이름>). 이어받아야 하면 {owner} 나 리드에게 먼저 물으십시오.",
                       f"{wt} is the work folder of role {owner}. Do not edit files there: make your own (hivemux worktree add <name>). If you must take it over, ask {owner} or the lead first."))
    return None

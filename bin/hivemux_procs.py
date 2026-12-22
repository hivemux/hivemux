"""Which process belongs to which pane, and where a conversation's folder is: what the resume and the cleanup share.
어느 프로세스가 어느 칸의 것인지, 대화의 폴더는 어디인지: 다시 열기와 정리가 함께 쓰는 것.

  hivemux_procs.py holder <session id>   pid of a process that holds that conversation but belongs to no pane (exit 0), else exit 1
  hivemux_procs.py folder <session id>   the folder a conversation was started in (from where Claude Code keeps its transcript)
"""
import glob, os, re, subprocess, sys

PS = ["ps", "-axo", "pid=,ppid=,tty=,etime=,rss=,command="]


def secs(et):
    d, _, r = et.partition("-") if "-" in et else ("0", "", et)
    p = [int(x) for x in r.split(":")]
    while len(p) < 3:
        p.insert(0, 0)
    return int(d) * 86400 + p[0] * 3600 + p[1] * 60 + p[2]


def procs():
    """{pid: (ppid, tty, age seconds, rss KB, command)} / {pid: (부모, tty, 나이(초), rss KB, 명령)}"""
    out = {}
    for l in subprocess.run(PS, capture_output=True, text=True, errors="replace").stdout.splitlines():
        m = re.match(r"\s*(\d+)\s+(\d+)\s+(\S+)\s+(\S+)\s+(\d+)\s+(.*)", l)
        if m:
            out[int(m[1])] = (int(m[2]), m[3], secs(m[4]), int(m[5]), m[6])
    return out


def pane_pids():
    """pids of the shells tmux runs in its panes; HIVEMUX_PANE_PIDS (space separated) instead, for tests
    tmux 가 칸에서 돌리는 셸의 pid. 시험에서는 HIVEMUX_PANE_PIDS"""
    fake = os.environ.get("HIVEMUX_PANE_PIDS")
    if fake is not None:
        return {int(x) for x in fake.split()}
    r = subprocess.run(["tmux", "list-panes", "-a", "-F", "#{pane_pid}"], capture_output=True, text=True)
    return {int(x) for x in r.stdout.split() if x.isdigit()}


def owner(pid, table, panes):
    """The pane shell this process descends from, or 0: a process whose parents are gone (reparented to launchd) has none
    이 프로세스가 이어받은 칸의 셸, 없으면 0. 부모를 잃고 launchd 로 넘어간 프로세스는 없다"""
    seen = 0
    while pid in table and seen < 40:
        if pid in panes:
            return pid
        pid = table[pid][0]
        seen += 1
    return pid if pid in panes else 0


def holders(sid, table=None, panes=None):
    """Processes that name conversation `sid` in their arguments and belong to no pane / 대화 sid 를 인자로 가진, 어느 칸의 것도 아닌 프로세스"""
    table = table if table is not None else procs()
    panes = panes if panes is not None else pane_pids()
    me = {os.getpid(), os.getppid()}
    return [p for p, (pp, tty, age, rss, cmd) in table.items()
            if p not in me and re.search(r"(^|\s)--resume[= ]%s(\s|$)" % re.escape(sid), cmd) and not owner(p, table, panes)]


def orphans(sid, table=None, panes=None):
    """The holders that are a hivemux-sdk left behind by a dead tmux (parent is init): nothing will ever end them
    죽은 tmux 가 남긴 hivemux-sdk (부모가 init): 아무도 끝내 주지 않는다"""
    table = table if table is not None else procs()
    return [p for p in holders(sid, table, panes) if table[p][0] == 1 and "hivemux-sdk" in table[p][4]]


def decode_folder(name):
    """The folder an encoded project folder name stands for (Claude Code writes every character that is not a letter or a
    digit as "-"): found by walking the disk, since "-" could be a slash, a dot or a dash / 인코딩된 프로젝트 폴더 이름이 가리키는 폴더.
    글자와 숫자가 아닌 문자는 모두 "-" 로 적히므로, "-" 가 슬래시인지 점인지 대시인지는 디스크를 따라가며 찾는다"""
    def walk(base, rest):
        if not rest:
            return base
        try:
            names = os.listdir(base)
        except OSError:
            return ""
        for n in sorted(names, key=len, reverse=True):
            enc = re.sub(r"[^A-Za-z0-9]", "-", n)
            if rest == enc or rest.startswith(enc + "-"):
                got = walk(os.path.join(base, n), rest[len(enc) + 1:])
                if got:
                    return got
        return ""
    name = name.lstrip("-")
    return walk("/", name) if name else ""


def transcript_folder(sid):
    roots = [os.path.expanduser("~/.claude")] + glob.glob(os.path.join(
        os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "hivemux", "accounts", "*"))
    for root in roots:
        for f in glob.glob(os.path.join(root, "projects", "*", sid + ".jsonl")):
            d = decode_folder(os.path.basename(os.path.dirname(f)))
            if d and os.path.isdir(d):
                return d
    return ""


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == "holder":
        h = holders(a[1])
        print(h[0] if h else "")
        sys.exit(0 if h else 1)
    if len(a) == 2 and a[0] == "end-orphans":
        gone = orphans(a[1])
        for p in gone:
            try:
                os.kill(p, 15)
            except OSError:
                pass
        print(" ".join(map(str, gone)))
        sys.exit(0 if gone else 1)
    if len(a) == 2 and a[0] == "folder":
        f = transcript_folder(a[1])
        print(f)
        sys.exit(0 if f else 1)
    print(__doc__, file=sys.stderr)
    sys.exit(2)

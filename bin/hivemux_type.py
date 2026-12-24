"""Typing into a Claude's pane: the one way hivemux gives a Claude a prompt / Claude 칸에 치기: hivemux 가 Claude 에게
프롬프트를 주는 단 하나의 길.

Every place that hands a Claude a prompt (a team's diet steps and answers, an account move's wrap-up, the "go on
after the usage limit" line) goes through type_in, so each is marked as hivemux's (mark_typed, read by the
UserPromptSubmit hook so it is never taken for the user's), goes through hivemux's mod when the pane has it, and,
typed, is sent the same careful way. There were three copies, and one pressed Enter right behind a long text,
which Claude Code takes as a paste: the Enter became a new line and the prompt sat unsent.
Claude 에게 프롬프트를 주는 곳 (팀 다이어트 단계와 답, 계정 옮기기의 정리 부탁, 사용 한도 뒤 "이어서" 줄) 은 모두
type_in 을 거친다. 그래서 하나하나 hivemux 것으로 적히고 (mark_typed. UserPromptSubmit 훅이 읽어 사용자의 것으로
여기지 않는다), 칸에 hivemux mod 가 있으면 그것으로, 쳐 넣을 때는 같은 조심스러운 방식으로 보낸다. 전에는 세 벌이
있었고, 그중 하나는 긴 글 바로 뒤에 Enter 를 눌렀다. Claude Code 는 그것을 붙여넣기로 받아 Enter 가 줄바꿈이 되고
프롬프트가 보내지지 않은 채 남았다.
"""
import contextlib, fcntl, hashlib, os, re, shutil, subprocess, time
import hivemux_ident

TMUX = shutil.which("tmux") or "/opt/homebrew/bin/tmux"
HERE = os.path.dirname(os.path.realpath(__file__))
PASTED_RE = re.compile(r"</?pasted_content\b[^>]*>")
TYPE_LOCK_WAIT = 60       # seconds a typer waits for the pane's turn / 칸의 차례를 기다리는 초
TYPED_KEEP = 600        # seconds a typed prompt is waited for / 친 프롬프트를 기다리는 초


def tmux(*a):
    sock = os.environ.get("HIVEMUX_SOCKET")     # bin/hm's own server, when set
    return subprocess.run([TMUX, *(("-L", sock) if sock else ()), *a], capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, errors="replace").stdout


# ── keys into a pane: the only raw send-keys in bin/ (tests/test_send_keys_one_path.py) ──
SHELLS = re.compile(r"^-?(zsh|bash|fish|sh|dash|tcsh|ksh|login)$")


def pane_kind(pane):
    """(pane id, "shell" | "claude"), or ("", "") when the pane is gone. claude: any program, not a shell"""
    pid, _, cmd = tmux("display", "-p", "-t", pane, "#{pane_id} #{pane_current_command}").strip().partition(" ")
    if not pid.startswith("%"):
        return "", ""
    return pid, "shell" if SHELLS.match(cmd) else "claude"


def send(pane, *keys, to, literal=False, wait=None):
    """Send keys to pane only if it is what they are meant for; True when sent.
    to: shell (a command typed into a Claude, even a starting one, becomes a message), claude (a prompt typed
    into a shell runs as a command), any (a key the person pressed, passed on).
    A pane scrolled back is in copy mode, where keys are copy mode's own ("g" opened "(goto line)"): it is let
    out in the same tmux call, by `if -F` (`-X cancel` errors on a pane in no mode and drops the rest of the
    call). shell waits up to `wait` s (default 5) for a new pane's shell to come up"""
    if wait is None:
        wait = 5.0 if to == "shell" else 0.0
    end = time.time() + wait
    while True:
        pid, kind = pane_kind(pane)
        if pid and to in ("any", kind):
            break
        if time.time() >= end:
            return False
        time.sleep(0.1)
    rest = (";", "send-keys", "-t", pid, *(("-l",) if literal else ()), *keys) if keys else ()   # no keys: only out of copy mode
    tmux("if", "-F", "-t", pid, "#{pane_in_mode}", f"send-keys -t {pid} -X cancel", *rest)
    return True


# ── whose prompt: hivemux writes down what it types before typing it / 누구의 프롬프트: hivemux 는 칠 것을 먼저 적는다 ──
def typed_key(text):
    """The start of a prompt with Claude Code's paste wrapper and the spacing taken out: what the hook passes is
    cut at 400 bytes, so only the start is compared
    Claude Code 의 붙여넣기 감싸개와 띄어쓰기를 뺀 프롬프트의 앞부분: 훅이 넘기는 것은 400 바이트에서 잘리니 앞만 비교한다"""
    t = "".join(PASTED_RE.sub(" ", text).split())[:60]
    return hashlib.sha1(t.encode("utf-8", "replace")).hexdigest()[:12] if t else ""


def mark_typed(pane, text):
    """Write down on the pane that hivemux is about to type text / hivemux 가 text 를 치려 한다고 칸에 적는다"""
    k, now = typed_key(text), int(time.time())
    if not k or not pane:
        return
    old = [e for e in tmux("show", "-pqv", "-t", pane, "@hivemux-typed").split()
           if e.partition(":")[0].isdigit() and now - int(e.partition(":")[0]) < TYPED_KEEP]
    tmux("set", "-p", "-t", pane, "@hivemux-typed", " ".join(old[-7:] + [f"{now}:{k}"]))


def was_typed(pane, text):
    """The prompt is one hivemux typed: true once, the mark taken off / hivemux 가 친 프롬프트다: 한 번 참, 표시는 지운다"""
    k, now = typed_key(text), int(time.time())
    marks = tmux("show", "-pqv", "-t", pane, "@hivemux-typed").split()
    hit = next((e for e in marks if e.endswith(":" + k) and e.partition(":")[0].isdigit()
                and now - int(e.partition(":")[0]) < TYPED_KEEP), None) if k else None
    if hit:
        marks.remove(hit)
        tmux("set", "-p", "-t", pane, "@hivemux-typed", " ".join(marks))
    return bool(hit)


# ── the pane / 칸 ──
def prompt_text(pane):
    """What stands in Claude's prompt box (its dim suggestion left out), or None when no prompt line is on the screen. Only the
    first screen line of a long text: enough to tell whose it is / 입력창에 쓰여 있는 글 (흐린 추천은 뺀다). 입력창이 안 보이면 None"""
    lines = [l for l in tmux("capture-pane", "-e", "-p", "-t", pane).splitlines() if l.strip()]
    for line in reversed(lines[-12:]):
        t = re.sub(r"\x1b\[[0-9;]*m", "", line).strip()
        if t.startswith("❯"):
            rest = re.sub(r"\x1b\[2m.*?(\x1b\[(0|22)?m|$)", "", line.split("❯", 1)[1])
            return re.sub(r"\x1b\[[0-9;]*m", "", rest).replace("\xa0", " ").strip()
    return None


def prompt_free(pane):
    """Claude's prompt is empty (or shows its placeholder): typing there clobbers nothing
    Claude 입력창이 비었다 (또는 안내 문구만): 거기 쳐도 덮어쓰는 것이 없다"""
    # dim text there is Claude's suggestion of what to say next, not a draft: it goes away as you type
    # 거기 흐린 글은 다음에 할 말을 Claude 가 추천한 것이지 쓰다 만 글이 아니다: 치기 시작하면 사라진다
    rest = prompt_text(pane)
    return rest is not None and (not rest or rest.startswith('Try "'))


def wait_free(pane, most=3.0):
    """Wait (up to most seconds) for the prompt to come back empty after a turn; True once it has. In place of a
    fixed sleep, which was too short on a busy Mac and needlessly long on an idle one
    턴 뒤 입력창이 비어 돌아오기를 기다린다 (많아야 most 초). 돌아오면 True. 고정된 sleep 대신: 바쁜 맥에서는 너무
    짧았고 한가한 맥에서는 쓸데없이 길었다"""
    end = time.time() + most
    while True:
        if prompt_free(pane):
            return True
        if time.time() >= end:
            return False
        time.sleep(0.2)


def on_screen(pane):
    """The pane's window is shown on some screen (someone may be typing there) / 칸의 창이 어느 화면에 보인다 (거기서 치는 사람이 있을 수 있다)"""
    win = tmux("display", "-p", "-t", pane, "#{window_id}").strip()
    return bool(win) and win in tmux("list-clients", "-F", "#{window_id}").split()


def lock_dir():
    """A fixed, owner-only folder (not TMPDIR, which differs between a hook, a runner and a shell) / 고정된 내 것뿐인 폴더"""
    d = f"/tmp/hivemux-type-{os.getuid()}"
    os.makedirs(d, mode=0o700, exist_ok=True)
    st = os.lstat(d)
    if st.st_uid != os.getuid() or not os.path.isdir(d) or os.path.islink(d):
        raise OSError(f"{d} is not ours")
    os.chmod(d, 0o700)
    return d


@contextlib.contextmanager
def pane_lock(pane, wait=None):
    """One typer at a time per pane (every caller goes through type_in): two typers' text came out as one line
    ("/rename n1" and a message). Yields True with the lock, False when it did not come within wait seconds
    칸마다 한 번에 하나만 친다 (모든 호출이 type_in 을 거친다): 둘이 치면 한 줄로 섞였다. 잠그면 True, wait 초 안에 못 잠그면 False"""
    d = lock_dir()
    sock = (tmux("display", "-p", "-t", pane, "#{socket_path}").strip() or os.environ.get("TMUX", "").partition(",")[0]
            or os.environ.get("HIVEMUX_SOCKET", ""))       # the server's own socket: the same for every caller
    name = hashlib.sha1(f"{sock}\0{pane}".encode("utf-8", "replace")).hexdigest()[:20]
    fd = os.open(os.path.join(d, name + ".lock"), os.O_CREAT | os.O_RDWR, 0o600)
    end = time.time() + (TYPE_LOCK_WAIT if wait is None else wait)
    got = False
    try:
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                got = True
                break
            except OSError:
                if time.time() >= end:
                    break
                time.sleep(0.1)
        yield got
    finally:
        if got:
            fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def type_in(pane, text, attach=False, offscreen=False, free=False):
    """Have the pane's Claude take text as a prompt; True when it went in.
    Through hivemux's mod when the pane has it: it runs the text once the turn under way is done, and what the
    person is typing stays. Else typed: never into an open dialog (it would land there as an answer), with free only
    into an empty prompt, and with offscreen only while no screen shows the pane; on one line (a newline would send what comes
    before it), Enter after a pause (a long burst is taken as a paste, and an Enter right behind it is a new line),
    and once more if the text is still there. attach: the text has @file mentions to attach, which the mod's
    prompt does not do, so it is always typed (hivemux sends those right after a /clear, into an empty prompt)
    칸의 Claude 가 text 를 프롬프트로 받게 한다. 들어갔으면 True.
    칸에 hivemux mod 가 있으면 그것으로: 하던 턴이 끝나면 실행하고, 사람이 쓰던 글은 그대로다. 없으면 쳐 넣는다: 입력창이
    대화창에는 치지 않고 (대답으로 들어간다), free 면 입력창이 빌 때만, offscreen 이면 어느 화면에도 안 보일 때만. 한 줄로 (줄바꿈은 그 앞까지
    보낸다), 잠깐 쉬고 Enter (한꺼번에 들어온 긴 글은 붙여넣기로 받고, 바로 뒤 Enter 는 줄바꿈이다), 글이 그대로면 한 번
    더. attach: 붙일 @파일 언급이 있다. mod 의 프롬프트는 붙이지 않으니 늘 쳐 넣는다 (hivemux 는 그것을 /clear 직후 빈
    입력창에 보낸다)"""
    with pane_lock(pane) as got:
        return got and _type_in(pane, text, attach, offscreen, free)


def bg_counts(bg):
    """(subagents, shells) from the @claude_bg text "A S" / 배경 일 개수"""
    return tuple(([int(x) for x in str(bg).split() if x.isdigit()] + [0, 0])[:2])


def turn_state(state, bg):
    """"run" with no subagent and only background shells left is "shell": the turn is over (one rule for panes() and typing)"""
    agents, shells = bg_counts(bg)
    return "shell" if state == "run" and not agents and shells > 0 else state


def _type_in(pane, text, attach, offscreen, free):
    if hivemux_ident.stale_context():
        return False                    # this process outlived its tmux server: the pane id may be another team's now / 낡은 서버의 칸 번호는 치지 않는다
    mark_typed(pane, text)
    if not attach:
        rc = subprocess.run([os.path.join(HERE, "hivemux-mod"), "send", pane, text],
                            stdin=subprocess.DEVNULL, capture_output=True).returncode
        if rc == 0:
            return True
        if rc == 3:
            return False
        if rc == 2:     # waits in the mod's file; typing it too would send it twice / 파일에서 기다린다, 치면 두 번 간다
            return False
    st = tmux("show", "-pqv", "-t", pane, "@claude_state").strip()
    if st == "wait" or (offscreen and on_screen(pane)):
        return False
    # free = only into an idle Claude: text typed while it works goes into Claude Code's own queue (handled twice, and Esc
    # pulls it into the prompt box). It waits in hivemux's inbox instead / free 는 쉬는 Claude 에게만: 일하는 중에 친 글은 Claude
    # Code 의 줄에 들어간다. 그 대신 받은편지함에서 기다린다
    if free and st == "run":
        st = turn_state(st, tmux("show", "-pqv", "-t", pane, "@claude_bg"))
    if free and st in ("run", "test"):
        return False
    if free and not prompt_free(pane):
        return False
    line = " ".join(text.split())
    if not send(pane, line, to="claude", literal=True):
        return False
    time.sleep(min(2.0, 0.4 + len(line) / 1500))
    send(pane, "Enter", to="claude")
    for _ in range(8):
        time.sleep(0.5)
        if prompt_free(pane):
            return True
    send(pane, "Enter", to="claude")
    time.sleep(0.5)
    return prompt_free(pane)


if __name__ == "__main__":
    # for shell scripts (bin/hivemux-rename): exit 0 when it went in / is free
    # 셸 스크립트용 (bin/hivemux-rename): 들어갔으면 / 비었으면 0 으로 끝난다
    #   python3 hivemux_type.py type-in <pane> <text> [--free] [--offscreen]
    #   python3 hivemux_type.py prompt-free <pane>
    #   python3 hivemux_type.py wait-free <pane> <seconds>
    #   python3 hivemux_type.py key <text>         prints typed_key(text)
    #   python3 hivemux_type.py send <pane> shell|claude|any [-l] [key...]   no key: only leave copy mode; exit 3: not the expected pane
    import sys
    a = sys.argv[1:]
    if len(a) >= 3 and a[0] == "type-in":
        sys.exit(0 if type_in(a[1], a[2], free="--free" in a[3:], offscreen="--offscreen" in a[3:]) else 1)
    if len(a) == 2 and a[0] == "prompt-free":
        sys.exit(0 if prompt_free(a[1]) else 1)
    if len(a) == 3 and a[0] == "wait-free":
        sys.exit(0 if wait_free(a[1], float(a[2])) else 1)
    if len(a) >= 3 and a[0] == "send" and a[2] in ("shell", "claude", "any"):
        lit = a[3:4] == ["-l"]
        with pane_lock(a[1]) as got:       # keys wait for a typer in type_in (its own send() is in-process, no lock)
            sys.exit(0 if got and send(a[1], *a[3 + lit:], to=a[2], literal=lit) else 3)
    if len(a) == 2 and a[0] == "key":
        print(typed_key(a[1]))
        sys.exit(0)
    sys.exit(2)

#!/usr/bin/env python3
"""Which tmux screens are attached from another computer: told by the screen's own process, not by a list that can go stale.

A screen (tmux client) from another Mac runs under sshd (or mosh-server). bin/hivemux-attach used to write the screens' names in
@hivemux-remote-clients / @hivemux-remote-from, and a name outlived its screen (a detach that never ran): the next screen to get the
same /dev/ttysNNN, this Mac's own terminal, was taken for the other Mac's, and the bee office opened on the other Mac.
This asks the processes: `remote_names()` is what the rest of hivemux uses, `sync()` rewrites the two options to match (the status
line reads them), run when a screen attaches or leaves.
다른 컴퓨터에서 붙은 tmux 화면이 무엇인지 그 화면의 프로세스로 안다. 낡을 수 있는 목록으로 알지 않는다.
다른 Mac 의 화면 (tmux client) 은 sshd (또는 mosh-server) 밑에서 돈다. bin/hivemux-attach 가 화면 이름을 @hivemux-remote-clients /
@hivemux-remote-from 에 적었는데, 화면이 사라진 뒤에도 이름이 남았다 (돌지 않은 분리). 같은 /dev/ttysNNN 을 받은 다음 화면, 이 Mac 의
터미널이 다른 Mac 의 것으로 여겨져서 벌 사무실이 다른 Mac 에서 열렸다.
여기서는 프로세스에 묻는다: `remote_names()` 는 hivemux 의 다른 곳이 쓰고, `sync()` 는 두 옵션을 그에 맞게 다시 쓴다 (상태줄이 읽는다).
화면이 붙거나 떠날 때 돈다."""
import os
import subprocess
import sys

TMUX = os.environ.get("TMUX_BIN") or "/opt/homebrew/bin/tmux"
if not os.path.exists(TMUX):
    TMUX = "tmux"
REMOTE_PARENTS = ("sshd", "sshd-session", "sshd-auth", "mosh-server")


def tmux(*a):
    try:
        return subprocess.run([TMUX, *a], capture_output=True, text=True, timeout=5, stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def _procs():
    """{pid: (ppid, command name)} of every process, one ps call / 모든 프로세스 {pid: (ppid, 이름)}, ps 한 번"""
    try:
        out = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,comm="], capture_output=True, text=True, errors="replace", timeout=5,
                             stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    table = {}
    for ln in out.splitlines():
        f = ln.split(None, 2)
        if len(f) == 3 and f[0].isdigit() and f[1].isdigit():
            table[int(f[0])] = (int(f[1]), os.path.basename(f[2].strip()))
    return table


def is_remote_pid(pid, table):
    """The process runs under sshd or mosh-server / 프로세스가 sshd 나 mosh-server 밑에서 돈다"""
    for _ in range(24):
        ent = table.get(pid)
        if not ent:
            return False
        if ent[1] in REMOTE_PARENTS or ent[1].startswith("sshd"):
            return True
        pid = ent[0]
        if pid <= 1:
            return False
    return False


def clients():
    """[(name, pid)] of the screens attached now / 지금 붙은 화면"""
    out = []
    for ln in tmux("list-clients", "-F", "#{client_name} #{client_pid}").splitlines():
        f = ln.split()
        if len(f) == 2 and f[1].isdigit():
            out.append((f[0], int(f[1])))
    return out


def reconcile(listed):
    """`listed`: the names the options hold. A screen attached now is remote when its process says so, whatever the list says;
    a name with no screen attached now stays as listed (nothing to ask)
    `listed`: 옵션에 적힌 이름. 지금 붙은 화면은 목록과 상관없이 프로세스가 말하는 대로. 지금 붙어 있지 않은 이름은 적힌 대로 (물을 것이 없다)"""
    live = clients()
    table = _procs() if live else {}
    if not table:
        return set(listed)
    names = {n for n, _ in live}
    remote = {n for n, pid in live if is_remote_pid(pid, table)}
    return (set(listed) - names) | remote


def remote_names():
    """The screens attached now from another computer, from the processes (the options' names do not decide)
    지금 다른 컴퓨터에서 붙은 화면, 프로세스로 (옵션의 이름이 정하지 않는다)"""
    live = clients()
    table = _procs() if live else {}
    if not table:
        return set()
    return {n for n, pid in live if is_remote_pid(pid, table)}


def mac_of(pid):
    """The Mac a screen came from, told by its own process: hivemux connect sets HIVEMUX_FROM in the environment it starts"""
    try:
        out = subprocess.run(["ps", "eww", "-p", str(pid)], capture_output=True, text=True, errors="replace", timeout=5, stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    for w in out.split():
        if w.startswith("HIVEMUX_FROM="):
            return w[len("HIVEMUX_FROM="):]
    return ""


def sync():
    """Make @hivemux-remote-clients and @hivemux-remote-from match the screens attached now. A name with no screen yet stays (the
    attach noted it just before it attached); a remote screen with no Mac noted gets the one its own process says, else the one
    Mac the other lines name
    두 옵션을 지금 붙은 화면에 맞춘다. 아직 화면이 없는 이름은 남긴다 (붙기 직전에 적었다). Mac 이름이 없는 원격 화면은 자기 프로세스가
    말하는 Mac, 없으면 다른 줄이 가리키는 Mac 이 하나뿐일 때 그것을 받는다"""
    live = clients()
    remote = remote_names()
    names = {n for n, _ in live}
    old_from = [l.split(" ", 1) for l in tmux("show", "-gqv", "@hivemux-remote-from").splitlines() if " " in l]
    keep = [(c, m) for c, m in old_from if c in remote or c not in names]
    have = {c for c, _ in keep}
    macs = {m for _, m in keep} or {m for c, m in old_from}
    pids = dict(live)
    for c in sorted(remote - have):
        m = mac_of(pids.get(c, 0)) or (next(iter(macs)) if len(macs) == 1 else "")
        if m:
            keep.append((c, m))
    want_clients = " " + " ".join(sorted(remote)) + " " if remote else ""
    want_from = "\n".join(f"{c} {m}" for c, m in keep)
    if tmux("show", "-gqv", "@hivemux-remote-clients").strip() != want_clients.strip():
        tmux("set", "-g", "@hivemux-remote-clients", want_clients)
    if tmux("show", "-gqv", "@hivemux-remote-from").strip() != want_from.strip():
        tmux("set", "-g", "@hivemux-remote-from", want_from)
    return remote


if __name__ == "__main__":
    if sys.argv[1:2] == ["sync"]:
        sync()
    elif sys.argv[1:2] == ["list"]:
        print("\n".join(sorted(remote_names())))
    else:
        print("usage: hivemux_clients.py sync|list", file=sys.stderr)
        sys.exit(2)

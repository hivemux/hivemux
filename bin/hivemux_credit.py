"""An API key account's credit as this computer sees it: its ledger <data>/sdk/cost/<account>.tsv, one line each
API 키 계정의 크레딧, 이 컴퓨터가 보는 만큼: 장부 <data>/sdk/cost/<계정>.tsv, 한 줄에 하나

  <epoch>\t<USD>\t<conversation>   a paid answer (bin/hivemux-sdk) / 돈이 든 답
  <epoch>\treset\t-                the credit ran out (a call refused on credit) / 크레딧 소진 (크레딧 때문에 거절된 호출)
  <epoch>\ttopup\t-                usable again after running out (the account screen's free check) / 소진 뒤 다시 쓸 수 있음

Recharged = the first topup or paid answer after the last run-out; the count starts there. There is no API for the
balance itself (a normal key cannot read it), so only what this computer spent is shown.
충전 = 마지막 소진 뒤 첫 topup 이나 돈이 든 답. 거기서부터 센다. 남은 금액 자체는 API 로 알 수 없어 (보통 키로는 못 읽는다)
이 컴퓨터가 쓴 것만 보인다."""
import os
import time

def costs():
    """Read each time: tests and callers set XDG_DATA_HOME after this was imported / 매번 읽는다"""
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "hivemux", "sdk", "cost")


def path(acc):
    return os.path.join(costs(), f"{acc}.tsv")


def _last_kind(acc):
    """What the ledger's last line is: "reset", "topup", "cost" or "" (none) / 장부 마지막 줄의 종류"""
    try:
        with open(path(acc), "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 200))
            last = (f.read().decode(errors="replace").strip().splitlines() or [""])[-1].split("\t")
    except OSError:
        return ""
    if len(last) < 2:
        return ""
    return last[1] if last[1] in ("reset", "topup") else "cost"


def _write(acc, line):
    try:
        os.makedirs(costs(), exist_ok=True)
        with open(path(acc), "a") as f:
            f.write(line)
    except OSError:
        pass


def add(acc, cost, sid):
    """A paid answer / 돈이 든 답"""
    if acc and cost > 0:
        _write(acc, f"{int(time.time())}\t{cost:.6f}\t{sid or '-'}\n")


def ran_out(acc):
    """A call was refused on credit; once per running out / 크레딧 때문에 거절됐다. 소진마다 한 번"""
    if acc and _last_kind(acc) != "reset":
        _write(acc, f"{int(time.time())}\treset\t-\n")


def usable(acc):
    """The free check says the key works: after a run-out that is the recharge / 무료 확인에서 키가 된다: 소진 뒤면 충전"""
    if acc and _last_kind(acc) == "reset":
        _write(acc, f"{int(time.time())}\ttopup\t-\n")


_cache = {}


def read(acc):
    """{"spent": USD since recharged (or since the ledger began), "since": when recharged or None, "start": the ledger's
    first line, "out": when it ran out if not recharged since, else None, "last": the last paid answer} or None
    (no ledger). Read again only when the file changed / 파일이 바뀌었을 때만 다시 읽는다"""
    try:
        st = os.stat(path(acc))
    except OSError:
        return None
    sig = (path(acc), st.st_size, st.st_mtime_ns)
    got = _cache.get(acc)
    if got and got[0] == sig:
        return got[1]
    r = {"spent": 0.0, "since": None, "start": None, "out": None, "last": None}
    try:
        with open(path(acc)) as f:
            for ln in f:
                parts = ln.rstrip("\n").split("\t")
                if len(parts) < 2 or not parts[0].isdigit():
                    continue
                t = int(parts[0])
                if r["start"] is None:
                    r["start"] = t
                if parts[1] == "reset":
                    r.update(spent=0.0, since=None, out=t)
                    continue
                if parts[1] == "topup":
                    if r["out"] is not None:
                        r.update(since=t, out=None)
                    continue
                try:
                    c = float(parts[1])
                except ValueError:
                    continue
                if r["out"] is not None:        # the first paid answer after a run-out: recharged / 소진 뒤 첫 답: 충전됨
                    r.update(since=t, out=None)
                r["spent"] += c
                r["last"] = t
    except OSError:
        return None
    _cache[acc] = (sig, r)
    return r


def day(t):
    return time.strftime("%m-%d", time.localtime(t))


def words(acc, tr):
    """What the account screen and the SDK status line say of it: "소진 12-19", "충전 확인 12-07 · 이 컴퓨터 $241.30",
    "12-01 부터 이 컴퓨터 $3.20"; "" with no ledger. tr(ko, en) picks the language"""
    r = read(acc)
    if not r:
        return ""
    if r["out"] is not None:
        return tr(f"소진 {day(r['out'])}", f"ran out {day(r['out'])}")
    if r["since"] is not None:
        # the day this computer saw it usable again, not the day it was paid / 이 컴퓨터가 다시 된 것을 본 날, 결제한 날이 아님
        return tr(f"충전 확인 {day(r['since'])} · 이 컴퓨터 ${r['spent']:.2f}", f"topped up (seen {day(r['since'])}) · this computer ${r['spent']:.2f}")
    return tr(f"{day(r['start'])} 부터 이 컴퓨터 ${r['spent']:.2f}", f"on this computer since {day(r['start'])} ${r['spent']:.2f}")

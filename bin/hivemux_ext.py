"""Pages of installed extensions for a project (bin/hivemux: extensions). Each hivemux-<name> is asked
"hivemux-<name> page <project folder>" and answers with lines of label<TAB>address, an address on this
computer only (http://127.0.0.1:<port>/ or http://localhost:<port>/). The team page shows a tab for each that
opens it. An extension that is slow, missing, failing or answers something else adds nothing.
"""
import os
import re
import signal
import subprocess
import time

WAIT = 2.0          # seconds the extensions get to answer, all together
MAX = 5             # pages in all
LOCAL = re.compile(r"^http://(127\.0\.0\.1|localhost):(\d{1,5})/\S*$")


def parse(out):
    """An extension's answer -> [(label, address)]; lines that are not label<TAB>local address are left out"""
    got = []
    for ln in out.splitlines():
        f = ln.split("\t")
        if len(f) != 2:
            continue
        label = "".join(c for c in f[0] if c.isprintable()).strip()[:40]
        url = f[1].strip()
        m = LOCAL.match(url)
        if label and m and 1 <= int(m.group(2)) <= 65535:
            got.append((label, url))
    return got


def pages(folder, wait=WAIT):
    """[(label, address)] the installed extensions give for project folder `folder`; whatever goes wrong gives []"""
    here = os.path.dirname(os.path.realpath(__file__))
    try:
        found = subprocess.run([os.path.join(here, "hivemux"), "extensions"], capture_output=True, text=True,
                               timeout=wait, stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    env = dict(os.environ, HIVEMUX_BIN=here)
    procs = []
    for ln in found.splitlines():
        path = ln.partition("\t")[2]
        if path:
            try:
                procs.append(subprocess.Popen([path, "page", folder], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                              stdin=subprocess.DEVNULL, text=True, env=env, start_new_session=True))
            except OSError:
                pass
    end, got = time.time() + wait, []
    for p in procs:
        try:
            out, _ = p.communicate(timeout=max(0.05, end - time.time()))
        except subprocess.TimeoutExpired:
            # its whole session: a child of it could keep the answer open
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
            p.communicate()
            continue
        if p.returncode == 0:
            got += parse(out)
    return got[:MAX]

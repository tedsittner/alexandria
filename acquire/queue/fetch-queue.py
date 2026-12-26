#!/usr/bin/env python3
"""The fetch queue: runs by itself in WSL, downloads what queue.txt lists, copies it to the Pi, and waits for more.

    python3 fetch-queue.py run        # keep going until stopped (start-fetch-queue.ps1 starts it hidden from Windows)
    python3 fetch-queue.py once       # one pass, then finish
    python3 fetch-queue.py status     # what is done, waiting or stuck
    python3 fetch-queue.py stop       # finish the item in hand, then stop
    python3 fetch-queue.py retry ID   # try a stuck item again

Every 10 minutes it pulls this branch of the repo (fast-forward only, and only if nothing here is edited), so a new line
in queue.txt starts by itself. If GitHub can't be reached or its key is locked, it goes on without pulling. Each item is
fetched by additions/additions-fetch.py, with all its rules (robots.txt, spacing, checks). An item that fails is tried
again after 1, 4, 12 and 24 hours, then marked stuck. An item that needs files saved by hand is looked at again when
something new appears in a Downloads folder. New files are copied to the Pi with additions-push.sh and the catalog is
rebuilt with site-push.sh, which is given no keyboard, so it can't remove pages.

It waits, and downloads nothing, while the workbench drive is not mounted or has under 100 GB free. It deletes nothing.
State and log: work/fetch-queue/ on the workbench.
"""
import argparse, fcntl, glob, json, os, re, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "catalog"))
import sitecfg as S

ADD = os.path.join(REPO, "acquire", "additions")
Q = os.path.join(S.WORKBENCH, "work", "fetch-queue")
NEW_LIST = os.path.join(S.WORKBENCH, "work", "additions", "new-files.txt")
STATE, LOG, STOP, LOCK = (os.path.join(Q, n) for n in ("state.json", "log.txt", "stop", "lock"))
EVERY = 600
RETRY_H = [1, 4, 12, 24]
MIN_FREE = 100e9
# run after an item is fetched, to make the thing that goes on the Pi; prints nothing the queue needs
BUILD = {"factbook": (["python3", os.path.join(ADD, "factbook_zim.py")], "reference/factbook/theworldfactbook_en_all_2026-02.zim")}


def queue():
    out = []
    with open(os.path.join(HERE, "queue.txt"), encoding="utf-8") as f:
        lines = f.readlines()
    for ln in lines:
        w = ln.split("#")[0].split()
        if w:
            out.append((w[0], set(w[1:])))
    return out


def load():
    try:
        return json.load(open(STATE))
    except (OSError, ValueError):
        return {}


def save(st):
    with open(STATE + ".tmp", "w") as f:
        json.dump(st, f, indent=1)
    os.replace(STATE + ".tmp", STATE)


def log(msg):
    line = time.strftime("%Y-%m-%d %H:%M  ") + msg
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def call(cmd, **kw):
    """Run a command with its output going to the log. -> exit code"""
    with open(LOG, "a") as f:
        return subprocess.call(cmd, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, **kw)


def mounted():
    return os.path.isfile(os.path.join(S.WORKBENCH, ".alexandria-workbench"))


def free():
    v = os.statvfs(S.WORKBENCH)
    return v.f_bavail * v.f_frsize


def downloads():
    """A fingerprint of the Downloads folders, to notice files saved by hand."""
    sig = []
    for d in (S.DELIVERY + "/Downloads", S.WIN_HOME + "/Downloads"):
        for p in glob.glob(glob.escape(d) + "/*"):
            if re.search(r"\.(pdf|zip|gz)$", p, re.I):
                try:
                    sig.append("%s:%d" % (os.path.basename(p), os.path.getsize(p)))
                except OSError:
                    pass
    return "|".join(sorted(sig))


def due(rec, flags, now, hour, dl):
    """Should this item be tried now?"""
    s = rec.get("state")
    if s in ("done", "stuck"):
        return False
    if s == "by hand":
        return rec.get("downloads") != dl
    if "night" in flags and 7 <= hour < 23:
        return False
    return now >= rec.get("next", 0)


def settle(rec, rep, now, dl):
    """Update an item's record from additions-fetch.py's report ({problems, by_hand}, or None if it crashed)."""
    probs = ["the fetch script stopped early (see the log)"] if rep is None else rep["problems"]
    hand = [] if rep is None else rep["by_hand"]
    rec.update(at=time.strftime("%Y-%m-%d %H:%M", time.localtime(now)), problems=probs, by_hand=hand, downloads=dl)
    if probs:
        n = rec["fails"] = rec.get("fails", 0) + 1
        if n > len(RETRY_H):
            rec["state"] = "stuck"
        else:
            rec["state"], rec["next"] = "retry", now + RETRY_H[n - 1] * 3600
    else:
        rec["state"], rec["fails"] = ("by hand" if hand else "done"), 0
    return rec


_pull_err = [""]


def pull():
    """Pull this branch; True if anything changed."""
    git = ["git", "-C", REPO]
    out = lambda *a: subprocess.run(git + list(a), capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip()
    if out("status", "--porcelain", "--untracked-files=no"):
        return False
    before = out("rev-parse", "HEAD")
    # never wait for a passphrase nobody can see: with the GitHub key locked, the pull fails and the downloads go on
    ssh = (out("config", "core.sshCommand") or "ssh") + " -o BatchMode=yes -o ConnectTimeout=15"
    try:
        r = subprocess.run(git + ["pull", "--ff-only", "--quiet"], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           timeout=120, env=dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_SSH_COMMAND=ssh))
        err = r.stderr.strip().split("\n")[0] if r.returncode else ""
    except subprocess.TimeoutExpired:
        err = "timed out"
    if err != _pull_err[0]:                              # say it once, not every 10 minutes
        log("can't pull from GitHub, going on with the queue as it is: " + err if err else "pulling from GitHub works again")
        _pull_err[0] = err
    return out("rev-parse", "HEAD") != before


def pi_address():
    ps = "[System.Net.Dns]::GetHostAddresses('%s') | ? AddressFamily -eq 'InterNetwork' | select -First 1 -Expand IPAddressToString" % S.MDNS_NAME
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    ip = r.stdout.strip()
    return ip if re.fullmatch(r"[\d.]+", ip) else ""


def push(st):
    files = sorted(open(NEW_LIST).read().split("\n")) if os.path.exists(NEW_LIST) else []
    sig = "%d:%s" % (len(files), hash_of(files))
    if not any(files) or st.get("_pushed") == sig or time.time() < st.get("_push_next", 0):
        return
    ip = pi_address() if S.SOURCE else ""
    if not S.SOURCE:                                     # or the catalog on the Pi would get placeholder places
        log("new files are ready, but this copy of the repo can't find site.local.env, so nothing is sent to the Pi")
    elif not ip:
        log("new files are ready, but the Pi can't be found on the network; will try again in an hour")
    elif call(["bash", os.path.join(ADD, "additions-push.sh"), ip]) != 0:
        log("copying to the Pi didn't finish (see above); will try again in an hour")
    elif call(["bash", os.path.join(REPO, "catalog", "site-push.sh")]) != 0:
        log("the files are on the Pi, but the catalog wasn't rebuilt (see above); will try again in an hour")
    else:
        st["_pushed"] = sig
        log("new files are on the Pi, checked, and in the catalog")
        save(st)
        return
    st["_push_next"] = time.time() + 3600
    save(st)


def hash_of(files):
    import hashlib
    return hashlib.sha256("\n".join(files).encode()).hexdigest()[:16]


def one_pass(st):
    for item, flags in queue():
        if os.path.exists(STOP):
            return
        rec = st.setdefault(item, {})
        dl = downloads()
        if not due(rec, flags, time.time(), time.localtime().tm_hour, dl):
            continue
        if not mounted() or free() < MIN_FREE:
            log("waiting: the workbench drive isn't mounted or is nearly full")
            return
        log("== %s" % item)
        rep_file = os.path.join(Q, "report.json")
        if os.path.exists(rep_file):
            os.remove(rep_file)
        rc = call(["python3", "-u", os.path.join(ADD, "additions-fetch.py"), "--only", item, "--report", rep_file])
        try:
            rep = json.load(open(rep_file))[item] if rc == 0 else None
        except (OSError, ValueError, KeyError):
            rep = None
        if rep is not None and item in BUILD and not rep["problems"]:
            cmd, made = BUILD[item]
            if call(cmd) != 0 or not os.path.exists(os.path.join(S.STAGING, made)):
                rep["problems"] = ["downloaded, but building it failed (see the log)"]
            else:
                have = open(NEW_LIST).read().split("\n") if os.path.exists(NEW_LIST) else []
                if made not in have:
                    with open(NEW_LIST, "a") as f:
                        f.write(made + "\n")
        settle(rec, rep, time.time(), dl)
        save(st)
        log("   %s: %s%s" % (item, rec["state"], "".join("\n      - " + p for p in rec["problems"])
                             + "".join("\n      - by hand: %s  %s" % (n, u) for n, u in rec["by_hand"])))
    push(st)


def status():
    st = load()
    try:
        with open(LOCK) as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print("Queue: not running")
    except BlockingIOError:
        print("Queue: running")
    except OSError:
        print("Queue: never started")
    for item, flags in queue():
        r = st.get(item, {})
        s = r.get("state", "waiting" + (" for tonight" if "night" in flags else ""))
        print("  %-12s %-20s %s" % (item, s, r.get("at", "")))
        for p in r.get("problems", []):
            print("      - " + p)
        for n, u in r.get("by_hand", []):
            print("      - save by hand: %s\n        %s" % (n, u))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["run", "once", "status", "stop", "retry"])
    ap.add_argument("item", nargs="?")
    a = ap.parse_args()
    while not mounted():
        if a.cmd != "run":
            sys.exit("STOP: the workbench drive isn't mounted at %s" % S.WORKBENCH)
        time.sleep(EVERY)
    os.makedirs(Q, exist_ok=True)
    if a.cmd == "status":
        return status()
    if a.cmd == "stop":
        open(STOP, "w").close()
        print("It will stop after the item in hand.")
        return
    if a.cmd == "retry":
        if a.item not in [i for i, _ in queue()]:
            sys.exit("STOP: name an item from queue.txt")
        open(os.path.join(Q, "retry-" + a.item), "w").close()      # the running queue owns state.json; leave it a note
        print("%s will be tried again on the next pass." % a.item)
        return
    lock = open(LOCK, "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit("The fetch queue is already running.")
    if os.path.exists(STOP):
        os.remove(STOP)
    log("fetch queue started")
    while True:
        if mounted():
            try:
                if a.cmd == "run" and pull():
                    log("the repo changed; restarting with the new queue")
                    lock.close()
                    os.execv(sys.executable, [sys.executable] + sys.argv)
                st = load()
                for n in glob.glob(os.path.join(Q, "retry-*")):
                    st.pop(os.path.basename(n)[6:], None)
                    os.remove(n)
                one_pass(st)
            except Exception as e:                       # a bad pass must not end the queue
                log("this pass stopped: %s: %s" % (type(e).__name__, e))
        if a.cmd == "once" or os.path.exists(STOP):
            break
        for _ in range(EVERY // 10):
            if mounted() and os.path.exists(STOP):
                break
            time.sleep(10)
    log("fetch queue stopped")


if __name__ == "__main__":
    main()

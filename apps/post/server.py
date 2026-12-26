#!/usr/bin/env python3
"""Alexandria household mail and calendar (APP-18). Python standard library only.

Offline messages and a calendar between the household's own accounts. Nothing here talks to the internet.
Standalone for now: served at /mail/ and not yet linked from the library pages (2 Nov 2026).

  service   post.service, user 'post', 127.0.0.1:8096 (POST_PORT)
  data      POST_DATA (default /srv/library/_system/post): post.sqlite and files/ (photo attachments)
  nginx     /mail/ (pages) and /api/post/ (data, live updates) -> this service; X-Forwarded-Proto must be passed,
            because signing in is only allowed over https (a PIN sent over the open library WiFi is readable).

Accounts and devices
  * At most MAX_USERS accounts (10). Created by an admin on the Admin tab, or from the command line:
        python3 server.py adduser USERNAME "Display name" [--admin]      (asks for the PIN)
        python3 server.py resetpin USERNAME
        python3 server.py list
  * A device (tablet, phone) gets a long-lived random cookie the first time someone signs in on it. An admin can
    give the device an owner: it then opens as that person, but locked until the PIN is entered.
  * Idle lock: after LOCK_IDLE seconds without use, the PIN is needed again. Anyone else who signs in on an owned
    device is 'borrowing' it: after BORROW_IDLE idle, or on Done, it goes back to the owner (locked).
  * 5 wrong PINs lock sign-in for 5 minutes, doubling up to an hour. Wrong PINs are counted per account and per
    device: each device Mail already knows (it has signed in before) has its own count, and all unknown devices
    share one. So a stranger on the open library WiFi guessing at an account can lock out other strangers, but
    not the household's own tablets. One PIN is checked at a time, so a burst of guesses can't outrun the count.
  * New PINs are 6 to 12 digits (older 4- and 5-digit PINs keep working until they are changed).

Storage limits (photos): FILE_MAX per photo, USER_QUOTA per person, TOTAL_QUOTA for everything, and no photo is
accepted while the library partition has less than MIN_FREE free. The page shrinks photos before sending them.
"""
import datetime as dt
import getpass
import hashlib
import hmac
import json
import os
import queue
import secrets
import sqlite3
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

PORT = int(os.environ.get("POST_PORT", "8096"))
DATA = os.environ.get("POST_DATA", "/srv/library/_system/post")
WEB = os.environ.get("POST_WEB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "web"))
ALLOW_HTTP = os.environ.get("POST_ALLOW_HTTP") == "1"   # tests only: allow sign-in without https

MAX_USERS = 10
LOCK_IDLE = int(os.environ.get("POST_LOCK_IDLE", 15 * 60))
BORROW_IDLE = int(os.environ.get("POST_BORROW_IDLE", 10 * 60))
FILE_MAX = 8 * 1024 * 1024
USER_QUOTA = 1024 ** 3
TOTAL_QUOTA = 10 * 1024 ** 3
MIN_FREE = int(os.environ.get("POST_MIN_FREE", 50 * 1024 ** 3))
COLORS = ["#6db3d9", "#90b56f", "#e2654f", "#b48ad9", "#5fc4b0", "#d98ab4", "#8aa0d9", "#d98f5f", "#a3c9e8", "#c7d36b"]   # gold is the Household calendar
COOKIE = "alx_dev"

DB_PATH = os.path.join(DATA, "post.sqlite")
FILES = os.path.join(DATA, "files")
WLOCK = threading.RLock()
SIGNIN_LOCK = threading.Lock()   # one PIN check at a time: the wrong-PIN count can't be outrun by a burst
PIN_MIN = 6                       # for new PINs; sign-in still takes the 4-digit PINs set before 13 Nov 2026

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
  color TEXT NOT NULL, pin TEXT NOT NULL, admin INTEGER NOT NULL DEFAULT 0, disabled INTEGER NOT NULL DEFAULT 0,
  fails INTEGER NOT NULL DEFAULT 0, lock_until REAL NOT NULL DEFAULT 0, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS devices(id INTEGER PRIMARY KEY, token TEXT UNIQUE NOT NULL, name TEXT NOT NULL DEFAULT '',
  owner INTEGER, active INTEGER, last_active REAL NOT NULL DEFAULT 0, created REAL NOT NULL, seen REAL NOT NULL,
  agent TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS threads(id INTEGER PRIMARY KEY, subject TEXT NOT NULL, created REAL NOT NULL,
  updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS members(thread INTEGER NOT NULL, user INTEGER NOT NULL, read_upto INTEGER NOT NULL DEFAULT 0,
  hidden INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(thread, user));
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, thread INTEGER NOT NULL, sender INTEGER NOT NULL,
  body TEXT NOT NULL, created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS messages_thread ON messages(thread, id);
CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY, owner INTEGER NOT NULL, message INTEGER, mime TEXT NOT NULL,
  bytes INTEGER NOT NULL, created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS files_message ON files(message);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, cal INTEGER NOT NULL, title TEXT NOT NULL,
  start TEXT NOT NULL, end TEXT NOT NULL, allday INTEGER NOT NULL DEFAULT 0, repeat TEXT NOT NULL DEFAULT '',
  until TEXT NOT NULL DEFAULT '', remind INTEGER NOT NULL DEFAULT -1, place TEXT NOT NULL DEFAULT '',
  notes TEXT NOT NULL DEFAULT '', created_by INTEGER NOT NULL, updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS dismissed(user INTEGER NOT NULL, event INTEGER NOT NULL, occ TEXT NOT NULL,
  PRIMARY KEY(user, event, occ));
CREATE TABLE IF NOT EXISTS signin_fails(user INTEGER NOT NULL, device INTEGER NOT NULL, fails INTEGER NOT NULL DEFAULT 0,
  lock_until REAL NOT NULL DEFAULT 0, PRIMARY KEY(user, device));
"""


# ---------------------------------------------------------------- storage

def db():
    c = sqlite3.connect(DB_PATH, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c


def init_db():
    os.makedirs(FILES, exist_ok=True)
    with WLOCK:
        c = db()
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA)
        c.close()


def hash_pin(pin, salt=None):
    salt = salt or secrets.token_bytes(16)
    h = hashlib.scrypt(pin.encode(), salt=salt, n=2 ** 14, r=8, p=1, maxmem=64 * 1024 * 1024, dklen=32)
    return "scrypt$%s$%s" % (salt.hex(), h.hex())


def check_pin(pin, stored):
    try:
        _, salt, h = stored.split("$")
        return hmac.compare_digest(hash_pin(pin, bytes.fromhex(salt)), stored)
    except Exception:
        return False


def valid_pin(pin):
    """For a NEW pin. ASCII digits only (str.isdigit also accepts other scripts' digits)."""
    return isinstance(pin, str) and pin.isascii() and pin.isdigit() and PIN_MIN <= len(pin) <= 12


PIN_RULE = "A PIN is %d to 12 digits." % PIN_MIN


def tok_hash(t):
    return hashlib.sha256(t.encode()).hexdigest()


def disk_free():
    try:
        s = os.statvfs(DATA)
        return s.f_bavail * s.f_frsize
    except OSError:
        return 0


def file_path(fid):
    return os.path.join(FILES, "%d.bin" % fid)


# ---------------------------------------------------------------- live updates (Server-Sent Events)

class Hub:
    def __init__(self):
        self.lock = threading.Lock()
        self.subs = {}   # user id -> set of queues

    def sub(self, uid):
        q = queue.Queue(maxsize=50)
        with self.lock:
            self.subs.setdefault(uid, set()).add(q)
        return q

    def unsub(self, uid, q):
        with self.lock:
            self.subs.get(uid, set()).discard(q)

    def send(self, uids, kind):
        with self.lock:
            qs = [q for u in uids for q in self.subs.get(u, ())]
        for q in qs:
            try:
                q.put_nowait(kind)
            except queue.Full:
                pass


HUB = Hub()


def all_user_ids(c):
    return [r[0] for r in c.execute("SELECT id FROM users")]


# ---------------------------------------------------------------- calendar repeats

def parse_dt(s):
    return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M")


def fmt_dt(d):
    return d.strftime("%Y-%m-%dT%H:%M")


def add_months(d, n):
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    try:
        return d.replace(year=y, month=m)
    except ValueError:
        return None   # e.g. the 31st in a 30-day month: skipped, as most calendars do


def occurrences(ev, lo, hi):
    """Starts of an event's occurrences that overlap [lo, hi) (naive local datetimes)."""
    start, end = parse_dt(ev["start"]), parse_dt(ev["end"])
    length = end - start
    rep = ev["repeat"]
    until = parse_dt(ev["until"] + "T23:59") if ev["until"] else None
    out = []
    if not rep:
        if start < hi and start + length >= lo:
            out.append(start)
        return out
    i = 0
    if rep in ("daily", "weekly"):
        step = dt.timedelta(days=1 if rep == "daily" else 7)
        if lo - length > start:   # jump close to the window
            i = max(0, int((lo - length - start) / step) - 1)
    elif rep == "monthly" and lo > start:
        i = max(0, (lo.year - start.year) * 12 + lo.month - start.month - 2)
    elif rep == "yearly" and lo > start:
        i = max(0, lo.year - start.year - 1)
    for _ in range(3000):
        if rep in ("daily", "weekly"):
            s = start + step * i
        elif rep == "monthly":
            s = add_months(start, i)
        else:
            s = add_months(start, 12 * i)
        i += 1
        if s is None:
            continue
        if s >= hi or (until and s > until):
            break
        if s + length >= lo:
            out.append(s)
    return out


# ---------------------------------------------------------------- request handling

class Fail(Exception):
    def __init__(self, code, msg, **extra):
        super().__init__(msg)
        self.code, self.msg, self.extra = code, msg, extra


def now():
    return time.time()


def public_user(r):
    return {"id": r["id"], "name": r["name"], "color": r["color"], "username": r["username"],
            "admin": bool(r["admin"])}


def device_state(c, dev):
    """Applies the borrow and idle rules to a device row; returns (active user row or None, locked, borrowed)."""
    if dev is None:
        return None, False, False
    t = now()
    active, owner, last = dev["active"], dev["owner"], dev["last_active"]
    if active and owner and active != owner and t - last > BORROW_IDLE:
        active = owner
        last = 0
        with WLOCK:
            c.execute("UPDATE devices SET active=?, last_active=0 WHERE id=?", (owner, dev["id"]))
    if not active and owner:
        active = owner
    user = None
    if active:
        user = c.execute("SELECT * FROM users WHERE id=? AND disabled=0", (active,)).fetchone()
    if user is None:
        return None, False, False
    locked = t - last > LOCK_IDLE
    borrowed = bool(owner) and user["id"] != owner
    return user, locked, borrowed


class Handler(BaseHTTPRequestHandler):
    server_version = "AlexandriaPost/1"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        if os.environ.get("POST_LOG"):
            sys.stderr.write("post: " + fmt % args + "\n")

    # ---- plumbing
    def https(self):
        return ALLOW_HTTP or self.headers.get("X-Forwarded-Proto", "") == "https"

    def cookie_token(self):
        raw = self.headers.get("Cookie", "")
        for part in raw.split(";"):
            k, _, v = part.strip().partition("=")
            if k == COOKIE and v:
                return v
        return None

    def device(self, c):
        t = self.cookie_token()
        if not t:
            return None
        d = c.execute("SELECT * FROM devices WHERE token=?", (tok_hash(t),)).fetchone()
        if d is not None and now() - d["seen"] > 300:
            with WLOCK:
                c.execute("UPDATE devices SET seen=? WHERE id=?", (now(), d["id"]))
        return d

    def send_json(self, obj, code=200, headers=()):
        body = json.dumps(obj, separators=(",", ":")).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def notify(self, uids, kind):
        self._notes.append((list(uids), kind))   # sent once the change is saved (see route)

    def drain(self):
        """A request body nobody read would be taken for the start of the next request on this connection."""
        if self._body_read or self.command != "POST":
            return
        n = int(self.headers.get("Content-Length") or 0)
        if 0 < n <= 256 * 1024:
            self.rfile.read(n)
        elif n:
            self.close_connection = True
        self._body_read = True

    def read_body(self, limit):
        n = int(self.headers.get("Content-Length") or 0)
        self._body_read = n <= limit
        if n > limit:
            self.close_connection = True
            raise Fail(413, "That is too big (the limit is %d MB)." % (limit // (1024 * 1024)))
        return self.rfile.read(n) if n else b""

    def json_body(self):
        try:
            return json.loads(self.read_body(256 * 1024) or b"{}")
        except ValueError:
            raise Fail(400, "Bad request.")

    def need_user(self, c, admin=False):
        dev = self.device(c)
        user, locked, _ = device_state(c, dev)
        if user is None:
            raise Fail(401, "Sign in first.", signin=True)
        if locked:
            raise Fail(401, "Locked. Enter the PIN.", locked=True)
        if admin and not user["admin"]:
            raise Fail(403, "Only an admin can do that.")
        return dev, user

    # ---- dispatch
    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def route(self, method):
        self._body_read = False
        u = urlparse(self.path)
        path, q = u.path, {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if path in ("/mail", "/calendar", "/calendar/"):
                return self.redirect("/mail/" + ("#calendar" if path.startswith("/calendar") else ""))
            if path.startswith("/mail/"):
                return self.static(path[len("/mail/"):] or "index.html")
            if not path.startswith("/api/post/"):
                raise Fail(404, "Not found.")
            name = path[len("/api/post/"):]
            if method == "POST" and self.headers.get("X-Alx") != "1":
                raise Fail(403, "Missing request header.")   # simple guard against forms posted from other pages
            fn = getattr(self, ("api_" + name.replace("/", "_")).lower(), None)
            if fn is None or getattr(fn, "method", "GET") != method:
                raise Fail(404, "Not found.")
            if name == "stream":
                return fn(q)
            c = db()
            self._notes = []
            try:
                with c:
                    res = fn(c, q)
            finally:
                c.close()
            for uids, kind in self._notes:
                HUB.send(uids, kind)
            self.drain()
            if isinstance(res, tuple):
                self.send_json(res[0], headers=res[1])
            elif res is not None:
                self.send_json(res)
        except Fail as e:
            self.drain()
            self.send_json(dict({"error": e.msg}, **e.extra), e.code)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:   # keep the service up; report plainly
            sys.stderr.write("post: error on %s: %r\n" % (path, e))
            try:
                self.send_json({"error": "Something went wrong on the Pi (%s)." % type(e).__name__}, 500)
            except Exception:
                pass

    def redirect(self, to):
        self.send_response(301)
        self.send_header("Location", to)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def static(self, rel):
        types = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}
        full = os.path.realpath(os.path.join(WEB, rel))
        if not full.startswith(os.path.realpath(WEB) + os.sep) or not os.path.isfile(full):
            raise Fail(404, "Not found.")
        with open(full, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", types.get(os.path.splitext(full)[1], "application/octet-stream"))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # ---------------------------------------------------------------- session API
    def api_state(self, c, q):
        dev = self.device(c)
        user, locked, borrowed = device_state(c, dev)
        people = [public_user(r) for r in c.execute("SELECT * FROM users WHERE disabled=0 ORDER BY name")]
        owner = None
        if dev is not None and dev["owner"]:
            r = c.execute("SELECT * FROM users WHERE id=?", (dev["owner"],)).fetchone()
            owner = public_user(r) if r else None
        idle = now() - dev["last_active"] if dev is not None else None
        return {"now": now(), "https": self.https(), "people": people,
                "user": public_user(user) if user else None, "locked": locked, "borrowed": borrowed,
                "device": {"id": dev["id"], "name": dev["name"], "owner": owner} if dev is not None else None,
                "idle": idle, "lock_idle": LOCK_IDLE, "borrow_idle": BORROW_IDLE, "setup": not people}

    def api_signin(self, c, q):
        b = self.json_body()
        if not self.https():
            raise Fail(403, "Sign in on the https address: https://alexandria.lan/mail/", https=True)
        uid, pin = b.get("user"), str(b.get("pin", ""))
        r = c.execute("SELECT * FROM users WHERE id=? AND disabled=0", (uid,)).fetchone()
        if r is None:
            raise Fail(400, "Pick a person.")
        with SIGNIN_LOCK:
            return self.signin_checked(c, r, pin)

    def signin_checked(self, c, r, pin):
        t = now()
        dev = self.device(c)
        bucket = dev["id"] if dev is not None else 0      # 0 = every device Mail doesn't know yet
        f = c.execute("SELECT fails, lock_until FROM signin_fails WHERE user=? AND device=?", (r["id"], bucket)).fetchone()
        fails, lock_until = (f["fails"], f["lock_until"]) if f else (0, 0)
        if lock_until > t:
            raise Fail(429, "Too many wrong PINs. Try again in %d min." % max(1, round((lock_until - t) / 60)))
        if not check_pin(pin, r["pin"]):
            fails += 1
            until = t + min(3600, 300 * 2 ** (fails - 5)) if fails >= 5 else 0
            with WLOCK:
                c.execute("INSERT OR REPLACE INTO signin_fails(user, device, fails, lock_until) VALUES (?,?,?,?)",
                          (r["id"], bucket, fails, until))
                c.commit()   # keep the count even though the request fails
            raise Fail(403, "Wrong PIN." + (" Locked for %d min." % ((until - t) // 60) if until else ""))
        headers = []
        with WLOCK:
            c.execute("DELETE FROM signin_fails WHERE user=? AND device=?", (r["id"], bucket))
            if dev is None:
                token = secrets.token_urlsafe(32)
                c.execute("INSERT INTO devices(token, created, seen, agent) VALUES (?,?,?,?)",
                          (tok_hash(token), t, t, (self.headers.get("User-Agent") or "")[:200]))
                dev = c.execute("SELECT * FROM devices WHERE token=?", (tok_hash(token),)).fetchone()
                secure = "" if ALLOW_HTTP else "; Secure"
                headers.append(("Set-Cookie", "%s=%s; Path=/; Max-Age=315360000; HttpOnly; SameSite=Strict%s"
                                % (COOKIE, token, secure)))
            c.execute("UPDATE devices SET active=?, last_active=? WHERE id=?", (r["id"], t, dev["id"]))
        return {"ok": True}, headers

    def api_touch(self, c, q):
        dev, user = self.need_user(c)
        with WLOCK:
            # only while still unlocked, so a touch racing a "Lock now" can't undo it
            c.execute("UPDATE devices SET last_active=? WHERE id=? AND last_active>?", (now(), dev["id"], now() - LOCK_IDLE))
        return {"ok": True}

    def api_lock(self, c, q):
        dev = self.device(c)
        if dev is not None:
            with WLOCK:
                c.execute("UPDATE devices SET last_active=0 WHERE id=?", (dev["id"],))
        return {"ok": True}

    def api_done(self, c, q):
        """Ends a borrowed session (back to the owner, locked) or signs out of an unowned device."""
        dev = self.device(c)
        if dev is not None:
            with WLOCK:
                c.execute("UPDATE devices SET active=?, last_active=0 WHERE id=?", (dev["owner"], dev["id"]))
        return {"ok": True}

    def api_whoami(self, c, q):
        """For other library pages later (game names, Ask Alex history): who is signed in on this device, if anyone."""
        user, locked, _ = device_state(c, self.device(c))
        return {"user": public_user(user) if user and not locked else None}

    # ---------------------------------------------------------------- mail
    def thread_row(self, c, t, uid):
        names = [r["name"] for r in c.execute(
            "SELECT u.name FROM members m JOIN users u ON u.id=m.user WHERE m.thread=? AND m.user<>? ORDER BY u.name",
            (t["thread"], uid))]
        last = c.execute("SELECT m.body, m.sender, u.name, (SELECT COUNT(*) FROM files f WHERE f.message=m.id) AS nf "
                         "FROM messages m JOIN users u ON u.id=m.sender WHERE m.thread=? ORDER BY m.id DESC LIMIT 1",
                         (t["thread"],)).fetchone()
        unread = c.execute("SELECT COUNT(*) FROM messages WHERE thread=? AND id>? AND sender<>?",
                           (t["thread"], t["read_upto"], uid)).fetchone()[0]
        snippet = ""
        if last:
            snippet = (last["body"] or ("Photo" if last["nf"] == 1 else "%d photos" % last["nf"]))[:140]
            if last["sender"] == uid:
                snippet = "You: " + snippet
        return {"id": t["thread"], "subject": t["subject"], "updated": t["updated"], "with": names,
                "snippet": snippet, "unread": unread}

    def api_mail_threads(self, c, q):
        dev, user = self.need_user(c)
        rows = c.execute("SELECT m.thread, m.read_upto, t.subject, t.updated FROM members m JOIN threads t "
                         "ON t.id=m.thread WHERE m.user=? AND m.hidden=0 ORDER BY t.updated DESC", (user["id"],))
        return {"threads": [self.thread_row(c, t, user["id"]) for t in rows.fetchall()],
                "usage": self.usage(c, user["id"])}

    def api_mail_thread(self, c, q):
        dev, user = self.need_user(c)
        tid = int(q.get("id", 0))
        m = c.execute("SELECT * FROM members WHERE thread=? AND user=?", (tid, user["id"])).fetchone()
        if m is None:
            raise Fail(404, "That conversation isn't yours.")
        t = c.execute("SELECT * FROM threads WHERE id=?", (tid,)).fetchone()
        members = [public_user(r) for r in c.execute(
            "SELECT u.* FROM members m JOIN users u ON u.id=m.user WHERE m.thread=? ORDER BY u.name", (tid,))]
        msgs = []
        for r in c.execute("SELECT * FROM messages WHERE thread=? ORDER BY id", (tid,)):
            files = [f["id"] for f in c.execute("SELECT id FROM files WHERE message=? ORDER BY id", (r["id"],))]
            msgs.append({"id": r["id"], "sender": r["sender"], "body": r["body"], "created": r["created"],
                         "files": files})
        if msgs and msgs[-1]["id"] > m["read_upto"]:
            with WLOCK:
                c.execute("UPDATE members SET read_upto=? WHERE thread=? AND user=?", (msgs[-1]["id"], tid, user["id"]))
            self.notify([user["id"]], "mail")
        return {"id": tid, "subject": t["subject"], "members": members, "messages": msgs,
                "read_upto": m["read_upto"]}

    def api_mail_send(self, c, q):
        dev, user = self.need_user(c)
        b = self.json_body()
        body = str(b.get("body", "")).strip()[:20000]
        fids = [int(x) for x in (b.get("files") or [])][:20]
        if not body and not fids:
            raise Fail(400, "Write something or add a photo.")
        t = now()
        with WLOCK:
            for fid in fids:
                f = c.execute("SELECT * FROM files WHERE id=?", (fid,)).fetchone()
                if f is None or f["owner"] != user["id"] or f["message"] is not None:
                    raise Fail(400, "A photo didn't finish sending; try adding it again.")
            if b.get("thread"):
                tid = int(b["thread"])
                if c.execute("SELECT 1 FROM members WHERE thread=? AND user=?", (tid, user["id"])).fetchone() is None:
                    raise Fail(404, "That conversation isn't yours.")
            else:
                valid = set(r[0] for r in c.execute("SELECT id FROM users WHERE disabled=0"))
                to = set(int(x) for x in (b.get("to") or []) if int(x) in valid) - {user["id"]}
                if not to:
                    raise Fail(400, "Pick who it's for.")
                subject = str(b.get("subject", "")).strip()[:200] or (body[:60] if body else "Photo")
                cur = c.execute("INSERT INTO threads(subject, created, updated) VALUES (?,?,?)", (subject, t, t))
                tid = cur.lastrowid
                for uid in to | {user["id"]}:
                    c.execute("INSERT INTO members(thread, user) VALUES (?,?)", (tid, uid))
            cur = c.execute("INSERT INTO messages(thread, sender, body, created) VALUES (?,?,?,?)",
                            (tid, user["id"], body, t))
            mid = cur.lastrowid
            for fid in fids:
                c.execute("UPDATE files SET message=? WHERE id=?", (mid, fid))
            c.execute("UPDATE threads SET updated=? WHERE id=?", (t, tid))
            c.execute("UPDATE members SET hidden=0 WHERE thread=?", (tid,))
            c.execute("UPDATE members SET read_upto=? WHERE thread=? AND user=?", (mid, tid, user["id"]))
            uids = [r[0] for r in c.execute("SELECT user FROM members WHERE thread=?", (tid,))]
        self.notify(uids, "mail")
        return {"ok": True, "thread": tid, "message": mid}

    def api_mail_hide(self, c, q):
        """Deletes a conversation from this person's list. Once everyone has deleted it, it and its photos are gone."""
        dev, user = self.need_user(c)
        tid = int(self.json_body().get("thread", 0))
        with WLOCK:
            c.execute("UPDATE members SET hidden=1 WHERE thread=? AND user=?", (tid, user["id"]))
            left = c.execute("SELECT COUNT(*) FROM members WHERE thread=? AND hidden=0", (tid,)).fetchone()[0]
            if left == 0:
                for f in c.execute("SELECT f.id FROM files f JOIN messages m ON m.id=f.message WHERE m.thread=?",
                                   (tid,)).fetchall():
                    try:
                        os.remove(file_path(f[0]))
                    except OSError:
                        pass
                    c.execute("DELETE FROM files WHERE id=?", (f[0],))
                c.execute("DELETE FROM messages WHERE thread=?", (tid,))
                c.execute("DELETE FROM members WHERE thread=?", (tid,))
                c.execute("DELETE FROM threads WHERE id=?", (tid,))
        self.notify([user["id"]], "mail")
        return {"ok": True}

    def usage(self, c, uid):
        mine = c.execute("SELECT COALESCE(SUM(bytes),0) FROM files WHERE owner=?", (uid,)).fetchone()[0]
        total = c.execute("SELECT COALESCE(SUM(bytes),0) FROM files").fetchone()[0]
        return {"mine": mine, "total": total, "user_quota": USER_QUOTA, "total_quota": TOTAL_QUOTA,
                "file_max": FILE_MAX, "free": disk_free(), "min_free": MIN_FREE}

    def api_mail_upload(self, c, q):
        dev, user = self.need_user(c)
        n = int(self.headers.get("Content-Length") or 0)
        if n > FILE_MAX:
            raise Fail(413, "That photo is over %d MB." % (FILE_MAX // (1024 * 1024)))
        data = self.read_body(FILE_MAX)    # read it first, so a refusal below still reaches the page
        u = self.usage(c, user["id"])
        if u["mine"] + n > USER_QUOTA:
            raise Fail(507, "Your photo space is full (1 GB). Delete some old conversations with photos to make room.")
        if u["total"] + n > TOTAL_QUOTA:
            raise Fail(507, "Mail's photo space is full (10 GB for everyone). Old conversations need deleting first.")
        if u["free"] - n < MIN_FREE:
            raise Fail(507, "The library drive is nearly full, so Mail isn't taking photos. Messages still work.")
        if data[:3] == b"\xff\xd8\xff":
            mime = "image/jpeg"
        elif data[:8] == b"\x89PNG\r\n\x1a\n":
            mime = "image/png"
        else:
            raise Fail(415, "Only photos (JPEG or PNG) can be attached.")
        with WLOCK:
            # tidy photos that were uploaded but never sent, after a day
            for f in c.execute("SELECT id FROM files WHERE message IS NULL AND created<?", (now() - 86400,)).fetchall():
                try:
                    os.remove(file_path(f[0]))
                except OSError:
                    pass
                c.execute("DELETE FROM files WHERE id=?", (f[0],))
            cur = c.execute("INSERT INTO files(owner, mime, bytes, created) VALUES (?,?,?,?)",
                            (user["id"], mime, len(data), now()))
            fid = cur.lastrowid
            tmp = file_path(fid) + ".tmp"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, file_path(fid))
        return {"id": fid, "bytes": len(data)}

    def api_mail_file(self, c, q):
        dev, user = self.need_user(c)
        f = c.execute("SELECT * FROM files WHERE id=?", (int(q.get("id", 0)),)).fetchone()
        ok = f is not None and (f["owner"] == user["id"] or c.execute(
            "SELECT 1 FROM messages m JOIN members b ON b.thread=m.thread WHERE m.id=? AND b.user=?",
            (f["message"], user["id"])).fetchone() is not None)
        if not ok:
            raise Fail(404, "Not found.")
        with open(file_path(f["id"]), "rb") as fh:
            data = fh.read()
        self.send_response(200)
        self.send_header("Content-Type", f["mime"])
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "private, max-age=31536000, immutable")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    # ---------------------------------------------------------------- calendar
    def visible_cals(self, uid):
        return (0, uid)

    def api_cal_events(self, c, q):
        dev, user = self.need_user(c)
        try:
            lo = dt.datetime.strptime(q["from"], "%Y-%m-%d")
            hi = dt.datetime.strptime(q["to"], "%Y-%m-%d")
        except (KeyError, ValueError):
            raise Fail(400, "Bad dates.")
        if (hi - lo).days > 400:
            raise Fail(400, "Ask for at most a year at a time.")
        out = []
        names = {r["id"]: r["name"] for r in c.execute("SELECT id, name FROM users")}
        for ev in c.execute("SELECT * FROM events WHERE cal IN (?,?)", self.visible_cals(user["id"])):
            length = parse_dt(ev["end"]) - parse_dt(ev["start"])
            for s in occurrences(ev, lo, hi):
                out.append({"id": ev["id"], "occ": fmt_dt(s), "end": fmt_dt(s + length), "title": ev["title"],
                            "cal": ev["cal"], "allday": bool(ev["allday"]), "repeat": ev["repeat"],
                            "until": ev["until"], "remind": ev["remind"], "place": ev["place"], "notes": ev["notes"],
                            "start": ev["start"], "series_end": ev["end"], "by": names.get(ev["created_by"], "")})
        out.sort(key=lambda e: (e["occ"], not e["allday"], e["title"]))
        return {"events": out, "today": dt.datetime.now().strftime("%Y-%m-%d")}

    def api_cal_save(self, c, q):
        dev, user = self.need_user(c)
        b = self.json_body()
        title = str(b.get("title", "")).strip()[:200]
        if not title:
            raise Fail(400, "Give it a title.")
        cal = 0 if b.get("cal") in (0, "0", "household") else user["id"]
        allday = bool(b.get("allday"))
        try:
            start = parse_dt(b["start"])
            end = parse_dt(b["end"])
        except (KeyError, ValueError):
            raise Fail(400, "Check the date and time.")
        if allday:
            start = start.replace(hour=0, minute=0)
            end = end.replace(hour=23, minute=59)
        if end < start:
            raise Fail(400, "It ends before it starts.")
        if (end - start).days > 60:
            raise Fail(400, "An event can last at most 60 days.")
        rep = b.get("repeat") or ""
        if rep not in ("", "daily", "weekly", "monthly", "yearly"):
            raise Fail(400, "Bad repeat.")
        until = str(b.get("until") or "")
        if until:
            try:
                dt.datetime.strptime(until, "%Y-%m-%d")
            except ValueError:
                raise Fail(400, "Check the repeat end date.")
        remind = int(b.get("remind", -1))
        if remind not in (-1, 0, 5, 10, 15, 30, 60, 120, 1440, 2880, 10080):
            remind = -1
        row = (cal, title, fmt_dt(start), fmt_dt(end), int(allday), rep, until, remind,
               str(b.get("place", ""))[:200], str(b.get("notes", ""))[:4000], now())
        with WLOCK:
            if b.get("id"):
                ev = c.execute("SELECT * FROM events WHERE id=?", (int(b["id"]),)).fetchone()
                if ev is None or ev["cal"] not in self.visible_cals(user["id"]):
                    raise Fail(404, "That event isn't on your calendars.")
                c.execute("UPDATE events SET cal=?, title=?, start=?, end=?, allday=?, repeat=?, until=?, remind=?, "
                          "place=?, notes=?, updated=? WHERE id=?", row + (ev["id"],))
                eid = ev["id"]
                c.execute("DELETE FROM dismissed WHERE event=?", (eid,))
            else:
                eid = c.execute("INSERT INTO events(cal, title, start, end, allday, repeat, until, remind, place, notes, "
                                "updated, created_by) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                                row + (user["id"],)).lastrowid
        self.notify(all_user_ids(c) if cal == 0 else [user["id"]], "cal")
        return {"ok": True, "id": eid}

    def api_cal_delete(self, c, q):
        dev, user = self.need_user(c)
        eid = int(self.json_body().get("id", 0))
        ev = c.execute("SELECT * FROM events WHERE id=?", (eid,)).fetchone()
        if ev is None or ev["cal"] not in self.visible_cals(user["id"]):
            raise Fail(404, "That event isn't on your calendars.")
        with WLOCK:
            c.execute("DELETE FROM events WHERE id=?", (eid,))
            c.execute("DELETE FROM dismissed WHERE event=?", (eid,))
        self.notify(all_user_ids(c) if ev["cal"] == 0 else [user["id"]], "cal")
        return {"ok": True}

    def api_cal_upcoming(self, c, q):
        """Reminders due now (shown in the page while it is open) and the next few events."""
        dev, user = self.need_user(c)
        t = dt.datetime.now().replace(second=0, microsecond=0)
        lo, hi = t - dt.timedelta(hours=12), t + dt.timedelta(days=8)
        gone = set((r["event"], r["occ"]) for r in c.execute("SELECT event, occ FROM dismissed WHERE user=?",
                                                             (user["id"],)))
        due, nxt = [], []
        for ev in c.execute("SELECT * FROM events WHERE cal IN (?,?)", self.visible_cals(user["id"])):
            for s in occurrences(ev, lo, hi):
                occ = fmt_dt(s)
                item = {"id": ev["id"], "occ": occ, "title": ev["title"], "allday": bool(ev["allday"]),
                        "cal": ev["cal"], "place": ev["place"]}
                if ev["remind"] >= 0 and (ev["id"], occ) not in gone:
                    at = s - dt.timedelta(minutes=ev["remind"])
                    if ev["allday"]:
                        at = s.replace(hour=8) - dt.timedelta(minutes=ev["remind"])   # all-day: from 8 AM
                    if at <= t <= s + dt.timedelta(hours=1 if not ev["allday"] else 16):
                        due.append(item)
                if s >= t.replace(hour=0, minute=0):
                    nxt.append(item)
        nxt.sort(key=lambda e: e["occ"])
        due.sort(key=lambda e: e["occ"])
        return {"due": due, "next": nxt[:6], "now": fmt_dt(t)}

    def api_cal_dismiss(self, c, q):
        dev, user = self.need_user(c)
        b = self.json_body()
        with WLOCK:
            c.execute("INSERT OR IGNORE INTO dismissed(user, event, occ) VALUES (?,?,?)",
                      (user["id"], int(b.get("id", 0)), str(b.get("occ", ""))[:16]))
        return {"ok": True}

    # ---------------------------------------------------------------- admin
    def api_admin_info(self, c, q):
        dev, user = self.need_user(c, admin=True)
        users = []
        for r in c.execute("SELECT * FROM users ORDER BY name"):
            d = public_user(r)
            d["disabled"] = bool(r["disabled"])
            d["bytes"] = c.execute("SELECT COALESCE(SUM(bytes),0) FROM files WHERE owner=?", (r["id"],)).fetchone()[0]
            users.append(d)
        devices = [{"id": d["id"], "name": d["name"], "owner": d["owner"], "seen": d["seen"], "agent": d["agent"],
                    "this": d["id"] == dev["id"]} for d in c.execute("SELECT * FROM devices ORDER BY seen DESC")]
        return {"users": users, "devices": devices, "usage": self.usage(c, user["id"]), "max_users": MAX_USERS}

    def api_admin_user(self, c, q):
        dev, me = self.need_user(c, admin=True)
        b = self.json_body()
        act = b.get("action")
        with WLOCK:
            if act == "add":
                n = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
                if n >= MAX_USERS:
                    raise Fail(400, "Mail allows at most %d people." % MAX_USERS)
                name = str(b.get("name", "")).strip()[:40]
                uname = "".join(ch for ch in name.lower() if ch.isalnum())[:20] or "user"
                base, k = uname, 2
                while c.execute("SELECT 1 FROM users WHERE username=?", (uname,)).fetchone():
                    uname, k = "%s%d" % (base, k), k + 1
                if not name:
                    raise Fail(400, "Give the person a name.")
                pin = str(b.get("pin", ""))
                if not valid_pin(pin):
                    raise Fail(400, PIN_RULE)
                used = set(r[0] for r in c.execute("SELECT color FROM users"))
                color = next((x for x in COLORS if x not in used), COLORS[n % len(COLORS)])
                c.execute("INSERT INTO users(username, name, color, pin, admin, created) VALUES (?,?,?,?,?,?)",
                          (uname, name, color, hash_pin(pin), int(bool(b.get("admin"))), now()))
                return {"ok": True}
            r = c.execute("SELECT * FROM users WHERE id=?", (int(b.get("id", 0)),)).fetchone()
            if r is None:
                raise Fail(404, "No such person.")
            if act == "pin":
                pin = str(b.get("pin", ""))
                if not valid_pin(pin):
                    raise Fail(400, PIN_RULE)
                c.execute("UPDATE users SET pin=?, fails=0, lock_until=0 WHERE id=?", (hash_pin(pin), r["id"]))
                c.execute("DELETE FROM signin_fails WHERE user=?", (r["id"],))
            elif act == "rename":
                name = str(b.get("name", "")).strip()[:40]
                if not name:
                    raise Fail(400, "Give the person a name.")
                c.execute("UPDATE users SET name=? WHERE id=?", (name, r["id"]))
            elif act in ("disable", "enable"):
                if r["id"] == me["id"]:
                    raise Fail(400, "You can't turn off your own account.")
                c.execute("UPDATE users SET disabled=? WHERE id=?", (int(act == "disable"), r["id"]))
            elif act in ("admin", "unadmin"):
                if r["id"] == me["id"] and act == "unadmin":
                    raise Fail(400, "You can't remove your own admin rights.")
                c.execute("UPDATE users SET admin=? WHERE id=?", (int(act == "admin"), r["id"]))
            else:
                raise Fail(400, "Unknown action.")
        return {"ok": True}

    def api_admin_device(self, c, q):
        dev, me = self.need_user(c, admin=True)
        b = self.json_body()
        d = c.execute("SELECT * FROM devices WHERE id=?", (int(b.get("id", 0)),)).fetchone()
        if d is None:
            raise Fail(404, "No such device.")
        with WLOCK:
            if b.get("forget"):
                if d["id"] == dev["id"]:
                    raise Fail(400, "Use another device to forget this one.")
                c.execute("DELETE FROM devices WHERE id=?", (d["id"],))
                c.execute("DELETE FROM signin_fails WHERE device=?", (d["id"],))
                return {"ok": True}
            if "name" in b:
                c.execute("UPDATE devices SET name=? WHERE id=?", (str(b["name"]).strip()[:40], d["id"]))
            if "owner" in b:
                owner = int(b["owner"] or 0) or None
                c.execute("UPDATE devices SET owner=? WHERE id=?", (owner, d["id"]))
        return {"ok": True}

    # ---------------------------------------------------------------- live updates
    def api_stream(self, q):
        c = db()
        try:
            with c:
                user, locked, _ = device_state(c, self.device(c))
        finally:
            c.close()
        if user is None or locked:
            return self.send_json({"error": "Locked."}, 401)
        sub = HUB.sub(user["id"])
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            self.wfile.write(b"retry: 5000\n\n")
            self.wfile.flush()
            started = time.time()
            while time.time() - started < 3600:
                try:
                    kind = sub.get(timeout=25)
                    self.wfile.write(("data: %s\n\n" % kind).encode())
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            HUB.unsub(user["id"], sub)


for _n, _m in [("signin", "POST"), ("touch", "POST"), ("lock", "POST"), ("done", "POST"), ("mail_send", "POST"),
               ("mail_hide", "POST"), ("mail_upload", "POST"), ("cal_save", "POST"), ("cal_delete", "POST"),
               ("cal_dismiss", "POST"), ("admin_user", "POST"), ("admin_device", "POST")]:
    getattr(Handler, "api_" + _n).method = _m


# ---------------------------------------------------------------- command line

def ask_pin():
    while True:
        a = getpass.getpass("PIN (%d-12 digits): " % PIN_MIN)
        if not valid_pin(a):
            print("  " + PIN_RULE)
            continue
        if getpass.getpass("Same PIN again: ") != a:
            print("  They didn't match.")
            continue
        return a


def cli(args):
    init_db()
    with WLOCK, db() as c:
        if args[0] == "list":
            rows = c.execute("SELECT * FROM users ORDER BY name").fetchall()
            if not rows:
                print("  No accounts yet.")
            for r in rows:
                print("  %-12s %-20s%s%s" % (r["username"], r["name"], "  admin" if r["admin"] else "",
                                            "  (turned off)" if r["disabled"] else ""))
            print("  %d device(s) known" % c.execute("SELECT COUNT(*) FROM devices").fetchone()[0])
        elif args[0] == "adduser" and len(args) >= 3:
            n = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            if n >= MAX_USERS:
                sys.exit("STOP: already %d accounts (the limit)." % n)
            uname = args[1].lower()
            if not uname.isalnum():
                sys.exit("STOP: the username is letters and digits only.")
            if c.execute("SELECT 1 FROM users WHERE username=?", (uname,)).fetchone():
                sys.exit("STOP: %s already exists (use resetpin)." % uname)
            pin = ask_pin()
            used = set(r[0] for r in c.execute("SELECT color FROM users"))
            color = next((x for x in COLORS if x not in used), COLORS[0])
            c.execute("INSERT INTO users(username, name, color, pin, admin, created) VALUES (?,?,?,?,?,?)",
                      (uname, args[2], color, hash_pin(pin), int("--admin" in args), now()))
            print("  Added %s (%s)%s." % (args[2], uname, ", admin" if "--admin" in args else ""))
        elif args[0] == "resetpin" and len(args) == 2:
            r = c.execute("SELECT * FROM users WHERE username=?", (args[1].lower(),)).fetchone()
            if r is None:
                sys.exit("STOP: no account %s." % args[1])
            c.execute("UPDATE users SET pin=?, fails=0, lock_until=0 WHERE id=?", (hash_pin(ask_pin()), r["id"]))
            c.execute("DELETE FROM signin_fails WHERE user=?", (r["id"],))
            print("  New PIN set for %s." % r["name"])
        else:
            sys.exit(__doc__)


def main():
    if len(sys.argv) > 1:
        return cli(sys.argv[1:])
    init_db()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    srv.daemon_threads = True
    print("Alexandria mail and calendar on 127.0.0.1:%d, data in %s" % (PORT, DATA), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()

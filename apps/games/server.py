#!/usr/bin/env python3
"""Alexandria game service: multiplayer games for the library's tablets.

Runs on the Pi as the 'games' system user (games.service), on 127.0.0.1:8094 behind nginx at /games/
(pages) and /api/games/ (data). Python standard library only.

The Pi keeps the true state of every game; tablets are screens. Each tablet follows its room through a
Server-Sent Events stream and sends moves as small POSTs. Rooms are saved to $GAMES_STATE/rooms.json
after every change, so a restart or power cut resumes games where they were.

  GET  /api/games/info                          the games on offer
  GET  /api/games/rooms                         open and running rooms (for the lobby)
  POST /api/games/rooms                         {game, name, mode: computer|people, level} -> {code, token, seat}
  GET  /api/games/room/<code>/events?token=     SSE: this tablet's view of the room on every change
  POST /api/games/room/<code>/<action>          sit | stand | bot | start | act | rematch | close
"""
import json, os, random, secrets, threading, time, traceback, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
import sys
sys.path.insert(0, HERE)
from rules import GAMES
from rules.howto import HOWTO
from rules import define as DEFINE

PORT = int(os.environ.get("GAMES_PORT", "8094"))
STATE_DIR = os.environ.get("GAMES_STATE", os.environ.get("STATE_DIRECTORY", os.path.join(HERE, "state")))
WEB = os.path.join(HERE, "web")
BOT_DELAY = float(os.environ.get("GAMES_BOT_DELAY", "0.8"))   # seconds, so tablets see each move land
OFFLINE_AFTER = 20          # seconds without a stream before a seat can be taken over
MAX_ROOMS = 40
CODE_LETTERS = "ACDEFGHJKMNPQRTUVWXY"   # no look-alikes (B/8, I/1, O/0, S/5, L, Z/2)

lock = threading.RLock()
changed = threading.Condition(lock)
rooms = {}                  # code -> room dict (JSON-safe)
online = {}                 # (code, token) -> number of open streams
last_seen = {}              # (code, token) -> time the last stream closed
rng = random.Random()


# ---------------------------------------------------------------- persistence
def save():
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = os.path.join(STATE_DIR, "rooms.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rooms, f)
    os.replace(tmp, os.path.join(STATE_DIR, "rooms.json"))


def load():
    p = os.path.join(STATE_DIR, "rooms.json")
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
        now = time.time()
        for code, r in data.items():
            if r.get("game") in GAMES:
                rooms[code] = r
                for s in r["seats"]:
                    if s.get("token"):
                        last_seen[(code, s["token"])] = now   # give tablets time to reconnect
    except FileNotFoundError:
        pass
    except Exception:
        traceback.print_exc()
        os.replace(p, p + ".bad-%d" % int(time.time()))


def touch(room):
    room["version"] += 1
    room["updated"] = time.time()
    save()
    changed.notify_all()


def tidy():
    """Drop finished or abandoned rooms: over and untouched for 6 h, anything untouched for 3 days."""
    now = time.time()
    for code in list(rooms):
        r = rooms[code]
        idle = now - r["updated"]
        nobody = not any(online.get((code, s.get("token")), 0) for s in r["seats"] if s.get("token"))
        if nobody and (idle > 3 * 86400 or (r["status"] != "playing" and idle > 6 * 3600)):
            del rooms[code]


# ---------------------------------------------------------------- rooms
def new_code():
    while True:
        c = "".join(rng.choice(CODE_LETTERS) for _ in range(4))
        if c not in rooms:
            return c


def clean_name(n):
    n = " ".join(str(n or "").split())[:20]
    return n or "Player"


def seat_of(room, token):
    if not token:
        return None
    for i, s in enumerate(room["seats"]):
        if s.get("token") == token:
            return i
    return None


def is_online(code, token):
    return online.get((code, token), 0) > 0


def seat_free_for_takeover(code, s):
    if s.get("bot") or not s.get("token"):
        return False
    if is_online(code, s["token"]):
        return False
    return time.time() - last_seen.get((code, s["token"]), 0) > OFFLINE_AFTER


def public_room(code, room, token=None):
    g = GAMES[room["game"]]
    seats = []
    for i, s in enumerate(room["seats"]):
        seats.append({"label": g.SEAT_NAMES[i] if i < len(g.SEAT_NAMES) else "Seat %d" % (i + 1),
                      "name": s.get("name"), "bot": s.get("bot"), "empty": not s.get("name"),
                      "online": bool(s.get("bot")) or is_online(code, s.get("token")),
                      "takeover": seat_free_for_takeover(code, s), "you": bool(token) and s.get("token") == token})
    return {"code": code, "game": room["game"], "title": g.TITLE, "status": room["status"], "seats": seats,
            "min": g.SEATS[0], "max": g.SEATS[1], "levels": g.LEVELS, "fill": getattr(g, "FILL_TO", 0), "assets": getattr(g, "ASSETS", []), "version": room["version"],
            "updated": room["updated"], "score": room.get("score", [])}


def room_view(code, token):
    room = rooms.get(code)
    if room is None:
        return {"gone": True}
    me = seat_of(room, token)
    v = {"room": public_room(code, room, token), "you": me, "now": time.time()}
    if room["state"] is not None:
        v["game"] = GAMES[room["game"]].view(room["state"], me)
    return v


def filled(room):
    return [s for s in room["seats"] if s.get("name")]


def begin(room, level=None):
    g = GAMES[room["game"]]
    fill = getattr(g, "FILL_TO", 0)
    if fill:
        lv = level or next((s["bot"] for s in room["seats"] if s.get("bot")), None) or "medium"
        for i in range(fill):
            if not room["seats"][i].get("name"):
                room["seats"][i] = {"name": "Computer", "bot": lv}
    n = len(filled(room))
    if n < g.SEATS[0]:
        raise ValueError("Every seat needs a player or the computer first.")
    room["seats"] = [s for s in room["seats"] if s.get("name")] + [{} for _ in range(len(room["seats"]) - n)]
    room["state"] = g.new(n, rng)
    room["status"] = "playing"


def record_result(room):
    g = GAMES[room["game"]]
    res = g.result(room["state"])
    if res and room["status"] == "playing":
        room["status"] = "over"
        score = room.setdefault("score", [0] * len(room["seats"]))
        while len(score) < len(room["seats"]):
            score.append(0)
        winners = res.get("winners")
        if winners is None:
            winners = [] if res.get("winner") is None else [res["winner"]]
        for w in winners:
            score[w] += 1


def create_room(body):
    g = GAMES.get(body.get("game"))
    if g is None:
        raise ValueError("Unknown game.")
    with lock:
        tidy()
        if len(rooms) >= MAX_ROOMS:
            # make room by dropping the longest-idle game nobody is looking at
            idle = [c for c, r in rooms.items()
                    if not any(online.get((c, s.get("token")), 0) for s in r["seats"] if s.get("token"))]
            if not idle:
                raise ValueError("Too many games open; close some from the lobby first.")
            del rooms[min(idle, key=lambda c: (rooms[c]["status"] == "playing", rooms[c]["updated"]))]
        code = new_code()
        token = secrets.token_hex(8)
        seats = [{} for _ in range(g.SEATS[1])]
        seats[0] = {"name": clean_name(body.get("name")), "token": token}
        last_seen[(code, token)] = time.time()
        room = {"game": g.ID, "status": "waiting", "seats": seats, "state": None, "version": 0,
                "created": time.time(), "updated": time.time(), "score": [0] * g.SEATS[1]}
        if body.get("mode") == "computer":
            level = body.get("level") if body.get("level") in g.LEVELS else g.LEVELS[0]
            for i in range(1, max(2, g.SEATS[0])):
                seats[i] = {"name": "Computer", "bot": level}
            begin(room, level)
        elif body.get("mode") == "solo" and g.SEATS[0] == 1:
            begin(room)
        rooms[code] = room
        touch(room)
        return {"code": code, "token": token, "seat": 0}


def room_action(code, action, body):
    with lock:
        room = rooms.get(code)
        if room is None:
            raise LookupError("That game has been closed.")
        g = GAMES[room["game"]]
        token = body.get("token") or ""
        me = seat_of(room, token)

        if action == "sit":
            i = body.get("seat")
            if not isinstance(i, int) or not 0 <= i < len(room["seats"]):
                raise ValueError("No such seat.")
            s = room["seats"][i]
            if me == i:
                return {"token": token, "seat": i}
            if room["status"] == "waiting":
                if s.get("name") and not s.get("bot"):
                    raise ValueError("Someone is already sitting there.")
                if me is not None:
                    room["seats"][me] = {}
            else:
                if me is not None:
                    raise ValueError("You already have a seat in this game.")
                if s.get("bot") or not seat_free_for_takeover(code, s):
                    raise ValueError("That seat is in use. A seat can be taken over once its tablet has been away for %d seconds." % OFFLINE_AFTER)
            token = token or secrets.token_hex(8)
            room["seats"][i] = {"name": clean_name(body.get("name")), "token": token}
            last_seen[(code, token)] = time.time()
            touch(room)
            return {"token": token, "seat": i}

        if action == "stand":
            if room["status"] != "waiting" or me is None:
                raise ValueError("You can only leave a seat before the game starts.")
            room["seats"][me] = {}
            touch(room)
            return {}

        if action == "bot":
            if room["status"] != "waiting":
                raise ValueError("The game has already started.")
            i = body.get("seat")
            if not isinstance(i, int) or not 0 <= i < len(room["seats"]):
                raise ValueError("No such seat.")
            s = room["seats"][i]
            if s.get("name") and not s.get("bot"):
                raise ValueError("Someone is sitting there.")
            level = body.get("level")
            room["seats"][i] = {"name": "Computer", "bot": level} if level in g.LEVELS else {}
            touch(room)
            return {}

        if action == "start":
            if room["status"] != "waiting":
                raise ValueError("The game has already started.")
            if me is None:
                raise ValueError("Take a seat first.")
            begin(room)
            touch(room)
            return {}

        if action == "act":
            if room["status"] != "playing":
                raise ValueError("The game isn't running.")
            if me is None:
                raise ValueError("You're watching this game, not playing.")
            a = body.get("action")
            if not isinstance(a, dict):
                raise ValueError("Bad action.")
            g.act(room["state"], me, a)
            record_result(room)
            touch(room)
            return {}

        if action == "rematch":
            if room["status"] != "over":
                raise ValueError("The game isn't over yet.")
            if me is None:
                raise ValueError("Only players can start a rematch.")
            n = len(filled(room))
            seats = room["seats"][:n]
            score = room.get("score", [0] * len(room["seats"]))[:n]
            # rotate seats so everyone gets a turn moving first
            room["seats"] = seats[1:] + seats[:1] + room["seats"][n:]
            room["score"] = score[1:] + score[:1] + room.get("score", [])[n:]
            room["state"] = g.new(n, rng)
            room["status"] = "playing"
            touch(room)
            return {}

        if action == "close":
            if me is None and any(is_online(code, s.get("token")) for s in room["seats"] if s.get("token")):
                raise ValueError("Players are still at this game.")
            del rooms[code]
            save()
            changed.notify_all()
            return {}

        raise ValueError("Unknown action.")


# ---------------------------------------------------------------- computer players
def needs(g, st):
    """Seats that must act now: several at once in games with simultaneous choices (cribbage discards)."""
    if hasattr(g, "waiting"):
        return g.waiting(st)
    t = g.turn(st)
    return [] if t is None else [t]


def run_timers():
    """Games with a clock (word-hunt rounds) define deadline(state) and tick(state). Fire any that are due;
    return how long to sleep before the next one."""
    now = time.time()
    nearest = 30.0
    for code, room in list(rooms.items()):
        g = GAMES[room["game"]]
        if room["status"] != "playing" or not hasattr(g, "deadline"):
            continue
        d = g.deadline(room["state"])
        if d is None:
            continue
        if d <= now:
            try:
                g.tick(room["state"])
                record_result(room)
            except Exception:
                traceback.print_exc()
            touch(room)
            nearest = 0.05
        else:
            nearest = min(nearest, d - now + 0.05)
    return max(0.05, nearest)


def bot_worker():
    while True:
        job = None
        with lock:
            while job is None:
                for code, room in rooms.items():
                    if room["status"] != "playing":
                        continue
                    g = GAMES[room["game"]]
                    for i, s in enumerate(room["seats"]):
                        if s.get("bot"):
                            # cheap check: is it this bot's turn, or is something waiting on its answer?
                            st = room["state"]
                            if i in needs(g, st) or (st.get("draw_offer") is not None and st["draw_offer"] != i):
                                snap = json.dumps(st, sort_keys=True)
                                job = (code, snap, i, s["bot"], json.loads(snap), g)
                                break
                    if job:
                        break
                if job is None:
                    changed.wait(run_timers())
        code, snap, seat, level, st, g = job
        t0 = time.time()
        delay = getattr(g, "BOT_DELAY", BOT_DELAY) if "GAMES_BOT_DELAY" not in os.environ else BOT_DELAY
        try:
            a = g.bot(st, seat, level, rng)
        except Exception:
            traceback.print_exc()
            a = None
        time.sleep(max(0.0, delay - (time.time() - t0)))
        with lock:
            room = rooms.get(code)
            if room is None or room["status"] != "playing" or json.dumps(room["state"], sort_keys=True) != snap:
                continue        # the game moved on while the computer was thinking
            if a is None:
                # nothing to do; wait for the next change rather than spinning
                changed.wait(run_timers())
                continue
            try:
                g.act(room["state"], seat, a)
                record_result(room)
            except Exception:
                traceback.print_exc()
            touch(room)


# ---------------------------------------------------------------- HTTP
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png"}
PAGES = {"/games/": "index.html", "/games/room/": "room.html"}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "alexandria-games"

    def log_message(self, fmt, *args):
        pass

    def send_json(self, obj, code=200):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_file(self, rel):
        path = os.path.normpath(os.path.join(WEB, rel))
        if not path.startswith(WEB + os.sep) or not os.path.isfile(path):
            return self.send_json({"error": "not found"}, 404)
        with open(path, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", TYPES.get(os.path.splitext(path)[1], "application/octet-stream"))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        q = urllib.parse.parse_qs(u.query)
        p = u.path
        if p in ("/games", "/games/room"):
            self.send_response(301)
            self.send_header("Location", p + "/")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if p in PAGES:
            return self.send_file(PAGES[p])
        if p.startswith("/games/static/"):
            return self.send_file(p[len("/games/static/"):])
        if p == "/api/games/info":
            return self.send_json({"games": [{"id": g.ID, "title": g.TITLE, "blurb": g.BLURB, "seats": g.SEATS, "fill": getattr(g, "FILL_TO", 0), "category": getattr(g, "CATEGORY", "board"),
                                              "seat_names": g.SEAT_NAMES, "levels": g.LEVELS} for g in GAMES.values()]})
        if p.startswith("/api/games/rules/"):
            gid = p.rsplit("/", 1)[1]
            if gid not in GAMES:
                return self.send_json({"error": "not found"}, 404)
            return self.send_json({"id": gid, "title": GAMES[gid].TITLE, "sections": HOWTO.get(gid, [])})
        if p == "/api/games/define":
            return self.send_json(DEFINE.define((q.get("w") or [""])[0]))
        if p == "/api/games/rooms":
            with lock:
                tidy()
                out = [public_room(c, r) for c, r in rooms.items()]
            out.sort(key=lambda r: (r["status"] == "over", -r["updated"]))
            return self.send_json({"rooms": out})
        parts = p.strip("/").split("/")
        if len(parts) == 5 and parts[:3] == ["api", "games", "room"] and parts[4] == "events":
            return self.stream(parts[3].upper(), (q.get("token") or [""])[0])
        self.send_json({"error": "not found"}, 404)

    def do_POST(self):
        p = urllib.parse.urlsplit(self.path).path
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 20000:
                return self.send_json({"error": "too big"}, 413)
            body = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(body, dict):
                raise ValueError("Bad request.")
            parts = p.strip("/").split("/")
            if p == "/api/games/rooms":
                return self.send_json(create_room(body))
            if len(parts) == 5 and parts[:3] == ["api", "games", "room"]:
                code = parts[3].upper()
                out = room_action(code, parts[4], body)
                with lock:
                    out["view"] = room_view(code, out.get("token") or body.get("token"))
                return self.send_json(out)
            self.send_json({"error": "not found"}, 404)
        except LookupError as e:
            self.send_json({"error": str(e).strip("'\"")}, 404)
        except ValueError as e:
            self.send_json({"error": str(e)}, 400)
        except Exception as e:
            traceback.print_exc()
            self.send_json({"error": "Something went wrong on the Pi: %s" % e}, 500)

    def stream(self, code, token):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        key = (code, token)
        with lock:
            room = rooms.get(code)
            if room is not None and seat_of(room, token) is not None:
                online[key] = online.get(key, 0) + 1
                touch(room)              # others see this tablet come online
            else:
                key = None
        sent = -1
        try:
            self.wfile.write(b"retry: 2000\n\n")
            self.wfile.flush()
            while True:
                with lock:
                    room = rooms.get(code)
                    if room is not None and room["version"] == sent:
                        changed.wait(5)
                        room = rooms.get(code)
                    if room is not None and room["version"] == sent:
                        msg = b": ping\n\n"
                    else:
                        v = room_view(code, token)
                        sent = room["version"] if room is not None else -2
                        msg = ("data: %s\n\n" % json.dumps(v)).encode()
                self.wfile.write(msg)
                self.wfile.flush()
                if room is None:
                    return
        except (BrokenPipeError, ConnectionResetError, TimeoutError, OSError):
            pass
        finally:
            if key is not None:
                with lock:
                    online[key] = max(0, online.get(key, 1) - 1)
                    last_seen[key] = time.time()
                    r = rooms.get(code)
                    if r is not None:
                        touch(r)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64


def main():
    load()
    threading.Thread(target=bot_worker, daemon=True).start()
    srv = Server(("127.0.0.1", PORT), Handler)
    print("alexandria games on 127.0.0.1:%d, %d room(s) restored, state in %s" % (PORT, len(rooms), STATE_DIR), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()

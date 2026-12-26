"""Dominoes, the draw game: double-six set, 2 to 4 players (the computer can take seats).

Deal 7 tiles each with two players, 5 each with three or four; the rest is the boneyard. The first hand is
opened by the highest double (or the highest tile if nobody has a double); later hands by the last winner.
On your turn play a tile that matches one open end of the line. If you can't, draw from the boneyard until
you can; if it's empty, pass. Play out your last tile and you score the pips left in everyone else's hands.
If nobody can play (blocked), the lowest hand wins and scores the others' pips less its own. First to 100.
Tiles are [a, b] with a <= b. The line is a list of [left, right] pips as laid, left to right.
"""
import random

ID = "dominoes"
CATEGORY = "tiles"
TITLE = "Dominoes"
BLURB = "The classic draw game with a double-six set: match the ends, empty your hand, first to 100."
SEATS = (2, 4)
SEAT_NAMES = ["Player 1", "Player 2", "Player 3", "Player 4"]
LEVELS = ["easy", "medium", "hard"]
BOT_DELAY = 0.6
TARGET = 100
_sys = random.SystemRandom()
ALL = [[a, b] for a in range(7) for b in range(a, 7)]


def pips(h):
    return sum(a + b for a, b in h)


def new(nseats, rng=random):
    st = {"n": nseats, "scores": [0] * nseats, "round": 0, "leader": None, "result": None, "draw_offer": None}
    deal(st)
    return st


def deal(st):
    n = st["n"]
    tiles = [list(t) for t in ALL]
    _sys.shuffle(tiles)
    k = 7 if n == 2 else 5
    st["hands"] = [sorted(tiles[i * k:(i + 1) * k]) for i in range(n)]
    st["bone"] = tiles[n * k:]
    st["line"] = []
    st["passes"] = 0
    st["phase"] = "play"
    st["ready"] = []
    st["summary"] = None
    st["last"] = None
    st["round"] += 1
    st["must"] = None
    if st["leader"] is None:
        # first hand: highest double, else highest tile; that tile must be played first
        best = None
        for s, h in enumerate(st["hands"]):
            for t in h:
                key = (t[0] == t[1], t[0] + t[1], t[1])
                if best is None or key > best[0]:
                    best = (key, s, t)
        st["turn"], st["must"] = best[1], best[2]
    else:
        st["turn"] = st["leader"]


def turn(st):
    return st["turn"] if st["phase"] == "play" and not st["result"] else None


def waiting(st):
    if st["result"]:
        return []
    if st["phase"] == "play":
        return [st["turn"]]
    return [s for s in range(st["n"]) if s not in st["ready"]]


def result(st):
    return st["result"]


def ends(st):
    return (st["line"][0][0], st["line"][-1][1]) if st["line"] else None


def options(st, s):
    """[(tile, end)] where end is 'L' or 'R' ('L' for the opening tile)."""
    h = st["hands"][s]
    if not st["line"]:
        if st["must"]:
            return [(st["must"], "L")] if st["must"] in h else []
        return [(t, "L") for t in h]
    l, r = ends(st)
    out = []
    for t in h:
        if l in t:
            out.append((t, "L"))
        if r in t and l != r:
            out.append((t, "R"))
    return out


def place(st, s, t, end):
    st["hands"][s].remove(t)
    if not st["line"]:
        st["line"] = [list(t)]
    elif end == "L":
        l = st["line"][0][0]
        st["line"].insert(0, [t[0], t[1]] if t[1] == l else [t[1], t[0]])
    else:
        r = st["line"][-1][1]
        st["line"].append([t[0], t[1]] if t[0] == r else [t[1], t[0]])
    st["must"] = None


def end_round(st, winner, blocked):
    n = st["n"]
    left = [pips(h) for h in st["hands"]]
    gain = [0] * n
    if winner is not None:
        others = sum(left[o] for o in range(n) if o != winner)
        gain[winner] = max(0, others - (left[winner] if blocked else 0))
        st["scores"][winner] += gain[winner]
        st["leader"] = winner
    st["phase"] = "summary"
    st["summary"] = {"winner": winner, "blocked": blocked, "left": left, "gain": gain, "hands": st["hands"]}
    best = max(st["scores"])
    if best >= TARGET:
        w = [i for i in range(n) if st["scores"][i] == best]
        st["result"] = {"winner": w[0] if len(w) == 1 else None, "winners": w, "totals": st["scores"],
                        "why": "%d points after %d hand%s" % (best, st["round"], "" if st["round"] == 1 else "s")}


def next_turn(st):
    st["turn"] = (st["turn"] + 1) % st["n"]


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    if kind == "ready":
        if st["phase"] != "summary":
            raise ValueError("The hand isn't over.")
        if seat not in st["ready"]:
            st["ready"].append(seat)
        if len(st["ready"]) == st["n"]:
            deal(st)
        return
    if st["phase"] != "play" or seat != st["turn"]:
        raise ValueError("It isn't your turn.")
    opts = options(st, seat)
    if kind == "play":
        t, e = a.get("tile"), a.get("end", "L")
        if isinstance(t, list) and len(t) == 2:
            t = sorted(t)
        if (t, e) not in opts:
            raise ValueError("That tile doesn't fit there.")
        place(st, seat, t, e)
        st["passes"] = 0
        st["last"] = {"seat": seat, "tile": t, "end": e}
        if not st["hands"][seat]:
            end_round(st, seat, False)
            return
        next_turn(st)
        return
    if kind == "draw":
        if opts:
            raise ValueError("You have a tile you can play.")
        if not st["bone"]:
            raise ValueError("The boneyard is empty: pass.")
        st["hands"][seat].append(st["bone"].pop())
        st["hands"][seat].sort()
        st["last"] = {"seat": seat, "drew": True}
        return
    if kind == "pass":
        if opts or st["bone"]:
            raise ValueError("You can still play or draw.")
        st["passes"] += 1
        st["last"] = {"seat": seat, "passed": True}
        if st["passes"] >= st["n"]:
            left = [pips(h) for h in st["hands"]]
            low = min(left)
            w = [i for i in range(st["n"]) if left[i] == low]
            end_round(st, w[0] if len(w) == 1 else None, True)
            return
        next_turn(st)
        return
    raise ValueError("Unknown action.")


def view(st, seat):
    v = {"n": st["n"], "phase": st["phase"], "turn": turn(st), "waiting": waiting(st), "line": st["line"], "ends": ends(st),
         "counts": [len(h) for h in st["hands"]], "bone": len(st["bone"]), "scores": st["scores"], "round": st["round"], "target": TARGET,
         "last": st["last"], "summary": st["summary"], "ready": st["ready"], "result": st["result"], "draw_offer": None}
    if seat is not None and seat < st["n"]:
        v["hand"] = st["hands"][seat]
        mine = st["phase"] == "play" and st["turn"] == seat
        v["opts"] = [[t, e] for t, e in options(st, seat)] if mine else []
        v["can_draw"] = mine and not v["opts"] and bool(st["bone"])
        v["can_pass"] = mine and not v["opts"] and not st["bone"]
    return v


def bot(st, seat, level, rng=random):
    if st["result"] or seat not in waiting(st):
        return None
    if st["phase"] == "summary":
        return {"type": "ready"}
    opts = options(st, seat)
    if not opts:
        return {"type": "draw"} if st["bone"] else {"type": "pass"}
    if level == "easy":
        t, e = rng.choice(opts)
        return {"type": "play", "tile": t, "end": e}
    hand = st["hands"][seat]
    have = [sum(1 for t in hand if v in t) for v in range(7)]
    nxt = (seat + 1) % st["n"]

    def value(o):
        t, e = o
        v = t[0] + t[1] + (4 if t[0] == t[1] else 0)
        if level == "hard" and st["line"]:
            l, r = ends(st)
            newend = (t[1] if t[0] == (l if e == "L" else r) else t[0])
            other = r if e == "L" else l
            v += 2 * have[newend] - (1 if newend == other else 0)
        return v + rng.random() * 0.1
    t, e = max(opts, key=value)
    return {"type": "play", "tile": t, "end": e}

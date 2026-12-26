"""Mancala (Kalah): two players, six pits each and a store, four seeds in every pit.

Pick up all the seeds in one of your pits and sow them one at a time counterclockwise, into your own store
but never your opponent's. Last seed in your store: go again. Last seed in an empty pit on your side, with
seeds across from it: capture both into your store. When one side runs out of seeds, the other player takes
everything left on their side, and the bigger store wins.
Board: list of 14. 0-5 = seat 0's pits (left to right from seat 0's view), 6 = seat 0's store,
7-12 = seat 1's pits, 13 = seat 1's store. Sowing goes up the indexes.
"""
import random
import time

ID = "mancala"
CATEGORY = "board"
TITLE = "Mancala"
BLURB = "Sow seeds around the board, capture across, fill your store. Quick to learn, hard to master."
SEATS = (2, 2)
SEAT_NAMES = ["South", "North"]
LEVELS = ["easy", "medium", "hard"]
SEEDS = 4


def store(s):
    return 6 if s == 0 else 13


def pits(s):
    return range(0, 6) if s == 0 else range(7, 13)


def new(nseats, rng=random):
    b = [SEEDS] * 14
    b[6] = b[13] = 0
    return {"board": b, "turn": 0, "last": None, "sown": [], "result": None, "draw_offer": None, "moves": 0, "note": None}


def turn(st):
    return None if st["result"] else st["turn"]


def result(st):
    return st["result"]


def legal(b, s):
    return [i for i in pits(s) if b[i]]


def sow(b, s, i):
    """Returns (new board, index of last seed, extra turn?, captured count, cells touched)."""
    b = list(b)
    n, b[i] = b[i], 0
    j, touched = i, []
    skip = store(1 - s)
    while n:
        j = (j + 1) % 14
        if j == skip:
            continue
        b[j] += 1
        n -= 1
        touched.append(j)
    cap = 0
    if j in pits(s) and b[j] == 1 and b[12 - j]:
        cap = b[12 - j] + 1
        b[store(s)] += cap
        b[j] = b[12 - j] = 0
    return b, j, j == store(s), cap, touched


def finished(b):
    return not any(b[i] for i in range(0, 6)) or not any(b[i] for i in range(7, 13))


def sweep(b):
    b = list(b)
    for s in (0, 1):
        for i in pits(s):
            b[store(s)] += b[i]
            b[i] = 0
    return b


def view(st, seat):
    return {"board": st["board"], "turn": turn(st), "last": st["last"], "sown": st["sown"], "result": st["result"],
            "note": st["note"], "moves": legal(st["board"], st["turn"]) if seat == st["turn"] and not st["result"] else [],
            "draw_offer": st["draw_offer"]}


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    if kind == "resign":
        st["result"] = {"winner": 1 - seat, "why": "%s resigned" % SEAT_NAMES[seat]}
        return
    if kind == "offer_draw":
        st["draw_offer"] = seat
        return
    if kind in ("accept_draw", "decline_draw"):
        if st["draw_offer"] is None or st["draw_offer"] == seat:
            raise ValueError("There is no draw offer to answer.")
        if kind == "accept_draw":
            st["result"] = {"winner": None, "why": "Draw agreed"}
        st["draw_offer"] = None
        return
    if kind != "move" or seat != st["turn"]:
        raise ValueError("It isn't your turn.")
    i = a.get("pit")
    if i not in legal(st["board"], seat):
        raise ValueError("Pick one of your pits with seeds in it.")
    b, last, again, cap, touched = sow(st["board"], seat, i)
    st["board"], st["last"], st["sown"], st["moves"] = b, i, touched, st["moves"] + 1
    st["draw_offer"] = None
    st["note"] = "capture %d" % cap if cap else ("again" if again else None)
    if finished(b):
        st["board"] = b = sweep(b)
        a0, a1 = b[6], b[13]
        st["result"] = {"winner": None if a0 == a1 else (0 if a0 > a1 else 1), "totals": [a0, a1],
                        "why": "%d to %d" % (max(a0, a1), min(a0, a1)) if a0 != a1 else "%d each" % a0}
        return
    if not again:
        st["turn"] = 1 - seat


# ---------------------------------------------------------------- computer
class _T(Exception):
    pass


def score(b, s):
    return b[store(s)] - b[store(1 - s)] + 0.25 * (sum(b[i] for i in pits(s)) - sum(b[i] for i in pits(1 - s)))


def search(b, s, me, depth, alpha, beta, deadline, cnt):
    cnt[0] += 1
    if cnt[0] & 255 == 0 and time.time() > deadline:
        raise _T
    if finished(b):
        f = sweep(b)
        d = f[store(me)] - f[store(1 - me)]
        return 1000 * (d > 0) - 1000 * (d < 0) + d
    if depth == 0:
        return score(b, me)
    moves = legal(b, s)
    if s == me:
        v = -10 ** 9
        for i in moves:
            nb, _, again, _, _ = sow(b, s, i)
            v = max(v, search(nb, s if again else 1 - s, me, depth - (0 if again else 1), alpha, beta, deadline, cnt))
            alpha = max(alpha, v)
            if alpha >= beta:
                break
        return v
    v = 10 ** 9
    for i in moves:
        nb, _, again, _, _ = sow(b, s, i)
        v = min(v, search(nb, s if again else 1 - s, me, depth - (0 if again else 1), alpha, beta, deadline, cnt))
        beta = min(beta, v)
        if alpha >= beta:
            break
    return v


def bot(st, seat, level, rng=random):
    if st["result"]:
        return None
    if st["draw_offer"] is not None and st["draw_offer"] != seat:
        return {"type": "decline_draw"}
    if st["turn"] != seat:
        return None
    b = st["board"]
    moves = legal(b, seat)
    if level == "easy" and rng.random() < 0.4:
        return {"type": "move", "pit": rng.choice(moves)}
    maxd, think = {"easy": (1, 0.2), "medium": (4, 0.6), "hard": (14, 1.5)}.get(level, (4, 0.6))
    deadline = time.time() + think
    best, cnt = rng.choice(moves), [0]
    for depth in range(1, maxd + 1):
        try:
            scored = []
            for i in moves:
                nb, _, again, _, _ = sow(b, seat, i)
                scored.append((search(nb, seat if again else 1 - seat, seat, depth - (0 if again else 1), -10 ** 9, 10 ** 9, deadline, cnt), i))
            top = max(v for v, _ in scored)
            best = rng.choice([i for v, i in scored if v == top])
        except _T:
            break
    return {"type": "move", "pit": best}

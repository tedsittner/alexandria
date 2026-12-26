"""Letter Grid (word hunt): 1 to 4 players at once, each on their own tablet. Three rounds of three minutes.
Find words of three or more letters by chaining touching letters (sideways or diagonally), each letter
used once per word. Words must be in the library's word list (ENABLE, public domain). With two or more
players, a word that someone else also found scores nothing. Points: 3-4 letters 1, 5 letters 2,
6 letters 3, 7 letters 5, 8+ letters 11. Highest total after three rounds wins.
"""
import os
import random
import time

ID = "lettergrid"
CATEGORY = "words"
TITLE = "Letter Grid"
BLURB = "Find words in a 4 x 4 grid of letters against the clock. Everyone plays at once; shared words don't count."
SEATS = (1, 4)
SEAT_NAMES = ["Player 1", "Player 2", "Player 3", "Player 4"]
LEVELS = ["easy", "medium", "hard"]
ROUNDS = 3
SECONDS = int(os.environ.get("GAMES_LETTERGRID_SECONDS", "180"))
DICE = ["AAEEGN", "ABBJOO", "ACHOPS", "AFFKPS", "AOOTTW", "CIMOTU", "DEILRX", "DELRVY",
        "DISTTY", "EEGHNW", "EEINSU", "EHRTVW", "EIOSST", "ELRTTY", "HIMNUQ", "HLNNRZ"]
_sys = random.SystemRandom()
from . import wordlist


def words():
    return wordlist.load()


def has_prefix(p):
    return wordlist.has_prefix(p)


def points(w):
    n = len(w)
    return 1 if n <= 4 else 2 if n == 5 else 3 if n == 6 else 5 if n == 7 else 11


def neighbors(i):
    r, c = divmod(i, 4)
    return [rr * 4 + cc for rr in range(r - 1, r + 2) for cc in range(c - 1, c + 2)
            if 0 <= rr < 4 and 0 <= cc < 4 and (rr, cc) != (r, c)]


NB = [neighbors(i) for i in range(16)]


def on_board(grid, word):
    def walk(i, rest, used):
        face = grid[i]
        if not rest.startswith(face):
            return False
        rest = rest[len(face):]
        if not rest:
            return True
        used = used | {i}
        return any(walk(j, rest, used) for j in NB[i] if j not in used)
    return any(walk(i, word, frozenset()) for i in range(16))


def solve(grid):
    words()
    found = set()
    def walk(i, pre, used):
        w = pre + grid[i]
        if not has_prefix(w):
            return
        if len(w) >= 3 and w in words():
            found.add(w)
        used = used | {i}
        for j in NB[i]:
            if j not in used:
                walk(j, w, used)
    for i in range(16):
        walk(i, "", frozenset())
    return found


def new_grid():
    dice = list(DICE)
    _sys.shuffle(dice)
    return [("QU" if f == "Q" else f) for f in (_sys.choice(d) for d in dice)]


def start_round(st):
    st["grid"] = new_grid()
    st["found"] = [[] for _ in range(st["n"])]
    st["done"] = [False] * st["n"]
    st["phase"] = "play"
    st["deadline"] = time.time() + SECONDS
    st["ready"] = []
    st["summary"] = None


def new(nseats, rng=random):
    words()
    st = {"n": nseats, "round": 1, "scores": [0] * nseats, "result": None, "draw_offer": None, "history": []}
    start_round(st)
    return st


def waiting(st):
    if st["result"]:
        return []
    if st["phase"] == "play":
        return [i for i in range(st["n"]) if not st["done"][i]]
    return [i for i in range(st["n"]) if i not in st["ready"]]


def turn(st):
    return None


def result(st):
    return st["result"]


def deadline(st):
    return st["deadline"] if st["phase"] == "play" and not st["result"] else None


def tick(st):
    end_round(st)


def end_round(st):
    n = st["n"]
    count = {}
    for f in st["found"]:
        for w in f:
            count[w] = count.get(w, 0) + 1
    rows = []
    for i in range(n):
        lst = []
        pts = 0
        for w in sorted(st["found"][i], key=lambda w: (-len(w), w)):
            shared = n > 1 and count[w] > 1
            p = 0 if shared else points(w)
            pts += p
            lst.append([w, p, shared])
        st["scores"][i] += pts
        rows.append({"words": lst, "points": pts})
    allw = solve(st["grid"])
    missed = sorted((w for w in allw if w not in count), key=lambda w: (-len(w), w))[:14]
    st["summary"] = {"rows": rows, "missed": missed, "possible": len(allw)}
    st["phase"] = "between"
    st["deadline"] = None
    if st["round"] >= ROUNDS:
        best = max(st["scores"])
        w = [i for i in range(n) if st["scores"][i] == best]
        st["result"] = {"winner": w[0] if len(w) == 1 else None, "winners": w if n > 1 else [], "solo": n == 1,
                        "totals": st["scores"], "why": "%d points" % best}


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    if kind == "word":
        if st["phase"] != "play" or time.time() > st["deadline"] + 1:
            raise ValueError("Time's up for this round.")
        w = str(a.get("word") or "").upper().strip()
        if len(w) < 3:
            raise ValueError("Words need at least 3 letters.")
        if w in st["found"][seat]:
            raise ValueError("You already have %s." % w)
        if not on_board(st["grid"], w):
            raise ValueError("%s isn't on the board." % w)
        if w not in words():
            raise ValueError("%s isn't in the word list." % w)
        st["found"][seat].append(w)
        return
    if kind == "done":
        if st["phase"] != "play":
            raise ValueError("The round is over.")
        for w in a.get("words") or []:                 # computer players hand in their list at once
            w = str(w).upper()
            if w not in st["found"][seat] and w in words() and on_board(st["grid"], w):
                st["found"][seat].append(w)
        st["done"][seat] = True
        if all(st["done"]):
            end_round(st)
        return
    if kind == "ready":
        if st["phase"] != "between":
            raise ValueError("The round isn't over.")
        if seat not in st["ready"]:
            st["ready"].append(seat)
        if len(st["ready"]) >= st["n"]:
            st["round"] += 1
            start_round(st)
        return
    if kind == "resign":
        raise ValueError("There's no resigning in Letter Grid; just press Done.")
    raise ValueError("Unknown action.")


def view(st, seat):
    v = {"n": st["n"], "phase": st["phase"], "round": st["round"], "rounds": ROUNDS, "grid": st["grid"],
         "deadline": st["deadline"], "scores": st["scores"], "done": st["done"], "ready": st["ready"],
         "counts": [len(f) for f in st["found"]], "waiting": waiting(st), "turn": None, "result": st["result"],
         "summary": st["summary"], "draw_offer": None}
    if seat is not None:
        v["mine"] = st["found"][seat]
    return v


def bot(st, seat, level, rng=random):
    if st["result"]:
        return None
    if st["phase"] == "play" and not st["done"][seat]:
        allw = sorted(solve(st["grid"]))
        share, cap, maxlen = {"easy": (0.12, 5, 4), "medium": (0.25, 10, 5), "hard": (0.4, 18, 7)}[level]
        pool = [w for w in allw if len(w) <= maxlen]
        rng.shuffle(pool)
        return {"type": "done", "words": pool[:min(cap, int(len(pool) * share) + 1)]}
    if st["phase"] == "between" and seat not in st["ready"]:
        return {"type": "ready"}
    return None

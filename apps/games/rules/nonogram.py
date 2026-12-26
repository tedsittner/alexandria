"""Picture logic (nonograms): one player. Each number is a run of filled squares in that row or column, in
order, with at least one gap between runs. Fill the right squares to reveal the picture; mark squares you
know are empty with an X. Sizes: easy 5x5, medium 10x10, hard 15x15.

Puzzles are made on the Pi: a random clumpy picture, kept only if it can be solved one line at a time by
logic alone (so it has exactly one answer and never needs guessing). Cells row-major; values 0 = unknown,
1 = filled, 2 = marked empty.
"""
import random
import threading
import time

ID = "nonogram"
CATEGORY = "puzzles"
TITLE = "Picture Logic (nonograms)"
BLURB = "Use the numbers on each row and column to fill in the hidden picture. Every puzzle can be solved by logic."
SEATS = (1, 1)
SEAT_NAMES = ["Player"]
LEVELS = []
DIFFS = ["easy", "medium", "hard"]
SIZE = {"easy": 5, "medium": 10, "hard": 15}
_sys = random.SystemRandom()


def clues(line):
    out, run = [], 0
    for v in line:
        if v:
            run += 1
        elif run:
            out.append(run)
            run = 0
    if run:
        out.append(run)
    return out or [0]


def picture(n, rng):
    g = [1 if rng.random() < 0.5 else 0 for _ in range(n * n)]
    for _ in range(2):          # smooth into clumps
        h = list(g)
        for i in range(n * n):
            r, c = divmod(i, n)
            s = sum(g[rr * n + cc] for rr in range(r - 1, r + 2) for cc in range(c - 1, c + 2) if 0 <= rr < n and 0 <= cc < n)
            h[i] = 1 if s >= 5 else 0 if s <= 3 else g[i]
        g = h
    return g


def line_solve(clue, cur):
    """cur: list of -1 unknown / 0 empty / 1 filled. Returns the forced line, or None if impossible."""
    n = len(cur)
    if clue == [0]:
        return None if 1 in cur else [0] * n
    can1, can0 = [False] * n, [False] * n
    ok = [False]
    memo = {}

    def fits(start, k):
        # block k at start: cells start..start+len-1 filled, cell before and after empty
        L = clue[k]
        if start + L > n:
            return False
        if any(cur[j] == 0 for j in range(start, start + L)):
            return False
        if start + L < n and cur[start + L] == 1:
            return False
        return True

    def rec(pos, k):
        # can blocks k.. be placed starting at or after pos? (memoized), records cells
        key = (pos, k)
        if key in memo:
            return memo[key]
        if k == len(clue):
            res = all(cur[j] != 1 for j in range(pos, n))
            if res:
                for j in range(pos, n):
                    can0[j] = True
            memo[key] = res
            return res
        res = False
        L = clue[k]
        s = pos
        while s + L <= n:
            if s > pos and cur[s - 1] == 1:
                break
            if fits(s, k):
                nxt = s + L + 1
                if rec(min(nxt, n), k + 1) if nxt <= n else (k + 1 == len(clue)):
                    res = True
                    for j in range(pos, s):
                        can0[j] = True
                    for j in range(s, s + L):
                        can1[j] = True
                    if s + L < n:
                        can0[s + L] = True
            if cur[s] == 1:
                break
            s += 1
        memo[key] = res
        return res
    if not rec(0, 0):
        return None
    out = []
    for j in range(n):
        if can1[j] and not can0[j]:
            out.append(1)
        elif can0[j] and not can1[j]:
            out.append(0)
        else:
            out.append(-1)
    return out


def solvable(n, rows, cols):
    g = [-1] * (n * n)
    changed = True
    while changed:
        changed = False
        for r in range(n):
            line = g[r * n:(r + 1) * n]
            res = line_solve(rows[r], line)
            if res is None:
                return False
            for c in range(n):
                if res[c] != -1 and g[r * n + c] == -1:
                    g[r * n + c] = res[c]
                    changed = True
        for c in range(n):
            line = [g[r * n + c] for r in range(n)]
            res = line_solve(cols[c], line)
            if res is None:
                return False
            for r in range(n):
                if res[r] != -1 and g[r * n + c] == -1:
                    g[r * n + c] = res[r]
                    changed = True
    return -1 not in g


def make(diff, budget=3.0):
    n = SIZE[diff]
    rng = random.Random(_sys.random())
    end = time.time() + budget
    while True:
        sol = picture(n, rng)
        if not n * n * 0.35 <= sum(sol) <= n * n * 0.62:
            continue
        rows = [clues(sol[r * n:(r + 1) * n]) for r in range(n)]
        cols = [clues([sol[r * n + c] for r in range(n)]) for c in range(n)]
        if solvable(n, rows, cols) or time.time() > end + 10:
            return n, rows, cols, sol


POOL = {d: [] for d in DIFFS}
_pool_lock = threading.Lock()
_filling = threading.Event()


def _fill():
    try:
        while True:
            short = [d for d in DIFFS if len(POOL[d]) < 2]
            if not short:
                return
            item = make(short[0], budget=6.0)
            with _pool_lock:
                POOL[short[0]].append(item)
    finally:
        _filling.clear()


def _top_up():
    if not _filling.is_set():
        _filling.set()
        threading.Thread(target=_fill, daemon=True).start()


def take(diff):
    with _pool_lock:
        item = POOL[diff].pop() if POOL[diff] else None
    _top_up()
    return item or make(diff)


def new(nseats, rng=random):
    _top_up()
    return {"phase": "pick", "result": None, "draw_offer": None}


def turn(st):
    return None if st["result"] else 0


def result(st):
    return st["result"]


def _finish(st):
    if all((st["cells"][i] == 1) == bool(st["sol"][i]) for i in range(len(st["sol"]))):
        st["ended_at"] = time.time()
        secs = int(st["ended_at"] - st["started"])
        st["result"] = {"winner": 0, "winners": [], "solo": True, "totals": [secs], "headline": "Picture complete!",
                        "why": "Solved a %dx%d puzzle in %d:%02d with %d hint%s" % (st["n"], st["n"], secs // 60, secs % 60, st["hints"], "" if st["hints"] == 1 else "s")}


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    if st["phase"] == "pick":
        if kind != "start" or a.get("diff") not in DIFFS:
            raise ValueError("Pick a size.")
        n, rows, cols, sol = take(a["diff"])
        st.update({"phase": "play", "diff": a["diff"], "n": n, "rows": rows, "cols": cols, "sol": sol, "cells": [0] * (n * n),
                   "hist": [], "hints": 0, "wrong": [], "started": time.time()})
        return
    N = st["n"] * st["n"]
    if kind == "paint":
        cells, v = a.get("cells"), a.get("v")
        if v not in (0, 1, 2) or not isinstance(cells, list) or not cells or len(cells) > 2 * st["n"]:
            raise ValueError("Pick squares to fill.")
        if not all(isinstance(i, int) and 0 <= i < N for i in cells):
            raise ValueError("Pick squares to fill.")
        st["hist"].append([[i, st["cells"][i]] for i in cells])
        del st["hist"][:-300]
        for i in cells:
            st["cells"][i] = v
        st["wrong"] = []
        _finish(st)
        return
    if kind == "undo":
        if not st["hist"]:
            raise ValueError("Nothing to undo.")
        for i, v in st["hist"].pop():
            st["cells"][i] = v
        st["wrong"] = []
        return
    if kind == "check":
        st["wrong"] = [i for i in range(N) if (st["cells"][i] == 1 and not st["sol"][i]) or (st["cells"][i] == 2 and st["sol"][i])]
        return
    if kind == "hint":
        bad = [i for i in range(N) if (st["cells"][i] == 1) != bool(st["sol"][i]) and not (st["cells"][i] == 2 and not st["sol"][i])]
        bad = [i for i in bad if st["sol"][i] or st["cells"][i] == 1] or bad
        if not bad:
            raise ValueError("Nothing left to show.")
        i = bad[0]
        st["hist"].append([[i, st["cells"][i]]])
        st["cells"][i] = 1 if st["sol"][i] else 2
        st["hints"] += 1
        _finish(st)
        return
    if kind == "give_up":
        st["cells"] = [1 if v else 2 for v in st["sol"]]
        st["result"] = {"winner": None, "winners": [], "solo": True, "totals": [0], "headline": "Here's the picture", "why": "Gave up"}
        st["ended_at"] = time.time()
        return
    raise ValueError("Unknown action.")


def view(st, seat):
    if st["phase"] == "pick":
        return {"phase": "pick", "diffs": DIFFS, "sizes": SIZE, "result": None, "turn": turn(st), "draw_offer": None}
    n = st["n"]
    # which clue lines are satisfied (shown dimmed)
    done_r = [clues([1 if st["cells"][r * n + c] == 1 else 0 for c in range(n)]) == st["rows"][r] for r in range(n)]
    done_c = [clues([1 if st["cells"][r * n + c] == 1 else 0 for r in range(n)]) == st["cols"][c] for c in range(n)]
    return {"phase": "play", "diff": st["diff"], "n": n, "rows": st["rows"], "cols": st["cols"], "cells": st["cells"], "wrong": st["wrong"],
            "done_r": done_r, "done_c": done_c, "hints": st["hints"], "started": st["started"], "ended_at": st.get("ended_at"),
            "can_undo": bool(st["hist"]), "result": st["result"], "turn": turn(st), "draw_offer": None}


def bot(st, seat, level, rng=random):
    return None

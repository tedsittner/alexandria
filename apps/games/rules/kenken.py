"""KenKen-style math squares: one player. Fill an N x N grid so each row and column holds 1..N once, and the
numbers in each outlined cage make its target with its operation (+, -, x, / ; - and / cages have two
squares, in either order). Sizes: easy 4x4, medium 5x5, hard 6x6, expert 7x7.

Puzzles are made on the Pi: a random Latin square, cut into random cages, each given an operation, kept only
if exactly one answer fits. Cells 0..N*N-1 row-major; values 0 = empty; notes are bitmasks (bit d-1 = d).
"""
import itertools
import random
import threading
import time

ID = "kenken"
CATEGORY = "puzzles"
TITLE = "Math Squares"
BLURB = "Fill the grid with 1 to N so no row or column repeats and every cage adds, subtracts, multiplies or divides to its number."
SEATS = (1, 1)
SEAT_NAMES = ["Player"]
LEVELS = []
DIFFS = ["easy", "medium", "hard", "expert"]
SIZE = {"easy": 4, "medium": 5, "hard": 6, "expert": 7}
_sys = random.SystemRandom()


def latin(n, rng):
    rows = [[(r + c) % n + 1 for c in range(n)] for r in range(n)]
    rng.shuffle(rows)
    cols = list(range(n))
    rng.shuffle(cols)
    sym = list(range(1, n + 1))
    rng.shuffle(sym)
    return [sym[rows[r][cols[c]] - 1] for r in range(n) for c in range(n)]


def cages_for(n, rng, sizes):
    free = set(range(n * n))
    cages = []
    while free:
        start = min(free) if rng.random() < 0.3 else rng.choice(sorted(free))
        want = rng.choice(sizes)
        cage = [start]
        free.discard(start)
        while len(cage) < want:
            nb = []
            for i in cage:
                r, c = divmod(i, n)
                for rr, cc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
                    j = rr * n + cc
                    if 0 <= rr < n and 0 <= cc < n and j in free:
                        nb.append(j)
            if not nb:
                break
            j = rng.choice(nb)
            cage.append(j)
            free.discard(j)
        cages.append(sorted(cage))
    return cages


def prod(xs):
    p = 1
    for x in xs:
        p *= x
    return p


def assign_ops(cages, sol, rng):
    out = []
    for cg in cages:
        vals = [sol[i] for i in cg]
        if len(cg) == 1:
            out.append({"cells": cg, "op": "", "target": vals[0]})
            continue
        if len(cg) == 2:
            a, b = max(vals), min(vals)
            ch = ["+", "x", "-"] + (["/", "/"] if a % b == 0 else [])
            op = rng.choice(ch + ["-"])
        else:
            op = rng.choice(["+", "x", "+"] if prod(vals) <= 2000 else ["+"])
        t = {"+": sum(vals), "x": prod(vals), "-": abs(vals[0] - vals[1]), "/": max(vals) // min(vals)}[op]
        out.append({"cells": cg, "op": op, "target": t})
    return out


def cage_ok(op, target, vals):
    if op == "":
        return vals[0] == target
    if op == "+":
        return sum(vals) == target
    if op == "x":
        return prod(vals) == target
    if op == "-":
        return abs(vals[0] - vals[1]) == target
    a, b = max(vals), min(vals)
    return a % b == 0 and a // b == target


def tuples_for(n, cg, op, target):
    out = []
    pos = [divmod(i, n) for i in cg]
    for vals in itertools.product(range(1, n + 1), repeat=len(cg)):
        ok = True
        for x in range(len(cg)):
            for y in range(x + 1, len(cg)):
                if vals[x] == vals[y] and (pos[x][0] == pos[y][0] or pos[x][1] == pos[y][1]):
                    ok = False
                    break
            if not ok:
                break
        if ok and cage_ok(op, target, vals):
            out.append(vals)
    return out


def count_solutions(n, cages, limit=2, deadline=None):
    cage_of = [0] * (n * n)
    idx_in = [0] * (n * n)
    tups = []
    for k, cg in enumerate(cages):
        for j, i in enumerate(cg["cells"]):
            cage_of[i], idx_in[i] = k, j
        tups.append(tuples_for(n, cg["cells"], cg["op"], cg["target"]))
    vals = [0] * (n * n)
    rows = [0] * n
    cols = [0] * n
    found = [0]

    def cands(i):
        r, c = divmod(i, n)
        used = rows[r] | cols[c]
        cg = cages[cage_of[i]]["cells"]
        out = 0
        for t in tups[cage_of[i]]:
            if all(vals[x] == 0 or vals[x] == t[j] for j, x in enumerate(cg)):
                d = t[idx_in[i]]
                if not used >> (d - 1) & 1:
                    out |= 1 << (d - 1)
        return out

    def rec():
        if deadline and time.time() > deadline:
            raise TimeoutError
        best, bm, bc = None, 0, 99
        for i in range(n * n):
            if not vals[i]:
                m = cands(i)
                k = bin(m).count("1")
                if k == 0:
                    return False
                if k < bc:
                    best, bm, bc = i, m, k
                    if k == 1:
                        break
        if best is None:
            found[0] += 1
            return found[0] >= limit
        r, c = divmod(best, n)
        for d in range(1, n + 1):
            if bm >> (d - 1) & 1:
                vals[best] = d
                rows[r] |= 1 << (d - 1)
                cols[c] |= 1 << (d - 1)
                stop = rec()
                vals[best] = 0
                rows[r] &= ~(1 << (d - 1))
                cols[c] &= ~(1 << (d - 1))
                if stop:
                    return True
        return False
    rec()
    return found[0]


def make(diff, budget=3.0):
    n = SIZE[diff]
    rng = random.Random(_sys.random())
    sizes = {4: [1, 2, 2, 2, 3], 5: [1, 2, 2, 2, 3, 3], 6: [2, 2, 2, 3, 3, 4], 7: [2, 2, 3, 3, 3, 4]}[n]
    end = time.time() + budget
    last = None
    while True:
        sol = latin(n, rng)
        cages = assign_ops(cages_for(n, rng, sizes), sol, rng)
        try:
            cnt = count_solutions(n, cages, 2, deadline=time.time() + max(0.3, end - time.time()))
        except TimeoutError:
            cnt = 2
        last = (n, cages, sol)
        if cnt == 1:
            return n, cages, sol, True
        if time.time() > end:
            # fall back to a smaller-cage puzzle, which is nearly always unique
            for _ in range(60):
                sol = latin(n, rng)
                cages = assign_ops(cages_for(n, rng, [1, 2, 2]), sol, rng)
                if count_solutions(n, cages, 2) == 1:
                    return n, cages, sol, True
            return last + (False,)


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
    return item or make(diff, budget=1.5)


def new(nseats, rng=random):
    _top_up()
    return {"phase": "pick", "result": None, "draw_offer": None}


def start(st, diff):
    n, cages, sol, unique = take(diff)
    st.update({"phase": "play", "diff": diff, "n": n, "cages": cages, "sol": sol, "vals": [0] * (n * n), "notes": [0] * (n * n),
               "hist": [], "hints": 0, "wrong": [], "hint_cell": None, "started": time.time(), "result": None, "unique": unique})


def turn(st):
    return None if st["result"] else 0


def result(st):
    return st["result"]


def problems(st):
    """Squares that repeat in a row or column, and cages that are full but wrong."""
    n, v = st["n"], st["vals"]
    bad = set()
    for k in range(n):
        for line in ([k * n + c for c in range(n)], [r * n + k for r in range(n)]):
            seen = {}
            for i in line:
                if v[i]:
                    seen.setdefault(v[i], []).append(i)
            for cells in seen.values():
                if len(cells) > 1:
                    bad.update(cells)
    badcages = [k for k, cg in enumerate(st["cages"]) if all(v[i] for i in cg["cells"]) and not cage_ok(cg["op"], cg["target"], [v[i] for i in cg["cells"]])]
    return sorted(bad), badcages


def _save(st, cells):
    st["hist"].append([[i, st["vals"][i], st["notes"][i]] for i in cells])
    if len(st["hist"]) > 400:
        del st["hist"][:100]


def peers(st, i):
    n = st["n"]
    r, c = divmod(i, n)
    return [r * n + k for k in range(n) if k != c] + [k * n + c for k in range(n) if k != r]


def _finish(st):
    if st["vals"] == st["sol"]:
        st["ended_at"] = time.time()
        secs = int(st["ended_at"] - st["started"])
        st["result"] = {"winner": 0, "winners": [], "solo": True, "totals": [secs], "headline": "Solved!",
                        "why": "Solved a %dx%d %s puzzle in %d:%02d with %d hint%s" % (st["n"], st["n"], st["diff"], secs // 60, secs % 60, st["hints"], "" if st["hints"] == 1 else "s")}


def _place(st, i, d):
    touched = [i] + [p for p in peers(st, i) if st["notes"][p] >> (d - 1) & 1]
    _save(st, touched)
    st["vals"][i] = d
    st["notes"][i] = 0
    for p in touched[1:]:
        st["notes"][p] &= ~(1 << (d - 1))


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    if st["phase"] == "pick":
        if kind != "start" or a.get("diff") not in DIFFS:
            raise ValueError("Pick a size.")
        start(st, a["diff"])
        return
    n, N = st["n"], st["n"] * st["n"]
    i = a.get("i")
    if kind in ("set", "note", "clear"):
        if not isinstance(i, int) or not 0 <= i < N:
            raise ValueError("Pick a square.")
        d = a.get("d")
        if kind != "clear" and (not isinstance(d, int) or not 1 <= d <= n):
            raise ValueError("Pick a number from 1 to %d." % n)
        st["wrong"], st["hint_cell"] = [], None
        if kind == "set":
            if st["vals"][i] == d:
                _save(st, [i])
                st["vals"][i] = 0
                return
            _place(st, i, d)
            _finish(st)
        elif kind == "note":
            if st["vals"][i]:
                raise ValueError("Clear the number first to add notes.")
            _save(st, [i])
            st["notes"][i] ^= 1 << (d - 1)
        else:
            _save(st, [i])
            st["vals"][i] = 0
            st["notes"][i] = 0
        return
    if kind == "undo":
        if not st["hist"]:
            raise ValueError("Nothing to undo.")
        for j, v, m in reversed(st["hist"].pop()):
            st["vals"][j], st["notes"][j] = v, m
        st["wrong"] = []
        return
    if kind == "check":
        st["wrong"] = [j for j in range(N) if st["vals"][j] and st["vals"][j] != st["sol"][j]]
        return
    if kind == "hint":
        wrong = [j for j in range(N) if st["vals"][j] and st["vals"][j] != st["sol"][j]]
        if wrong:
            j = wrong[0]
        else:
            empty = [j for j in range(N) if not st["vals"][j]]
            if not empty:
                raise ValueError("The grid is full.")
            j = i if isinstance(i, int) and 0 <= i < N and not st["vals"][i] else min(empty, key=lambda k: len(next(cg for cg in st["cages"] if k in cg["cells"])["cells"]))
        _place(st, j, st["sol"][j])
        st["hints"] += 1
        st["hint_cell"], st["wrong"] = j, []
        _finish(st)
        return
    if kind == "give_up":
        filled = sum(1 for j in range(N) if st["vals"][j] == st["sol"][j])
        st["result"] = {"winner": None, "winners": [], "solo": True, "totals": [filled], "headline": "Here's the answer",
                        "why": "Gave up with %d of %d squares right" % (filled, N)}
        st["vals"] = list(st["sol"])
        st["ended_at"] = time.time()
        return
    raise ValueError("Unknown action.")


def view(st, seat):
    if st["phase"] == "pick":
        return {"phase": "pick", "diffs": DIFFS, "sizes": SIZE, "result": None, "turn": turn(st), "draw_offer": None}
    bad, badc = problems(st)
    return {"phase": "play", "diff": st["diff"], "n": st["n"], "cages": [{"cells": c["cells"], "op": c["op"], "target": c["target"]} for c in st["cages"]],
            "vals": st["vals"], "notes": st["notes"], "conflicts": bad, "badcages": badc, "wrong": st["wrong"], "hint_cell": st["hint_cell"],
            "hints": st["hints"], "started": st["started"], "ended_at": st.get("ended_at"), "can_undo": bool(st["hist"]),
            "result": st["result"], "turn": turn(st), "draw_offer": None}


def bot(st, seat, level, rng=random):
    return None

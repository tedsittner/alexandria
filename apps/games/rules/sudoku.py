"""Sudoku: one player. Fill the 9x9 grid so every row, column and 3x3 box holds 1-9 once.

Puzzles are made on the Pi: a random full grid, then clues removed one at a time while the puzzle keeps
exactly one solution. Each puzzle is graded by the techniques a person needs to solve it:
  easy    singles only (naked and hidden), plenty of clues
  medium  singles only, fewer clues
  hard    also needs pointing/claiming (locked candidates) or naked pairs/triples
  expert  those aren't enough either (needs deeper chains or trial and error)
Cells: index 0-80, row-major. Values 0 = empty. Notes are 9-bit masks (bit d-1 = pencil mark d).
"""
import random
import threading
import time

ID = "sudoku"
CATEGORY = "puzzles"
TITLE = "Sudoku"
BLURB = "Fill the grid so every row, column and box has 1 to 9. Easy to expert; every puzzle has one answer."
SEATS = (1, 1)
SEAT_NAMES = ["Player"]
LEVELS = []
DIFFS = ["easy", "medium", "hard", "expert"]
_sys = random.SystemRandom()

ROW = [[r * 9 + c for c in range(9)] for r in range(9)]
COL = [[r * 9 + c for r in range(9)] for c in range(9)]
BOX = [[(br * 3 + r) * 9 + bc * 3 + c for r in range(3) for c in range(3)] for br in range(3) for bc in range(3)]
UNITS = ROW + COL + BOX
PEERS = []
for _i in range(81):
    _p = set(ROW[_i // 9]) | set(COL[_i % 9]) | set(BOX[(_i // 27) * 3 + (_i % 9) // 3])
    _p.discard(_i)
    PEERS.append(sorted(_p))
ALL = 0x1FF


def bits(m):
    return [d for d in range(1, 10) if m >> (d - 1) & 1]


def count_solutions(grid, limit=2):
    """Backtracking with bitmasks, most-constrained cell first. Stops at `limit`."""
    g = list(grid)
    rows, cols, boxs = [0] * 9, [0] * 9, [0] * 9
    empty = []
    for i, v in enumerate(g):
        if v:
            b = 1 << (v - 1)
            r, c, x = i // 9, i % 9, (i // 27) * 3 + (i % 9) // 3
            if rows[r] & b or cols[c] & b or boxs[x] & b:
                return 0
            rows[r] |= b; cols[c] |= b; boxs[x] |= b
        else:
            empty.append(i)
    n = [0]

    def rec():
        if not empty:
            n[0] += 1
            return n[0] >= limit
        best, bm, bc = -1, 0, 10
        for k, i in enumerate(empty):
            m = ALL & ~(rows[i // 9] | cols[i % 9] | boxs[(i // 27) * 3 + (i % 9) // 3])
            c = bin(m).count("1")
            if c < bc:
                best, bm, bc = k, m, c
                if c <= 1:
                    break
        if bc == 0:
            return False
        i = empty.pop(best)
        r, c, x = i // 9, i % 9, (i // 27) * 3 + (i % 9) // 3
        while bm:
            b = bm & -bm
            bm ^= b
            rows[r] |= b; cols[c] |= b; boxs[x] |= b
            stop = rec()
            rows[r] ^= b; cols[c] ^= b; boxs[x] ^= b
            if stop:
                empty.insert(best, i)
                return True
        empty.insert(best, i)
        return False

    rec()
    return n[0]


def full_grid(rng):
    g = [0] * 81

    def rec(i):
        if i == 81:
            return True
        used = {g[p] for p in PEERS[i]}
        ds = [d for d in range(1, 10) if d not in used]
        rng.shuffle(ds)
        for d in ds:
            g[i] = d
            if rec(i + 1):
                return True
        g[i] = 0
        return False

    rec(0)
    return g


def grade(puzzle):
    """Solve like a person. Returns (level 0-3, solved). 0/1 = singles, 2 = locked candidates or subsets,
    3 = stuck with those."""
    g = list(puzzle)
    cand = [0] * 81
    for i in range(81):
        if not g[i]:
            m = ALL
            for p in PEERS[i]:
                if g[p]:
                    m &= ~(1 << (g[p] - 1))
            cand[i] = m
    level = 0

    def place(i, d):
        g[i] = d
        cand[i] = 0
        b = ~(1 << (d - 1))
        for p in PEERS[i]:
            cand[p] &= b

    while True:
        if all(g):
            return level, True
        progress = False
        # naked singles
        for i in range(81):
            if not g[i] and cand[i] and cand[i] & (cand[i] - 1) == 0:
                place(i, cand[i].bit_length())
                progress = True
        if progress:
            continue
        # hidden singles
        for u in UNITS:
            for d in range(1, 10):
                b = 1 << (d - 1)
                spots = [i for i in u if not g[i] and cand[i] & b]
                if len(spots) == 1:
                    place(spots[0], d)
                    progress = True
        if progress:
            continue
        if any(not g[i] and not cand[i] for i in range(81)):
            return 3, False
        # locked candidates (pointing and claiming)
        for bx in BOX:
            for line_set in (ROW, COL):
                for d in range(1, 10):
                    b = 1 << (d - 1)
                    spots = [i for i in bx if not g[i] and cand[i] & b]
                    if not spots:
                        continue
                    for line in line_set:
                        if all(s in line for s in spots):
                            for j in line:
                                if j not in bx and cand[j] & b:
                                    cand[j] &= ~b
                                    progress = True
                    for line in line_set:
                        ls = [i for i in line if not g[i] and cand[i] & b]
                        if ls and all(s in bx for s in ls):
                            for j in bx:
                                if j not in line and cand[j] & b:
                                    cand[j] &= ~b
                                    progress = True
        # naked pairs and triples
        if not progress:
            for u in UNITS:
                cells = [i for i in u if not g[i]]
                for size in (2, 3):
                    small = [i for i in cells if 1 < bin(cand[i]).count("1") <= size]
                    n = len(small)
                    for a in range(n):
                        for b2 in range(a + 1, n):
                            group = [small[a], small[b2]]
                            combos = [group] if size == 2 else [group + [small[c]] for c in range(b2 + 1, n)]
                            for grp in combos:
                                m = 0
                                for i in grp:
                                    m |= cand[i]
                                if bin(m).count("1") == size:
                                    for j in cells:
                                        if j not in grp and cand[j] & m:
                                            cand[j] &= ~m
                                            progress = True
        if progress:
            level = 2
            continue
        return 3, False


def make(diff, budget=2.0):
    """A puzzle for the difficulty, within about `budget` seconds. Returns (puzzle, solution, grade)."""
    rng = _sys
    want = DIFFS.index(diff)
    min_clues = {0: 38, 1: 28, 2: 24, 3: 22}[want]
    t0 = time.time()
    best = None
    while True:
        sol = full_grid(rng)
        puz = list(sol)
        order = list(range(81))
        rng.shuffle(order)
        clues = 81
        for i in order:
            if clues <= min_clues:
                break
            j = 80 - i   # remove in symmetric pairs, like printed puzzles
            if not puz[i]:
                continue
            keep_i, keep_j = puz[i], puz[j]
            puz[i] = puz[j] = 0
            if count_solutions(puz) != 1:
                puz[i], puz[j] = keep_i, keep_j
                continue
            clues -= 1 if i == j else 2
            if want <= 1:
                lv, _ = grade(puz)
                if lv > 1:       # easy/medium stay singles-only
                    puz[i], puz[j] = keep_i, keep_j
                    clues += 1 if i == j else 2
        lv, _ = grade(puz)
        got = (0 if clues >= 36 else 1) if lv <= 1 else lv
        score = -abs(got - want)
        if best is None or score > best[0]:
            best = (score, puz, sol, got)
        if got == want or time.time() - t0 > budget:
            return best[1], best[2], DIFFS[best[3]]


# a few puzzles of each difficulty made ahead in the background, so starting one never holds up the server
POOL = {d: [] for d in DIFFS}
_pool_lock = threading.Lock()
_filling = threading.Event()


def _fill():
    try:
        while True:
            short = [d for d in DIFFS if len(POOL[d]) < 2]
            if not short:
                return
            item = make(short[0], budget=4.0)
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
    return item or make(diff, budget=1.0)


def new(nseats, rng=random):
    _top_up()
    return {"phase": "pick", "result": None, "draw_offer": None}


def start(st, diff):
    puz, sol, got = take(diff)
    st.update({"phase": "play", "diff": diff, "graded": got, "given": puz, "sol": sol, "vals": list(puz), "notes": [0] * 81,
               "hist": [], "hints": 0, "checks": 0, "wrong": [], "hint_cell": None, "started": time.time(), "result": None})


def turn(st):
    return None if st["result"] else 0


def result(st):
    return st["result"]


def conflicts(vals):
    bad = set()
    for u in UNITS:
        seen = {}
        for i in u:
            v = vals[i]
            if v:
                seen.setdefault(v, []).append(i)
        for cells in seen.values():
            if len(cells) > 1:
                bad.update(cells)
    return sorted(bad)


def _save(st, cells):
    st["hist"].append([[i, st["vals"][i], st["notes"][i]] for i in cells])
    if len(st["hist"]) > 400:
        del st["hist"][:100]


def _finish(st):
    if st["vals"] == st["sol"]:
        st["ended_at"] = time.time()
        secs = int(st["ended_at"] - st["started"])
        st["result"] = {"winner": 0, "winners": [], "solo": True, "totals": [secs], "headline": "Solved!",
                        "why": "Solved a%s %s puzzle in %d:%02d with %d hint%s" % ("n" if st["diff"][0] in "ae" else "", st["diff"], secs // 60, secs % 60,
                                                                            st["hints"], "" if st["hints"] == 1 else "s")}


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    if st["phase"] == "pick":
        if kind != "start" or a.get("diff") not in DIFFS:
            raise ValueError("Pick a difficulty.")
        start(st, a["diff"])
        return
    i = a.get("i")
    if kind in ("set", "note", "clear"):
        if not isinstance(i, int) or not 0 <= i < 81:
            raise ValueError("Pick a square.")
        if st["given"][i]:
            raise ValueError("That number is part of the puzzle.")
        d = a.get("d")
        if kind != "clear" and (not isinstance(d, int) or not 1 <= d <= 9):
            raise ValueError("Pick a number from 1 to 9.")
        st["wrong"] = []
        st["hint_cell"] = None
        if kind == "set":
            if st["vals"][i] == d:
                _save(st, [i])
                st["vals"][i] = 0
                return
            # placing a number also clears that pencil mark from the cell's row, column and box
            touched = [i] + [p for p in PEERS[i] if st["notes"][p] >> (d - 1) & 1]
            _save(st, touched)
            st["vals"][i] = d
            st["notes"][i] = 0
            for p in touched[1:]:
                st["notes"][p] &= ~(1 << (d - 1))
            _finish(st)
        elif kind == "note":
            if st["vals"][i]:
                raise ValueError("Clear the number first to add pencil marks.")
            _save(st, [i])
            st["notes"][i] ^= 1 << (d - 1)
        else:
            if not st["vals"][i] and not st["notes"][i]:
                return
            _save(st, [i])
            st["vals"][i] = 0
            st["notes"][i] = 0
        return
    if kind == "undo":
        if not st["hist"]:
            raise ValueError("Nothing to undo.")
        for j, v, n in reversed(st["hist"].pop()):
            st["vals"][j], st["notes"][j] = v, n
        st["wrong"] = []
        return
    if kind == "check":
        st["checks"] += 1
        st["wrong"] = [j for j in range(81) if st["vals"][j] and st["vals"][j] != st["sol"][j]]
        return
    if kind == "hint":
        # fix a wrong number first; otherwise fill the empty square with the fewest possibilities
        wrong = [j for j in range(81) if st["vals"][j] and st["vals"][j] != st["sol"][j]]
        if wrong:
            j = wrong[0]
        else:
            empty = [j for j in range(81) if not st["vals"][j]]
            if not empty:
                raise ValueError("The grid is full.")
            if isinstance(i, int) and 0 <= i < 81 and not st["vals"][i]:
                j = i
            else:
                def opts(k):
                    return 9 - len({st["vals"][p] for p in PEERS[k] if st["vals"][p]})
                j = min(empty, key=opts)
        d = st["sol"][j]
        touched = [j] + [p for p in PEERS[j] if st["notes"][p] >> (d - 1) & 1]
        _save(st, touched)
        st["vals"][j] = d
        st["notes"][j] = 0
        for p in touched[1:]:
            st["notes"][p] &= ~(1 << (d - 1))
        st["hints"] += 1
        st["hint_cell"] = j
        st["wrong"] = []
        _finish(st)
        return
    if kind == "autonotes":
        # pencil in every possibility for each empty square (from the numbers on the board)
        cells = [j for j in range(81) if not st["vals"][j]]
        _save(st, cells)
        for j in cells:
            m = ALL
            for p in PEERS[j]:
                if st["vals"][p]:
                    m &= ~(1 << (st["vals"][p] - 1))
            st["notes"][j] = m
        return
    if kind == "give_up":
        filled = sum(1 for j in range(81) if st["vals"][j] == st["sol"][j] and not st["given"][j])
        blanks = sum(1 for j in range(81) if not st["given"][j])
        st["result"] = {"winner": None, "winners": [], "solo": True, "totals": [filled], "headline": "Here's the answer",
                        "why": "Gave up with %d of %d squares right" % (filled, blanks)}
        st["vals"] = list(st["sol"])
        st["ended_at"] = time.time()
        return
    raise ValueError("Unknown action.")


def view(st, seat):
    if st["phase"] == "pick":
        return {"phase": "pick", "diffs": DIFFS, "result": None, "turn": turn(st), "draw_offer": None}
    counts = [0] * 10
    for v in st["vals"]:
        counts[v] += 1
    return {"phase": "play", "diff": st["diff"], "given": [1 if v else 0 for v in st["given"]], "vals": st["vals"], "notes": st["notes"],
            "conflicts": conflicts(st["vals"]), "wrong": st["wrong"], "hint_cell": st["hint_cell"], "counts": counts[1:],
            "hints": st["hints"], "started": st["started"], "ended_at": st.get("ended_at"), "can_undo": bool(st["hist"]),
            "result": st["result"], "turn": turn(st), "draw_offer": None}


def bot(st, seat, level, rng=random):
    return None

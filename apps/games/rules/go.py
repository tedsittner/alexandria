"""Go: two players, Black first, on a 9x9, 13x13 or 19x19 board (Black's player picks).

Place a stone on an empty point. A group with no empty points next to it (no liberties) is captured.
You can't play where your own stone would have no liberties unless it captures, and you can't repeat an
earlier whole-board position (that settles ko). Pass when there's nothing useful left; two passes in a row
end play. Then both players mark any dead stones (tap a group) and accept. Area scoring: your stones on the
board plus the empty points only you surround; White adds 7.5 (komi). Board: string of n*n characters,
'.' empty, 'b' black, 'w' white, row 0 at the top.
"""
import random
import zlib

ID = "go"
CATEGORY = "board"
TITLE = "Go"
BLURB = "The ancient game of territory: surround more of the board than your opponent. 9x9 for a quick game."
SEATS = (2, 2)
SEAT_NAMES = ["Black", "White"]
LEVELS = ["easy", "medium", "hard"]
SIZES = [9, 13, 19]
KOMI = 7.5
COLOR = "bw"


def new(nseats, rng=random):
    return {"phase": "pick", "n": 9, "board": "", "turn": 0, "passes": 0, "seen": [], "caps": [0, 0], "last": None,
            "moves": 0, "dead": [], "accepted": [], "result": None, "draw_offer": None, "note": None}


def start(st, n):
    st.update({"phase": "play", "n": n, "board": "." * (n * n), "turn": 0, "passes": 0, "seen": [zlib.crc32(("." * (n * n)).encode())],
               "caps": [0, 0], "last": None, "moves": 0, "dead": [], "accepted": []})


def turn(st):
    return None if st["result"] or st["phase"] != "play" else st["turn"]


def waiting(st):
    if st["result"]:
        return []
    if st["phase"] == "pick":
        return [0]
    if st["phase"] == "score":
        return [s for s in (0, 1) if s not in st["accepted"]]
    return [st["turn"]]


def result(st):
    return st["result"]


def nbrs(n, i):
    r, c = divmod(i, n)
    out = []
    if r:
        out.append(i - n)
    if r < n - 1:
        out.append(i + n)
    if c:
        out.append(i - 1)
    if c < n - 1:
        out.append(i + 1)
    return out


def group(b, n, i):
    col, stack, seen, libs = b[i], [i], {i}, set()
    while stack:
        j = stack.pop()
        for k in nbrs(n, j):
            if b[k] == ".":
                libs.add(k)
            elif b[k] == col and k not in seen:
                seen.add(k)
                stack.append(k)
    return seen, libs


def play(b, n, i, col):
    """New board after col plays at i, and stones captured; None if illegal (occupied or suicide)."""
    if b[i] != ".":
        return None, 0
    bl = list(b)
    bl[i] = col
    opp = "w" if col == "b" else "b"
    cap = 0
    for k in nbrs(n, i):
        if bl[k] == opp:
            g, libs = group(bl, n, k)
            if not libs:
                for j in g:
                    bl[j] = "."
                cap += len(g)
    g, libs = group(bl, n, i)
    if not libs:
        return None, 0
    return "".join(bl), cap


def legal(st, i, col):
    nb, cap = play(st["board"], st["n"], i, col)
    if nb is None or zlib.crc32(nb.encode()) in st["seen"]:
        return None, 0
    return nb, cap


def area(b, n, dead=()):
    """(black points, white points, owner of each empty point: 'b' / 'w' / '')."""
    bl = list(b)
    for i in dead:
        bl[i] = "."
    owner = [""] * (n * n)
    seen = set()
    for i in range(n * n):
        if bl[i] != "." or i in seen:
            continue
        region, stack, touch = [], [i], set()
        seen.add(i)
        while stack:
            j = stack.pop()
            region.append(j)
            for k in nbrs(n, j):
                if bl[k] == ".":
                    if k not in seen:
                        seen.add(k)
                        stack.append(k)
                else:
                    touch.add(bl[k])
        if len(touch) == 1:
            o = touch.pop()
            for j in region:
                owner[j] = o
    bs = sum(1 for x in bl if x == "b") + owner.count("b")
    ws = sum(1 for x in bl if x == "w") + owner.count("w")
    return bs, ws, owner


def finish(st, why=None):
    n = st["n"]
    bs, ws, _ = area(st["board"], n, st["dead"])
    w = ws + KOMI
    st["result"] = {"winner": 0 if bs > w else 1, "totals": [bs, w],
                    "why": why or "Black %d, White %s (with %.1f komi)" % (bs, ("%.1f" % w).rstrip("0").rstrip("."), KOMI)}


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    if kind == "resign":
        st["result"] = {"winner": 1 - seat, "why": "%s resigned" % SEAT_NAMES[seat]}
        return
    if st["phase"] == "pick":
        if seat != 0 or kind != "start" or a.get("n") not in SIZES:
            raise ValueError("Black picks the board size.")
        start(st, a["n"])
        return
    n = st["n"]
    if st["phase"] == "score":
        if kind == "toggle":
            i = a.get("i")
            if not isinstance(i, int) or not 0 <= i < n * n or st["board"][i] == ".":
                raise ValueError("Tap a stone.")
            g, _ = group(st["board"], n, i)
            dead = set(st["dead"])
            if i in dead:
                dead -= g
            else:
                dead |= g
            st["dead"] = sorted(dead)
            st["accepted"] = []
            return
        if kind == "accept":
            if seat not in st["accepted"]:
                st["accepted"].append(seat)
            if len(st["accepted"]) == 2:
                finish(st)
            return
        if kind == "resume":
            st["phase"], st["passes"], st["dead"], st["accepted"] = "play", 0, [], []
            st["turn"] = 1 - seat
            return
        raise ValueError("Mark dead stones, then accept.")
    if seat != st["turn"]:
        raise ValueError("It isn't your turn.")
    if kind == "pass":
        st["passes"] += 1
        st["last"] = "pass"
        st["moves"] += 1
        st["turn"] = 1 - seat
        if st["passes"] >= 2:
            st["phase"] = "score"
            st["dead"] = guess_dead(st)
            st["accepted"] = []
        return
    if kind != "move":
        raise ValueError("Unknown action.")
    i = a.get("i")
    if not isinstance(i, int) or not 0 <= i < n * n:
        raise ValueError("Tap a point on the board.")
    nb, cap = legal(st, i, COLOR[seat])
    if nb is None:
        raise ValueError("You can't play there (occupied, no liberties, or it would repeat a position).")
    st["board"] = nb
    st["seen"].append(zlib.crc32(nb.encode()))
    st["caps"][seat] += cap
    st["last"] = i
    st["passes"] = 0
    st["moves"] += 1
    st["turn"] = 1 - seat
    st["note"] = ("captured %d" % cap) if cap else None
    if st["moves"] > n * n * 3:
        st["phase"], st["dead"], st["accepted"] = "score", guess_dead(st), []


def guess_dead(st):
    """A first guess at dead stones: groups with one liberty, or two, sitting inside the other side's area."""
    b, n = st["board"], st["n"]
    _, _, owner = area(b, n)
    dead, seen = set(), set()
    for i in range(n * n):
        if b[i] == "." or i in seen:
            continue
        g, libs = group(b, n, i)
        seen |= g
        opp = "w" if b[i] == "b" else "b"
        if len(libs) <= 1 or (len(libs) <= 2 and len(g) <= 3 and all(owner[k] in (opp, "") for k in libs) and
                              sum(1 for j in g for k in nbrs(n, j) if b[k] == opp) >= len(g) * 2):
            dead |= g
    return sorted(dead)


def view(st, seat):
    v = {"phase": st["phase"], "n": st["n"], "sizes": SIZES, "board": st["board"], "turn": turn(st), "waiting": waiting(st),
         "caps": st["caps"], "last": st["last"], "passes": st["passes"], "moves": st["moves"], "dead": st["dead"],
         "accepted": st["accepted"], "note": st["note"], "komi": KOMI, "result": st["result"], "draw_offer": None}
    if st["phase"] in ("score",) or st["result"]:
        bs, ws, owner = area(st["board"], st["n"], st["dead"]) if st["board"] else (0, 0, [])
        v["score"] = [bs, ws + KOMI]
        v["owner"] = "".join(o or "." for o in owner)
    return v


# ---------------------------------------------------------------- computer
def own_eye(b, n, i, col):
    if b[i] != ".":
        return False
    if any(b[k] != col for k in nbrs(n, i)):
        return False
    r, c = divmod(i, n)
    diag = [(r + dr) * n + c + dc for dr, dc in ((1, 1), (1, -1), (-1, 1), (-1, -1)) if 0 <= r + dr < n and 0 <= c + dc < n]
    opp = "w" if col == "b" else "b"
    bad = sum(1 for k in diag if b[k] == opp)
    return bad == 0 or (len(diag) == 4 and bad == 1)


def evaluate_move(st, i, col, level, rng, owner):
    b, n = st["board"], st["n"]
    nb, cap = legal(st, i, col)
    if nb is None or own_eye(b, n, i, col):
        return None
    opp = "w" if col == "b" else "b"
    v = cap * 12.0
    g, libs = group(nb, n, i)
    if len(libs) == 1:
        v -= 6.0 * len(g) + (0 if cap else 4)
    elif len(libs) == 2:
        v -= 0.5
    for k in nbrs(n, i):
        if b[k] == col:
            og, ol = group(b, n, k)
            if len(ol) == 1 and len(libs) >= 2:
                v += 9.0 * len(og)                 # saves a group in atari
        elif b[k] == opp:
            og, ol = group(nb, n, k)
            if len(ol) == 1:
                v += 3.0 + len(og)                 # puts them in atari
            elif len(ol) == 2:
                v += 0.6
    r, c = divmod(i, n)
    line = min(r, c, n - 1 - r, n - 1 - c)
    stones = n * n - b.count(".")
    if stones < n * n * 0.15:                      # opening: third and fourth lines, corners first
        v += {0: -3, 1: -1, 2: 2.2, 3: 2.0}.get(line, 1.0)
        corner = min(r, n - 1 - r) <= 4 and min(c, n - 1 - c) <= 4
        v += 1.2 if corner else 0
    else:
        v += -1.5 if line == 0 else 0
    # territory: don't play inside an area that's already yours
    if owner[i] == col:
        v -= 5
    elif owner[i] == opp:
        v -= 1.5
    near = sum(1 for k in nbrs(n, i) if b[k] != ".")
    v += 0.4 * near if stones else 0
    noise = {"easy": 6.0, "medium": 1.5, "hard": 0.4}.get(level, 1.5)
    return v + rng.random() * noise


_OFF = {}


def influence(b, n, col):
    """Rough territory estimate for col: every empty point leans toward the nearer, stronger color (radius 3)."""
    if n not in _OFF:
        _OFF[n] = [[j for j in range(n * n) if abs(j // n - i // n) + abs(j % n - i % n) <= 3 and j != i] for i in range(n * n)]
    tot = 0
    for i in range(n * n):
        if b[i] != ".":
            continue
        s = 0.0
        for j in _OFF[n][i]:
            x = b[j]
            if x != ".":
                d = abs(j // n - i // n) + abs(j % n - i % n)
                s += (1.0 if x == col else -1.0) / d
        tot += 1 if s > 0.3 else -1 if s < -0.3 else 0
    return tot


def bot(st, seat, level, rng=random):
    if st["result"] or seat not in waiting(st):
        return None
    if st["phase"] == "pick":
        return {"type": "start", "n": 9}
    if st["phase"] == "score":
        return {"type": "accept"}
    col, n, b = COLOR[seat], st["n"], st["board"]
    empties = [i for i in range(n * n) if b[i] == "."]
    if len(empties) > 120:
        empties = rng.sample(empties, 120)
    best, bv = None, None
    _, _, owner = area(b, n)
    for i in empties:
        v = evaluate_move(st, i, col, level, rng, owner)
        if v is not None and (bv is None or v > bv):
            best, bv = i, v
    if level != "easy" and best is not None:
        # look one move ahead on the best few: which leaves the better territory estimate?
        cands = []
        for i in empties:
            v = evaluate_move(st, i, col, level, rng, owner)
            if v is not None:
                cands.append((v, i))
        cands.sort(reverse=True)
        top = cands[:12 if level == "hard" else 6]
        scored = []
        for v, i in top:
            nb, _ = legal(st, i, col)
            scored.append((v + (0.6 if level == "hard" else 0.3) * influence(nb, n, col), i))
        best, bv = max(scored)[1], max(cands)[0]
    unsettled = sum(1 for i in range(n * n) if b[i] == "." and owner[i] == "")
    if best is None or (bv < 0.5 and (unsettled == 0 or st["passes"])) or bv < -3:
        return {"type": "pass"}
    return {"type": "move", "i": best}

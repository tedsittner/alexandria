"""Four in a Row: 7 columns x 6 rows, drop a disc, four in a row (any direction) wins. Seat 0 = Yellow, moves first.
Board: 42 characters, row 0 at the top; '.' empty, 'y' / 'r' discs."""
import random
import time

ID = "fourinarow"
CATEGORY = "board"
TITLE = "Four in a Row"
BLURB = "Drop discs, get four in a row. Quick games, good for kids."
SEATS = (2, 2)
SEAT_NAMES = ["Yellow", "Red"]
LEVELS = ["easy", "medium", "hard"]
W, H = 7, 6
DISC = "yr"


def new(nseats, rng=random):
    return {"board": "." * 42, "turn": 0, "last": None, "result": None, "line": None, "moves": 0, "draw_offer": None}


def turn(st):
    return None if st["result"] else st["turn"]


def result(st):
    return st["result"]


def legal(board):
    return [c for c in range(W) if board[c] == "."]


def drop(board, col, d):
    for r in range(H - 1, -1, -1):
        i = r * W + col
        if board[i] == ".":
            return board[:i] + d + board[i + 1:], i
    return None, None


LINES = []
for r in range(H):
    for c in range(W):
        for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
            cells = [(r + k * dr, c + k * dc) for k in range(4)]
            if all(0 <= rr < H and 0 <= cc < W for rr, cc in cells):
                LINES.append([rr * W + cc for rr, cc in cells])


def winner_line(board):
    for ln in LINES:
        a = board[ln[0]]
        if a != "." and all(board[i] == a for i in ln):
            return ln
    return None


def view(st, seat):
    return {"board": st["board"], "turn": turn(st), "last": st["last"], "line": st["line"], "result": st["result"],
            "moves": legal(st["board"]) if seat == st["turn"] and not st["result"] else [], "draw_offer": st["draw_offer"]}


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
    col = a.get("col")
    if col not in legal(st["board"]):
        raise ValueError("That column is full.")
    st["board"], i = drop(st["board"], col, DISC[seat])
    st["last"] = i
    st["moves"] += 1
    st["draw_offer"] = None
    ln = winner_line(st["board"])
    if ln:
        st["line"] = ln
        st["result"] = {"winner": seat, "why": "Four in a row"}
    elif not legal(st["board"]):
        st["result"] = {"winner": None, "why": "The board is full"}
    else:
        st["turn"] = 1 - seat


# ---------------------------------------------------------------- computer
ORDER = [3, 2, 4, 1, 5, 0, 6]


def evaluate(board, d):
    o = "r" if d == "y" else "y"
    s = 0
    for ln in LINES:
        cells = [board[i] for i in ln]
        m, t = cells.count(d), cells.count(o)
        if m and not t:
            s += (0, 1, 4, 20)[m] if m < 4 else 10000
        elif t and not m:
            s -= (0, 1, 5, 25)[t] if t < 4 else 10000
    for r in range(H):
        if board[r * W + 3] == d:
            s += 3
        elif board[r * W + 3] == o:
            s -= 3
    return s


class _T(Exception):
    pass


def negamax(board, d, depth, a, b, deadline, cnt):
    cnt[0] += 1
    if cnt[0] & 511 == 0 and time.time() > deadline:
        raise _T
    o = "r" if d == "y" else "y"
    moves = [c for c in ORDER if board[c] == "."]
    if not moves:
        return 0
    for c in moves:                       # win now
        nb, _ = drop(board, c, d)
        if winner_line(nb):
            return 100000 + depth
    if depth == 0:
        return evaluate(board, d)
    best = -10 ** 9
    for c in moves:
        nb, _ = drop(board, c, d)
        v = -negamax(nb, o, depth - 1, -b, -a, deadline, cnt)
        if v > best:
            best = v
        a = max(a, v)
        if a >= b:
            break
    return best


def bot(st, seat, level, rng=random):
    if st["result"]:
        return None
    if st["draw_offer"] is not None and st["draw_offer"] != seat:
        return {"type": "accept_draw" if evaluate(st["board"], DISC[seat]) < -30 else "decline_draw"}
    if st["turn"] != seat:
        return None
    d, board = DISC[seat], st["board"]
    o = "r" if d == "y" else "y"
    moves = legal(board)
    if level == "easy":
        for c in moves:
            if winner_line(drop(board, c, d)[0]):
                return {"type": "move", "col": c}
        if rng.random() < 0.5:
            return {"type": "move", "col": rng.choice(moves)}
        maxd, think = 2, 0.3
    elif level == "medium":
        maxd, think = 5, 0.8
    else:
        maxd, think = 42, 1.5
    deadline = time.time() + think
    best = rng.choice(moves)
    cnt = [0]
    for depth in range(1, maxd + 1):
        try:
            scored = []
            for c in [c for c in ORDER if c in moves]:
                nb, _ = drop(board, c, d)
                if winner_line(nb):
                    return {"type": "move", "col": c}
                scored.append((-negamax(nb, o, depth - 1, -10 ** 9, 10 ** 9, deadline, cnt), c))
            top = max(v for v, _ in scored)
            best = rng.choice([c for v, c in scored if v == top])
            if abs(top) > 50000:
                break
        except _T:
            break
    return {"type": "move", "col": best}

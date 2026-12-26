"""Checkers (American / English draughts) for the Alexandria game service.

Board: 64 characters, row 0 at the top (Red's home row), row 7 at the bottom (Black's home row).
  '.' empty light/dark square, 'b' black man, 'B' black king, 'r' red man, 'R' red king.
Seat 0 plays Black and moves first; seat 1 plays Red.
A move is a path of square numbers (row * 8 + col): [from, to] for a step, [from, a, b, ...] for jumps.
Rules: men move and jump diagonally forward, kings one square in any diagonal direction; jumping is
compulsory and a multi-jump must be finished, but any capturing sequence may be chosen; a man that
reaches the far row is crowned and that ends the move. A player with no legal move loses. Draw by
agreement, or after 40 moves each with no capture and no man moved.
"""
import random
import time

ID = "checkers"
CATEGORY = "board"
TITLE = "Checkers"
BLURB = "Classic 8 x 8 checkers. Jumps are compulsory. Play a friend or the computer."
SEATS = (2, 2)
SEAT_NAMES = ["Black", "Red"]
LEVELS = ["easy", "medium", "hard"]
QUIET_LIMIT = 80          # half-moves with no capture and no man moved -> draw

COLOR = ("b", "r")
FWD = {"b": (-1,), "r": (1,)}
ALL = (-1, 1)


def start_board():
    rows = []
    for r in range(8):
        for c in range(8):
            dark = (r + c) % 2 == 1
            rows.append("r" if dark and r < 3 else "b" if dark and r > 4 else ".")
    return "".join(rows)


def side(p):
    return "b" if p in "bB" else "r" if p in "rR" else None


def dirs(p):
    drs = ALL if p in "BR" else FWD[p]
    return [(dr, dc) for dr in drs for dc in (-1, 1)]


def crown_row(p):
    return 0 if p == "b" else 7 if p == "r" else None


def _jumps(board, sq, piece, path, taken, out):
    """Depth-first search of capture sequences from sq. board is a list; captured men stay as 'x'
    until the move ends (they block landing and cannot be jumped twice)."""
    r, c = divmod(sq, 8)
    me = side(piece)
    found = False
    for dr, dc in dirs(piece):
        mr, mc, lr, lc = r + dr, c + dc, r + 2 * dr, c + 2 * dc
        if not (0 <= lr < 8 and 0 <= lc < 8):
            continue
        mid, land = mr * 8 + mc, lr * 8 + lc
        victim = board[mid]
        if victim in ".x" or side(victim) == me or board[land] != ".":
            continue
        found = True
        board[sq], board[mid], board[land] = ".", "x", piece
        newpath = path + [land]
        if piece in "br" and lr == crown_row(piece):
            out.append(newpath)                      # crowning ends the move
        else:
            _jumps(board, land, piece, newpath, taken + [mid], out)
        board[sq], board[mid], board[land] = piece, victim, "."
    if not found and len(path) > 1:
        out.append(path)


def legal_moves(board, color):
    b = list(board)
    jumps, steps = [], []
    for sq, p in enumerate(b):
        if side(p) != color:
            continue
        _jumps(b, sq, p, [sq], [], jumps)
        if jumps:
            continue
        r, c = divmod(sq, 8)
        for dr, dc in dirs(p):
            nr, nc = r + dr, c + dc
            if 0 <= nr < 8 and 0 <= nc < 8 and b[nr * 8 + nc] == ".":
                steps.append([sq, nr * 8 + nc])
    return jumps if jumps else steps


def is_jump(path):
    return abs(path[1] - path[0]) in (14, 18)


def play(board, path):
    """Return (new_board, captured_squares, crowned, man_moved)."""
    b = list(board)
    piece = b[path[0]]
    captured = []
    if is_jump(path):
        for a, z in zip(path, path[1:]):
            captured.append((a + z) // 2)
    for sq in captured:
        b[sq] = "."
    b[path[0]] = "."
    end = path[-1]
    crowned = piece in "br" and end // 8 == crown_row(piece)
    b[end] = piece.upper() if crowned else piece
    return "".join(b), captured, crowned, piece in "br"


# ---------------------------------------------------------------- game interface
def new(nseats, rng=random):
    return {"board": start_board(), "turn": 0, "last": None, "captured": [], "quiet": 0, "plies": 0,
            "result": None, "draw_offer": None}


def turn(st):
    return None if st["result"] else st["turn"]


def result(st):
    return st["result"]


def view(st, seat):
    color = COLOR[st["turn"]]
    moves = legal_moves(st["board"], color) if not st["result"] else []
    counts = {k: st["board"].count(k) for k in "bBrR"}
    return {"board": st["board"], "turn": turn(st), "last": st["last"], "captured": st["captured"],
            "moves": moves if seat == st["turn"] and not st["result"] else [],
            "must_jump": bool(moves) and is_jump(moves[0]), "counts": counts,
            "plies": st["plies"], "quiet": st["quiet"], "quiet_limit": QUIET_LIMIT,
            "draw_offer": st["draw_offer"], "result": st["result"]}


def _finish(st, winner, why):
    st["result"] = {"winner": winner, "why": why}
    st["draw_offer"] = None


def act(st, seat, a):
    kind = a.get("type")
    if st["result"]:
        raise ValueError("The game is over.")
    if kind == "resign":
        _finish(st, 1 - seat, "%s resigned" % SEAT_NAMES[seat])
        return
    if kind == "offer_draw":
        if st["draw_offer"] is not None:
            raise ValueError("A draw is already offered.")
        st["draw_offer"] = seat
        return
    if kind in ("accept_draw", "decline_draw"):
        if st["draw_offer"] is None or st["draw_offer"] == seat:
            raise ValueError("There is no draw offer to answer.")
        if kind == "accept_draw":
            _finish(st, None, "Draw agreed")
        else:
            st["draw_offer"] = None
        return
    if kind != "move":
        raise ValueError("Unknown action.")
    if seat != st["turn"]:
        raise ValueError("It isn't your turn.")
    path = a.get("path")
    moves = legal_moves(st["board"], COLOR[seat])
    if not isinstance(path, list) or path not in moves:
        raise ValueError("That move isn't allowed.")
    board, captured, crowned, man = play(st["board"], path)
    st.update(board=board, last=path, captured=captured, plies=st["plies"] + 1,
              quiet=0 if (captured or man) else st["quiet"] + 1, turn=1 - seat)
    if st["draw_offer"] == 1 - seat:
        st["draw_offer"] = None                  # moving instead of answering declines the offer
    if not legal_moves(board, COLOR[st["turn"]]):
        _finish(st, seat, "%s has no moves left" % SEAT_NAMES[st["turn"]])
    elif st["quiet"] >= QUIET_LIMIT:
        _finish(st, None, "Draw: 40 moves each with no capture and no man moved")


# ---------------------------------------------------------------- computer player
VAL = {"b": 100, "r": 100, "B": 165, "R": 165}


def evaluate(board, color):
    """Score from color's point of view."""
    s = 0
    nb = nr = 0
    for sq, p in enumerate(board):
        if p in ".x":
            continue
        r, c = divmod(sq, 8)
        v = VAL[p]
        if p == "b":
            v += (7 - r) * 3 + (6 if r == 7 else 0)          # advance; keep the back row guarded
        elif p == "r":
            v += r * 3 + (6 if r == 0 else 0)
        else:
            v += 6 - (abs(3.5 - r) + abs(3.5 - c))            # kings like the center
        if 2 <= c <= 5 and 2 <= r <= 5:
            v += 3
        if side(p) == "b":
            s += v
            nb += 1
        else:
            s -= v
            nr += 1
    if nb == 0:
        s = -10000
    elif nr == 0:
        s = 10000
    elif abs(s) > 60:
        # ahead: trade down, and send kings after the enemy so endgames get won instead of shuffled
        lead = 1 if s > 0 else -1
        s += lead * (24 - nb - nr) * 6
        hunter, prey = ("B", "r") if lead > 0 else ("R", "b")
        targets = [divmod(i, 8) for i, p in enumerate(board) if p.lower() == prey]
        for i, p in enumerate(board):
            if p == hunter and targets:
                r, c = divmod(i, 8)
                s -= lead * min(max(abs(r - tr), abs(c - tc)) for tr, tc in targets) * 2
    return s if color == "b" else -s


class _Timeout(Exception):
    pass


def _negamax(board, color, depth, alpha, beta, deadline, counter):
    counter[0] += 1
    if counter[0] & 1023 == 0 and time.time() > deadline:
        raise _Timeout
    moves = legal_moves(board, color)
    if not moves:
        return -9000 - depth                      # no move = loss; prefer slower losses
    if depth <= 0 and not is_jump(moves[0]):
        return evaluate(board, color)
    if depth <= -6:                               # cap capture-sequence extension
        return evaluate(board, color)
    other = "r" if color == "b" else "b"
    best = -99999
    for m in moves:
        nb = play(board, m)[0]
        v = -_negamax(nb, other, depth - 1, -beta, -alpha, deadline, counter)
        if v > best:
            best = v
        if v > alpha:
            alpha = v
        if alpha >= beta:
            break
    return best


def choose(board, color, level, rng=random, think=1.5):
    moves = legal_moves(board, color)
    if len(moves) == 1:
        return moves[0]
    other = "r" if color == "b" else "b"
    if level == "easy":
        if rng.random() < 0.4:
            return rng.choice(moves)
        maxdepth, think = 1, 0.5
    elif level == "medium":
        maxdepth, think = 4, 1.0
    else:
        maxdepth = 20
    deadline = time.time() + think
    order = list(moves)
    rng.shuffle(order)
    best_move = order[0]
    counter = [0]
    for depth in range(1, maxdepth + 1):
        try:
            scored = []
            alpha = -99999
            for m in order:
                v = -_negamax(play(board, m)[0], other, depth - 1, -99999, -alpha, deadline, counter)
                scored.append((v, m))
                alpha = max(alpha, v)
            scored.sort(key=lambda t: -t[0])
            top = scored[0][0]
            ties = [m for v, m in scored if v == top]
            best_move = rng.choice(ties)
            order = [m for v, m in scored]
            if abs(top) > 8000:
                break
        except _Timeout:
            break
    return best_move


def bot(st, seat, level, rng=random):
    """Next action for a computer player in this seat, or None."""
    if st["result"]:
        return None
    color = COLOR[seat]
    if st["draw_offer"] is not None and st["draw_offer"] != seat:
        ahead = evaluate(st["board"], color)
        return {"type": "accept_draw" if ahead < -40 or level == "easy" else "decline_draw"}
    if st["turn"] != seat:
        return None
    return {"type": "move", "path": choose(st["board"], color, level, rng)}

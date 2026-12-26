"""Chess with the full rules: castling, en passant, promotion, check, checkmate, stalemate, the 50-move rule,
threefold repetition, insufficient material, draw offers and resigning. Seat 0 plays White.

Board: 64 characters, index 0 = a8 ... 63 = h1; '.' empty, PNBRQK white, pnbrqk black.
A move is [from, to] or [from, to, "q"|"r"|"b"|"n"] for a promotion.
Computer: Stockfish if it is installed on the Pi (apt package 'stockfish'), otherwise a small built-in engine.
"""
import os
import random
import shutil
import subprocess
import time

ID = "chess"
CATEGORY = "board"
TITLE = "Chess"
BLURB = "Full chess rules. Play a friend or the computer (Stockfish when it's installed on the Pi)."
SEATS = (2, 2)
SEAT_NAMES = ["White", "Black"]
LEVELS = ["easy", "medium", "hard"]
START = "rnbqkbnrpppppppp" + "." * 32 + "PPPPPPPPRNBQKBNR"
N_OFF = [(-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1)]
K_OFF = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
DIAG = [(-1, -1), (-1, 1), (1, -1), (1, 1)]
ORTH = [(-1, 0), (1, 0), (0, -1), (0, 1)]
FILES = "abcdefgh"


def white(p):
    return p.isupper()


def sqname(i):
    return FILES[i % 8] + str(8 - i // 8)


def attacked(b, sq, by_white):
    r, c = divmod(sq, 8)
    pawn, knight, king, bishop, rook, queen = ("PNKBRQ" if by_white else "pnkbrq")
    pr = r + 1 if by_white else r - 1                 # white pawns attack upward (towards row 0)
    for dc in (-1, 1):
        if 0 <= pr < 8 and 0 <= c + dc < 8 and b[pr * 8 + c + dc] == pawn:
            return True
    for dr, dc in N_OFF:
        rr, cc = r + dr, c + dc
        if 0 <= rr < 8 and 0 <= cc < 8 and b[rr * 8 + cc] == knight:
            return True
    for dr, dc in K_OFF:
        rr, cc = r + dr, c + dc
        if 0 <= rr < 8 and 0 <= cc < 8 and b[rr * 8 + cc] == king:
            return True
    for dirs, pieces in ((DIAG, (bishop, queen)), (ORTH, (rook, queen))):
        for dr, dc in dirs:
            rr, cc = r + dr, c + dc
            while 0 <= rr < 8 and 0 <= cc < 8:
                p = b[rr * 8 + cc]
                if p != ".":
                    if p in pieces:
                        return True
                    break
                rr += dr
                cc += dc
    return False


def pseudo(b, wtm, castle, ep):
    out = []
    for i, p in enumerate(b):
        if p == "." or white(p) != wtm:
            continue
        r, c = divmod(i, 8)
        k = p.upper()
        if k == "P":
            d = -1 if wtm else 1
            start, last = (6, 0) if wtm else (1, 7)
            rr = r + d
            if 0 <= rr < 8 and b[rr * 8 + c] == ".":
                if rr == last:
                    out += [[i, rr * 8 + c, x] for x in "qrbn"]
                else:
                    out.append([i, rr * 8 + c])
                    if r == start and b[(r + 2 * d) * 8 + c] == ".":
                        out.append([i, (r + 2 * d) * 8 + c])
            for dc in (-1, 1):
                cc = c + dc
                if 0 <= rr < 8 and 0 <= cc < 8:
                    t = rr * 8 + cc
                    q = b[t]
                    if (q != "." and white(q) != wtm) or t == ep:
                        if rr == last:
                            out += [[i, t, x] for x in "qrbn"]
                        else:
                            out.append([i, t])
        elif k in "NK":
            for dr, dc in (N_OFF if k == "N" else K_OFF):
                rr, cc = r + dr, c + dc
                if 0 <= rr < 8 and 0 <= cc < 8:
                    q = b[rr * 8 + cc]
                    if q == "." or white(q) != wtm:
                        out.append([i, rr * 8 + cc])
            if k == "K":
                home = 60 if wtm else 4
                if i == home and not attacked(b, i, not wtm):
                    ks, qs = ("K", "Q") if wtm else ("k", "q")
                    rook = "R" if wtm else "r"
                    if ks in castle and b[i + 1] == "." and b[i + 2] == "." and b[i + 3] == rook and \
                            not attacked(b, i + 1, not wtm) and not attacked(b, i + 2, not wtm):
                        out.append([i, i + 2])
                    if qs in castle and b[i - 1] == "." and b[i - 2] == "." and b[i - 3] == "." and b[i - 4] == rook and \
                            not attacked(b, i - 1, not wtm) and not attacked(b, i - 2, not wtm):
                        out.append([i, i - 2])
        else:
            dirs = DIAG if k == "B" else ORTH if k == "R" else DIAG + ORTH
            for dr, dc in dirs:
                rr, cc = r + dr, c + dc
                while 0 <= rr < 8 and 0 <= cc < 8:
                    q = b[rr * 8 + cc]
                    if q == ".":
                        out.append([i, rr * 8 + cc])
                    else:
                        if white(q) != wtm:
                            out.append([i, rr * 8 + cc])
                        break
                    rr += dr
                    cc += dc
    return out


def make(b, castle, ep, m):
    """Apply move m; returns (board, castle, ep, captured_piece, pawn_or_capture)."""
    f, t = m[0], m[1]
    L = list(b)
    p = L[f]
    cap = L[t]
    L[f] = "."
    if p in "Pp" and t == ep and cap == ".":
        csq = t + 8 if p == "P" else t - 8
        cap = L[csq]
        L[csq] = "."
    if len(m) > 2:
        L[t] = m[2].upper() if p == "P" else m[2]
    else:
        L[t] = p
    if p in "Kk" and abs(t - f) == 2:
        if t > f:
            L[f + 1], L[f + 3] = L[f + 3], "."
        else:
            L[f - 1], L[f - 4] = L[f - 4], "."
    nep = (f + t) // 2 if p in "Pp" and abs(t - f) == 16 else -1
    for sq, rights in ((60, "KQ"), (4, "kq"), (63, "K"), (56, "Q"), (7, "k"), (0, "q")):
        if f == sq or t == sq:
            castle = "".join(x for x in castle if x not in rights)
    return "".join(L), castle, nep, cap, p in "Pp" or cap != "."


def king_sq(b, wtm):
    return b.find("K" if wtm else "k")


def legal_moves(b, wtm, castle, ep):
    out = []
    for m in pseudo(b, wtm, castle, ep):
        nb = make(b, castle, ep, m)[0]
        if not attacked(nb, king_sq(nb, wtm), not wtm):
            out.append(m)
    return out


def fen(st):
    rows = []
    b = st["board"]
    for r in range(8):
        s, n = "", 0
        for c in range(8):
            p = b[r * 8 + c]
            if p == ".":
                n += 1
            else:
                s += (str(n) if n else "") + p
                n = 0
        rows.append(s + (str(n) if n else ""))
    return "%s %s %s %s %d %d" % ("/".join(rows), "w" if st["turn"] == 0 else "b", st["castle"] or "-",
                                  sqname(st["ep"]) if st["ep"] >= 0 else "-", st["half"], st["full"])


def poskey(st):
    return " ".join(fen(st).split()[:4])


def insufficient(b):
    pieces = [p for p in b if p not in ".Kk"]
    if not pieces:
        return True
    if len(pieces) == 1 and pieces[0] in "NBnb":
        return True
    return False


# ---------------------------------------------------------------- game interface
def new(nseats, rng=random):
    st = {"board": START, "turn": 0, "castle": "KQkq", "ep": -1, "half": 0, "full": 1, "reps": {}, "last": None,
          "captured": [[], []], "moves": [], "result": None, "draw_offer": None}
    st["reps"][poskey(st)] = 1
    return st


def turn(st):
    return None if st["result"] else st["turn"]


def result(st):
    return st["result"]


def view(st, seat):
    wtm = st["turn"] == 0
    legal = legal_moves(st["board"], wtm, st["castle"], st["ep"]) if not st["result"] else []
    check = attacked(st["board"], king_sq(st["board"], wtm), not wtm)
    return {"board": st["board"], "turn": turn(st), "last": st["last"], "check": king_sq(st["board"], wtm) if check else None,
            "moves": legal if seat == st["turn"] else [], "captured": st["captured"], "history": st["moves"][-40:],
            "full": st["full"], "result": st["result"], "draw_offer": st["draw_offer"], "half": st["half"]}


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    if kind == "resign":
        st["result"] = {"winner": 1 - seat, "why": "%s resigned" % SEAT_NAMES[seat]}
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
            st["result"] = {"winner": None, "why": "Draw agreed"}
        st["draw_offer"] = None
        return
    if kind != "move" or seat != st["turn"]:
        raise ValueError("It isn't your turn.")
    m = a.get("move")
    wtm = seat == 0
    legal = legal_moves(st["board"], wtm, st["castle"], st["ep"])
    if not isinstance(m, list) or m not in legal:
        raise ValueError("That move isn't allowed.")
    p = st["board"][m[0]]
    nb, castle, ep, cap, reset = make(st["board"], st["castle"], st["ep"], m)
    if cap != ".":
        st["captured"][seat].append(cap)
    note = sqname(m[0]) + ("x" if cap != "." else "-") + sqname(m[1]) + ("=" + m[2].upper() if len(m) > 2 else "")
    if p in "Kk" and abs(m[1] - m[0]) == 2:
        note = "O-O" if m[1] > m[0] else "O-O-O"
    st.update(board=nb, castle=castle, ep=ep, half=0 if reset else st["half"] + 1, last=[m[0], m[1]], turn=1 - seat)
    if seat == 1:
        st["full"] += 1
    if st["draw_offer"] == 1 - seat:
        st["draw_offer"] = None
    k = poskey(st)
    st["reps"][k] = st["reps"].get(k, 0) + 1
    nwtm = not wtm
    replies = legal_moves(nb, nwtm, castle, ep)
    check = attacked(nb, king_sq(nb, nwtm), wtm)
    st["moves"].append(note + ("#" if check and not replies else "+" if check else ""))
    if not replies:
        st["result"] = {"winner": seat, "why": "Checkmate"} if check else {"winner": None, "why": "Stalemate"}
    elif st["half"] >= 100:
        st["result"] = {"winner": None, "why": "Draw: 50 moves with no capture or pawn move"}
    elif st["reps"][k] >= 3:
        st["result"] = {"winner": None, "why": "Draw: the same position three times"}
    elif insufficient(nb):
        st["result"] = {"winner": None, "why": "Draw: not enough pieces left to checkmate"}


# ---------------------------------------------------------------- computer
SF = shutil.which("stockfish") or ("/usr/games/stockfish" if os.path.exists("/usr/games/stockfish") else None)


def stockfish_move(st, level):
    """Ask Stockfish for a move. The pipe stays open until 'bestmove' arrives: closing stdin early makes
    Stockfish stop searching at once (a near-random move)."""
    opts, ms = {"easy": ({"UCI_LimitStrength": "true", "UCI_Elo": "1350"}, 300),
                "medium": ({"UCI_LimitStrength": "true", "UCI_Elo": "1900"}, 600),
                "hard": ({"Threads": "2", "Hash": "64"}, 1500)}[level]
    try:
        p = subprocess.Popen([SF], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
    except Exception:
        return None
    best = None
    try:
        cmds = "uci\n" + "".join("setoption name %s value %s\n" % kv for kv in opts.items()) + \
               "isready\nposition fen %s\ngo movetime %d\n" % (fen(st), ms)
        p.stdin.write(cmds)
        p.stdin.flush()
        deadline = time.time() + ms / 1000.0 + 10
        while time.time() < deadline:
            line = p.stdout.readline()
            if not line:
                break
            if line.startswith("bestmove"):
                mv = line.split()[1]
                if mv not in ("(none)", "0000"):
                    f = FILES.index(mv[0]) + (8 - int(mv[1])) * 8
                    t = FILES.index(mv[2]) + (8 - int(mv[3])) * 8
                    best = [f, t] + ([mv[4]] if len(mv) > 4 else [])
                break
    except Exception:
        best = None
    finally:
        try:
            p.stdin.write("quit\n")
            p.stdin.flush()
        except Exception:
            pass
        try:
            p.wait(timeout=3)
        except Exception:
            p.kill()
    return best


VAL = {"P": 100, "N": 320, "B": 330, "R": 500, "Q": 900, "K": 0}
PST_P = [0] * 8 + [50] * 8 + [10, 10, 20, 30, 30, 20, 10, 10] + [5, 5, 10, 25, 25, 10, 5, 5] + [0, 0, 0, 20, 20, 0, 0, 0] + \
        [5, -5, -10, 0, 0, -10, -5, 5] + [5, 10, 10, -20, -20, 10, 10, 5] + [0] * 8
PST_N = [-50, -40, -30, -30, -30, -30, -40, -50, -40, -20, 0, 0, 0, 0, -20, -40, -30, 0, 10, 15, 15, 10, 0, -30,
         -30, 5, 15, 20, 20, 15, 5, -30, -30, 0, 15, 20, 20, 15, 0, -30, -30, 5, 10, 15, 15, 10, 5, -30,
         -40, -20, 0, 5, 5, 0, -20, -40, -50, -40, -30, -30, -30, -30, -40, -50]
PST_C = [(-10 if r in (0, 7) or c in (0, 7) else 0) + (10 if 2 <= r <= 5 and 2 <= c <= 5 else 0) for r in range(8) for c in range(8)]
PST_K = [-30] * 48 + [20, 20, 0, 0, 0, 0, 20, 20] + [20, 30, 10, 0, 0, 10, 30, 20]


def evaluate(b):
    s = 0
    for i, p in enumerate(b):
        if p == ".":
            continue
        k = p.upper()
        j = i if p.isupper() else (7 - i // 8) * 8 + i % 8      # mirror for black
        v = VAL[k] + (PST_P[j] if k == "P" else PST_N[j] if k == "N" else PST_K[j] if k == "K" else PST_C[j] // 2)
        s += v if p.isupper() else -v
    return s


class _T(Exception):
    pass


def search(b, wtm, castle, ep, depth, alpha, beta, deadline, cnt):
    cnt[0] += 1
    if cnt[0] & 255 == 0 and time.time() > deadline:
        raise _T
    if "K" not in b:
        return -99999 if wtm else 99999
    if "k" not in b:
        return 99999 if wtm else -99999
    stand = evaluate(b) * (1 if wtm else -1)
    if depth <= 0:
        if stand >= beta:
            return stand
        alpha = max(alpha, stand)
    moves = pseudo(b, wtm, castle, ep)
    moves.sort(key=lambda m: -(VAL.get(b[m[1]].upper(), 0) if b[m[1]] != "." else 0) - (800 if len(m) > 2 else 0))
    best = stand if depth <= 0 else -10 ** 6
    for m in moves:
        if depth <= 0 and b[m[1]] == "." and len(m) < 3:
            continue                                     # quiescence: captures and promotions only
        if depth <= -4:
            break
        if b[m[1]] in "Kk":
            return 99999
        nb, nc, ne, _, _ = make(b, castle, ep, m)
        v = -search(nb, not wtm, nc, ne, depth - 1, -beta, -alpha, deadline, cnt)
        if v > best:
            best = v
        if v > alpha:
            alpha = v
        if alpha >= beta:
            break
    return best


def builtin_move(st, level, rng):
    wtm = st["turn"] == 0
    b = st["board"]
    legal = legal_moves(b, wtm, st["castle"], st["ep"])
    if level == "easy" and rng.random() < 0.35:
        return rng.choice(legal)
    maxd, think = {"easy": (1, 0.5), "medium": (2, 1.0), "hard": (4, 2.0)}[level]
    deadline = time.time() + think
    order = list(legal)
    rng.shuffle(order)
    best = order[0]
    cnt = [0]
    for depth in range(1, maxd + 1):
        try:
            scored = []
            for m in order:
                nb, nc, ne, _, _ = make(b, st["castle"], st["ep"], m)
                scored.append((-search(nb, not wtm, nc, ne, depth - 1, -10 ** 6, 10 ** 6, deadline, cnt), m))
            scored.sort(key=lambda t: -t[0])
            order = [m for _, m in scored]
            best = order[0]
        except _T:
            break
    return best


def bot(st, seat, level, rng=random):
    if st["result"]:
        return None
    if st["draw_offer"] is not None and st["draw_offer"] != seat:
        score = evaluate(st["board"]) * (1 if seat == 0 else -1)
        return {"type": "accept_draw" if score < -150 else "decline_draw"}
    if st["turn"] != seat:
        return None
    m = stockfish_move(st, level) if SF else None
    legal = legal_moves(st["board"], seat == 0, st["castle"], st["ep"])
    if m not in legal:
        m = builtin_move(st, level, rng)
    return {"type": "move", "move": m}

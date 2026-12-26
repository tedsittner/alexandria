"""Hidden Armies for two players. 10 x 10 board with two lakes; 40 pieces each, ranks hidden from the opponent.
Setup: arrange your pieces in your four back rows (swap pieces, shuffle, then press Ready).
Play: move one piece one square forwards, backwards or sideways (scouts any distance in a straight line).
Bombs and the flag never move. Moving onto an enemy piece attacks it: both are shown; the higher rank wins,
equal ranks both go. Spy beats the Marshal (only when the spy attacks); Miners defuse bombs; anything else
that hits a bomb is lost. A scout that moves more than one square shows what it is. You may not move a piece
back and forth between the same two squares more than three times in a row. Capture the flag, or leave your
opponent without a move, to win.

Ranks: 10 Marshal, 9 General, 8 Colonel, 7 Major, 6 Captain, 5 Lieutenant, 4 Sergeant, 3 Miner, 2 Scout,
1 Spy, B (11) Bomb, F (0) Flag. Seat 0 is Red and moves first; Red sets up in rows 6-9.
"""
import random

ID = "hiddenarmies"
CATEGORY = "board"
TITLE = "Hidden Armies"
BLURB = "Hidden armies: set up your pieces in secret, then find and capture the enemy flag."
SEATS = (2, 2)
SEAT_NAMES = ["Red", "Blue"]
LEVELS = ["easy", "medium", "hard"]
BOT_DELAY = 0.6
N = 10
LAKES = {42, 43, 52, 53, 46, 47, 56, 57}
COUNTS = {10: 1, 9: 1, 8: 2, 7: 3, 6: 4, 5: 4, 4: 4, 3: 5, 2: 8, 1: 1, 11: 6, 0: 1}
NAMES = {10: "Marshal", 9: "General", 8: "Colonel", 7: "Major", 6: "Captain", 5: "Lieutenant", 4: "Sergeant",
         3: "Miner", 2: "Scout", 1: "Spy", 11: "Bomb", 0: "Flag"}
VALUE = {0: 1000, 10: 100, 9: 75, 8: 50, 7: 35, 6: 25, 5: 18, 4: 12, 3: 20, 2: 8, 1: 30, 11: 15}
_sys = random.SystemRandom()


def zone(seat):
    return range(60, 100) if seat == 0 else range(0, 40)


def all_ranks():
    return [r for r, n in COUNTS.items() for _ in range(n)]


def smart_setup(seat, rng=_sys):
    """A sensible random setup: flag on the back row guarded by bombs, strong pieces up front."""
    rows = [9, 8, 7, 6] if seat == 0 else [0, 1, 2, 3]       # back to front
    sq = lambda row, col: row * N + col
    layout = {}
    fc = rng.randrange(N)
    layout[sq(rows[0], fc)] = 0
    guards = [sq(rows[1], fc)] + [sq(rows[0], c) for c in (fc - 1, fc + 1) if 0 <= c < N]
    bombs = 6
    for g in guards:
        layout[g] = 11
        bombs -= 1
    free = [sq(r, c) for r in rows for c in range(N) if sq(r, c) not in layout]
    mid = [s for s in free if s // N in rows[1:3]]
    rng.shuffle(mid)
    for s in mid[:bombs]:
        layout[s] = 11
    rest = [r for r in all_ranks() if r not in (0, 11)]
    front = [s for s in free if s // N == rows[3] and s not in layout]
    back = [s for s in free if s not in layout and s // N != rows[3]]
    rng.shuffle(front)
    rng.shuffle(back)
    strong = [10, 9, 2, 2, 2, 8, 7, 6, 5, 4]          # mix for the front row
    pool = list(rest)
    for s in front:
        pick = next((r for r in strong if r in pool), pool[0])
        if pick in strong:
            strong.remove(pick)
        pool.remove(pick)
        layout[s] = pick
    rng.shuffle(pool)
    for s in back:
        layout[s] = pool.pop()
    return layout


def new(nseats, rng=random):
    board = [None] * 100
    for seat in (0, 1):
        for s, r in smart_setup(seat).items():
            board[s] = {"o": seat, "r": r, "rv": False, "mv": False}
    return {"board": board, "phase": "setup", "ready": [False, False], "turn": 0, "last": None, "lost": [[], []],
            "hist": [[], []], "result": None, "draw_offer": None, "moves": 0, "quiet": 0}


def waiting(st):
    if st["result"]:
        return []
    if st["phase"] == "setup":
        return [s for s in (0, 1) if not st["ready"][s]]
    return [st["turn"]]


def turn(st):
    return st["turn"] if st["phase"] == "play" and not st["result"] else None


def result(st):
    return st["result"]


def legal_moves(st, seat):
    b = st["board"]
    out = []
    for i, p in enumerate(b):
        if not p or p["o"] != seat or p["r"] in (0, 11):
            continue
        r, c = divmod(i, N)
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            rr, cc = r + dr, c + dc
            while 0 <= rr < N and 0 <= cc < N:
                j = rr * N + cc
                if j in LAKES:
                    break
                q = b[j]
                if q and q["o"] == seat:
                    break
                if not banned(st, seat, i, j):
                    out.append([i, j])
                if q or p["r"] != 2:
                    break
                rr += dr
                cc += dc
    return out


def banned(st, seat, f, t):
    h = st["hist"][seat]
    # three moves in a row of the same piece between the same two squares: the fourth is not allowed
    if len(h) >= 3 and h[-1] == [t, f] and h[-2] == [f, t] and h[-3] == [t, f]:
        return True
    return False


def battle(att, dfn):
    """'att' | 'def' | 'both' | 'flag'"""
    a, d = att["r"], dfn["r"]
    if d == 0:
        return "flag"
    if d == 11:
        return "att" if a == 3 else "def"
    if a == 1 and d == 10:
        return "att"
    if a == d:
        return "both"
    return "att" if a > d else "def"


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    b = st["board"]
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
    if st["phase"] == "setup":
        if st["ready"][seat] and kind != "unready":
            raise ValueError("You're ready; waiting for your opponent.")
        if kind == "swap":
            x, y = a.get("a"), a.get("b")
            z = zone(seat)
            if x not in z or y not in z:
                raise ValueError("Swap two of your own pieces.")
            b[x], b[y] = b[y], b[x]
            return
        if kind == "shuffle":
            for s, r in smart_setup(seat).items():
                b[s] = {"o": seat, "r": r, "rv": False, "mv": False}
            return
        if kind == "ready":
            st["ready"][seat] = True
            if all(st["ready"]):
                st["phase"] = "play"
            return
        if kind == "unready":
            st["ready"][seat] = False
            return
        raise ValueError("Set up your pieces first.")
    if kind != "move" or seat != st["turn"]:
        raise ValueError("It isn't your turn.")
    f, t = a.get("from"), a.get("to")
    if [f, t] not in legal_moves(st, seat):
        raise ValueError("That move isn't allowed.")
    p = b[f]
    dist = abs(f - t) if f // N == t // N else abs(f - t) // N
    if dist > 1:
        p["rv"] = True                         # a long move gives the scout away
    p["mv"] = True
    q = b[t]
    res = {"seat": seat, "from": f, "to": t, "piece": p["r"] if p["rv"] or q else None}
    if q:
        out = battle(p, q)
        res.update(battle=out, att=p["r"], dfn=q["r"])
        p["rv"] = q["rv"] = True
        if out == "flag":
            b[t], b[f] = p, None
            st["lost"][1 - seat].append(0)
            st["result"] = {"winner": seat, "why": "Captured the flag"}
        elif out == "att":
            st["lost"][1 - seat].append(q["r"])
            b[t], b[f] = p, None
        elif out == "def":
            st["lost"][seat].append(p["r"])
            b[f] = None
        else:
            st["lost"][seat].append(p["r"])
            st["lost"][1 - seat].append(q["r"])
            b[f] = b[t] = None
        st["quiet"] = 0
    else:
        b[t], b[f] = p, None
        st["quiet"] += 1
    st["hist"][seat] = (st["hist"][seat] + [[f, t]])[-6:]
    st["last"] = res
    st["moves"] += 1
    if st["result"]:
        return
    st["turn"] = 1 - seat
    if not legal_moves(st, st["turn"]):
        st["result"] = {"winner": seat, "why": "%s has no piece that can move" % SEAT_NAMES[st["turn"]]}
    elif st["quiet"] >= 400:
        st["result"] = {"winner": None, "why": "Draw: 200 moves each with no attack"}
    st["draw_offer"] = None if st["draw_offer"] == st["turn"] else st["draw_offer"]


def view(st, seat):
    b = st["board"]
    cells = []
    for i, p in enumerate(b):
        if not p:
            cells.append(None)
        elif p["o"] == seat or st["result"]:
            cells.append({"o": p["o"], "r": p["r"], "rv": p["rv"]})
        else:
            cells.append({"o": p["o"], "r": p["r"] if p["rv"] else None, "rv": p["rv"]})
    if st["phase"] == "setup" and seat is not None:
        cells = [c if c and c["o"] == seat else (None if not c else {"o": c["o"], "r": None, "rv": False}) for c in cells]
    return {"board": cells, "phase": st["phase"], "ready": st["ready"], "turn": turn(st), "last": st["last"],
            "lost": st["lost"], "moves": legal_moves(st, seat) if seat == st["turn"] and st["phase"] == "play" and not st["result"] else [],
            "result": st["result"], "draw_offer": st["draw_offer"], "names": NAMES}


# ---------------------------------------------------------------- computer
def unknown_dist(st, seat):
    """Counts of the opponent's ranks we haven't seen yet (moved pieces can't be bombs or the flag)."""
    left = dict(COUNTS)
    for r in st["lost"][1 - seat]:
        left[r] -= 1
    for p in st["board"]:
        if p and p["o"] != seat and p["rv"]:
            left[p["r"]] -= 1
    return {r: n for r, n in left.items() if n > 0}


def expected(att_rank, dist, moved):
    total = 0.0
    ev = 0.0
    for r, n in dist.items():
        if moved and r in (0, 11):
            continue
        out = battle({"r": att_rank}, {"r": r})
        v = {"flag": 1000, "att": VALUE[r], "def": -VALUE[att_rank], "both": VALUE[r] - VALUE[att_rank]}[out]
        ev += n * v
        total += n
    return ev / total if total else 0


def bot(st, seat, level, rng=random):
    if st["result"]:
        return None
    if st["draw_offer"] is not None and st["draw_offer"] != seat:
        mine = sum(VALUE[r] for r in st["lost"][1 - seat]) - sum(VALUE[r] for r in st["lost"][seat])
        return {"type": "accept_draw" if mine < -40 else "decline_draw"}
    if seat not in waiting(st):
        return None
    if st["phase"] == "setup":
        return {"type": "ready"}
    b = st["board"]
    moves = legal_moves(st, seat)
    if level == "easy":
        attacks = [m for m in moves if b[m[1]] and b[m[1]]["rv"] and battle(b[m[0]], b[m[1]]) in ("att", "flag")]
        m = rng.choice(attacks) if attacks and rng.random() < 0.7 else rng.choice(moves)
        return {"type": "move", "from": m[0], "to": m[1]}
    dist = unknown_dist(st, seat)
    fwd = -1 if seat == 0 else 1
    goals = [i for i, q in enumerate(b) if q and q["o"] != seat and not q["mv"] and not q["rv"]]
    best, bv = None, -1e9
    for f, t in moves:
        p, q = b[f], b[t]
        v = 0.0
        if q:
            if q["rv"]:
                out = battle(p, q)
                v = {"flag": 5000, "att": VALUE[q["r"]], "def": -VALUE[p["r"]] - 5, "both": VALUE[q["r"]] - VALUE[p["r"]]}[out]
            else:
                v = expected(p["r"], dist, q["mv"])
                if p["r"] == 2:
                    v += 10                                   # scouts are for finding things out
                if p["r"] >= 9 and not q["mv"]:
                    v -= 30                                   # don't throw the big pieces at possible bombs
        else:
            v += (t // N - f // N) * fwd * (1.5 if level == "hard" else 1)
            # close in on pieces that have never moved: the flag is one of them
            if goals and p["r"] not in (10, 9):
                dd = lambda x: min(abs(x // N - g // N) + abs(x % N - g % N) for g in goals)
                v += (dd(f) - dd(t)) * (2.5 if p["r"] == 3 else 1.2)
            # danger: known stronger enemy next to the destination
            r, c = divmod(t, N)
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                rr, cc = r + dr, c + dc
                if 0 <= rr < N and 0 <= cc < N:
                    e = b[rr * N + cc]
                    if e and e["o"] != seat:
                        if e["rv"] and battle(e, p) == "att":
                            v -= VALUE[p["r"]] * 0.9
                        elif not e["rv"] and level == "hard":
                            v -= max(0, -expected(p["r"], dist, e["mv"])) * 0.3
            if p["r"] == 10 and level == "hard":
                v -= 2                                       # keep the marshal back a little
        v += rng.random() * (0.8 if level == "medium" else 0.3)
        if v > bv:
            best, bv = (f, t), v
    return {"type": "move", "from": best[0], "to": best[1]}

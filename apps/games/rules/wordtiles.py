"""Word Tiles for 2 to 4 players (the computer can take seats). Standard 15 x 15 board, 100 tiles, seven-tile
racks. Place tiles in one row or column, joined to the tiles already down (the first word covers the centre
star); every word formed must be in the library's word list (ENABLE). Premium squares count only on the turn
they're covered; using all seven tiles earns 50 more. You may swap tiles (while the bag holds at least seven)
or pass. The game ends when the bag is empty and someone plays out (they gain the others' leftover tiles), or
after six scoreless turns in a row; leftover tiles count against their owner.
"""
import random
import time

from . import wordlist

ID = "wordtiles"
CATEGORY = "words"
TITLE = "Word Tiles"
BLURB = "The crossword board game for 2 to 4 players, checked against the library's word list. Best with the tablet upright."
SEATS = (2, 4)
SEAT_NAMES = ["Player 1", "Player 2", "Player 3", "Player 4"]
LEVELS = ["easy", "medium", "hard"]
N = 15
CENTER = 112
COUNTS = dict(A=9, B=2, C=2, D=4, E=12, F=2, G=3, H=2, I=9, J=1, K=1, L=4, M=2, N=6, O=8, P=2, Q=1, R=6, S=4, T=6, U=4,
              V=2, W=2, X=1, Y=2, Z=1)
COUNTS["?"] = 2
VALUE = dict(A=1, B=3, C=3, D=2, E=1, F=4, G=2, H=4, I=1, J=8, K=5, L=1, M=3, N=1, O=1, P=3, Q=10, R=1, S=1, T=1, U=1,
             V=4, W=4, X=8, Y=4, Z=10)
VALUE["?"] = 0
_P = {}
for rc in [(0, 0), (0, 7), (0, 14), (7, 0), (7, 14), (14, 0), (14, 7), (14, 14)]:
    _P[rc] = "TW"
for k in range(1, 5):
    for rc in [(k, k), (14 - k, 14 - k), (k, 14 - k), (14 - k, k)]:
        _P[rc] = "DW"
_P[(7, 7)] = "DW"
for rc in [(1, 5), (1, 9), (5, 1), (5, 5), (5, 9), (5, 13), (9, 1), (9, 5), (9, 9), (9, 13), (13, 5), (13, 9)]:
    _P[rc] = "TL"
for rc in [(0, 3), (0, 11), (2, 6), (2, 8), (3, 0), (3, 7), (3, 14), (6, 2), (6, 6), (6, 8), (6, 12), (7, 3), (7, 11),
           (8, 2), (8, 6), (8, 8), (8, 12), (11, 0), (11, 7), (11, 14), (12, 6), (12, 8), (14, 3), (14, 11)]:
    _P[rc] = "DL"
PREMIUM = [_P.get(divmod(i, N), "") for i in range(N * N)]
_sys = random.SystemRandom()
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def tile_value(t):
    return 0 if t.islower() else VALUE.get(t, 0)


# ---------------------------------------------------------------- words formed by a placement
def words_formed(board, placed):
    """placed: {idx: tile} (tile upper case, or lower case for a blank). Returns list of [(idx, tile), ...] words,
    or raises ValueError if the placement isn't one joined line."""
    idxs = sorted(placed)
    rows = {i // N for i in idxs}
    cols = {i % N for i in idxs}
    if len(rows) > 1 and len(cols) > 1:
        raise ValueError("Place your tiles in a single row or column.")
    get = lambda i: placed.get(i) or board[i]
    if len(idxs) == 1:
        horiz = True
        i = idxs[0]
        if not (i % N and board[i - 1]) and not (i % N < N - 1 and board[i + 1]):
            horiz = False
    else:
        horiz = len(rows) == 1
    step = 1 if horiz else N

    def line(i, st):
        a = i
        while (a % N if st == 1 else a // N) > 0 and get(a - st):
            a -= st
        out = []
        b = a
        while b < N * N and get(b) and (st == N or b // N == a // N):
            out.append((b, get(b)))
            if (b % N if st == 1 else b // N) == N - 1:
                break
            b += st
        return out
    main = line(idxs[0], step)
    if not all(i in [x for x, _ in main] for i in idxs):
        raise ValueError("Your tiles must make one word with no gaps.")
    words = [main] if len(main) > 1 else []
    cross = N if step == 1 else 1
    for i in idxs:
        w = line(i, cross)
        if len(w) > 1:
            words.append(w)
    return words


def score_words(words, placed):
    total = 0
    for w in words:
        s, mult = 0, 1
        for i, t in w:
            v = tile_value(t)
            if i in placed:
                p = PREMIUM[i]
                if p == "DL":
                    v *= 2
                elif p == "TL":
                    v *= 3
                elif p == "DW":
                    mult *= 2
                elif p == "TW":
                    mult *= 3
            s += v
        total += s * mult
    if len(placed) == 7:
        total += 50
    return total


def word_text(w):
    return "".join(t.upper() for _, t in w)


def check_play(board, rack, placement, first):
    placed = {}
    pool = list(rack)
    for item in placement:
        if not isinstance(item, list) or len(item) != 3:
            raise ValueError("Bad move.")
        i, letter, blank = item
        if not isinstance(i, int) or not 0 <= i < N * N or board[i] or i in placed:
            raise ValueError("Tiles have to go on empty squares.")
        letter = str(letter).upper()
        if letter not in LETTERS:
            raise ValueError("Bad letter.")
        need = "?" if blank else letter
        if need not in pool:
            raise ValueError("You don't have %s." % ("a blank" if blank else letter))
        pool.remove(need)
        placed[i] = letter.lower() if blank else letter
    if not placed:
        raise ValueError("Place at least one tile.")
    words = words_formed(board, placed)
    if first:
        if CENTER not in placed:
            raise ValueError("The first word has to cover the center star.")
        if not words:
            raise ValueError("The first word needs at least two letters.")
    else:
        touches = any(board[j] for i in placed for j in nbrs(i))
        if not touches:
            raise ValueError("Your word has to join the tiles already on the board.")
    bad = [word_text(w) for w in words if not wordlist.is_word(word_text(w))]
    if bad:
        raise ValueError("Not in the word list: %s" % ", ".join(bad))
    return placed, words, score_words(words, placed), pool


def nbrs(i):
    r, c = divmod(i, N)
    out = []
    if r:
        out.append(i - N)
    if r < N - 1:
        out.append(i + N)
    if c:
        out.append(i - 1)
    if c < N - 1:
        out.append(i + 1)
    return out


# ---------------------------------------------------------------- game interface
def draw_tiles(st, seat):
    while len(st["racks"][seat]) < 7 and st["bag"]:
        st["racks"][seat].append(st["bag"].pop())


def new(nseats, rng=random):
    bag = [t for t, n in COUNTS.items() for _ in range(n)]
    _sys.shuffle(bag)
    st = {"n": nseats, "board": [""] * (N * N), "bag": bag, "racks": [[] for _ in range(nseats)], "scores": [0] * nseats,
          "turn": rng.randrange(nseats), "scoreless": 0, "last": None, "log": [], "result": None, "draw_offer": None, "moves": 0}
    for s in range(nseats):
        draw_tiles(st, s)
    wordlist.load()
    return st


def turn(st):
    return None if st["result"] else st["turn"]


def result(st):
    return st["result"]


def finish(st, out_seat=None):
    left = [sum(VALUE[t] for t in r) for r in st["racks"]]
    for s in range(st["n"]):
        st["scores"][s] -= left[s]
    if out_seat is not None:
        st["scores"][out_seat] += sum(left)
    best = max(st["scores"])
    w = [i for i in range(st["n"]) if st["scores"][i] == best]
    st["result"] = {"winner": w[0] if len(w) == 1 else None, "winners": w, "totals": st["scores"],
                    "why": ("Played out" if out_seat is not None else "Six scoreless turns") + ": %d points" % best, "left": left}


def advance(st, seat, scored):
    st["scoreless"] = 0 if scored else st["scoreless"] + 1
    st["turn"] = (seat + 1) % st["n"]
    st["moves"] += 1
    if st["scoreless"] >= 6:
        finish(st)


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    if seat != st["turn"]:
        raise ValueError("It isn't your turn.")
    kind = a.get("type")
    if kind == "play":
        placed, words, pts, pool = check_play(st["board"], st["racks"][seat], a.get("tiles") or [], not any(st["board"]))
        for i, t in placed.items():
            st["board"][i] = t
        st["racks"][seat] = pool
        st["scores"][seat] += pts
        st["last"] = {"seat": seat, "tiles": sorted(placed), "words": [word_text(w) for w in words], "pts": pts, "bingo": len(placed) == 7}
        st["log"].append(st["last"])
        del st["log"][:-30]
        draw_tiles(st, seat)
        if not st["racks"][seat] and not st["bag"]:
            st["moves"] += 1
            finish(st, seat)
            return
        advance(st, seat, pts > 0)
        return
    if kind == "swap":
        tiles = a.get("tiles") or []
        if len(st["bag"]) < 7:
            raise ValueError("You can only swap while the bag has at least 7 tiles.")
        pool = list(st["racks"][seat])
        for t in tiles:
            if t not in pool:
                raise ValueError("You don't have those tiles.")
            pool.remove(t)
        if not tiles:
            raise ValueError("Choose tiles to swap.")
        st["racks"][seat] = pool
        draw_tiles(st, seat)
        st["bag"] += tiles
        _sys.shuffle(st["bag"])
        st["last"] = {"seat": seat, "swap": len(tiles)}
        st["log"].append(st["last"])
        advance(st, seat, False)
        return
    if kind == "pass":
        st["last"] = {"seat": seat, "pass": True}
        st["log"].append(st["last"])
        advance(st, seat, False)
        return
    if kind == "resign":
        if st["n"] != 2:
            raise ValueError("Resigning is only for two-player games.")
        st["result"] = {"winner": 1 - seat, "winners": [1 - seat], "why": "Opponent resigned"}
        return
    raise ValueError("Unknown action.")


def view(st, seat):
    v = {"n": st["n"], "board": st["board"], "premium": PREMIUM, "scores": st["scores"], "turn": turn(st), "bag": len(st["bag"]),
         "rack_counts": [len(r) for r in st["racks"]], "last": st["last"], "log": st["log"][-8:], "result": st["result"],
         "values": VALUE, "draw_offer": None, "scoreless": st["scoreless"]}
    if seat is not None:
        v["rack"] = st["racks"][seat]
    if st["result"]:
        v["racks"] = st["racks"]
    return v


# ---------------------------------------------------------------- computer player
def cross_checks(board, horiz):
    """For each empty square: (set of letters allowed by the perpendicular word, perpendicular word score base)."""
    step = N if horiz else 1
    out = {}
    for i in range(N * N):
        if board[i]:
            continue
        r, c = divmod(i, N)
        up, a = "", i
        while (a // N if step == N else a % N) > 0 and board[a - step]:
            a -= step
            up = board[a].upper() + up
        down, b = "", i
        while (b // N if step == N else b % N) < N - 1 and board[b + step]:
            b += step
            down += board[b].upper()
        if not up and not down:
            continue
        ok = {L for L in LETTERS if wordlist.is_word(up + L + down)}
        base = sum(tile_value(t) for t in up) + sum(tile_value(t) for t in down)
        out[i] = (ok, base)
    return out


def gen_moves(board, rack, deadline, use_blanks=True):
    first = not any(board)
    anchors = {CENTER} if first else {i for i in range(N * N) if not board[i] and any(board[j] for j in nbrs(i))}
    moves = []
    for horiz in (True, False):
        cc = cross_checks(board, horiz)
        step = 1 if horiz else N
        for line in range(N):
            cells = [line * N + k for k in range(N)] if horiz else [k * N + line for k in range(N)]
            for s in range(N):
                if time.time() > deadline:
                    return moves
                if s and board[cells[s - 1]]:
                    continue                                # a word can't start right after a tile
                # must reach an anchor within the tiles available
                empties, reach = 0, False
                for k in range(s, N):
                    if cells[k] in anchors:
                        reach = True
                        break
                    if not board[cells[k]]:
                        empties += 1
                        if empties >= len(rack):
                            break
                if not reach:
                    continue
                _extend(board, cells, s, s, "", list(rack), {}, False, cc, anchors, moves, use_blanks, deadline)
    return moves


def _extend(board, cells, s, k, word, rack, placed, hit, cc, anchors, moves, use_blanks, deadline):
    if k == N or not board[cells[k]]:
        if placed and len(word) >= 2 and hit and wordlist.is_word(word) and (k == N or not board[cells[k]]):
            moves.append(dict(placed))
        if k == N or not rack:
            return
    if k == N:
        return
    i = cells[k]
    if board[i]:
        w = word + board[i].upper()
        if wordlist.has_prefix(w):
            _extend(board, cells, s, k + 1, w, rack, placed, hit, cc, anchors, moves, use_blanks, deadline)
        return
    allowed = cc[i][0] if i in cc else None
    tried = set()
    for t in list(rack):
        if t in tried:
            continue
        tried.add(t)
        letters = LETTERS if t == "?" else t
        if t == "?" and not use_blanks:
            continue
        for L in letters:
            if allowed is not None and L not in allowed:
                continue
            w = word + L
            if not wordlist.has_prefix(w):
                continue
            rack.remove(t)
            placed[i] = L.lower() if t == "?" else L
            _extend(board, cells, s, k + 1, w, rack, placed, hit or i in anchors, cc, anchors, moves, use_blanks, deadline)
            del placed[i]
            rack.append(t)
        if time.time() > deadline:
            return


def bot(st, seat, level, rng=random):
    if st["result"] or st["turn"] != seat:
        return None
    rack = st["racks"][seat]
    think = {"easy": 1.0, "medium": 2.0, "hard": 3.5}[level]
    moves = gen_moves(st["board"], rack, time.time() + think, use_blanks=level != "easy")
    if len(moves) > 12000:                       # two blanks can give tens of thousands: score a sample
        moves = rng.sample(moves, 12000)
    scored = []
    for m in moves:
        try:
            words = words_formed(st["board"], m)   # cross-checks already made every word valid
        except ValueError:
            continue
        pts = score_words(words, m)
        if level == "hard":
            keep = [t for t in rack]
            for t in m.values():
                keep.remove("?" if t.islower() else t)
            pts_adj = pts + (2 if "S" in keep else 0) + (6 if "?" in keep else 0) - (4 if keep.count("Q") and "U" not in keep else 0)
        else:
            pts_adj = pts
        scored.append((pts_adj, pts, m))
    if not scored:
        if len(st["bag"]) >= 7:
            worst = sorted(rack, key=lambda t: -VALUE[t] if t != "?" else 99)[:min(4, len(rack))]
            return {"type": "swap", "tiles": worst}
        return {"type": "pass"}
    scored.sort(key=lambda x: -x[0])
    if level == "easy":
        pick = scored[min(len(scored) - 1, int(len(scored) * 0.5))]
    elif level == "medium":
        lo, hi = int(len(scored) * 0.05), max(1, int(len(scored) * 0.25))
        pick = scored[rng.randrange(lo, max(lo + 1, hi))]
    else:
        pick = scored[0]
    return {"type": "play", "tiles": [[i, t.upper(), t.islower()] for i, t in pick[2].items()]}

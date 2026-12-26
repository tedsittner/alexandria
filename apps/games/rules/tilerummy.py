"""Tile Rummy (runs and groups): 2 to 4 players (the computer can take seats).

106 tiles: numbers 1 to 13 in four colors, two of each, plus two jokers. Everyone starts with 14. On your
turn put down tiles to make sets on the table: a group (three or four of the same number, all different
colors) or a run (three or more consecutive numbers in one color). Your first play must be worth at least
30 points using only tiles from your own rack. After that you may rearrange anything on the table, as long
as every set is valid when you finish and you've added at least one tile of your own. If you can't (or don't
want to) play, draw a tile. A joker stands for any tile. First to empty their rack wins and scores the
points left on everyone else's racks (joker 30); the others lose theirs. If the pool runs out and nobody can
play, the lowest rack wins.
Tile ids: color (r, o, b, k) + number + copy (a / b), e.g. "r7a"; jokers "J1", "J2".
"""
import itertools
import random

ID = "tilerummy"
CATEGORY = "tiles"
TITLE = "Tile Rummy"
BLURB = "Make runs and groups, rearrange the table, empty your rack first."
SEATS = (2, 4)
SEAT_NAMES = ["Player 1", "Player 2", "Player 3", "Player 4"]
LEVELS = ["easy", "medium", "hard"]
BOT_DELAY = 0.7
COLORS = "robk"
_sys = random.SystemRandom()
ALL = [c + str(n) + k for c in COLORS for n in range(1, 14) for k in "ab"] + ["J1", "J2"]


def is_j(t):
    return t[0] == "J"


def num(t):
    return int(t[1:-1])


def col(t):
    return t[0]


def tkey(t):
    return (99, 0) if is_j(t) else (num(t), COLORS.index(col(t)))


def classify(tiles):
    """('group', value per tile...) / ('run', ...) with the value each tile stands for, or None if invalid."""
    if len(tiles) < 3:
        return None
    real = [t for t in tiles if not is_j(t)]
    jok = len(tiles) - len(real)
    if not real:
        return None
    # group
    nums = set(num(t) for t in real)
    cols = [col(t) for t in real]
    if len(nums) == 1 and len(cols) == len(set(cols)) and len(tiles) <= 4:
        n = nums.pop()
        return ("group", [n] * len(tiles))
    # run
    if len(set(cols)) == 1:
        ns = sorted(num(t) for t in real)
        if len(ns) != len(set(ns)):
            return None
        span = ns[-1] - ns[0] + 1
        gaps = span - len(ns)
        if gaps > jok:
            return None
        extra = jok - gaps
        lo = ns[0]
        hi = ns[-1]
        # spread the spare jokers above, then below
        while extra and hi < 13:
            hi += 1
            extra -= 1
        while extra and lo > 1:
            lo -= 1
            extra -= 1
        if extra:
            return None
        return ("run", list(range(lo, hi + 1)))
    return None


def value(tiles):
    c = classify(tiles)
    return sum(c[1]) if c else 0


def arrange(tiles):
    """Display order: runs low to high with jokers in their places; groups by color."""
    c = classify(tiles)
    real = sorted([t for t in tiles if not is_j(t)], key=tkey)
    jok = [t for t in tiles if is_j(t)]
    if not c:
        return real + jok
    if c[0] == "group":
        return real + jok
    out, have = [], {num(t): t for t in real}
    for v in c[1]:
        out.append(have[v] if v in have else jok.pop())
    return out


def penalty(hand):
    return sum(30 if is_j(t) else num(t) for t in hand)


def new(nseats, rng=random):
    pool = list(ALL)
    _sys.shuffle(pool)
    hands = [sorted([pool.pop() for _ in range(14)], key=tkey) for _ in range(nseats)]
    st = {"n": nseats, "pool": pool, "hands": hands, "table": [], "turn": 0, "opened": [False] * nseats, "passes": 0,
          "snap": None, "last": None, "result": None, "draw_offer": None, "turns": 0}
    snapshot(st)
    return st


def snapshot(st):
    st["snap"] = {"table": [list(s) for s in st["table"]], "hand": list(st["hands"][st["turn"]])}


def turn(st):
    return None if st["result"] else st["turn"]


def waiting(st):
    return [] if st["result"] else [st["turn"]]


def result(st):
    return st["result"]


def played(st):
    """Tiles that came off the current player's rack this turn."""
    start = st["snap"]["hand"]
    now = st["hands"][st["turn"]]
    left = list(now)
    out = []
    for t in start:
        if t in left:
            left.remove(t)
        else:
            out.append(t)
    return out


def where(st, t):
    for k, s in enumerate(st["table"]):
        if t in s:
            return k
    return None


def end_turn(st, why):
    st["last"] = {"seat": st["turn"], "did": why}
    st["turn"] = (st["turn"] + 1) % st["n"]
    st["turns"] += 1
    snapshot(st)


def finish(st, winner, blocked=False):
    pens = [penalty(h) for h in st["hands"]]
    totals = [-p for p in pens]
    if winner is not None:
        totals[winner] = sum(pens[o] for o in range(st["n"]) if o != winner) - (pens[winner] if blocked else 0)
    st["result"] = {"winner": winner, "winners": [] if winner is None else [winner], "totals": totals,
                    "why": ("Rack emptied" if not blocked else "The pool ran out; lowest rack wins") + " (+%d)" % (totals[winner] if winner is not None else 0)}


def check_done(st, seat):
    """Raise unless the table is valid and the rules for this turn are met."""
    bad = [k for k, s in enumerate(st["table"]) if not classify(s)]
    if bad:
        raise ValueError("Every set on the table must be a run or a group of at least three.")
    mine = played(st)
    if not mine:
        raise ValueError("Play at least one tile from your rack, or draw.")
    if not st["opened"][seat]:
        # first play: the old sets must be untouched, and the new ones made only from your own tiles, worth 30+
        old = [sorted(s) for s in st["snap"]["table"]]
        cur = [sorted(s) for s in st["table"]]
        for s in old:
            if s not in cur:
                raise ValueError("On your first play you can't move tiles that are already on the table.")
            cur.remove(s)
        if any(t not in mine for s in cur for t in s):
            raise ValueError("Your first play must use only tiles from your rack.")
        pts = sum(value(s) for s in cur)
        if pts < 30:
            raise ValueError("Your first play must be worth at least 30 points (this is %d)." % pts)


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    if seat != st["turn"]:
        raise ValueError("It isn't your turn.")
    kind = a.get("type")
    hand = st["hands"][seat]
    if kind == "move":
        tiles, to = a.get("tiles") or [], a.get("to")
        if not isinstance(tiles, list) or not tiles:
            raise ValueError("Pick tiles first.")
        mine = played(st)
        for t in tiles:
            if t not in hand and where(st, t) is None:
                raise ValueError("That tile isn't yours or on the table.")
        if to == "hand":
            for t in tiles:
                if t not in mine:
                    raise ValueError("Only tiles you put down this turn can go back to your rack.")
        elif to != "new" and not (isinstance(to, int) and 0 <= to < len(st["table"])):
            raise ValueError("Pick where the tiles go.")
        target = None if to in ("new", "hand") else st["table"][to]
        for t in tiles:
            if t in hand:
                hand.remove(t)
            else:
                st["table"][where(st, t)].remove(t)
        if to == "hand":
            hand.extend(tiles)
            hand.sort(key=tkey)
        elif to == "new":
            st["table"].append(arrange(tiles))
        else:
            target.extend(tiles)
            target[:] = arrange(target)
        st["table"] = [s for s in st["table"] if s]
        return
    if kind == "reset":
        st["table"] = [list(s) for s in st["snap"]["table"]]
        st["hands"][seat] = list(st["snap"]["hand"])
        return
    if kind == "submit":                       # a whole turn at once (used by the computer)
        for s in a.get("new") or []:
            act(st, seat, {"type": "move", "tiles": s, "to": "new"})
        for k, ts in a.get("add") or []:
            act(st, seat, {"type": "move", "tiles": ts, "to": k})
        kind = "done"
    if kind == "done":
        try:
            check_done(st, seat)
        except ValueError:
            if a.get("type") == "submit":
                act(st, seat, {"type": "reset"})
            raise
        st["opened"][seat] = True
        st["passes"] = 0
        n = len(played(st))
        st["hands"][seat].sort(key=tkey)
        if not st["hands"][seat]:
            finish(st, seat)
            return
        end_turn(st, "played %d tile%s" % (n, "" if n == 1 else "s"))
        return
    if kind == "draw":
        if played(st):
            act(st, seat, {"type": "reset"})
        if st["pool"]:
            hand.append(st["pool"].pop())
            hand.sort(key=tkey)
            st["passes"] = 0
            end_turn(st, "drew a tile")
        else:
            st["passes"] += 1
            if st["passes"] >= st["n"]:
                pens = [penalty(h) for h in st["hands"]]
                low = min(pens)
                w = [i for i in range(st["n"]) if pens[i] == low]
                finish(st, w[0] if len(w) == 1 else None, blocked=True)
                return
            end_turn(st, "passed (the pool is empty)")
        return
    raise ValueError("Unknown action.")


def view(st, seat):
    v = {"n": st["n"], "turn": turn(st), "waiting": waiting(st), "table": st["table"], "valid": [bool(classify(s)) for s in st["table"]],
         "counts": [len(h) for h in st["hands"]], "pool": len(st["pool"]), "opened": st["opened"], "last": st["last"],
         "result": st["result"], "draw_offer": None}
    if seat is not None and seat < st["n"]:
        v["hand"] = st["hands"][seat]
        if seat == st["turn"]:
            v["mine"] = played(st)
            v["dirty"] = st["table"] != st["snap"]["table"] or sorted(st["hands"][seat]) != sorted(st["snap"]["hand"])
    if st["result"]:
        v["hands"] = st["hands"]
    return v


# ---------------------------------------------------------------- computer
def melds_in(hand, need_value=0, effort=2000):
    """Pick disjoint sets from the rack, trying to play as many tiles as possible (searches up to `effort` nodes)."""
    real = [t for t in hand if not is_j(t)]
    jok = [t for t in hand if is_j(t)]
    cands = []
    by_num = {}
    for t in real:
        by_num.setdefault(num(t), {}).setdefault(col(t), t)
    for n, cs in by_num.items():
        ts = list(cs.values())
        for k in (4, 3):
            for combo in itertools.combinations(ts, k):
                cands.append(list(combo))
        if len(ts) == 2:
            for j in jok:
                cands.append(ts + [j])
    for c in COLORS:
        have = {}
        for t in real:
            if col(t) == c:
                have.setdefault(num(t), t)
        for lo in range(1, 12):
            for hi in range(lo + 2, 14):
                need = [v for v in range(lo, hi + 1)]
                miss = [v for v in need if v not in have]
                if len(miss) > len(jok):
                    continue
                s = [have[v] for v in need if v in have] + jok[:len(miss)]
                if classify(s):
                    cands.append(s)
    cands = [c for c in cands if classify(c)]
    cands.sort(key=lambda s: -len(s))
    best = [[], 0, 0]
    nodes = [0]

    def rec(start, used, chosen, tiles, val):
        nodes[0] += 1
        if nodes[0] > effort:
            return
        if (tiles, val) > (best[1], best[2]) and val >= need_value:
            best[:] = [list(chosen), tiles, val]
        for k in range(start, len(cands)):
            s = cands[k]
            if any(t in used for t in s):
                continue
            used.update(s)
            chosen.append(s)
            rec(k + 1, used, chosen, tiles + len(s), val + value(s))
            chosen.pop()
            used.difference_update(s)
    rec(0, set(), [], 0, 0)
    return best[0]


def layoffs(table, hand):
    """Single tiles from the rack that fit on the end of a run or fill a group: [(set index, [tile])]."""
    out, used = [], set()
    tab = [list(s) for s in table]
    changed = True
    while changed:
        changed = False
        for t in sorted(hand, key=tkey):
            if t in used or is_j(t):
                continue
            for k, s in enumerate(tab):
                if classify(s + [t]):
                    tab[k] = s + [t]
                    out.append((k, [t]))
                    used.add(t)
                    changed = True
                    break
    return out


def bot(st, seat, level, rng=random):
    if st["result"] or st["turn"] != seat:
        return None
    if played(st) or st["table"] != st["snap"]["table"]:
        return {"type": "reset"}
    hand = st["hands"][seat]
    effort = {"easy": 150, "medium": 1500, "hard": 6000}.get(level, 1500)
    if not st["opened"][seat]:
        sets = melds_in(hand, 30, effort)
        if sets and sum(value(s) for s in sets) >= 30 and (level != "easy" or rng.random() < 0.8):
            return {"type": "submit", "new": sets}
        return {"type": "draw"}
    sets = melds_in(hand, 0, effort)
    rest = [t for t in hand if not any(t in s for s in sets)]
    adds = layoffs(st["table"], rest) if level != "easy" or rng.random() < 0.5 else []
    if level == "medium" and len(adds) > 2:
        adds = adds[:2]
    if sets or adds:
        return {"type": "submit", "new": sets, "add": adds}
    return {"type": "draw"}

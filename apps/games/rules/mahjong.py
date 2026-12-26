"""Mahjong, four players, Hong Kong style (no flowers); the computer plays any empty seat.

136 tiles: three suits (characters, dots, bamboo) 1-9, four winds, three dragons, four of each.
Everyone holds 13 tiles; on your turn draw one, then discard one. When someone discards, any player may
claim it to complete a pung (three alike) or kong (four alike), the next player may claim it for a chow
(three in a row in one suit), and anyone may claim it to win. Winning beats pung/kong, which beats chow.
Claimed sets are laid face up. You can also declare a concealed kong or add a drawn tile to your own pung;
both draw a replacement tile.
A winning hand is four sets plus a pair, seven pairs, or the thirteen orphans (all terminals and honors with
one pair). Faan: self-drawn 1, concealed hand won on a discard 1, all chows 1, each dragon pung 1, seat-wind
pung 1, prevailing-wind (East) pung 1, all pungs 3, half flush (one suit + honors) 3, full flush 7, all
honors 10, seven pairs 4, thirteen orphans 13. A hand is worth 2^faan (faan capped at 8): on a self-draw
each other player pays it; on a discard the discarder pays three times it. Four hands (each player deals
once); the highest total wins. If the wall runs out, the hand is a draw.
"""
import random
from functools import lru_cache

ID = "mahjong"
CATEGORY = "tiles"
TITLE = "Mahjong"
BLURB = "Classic four-player mahjong (Hong Kong style): draw, discard, claim pungs and chows, go out first."
SEATS = (1, 4)
FILL_TO = 4
SEAT_NAMES = ["East", "South", "West", "North"]
LEVELS = ["easy", "medium", "hard"]
BOT_DELAY = 0.5
ASSETS = ["mjtiles.js"]        # tile faces shared with Mahjong Solitaire
SUITS = "mps"                   # characters (man), dots (pin), bamboo (sou)
HONORS = ["wE", "wS", "wW", "wN", "dR", "dG", "dW"]
TILES = [s + str(n) for s in SUITS for n in range(1, 10)] + HONORS
ORDER = {t: i for i, t in enumerate(TILES)}
WINDS = ["wE", "wS", "wW", "wN"]
HANDS = 4
_sys = random.SystemRandom()


def sort_tiles(ts):
    return sorted(ts, key=lambda t: ORDER[t])


def is_suit(t):
    return t[0] in SUITS


def terminal_or_honor(t):
    return not is_suit(t) or t[1] in "19"


# ---------------------------------------------------------------- hand analysis
def counts_of(tiles):
    c = [0] * len(TILES)
    for t in tiles:
        c[ORDER[t]] += 1
    return c


def decompositions(tiles, need_sets):
    """All ways to split the concealed tiles into need_sets sets plus a pair: list of (pair, [(kind, tile), ...])."""
    c = counts_of(tiles)
    out = []

    def sets(c, n, acc):
        if n == 0:
            if not any(c):
                out_sets.append(list(acc))
            return
        i = next((k for k, x in enumerate(c) if x), None)
        if i is None:
            return
        if c[i] >= 3:
            c[i] -= 3
            sets(c, n - 1, acc + [("pung", TILES[i])])
            c[i] += 3
        t = TILES[i]
        if is_suit(t) and int(t[1]) <= 7 and c[i + 1] and c[i + 2]:
            c[i] -= 1; c[i + 1] -= 1; c[i + 2] -= 1
            sets(c, n - 1, acc + [("chow", t)])
            c[i] += 1; c[i + 1] += 1; c[i + 2] += 1
    for i, x in enumerate(c):
        if x >= 2:
            c[i] -= 2
            out_sets = []
            sets(c, need_sets, [])
            for s in out_sets:
                out.append((TILES[i], s))
            c[i] += 2
    return out


def seven_pairs(tiles):
    c = counts_of(tiles)
    return len(tiles) == 14 and sum(1 for x in c if x == 2) == 7


def thirteen_orphans(tiles):
    need = [t for t in TILES if terminal_or_honor(t)]
    return len(tiles) == 14 and all(t in tiles for t in need) and all(terminal_or_honor(t) for t in tiles)


def can_win(concealed, melds):
    need = 4 - len(melds)
    if len(concealed) != need * 3 + 2:
        return False
    if not melds and (seven_pairs(concealed) or thirteen_orphans(concealed)):
        return True
    return bool(decompositions(concealed, need))


@lru_cache(maxsize=200000)
def _shanten(c, sets_needed):
    """Regular-hand shanten for a counts tuple (lower is better; -1 = complete)."""
    best = [8]
    c = list(c)

    def go(i, sets, partial, pair):
        while i < len(c) and c[i] == 0:
            i += 1
        if i >= len(c):
            s = min(sets, sets_needed)
            p = min(partial, sets_needed - s)
            val = 2 * (sets_needed - s) - p - (1 if pair else 0)
            best[0] = min(best[0], val)
            return
        t = TILES[i]
        if c[i] >= 3:
            c[i] -= 3; go(i, sets + 1, partial, pair); c[i] += 3
        if is_suit(t) and int(t[1]) <= 7 and c[i + 1] and c[i + 2]:
            c[i] -= 1; c[i + 1] -= 1; c[i + 2] -= 1; go(i, sets + 1, partial, pair); c[i] += 1; c[i + 1] += 1; c[i + 2] += 1
        if c[i] >= 2:
            c[i] -= 2
            if not pair:
                go(i, sets, partial, True)
            go(i, sets, partial + 1, pair)
            c[i] += 2
        if is_suit(t):
            if int(t[1]) <= 8 and c[i + 1]:
                c[i] -= 1; c[i + 1] -= 1; go(i, sets, partial + 1, pair); c[i] += 1; c[i + 1] += 1
            if int(t[1]) <= 7 and c[i + 2]:
                c[i] -= 1; c[i + 2] -= 1; go(i, sets, partial + 1, pair); c[i] += 1; c[i + 2] += 1
        c[i] -= 1; go(i + 1, sets, partial, pair); c[i] += 1
    go(0, 0, 0, False)
    return best[0]


def shanten(concealed, melds):
    need = 4 - len(melds)
    s = _shanten(tuple(counts_of(concealed)), need)
    if not melds:
        c = counts_of(concealed)
        pairs = sum(1 for x in c if x >= 2)
        s = min(s, 6 - pairs)
    return s


# ---------------------------------------------------------------- scoring
def faan_for(concealed, melds, win_tile, self_drawn, seat_wind):
    """Best (faan, [(name, faan)]) for a complete hand."""
    if not melds and thirteen_orphans(concealed):
        return 13, [("Thirteen orphans", 13)]
    options = []
    base = []
    if self_drawn:
        base.append(("Self-drawn", 1))
    if not melds and not self_drawn:
        base.append(("Concealed hand", 1))
    tiles_all = list(concealed) + [t for m in melds for t in m["t"]]
    suits = set(t[0] for t in tiles_all if is_suit(t))
    honors = any(not is_suit(t) for t in tiles_all)
    flush = []
    if not suits:
        flush = [("All honors", 10)]
    elif len(suits) == 1:
        flush = [("Half flush", 3)] if honors else [("Full flush", 7)]
    if not melds and seven_pairs(concealed):
        options.append(base + flush + [("Seven pairs", 4)])
    for pair, sets in decompositions(concealed, 4 - len(melds)):
        allsets = [(k, t) for k, t in sets] + [("pung" if m["k"] in ("pung", "kong", "ckong") else "chow", m["t"][0]) for m in melds]
        lines = list(base) + list(flush)
        if all(k == "chow" for k, _ in allsets):
            lines.append(("All chows", 1))
        if all(k == "pung" for k, _ in allsets):
            lines.append(("All pungs", 3))
        for k, t in allsets:
            if k == "pung" and t[0] == "d":
                lines.append(("Dragon pung", 1))
            if k == "pung" and t == seat_wind:
                lines.append(("Seat wind pung", 1))
            if k == "pung" and t == "wE":
                lines.append(("Prevailing wind pung", 1))
        options.append(lines)
    if not options:
        return 0, []
    best = max(options, key=lambda ls: sum(f for _, f in ls))
    return sum(f for _, f in best), best


def value(faan):
    return 2 ** min(faan, 8)


# ---------------------------------------------------------------- game flow
def deal(st):
    wall = [t for t in TILES for _ in range(4)]
    _sys.shuffle(wall)
    st["wall"] = wall
    st["hands"] = [sort_tiles([wall.pop() for _ in range(13)]) for _ in range(4)]
    st["melds"] = [[] for _ in range(4)]
    st["discards"] = [[] for _ in range(4)]
    st["turn"] = st["dealer"]
    st["phase"] = "discard"
    st["drawn"] = None
    st["claim"] = None
    st["summary"] = None
    st["ready"] = []
    st["last"] = None
    draw(st, st["dealer"])


def new(nseats, rng=random):
    st = {"dealer": 0, "hand_no": 1, "scores": [0] * 4, "result": None, "draw_offer": None, "log": []}
    deal(st)
    return st


def seat_wind(st, s):
    return WINDS[(s - st["dealer"]) % 4]


def draw(st, s, replacement=False):
    if not st["wall"]:
        end_hand(st, None)
        return False
    t = st["wall"].pop(0 if replacement else -1)
    st["hands"][s].append(t)
    st["drawn"] = t
    st["turn"] = s
    st["phase"] = "discard"
    return True


def waiting(st):
    if st["result"]:
        return []
    if st["phase"] == "discard":
        return [st["turn"]]
    if st["phase"] == "claim":
        return [int(s) for s in st["claim"]["options"] if s not in st["claim"]["resp"]]
    return [s for s in range(4) if s not in st["ready"]]


def turn(st):
    return st["turn"] if st["phase"] == "discard" and not st["result"] else None


def result(st):
    return st["result"]


def claim_options(st, s, tile, discarder):
    hand = st["hands"][s]
    opts = []
    if can_win(hand + [tile], st["melds"][s]):
        opts.append("win")
    n = hand.count(tile)
    if n >= 2:
        opts.append("pung")
    if n >= 3:
        opts.append("kong")
    if s == (discarder + 1) % 4 and is_suit(tile):
        su, v = tile[0], int(tile[1])
        for a in (v - 2, v - 1, v):
            seq = [su + str(x) for x in (a, a + 1, a + 2)]
            if a >= 1 and a + 2 <= 9 and all((x in hand) or x == tile for x in seq) and seq.count(tile) == 1:
                others = [x for x in seq if x != tile]
                if all(x in hand for x in others):
                    opts.append("chow:" + seq[0])
    return opts


def own_kongs(st, s):
    hand = st["hands"][s]
    out = [t for t in set(hand) if hand.count(t) == 4]
    for m in st["melds"][s]:
        if m["k"] == "pung" and m["t"][0] in hand:
            out.append(m["t"][0])
    return sorted(set(out), key=lambda t: ORDER[t])


def discard(st, s, t):
    st["hands"][s].remove(t)
    st["hands"][s] = sort_tiles(st["hands"][s])
    st["discards"][s].append(t)
    st["drawn"] = None
    st["last"] = {"seat": s, "discard": t}
    opts = {}
    for o in range(4):
        if o != s:
            c = claim_options(st, o, t, s)
            if c:
                opts[str(o)] = c
    if opts:
        st["claim"] = {"tile": t, "from": s, "options": opts, "resp": {}}
        st["phase"] = "claim"
    else:
        draw(st, (s + 1) % 4)


def resolve_claims(st):
    c = st["claim"]
    src, tile = c["from"], c["tile"]
    order = [(src + k) % 4 for k in range(1, 4)]
    choice = None
    for want in ("win", "kong", "pung", "chow"):
        for o in order:
            r = c["resp"].get(str(o))
            if r and r.split(":")[0] == want:
                choice = (o, r)
                break
        if choice:
            break
    st["claim"] = None
    if not choice:
        draw(st, (src + 1) % 4)
        return
    o, r = choice
    st["discards"][src].pop()
    hand = st["hands"][o]
    if r == "win":
        hand.append(tile)
        end_hand(st, o, tile=tile, discarder=src)
        return
    if r in ("pung", "kong"):
        k = 2 if r == "pung" else 3
        for _ in range(k):
            hand.remove(tile)
        st["melds"][o].append({"k": r, "t": [tile] * (k + 1), "from": src})
        st["last"] = {"seat": o, "claimed": r, "tile": tile}
        if r == "kong":
            draw(st, o, replacement=True)
            return
    else:
        first = r.split(":")[1]
        seq = [first[0] + str(int(first[1]) + i) for i in range(3)]
        for x in seq:
            if x != tile:
                hand.remove(x)
        st["melds"][o].append({"k": "chow", "t": seq, "from": src})
        st["last"] = {"seat": o, "claimed": "chow", "tile": tile}
    st["turn"] = o
    st["phase"] = "discard"
    st["drawn"] = None


def end_hand(st, winner, tile=None, discarder=None):
    st["phase"] = "summary"
    if winner is None:
        st["summary"] = {"draw": True}
    else:
        self_drawn = discarder is None
        faan, lines = faan_for(st["hands"][winner], st["melds"][winner], tile, self_drawn, seat_wind(st, winner))
        val = value(faan)
        pay = [0] * 4
        if self_drawn:
            for o in range(4):
                if o != winner:
                    pay[o] = -val
            pay[winner] = 3 * val
        else:
            pay[discarder] = -3 * val
            pay[winner] = 3 * val
        for i in range(4):
            st["scores"][i] += pay[i]
        st["summary"] = {"winner": winner, "self_drawn": self_drawn, "discarder": discarder, "tile": tile, "faan": faan,
                         "lines": lines, "value": val, "pay": pay, "hand": sort_tiles(st["hands"][winner]), "melds": st["melds"][winner]}
    if st["hand_no"] >= HANDS:
        best = max(st["scores"])
        w = [i for i in range(4) if st["scores"][i] == best]
        st["result"] = {"winner": w[0] if len(w) == 1 else None, "winners": w, "totals": st["scores"], "why": "%d points" % best}


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    if kind == "ready":
        if st["phase"] != "summary":
            raise ValueError("The hand isn't over.")
        if seat not in st["ready"]:
            st["ready"].append(seat)
        if len(st["ready"]) == 4:
            st["hand_no"] += 1
            st["dealer"] = (st["dealer"] + 1) % 4
            deal(st)
        return
    if st["phase"] == "claim":
        c = st["claim"]
        if kind != "claim" or str(seat) not in c["options"] or str(seat) in c["resp"]:
            raise ValueError("Nothing for you to claim.")
        ch = a.get("choice") or "pass"
        if ch != "pass" and ch not in c["options"][str(seat)]:
            raise ValueError("You can't claim that.")
        c["resp"][str(seat)] = None if ch == "pass" else ch
        ahead = [(c["from"] + k) % 4 for k in range(1, 4)]
        ahead = ahead[:ahead.index(seat)]
        win_now = ch == "win" and all(str(o) in c["resp"] or "win" not in c["options"].get(str(o), []) for o in ahead)
        if win_now or len(c["resp"]) == len(c["options"]):
            resolve_claims(st)
        return
    if st["phase"] != "discard" or seat != st["turn"]:
        raise ValueError("It isn't your turn.")
    hand = st["hands"][seat]
    if kind == "discard":
        t = a.get("tile")
        if t not in hand:
            raise ValueError("That tile isn't in your hand.")
        discard(st, seat, t)
        return
    if kind == "tsumo":
        if not can_win(hand, st["melds"][seat]):
            raise ValueError("That isn't a winning hand yet.")
        end_hand(st, seat, tile=st["drawn"], discarder=None)
        return
    if kind == "kong":
        t = a.get("tile")
        if t not in own_kongs(st, seat):
            raise ValueError("You can't make a kong with that.")
        pung = next((m for m in st["melds"][seat] if m["k"] == "pung" and m["t"][0] == t), None)
        if pung:
            hand.remove(t)
            pung["k"] = "kong"
            pung["t"].append(t)
        else:
            for _ in range(4):
                hand.remove(t)
            st["melds"][seat].append({"k": "ckong", "t": [t] * 4, "from": seat})
        st["last"] = {"seat": seat, "claimed": "kong", "tile": t}
        draw(st, seat, replacement=True)
        return
    raise ValueError("Unknown action.")


def view(st, seat):
    v = {"phase": st["phase"], "turn": turn(st), "waiting": waiting(st), "dealer": st["dealer"], "hand_no": st["hand_no"], "hands": HANDS,
         "winds": [seat_wind(st, s) for s in range(4)], "melds": st["melds"], "discards": st["discards"], "wall": len(st["wall"]),
         "counts": [len(h) for h in st["hands"]], "scores": st["scores"], "last": st["last"], "summary": st["summary"],
         "ready": st["ready"], "result": st["result"], "draw_offer": None,
         "claim": {"tile": st["claim"]["tile"], "from": st["claim"]["from"]} if st["claim"] else None}
    if seat is not None:
        v["hand"] = st["hands"][seat]
        v["drawn"] = st["drawn"] if st["turn"] == seat and st["phase"] == "discard" else None
        mine = st["phase"] == "discard" and st["turn"] == seat
        v["can_tsumo"] = mine and can_win(st["hands"][seat], st["melds"][seat])
        v["kongs"] = own_kongs(st, seat) if mine else []
        v["claim_opts"] = st["claim"]["options"].get(str(seat), []) if st["claim"] and str(seat) not in st["claim"]["resp"] else []
    if st["phase"] == "summary":
        v["all_hands"] = st["hands"]
    return v


# ---------------------------------------------------------------- computer
def best_discard(st, s, level, rng):
    hand = st["hands"][s]
    melds = st["melds"][s]
    seen = counts_of([t for d in st["discards"] for t in d] + [t for ms in st["melds"] for m in ms for t in m["t"]])
    best, bv = None, None
    for t in sorted(set(hand), key=lambda t: ORDER[t]):
        rest = list(hand)
        rest.remove(t)
        sh = shanten(rest, melds)
        v = sh * 10
        if level == "hard":
            # prefer keeping tiles with more live copies around them
            v += (1 if not terminal_or_honor(t) else 0) * 0.5 - seen[ORDER[t]] * 0.3
        v += rng.random() * (6 if level == "easy" else 0.2)
        if bv is None or v < bv:
            best, bv = t, v
    return best


def bot(st, seat, level, rng=random):
    if st["result"] or seat not in waiting(st):
        return None
    if st["phase"] == "summary":
        return {"type": "ready"}
    if st["phase"] == "claim":
        opts = st["claim"]["options"][str(seat)]
        if "win" in opts:
            return {"type": "claim", "choice": "win"}
        hand, melds, tile = st["hands"][seat], st["melds"][seat], st["claim"]["tile"]
        now = shanten(hand, melds)
        for o in opts:
            k = o.split(":")[0]
            if k == "kong" and level != "easy":
                return {"type": "claim", "choice": o}
            rest = list(hand)
            fake_melds = melds + [{"k": "x", "t": []}]
            if k == "pung":
                rest.remove(tile); rest.remove(tile)
            elif k == "chow":
                first = o.split(":")[1]
                for x in [first[0] + str(int(first[1]) + i) for i in range(3)]:
                    if x != tile:
                        rest.remove(x)
            else:
                continue
            after = min(shanten([x for x in rest if x != t2] if False else rest[:i] + rest[i + 1:], fake_melds) for i, t2 in enumerate(rest)) if rest else 0
            honor_pung = k == "pung" and (tile[0] == "d" or tile == seat_wind(st, seat) or tile == "wE")
            if after < now or (honor_pung and level != "easy") or (level == "easy" and rng.random() < 0.3):
                return {"type": "claim", "choice": o}
        return {"type": "claim", "choice": "pass"}
    hand = st["hands"][seat]
    if can_win(hand, st["melds"][seat]):
        return {"type": "tsumo"}
    ks = own_kongs(st, seat)
    if ks and level != "easy":
        return {"type": "kong", "tile": ks[0]}
    return {"type": "discard", "tile": best_discard(st, seat, level, rng)}

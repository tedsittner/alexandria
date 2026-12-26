"""Mahjong Solitaire: one player. 144 tiles stacked in the classic turtle shape. Remove matching pairs of free
tiles until the board is clear. A tile is free when nothing lies on top of it and its left or right side is
open. Tiles match when they're identical; any two flowers match each other, and so do any two seasons.
Every deal can be cleared. Hint shows a pair; Undo takes back the last pair; Shuffle (3 per game) mixes the
remaining tiles when you're stuck.

Tile codes: m1-m9 characters, p1-p9 dots, s1-s9 bamboo, z1-z4 winds (E S W N), z5 white, z6 green, z7 red
dragons, f1-f4 flowers, x1-x4 seasons.
"""
import random

ID = "mjsolitaire"
CATEGORY = "tiles"
TITLE = "Mahjong Solitaire"
BLURB = "Clear the turtle by matching pairs of free tiles. One player; every deal can be won."
SEATS = (1, 1)
SEAT_NAMES = ["Player"]
LEVELS = []
ASSETS = ["mjtiles.js"]
SHUFFLES = 3
_sys = random.SystemRandom()

# the turtle: (x, y, z) in tile units; half units for the end tiles and the top
POS = []
for y, (x0, x1) in enumerate([(1, 12), (3, 10), (2, 11), (1, 12), (1, 12), (2, 11), (3, 10), (1, 12)]):
    for x in range(x0, x1 + 1):
        POS.append((x, y, 0))
POS += [(0, 3.5, 0), (13, 3.5, 0), (14, 3.5, 0)]
POS += [(x, y, 1) for y in range(1, 7) for x in range(4, 10)]
POS += [(x, y, 2) for y in range(2, 6) for x in range(5, 9)]
POS += [(x, y, 3) for y in range(3, 5) for x in range(6, 8)]
POS += [(6.5, 3.5, 4)]
assert len(POS) == 144


def kinds():
    out = []
    for s in "mps":
        out += [s + str(n) for n in range(1, 10)] * 4
    out += ["z" + str(n) for n in range(1, 8)] * 4
    out += ["f1", "f2", "f3", "f4", "x1", "x2", "x3", "x4"]
    return out


def match(a, b):
    return a == b or (a[0] == b[0] and a[0] in "fx")


def free(i, alive):
    x, y, z = POS[i]
    left = right = False
    for j in alive:
        if j == i:
            continue
        X, Y, Z = POS[j]
        if Z == z + 1 and abs(X - x) < 1 and abs(Y - y) < 1:
            return False
        if Z == z and abs(Y - y) < 1:
            if X == x - 1:
                left = True
            elif X == x + 1:
                right = True
    return not (left and right)


def solvable_deal():
    """Assign tiles by playing a random removal order backwards, so the deal can always be cleared."""
    pairs = []
    pool = kinds()
    groups = {}
    for k in pool:
        key = k[0] if k[0] in "fx" else k
        groups.setdefault(key, []).append(k)
    for key, ks in groups.items():
        _sys.shuffle(ks)
        for a in range(0, len(ks), 2):
            pairs.append((ks[a], ks[a + 1]))
    for _ in range(200):
        alive = set(range(144))
        order = list(pairs)
        _sys.shuffle(order)
        tiles = [None] * 144
        ok = True
        for a, b in order:
            fr = [i for i in alive if free(i, alive)]
            if len(fr) < 2:
                ok = False
                break
            i, j = _sys.sample(fr, 2)
            tiles[i], tiles[j] = a, b
            alive -= {i, j}
        if ok:
            return tiles
    raise RuntimeError("could not build a deal")


def new(nseats, rng=random):
    return {"tiles": solvable_deal(), "gone": [], "shuffles": 0, "moves": 0, "hints": 0, "result": None, "draw_offer": None}


def alive_set(st):
    gone = set(i for p in st["gone"] for i in p)
    return set(range(144)) - gone


def moves_left(st):
    alive = alive_set(st)
    fr = [i for i in alive if free(i, alive)]
    out = []
    for a in range(len(fr)):
        for b in range(a + 1, len(fr)):
            if match(st["tiles"][fr[a]], st["tiles"][fr[b]]):
                out.append([fr[a], fr[b]])
    return fr, out


def turn(st):
    return None if st["result"] else 0


def result(st):
    return st["result"]


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    if kind == "pair":
        i, j = a.get("a"), a.get("b")
        alive = alive_set(st)
        if not (isinstance(i, int) and isinstance(j, int)) or i == j or i not in alive or j not in alive:
            raise ValueError("Pick two tiles on the board.")
        if not (free(i, alive) and free(j, alive)):
            raise ValueError("Both tiles must be free (nothing on top, and an open left or right side).")
        if not match(st["tiles"][i], st["tiles"][j]):
            raise ValueError("Those tiles don't match.")
        st["gone"].append([i, j])
        st["moves"] += 1
        if len(st["gone"]) == 72:
            st["result"] = {"winner": 0, "winners": [], "solo": True, "totals": [st["moves"]], "headline": "Board cleared!",
                            "why": "Cleared the board with %d shuffle%s and %d hint%s" % (st["shuffles"], "" if st["shuffles"] == 1 else "s", st["hints"], "" if st["hints"] == 1 else "s")}
        return
    if kind == "undo":
        if not st["gone"]:
            raise ValueError("Nothing to undo.")
        st["gone"].pop()
        return
    if kind == "hint":
        st["hints"] += 1
        return
    if kind == "shuffle":
        if st["shuffles"] >= SHUFFLES:
            raise ValueError("No shuffles left.")
        alive = sorted(alive_set(st))
        rest = [st["tiles"][i] for i in alive]
        for _ in range(50):
            _sys.shuffle(rest)
            for i, t in zip(alive, rest):
                st["tiles"][i] = t
            if moves_left(st)[1]:
                break
        st["shuffles"] += 1
        st["gone"] = [p for p in st["gone"]]
        return
    if kind == "give_up":
        st["result"] = {"winner": None, "winners": [], "solo": True, "totals": [st["moves"]], "headline": "Game over",
                        "why": "%d of 72 pairs cleared" % len(st["gone"])}
        return
    raise ValueError("Unknown action.")


def view(st, seat):
    alive = alive_set(st)
    fr, mv = moves_left(st)
    return {"pos": POS, "tiles": st["tiles"], "alive": sorted(alive), "free": fr, "pairs_left": len(mv),
            "hint": mv[0] if mv and st["hints"] else None, "removed": len(st["gone"]), "shuffles_left": SHUFFLES - st["shuffles"],
            "moves": st["moves"], "can_undo": bool(st["gone"]), "result": st["result"], "turn": turn(st), "draw_offer": None}


def bot(st, seat, level, rng=random):
    return None

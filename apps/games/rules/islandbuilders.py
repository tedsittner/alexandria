"""Island Builders for 2 to 4 players (the computer can take seats); a new random island every game.

Board: 19 hexes (4 forest, 4 pasture, 4 fields, 3 hills, 3 mountains, 1 desert) with number tokens (the 6s and
8s never touch), 9 harbours (four 3:1, one 2:1 for each resource). Setup: in turn order then back again, each
player places a settlement and a road; the second settlement collects its neighbouring resources.
A turn: roll (a knight may be played first). Each hex with that number pays its settlements 1 and cities 2.
A 7: anyone holding more than 7 cards discards half, then the roller moves the robber (that hex stops paying)
and steals a card from a player there. Then build, trade (bank 4:1, harbours 3:1 / 2:1, or offer a trade to
the other players) and play one development card. Costs: road = wood + brick; settlement = wood + brick +
sheep + wheat; city = 2 wheat + 3 ore; development card = sheep + wheat + ore. Settlements need two empty
corners between them and must touch your road (except in setup). Points: settlement 1, city 2, longest road
(5+) 2, largest army (3+ knights) 2, victory point cards 1. First to 10 on their own turn wins.
"""
import math
import random

ID = "islandbuilders"
CATEGORY = "board"
TITLE = "Island Builders"
BLURB = "Settle a new island every game: collect resources, build roads and cities, trade, and race to 10 points."
SEATS = (2, 4)
SEAT_NAMES = ["Player 1", "Player 2", "Player 3", "Player 4"]
LEVELS = ["easy", "medium", "hard"]
BOT_DELAY = 0.6
ASSETS = ["islandbuildersgeo.js"]
RES = ["wood", "brick", "sheep", "wheat", "ore"]
TERRAIN = {"forest": "wood", "hills": "brick", "pasture": "sheep", "fields": "wheat", "mountains": "ore", "desert": None}
COST = {"road": {"wood": 1, "brick": 1}, "settlement": {"wood": 1, "brick": 1, "sheep": 1, "wheat": 1},
        "city": {"wheat": 2, "ore": 3}, "dev": {"sheep": 1, "wheat": 1, "ore": 1}}
LIMIT = {"road": 15, "settlement": 5, "city": 4}
PIPS = {2: 1, 3: 2, 4: 3, 5: 4, 6: 5, 8: 5, 9: 4, 10: 3, 11: 2, 12: 1}
WIN = 10
_sys = random.SystemRandom()

# ---------------------------------------------------------------- geometry (fixed; pointy-top hexes, radius 2)
HEX = [(q, r) for q in range(-2, 3) for r in range(-2, 3) if abs(q + r) <= 2]
HEX.sort(key=lambda h: (h[1], h[0]))
SIZE = 60.0


def _center(q, r):
    return (SIZE * math.sqrt(3) * (q + r / 2.0), SIZE * 1.5 * r)


_vkey, VERT, HEX_V = {}, [], []
for (q, r) in HEX:
    cx, cy = _center(q, r)
    vs = []
    for k in range(6):
        a = math.radians(60 * k - 90)
        x, y = cx + SIZE * math.cos(a), cy + SIZE * math.sin(a)
        key = (round(x), round(y))
        if key not in _vkey:
            _vkey[key] = len(VERT)
            VERT.append((round(x, 1), round(y, 1)))
        vs.append(_vkey[key])
    HEX_V.append(vs)
EDGE, _ekey = [], {}
for vs in HEX_V:
    for k in range(6):
        a, b = sorted((vs[k], vs[(k + 1) % 6]))
        if (a, b) not in _ekey:
            _ekey[(a, b)] = len(EDGE)
            EDGE.append((a, b))
V_HEX = [[h for h, vs in enumerate(HEX_V) if v in vs] for v in range(len(VERT))]
V_ADJ = [[] for _ in VERT]
V_EDGE = [[] for _ in VERT]
for e, (a, b) in enumerate(EDGE):
    V_ADJ[a].append(b)
    V_ADJ[b].append(a)
    V_EDGE[a].append(e)
    V_EDGE[b].append(e)
HEX_ADJ = [[j for j in range(len(HEX)) if j != i and len(set(HEX_V[i]) & set(HEX_V[j])) == 2] for i in range(len(HEX))]
COAST = [e for e, (a, b) in enumerate(EDGE) if len(set(V_HEX[a]) & set(V_HEX[b])) == 1]
COAST.sort(key=lambda e: math.atan2((VERT[EDGE[e][0]][1] + VERT[EDGE[e][1]][1]) / 2, (VERT[EDGE[e][0]][0] + VERT[EDGE[e][1]][0]) / 2))
PORT_EDGES = [COAST[i] for i in (0, 3, 7, 10, 13, 17, 20, 23, 27)]


def make_board():
    terr = ["forest"] * 4 + ["pasture"] * 4 + ["fields"] * 4 + ["hills"] * 3 + ["mountains"] * 3 + ["desert"]
    nums = [2, 3, 3, 4, 4, 5, 5, 6, 6, 8, 8, 9, 9, 10, 10, 11, 11, 12]
    while True:
        _sys.shuffle(terr)
        _sys.shuffle(nums)
        it = iter(nums)
        hexes = [{"t": t, "n": None if t == "desert" else next(it)} for t in terr]
        hot = [i for i, h in enumerate(hexes) if h["n"] in (6, 8)]
        if not any(j in hot for i in hot for j in HEX_ADJ[i]):
            break
    ports = ["3:1"] * 4 + RES[:]
    _sys.shuffle(ports)
    return hexes, [{"e": e, "k": k} for e, k in zip(PORT_EDGES, ports)]


def new(nseats, rng=random):
    hexes, ports = make_board()
    first = rng.randrange(nseats)
    order = [(first + i) % nseats for i in range(nseats)]
    deck = ["knight"] * 14 + ["vp"] * 5 + ["roads"] * 2 + ["plenty"] * 2 + ["monopoly"] * 2
    _sys.shuffle(deck)
    st = {"n": nseats, "hexes": hexes, "ports": ports, "robber": next(i for i, h in enumerate(hexes) if h["t"] == "desert"),
          "build": {}, "roads": {}, "hands": [{r: 0 for r in RES} for _ in range(nseats)], "devs": [[] for _ in range(nseats)],
          "knights": [0] * nseats, "deck": deck, "phase": "setup", "setup": [(s, k) for s in order for k in ("s", "r")] +
          [(s, k) for s in reversed(order) for k in ("s", "r")], "turn": first, "last_setup_v": None, "dice": None,
          "discard": {}, "after_robber": "main", "played_dev": False, "free_roads": 0, "offer": None, "longest": None,
          "longest_len": [0] * nseats, "army": None, "log": [], "result": None, "draw_offer": None, "turns": 0}
    return st


def log(st, e):
    st["log"].append(e)
    del st["log"][:-12]


# ---------------------------------------------------------------- rules helpers
def owner_v(st, v):
    b = st["build"].get(str(v))
    return b["o"] if b else None


def can_settle(st, v, seat, setup):
    if str(v) in st["build"]:
        return False
    if any(str(u) in st["build"] for u in V_ADJ[v]):
        return False
    if setup:
        return True
    return any(st["roads"].get(str(e)) == seat for e in V_EDGE[v])


def can_road(st, e, seat, near=None):
    if str(e) in st["roads"]:
        return False
    a, b = EDGE[e]
    if near is not None:
        return near in (a, b)
    for v in (a, b):
        o = owner_v(st, v)
        if o == seat:
            return True
        if o is None and any(st["roads"].get(str(x)) == seat for x in V_EDGE[v] if x != e):
            return True
    return False


def count(st, seat, kind):
    if kind == "road":
        return sum(1 for o in st["roads"].values() if o == seat)
    return sum(1 for b in st["build"].values() if b["o"] == seat and b["k"] == ("s" if kind == "settlement" else "c"))


def afford(hand, cost):
    return all(hand[r] >= n for r, n in cost.items())


def pay(st, seat, cost):
    for r, n in cost.items():
        st["hands"][seat][r] -= n


def rate(st, seat, res):
    best = 4
    for p in st["ports"]:
        a, b = EDGE[p["e"]]
        if owner_v(st, a) == seat or owner_v(st, b) == seat:
            if p["k"] == "3:1":
                best = min(best, 3)
            elif p["k"] == res:
                best = 2
    return best


def longest_road(st, seat):
    mine = [e for e, o in ((int(k), v) for k, v in st["roads"].items()) if o == seat]
    if not mine:
        return 0
    edges = set(mine)
    best = 0

    def dfs(v, used, length):
        nonlocal best
        best = max(best, length)
        o = owner_v(st, v)
        if length and o is not None and o != seat:
            return                                      # someone else's building cuts the road
        for e in V_EDGE[v]:
            if e in edges and e not in used:
                a, b = EDGE[e]
                dfs(b if a == v else a, used | {e}, length + 1)
    for e in mine:
        for v in EDGE[e]:
            dfs(v, frozenset(), 0)
    return best


def update_awards(st):
    for s in range(st["n"]):
        st["longest_len"][s] = longest_road(st, s)
    cur = st["longest"]
    top = max(st["longest_len"])
    if top >= 5:
        leaders = [s for s in range(st["n"]) if st["longest_len"][s] == top]
        if cur is None or st["longest_len"][cur] < top:
            st["longest"] = leaders[0] if len(leaders) == 1 else (cur if cur in leaders else None)
    elif cur is not None and st["longest_len"][cur] < 5:
        st["longest"] = None
    k = st["knights"]
    if max(k) >= 3:
        lead = [s for s in range(st["n"]) if k[s] == max(k)]
        if st["army"] is None or (len(lead) == 1 and k[lead[0]] > k[st["army"]]):
            st["army"] = lead[0] if len(lead) == 1 else st["army"]


def points(st, seat, hidden=True):
    p = sum(1 if b["k"] == "s" else 2 for b in st["build"].values() if b["o"] == seat)
    p += 2 if st["longest"] == seat else 0
    p += 2 if st["army"] == seat else 0
    if hidden:
        p += sum(1 for d in st["devs"][seat] if d["k"] == "vp")
    return p


def check_win(st):
    s = st["turn"]
    if points(st, s) >= WIN:
        st["result"] = {"winner": s, "winners": [s], "why": "%d points" % points(st, s)}
        return True
    return False


def produce(st, roll):
    got = [{r: 0 for r in RES} for _ in range(st["n"])]
    for h, hx in enumerate(st["hexes"]):
        if hx["n"] != roll or h == st["robber"]:
            continue
        res = TERRAIN[hx["t"]]
        for v in HEX_V[h]:
            b = st["build"].get(str(v))
            if b:
                n = 1 if b["k"] == "s" else 2
                st["hands"][b["o"]][res] += n
                got[b["o"]][res] += n
    return got


def hand_size(h):
    return sum(h.values())


def victims(st, h, seat):
    return sorted(set(owner_v(st, v) for v in HEX_V[h] if owner_v(st, v) not in (None, seat) and hand_size(st["hands"][owner_v(st, v)])))


def steal(st, seat, victim):
    h = st["hands"][victim]
    pool = [r for r in RES for _ in range(h[r])]
    if not pool:
        return None
    r = _sys.choice(pool)
    h[r] -= 1
    st["hands"][seat][r] += 1
    return r


# ---------------------------------------------------------------- game interface
def waiting(st):
    if st["result"]:
        return []
    if st["phase"] == "setup":
        return [st["setup"][0][0]]
    if st["phase"] == "discard":
        return sorted(int(s) for s in st["discard"])
    w = [st["turn"]]
    if st["offer"]:
        w += [s for s in range(st["n"]) if s != st["turn"] and str(s) not in st["offer"]["resp"]]
    return w


def turn(st):
    if st["result"]:
        return None
    return st["setup"][0][0] if st["phase"] == "setup" else st["turn"]


def result(st):
    return st["result"]


def legal(st, seat):
    """What this seat can place right now: settlements, cities, roads."""
    out = {"settle": [], "city": [], "road": []}
    if st["phase"] == "setup":
        if st["setup"][0][0] != seat:
            return out
        if st["setup"][0][1] == "s":
            out["settle"] = [v for v in range(len(VERT)) if can_settle(st, v, seat, True)]
        else:
            out["road"] = [e for e in range(len(EDGE)) if can_road(st, e, seat, near=st["last_setup_v"])]
        return out
    if seat != st["turn"] or st["phase"] not in ("main", "free_roads"):
        return out
    out["road"] = [e for e in range(len(EDGE)) if can_road(st, e, seat)] if count(st, seat, "road") < LIMIT["road"] else []
    if st["phase"] == "main":
        if count(st, seat, "settlement") < LIMIT["settlement"]:
            out["settle"] = [v for v in range(len(VERT)) if can_settle(st, v, seat, False)]
        if count(st, seat, "city") < LIMIT["city"]:
            out["city"] = [int(v) for v, b in st["build"].items() if b["o"] == seat and b["k"] == "s"]
    return out


def start_turn(st):
    st["phase"] = "roll"
    st["played_dev"] = False
    st["dice"] = None
    st["offer"] = None
    st["turns"] += 1
    for d in st["devs"][st["turn"]]:
        d["new"] = False


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    hand = st["hands"][seat]
    if kind == "resign":
        if st["n"] != 2:
            raise ValueError("Resigning is only for two-player games.")
        st["result"] = {"winner": 1 - seat, "winners": [1 - seat], "why": "Opponent resigned"}
        return
    # ---- setup
    if st["phase"] == "setup":
        who, step = st["setup"][0]
        if seat != who:
            raise ValueError("It isn't your turn to place.")
        if step == "s" and kind == "settle":
            v = a.get("v")
            if not isinstance(v, int) or not 0 <= v < len(VERT) or not can_settle(st, v, seat, True):
                raise ValueError("You can't build a settlement there.")
            st["build"][str(v)] = {"o": seat, "k": "s"}
            st["last_setup_v"] = v
            if len(st["setup"]) <= st["n"] * 2:             # second round: collect the neighbours
                for h in V_HEX[v]:
                    res = TERRAIN[st["hexes"][h]["t"]]
                    if res:
                        hand[res] += 1
            st["setup"].pop(0)
            return
        if step == "r" and kind == "road":
            e = a.get("e")
            if not isinstance(e, int) or not 0 <= e < len(EDGE) or not can_road(st, e, seat, near=st["last_setup_v"]):
                raise ValueError("Place the road next to the settlement you just built.")
            st["roads"][str(e)] = seat
            st["setup"].pop(0)
            if not st["setup"]:
                st["turn"] = st["turn"]
                start_turn(st)
            return
        raise ValueError("Place your " + ("settlement" if step == "s" else "road") + ".")
    # ---- discards (anyone with more than 7 after a 7)
    if st["phase"] == "discard":
        if kind != "discard" or str(seat) not in st["discard"]:
            raise ValueError("Waiting for discards.")
        give = a.get("cards") or {}
        need = st["discard"][str(seat)]
        if sum(give.get(r, 0) for r in RES) != need or any(give.get(r, 0) < 0 or give.get(r, 0) > hand[r] for r in RES):
            raise ValueError("Discard exactly %d cards." % need)
        for r in RES:
            hand[r] -= give.get(r, 0)
        del st["discard"][str(seat)]
        log(st, {"seat": seat, "discarded": need})
        if not st["discard"]:
            st["phase"] = "robber"
        return
    # ---- trade responses come from the other players
    if kind == "respond":
        o = st["offer"]
        if not o or seat == st["turn"]:
            raise ValueError("There's no trade offer for you.")
        ok = bool(a.get("accept")) and afford(hand, o["get"])
        o["resp"][str(seat)] = ok
        return
    if seat != st["turn"]:
        raise ValueError("It isn't your turn.")
    if kind == "roll":
        if st["phase"] != "roll":
            raise ValueError("You've already rolled.")
        d = [_sys.randint(1, 6), _sys.randint(1, 6)]
        st["dice"] = d
        total = sum(d)
        if total == 7:
            st["discard"] = {str(s): hand_size(st["hands"][s]) // 2 for s in range(st["n"]) if hand_size(st["hands"][s]) > 7}
            st["phase"] = "discard" if st["discard"] else "robber"
            st["after_robber"] = "main"
            log(st, {"seat": seat, "roll": d})
        else:
            got = produce(st, total)
            st["phase"] = "main"
            log(st, {"seat": seat, "roll": d, "got": got})
        return
    if kind == "robber":
        if st["phase"] != "robber":
            raise ValueError("You can't move the robber now.")
        h = a.get("hex")
        if not isinstance(h, int) or not 0 <= h < len(HEX) or h == st["robber"]:
            raise ValueError("Move the robber to a different hex.")
        st["robber"] = h
        vs = victims(st, h, seat)
        victim = a.get("victim")
        if vs and victim not in vs:
            victim = vs[0] if len(vs) == 1 else None
            if victim is None:
                raise ValueError("Choose who to steal from.")
        took = steal(st, seat, victim) if vs else None
        log(st, {"seat": seat, "robber": h, "victim": victim if vs else None, "stole": bool(took)})
        st["_stolen"] = [seat, took]
        st["phase"] = st["after_robber"]
        return
    if kind == "play":
        card = a.get("card")
        if st["played_dev"]:
            raise ValueError("You've already played a development card this turn.")
        if st["phase"] not in ("roll", "main") or (card != "knight" and st["phase"] != "main"):
            raise ValueError("You can't play that now.")
        d = next((x for x in st["devs"][seat] if x["k"] == card and not x["new"]), None)
        if not d or card == "vp":
            raise ValueError("You don't have that card to play (cards bought this turn have to wait).")
        if card == "plenty":
            pick = a.get("res") or []
            if len(pick) != 2 or any(r not in RES for r in pick):
                raise ValueError("Choose two resources.")
            for r in pick:
                hand[r] += 1
        elif card == "monopoly":
            r = a.get("res")
            if r not in RES:
                raise ValueError("Choose a resource.")
            n = 0
            for s in range(st["n"]):
                if s != seat:
                    n += st["hands"][s][r]
                    st["hands"][s][r] = 0
            hand[r] += n
            log(st, {"seat": seat, "monopoly": r, "n": n})
        st["devs"][seat].remove(d)
        st["played_dev"] = True
        if card == "knight":
            st["knights"][seat] += 1
            st["after_robber"] = st["phase"]
            st["phase"] = "robber"
            update_awards(st)
        elif card == "roads":
            st["free_roads"] = 2
            st["phase"] = "free_roads"
        log(st, {"seat": seat, "played": card})
        check_win(st)
        return
    if st["phase"] == "free_roads" and kind == "road":
        e = a.get("e")
        if not isinstance(e, int) or not 0 <= e < len(EDGE) or not can_road(st, e, seat) or count(st, seat, "road") >= LIMIT["road"]:
            raise ValueError("You can't build a road there.")
        st["roads"][str(e)] = seat
        st["free_roads"] -= 1
        if st["free_roads"] == 0 or not legal(st, seat)["road"]:
            st["phase"] = "main"
        update_awards(st)
        check_win(st)
        return
    if st["phase"] == "free_roads" and kind == "done_roads":
        st["phase"] = "main"
        return
    if st["phase"] != "main":
        raise ValueError({"roll": "Roll the dice first.", "robber": "Move the robber first."}.get(st["phase"], "Not now."))
    if kind in ("road", "settle", "city"):
        what = {"road": "road", "settle": "settlement", "city": "city"}[kind]
        if not afford(hand, COST[what]):
            raise ValueError("You don't have the resources for a %s." % what)
        if kind == "road":
            e = a.get("e")
            if not isinstance(e, int) or e not in legal(st, seat)["road"]:
                raise ValueError("You can't build a road there.")
            st["roads"][str(e)] = seat
        elif kind == "settle":
            v = a.get("v")
            if not isinstance(v, int) or v not in legal(st, seat)["settle"]:
                raise ValueError("You can't build a settlement there.")
            st["build"][str(v)] = {"o": seat, "k": "s"}
        else:
            v = a.get("v")
            if not isinstance(v, int) or v not in legal(st, seat)["city"]:
                raise ValueError("Cities go on your own settlements.")
            st["build"][str(v)] = {"o": seat, "k": "c"}
        pay(st, seat, COST[what])
        log(st, {"seat": seat, "built": what})
        update_awards(st)
        check_win(st)
        return
    if kind == "buy":
        if not afford(hand, COST["dev"]):
            raise ValueError("A development card costs sheep, wheat and ore.")
        if not st["deck"]:
            raise ValueError("No development cards left.")
        pay(st, seat, COST["dev"])
        st["devs"][seat].append({"k": st["deck"].pop(), "new": True})
        log(st, {"seat": seat, "bought": True})
        check_win(st)
        return
    if kind == "bank":
        give, get = a.get("give"), a.get("get")
        if give not in RES or get not in RES or give == get:
            raise ValueError("Pick what to give and what to get.")
        r = rate(st, seat, give)
        if hand[give] < r:
            raise ValueError("You need %d %s for that trade." % (r, give))
        hand[give] -= r
        hand[get] += 1
        log(st, {"seat": seat, "bank": [r, give, get]})
        return
    if kind == "offer":
        give = {r: int(a.get("give", {}).get(r, 0)) for r in RES}
        get = {r: int(a.get("get", {}).get(r, 0)) for r in RES}
        if not any(give.values()) or not any(get.values()) or any(v < 0 for v in list(give.values()) + list(get.values())):
            raise ValueError("Offer something and ask for something.")
        if not afford(hand, give):
            raise ValueError("You don't have what you're offering.")
        st["offer"] = {"give": give, "get": get, "resp": {}}
        return
    if kind == "cancel_offer":
        st["offer"] = None
        return
    if kind == "accept_offer":
        o = st["offer"]
        w = a.get("with")
        if not o or not isinstance(w, int) or not o["resp"].get(str(w)):
            raise ValueError("That player hasn't accepted.")
        other = st["hands"][w]
        if not afford(hand, o["give"]) or not afford(other, o["get"]):
            st["offer"] = None
            raise ValueError("Someone no longer has the cards; the offer is off.")
        for r in RES:
            hand[r] += o["get"][r] - o["give"][r]
            other[r] += o["give"][r] - o["get"][r]
        log(st, {"seat": seat, "traded_with": w, "give": o["give"], "get": o["get"]})
        st["offer"] = None
        return
    if kind == "end":
        st["offer"] = None
        st["turn"] = (st["turn"] + 1) % st["n"]
        start_turn(st)
        return
    raise ValueError("Unknown action.")


def view(st, seat):
    pub = []
    for s in range(st["n"]):
        pub.append({"vp": points(st, s, hidden=(s == seat or bool(st["result"]))), "cards": hand_size(st["hands"][s]),
                    "devs": len(st["devs"][s]), "knights": st["knights"][s], "road": st["longest_len"][s],
                    "roads_left": LIMIT["road"] - count(st, s, "road"), "settle_left": LIMIT["settlement"] - count(st, s, "settlement"),
                    "city_left": LIMIT["city"] - count(st, s, "city")})
    v = {"n": st["n"], "hexes": st["hexes"], "ports": st["ports"], "robber": st["robber"], "build": st["build"], "roads": st["roads"],
         "phase": st["phase"], "turn": turn(st), "waiting": waiting(st), "dice": st["dice"], "players": pub,
         "longest": st["longest"], "army": st["army"], "offer": st["offer"], "log": st["log"][-8:], "deck": len(st["deck"]),
         "setup_step": st["setup"][0][1] if st["phase"] == "setup" else None, "free_roads": st["free_roads"],
         "discard": st["discard"], "result": st["result"], "draw_offer": None, "played_dev": st["played_dev"]}
    if seat is not None:
        v["hand"] = st["hands"][seat]
        v["devs"] = st["devs"][seat]
        v["legal"] = legal(st, seat)
        v["rates"] = {r: rate(st, seat, r) for r in RES}
        if st["phase"] == "robber" and st["turn"] == seat:
            v["robber_targets"] = {h: victims(st, h, seat) for h in range(len(HEX)) if h != st["robber"]}
    return v


# ---------------------------------------------------------------- computer
def vscore(st, v, seat):
    s = 0.0
    kinds = set()
    for h in V_HEX[v]:
        hx = st["hexes"][h]
        if hx["n"]:
            s += PIPS[hx["n"]] * (0.6 if h == st["robber"] else 1)
            kinds.add(TERRAIN[hx["t"]])
    s += len(kinds) * 1.2
    for p in st["ports"]:
        if v in EDGE[p["e"]]:
            s += 1.5
    return s


def need_for(hand, cost):
    return {r: max(0, n - hand[r]) for r, n in cost.items() if n > hand[r]}


def bot(st, seat, level, rng=random):
    if st["result"] or seat not in waiting(st):
        return None
    hand = st["hands"][seat]
    if st["phase"] == "setup":
        lg = legal(st, seat)
        if lg["settle"]:
            vs = sorted(lg["settle"], key=lambda v: -(vscore(st, v, seat) + rng.random() * (3 if level == "easy" else 0.3)))
            return {"type": "settle", "v": vs[0]}
        def road_value(e):
            far = [u for u in EDGE[e] if u != st["last_setup_v"]][0]
            return max([vscore(st, w, seat) for w in V_ADJ[far] if can_settle(st, w, seat, True)] or [0]) + rng.random()
        return {"type": "road", "e": max(lg["road"], key=road_value)}
    if st["phase"] == "discard":
        need = st["discard"][str(seat)]
        give = {r: 0 for r in RES}
        h = dict(hand)
        for _ in range(need):
            r = max(RES, key=lambda x: h[x])
            h[r] -= 1
            give[r] += 1
        return {"type": "discard", "cards": give}
    if st["offer"] and seat != st["turn"]:
        o = st["offer"]
        mine = points(st, st["turn"], hidden=False)
        gain = sum(o["give"].values())
        loss = sum(o["get"].values())
        ok = afford(hand, o["get"]) and mine < WIN - 2 and gain >= loss and level != "easy" or (level == "easy" and afford(hand, o["get"]) and rng.random() < 0.5)
        return {"type": "respond", "accept": bool(ok)}
    if st["offer"]:
        return {"type": "cancel_offer"} if not any(st["offer"]["resp"].values()) and len(st["offer"]["resp"]) >= st["n"] - 1 else None
    if st["phase"] == "roll":
        knight = next((d for d in st["devs"][seat] if d["k"] == "knight" and not d["new"]), None)
        robbed = any(owner_v(st, v) == seat for v in HEX_V[st["robber"]])
        if knight and not st["played_dev"] and (robbed or (level == "hard" and st["knights"][seat] >= 2)):
            return {"type": "play", "card": "knight"}
        return {"type": "roll"}
    if st["phase"] == "robber":
        leader = max((s for s in range(st["n"]) if s != seat), key=lambda s: points(st, s, hidden=False) + hand_size(st["hands"][s]) * 0.1)
        def hval(h):
            if any(owner_v(st, v) == seat for v in HEX_V[h]):
                return -100
            n = st["hexes"][h]["n"]
            p = PIPS.get(n, 0)
            return sum(p * (2 if owner_v(st, v) == leader else 1) for v in HEX_V[h] if owner_v(st, v) is not None) + rng.random()
        hs = [h for h in range(len(HEX)) if h != st["robber"]]
        h = max(hs, key=hval)
        vs = victims(st, h, seat)
        return {"type": "robber", "hex": h, "victim": (leader if leader in vs else (vs[0] if vs else None))}
    if st["phase"] == "free_roads":
        lg = legal(st, seat)["road"]
        if not lg:
            return {"type": "done_roads"}
        return {"type": "road", "e": max(lg, key=lambda e: road_target(st, e, seat) + rng.random())}
    # main phase
    lg = legal(st, seat)
    if afford(hand, COST["city"]) and lg["city"]:
        return {"type": "city", "v": max(lg["city"], key=lambda v: vscore(st, v, seat))}
    if afford(hand, COST["settlement"]) and lg["settle"]:
        return {"type": "settle", "v": max(lg["settle"], key=lambda v: vscore(st, v, seat))}
    for card in ("plenty", "monopoly", "roads"):
        d = next((x for x in st["devs"][seat] if x["k"] == card and not x["new"]), None)
        if d and not st["played_dev"] and level != "easy":
            if card == "plenty":
                want = need_for(hand, COST["city"] if lg["city"] else COST["settlement"])
                pick = (list(want.keys()) * 2 + ["ore", "wheat"])[:2]
                return {"type": "play", "card": "plenty", "res": pick}
            if card == "monopoly":
                r = max(RES, key=lambda x: sum(st["hands"][s][x] for s in range(st["n"]) if s != seat))
                if sum(st["hands"][s][r] for s in range(st["n"]) if s != seat) >= 3:
                    return {"type": "play", "card": "monopoly", "res": r}
            if card == "roads" and lg["road"] and count(st, seat, "road") < 13:
                return {"type": "play", "card": "roads"}
    settle_spots = lg["settle"]
    if afford(hand, COST["road"]) and lg["road"] and count(st, seat, "settlement") < LIMIT["settlement"] and (not settle_spots or level == "hard" and hand_size(hand) > 6):
        best = max(lg["road"], key=lambda e: road_target(st, e, seat) + rng.random() * 0.2)
        if road_target(st, best, seat) > 0 or st["longest"] != seat:
            return {"type": "road", "e": best}
    if afford(hand, COST["dev"]) and st["deck"] and (level != "easy" or rng.random() < 0.5) and not (lg["city"] and hand["ore"] >= 2):
        return {"type": "buy"}
    # trade with the bank towards the next build
    goal = COST["city"] if lg["city"] else COST["settlement"] if (settle_spots or count(st, seat, "road") < 15) else COST["dev"]
    want = need_for(hand, goal)
    if want and level != "easy":
        spare = {r: hand[r] - goal.get(r, 0) for r in RES}
        for r in sorted(RES, key=lambda x: -spare[x]):
            if spare[r] >= rate(st, seat, r):
                return {"type": "bank", "give": r, "get": max(want, key=lambda x: want[x])}
    return {"type": "end"}


def road_target(st, e, seat):
    """How good the settlement spots within two steps of this road would be."""
    best = 0
    for v in EDGE[e]:
        if can_settle(st, v, seat, True):
            best = max(best, vscore(st, v, seat))
        for w in V_ADJ[v]:
            if can_settle(st, w, seat, True):
                best = max(best, vscore(st, w, seat) * 0.7)
    return best

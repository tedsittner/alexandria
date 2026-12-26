"""World Conquest on a world map: 2 to 4 players (the computer can take seats). 42 territories, 6 continents.
(rules/conquestwa.py plays the same game on a map of Washington's counties.)

Setup: territories are dealt out at random with one army each; everyone then places their remaining starting
armies at the same time (40 / 35 / 30 each for 2 / 3 / 4 players). A turn:
  1. Reinforce: territories / 3 (at least 3) + continent bonuses + any card set you trade in (you must trade
     with 5 or more cards). Sets: three of a kind, one of each, or any two with a wild. Sets are worth 4, 6, 8,
     10, 12, 15, then 5 more each time; a traded card showing a territory you own puts 2 extra armies there.
  2. Attack as often as you like: up to 3 dice (one fewer than your armies there) against the defender's up
     to 2; highest dice compared, ties go to the defender. Take a territory and move in at least as many
     armies as dice rolled. Knock a player out and you take their cards.
  3. Fortify once: move armies between two of your territories joined through your own land.
Take at least one territory in a turn and you draw a card. Hold every territory (or be the last player) to win.
"""
import random

ID = "conquest"
CATEGORY = "board"
TITLE = "World Conquest"
BLURB = "Conquer the world: reinforce, attack with dice, hold continents. Two to four players or the computer."
SEATS = (2, 4)
SEAT_NAMES = ["Player 1", "Player 2", "Player 3", "Player 4"]
LEVELS = ["easy", "medium", "hard"]
ASSETS = ["conquestmap.js"]          # the map drawing, loaded before web/conquest.js
BOT_DELAY = 0.5
_sys = random.SystemRandom()

CONTINENTS = [("na", "North America", 5), ("sa", "South America", 2), ("eu", "Europe", 5),
              ("af", "Africa", 3), ("as", "Asia", 7), ("au", "Australia", 2)]
T = [  # id, name, continent, neighbours
    ("alaska", "Alaska", "na", ["nwt", "alberta", "kamchatka"]),
    ("nwt", "Northwest Territory", "na", ["alaska", "alberta", "ontario", "greenland"]),
    ("greenland", "Greenland", "na", ["nwt", "ontario", "quebec", "iceland"]),
    ("alberta", "Alberta", "na", ["alaska", "nwt", "ontario", "wus"]),
    ("ontario", "Ontario", "na", ["nwt", "alberta", "wus", "eus", "quebec", "greenland"]),
    ("quebec", "Quebec", "na", ["ontario", "eus", "greenland"]),
    ("wus", "Western United States", "na", ["alberta", "ontario", "eus", "cam"]),
    ("eus", "Eastern United States", "na", ["wus", "ontario", "quebec", "cam"]),
    ("cam", "Central America", "na", ["wus", "eus", "venezuela"]),
    ("venezuela", "Venezuela", "sa", ["cam", "peru", "brazil"]),
    ("peru", "Peru", "sa", ["venezuela", "brazil", "argentina"]),
    ("brazil", "Brazil", "sa", ["venezuela", "peru", "argentina", "nafrica"]),
    ("argentina", "Argentina", "sa", ["peru", "brazil"]),
    ("iceland", "Iceland", "eu", ["greenland", "gb", "scandinavia"]),
    ("gb", "Great Britain", "eu", ["iceland", "scandinavia", "neurope", "weurope"]),
    ("scandinavia", "Scandinavia", "eu", ["iceland", "gb", "neurope", "ukraine"]),
    ("neurope", "Northern Europe", "eu", ["gb", "scandinavia", "ukraine", "seurope", "weurope"]),
    ("weurope", "Western Europe", "eu", ["gb", "neurope", "seurope", "nafrica"]),
    ("seurope", "Southern Europe", "eu", ["weurope", "neurope", "ukraine", "mideast", "egypt", "nafrica"]),
    ("ukraine", "Ukraine", "eu", ["scandinavia", "neurope", "seurope", "mideast", "afghanistan", "ural"]),
    ("nafrica", "North Africa", "af", ["brazil", "weurope", "seurope", "egypt", "eafrica", "congo"]),
    ("egypt", "Egypt", "af", ["nafrica", "seurope", "mideast", "eafrica"]),
    ("eafrica", "East Africa", "af", ["egypt", "nafrica", "congo", "safrica", "madagascar", "mideast"]),
    ("congo", "Congo", "af", ["nafrica", "eafrica", "safrica"]),
    ("safrica", "South Africa", "af", ["congo", "eafrica", "madagascar"]),
    ("madagascar", "Madagascar", "af", ["eafrica", "safrica"]),
    ("ural", "Ural", "as", ["ukraine", "siberia", "china", "afghanistan"]),
    ("siberia", "Siberia", "as", ["ural", "yakutsk", "irkutsk", "mongolia", "china"]),
    ("yakutsk", "Yakutsk", "as", ["siberia", "kamchatka", "irkutsk"]),
    ("kamchatka", "Kamchatka", "as", ["yakutsk", "irkutsk", "mongolia", "japan", "alaska"]),
    ("irkutsk", "Irkutsk", "as", ["siberia", "yakutsk", "kamchatka", "mongolia"]),
    ("mongolia", "Mongolia", "as", ["irkutsk", "kamchatka", "japan", "china", "siberia"]),
    ("japan", "Japan", "as", ["kamchatka", "mongolia"]),
    ("afghanistan", "Afghanistan", "as", ["ukraine", "ural", "china", "india", "mideast"]),
    ("china", "China", "as", ["afghanistan", "ural", "siberia", "mongolia", "siam", "india"]),
    ("mideast", "Middle East", "as", ["ukraine", "afghanistan", "india", "egypt", "eafrica", "seurope"]),
    ("india", "India", "as", ["mideast", "afghanistan", "china", "siam"]),
    ("siam", "Siam", "as", ["india", "china", "indonesia"]),
    ("indonesia", "Indonesia", "au", ["siam", "newguinea", "waus"]),
    ("newguinea", "New Guinea", "au", ["indonesia", "eaus", "waus"]),
    ("waus", "Western Australia", "au", ["indonesia", "newguinea", "eaus"]),
    ("eaus", "Eastern Australia", "au", ["waus", "newguinea"]),
]
START = {2: 40, 3: 35, 4: 30}
SET_VALUES = [4, 6, 8, 10, 12, 15]
WIN_TEXT = "World conquered"


def use_map(terrs, continents):
    """Set the board. rules/conquestwa.py loads its own copy of this module and calls this with Washington."""
    global T, CONTINENTS, N, IDS, IDX, NAME, CONT, ADJ, BONUS, MEMBERS
    T, CONTINENTS = terrs, continents
    N = len(T)
    IDS = [t[0] for t in T]
    IDX = {t[0]: i for i, t in enumerate(T)}
    NAME = [t[1] for t in T]
    CONT = [t[2] for t in T]
    ADJ = [[IDX[n] for n in t[3]] for t in T]
    BONUS = {c: b for c, _, b in CONTINENTS}
    MEMBERS = {c: [i for i in range(N) if CONT[i] == c] for c, _, _ in CONTINENTS}
    nb = dict((x[0], x[3]) for x in T)
    for a in T:                           # the neighbor lists must agree both ways
        for n in a[3]:
            assert a[0] in nb[n], (a[0], n)
        assert a[2] in BONUS, a


use_map(T, CONTINENTS)


def new_deck():
    kinds = ["inf", "cav", "art"]
    d = [{"t": i, "k": kinds[i % 3]} for i in range(N)] + [{"t": None, "k": "wild"}, {"t": None, "k": "wild"}]
    _sys.shuffle(d)
    return d


def new(nseats, rng=random):
    order = list(range(N))
    _sys.shuffle(order)
    owner = [0] * N
    for k, i in enumerate(order):
        owner[i] = k % nseats
    st = {"n": nseats, "owner": owner, "armies": [1] * N, "phase": "setup",
          "pool": [START[nseats] - owner.count(s) for s in range(nseats)], "setup_done": [False] * nseats,
          "turn": rng.randrange(nseats), "cards": [[] for _ in range(nseats)], "deck": new_deck(), "sets": 0,
          "conquered": False, "reinforce": 0, "last": None, "log": [], "move": None, "alive": [True] * nseats,
          "result": None, "draw_offer": None, "turns": 0}
    return st


def owned(st, s):
    return [i for i in range(N) if st["owner"][i] == s]


def income(st, s):
    mine = owned(st, s)
    n = max(3, len(mine) // 3)
    for c, members in MEMBERS.items():
        if all(st["owner"][i] == s for i in members):
            n += BONUS[c]
    return n


def is_set(cards):
    if len(cards) != 3:
        return False
    ks = [c["k"] for c in cards]
    w = ks.count("wild")
    rest = [k for k in ks if k != "wild"]
    if w >= 1:
        return True
    return len(set(rest)) == 1 or len(set(rest)) == 3


def set_value(n):
    return SET_VALUES[n] if n < len(SET_VALUES) else 15 + 5 * (n - len(SET_VALUES) + 1)


def log(st, e):
    st["last"] = e
    st["log"].append(e)
    del st["log"][:-14]


def start_turn(st):
    s = st["turn"]
    st["phase"] = "reinforce"
    st["reinforce"] = income(st, s)
    st["conquered"] = False
    st["move"] = None
    st["turns"] += 1


def next_player(st):
    s = st["turn"]
    for k in range(1, st["n"] + 1):
        t = (s + k) % st["n"]
        if st["alive"][t]:
            st["turn"] = t
            break
    start_turn(st)


def waiting(st):
    if st["result"]:
        return []
    if st["phase"] == "setup":
        return [s for s in range(st["n"]) if not st["setup_done"][s]]
    return [st["turn"]]


def turn(st):
    return None if st["result"] or st["phase"] == "setup" else st["turn"]


def result(st):
    return st["result"]


def connected(st, a, b, s):
    seen, stack = {a}, [a]
    while stack:
        x = stack.pop()
        if x == b:
            return True
        for y in ADJ[x]:
            if y not in seen and st["owner"][y] == s:
                seen.add(y)
                stack.append(y)
    return False


def roll_battle(att_dice, def_dice):
    a = sorted((_sys.randint(1, 6) for _ in range(att_dice)), reverse=True)
    d = sorted((_sys.randint(1, 6) for _ in range(def_dice)), reverse=True)
    al = dl = 0
    for x, y in zip(a, d):
        if x > y:
            dl += 1
        else:
            al += 1
    return a, d, al, dl


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    if kind == "resign":
        if st["n"] != 2:
            raise ValueError("Resigning is only for two-player games.")
        st["result"] = {"winner": 1 - seat, "winners": [1 - seat], "why": "Opponent resigned"}
        return
    if st["phase"] == "setup":
        if kind != "place":
            raise ValueError("Place your starting armies first.")
        t, n = a.get("t"), a.get("n", 1)
        if not isinstance(t, int) or not 0 <= t < N or st["owner"][t] != seat:
            raise ValueError("Place armies on your own territories.")
        if not isinstance(n, int) or n < 1 or n > st["pool"][seat]:
            raise ValueError("You don't have that many armies left to place.")
        st["armies"][t] += n
        st["pool"][seat] -= n
        if st["pool"][seat] == 0:
            st["setup_done"][seat] = True
        if all(st["setup_done"]):
            start_turn(st)
        return
    if seat != st["turn"]:
        raise ValueError("It isn't your turn.")
    if kind == "trade":
        if st["phase"] != "reinforce":
            raise ValueError("Trade cards at the start of your turn.")
        idx = a.get("cards")
        hand = st["cards"][seat]
        if not isinstance(idx, list) or len(set(idx)) != 3 or any(not isinstance(i, int) or not 0 <= i < len(hand) for i in idx):
            raise ValueError("Choose three cards.")
        cs = [hand[i] for i in idx]
        if not is_set(cs):
            raise ValueError("Those three aren't a set.")
        val = set_value(st["sets"])
        st["sets"] += 1
        st["reinforce"] += val
        bonus_t = None
        for c in cs:
            if c["t"] is not None and st["owner"][c["t"]] == seat:
                bonus_t = c["t"]
                st["armies"][c["t"]] += 2
                break
        st["cards"][seat] = [c for i, c in enumerate(hand) if i not in idx]
        st["deck"] = cs + st["deck"]
        log(st, {"seat": seat, "trade": val, "bonus": bonus_t})
        return
    if kind == "place":
        if st["phase"] != "reinforce":
            raise ValueError("You've already placed your reinforcements.")
        if len(st["cards"][seat]) >= 5:
            raise ValueError("With 5 or more cards you must trade a set first.")
        t, n = a.get("t"), a.get("n", 1)
        if not isinstance(t, int) or not 0 <= t < N or st["owner"][t] != seat:
            raise ValueError("Place armies on your own territories.")
        if not isinstance(n, int) or n < 1 or n > st["reinforce"]:
            raise ValueError("You don't have that many armies left.")
        st["armies"][t] += n
        st["reinforce"] -= n
        if st["reinforce"] == 0:
            st["phase"] = "attack"
        return
    if kind == "attack":
        if st["phase"] != "attack":
            raise ValueError("You can't attack now.")
        f, t = a.get("from"), a.get("to")
        if not isinstance(f, int) or not isinstance(t, int) or not 0 <= f < N or not 0 <= t < N:
            raise ValueError("Pick a territory to attack from and one to attack.")
        if st["owner"][f] != seat or st["owner"][t] == seat or t not in ADJ[f]:
            raise ValueError("Attack a neighboring enemy territory from one of yours.")
        if st["armies"][f] < 2:
            raise ValueError("You need at least 2 armies to attack.")
        blitz = bool(a.get("blitz"))
        dice = a.get("dice", 3)
        rolls = []
        defender = st["owner"][t]
        while True:
            ad = max(1, min(dice if isinstance(dice, int) else 3, 3, st["armies"][f] - 1))
            dd = min(2, st["armies"][t])
            ar, dr, al, dl = roll_battle(ad, dd)
            st["armies"][f] -= al
            st["armies"][t] -= dl
            rolls.append([ar, dr])
            if st["armies"][t] == 0 or not blitz or st["armies"][f] < 2:
                break
        res = {"seat": seat, "from": f, "to": t, "rolls": rolls[-3:], "n_rolls": len(rolls), "defender": defender}
        if st["armies"][t] == 0:
            st["owner"][t] = seat
            st["conquered"] = True
            res["took"] = True
            st["move"] = {"from": f, "to": t, "min": ad, "max": st["armies"][f] - 1}
            st["phase"] = "move"
            if not owned(st, defender):
                st["alive"][defender] = False
                st["cards"][seat] += st["cards"][defender]
                st["cards"][defender] = []
                res["eliminated"] = defender
                alive = [s for s in range(n_players(st)) if st["alive"][s]]
                if len(alive) == 1:
                    st["armies"][t] = st["armies"][f] - 1
                    st["armies"][f] = 1
                    st["result"] = {"winner": seat, "winners": [seat], "why": WIN_TEXT if len(owned(st, seat)) == N else "Last player standing"}
            if st["move"]["min"] >= st["move"]["max"] and not st["result"]:
                do_move(st, st["move"]["max"])
        log(st, res)
        return
    if kind == "occupy":
        if st["phase"] != "move":
            raise ValueError("Nothing to move in.")
        n = a.get("n")
        m = st["move"]
        if not isinstance(n, int) or not m["min"] <= n <= m["max"]:
            raise ValueError("Move between %d and %d armies." % (m["min"], m["max"]))
        do_move(st, n)
        return
    if kind == "end_attack":
        if st["phase"] != "attack":
            raise ValueError("You're not attacking.")
        st["phase"] = "fortify"
        return
    if kind == "fortify":
        if st["phase"] != "fortify":
            raise ValueError("You can't fortify now.")
        f, t, n = a.get("from"), a.get("to"), a.get("n")
        if not all(isinstance(x, int) for x in (f, t, n)) or not (0 <= f < N and 0 <= t < N) or f == t:
            raise ValueError("Pick two of your territories.")
        if st["owner"][f] != seat or st["owner"][t] != seat or not connected(st, f, t, seat):
            raise ValueError("Fortify between your own territories joined by your own land.")
        if not 1 <= n <= st["armies"][f] - 1:
            raise ValueError("Leave at least one army behind.")
        st["armies"][f] -= n
        st["armies"][t] += n
        log(st, {"seat": seat, "fortify": n, "from": f, "to": t})
        end_turn(st)
        return
    if kind == "end_turn":
        if st["phase"] not in ("fortify", "attack"):
            raise ValueError("Place your reinforcements first.")
        end_turn(st)
        return
    raise ValueError("Unknown action.")


def n_players(st):
    return st["n"]


def do_move(st, n):
    m = st["move"]
    st["armies"][m["from"]] -= n
    st["armies"][m["to"]] += n
    st["move"] = None
    st["phase"] = "attack"


def end_turn(st):
    s = st["turn"]
    if st["conquered"] and st["deck"]:
        st["cards"][s].append(st["deck"].pop())
    next_player(st)


def view(st, seat):
    v = {"n": st["n"], "owner": st["owner"], "armies": st["armies"], "phase": st["phase"], "turn": turn(st),
         "waiting": waiting(st), "pool": st["pool"], "setup_done": st["setup_done"], "reinforce": st["reinforce"],
         "move": st["move"], "last": st["last"], "log": st["log"][-8:], "card_counts": [len(c) for c in st["cards"]],
         "next_set": set_value(st["sets"]), "alive": st["alive"], "income": [income(st, s) for s in range(st["n"])],
         "territories": [len(owned(st, s)) for s in range(st["n"])], "result": st["result"], "draw_offer": None,
         "conquered": st["conquered"]}
    if seat is not None:
        v["cards"] = st["cards"][seat]
    return v


# ---------------------------------------------------------------- computer
def border(st, s, i):
    return any(st["owner"][j] != s for j in ADJ[i])


def target_continent(st, s):
    best, bv = None, -1e9
    for c, members in MEMBERS.items():
        mine = sum(1 for i in members if st["owner"][i] == s)
        enemy = sum(st["armies"][i] for i in members if st["owner"][i] != s)
        v = mine / len(members) * 10 + BONUS[c] - enemy * 0.4 - len(members) * 0.3
        if mine and v > bv:
            best, bv = c, v
    return best


def bot(st, seat, level, rng=random):
    if st["result"] or seat not in waiting(st):
        return None
    mine = owned(st, seat)
    focus = target_continent(st, seat)

    def best_border():
        cands = [i for i in mine if border(st, seat, i)] or mine
        if level == "easy":
            return rng.choice(cands)
        def score(i):
            threat = sum(st["armies"][j] for j in ADJ[i] if st["owner"][j] != seat)
            return (CONT[i] == focus) * 6 + threat * 0.5 - st["armies"][i] * 0.3 + rng.random()
        return max(cands, key=score)

    if st["phase"] == "setup":
        n = min(st["pool"][seat], 3)
        return {"type": "place", "t": best_border(), "n": n}
    if st["phase"] == "reinforce":
        hand = st["cards"][seat]
        if len(hand) >= 3:
            for combo in __import__("itertools").combinations(range(len(hand)), 3):
                if is_set([hand[i] for i in combo]) and (len(hand) >= 5 or level != "easy"):
                    return {"type": "trade", "cards": list(combo)}
        n = st["reinforce"] if level != "easy" else max(1, st["reinforce"] // 2)
        return {"type": "place", "t": best_border(), "n": n}
    if st["phase"] == "move":
        m = st["move"]
        # leave enough behind if the old territory still borders enemies
        keep_back = 3 if border(st, seat, m["from"]) and level != "easy" else 0
        n = max(m["min"], min(m["max"], st["armies"][m["from"]] - 1 - keep_back))
        return {"type": "occupy", "n": n}
    if st["phase"] == "attack":
        ratio = {"easy": 2.0, "medium": 1.4, "hard": 1.15}[level]
        best, bv = None, -1e9
        for f in mine:
            if st["armies"][f] < 3:
                continue
            for t in ADJ[f]:
                if st["owner"][t] == seat:
                    continue
                if st["armies"][f] - 1 < st["armies"][t] * ratio + 1:
                    continue
                v = (st["armies"][f] - st["armies"][t]) + (CONT[t] == focus) * 5
                members = MEMBERS[CONT[t]]
                if sum(1 for i in members if st["owner"][i] != seat) == 1:
                    v += BONUS[CONT[t]] * 3                     # completes a continent
                if not owned_count(st, st["owner"][t]) > 1:
                    v += 8                                      # knocks a player out
                if v > bv:
                    best, bv = (f, t), v
        if best and (level != "easy" or rng.random() < 0.7):
            return {"type": "attack", "from": best[0], "to": best[1], "dice": 3, "blitz": True}
        return {"type": "end_attack"}
    if st["phase"] == "fortify":
        interior = [i for i in mine if not border(st, seat, i) and st["armies"][i] > 1]
        if interior and level != "easy":
            f = max(interior, key=lambda i: st["armies"][i])
            targets = [i for i in mine if border(st, seat, i) and connected(st, f, i, seat)]
            if targets:
                t = max(targets, key=lambda i: sum(st["armies"][j] for j in ADJ[i] if st["owner"][j] != seat))
                return {"type": "fortify", "from": f, "to": t, "n": st["armies"][f] - 1}
        return {"type": "end_turn"}
    return None


def owned_count(st, s):
    return sum(1 for o in st["owner"] if o == s)

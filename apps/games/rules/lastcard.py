"""Last Card for 2 to 4 players (the computer can take seats). 108 cards: in each colour one 0, two each of 1-9,
Skip, Reverse and Draw Two; plus four Wild and four Wild Draw Four. Match the top card's colour, number or
symbol, or play a wild and pick the colour. Can't play? Draw one; if it fits you may play it, otherwise your
turn passes. Draw Two / Wild Draw Four: the next player draws and loses their turn. Reverse acts as Skip with
two players. First to empty their hand wins the round and scores the cards left in
the other hands (numbers face value, action cards 20, wilds 50). First to 200 wins.

Cards: colour R G B Y (or W for wild) + kind: 0-9, S (skip), R (reverse), D (draw two), W (wild), F (wild draw four).
"""
import random

ID = "lastcard"
CATEGORY = "cards"
TITLE = "Last Card"
BLURB = "Match colors and numbers, play skips and draw-fours, empty your hand first. Great for kids."
SEATS = (2, 4)
SEAT_NAMES = ["Player 1", "Player 2", "Player 3", "Player 4"]
LEVELS = ["easy", "medium", "hard"]
COLORS = "RGBY"
TARGET = 200
_sys = random.SystemRandom()


def deck():
    d = []
    for c in COLORS:
        d.append(c + "0")
        for k in "123456789SRD":
            d += [c + k, c + k]
    d += ["WW"] * 4 + ["WF"] * 4
    _sys.shuffle(d)
    return d


def points(card):
    k = card[1]
    return 50 if card[0] == "W" else 20 if k in "SRD" else int(k)


def deal_round(st):
    st["deck"] = deck()
    st["hands"] = [sorted(st["deck"].pop() for _ in range(7)) for _ in range(st["n"])]
    while True:
        top = st["deck"].pop()
        if top[0] != "W":
            break
        st["deck"].insert(0, top)
    st["discard"] = [top]
    st["color"] = top[0]
    st["dir"] = 1
    st["turn"] = (st["dealer"] + 1) % st["n"]
    st["drawn"] = None
    st["phase"] = "play"
    st["ready"] = []
    st["round_result"] = None
    k = top[1]
    if k == "S":
        st["turn"] = nxt(st, st["turn"])
    elif k == "R":
        st["dir"] = -1
        st["turn"] = st["dealer"] if st["n"] > 2 else nxt(st, st["turn"])
    elif k == "D":
        give(st, st["turn"], 2)
        st["turn"] = nxt(st, st["turn"])


def new(nseats, rng=random):
    st = {"n": nseats, "scores": [0] * nseats, "dealer": rng.randrange(nseats), "round": 1, "last": None, "log": [],
          "result": None, "draw_offer": None}
    deal_round(st)
    return st


def nxt(st, s):
    return (s + st["dir"]) % st["n"]


def give(st, seat, k):
    for _ in range(k):
        if not st["deck"]:
            top = st["discard"].pop()
            st["deck"] = st["discard"]
            _sys.shuffle(st["deck"])
            st["discard"] = [top]
        if st["deck"]:
            st["hands"][seat].append(st["deck"].pop())
    st["hands"][seat].sort()


def fits(st, card):
    top = st["discard"][-1]
    return card[0] == "W" or card[0] == st["color"] or card[1] == top[1]


def playable(st, seat):
    if st["drawn"] is not None:
        return [st["drawn"]] if fits(st, st["drawn"]) else []
    return sorted(set(c for c in st["hands"][seat] if fits(st, c)))


def waiting(st):
    if st["result"]:
        return []
    if st["phase"] == "play":
        return [st["turn"]]
    return [s for s in range(st["n"]) if s not in st["ready"]]


def turn(st):
    return st["turn"] if st["phase"] == "play" and not st["result"] else None


def result(st):
    return st["result"]


def log(st, e):
    st["last"] = e
    st["log"].append(e)
    del st["log"][:-12]


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    if kind == "ready":
        if st["phase"] != "between":
            raise ValueError("The round isn't over.")
        if seat not in st["ready"]:
            st["ready"].append(seat)
        if not waiting(st):
            st["round"] += 1
            st["dealer"] = (st["dealer"] + 1) % st["n"]
            deal_round(st)
        return
    if kind == "resign":
        if st["n"] != 2:
            raise ValueError("Resigning is only for two-player games.")
        st["result"] = {"winner": 1 - seat, "winners": [1 - seat], "why": "Opponent resigned"}
        return
    if st["phase"] != "play" or seat != st["turn"]:
        raise ValueError("It isn't your turn.")
    if kind == "draw":
        if st["drawn"] is not None:
            raise ValueError("You've already drawn.")
        before = set(st["hands"][seat])
        give(st, seat, 1)
        new_cards = [c for c in st["hands"][seat] if c not in before] or st["hands"][seat][-1:]
        st["drawn"] = new_cards[0]
        log(st, {"seat": seat, "draw": 1})
        if not fits(st, st["drawn"]):
            st["drawn"] = None
            st["turn"] = nxt(st, seat)
        return
    if kind == "keep":
        if st["drawn"] is None:
            raise ValueError("Nothing to keep.")
        st["drawn"] = None
        st["turn"] = nxt(st, seat)
        return
    if kind == "play":
        c = a.get("card")
        if c not in st["hands"][seat] or c not in playable(st, seat):
            raise ValueError("That card doesn't fit.")
        color = a.get("color")
        if c[0] == "W" and color not in COLORS:
            raise ValueError("Pick a color.")
        st["hands"][seat].remove(c)
        st["discard"].append(c)
        st["color"] = color if c[0] == "W" else c[0]
        st["drawn"] = None
        log(st, {"seat": seat, "card": c, "color": st["color"]})
        if not st["hands"][seat]:
            end_round(st, seat, c)
            return
        k = c[1]
        n1 = nxt(st, seat)
        if k == "S" or (k == "R" and st["n"] == 2):
            st["turn"] = nxt(st, n1)
        elif k == "R":
            st["dir"] = -st["dir"]
            st["turn"] = nxt(st, seat)
        elif k == "D":
            give(st, n1, 2)
            st["turn"] = nxt(st, n1)
        elif k == "F":
            give(st, n1, 4)
            st["turn"] = nxt(st, n1)
        else:
            st["turn"] = n1
        return
    raise ValueError("Unknown action.")


def end_round(st, seat, last_card):
    k = last_card[1]
    n1 = nxt(st, seat)
    if k == "D":
        give(st, n1, 2)
    elif k == "F":
        give(st, n1, 4)
    pts = sum(points(c) for s, h in enumerate(st["hands"]) if s != seat for c in h)
    st["scores"][seat] += pts
    st["round_result"] = {"winner": seat, "points": pts, "hands": [list(h) for h in st["hands"]]}
    st["phase"] = "between"
    if st["scores"][seat] >= TARGET:
        st["result"] = {"winner": seat, "winners": [seat], "totals": st["scores"], "why": "First to %d" % TARGET}


def view(st, seat):
    v = {"n": st["n"], "phase": st["phase"], "turn": turn(st), "waiting": waiting(st), "top": st["discard"][-1],
         "color": st["color"], "dir": st["dir"], "counts": [len(h) for h in st["hands"]], "deck": len(st["deck"]),
         "scores": st["scores"], "last": st["last"], "log": st["log"][-6:], "round": st["round"], "ready": st["ready"],
         "round_result": st["round_result"], "result": st["result"], "draw_offer": None, "target": TARGET}
    if seat is not None:
        v["hand"] = st["hands"][seat]
        v["playable"] = playable(st, seat) if st["phase"] == "play" and st["turn"] == seat else []
        v["drawn"] = st["drawn"] if st["turn"] == seat else None
    return v


# ---------------------------------------------------------------- computer
def best_color(hand):
    cnt = {c: 0 for c in COLORS}
    for x in hand:
        if x[0] in cnt:
            cnt[x[0]] += 1
    return max(COLORS, key=lambda c: cnt[c])


def bot(st, seat, level, rng=random):
    if st["result"]:
        return None
    if st["phase"] == "between":
        return {"type": "ready"} if seat not in st["ready"] else None
    if st["turn"] != seat:
        return None
    opts = playable(st, seat)
    if not opts:
        return {"type": "keep"} if st["drawn"] is not None else {"type": "draw"}
    hand = st["hands"][seat]
    nxt_count = len(st["hands"][nxt(st, seat)])
    if level == "easy":
        c = rng.choice(opts)
    else:
        def rank(c):
            k = c[1]
            s = 0
            if c[0] == "W":
                s -= 30 if level == "hard" else 10           # save wilds
                if k == "F" and nxt_count <= 2:
                    s += 60
            elif k in "SRD":
                s += 25 if nxt_count <= 3 else 5
            else:
                s += int(k)                                  # shed high numbers first
            same = sum(1 for x in hand if x[0] == c[0])
            s += same * 2
            return s
        c = max(opts, key=rank)
    a = {"type": "play", "card": c}
    if c[0] == "W":
        rest = [x for x in hand if x != c]
        a["color"] = best_color(rest) if level != "easy" else rng.choice(COLORS)
    return a

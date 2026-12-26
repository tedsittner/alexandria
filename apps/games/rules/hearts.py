"""Hearts for four players (the computer fills empty seats).

Each hand: pass three cards (left, right, across, then no pass, repeating), the 2 of clubs leads, follow suit
if you can. No hearts or queen of spades on the first trick unless you have nothing else. Hearts can't be
led until one has been played (unless you hold only hearts). Each heart is 1 point, the queen of spades 13.
Take all 26 and you shoot the moon: everyone else gets 26. When anyone reaches 100, lowest score wins.
"""
import random

ID = "hearts"
CATEGORY = "cards"
TITLE = "Hearts"
BLURB = "Classic four-player Hearts: dodge the hearts and the queen of spades. Computers fill empty seats."
SEATS = (1, 4)
FILL_TO = 4                       # the room fills the rest with computer players
SEAT_NAMES = ["South", "West", "North", "East"]
LEVELS = ["easy", "medium", "hard"]
RANKS = "23456789TJQKA"
SUITS = "CDSH"
PASS = ["left", "right", "across", "none"]
GAME_END = 100
_sys = random.SystemRandom()


def rank(c):
    return RANKS.index(c[0])


def sort_hand(h):
    return sorted(h, key=lambda c: (SUITS.index(c[1]), rank(c)))


def points(c):
    return 13 if c == "QS" else 1 if c[1] == "H" else 0


def pass_target(st, seat):
    d = PASS[(st["hand_no"] - 1) % 4]
    return {"left": (seat + 1) % 4, "right": (seat + 3) % 4, "across": (seat + 2) % 4}.get(d)


def deal(st):
    deck = [r + s for s in SUITS for r in RANKS]
    _sys.shuffle(deck)
    st["hands"] = [sort_hand(deck[i * 13:(i + 1) * 13]) for i in range(4)]
    st["passed"] = [None] * 4
    st["received"] = [[] for _ in range(4)]
    st["trick"], st["last_trick"], st["taken"] = [], None, [0] * 4
    st["tricks"] = [0] * 4
    st["broken"] = False
    st["trick_no"] = 0
    st["ready"] = []
    st["summary"] = None
    if PASS[(st["hand_no"] - 1) % 4] == "none":
        start_play(st)
    else:
        st["phase"] = "pass"


def start_play(st):
    st["phase"] = "play"
    st["turn"] = next(i for i in range(4) if "2C" in st["hands"][i])


def new(nseats, rng=random):
    st = {"scores": [0] * 4, "hand_no": 1, "result": None, "draw_offer": None}
    deal(st)
    return st


def waiting(st):
    if st["result"]:
        return []
    if st["phase"] == "pass":
        return [i for i in range(4) if st["passed"][i] is None]
    if st["phase"] == "play":
        return [st["turn"]]
    return [i for i in range(4) if i not in st["ready"]]


def turn(st):
    return st["turn"] if st["phase"] == "play" and not st["result"] else None


def result(st):
    return st["result"]


def legal(st, seat):
    hand = st["hands"][seat]
    first = st["trick_no"] == 0
    if not st["trick"]:
        if first:
            return ["2C"] if "2C" in hand else []
        if not st["broken"]:
            non = [c for c in hand if c[1] != "H"]
            if non:
                return non
        return list(hand)
    suit = st["trick"][0][1][1]
    follow = [c for c in hand if c[1] == suit]
    if follow:
        return follow
    if first:
        clean = [c for c in hand if points(c) == 0]
        if clean:
            return clean
    return list(hand)


def trick_winner(trick):
    suit = trick[0][1][1]
    return max((p for p in trick if p[1][1] == suit), key=lambda p: rank(p[1]))[0]


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    if kind == "pass":
        if st["phase"] != "pass" or st["passed"][seat] is not None:
            raise ValueError("It isn't time to pass.")
        cards = a.get("cards")
        if not isinstance(cards, list) or len(set(cards)) != 3 or any(c not in st["hands"][seat] for c in cards):
            raise ValueError("Choose three cards to pass.")
        st["passed"][seat] = list(cards)
        if all(p is not None for p in st["passed"]):
            for s in range(4):
                t = pass_target(st, s)
                for c in st["passed"][s]:
                    st["hands"][s].remove(c)
                    st["hands"][t].append(c)
                st["received"][t] = list(st["passed"][s])
            st["hands"] = [sort_hand(h) for h in st["hands"]]
            start_play(st)
        return
    if kind == "play":
        if st["phase"] != "play" or st["turn"] != seat:
            raise ValueError("It isn't your turn.")
        c = a.get("card")
        if c not in legal(st, seat):
            raise ValueError("You can't play that card now.")
        st["hands"][seat].remove(c)
        st["trick"].append([seat, c])
        st["received"][seat] = []
        if c[1] == "H":
            st["broken"] = True
        if len(st["trick"]) < 4:
            st["turn"] = (seat + 1) % 4
            return
        w = trick_winner(st["trick"])
        pts = sum(points(x[1]) for x in st["trick"])
        st["taken"][w] += pts
        st["tricks"][w] += 1
        st["last_trick"] = {"cards": st["trick"], "winner": w, "points": pts}
        st["trick"] = []
        st["trick_no"] += 1
        st["turn"] = w
        if st["trick_no"] == 13:
            end_hand(st)
        return
    if kind == "ready":
        if st["phase"] != "summary":
            raise ValueError("Nothing to continue yet.")
        if seat not in st["ready"]:
            st["ready"].append(seat)
        if len(st["ready"]) == 4:
            st["hand_no"] += 1
            deal(st)
        return
    raise ValueError("Unknown action.")


def end_hand(st):
    taken = st["taken"]
    moon = next((i for i in range(4) if taken[i] == 26), None)
    add = [0 if i == moon else 26 for i in range(4)] if moon is not None else list(taken)
    st["scores"] = [s + d for s, d in zip(st["scores"], add)]
    st["summary"] = {"taken": taken, "added": add, "moon": moon}
    st["phase"] = "summary"
    if max(st["scores"]) >= GAME_END:
        low = min(st["scores"])
        w = [i for i in range(4) if st["scores"][i] == low]
        st["result"] = {"winner": w[0] if len(w) == 1 else None, "winners": w, "totals": st["scores"],
                        "why": "Lowest score: %d" % low}


def view(st, seat):
    v = {"phase": st["phase"], "turn": turn(st), "waiting": waiting(st), "scores": st["scores"], "hand_no": st["hand_no"],
         "pass_dir": PASS[(st["hand_no"] - 1) % 4], "passed": [p is not None for p in st["passed"]],
         "trick": st["trick"], "last_trick": st["last_trick"], "taken": st["taken"], "tricks": st["tricks"],
         "counts": [len(h) for h in st["hands"]], "broken": st["broken"], "summary": st["summary"], "ready": st["ready"],
         "result": st["result"], "draw_offer": None, "first": st["trick_no"] == 0}
    if seat is not None:
        v["hand"] = st["hands"][seat]
        v["legal"] = legal(st, seat) if st["phase"] == "play" and st["turn"] == seat else []
        v["received"] = st["received"][seat]
        v["my_pass"] = st["passed"][seat]
        v["pass_to"] = pass_target(st, seat)
    return v


# ---------------------------------------------------------------- computer
def choose_pass(hand, level):
    if level == "easy":
        return _sys.sample(hand, 3)
    spades = [c for c in hand if c[1] == "S"]
    def danger(c):
        r = rank(c)
        d = r
        if c[1] == "S" and c[0] in "QKA" and len(spades) < 5:
            d += 20
        if c[1] == "H":
            d += 3
        n_suit = sum(1 for x in hand if x[1] == c[1])
        d += (6 - n_suit) * 0.8                  # shorten short suits
        if c[1] == "S" and c[0] not in "QKA":
            d -= 6
        return d
    return sorted(hand, key=danger, reverse=True)[:3]


def choose_play(st, seat, level):
    opts = legal(st, seat)
    if level == "easy" or len(opts) == 1:
        return _sys.choice(opts)
    trick = st["trick"]
    q_out = "QS" in st["hands"][seat] or any("QS" == x[1] for x in trick)
    if not trick:
        safe = sorted(opts, key=lambda c: (c[1] == "H", rank(c) + (8 if c[1] == "S" and c[0] in "KA" and not q_out else 0)))
        if "QS" not in st["hands"][seat] and level == "hard":
            low_spades = [c for c in opts if c[1] == "S" and rank(c) < rank("QS")]
            if low_spades:
                return min(low_spades, key=rank)          # smoke out the queen
        return safe[0]
    suit = trick[0][1][1]
    win_card = max((x[1] for x in trick if x[1][1] == suit), key=rank)
    trick_pts = sum(points(x[1]) for x in trick)
    last = len(trick) == 3
    follow = [c for c in opts if c[1] == suit]
    if follow:
        under = [c for c in follow if rank(c) < rank(win_card)]
        if suit == "S" and "QS" in follow and any(c[0] in "KA" for c in (x[1] for x in trick)):
            return "QS"                                     # someone else's king/ace: drop the queen on it
        if under:
            pick = max(under, key=rank)
            if pick == "QS" and len(under) > 1:
                pick = max([c for c in under if c != "QS"], key=rank)
            return pick
        if last and trick_pts == 0:
            no_q = [c for c in follow if c != "QS"]
            return max(no_q or follow, key=rank)
        no_q = [c for c in follow if c != "QS"]
        return min(no_q or follow, key=rank)
    # void: unload
    if "QS" in opts:
        return "QS"
    hearts = [c for c in opts if c[1] == "H"]
    big_spades = [c for c in opts if c[1] == "S" and c[0] in "KA"]
    if big_spades and not st["broken"] or big_spades and level == "hard":
        return big_spades[0]
    if hearts:
        return max(hearts, key=rank)
    return max(opts, key=rank)


def bot(st, seat, level, rng=random):
    if st["result"]:
        return None
    if st["phase"] == "pass" and st["passed"][seat] is None:
        return {"type": "pass", "cards": choose_pass(st["hands"][seat], level)}
    if st["phase"] == "play" and st["turn"] == seat:
        return {"type": "play", "card": choose_play(st, seat, level)}
    if st["phase"] == "summary" and seat not in st["ready"]:
        return {"type": "ready"}
    return None

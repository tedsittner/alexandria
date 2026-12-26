"""Spades for four players in two partnerships (seats 1 & 3 against 2 & 4); the computer fills empty seats.

Each hand: everyone bids how many tricks they'll take (0 = nil), starting left of the dealer. The player left of
the dealer leads; follow suit if you can; spades are trumps and can't be led until one has been played (unless
you hold nothing else). A side that makes its combined bid scores 10 per bid trick plus 1 per extra trick
(a bag); falling short loses 10 per bid trick. Every 10 bags costs 100. Nil: +100 if that player takes no
tricks, -100 if they take any (their tricks count only as bags). First side to 500 wins; a side at -200 loses.
"""
import random

from .hearts import RANKS

ID = "spades"
CATEGORY = "cards"
TITLE = "Spades"
BLURB = "Bid your tricks with a partner; spades are always trump. Computers fill empty seats."
SEATS = (1, 4)
FILL_TO = 4
SEAT_NAMES = ["South", "West", "North", "East"]
LEVELS = ["easy", "medium", "hard"]
SUITS = "CDHS"
WIN, LOSE = 500, -200
_sys = random.SystemRandom()


def rank(c):
    return RANKS.index(c[0])


def sort_hand(h):
    return sorted(h, key=lambda c: (SUITS.index(c[1]), rank(c)))


def team(s):
    return s % 2


def deal(st):
    deck = [r + s for s in SUITS for r in RANKS]
    _sys.shuffle(deck)
    st["hands"] = [sort_hand(deck[i * 13:(i + 1) * 13]) for i in range(4)]
    st["bids"] = [None] * 4
    st["tricks"] = [0] * 4
    st["trick"], st["last_trick"], st["broken"] = [], None, False
    st["turn"] = (st["dealer"] + 1) % 4
    st["phase"] = "bid"
    st["trick_no"] = 0
    st["ready"], st["summary"] = [], None


def new(nseats, rng=random):
    st = {"scores": [0, 0], "bags": [0, 0], "dealer": rng.randrange(4), "hand_no": 1, "result": None, "draw_offer": None}
    deal(st)
    return st


def waiting(st):
    if st["result"]:
        return []
    if st["phase"] in ("bid", "play"):
        return [st["turn"]]
    return [i for i in range(4) if i not in st["ready"]]


def turn(st):
    return st["turn"] if st["phase"] in ("bid", "play") and not st["result"] else None


def result(st):
    return st["result"]


def legal(st, seat):
    hand = st["hands"][seat]
    if not st["trick"]:
        if not st["broken"]:
            non = [c for c in hand if c[1] != "S"]
            if non:
                return non
        return list(hand)
    suit = st["trick"][0][1][1]
    follow = [c for c in hand if c[1] == suit]
    return follow or list(hand)


def trick_winner(trick):
    spades = [p for p in trick if p[1][1] == "S"]
    pool = spades or [p for p in trick if p[1][1] == trick[0][1][1]]
    return max(pool, key=lambda p: rank(p[1]))[0]


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    if kind == "bid":
        if st["phase"] != "bid" or st["turn"] != seat:
            raise ValueError("It isn't your bid.")
        b = a.get("bid")
        if not isinstance(b, int) or not 0 <= b <= 13:
            raise ValueError("Bid 0 (nil) to 13.")
        st["bids"][seat] = b
        st["turn"] = (seat + 1) % 4
        if all(x is not None for x in st["bids"]):
            st["phase"] = "play"
            st["turn"] = (st["dealer"] + 1) % 4
        return
    if kind == "play":
        if st["phase"] != "play" or st["turn"] != seat:
            raise ValueError("It isn't your turn.")
        c = a.get("card")
        if c not in legal(st, seat):
            raise ValueError("You can't play that card now.")
        st["hands"][seat].remove(c)
        st["trick"].append([seat, c])
        if c[1] == "S":
            st["broken"] = True
        if len(st["trick"]) < 4:
            st["turn"] = (seat + 1) % 4
            return
        w = trick_winner(st["trick"])
        st["tricks"][w] += 1
        st["last_trick"] = {"cards": st["trick"], "winner": w}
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
            st["dealer"] = (st["dealer"] + 1) % 4
            st["hand_no"] += 1
            deal(st)
        return
    raise ValueError("Unknown action.")


def end_hand(st):
    lines = [[], []]
    for t in (0, 1):
        a, b = t, t + 2
        bid = sum(st["bids"][s] for s in (a, b) if st["bids"][s] > 0)
        got = sum(st["tricks"][s] for s in (a, b) if st["bids"][s] > 0)
        nil_bags = 0
        pts = 0
        for s in (a, b):
            if st["bids"][s] == 0:
                if st["tricks"][s] == 0:
                    pts += 100
                    lines[t].append(["Nil made", 100])
                else:
                    pts -= 100
                    nil_bags += st["tricks"][s]
                    lines[t].append(["Nil broken", -100])
        if bid:
            if got >= bid:
                bags = got - bid + nil_bags
                pts += 10 * bid + bags
                lines[t].append(["Made %d" % bid, 10 * bid])
                if bags:
                    lines[t].append(["Bags", bags])
            else:
                pts -= 10 * bid
                bags = nil_bags
                lines[t].append(["Set (needed %d, took %d)" % (bid, got), -10 * bid])
        else:
            bags = nil_bags + got
            pts += bags
        st["bags"][t] += bags
        if st["bags"][t] >= 10:
            st["bags"][t] -= 10
            pts -= 100
            lines[t].append(["10 bags", -100])
        st["scores"][t] += pts
        lines[t].append(["Hand total", pts])
    st["summary"] = {"lines": lines, "tricks": list(st["tricks"]), "bids": list(st["bids"])}
    st["phase"] = "summary"
    s0, s1 = st["scores"]
    if max(s0, s1) >= WIN or min(s0, s1) <= LOSE:
        if s0 == s1:
            return                                   # tied at the line: play another hand
        w = 0 if (s0 > s1) else 1
        st["result"] = {"winner": w, "winners": [w, w + 2], "why": "%d to %d" % (max(s0, s1), min(s0, s1))}


def view(st, seat):
    v = {"phase": st["phase"], "turn": turn(st), "waiting": waiting(st), "scores": st["scores"], "bags": st["bags"],
         "bids": st["bids"], "tricks": st["tricks"], "trick": st["trick"], "last_trick": st["last_trick"],
         "counts": [len(h) for h in st["hands"]], "broken": st["broken"], "dealer": st["dealer"], "hand_no": st["hand_no"],
         "summary": st["summary"], "ready": st["ready"], "result": st["result"], "draw_offer": None, "teams": True}
    if seat is not None:
        v["hand"] = st["hands"][seat]
        v["legal"] = legal(st, seat) if st["phase"] == "play" and st["turn"] == seat else []
    return v


# ---------------------------------------------------------------- computer
def estimate(hand, level):
    est = 0.0
    by = {s: [c for c in hand if c[1] == s] for s in SUITS}
    sp = by["S"]
    for s in "CDH":
        cards = by[s]
        rs = [c[0] for c in cards]
        if "A" in rs:
            est += 1 if len(cards) <= 5 else 0.7
        if "K" in rs and len(cards) >= 2:
            est += 0.75 if len(cards) <= 4 else 0.4
        if "Q" in rs and len(cards) >= 3 and level == "hard":
            est += 0.3
        if len(cards) <= 1 and len(sp) >= 3:
            est += 0.6 if len(cards) == 0 else 0.35     # ruffing chances
    for c in sp:
        r = c[0]
        if r == "A":
            est += 1
        elif r == "K":
            est += 0.9 if len(sp) >= 2 else 0.5
        elif r == "Q":
            est += 0.7 if len(sp) >= 3 else 0.3
    est += max(0, len(sp) - 3) * 0.75
    return est


def choose_bid(st, seat, level):
    hand = st["hands"][seat]
    est = estimate(hand, level)
    if level == "easy":
        return max(1, int(round(est + _sys.choice([-1, 0, 0, 1]))))
    high = any(c[0] in "AK" for c in hand) or any(c[1] == "S" and c[0] in "QJT" for c in hand)
    partner_bid = st["bids"][(seat + 2) % 4]
    if est < 1.0 and not high and level == "hard" and partner_bid != 0 and sum(1 for c in hand if c[1] == "S") <= 3:
        return 0
    return max(1, int(round(est)))


def choose_play(st, seat, level):
    opts = legal(st, seat)
    if level == "easy" or len(opts) == 1:
        return _sys.choice(opts)
    t = team(seat)
    me_nil = st["bids"][seat] == 0
    partner = (seat + 2) % 4
    partner_nil = st["bids"][partner] == 0
    need = sum(b for s, b in enumerate(st["bids"]) if team(s) == t and b) - sum(st["tricks"][s] for s in (t, t + 2) if st["bids"][s])
    trick = st["trick"]
    low = lambda cs: min(cs, key=lambda c: (c[1] == "S", rank(c)))
    high = lambda cs: max(cs, key=lambda c: (c[1] == "S", rank(c)))
    if not trick:
        if me_nil:
            return low(opts)
        aces = [c for c in opts if c[0] == "A" and c[1] != "S"]
        if aces and need > 0:
            return aces[0]
        if need <= 0:
            return low(opts)
        return high([c for c in opts if c[1] != "S"] or opts) if level == "hard" and partner_nil else low(opts)
    win_seat = trick_winner(trick)
    winning = [c for c in opts if trick_winner(trick + [[seat, c]]) == seat]
    losing = [c for c in opts if c not in winning]
    if me_nil:
        return high(losing) if losing else low(opts)
    if win_seat == partner and not partner_nil:
        return low(losing or opts)
    if partner_nil and win_seat == partner and winning:
        return low(winning)                               # cover the nil partner
    if winning and (need > 0 or len(trick) == 3 and level == "hard"):
        return low(winning)
    return low(losing or opts)


def bot(st, seat, level, rng=random):
    if st["result"]:
        return None
    if st["phase"] == "bid" and st["turn"] == seat:
        return {"type": "bid", "bid": choose_bid(st, seat, level)}
    if st["phase"] == "play" and st["turn"] == seat:
        return {"type": "play", "card": choose_play(st, seat, level)}
    if st["phase"] == "summary" and seat not in st["ready"]:
        return {"type": "ready"}
    return None

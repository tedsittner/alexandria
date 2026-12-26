"""Cribbage for the Alexandria game service: 2, 3 or 4 players (4 = partners, seats 1 & 3 against 2 & 4).

Cards are two-character strings: rank A23456789TJQK + suit SHDC ("5H", "TS", "JD").
A hand: deal (6 each for 2 players, 5 each for 3 or 4, plus one from the deck to the crib for 3),
everyone discards to the dealer's crib (2 cards with 2 players, else 1), the starter is cut (a jack
gives the dealer 2 for his heels), the play (pegging to 31: fifteens, 31, pairs, runs, go, last card),
then the show (hands counted from the dealer's left, dealer last, then the crib). First to 121 wins,
the moment the peg gets there, even in the middle of a hand. Counting is automatic.
"""
import itertools
import random

ID = "cribbage"
CATEGORY = "cards"
TITLE = "Cribbage"
BLURB = "Two to four players (four play as partners). All pegging and hand counting is done automatically."
SEATS = (2, 4)
SEAT_NAMES = ["Seat 1", "Seat 2", "Seat 3", "Seat 4"]
LEVELS = ["easy", "medium", "hard"]
GAME = 121
RANKS = "A23456789TJQK"
SUITS = "SHDC"
_sys = random.SystemRandom()


def rank(c):
    return RANKS.index(c[0]) + 1


def value(c):
    return min(10, rank(c))


def sort_cards(cards):
    return sorted(cards, key=lambda c: (rank(c), SUITS.index(c[1])))


# ---------------------------------------------------------------- scoring
def score_hand(hand, starter, crib=False):
    """(total, [(label, points), ...]) for four cards plus the starter."""
    cards = list(hand) + ([starter] if starter else [])
    lines = []
    n15 = 0
    vals = [value(c) for c in cards]
    for k in range(2, len(cards) + 1):
        for combo in itertools.combinations(vals, k):
            if sum(combo) == 15:
                n15 += 1
    if n15:
        lines.append(("Fifteen" + (" ×%d" % n15 if n15 > 1 else ""), 2 * n15))
    counts = {}
    for c in cards:
        counts[rank(c)] = counts.get(rank(c), 0) + 1
    for r in sorted(counts):
        n = counts[r]
        if n >= 2:
            face = {"A": "aces", "T": "10s", "J": "jacks", "Q": "queens", "K": "kings"}.get(RANKS[r - 1], RANKS[r - 1] + "s")
            name = {2: "Pair of %s", 3: "Three %s", 4: "Four %s"}[n] % face
            lines.append((name, n * (n - 1)))
    r = 1
    while r <= 13:
        if counts.get(r):
            s = r
            while counts.get(r + 1):
                r += 1
            length = r - s + 1
            if length >= 3:
                mult = 1
                for x in range(s, r + 1):
                    mult *= counts[x]
                lines.append(("Run of %d" % length + (" ×%d" % mult if mult > 1 else ""), length * mult))
        r += 1
    suits = set(c[1] for c in hand)
    if len(hand) == 4 and len(suits) == 1:
        if starter and starter[1] in suits:
            lines.append(("Flush of 5", 5))
        elif not crib:
            lines.append(("Flush", 4))
    if starter:
        for c in hand:
            if c[0] == "J" and c[1] == starter[1]:
                lines.append(("One for his nob", 1))
    return sum(p for _, p in lines), lines


def peg_points(pile):
    """Points for the last card played onto the current pile (list of cards since the count reset)."""
    total = sum(value(c) for c in pile)
    lines = []
    if total == 15:
        lines.append(("Fifteen", 2))
    if total == 31:
        lines.append(("Thirty-one", 2))
    n = 1
    while n < len(pile) and rank(pile[-1 - n]) == rank(pile[-1]):
        n += 1
    if n >= 2:
        lines.append(({2: "Pair", 3: "Three of a kind", 4: "Four of a kind"}[n], n * (n - 1)))
    for k in range(len(pile), 2, -1):
        rs = sorted(rank(c) for c in pile[-k:])
        if all(rs[i + 1] - rs[i] == 1 for i in range(k - 1)):
            lines.append(("Run of %d" % k, k))
            break
    return lines


# ---------------------------------------------------------------- state helpers
def teams(st):
    return st["n"] == 4


def team(st, seat):
    return seat % 2 if teams(st) else seat


def nxt(st, seat):
    return (seat + 1) % st["n"]


def log(st, text):
    st["log"].append(text)
    del st["log"][:-40]


def add(st, seat, pts, why):
    """Peg points for seat's side; returns True if that wins the game."""
    if pts <= 0 or st["result"]:
        return False
    t = team(st, seat)
    st["back"][t] = st["score"][t]
    st["score"][t] = min(GAME, st["score"][t] + pts)
    st["last_peg"] = {"team": t, "seat": seat, "pts": pts, "why": why}
    log(st, {"seat": seat, "pts": pts, "why": why})
    if st["score"][t] >= GAME:
        winners = [s for s in range(st["n"]) if team(st, s) == t]
        losers = [x for i, x in enumerate(st["score"]) if i != t]
        skunk = " (a skunk!)" if st["n"] != 3 and losers and max(losers) < 91 else ""
        st["result"] = {"winner": seat, "winners": winners, "why": "Reached %d%s" % (GAME, skunk)}
        st["phase"] = "over"
        return True
    return False


def new_deck():
    d = [r + s for r in RANKS for s in SUITS]
    _sys.shuffle(d)
    return d


def deal(st):
    n = st["n"]
    deck = new_deck()
    per = 6 if n == 2 else 5
    st["hands"] = [sort_cards(deck[i * per:(i + 1) * per]) for i in range(n)]
    deck = deck[n * per:]
    st["crib"] = [deck.pop()] if n == 3 else []
    st["deck"] = deck
    st["starter"] = None
    st["discarded"] = [False] * n
    st["phase"] = "discard"
    st["peg"] = None
    st["show"] = None
    st["ready"] = []
    st["kept"] = None
    st["last_peg"] = None
    log(st, {"deal": st["dealer"]})


def discard_count(st):
    return 2 if st["n"] == 2 else 1


# ---------------------------------------------------------------- game interface
def new(nseats, rng=random):
    st = {"n": nseats, "dealer": rng.randrange(nseats), "score": [0] * (2 if nseats == 4 else nseats),
          "back": [0] * (2 if nseats == 4 else nseats), "log": [], "result": None, "hand_no": 1}
    deal(st)
    return st


def waiting(st):
    """Seats that need to act now."""
    if st["result"]:
        return []
    if st["phase"] == "discard":
        return [i for i in range(st["n"]) if not st["discarded"][i]]
    if st["phase"] == "play":
        return [st["peg"]["next"]]
    if st["phase"] == "show":
        return [i for i in range(st["n"]) if i not in st["ready"]]
    return []


def turn(st):
    w = waiting(st)
    return w[0] if st["phase"] == "play" and w else None


def result(st):
    return st["result"]


def playable(st, seat):
    p = st["peg"]
    return [c for c in p["left"][seat] if p["count"] + value(c) <= 31]


def start_play(st):
    st["kept"] = [list(h) for h in st["hands"]]
    st["peg"] = {"count": 0, "pile": [], "played": [], "left": [list(h) for h in st["hands"]],
                 "next": nxt(st, st["dealer"]), "last": None, "go": []}
    st["phase"] = "play"
    advance(st)


def advance(st):
    """Handle 'go's automatically until someone has a card they can play, or the play is over."""
    p = st["peg"]
    n = st["n"]
    for _ in range(4 * n + 4):
        if st["result"]:
            return
        if not any(p["left"]):
            if p["last"] is not None and not p.get("just31"):
                add(st, p["last"], 1, "Last card")
            start_show(st)
            return
        cur = p["next"]
        if playable(st, cur):
            return
        if p["left"][cur] and cur not in p["go"]:
            p["go"].append(cur)
            log(st, {"seat": cur, "go": True})
        # anyone at all able to play?
        if any(playable(st, s) for s in range(n)):
            p["next"] = nxt(st, cur)
            continue
        # nobody can: the last player to play takes the go, the count starts again
        if p["last"] is not None and p["count"] != 31:
            if add(st, p["last"], 1, "Go"):
                return
        p["count"], p["pile"], p["go"] = 0, [], []
        start = p["last"] if p["last"] is not None else cur
        p["next"] = nxt(st, start)
        log(st, {"reset": True})
    raise RuntimeError("cribbage: play did not settle")


def start_show(st):
    st["phase"] = "show"
    n, d = st["n"], st["dealer"]
    order = [(d + k) % n for k in range(1, n)] + [d]
    show = []
    for s in order:
        total, lines = score_hand(st["kept"][s], st["starter"])
        show.append({"seat": s, "crib": False, "cards": sort_cards(st["kept"][s]), "total": total, "lines": lines})
    total, lines = score_hand(st["crib"], st["starter"], crib=True)
    show.append({"seat": d, "crib": True, "cards": sort_cards(st["crib"]), "total": total, "lines": lines})
    st["show"] = show
    for h in show:
        h["counted"] = True
        if add(st, h["seat"], h["total"], "Crib" if h["crib"] else "Hand"):
            break
    for h in show:
        h.setdefault("counted", False)


def act(st, seat, a):
    kind = a.get("type")
    if st["result"]:
        raise ValueError("The game is over.")
    if kind == "discard":
        if st["phase"] != "discard":
            raise ValueError("It isn't time to discard.")
        if st["discarded"][seat]:
            raise ValueError("You've already sent your cards to the crib.")
        cards = a.get("cards")
        need = discard_count(st)
        if not isinstance(cards, list) or len(cards) != need or len(set(cards)) != need or \
                any(c not in st["hands"][seat] for c in cards):
            raise ValueError("Choose %d card%s for the crib." % (need, "s" if need > 1 else ""))
        for c in cards:
            st["hands"][seat].remove(c)
            st["crib"].append(c)
        st["discarded"][seat] = True
        if all(st["discarded"]):
            st["starter"] = st["deck"].pop(_sys.randrange(len(st["deck"])))
            log(st, {"starter": st["starter"]})
            if st["starter"][0] == "J" and add(st, st["dealer"], 2, "His heels"):
                return
            start_play(st)
        return
    if kind == "play":
        if st["phase"] != "play":
            raise ValueError("It isn't time to play a card.")
        p = st["peg"]
        if p["next"] != seat:
            raise ValueError("It isn't your turn.")
        c = a.get("card")
        if c not in p["left"][seat]:
            raise ValueError("That card isn't in your hand.")
        if p["count"] + value(c) > 31:
            raise ValueError("That would take the count past 31.")
        p["left"][seat].remove(c)
        p["pile"].append(c)
        p["played"].append([seat, c])
        p["count"] += value(c)
        p["last"] = seat
        p["just31"] = p["count"] == 31
        log(st, {"seat": seat, "card": c, "count": p["count"]})
        for why, pts in peg_points(p["pile"]):
            if add(st, seat, pts, why):
                return
        if p["count"] == 31:
            p["count"], p["pile"], p["go"] = 0, [], []
            log(st, {"reset": True})
        p["next"] = nxt(st, seat)
        advance(st)
        return
    if kind == "ready":
        if st["phase"] != "show":
            raise ValueError("Nothing to continue yet.")
        if seat not in st["ready"]:
            st["ready"].append(seat)
        if len(st["ready"]) >= st["n"]:
            st["dealer"] = nxt(st, st["dealer"])
            st["hand_no"] += 1
            deal(st)
        return
    if kind == "resign":
        if st["n"] != 2:
            raise ValueError("Resigning is only for two-player games.")
        other = 1 - seat
        st["result"] = {"winner": other, "winners": [other], "why": "Opponent resigned"}
        st["phase"] = "over"
        return
    raise ValueError("Unknown action.")


def view(st, seat):
    n = st["n"]
    show_all = st["phase"] in ("show", "over") and st["show"] is not None
    p = st["peg"]
    v = {"n": n, "teams": teams(st), "phase": st["phase"], "dealer": st["dealer"], "score": st["score"],
         "back": st["back"], "game": GAME, "starter": st["starter"], "hand_no": st["hand_no"],
         "waiting": waiting(st), "turn": turn(st), "result": st["result"], "log": st["log"][-14:],
         "last_peg": st["last_peg"], "need": discard_count(st), "discarded": st["discarded"],
         "crib_count": len(st["crib"]), "ready": st["ready"], "draw_offer": None}
    if seat is not None:
        if st["phase"] == "discard":
            v["hand"] = st["hands"][seat]
        elif p is not None:
            v["hand"] = sort_cards(p["left"][seat])
            v["kept"] = st["kept"][seat]
        else:
            v["hand"] = []
        v["playable"] = playable(st, seat) if st["phase"] == "play" and p["next"] == seat else []
    v["counts"] = [len(st["hands"][i]) if st["phase"] == "discard" else (len(p["left"][i]) if p else 0) for i in range(n)]
    if p is not None:
        v["peg"] = {"count": p["count"], "pile": p["pile"], "played": p["played"], "next": p["next"], "go": p["go"]}
    if show_all:
        v["show"] = st["show"]
    return v


# ---------------------------------------------------------------- computer player
def _avg_hand(keep, seen, crib=False, sample=None):
    deck = [r + s for r in RANKS for s in SUITS if r + s not in seen]
    if sample:
        deck = deck[::sample]
    return sum(score_hand(keep, s, crib)[0] for s in deck) / float(len(deck))


def _crib_guess(cards):
    """Rough worth of the cards thrown, for whoever owns the crib."""
    v = 0
    if len(cards) == 2:
        a, b = cards
        if value(a) + value(b) == 15:
            v += 2
        if rank(a) == rank(b):
            v += 2
        if abs(rank(a) - rank(b)) <= 2:
            v += 0.8
    v += sum(1.0 for c in cards if c[0] == "5") + sum(0.4 for c in cards if value(c) == 10 or c[0] == "J")
    return v + 1.5 * len(cards)


def choose_discard(st, seat, level):
    hand = st["hands"][seat]
    need = discard_count(st)
    if level == "easy":
        return _sys.sample(hand, need)
    mine = st["dealer"] == seat or (teams(st) and team(st, st["dealer"]) == team(st, seat))
    best, best_v = None, -999
    for throw in itertools.combinations(hand, need):
        keep = [c for c in hand if c not in throw]
        v = _avg_hand(keep, hand, sample=None if level == "hard" else 3)
        if level == "hard":
            g = _crib_guess(list(throw))
            v += g if mine else -g
        if v > best_v:
            best, best_v = list(throw), v
    return best


def choose_play(st, seat, level):
    p = st["peg"]
    cards = playable(st, seat)
    if level == "easy" or len(cards) == 1:
        return _sys.choice(cards)
    best, best_v = None, -999
    for c in cards:
        pile = p["pile"] + [c]
        v = sum(pts for _, pts in peg_points(pile)) * 10
        count = p["count"] + value(c)
        if count in (5, 21):
            v -= 6                      # easy fifteen / thirty-one for the next player
        if count < 15 and 15 - count <= 10:
            v -= 2                      # leaves a fifteen open
        if not p["pile"] and c[0] == "5":
            v -= 5                      # never lead a five
        if level == "hard":
            # don't pair what the opponent can triple; keep low cards for the go
            if len(pile) >= 2 and rank(pile[-1]) == rank(pile[-2]):
                v -= 2
            v += value(c) * 0.3 if count > 21 else -value(c) * 0.1
            if not p["pile"] and value(c) < 5:
                v += 1.5                # leads under five can't be made fifteen
        v += _sys.random() * 0.5
        if v > best_v:
            best, best_v = c, v
    return best


def bot(st, seat, level, rng=random):
    if st["result"]:
        return None
    if st["phase"] == "discard" and not st["discarded"][seat]:
        return {"type": "discard", "cards": choose_discard(st, seat, level)}
    if st["phase"] == "play" and st["peg"]["next"] == seat:
        return {"type": "play", "card": choose_play(st, seat, level)}
    if st["phase"] == "show" and seat not in st["ready"]:
        return {"type": "ready"}
    return None

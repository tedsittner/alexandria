"""Gin Rummy for two players. Ten cards each. On your turn take the top of the stock or the discard pile, then
discard one. Melds are sets (3 or 4 of a rank) or runs (3+ in a suit; ace is low). Cards in no meld are
deadwood (face cards 10, ace 1). Knock when your deadwood is 10 or less after discarding: the other player may
lay off cards onto your melds. Knocker scores the difference in deadwood; if the other player's deadwood is
equal or lower, they undercut and score the difference plus 25. Gin (no deadwood) scores 25 plus the other
player's deadwood, with no laying off. If the stock runs down to two cards the hand is a draw. Game to 100.
Melds are found for you automatically.
"""
import itertools
import random

ID = "gin"
CATEGORY = "cards"
TITLE = "Gin Rummy"
BLURB = "Two-player rummy: build sets and runs, knock when your deadwood is low. Melds are arranged for you."
SEATS = (2, 2)
SEAT_NAMES = ["Player 1", "Player 2"]
LEVELS = ["easy", "medium", "hard"]
RANKS = "A23456789TJQK"
SUITS = "SHDC"
TARGET = 100
_sys = random.SystemRandom()


def rank(c):
    return RANKS.index(c[0]) + 1


def dv(c):
    return min(10, rank(c))


def sort_hand(h):
    return sorted(h, key=lambda c: (SUITS.index(c[1]), rank(c)))


def all_melds(hand):
    melds = []
    by_rank = {}
    for c in hand:
        by_rank.setdefault(rank(c), []).append(c)
    for cs in by_rank.values():
        if len(cs) >= 3:
            melds.append(tuple(sorted(cs)))
            if len(cs) == 4:
                melds += [tuple(sorted(x)) for x in itertools.combinations(cs, 3)]
    for s in SUITS:
        rs = sorted(rank(c) for c in hand if c[1] == s)
        rset = set(rs)
        for a in rs:
            run = [a]
            b = a + 1
            while b in rset:
                run.append(b)
                if len(run) >= 3:
                    melds.append(tuple(RANKS[r - 1] + s for r in run))
                b += 1
    return melds


def best_melds(hand):
    """(deadwood value, [melds], [deadwood cards]) with the least deadwood."""
    hand = list(hand)
    melds = all_melds(hand)
    best = [sum(dv(c) for c in hand), [], hand]

    def go(i, used, chosen):
        dead = [c for c in hand if c not in used]
        d = sum(dv(c) for c in dead)
        if d < best[0]:
            best[0], best[1], best[2] = d, list(chosen), dead
        for j in range(i, len(melds)):
            m = melds[j]
            if not used.intersection(m):
                go(j + 1, used | set(m), chosen + [m])
    go(0, frozenset(), [])
    return best[0], [list(m) for m in best[1]], sort_hand(best[2])


def deal(st):
    d = [r + s for s in SUITS for r in RANKS]
    _sys.shuffle(d)
    st["hands"] = [sort_hand(d[:10]), sort_hand(d[10:20])]
    st["stock"] = d[21:]
    st["discard"] = [d[20]]
    st["turn"] = 1 - st["dealer"]
    st["drew"] = False
    st["phase"] = "play"
    st["ready"] = []
    st["summary"] = None
    st["taken"] = [[], []]           # cards each player picked up from the discard pile (public)


def new(nseats, rng=random):
    st = {"scores": [0, 0], "dealer": rng.randrange(2), "hand_no": 1, "result": None, "draw_offer": None, "boxes": [0, 0]}
    deal(st)
    return st


def waiting(st):
    if st["result"]:
        return []
    if st["phase"] == "play":
        return [st["turn"]]
    return [s for s in (0, 1) if s not in st["ready"]]


def turn(st):
    return st["turn"] if st["phase"] == "play" and not st["result"] else None


def result(st):
    return st["result"]


def layoff(melds, cards):
    """Lay off as many of cards as possible onto melds; returns remaining cards and the list laid off."""
    melds = [list(m) for m in melds]
    rest = list(cards)
    laid = []
    changed = True
    while changed:
        changed = False
        for c in list(rest):
            for m in melds:
                is_set = len(set(rank(x) for x in m)) == 1
                ok = False
                if is_set and rank(c) == rank(m[0]) and len(m) < 4:
                    ok = True
                elif not is_set and c[1] == m[0][1]:
                    rs = sorted(rank(x) for x in m)
                    if rank(c) == rs[0] - 1 or rank(c) == rs[-1] + 1:
                        ok = True
                if ok:
                    m.append(c)
                    rest.remove(c)
                    laid.append(c)
                    changed = True
                    break
    return rest, laid


def score_hand(st, knocker):
    other = 1 - knocker
    kd, km, kdead = best_melds(st["hands"][knocker])
    od, om, odead = best_melds(st["hands"][other])
    gin = kd == 0
    laid = []
    if not gin:
        odead, laid = layoff(km, odead)
        od = sum(dv(c) for c in odead)
    if gin:
        winner, pts, why = knocker, 25 + od, "Gin"
    elif od <= kd:
        winner, pts, why = other, kd - od + 25, "Undercut"
    else:
        winner, pts, why = knocker, od - kd, "Knock"
    st["scores"][winner] += pts
    st["boxes"][winner] += 1
    st["summary"] = {"knocker": knocker, "winner": winner, "points": pts, "why": why, "laid": laid,
                     "melds": [km, om] if knocker == 0 else [om, km], "dead": [kdead, odead] if knocker == 0 else [odead, kdead],
                     "deadwood": [kd, od] if knocker == 0 else [od, kd]}
    st["phase"] = "summary"
    if st["scores"][winner] >= TARGET:
        st["result"] = {"winner": winner, "winners": [winner], "totals": st["scores"], "why": "First to %d" % TARGET}


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    if kind == "ready":
        if st["phase"] != "summary":
            raise ValueError("Nothing to continue yet.")
        if seat not in st["ready"]:
            st["ready"].append(seat)
        if len(st["ready"]) == 2:
            st["dealer"] = 1 - st["dealer"]
            st["hand_no"] += 1
            deal(st)
        return
    if kind == "resign":
        st["result"] = {"winner": 1 - seat, "winners": [1 - seat], "why": "Opponent resigned"}
        return
    if st["phase"] != "play" or st["turn"] != seat:
        raise ValueError("It isn't your turn.")
    if kind == "draw":
        if st["drew"]:
            raise ValueError("You've already drawn: now discard.")
        src = a.get("from")
        if src == "discard" and st["discard"]:
            c = st["discard"].pop()
            st["taken"][seat].append(c)
        elif src == "stock" and st["stock"]:
            c = st["stock"].pop()
        else:
            raise ValueError("Draw from the stock or the discard pile.")
        st["hands"][seat] = sort_hand(st["hands"][seat] + [c])
        st["drew"] = c
        st["drew_from"] = src
        return
    if kind == "discard":
        if not st["drew"]:
            raise ValueError("Draw first.")
        c = a.get("card")
        if c not in st["hands"][seat]:
            raise ValueError("That card isn't in your hand.")
        if c == st["drew"] and st.get("drew_from") == "discard":
            raise ValueError("You can't throw back the card you just picked up.")
        rest = [x for x in st["hands"][seat] if x != c]
        if a.get("knock"):
            d = best_melds(rest)[0]
            if d > 10:
                raise ValueError("You need 10 or less deadwood to knock (you'd have %d)." % d)
        st["hands"][seat] = rest
        st["discard"].append(c)
        st["drew"] = False
        if a.get("knock"):
            score_hand(st, seat)
            return
        if len(st["stock"]) <= 2:
            st["summary"] = {"draw": True}
            st["phase"] = "summary"
            return
        st["turn"] = 1 - seat
        return
    raise ValueError("Unknown action.")


def view(st, seat):
    v = {"phase": st["phase"], "turn": turn(st), "waiting": waiting(st), "top": st["discard"][-1] if st["discard"] else None,
         "stock": len(st["stock"]), "scores": st["scores"], "hand_no": st["hand_no"], "drew": bool(st["drew"]) if st["turn"] == seat else None,
         "summary": st["summary"], "ready": st["ready"], "result": st["result"], "draw_offer": None, "taken": st["taken"],
         "dealer": st["dealer"], "target": TARGET, "counts": [len(h) for h in st["hands"]]}
    if seat is not None:
        h = st["hands"][seat]
        if len(h) == 11:
            # after drawing: best discard (least deadwood left), so the page can say whether you can knock
            opts = [(best_melds([x for x in h if x != c])[0], c) for c in h]
            v["knock_with"] = {c: d for d, c in opts if d <= 10}
            d, m, dead = best_melds(h)
        else:
            d, m, dead = best_melds(h)
        v["hand"] = h
        v["melds"], v["dead"], v["deadwood"] = m, dead, d
        v["just_drew"] = st["drew"] if st["turn"] == seat else None
    return v


# ---------------------------------------------------------------- computer
def bot(st, seat, level, rng=random):
    if st["result"]:
        return None
    if st["phase"] == "summary":
        return {"type": "ready"} if seat not in st["ready"] else None
    if st["turn"] != seat:
        return None
    h = st["hands"][seat]
    if not st["drew"]:
        top = st["discard"][-1] if st["discard"] else None
        if top:
            now = min(best_melds([x for x in h + [top] if x != c])[0] for c in h)
            base = best_melds(h)[0]
            gain = base - now
            if (level == "easy" and gain >= 5) or (level != "easy" and (gain >= 4 or (gain > 0 and dv(top) <= 3))):
                return {"type": "draw", "from": "discard"}
        return {"type": "draw", "from": "stock"}
    opp_taken = st["taken"][1 - seat]
    best = None
    for c in h:
        if c == st["drew"] and st.get("drew_from") == "discard":
            continue
        rest = [x for x in h if x != c]
        d = best_melds(rest)[0]
        danger = 0
        if level == "hard":
            for t in opp_taken:                       # don't feed what the opponent is collecting
                if rank(t) == rank(c) or (t[1] == c[1] and abs(rank(t) - rank(c)) <= 2):
                    danger += 3
        key = d + danger + (rng.random() * 3 if level == "easy" else 0)
        if best is None or key < best[0]:
            best = (key, c, d)
    _, c, d = best
    knock_at = {"easy": 10, "medium": 10 if len(st["stock"]) < 20 else 6, "hard": 0 if len(st["stock"]) > 22 else 4 if len(st["stock"]) > 12 else 10}[level]
    return {"type": "discard", "card": c, "knock": d <= knock_at}

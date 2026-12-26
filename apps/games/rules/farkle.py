"""Farkle: 1 to 4 players. Roll six dice, set aside scoring dice, then roll the rest or bank the turn's points.
A roll with nothing that scores is a farkle: the turn's points are lost. Score with all six dice = hot dice:
roll all six again. First to 10,000 starts the last round; everyone else gets one more turn; highest total wins.

Scoring: single 1 = 100, single 5 = 50; three of a kind = face x 100 (three 1s = 300); four of a kind 1000;
five of a kind 2000; six of a kind 3000; 1-2-3-4-5-6 straight 1500; three pairs 1500; four of a kind plus a
pair 1500; two triplets 2500. Only dice that score may be set aside.
"""
import itertools
import random
from functools import lru_cache

ID = "farkle"
CATEGORY = "dice"
TITLE = "Farkle"
BLURB = "Push your luck with six dice. First to 10,000. Play alone, with friends, or the computer."
SEATS = (1, 4)
SEAT_NAMES = ["Player 1", "Player 2", "Player 3", "Player 4"]
LEVELS = ["easy", "medium", "hard"]
TARGET = 10000
_sys = random.SystemRandom()


@lru_cache(maxsize=None)
def _best(counts):
    """Highest score using every die in counts (tuple of 6), or None if some die can't score."""
    n = sum(counts)
    if n == 0:
        return 0
    opts = []
    if n == 6:
        if all(c == 1 for c in counts):
            opts.append(1500)
        if sorted(counts) == [0, 0, 0, 0, 3, 3]:
            opts.append(2500)
        if sorted(counts)[-3:] == [2, 2, 2] or sorted(counts) == [0, 0, 0, 0, 2, 4]:
            opts.append(1500)
    for f in range(6):
        c = counts[f]
        for k, pts in ((6, 3000), (5, 2000), (4, 1000), (3, 300 if f == 0 else (f + 1) * 100)):
            if c >= k:
                rest = list(counts)
                rest[f] -= k
                r = _best(tuple(rest))
                if r is not None:
                    opts.append(pts + r)
        if f in (0, 4) and c >= 1:
            rest = list(counts)
            rest[f] -= 1
            r = _best(tuple(rest))
            if r is not None:
                opts.append((100 if f == 0 else 50) + r)
    return max(opts) if opts else None


def score(dice):
    counts = [0] * 6
    for d in dice:
        counts[d - 1] += 1
    return _best(tuple(counts))


def can_score(dice):
    return any(score([dice[i] for i in idx]) for k in range(1, len(dice) + 1) for idx in itertools.combinations(range(len(dice)), k))


def new(nseats, rng=random):
    return {"n": nseats, "scores": [0] * nseats, "turn": 0, "dice": [], "kept": [], "turn_pts": 0, "rolled": False,
            "left": 6, "last": None, "final_from": None, "result": None, "turns": [0] * nseats, "rollid": 0, "draw_offer": None}


def turn(st):
    return None if st["result"] else st["turn"]


def result(st):
    return st["result"]


def view(st, seat):
    return {"n": st["n"], "scores": st["scores"], "turn": turn(st), "dice": st["dice"], "kept": st["kept"],
            "turn_pts": st["turn_pts"], "rolled": st["rolled"], "left": st["left"], "last": st["last"],
            "final_from": st["final_from"], "result": st["result"], "target": TARGET, "turns": st["turns"],
            "rollid": st["rollid"], "draw_offer": None}


def _roll(st):
    st["dice"] = sorted(_sys.randint(1, 6) for _ in range(st["left"]))
    st["rolled"] = True
    st["rollid"] += 1
    if not can_score(st["dice"]):
        st["last"] = {"seat": st["turn"], "farkle": True, "dice": st["dice"], "lost": st["turn_pts"]}
        _next(st)


def _next(st):
    seat = st["turn"]
    st["turns"][seat] += 1
    st["turn_pts"], st["kept"], st["left"], st["rolled"] = 0, [], 6, False
    st["turn"] = (seat + 1) % st["n"]
    if st["n"] == 1 and st["scores"][0] >= TARGET:
        st["result"] = {"winner": 0, "winners": [], "solo": True, "totals": st["scores"],
                        "why": "Reached %d in %d turns" % (TARGET, st["turns"][0])}
    elif st["final_from"] is not None and st["turn"] == st["final_from"]:
        best = max(st["scores"])
        w = [i for i in range(st["n"]) if st["scores"][i] == best]
        st["result"] = {"winner": w[0] if len(w) == 1 else None, "winners": w, "totals": st["scores"],
                        "why": "%s points" % format(best, ",")}


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    if kind == "resign":
        if st["n"] != 2:
            raise ValueError("Resigning is only for two-player games.")
        st["result"] = {"winner": 1 - seat, "winners": [1 - seat], "why": "Opponent resigned"}
        return
    if seat != st["turn"]:
        raise ValueError("It isn't your turn.")
    if kind == "roll":
        if st["rolled"]:
            raise ValueError("Set aside some scoring dice first.")
        st["last"] = None
        _roll(st)
        return
    if kind == "keep":
        if not st["rolled"]:
            raise ValueError("Roll first.")
        idx = a.get("idx")
        if not isinstance(idx, list) or not idx or len(set(idx)) != len(idx) or any(not isinstance(i, int) or not 0 <= i < len(st["dice"]) for i in idx):
            raise ValueError("Choose dice to set aside.")
        chosen = [st["dice"][i] for i in idx]
        pts = score(chosen)
        if not pts:
            raise ValueError("Every die you set aside has to score.")
        st["turn_pts"] += pts
        st["kept"].append(sorted(chosen))
        st["left"] -= len(idx)
        hot = st["left"] == 0
        if hot:
            st["left"] = 6
        st["dice"] = []
        st["rolled"] = False
        if a.get("then") == "bank":
            banked = st["turn_pts"]
            st["scores"][seat] += banked
            st["last"] = {"seat": seat, "bank": banked}
            if st["scores"][seat] >= TARGET and st["final_from"] is None and st["n"] > 1:
                st["final_from"] = seat
            _next(st)
        else:
            st["last"] = {"seat": seat, "hot": True} if hot else None
            _roll(st)
        return
    raise ValueError("Unknown action.")


# ---------------------------------------------------------------- computer
BANK = {"easy": {6: 10 ** 9, 5: 350, 4: 350, 3: 350, 2: 0, 1: 0},
        "medium": {6: 10 ** 9, 5: 1500, 4: 700, 3: 350, 2: 250, 1: 250},
        "hard": {6: 10 ** 9, 5: 2000, 4: 1000, 3: 400, 2: 300, 1: 300}}


def bot(st, seat, level, rng=random):
    if st["result"] or st["turn"] != seat:
        return None
    if not st["rolled"]:
        return {"type": "roll"}
    dice = st["dice"]
    best, best_v = None, -1
    for k in range(1, len(dice) + 1):
        for idx in itertools.combinations(range(len(dice)), k):
            pts = score([dice[i] for i in idx])
            if not pts:
                continue
            left = len(dice) - k
            v = pts + (450 if left == 0 else 55 * left)
            if level == "easy":
                v = pts
            if v > best_v:
                best, best_v = list(idx), v
    pts = score([dice[i] for i in best])
    total = st["turn_pts"] + pts
    left = len(dice) - len(best) or 6
    mine = st["scores"][seat]
    others = [s for i, s in enumerate(st["scores"]) if i != seat]
    leader = max(others) if others else 0
    if st["final_from"] is not None:
        bank = mine + total > leader                      # last chance: roll until in the lead
    else:
        bank = total >= BANK[level][left] or (mine + total >= TARGET)
        if level == "hard" and leader >= TARGET - 1500 and mine + total < leader:
            bank = total >= BANK[level][left] * 2       # behind near the end: push harder
    return {"type": "keep", "idx": best, "then": "bank" if bank else "roll"}

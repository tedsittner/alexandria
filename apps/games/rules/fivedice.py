"""Five Dice for the Alexandria game service: 1 to 4 players, one tablet each (or alone).

Each turn: up to three rolls of five dice, holding any dice between rolls, then the player must fill
one empty box on their score card (a zero if nothing fits). 13 rounds. Upper section bonus of 35 for
63 or more. Extra fives of a kind after a 50 in that box score 100 each and are jokers: the matching
upper box must be used if it is open; otherwise any lower box, with full house and the straights at
full value; otherwise a zero in an open upper box. Highest total wins.
"""
import itertools
import random

ID = "fivedice"
CATEGORY = "dice"
TITLE = "Five Dice"
BLURB = "Five dice, three rolls, thirteen boxes. Play alone, with up to four players, or against the computer."
SEATS = (1, 4)
SEAT_NAMES = ["Player 1", "Player 2", "Player 3", "Player 4"]
LEVELS = ["easy", "medium", "hard"]
UPPER = ["ones", "twos", "threes", "fours", "fives", "sixes"]
LOWER = ["three_kind", "four_kind", "full_house", "small_straight", "large_straight", "fivedice", "chance"]
CATS = UPPER + LOWER
LABELS = {"ones": "Ones", "twos": "Twos", "threes": "Threes", "fours": "Fours", "fives": "Fives", "sixes": "Sixes",
          "three_kind": "3 of a kind", "four_kind": "4 of a kind", "full_house": "Full house",
          "small_straight": "Sm. straight", "large_straight": "Lg. straight", "fivedice": "5 of a kind", "chance": "Chance"}
_sys = random.SystemRandom()


def raw_score(cat, dice):
    counts = [dice.count(f) for f in range(1, 7)]
    total = sum(dice)
    if cat in UPPER:
        f = UPPER.index(cat) + 1
        return f * counts[f - 1]
    if cat == "three_kind":
        return total if max(counts) >= 3 else 0
    if cat == "four_kind":
        return total if max(counts) >= 4 else 0
    if cat == "full_house":
        return 25 if sorted(counts)[-2:] == [2, 3] else 0
    s = set(dice)
    if cat == "small_straight":
        return 30 if any(set(r) <= s for r in ((1, 2, 3, 4), (2, 3, 4, 5), (3, 4, 5, 6))) else 0
    if cat == "large_straight":
        return 40 if s in ({1, 2, 3, 4, 5}, {2, 3, 4, 5, 6}) else 0
    if cat == "fivedice":
        return 50 if max(counts) == 5 else 0
    return total                                   # chance


def options(sheet, dice):
    """{cat: points} for the boxes this roll may go in, joker rules applied."""
    is_y = len(set(dice)) == 1
    open_cats = [c for c in CATS if sheet[c] is None]
    if is_y and sheet["fivedice"] is not None:      # joker
        up = UPPER[dice[0] - 1]
        if sheet[up] is None:
            return {up: raw_score(up, dice)}
        lower = [c for c in LOWER if sheet[c] is None]
        if lower:
            out = {}
            for c in lower:
                out[c] = {"full_house": 25, "small_straight": 30, "large_straight": 40}.get(c, raw_score(c, dice))
            return out
        return {c: 0 for c in open_cats}
    return {c: raw_score(c, dice) for c in open_cats}


def totals(sheet, ybonus):
    upper = sum(sheet[c] or 0 for c in UPPER)
    bonus = 35 if upper >= 63 else 0
    lower = sum(sheet[c] or 0 for c in LOWER)
    return {"upper": upper, "bonus": bonus, "lower": lower, "ybonus": 100 * ybonus,
            "total": upper + bonus + lower + 100 * ybonus}


# ---------------------------------------------------------------- game interface
def new(nseats, rng=random):
    return {"n": nseats, "turn": 0, "round": 1, "dice": [0] * 5, "held": [False] * 5, "rolls": 0,
            "sheets": [{c: None for c in CATS} for _ in range(nseats)], "ybonus": [0] * nseats,
            "last": None, "result": None, "rollid": 0}


def turn(st):
    return None if st["result"] else st["turn"]


def result(st):
    return st["result"]


def view(st, seat):
    me = st["turn"]
    opts = options(st["sheets"][me], st["dice"]) if st["rolls"] and not st["result"] else {}
    return {"n": st["n"], "turn": turn(st), "round": st["round"], "dice": st["dice"], "held": st["held"],
            "rolls": st["rolls"], "rolls_left": 3 - st["rolls"], "sheets": st["sheets"], "ybonus": st["ybonus"],
            "totals": [totals(st["sheets"][i], st["ybonus"][i]) for i in range(st["n"])],
            "options": opts, "last": st["last"], "result": st["result"], "rollid": st["rollid"],
            "cats": CATS, "labels": LABELS, "draw_offer": None}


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
        if st["rolls"] >= 3:
            raise ValueError("That was your last roll: pick a box.")
        held = a.get("held") if st["rolls"] else [False] * 5
        if not isinstance(held, list) or len(held) != 5:
            held = [False] * 5
        held = [bool(h) for h in held]
        st["dice"] = [d if h else _sys.randint(1, 6) for d, h in zip(st["dice"], held)]
        st["held"] = held
        st["rolls"] += 1
        st["rollid"] += 1
        return
    if kind == "score":
        if not st["rolls"]:
            raise ValueError("Roll first.")
        cat = a.get("cat")
        opts = options(st["sheets"][seat], st["dice"])
        if cat not in opts:
            raise ValueError("You can't use that box for this roll.")
        sheet = st["sheets"][seat]
        bonus = len(set(st["dice"])) == 1 and sheet["fivedice"] == 50
        if bonus:
            st["ybonus"][seat] += 1
        sheet[cat] = opts[cat]
        st["last"] = {"seat": seat, "cat": cat, "pts": opts[cat], "dice": list(st["dice"]), "ybonus": bonus}
        # next player
        st["turn"] = (seat + 1) % st["n"]
        if st["turn"] == 0:
            st["round"] += 1
        st["dice"], st["held"], st["rolls"] = [0] * 5, [False] * 5, 0
        if st["round"] > 13:
            t = [totals(st["sheets"][i], st["ybonus"][i])["total"] for i in range(st["n"])]
            best = max(t)
            winners = [i for i in range(st["n"]) if t[i] == best]
            st["round"] = 13
            st["result"] = {"winner": winners[0] if len(winners) == 1 else None, "winners": winners if st["n"] > 1 else [],
                            "why": ("Final score %d" % best) if st["n"] == 1 else
                            ("Tied at %d" % best if len(winners) > 1 else "%d points" % best), "solo": st["n"] == 1,
                            "totals": t}
        return
    raise ValueError("Unknown action.")


# ---------------------------------------------------------------- computer player
PAR = {"ones": 2.1, "twos": 5.3, "threes": 8.6, "fours": 12.2, "fives": 15.7, "sixes": 19.2, "three_kind": 21.7,
       "four_kind": 13.1, "full_house": 22.6, "small_straight": 29.5, "large_straight": 32.7, "fivedice": 16.9,
       "chance": 22.0}


def place_value(sheet, dice, cat, pts, rounds_left):
    v = pts - PAR[cat]
    if cat in UPPER:
        f = UPPER.index(cat) + 1
        upper_now = sum(sheet[c] or 0 for c in UPPER)
        need = 63 - upper_now
        if need > 0:
            v += (pts - 3 * f) * 0.9               # beating par in the upper boxes is the bonus coming closer
            if pts >= need:
                v += 20
    if cat == "chance" and rounds_left > 4:
        v -= 4                                     # keep chance for later
    if cat == "fivedice" and pts == 0 and rounds_left > 2:
        v -= 8
    return v


def best_place(sheet, dice, rounds_left):
    opts = options(sheet, dice)
    bonus = 100 if len(set(dice)) == 1 and sheet["fivedice"] == 50 else 0
    best = max(opts, key=lambda c: place_value(sheet, dice, c, opts[c], rounds_left))
    return best, place_value(sheet, dice, best, opts[best], rounds_left) + bonus


def choose_hold(sheet, dice, rolls_left, rounds_left, samples, rng):
    best_mask, best_v = None, -1e9
    seen = set()
    for mask in itertools.product((True, False), repeat=5):
        key = tuple(sorted(d for d, h in zip(dice, mask) if h))
        if key in seen:
            continue
        seen.add(key)
        k = 5 - len(key)
        if k == 0:
            v = best_place(sheet, dice, rounds_left)[1]
        else:
            tot = 0.0
            for _ in range(samples):
                nd = list(key) + [rng.randint(1, 6) for _ in range(k)]
                tot += best_place(sheet, nd, rounds_left)[1]
            v = tot / samples
        if v > best_v:
            best_v, best_mask = v, key
    held, pool = [], list(best_mask)
    for d in dice:
        if d in pool:
            pool.remove(d)
            held.append(True)
        else:
            held.append(False)
    return held, best_v


def bot(st, seat, level, rng=random):
    if st["result"] or st["turn"] != seat:
        return None
    sheet = st["sheets"][seat]
    dice = st["dice"]
    rounds_left = 14 - st["round"]
    if st["rolls"] == 0:
        return {"type": "roll"}
    if level == "easy":
        opts = options(sheet, dice)
        if st["rolls"] < 3 and rng.random() < 0.8:
            common = max(range(1, 7), key=lambda f: (dice.count(f), f))
            best_now = max(opts.values())
            if best_now < 25 or st["rolls"] == 1:
                return {"type": "roll", "held": [d == common for d in dice]}
        return {"type": "score", "cat": max(opts, key=lambda c: (opts[c], -CATS.index(c)))}
    stop_v = best_place(sheet, dice, rounds_left)
    if st["rolls"] < 3:
        held, v = choose_hold(sheet, dice, 3 - st["rolls"], rounds_left, 60 if level == "hard" else 18, rng)
        if not all(held) and v > stop_v[1] - (0 if level == "hard" else 1):
            return {"type": "roll", "held": held}
    return {"type": "score", "cat": stop_v[0]}

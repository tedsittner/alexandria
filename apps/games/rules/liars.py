"""Liar's Dice: 2 to 4 players, five hidden dice each. Players take turns raising the bid ("at least N dice
showing F among everyone's dice"); ones are wild unless the bid is on ones. Instead of raising you can call
"Liar!": all dice are shown. If the bid was right, the caller loses a die; if not, the bidder does. Lose all
your dice and you're out; last player with dice wins.

A raise is more dice of any face, or the same number of dice on a higher face. Bidding on ones: half the
number (rounded up) beats a normal bid, and to go back from ones you need double plus one.
"""
import math
import random

ID = "liars"
CATEGORY = "dice"
TITLE = "Liar's Dice"
BLURB = "Hidden dice, bold bids, and calling bluffs. Two to four players; the computer can play too."
SEATS = (2, 4)
SEAT_NAMES = ["Player 1", "Player 2", "Player 3", "Player 4"]
LEVELS = ["easy", "medium", "hard"]
START_DICE = 5
_sys = random.SystemRandom()


def roll_all(st):
    st["dice"] = [sorted(_sys.randint(1, 6) for _ in range(n)) for n in st["counts"]]
    st["bids"] = []
    st["phase"] = "bid"
    st["reveal"] = None
    st["ready"] = []
    st["round"] += 1


def new(nseats, rng=random):
    st = {"n": nseats, "counts": [START_DICE] * nseats, "turn": rng.randrange(nseats), "round": 0, "result": None, "draw_offer": None}
    roll_all(st)
    return st


def alive(st):
    return [i for i in range(st["n"]) if st["counts"][i] > 0]


def nxt(st, s):
    for k in range(1, st["n"] + 1):
        t = (s + k) % st["n"]
        if st["counts"][t] > 0:
            return t
    return s


def waiting(st):
    if st["result"]:
        return []
    if st["phase"] == "bid":
        return [st["turn"]]
    return [i for i in alive(st) + ([st["reveal"]["loser"]] if st["reveal"] and st["counts"][st["reveal"]["loser"]] == 0 else []) if i not in st["ready"]]


def turn(st):
    return st["turn"] if st["phase"] == "bid" and not st["result"] else None


def result(st):
    return st["result"]


def beats(new, old):
    if old is None:
        return True
    nq, nf = new
    oq, of = old
    if nf == 1 and of != 1:
        return nq >= math.ceil(oq / 2.0)
    if of == 1 and nf != 1:
        return nq >= oq * 2 + 1
    return nq > oq or (nq == oq and nf > of)


def count_face(st, face):
    return sum(1 for ds in st["dice"] for d in ds if d == face or (d == 1 and face != 1))


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    if kind == "bid":
        if st["phase"] != "bid" or st["turn"] != seat:
            raise ValueError("It isn't your turn.")
        q, f = a.get("qty"), a.get("face")
        total = sum(st["counts"])
        if not isinstance(q, int) or not isinstance(f, int) or not 1 <= f <= 6 or not 1 <= q <= total:
            raise ValueError("Bid a number of dice (1-%d) and a face." % total)
        last = st["bids"][-1]["bid"] if st["bids"] else None
        if not beats([q, f], last):
            raise ValueError("That doesn't raise the last bid.")
        st["bids"].append({"seat": seat, "bid": [q, f]})
        st["turn"] = nxt(st, seat)
        return
    if kind == "call":
        if st["phase"] != "bid" or st["turn"] != seat or not st["bids"]:
            raise ValueError("There's no bid to call.")
        last = st["bids"][-1]
        q, f = last["bid"]
        actual = count_face(st, f)
        loser = seat if actual >= q else last["seat"]
        st["counts"][loser] -= 1
        st["reveal"] = {"caller": seat, "bidder": last["seat"], "bid": [q, f], "actual": actual, "loser": loser,
                        "dice": st["dice"], "out": st["counts"][loser] == 0}
        st["phase"] = "reveal"
        st["turn"] = loser if st["counts"][loser] > 0 else nxt(st, loser)
        if len(alive(st)) == 1:
            w = alive(st)[0]
            st["result"] = {"winner": w, "winners": [w], "why": "Last player with dice"}
        return
    if kind == "ready":
        if st["phase"] != "reveal":
            raise ValueError("Nothing to continue yet.")
        if seat not in st["ready"]:
            st["ready"].append(seat)
        if not waiting(st):
            roll_all(st)
        return
    if kind == "resign":
        if st["n"] != 2:
            raise ValueError("Resigning is only for two-player games.")
        st["result"] = {"winner": 1 - seat, "winners": [1 - seat], "why": "Opponent resigned"}
        return
    raise ValueError("Unknown action.")


def view(st, seat):
    v = {"n": st["n"], "phase": st["phase"], "turn": turn(st), "waiting": waiting(st), "counts": st["counts"], "bids": st["bids"],
         "total": sum(st["counts"]), "reveal": st["reveal"], "round": st["round"], "ready": st["ready"], "result": st["result"],
         "draw_offer": None}
    if seat is not None:
        v["mine"] = st["dice"][seat] if st["phase"] == "bid" else (st["reveal"]["dice"][seat] if st["reveal"] else [])
    return v


# ---------------------------------------------------------------- computer
def p_at_least(k, n, p):
    """Chance that at least k of n unknown dice match, each with probability p."""
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))


def chance(st, seat, bid):
    q, f = bid
    mine = sum(1 for d in st["dice"][seat] if d == f or (d == 1 and f != 1))
    unknown = sum(st["counts"]) - st["counts"][seat]
    return p_at_least(q - mine, unknown, 1 / 6.0 if f == 1 else 1 / 3.0)


def bot(st, seat, level, rng=random):
    if st["result"]:
        return None
    if st["phase"] == "reveal":
        return {"type": "ready"} if seat in waiting(st) else None
    if st["phase"] != "bid" or st["turn"] != seat:
        return None
    last = st["bids"][-1]["bid"] if st["bids"] else None
    total = sum(st["counts"])
    if last:
        p = chance(st, seat, last)
        limit = {"easy": 0.2, "medium": 0.4, "hard": 0.45}[level]
        if level == "easy":
            p += rng.uniform(-0.2, 0.2)
        if p < limit:
            return {"type": "call"}
    options = []
    for f in range(1, 7):
        for q in range(1, total + 1):
            if beats([q, f], last):
                options.append([q, f])
                break                                   # the smallest legal quantity for each face
    if level == "easy":
        pick = rng.choice(options)
    else:
        scored = sorted(options, key=lambda b: -(chance(st, seat, b) + (rng.random() * 0.15 if level == "medium" else 0)))
        pick = scored[0]
        if level == "hard" and chance(st, seat, pick) > 0.8 and rng.random() < 0.3:
            pick = [pick[0] + 1, pick[1]] if pick[0] < total else pick   # press a strong hand
    if last and chance(st, seat, pick) < 0.25 and level != "easy":
        return {"type": "call"}
    return {"type": "bid", "qty": pick[0], "face": pick[1]}

"""Backgammon for two players (no doubling cube). White (seat 0) moves from point 24 down to 1 and bears off
from points 1-6; Black moves the other way. Roll two dice and move a checker for each (doubles: four moves).
You must use both dice if you can (or the larger one if only one can be used). A single checker (blot) that
is hit goes to the bar and must re-enter before anything else moves. Bear off once all 15 are home. Winning
before the other side has borne off any checker is a gammon (2 points); with one of theirs still on the bar or
in your home board, a backgammon (3).

Internals: pts[0..23] (index = point - 1 from White's side), positive = White checkers, negative = Black.
A step is [from, to]: from 24 = the bar, to -1 = borne off.
"""
import random

ID = "backgammon"
CATEGORY = "board"
TITLE = "Backgammon"
BLURB = "The classic race with dice: hit blots, build points, bear off first. Play a friend or the computer."
SEATS = (2, 2)
SEAT_NAMES = ["White", "Black"]
LEVELS = ["easy", "medium", "hard"]
BAR, OFF = 24, -1
_sys = random.SystemRandom()


def start_pts():
    p = [0] * 24
    for i, n in ((23, 2), (12, 5), (7, 3), (5, 5)):
        p[i] = n
        p[23 - i] = -n
    return p


def sign(seat):
    return 1 if seat == 0 else -1


def mine(pts, seat, i):
    return pts[i] * sign(seat) > 0


def target(seat, frm, d):
    if frm == BAR:
        return 24 - d if seat == 0 else d - 1
    return frm - d if seat == 0 else frm + d


def all_home(pos, seat):
    pts, bar = pos[0], pos[1]
    if bar[seat]:
        return False
    rng = range(6, 24) if seat == 0 else range(0, 18)
    return not any(mine(pts, seat, i) for i in rng)


def steps_for_die(pos, seat, d):
    pts, bar, off = pos
    out = []
    s = sign(seat)
    if bar[seat]:
        t = target(seat, BAR, d)
        if pts[t] * s >= -1:
            out.append((BAR, t))
        return out
    home = all_home(pos, seat)
    for i in range(24):
        if not mine(pts, seat, i):
            continue
        t = target(seat, i, d)
        if 0 <= t < 24:
            if pts[t] * s >= -1:
                out.append((i, t))
        elif home:
            # bearing off: exact, or the furthest checker with a bigger die
            dist = i + 1 if seat == 0 else 24 - i
            if dist == d:
                out.append((i, OFF))
            elif d > dist:
                further = range(i + 1, 6) if seat == 0 else range(18, i)
                if not any(mine(pts, seat, j) for j in further):
                    out.append((i, OFF))
    return out


def apply_step(pos, seat, step):
    pts, bar, off = list(pos[0]), list(pos[1]), list(pos[2])
    s = sign(seat)
    f, t = step
    hit = False
    if f == BAR:
        bar[seat] -= 1
    else:
        pts[f] -= s
    if t == OFF:
        off[seat] += 1
    else:
        if pts[t] * s == -1:
            pts[t] = 0
            bar[1 - seat] += 1
            hit = True
        pts[t] += s
    return (pts, bar, off), hit


def sequences(pos, seat, dice):
    """All move sequences that use as many dice as possible: list of [(from, to, die), ...]."""
    res = []

    def go(p, rem, seq):
        moved = False
        tried = set()
        for k, d in enumerate(rem):
            if d in tried:
                continue
            tried.add(d)
            for st in steps_for_die(p, seat, d):
                moved = True
                np, _ = apply_step(p, seat, st)
                go(np, rem[:k] + rem[k + 1:], seq + [(st[0], st[1], d)])
        if not moved:
            res.append(seq)
    go(pos, list(dice), [])
    best = max(len(s) for s in res)
    res = [s for s in res if len(s) == best]
    if best == 1 and len(dice) == 2 and dice[0] != dice[1]:
        big = max(dice)
        if any(s[0][2] == big for s in res):
            res = [s for s in res if s[0][2] == big]
    return res


# ---------------------------------------------------------------- game interface
def roll():
    return [_sys.randint(1, 6), _sys.randint(1, 6)]


def new(nseats, rng=random):
    while True:
        d = roll()
        if d[0] != d[1]:
            break
    st = {"pts": start_pts(), "bar": [0, 0], "off": [0, 0], "turn": 0 if d[0] > d[1] else 1, "dice": d, "left": list(d),
          "phase": "move", "done": [], "snap": None, "last": None, "result": None, "draw_offer": None, "rolls": 1}
    st["snap"] = snapshot(st)
    return st


def pos(st):
    return (st["pts"], st["bar"], st["off"])


def snapshot(st):
    return {"pts": list(st["pts"]), "bar": list(st["bar"]), "off": list(st["off"]), "left": list(st["left"])}


def remaining_seqs(st):
    if st["phase"] != "move":
        return []
    return sequences(pos(st), st["turn"], st["left"]) if st["left"] else [[]]


def turn(st):
    return None if st["result"] else st["turn"]


def result(st):
    return st["result"]


def pips(st, seat):
    s = sign(seat)
    total = 25 * st["bar"][seat]
    for i, n in enumerate(st["pts"]):
        if n * s > 0:
            total += abs(n) * (i + 1 if seat == 0 else 24 - i)
    return total


def view(st, seat):
    seqs = remaining_seqs(st) if st["turn"] == seat and not st["result"] else []
    first = sorted(set((s[0][0], s[0][1]) for s in seqs if s))
    return {"pts": st["pts"], "bar": st["bar"], "off": st["off"], "turn": turn(st), "phase": st["phase"], "dice": st["dice"],
            "left": st["left"], "steps": [list(x) for x in first], "can_end": st["phase"] == "move" and seqs == [[]] or (st["phase"] == "move" and not first),
            "can_undo": bool(st["done"]), "done": st["done"], "last": st["last"], "pips": [pips(st, 0), pips(st, 1)],
            "result": st["result"], "draw_offer": st["draw_offer"]}


def finish_turn(st):
    st["last"] = {"seat": st["turn"], "dice": st["dice"], "steps": st["done"]}
    st["turn"] = 1 - st["turn"]
    st["phase"] = "roll"
    st["done"], st["left"] = [], []


def check_win(st, seat):
    if st["off"][seat] < 15:
        return False
    other = 1 - seat
    pts = 1
    why = "All checkers borne off"
    if st["off"][other] == 0:
        home = range(0, 6) if seat == 0 else range(18, 24)
        if st["bar"][other] or any(mine(st["pts"], other, i) for i in home):
            pts, why = 3, "Backgammon! (3 points)"
        else:
            pts, why = 2, "Gammon! (2 points)"
    st["result"] = {"winner": seat, "why": why, "points": pts}
    return True


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    if kind == "resign":
        st["result"] = {"winner": 1 - seat, "why": "%s resigned" % SEAT_NAMES[seat]}
        return
    if kind == "offer_draw" or kind in ("accept_draw", "decline_draw"):
        raise ValueError("No draws in backgammon.")
    if seat != st["turn"]:
        raise ValueError("It isn't your turn.")
    if kind == "roll":
        if st["phase"] != "roll":
            raise ValueError("You've already rolled.")
        d = roll()
        st["dice"] = d
        st["left"] = d * 2 if d[0] == d[1] else list(d)
        st["phase"] = "move"
        st["rolls"] += 1
        st["snap"] = snapshot(st)
        return
    if kind == "step":
        if st["phase"] != "move":
            raise ValueError("Roll first.")
        f, t = a.get("from"), a.get("to")
        seqs = remaining_seqs(st)
        match = [s for s in seqs if s and s[0][0] == f and s[0][1] == t]
        if not match:
            raise ValueError("That move isn't allowed.")
        d = match[0][0][2]
        p, hit = apply_step(pos(st), seat, (f, t))
        st["pts"], st["bar"], st["off"] = p
        st["left"].remove(d)
        st["done"].append([f, t, d, hit])
        check_win(st, seat)
        return
    if kind == "undo":
        if st["phase"] != "move" or not st["done"]:
            raise ValueError("Nothing to undo.")
        sn = st["snap"]
        st["pts"], st["bar"], st["off"], st["left"] = list(sn["pts"]), list(sn["bar"]), list(sn["off"]), list(sn["left"])
        st["done"] = []
        return
    if kind == "end":
        if st["phase"] != "move":
            raise ValueError("Roll first.")
        seqs = remaining_seqs(st)
        if any(seqs) and any(s for s in seqs):
            raise ValueError("You still have a move to make.")
        finish_turn(st)
        return
    raise ValueError("Unknown action.")


# ---------------------------------------------------------------- computer
def evaluate(p, seat, level):
    pts, bar, off = p
    s = sign(seat)
    me_pips = op_pips = 0
    score = 0.0
    my_pos = [i for i in range(24) if pts[i] * s > 0]
    op_pos = [i for i in range(24) if pts[i] * s < 0]
    for i in range(24):
        n = pts[i] * s
        if n > 0:
            me_pips += n * (i + 1 if seat == 0 else 24 - i)
        elif n < 0:
            op_pips += -n * (24 - i if seat == 0 else i + 1)
    me_pips += 25 * bar[seat]
    op_pips += 25 * bar[1 - seat]
    score += (op_pips - me_pips) * 1.0
    score += off[seat] * 4
    for i in my_pos:
        n = pts[i] * s
        home = i < 6 if seat == 0 else i > 17
        if n == 1:
            # blot: how many opposing checkers could hit it from within 6 (or 12)?
            danger = 0
            for j in op_pos + ([BAR] if bar[1 - seat] else []):
                dist = (j - i if seat == 0 else i - j) if j != BAR else ((24 - i) if seat == 1 else (i + 1))
                if j == BAR:
                    dist = i + 1 if seat == 0 else 24 - i
                if 0 < dist <= 6:
                    danger += 3
                elif 6 < dist <= 12:
                    danger += 1
            if op_pos or bar[1 - seat]:
                score -= danger * (2.5 if level == "hard" else 1.5) * (1.5 if home else 1)
        elif n >= 2:
            score += 3 + (4 if home else 0) + (2 if level == "hard" and (5 <= i <= 7 if seat == 0 else 16 <= i <= 18) else 0)
    if level == "hard":
        run = best = 0
        for i in range(24):
            if pts[i] * s >= 2:
                run += 1
                best = max(best, run)
            else:
                run = 0
        score += best * best * 1.5
        score += bar[1 - seat] * 8
    return score


def bot(st, seat, level, rng=random):
    if st["result"] or st["turn"] != seat:
        return None
    if st["phase"] == "roll":
        return {"type": "roll"}
    seqs = remaining_seqs(st)
    if not seqs or not any(seqs):
        return {"type": "end"}
    if level == "easy":
        plan = rng.choice(seqs)
    else:
        best, plan = None, None
        for s in seqs:
            p = pos(st)
            for f, t, d in s:
                p, _ = apply_step(p, seat, (f, t))
            v = evaluate(p, seat, level) + rng.random() * 0.1
            if best is None or v > best:
                best, plan = v, s
    f, t, d = plan[0]
    return {"type": "step", "from": f, "to": t}

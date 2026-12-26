"""Library Trivia: 1 to 4 players answer the same multiple-choice question at once, each on their own tablet.
Ten questions, 20 seconds each. A right answer scores 100 plus up to 50 for speed. After every question the
answer is shown with a link to read about it in the library's own books. Questions are in trivia_bank.py.
"""
import os
import random
import time

from .trivia_bank import BANK

ID = "trivia"
CATEGORY = "words"
TITLE = "Library Trivia"
BLURB = "Ten multiple-choice questions about Washington, safety, science, books and more. Everyone answers at once."
SEATS = (1, 4)
SEAT_NAMES = ["Player 1", "Player 2", "Player 3", "Player 4"]
LEVELS = ["easy", "medium", "hard"]
QUESTIONS = 10
SECONDS = int(os.environ.get("GAMES_TRIVIA_SECONDS", "20"))
REVEAL = float(os.environ.get("GAMES_TRIVIA_REVEAL", "8"))
TOPICS = [("mixed", "A bit of everything")] + [(c, {
    "Washington": "Our state: places, history, symbols",
    "Safety": "Water, first aid, fire and emergencies",
    "Radio": "Radio, navigation and boating",
    "Science": "Science, weather and the sky",
    "Homestead": "Animals, garden and measures",
    "History": "American history",
    "Books": "Books and stories, Tolkien to Twain",
}.get(c, "")) for c in dict.fromkeys(q[0] for q in BANK)]
_sys = random.SystemRandom()
_recent = []            # bank indexes used lately (in memory only), so back-to-back games don't repeat


def _choose(topic, k, rng):
    idx = [i for i, q in enumerate(BANK) if topic == "mixed" or q[0] == topic]
    fresh = [i for i in idx if i not in _recent]
    if len(fresh) < k:
        fresh = idx
    rng.shuffle(fresh)
    pick = fresh[:k]
    if topic == "mixed":                    # spread the topics: no more than 3 from one
        by, out = {}, []
        for i in fresh:
            c = BANK[i][0]
            if by.get(c, 0) < 3:
                out.append(i)
                by[c] = by.get(c, 0) + 1
            if len(out) == k:
                break
        pick = out if len(out) == k else pick
    _recent.extend(pick)
    del _recent[:-80]
    return pick


def new(nseats, rng=random):
    return {"n": nseats, "phase": "pick", "topic": None, "qs": [], "k": 0, "scores": [0] * nseats,
            "right": [0] * nseats, "picks": [None] * nseats, "secs": [None] * nseats, "deadline": None,
            "asked": None, "last": None, "result": None, "draw_offer": None}


def _ask(st):
    st["phase"] = "q"
    st["picks"] = [None] * st["n"]
    st["secs"] = [None] * st["n"]
    st["asked"] = time.time()
    st["deadline"] = st["asked"] + SECONDS


def _reveal(st):
    q = st["qs"][st["k"]]
    rows = []
    for s in range(st["n"]):
        p = st["picks"][s]
        ok = p is not None and p == q["ans"]
        pts = 0
        if ok:
            pts = 100 + int(round(50 * max(0.0, SECONDS - st["secs"][s]) / SECONDS))
            st["right"][s] += 1
        st["scores"][s] += pts
        rows.append({"pick": p, "ok": ok, "pts": pts, "secs": None if p is None else round(st["secs"][s], 1)})
    st["last"] = rows
    st["phase"] = "reveal"
    st["deadline"] = time.time() + REVEAL
    if st["k"] == len(st["qs"]) - 1:
        n = st["n"]
        best = max(st["scores"])
        w = [i for i in range(n) if st["scores"][i] == best]
        if n == 1:
            st["result"] = {"winner": 0, "winners": [], "solo": True, "totals": st["scores"],
                            "headline": "%d of %d right: %d points" % (st["right"][0], len(st["qs"]), st["scores"][0])}
        else:
            st["result"] = {"winner": w[0] if len(w) == 1 else None, "winners": w if len(w) > 1 else [],
                            "totals": st["scores"], "why": "%d points" % best}
        st["deadline"] = None


def _next(st):
    st["k"] += 1
    st["last"] = None
    _ask(st)


def waiting(st):
    if st["result"]:
        return []
    if st["phase"] == "pick":
        return [0]
    if st["phase"] == "q":
        return [i for i in range(st["n"]) if st["picks"][i] is None]
    return []


def turn(st):
    return None


def result(st):
    return st["result"]


def deadline(st):
    return st["deadline"] if st["phase"] in ("q", "reveal") and not st["result"] else None


def tick(st):
    if st["phase"] == "q":
        _reveal(st)
    elif st["phase"] == "reveal":
        _next(st)


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    if kind == "start":
        if st["phase"] != "pick" or seat != 0:
            raise ValueError("Player 1 picks the topic.")
        topic = a.get("topic") or "mixed"
        if topic not in dict(TOPICS):
            raise ValueError("Unknown topic.")
        st["topic"] = topic
        st["qs"] = []
        for i in _choose(topic, QUESTIONS, _sys):
            cat, text, opts, look = BANK[i]
            order = list(range(4))
            _sys.shuffle(order)
            st["qs"].append({"cat": cat, "q": text, "opts": [opts[j] for j in order], "ans": order.index(0), "look": look})
        st["k"] = 0
        _ask(st)
        return
    if kind == "answer":
        if st["phase"] != "q":
            raise ValueError("Time's up for that question.")
        if st["picks"][seat] is not None:
            raise ValueError("You already answered.")
        p = a.get("pick")
        if p not in (0, 1, 2, 3):
            raise ValueError("Pick one of the four answers.")
        took = time.time() - st["asked"]
        if took > SECONDS + 1:
            raise ValueError("Time's up for that question.")
        # computer players say how long they "thought"; a slower claimed time is the only kind that counts
        st["secs"][seat] = min(float(SECONDS), max(took, float(a.get("secs") or 0)))
        st["picks"][seat] = p
        if all(x is not None for x in st["picks"]):
            _reveal(st)
        return
    if kind == "next":
        if st["phase"] != "reveal":
            raise ValueError("Answer the question first.")
        if st["n"] > 1:
            raise ValueError("The next question comes up by itself.")
        _next(st)
        return
    if kind == "resign":
        raise ValueError("There's no resigning in trivia; just let the clock run.")
    raise ValueError("Unknown action.")


def view(st, seat):
    v = {"n": st["n"], "phase": st["phase"], "topic": st["topic"], "topics": TOPICS, "k": st["k"],
         "total": len(st["qs"]) or QUESTIONS, "seconds": SECONDS, "deadline": deadline(st), "scores": st["scores"],
         "right": st["right"], "answered": [p is not None for p in st["picks"]], "waiting": waiting(st),
         "turn": None, "result": st["result"], "draw_offer": None}
    if st["phase"] in ("q", "reveal") and st["qs"]:
        q = st["qs"][st["k"]]
        v["q"] = {"cat": q["cat"], "q": q["q"], "opts": q["opts"]}
        if st["phase"] == "reveal":
            v["q"]["ans"] = q["ans"]
            v["q"]["look"] = q["look"]
            v["last"] = st["last"]
        if seat is not None:
            v["mine"] = st["picks"][seat]
    return v


def bot(st, seat, level, rng=random):
    if st["result"]:
        return None
    if st["phase"] == "pick" and seat == 0:
        return {"type": "start", "topic": "mixed"}
    if st["phase"] == "q" and st["picks"][seat] is None:
        p, lo, hi = {"easy": (0.45, 5, 15), "medium": (0.65, 4, 12), "hard": (0.85, 2.5, 9)}[level]
        ans = st["qs"][st["k"]]["ans"]
        pick = ans if rng.random() < p else rng.choice([i for i in range(4) if i != ans])
        return {"type": "answer", "pick": pick, "secs": round(rng.uniform(lo, min(hi, SECONDS - 1)), 1)}
    return None

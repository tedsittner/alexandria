"""Five Letters: guess the five-letter word in six tries. Green = right letter, right place; yellow = in the word,
wrong place; grey = not in the word. 1 to 4 players at once on the same word, each on their own tablet; the
others see your colours but not your letters. Three words per game; a word solved in N guesses scores 7 - N.
Guesses must be in the word list; answers come from common words (data/fiveletters-answers.txt).
"""
import os
import random

from . import wordlist

ID = "fiveletters"
CATEGORY = "words"
TITLE = "Five Letters"
BLURB = "Guess the five-letter word in six tries. Play alone or race up to three others on the same word."
SEATS = (1, 4)
SEAT_NAMES = ["Player 1", "Player 2", "Player 3", "Player 4"]
LEVELS = ["easy", "medium", "hard"]
ROUNDS = 3
_sys = random.SystemRandom()
_ans = []
ANSWERS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "fiveletters-answers.txt")


def answers():
    if not _ans:
        with open(ANSWERS, encoding="utf-8") as f:
            _ans.extend(w.strip().upper() for w in f if w.strip() and not w.startswith("#"))
    return _ans


def five():
    return [w for w in wordlist.all_words() if len(w) == 5]


def colors(guess, secret):
    out = ["b"] * 5
    rest = []
    for i in range(5):
        if guess[i] == secret[i]:
            out[i] = "g"
        else:
            rest.append(secret[i])
    for i in range(5):
        if out[i] == "b" and guess[i] in rest:
            out[i] = "y"
            rest.remove(guess[i])
    return "".join(out)


def start_round(st):
    used = set(st["used"])
    pool = [w for w in answers() if w not in used]
    st["secret"] = _sys.choice(pool)
    st["used"].append(st["secret"])
    st["guesses"] = [[] for _ in range(st["n"])]
    st["phase"] = "play"
    st["ready"] = []


def new(nseats, rng=random):
    wordlist.load()
    st = {"n": nseats, "round": 1, "scores": [0] * nseats, "used": [], "result": None, "draw_offer": None, "history": []}
    start_round(st)
    return st


def finished(st, s):
    g = st["guesses"][s]
    return len(g) >= 6 or (g and g[-1][1] == "ggggg")


def waiting(st):
    if st["result"]:
        return []
    if st["phase"] == "play":
        return [s for s in range(st["n"]) if not finished(st, s)]
    return [s for s in range(st["n"]) if s not in st["ready"]]


def turn(st):
    return None


def result(st):
    return st["result"]


def end_round(st):
    pts = []
    for s in range(st["n"]):
        g = st["guesses"][s]
        p = 7 - len(g) if g and g[-1][1] == "ggggg" else 0
        st["scores"][s] += p
        pts.append(p)
    st["history"].append({"word": st["secret"], "points": pts})
    st["phase"] = "between"
    if st["round"] >= ROUNDS:
        best = max(st["scores"])
        w = [i for i in range(st["n"]) if st["scores"][i] == best]
        st["result"] = {"winner": w[0] if len(w) == 1 else None, "winners": w if st["n"] > 1 else [], "solo": st["n"] == 1,
                        "totals": st["scores"], "why": "%d points" % best}


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    if kind == "guess":
        if st["phase"] != "play" or finished(st, seat):
            raise ValueError("You're done with this word.")
        w = str(a.get("word") or "").upper()
        if len(w) != 5 or not w.isalpha():
            raise ValueError("Guesses are five letters.")
        if not wordlist.is_word(w):
            raise ValueError("%s isn't in the word list." % w)
        st["guesses"][seat].append([w, colors(w, st["secret"])])
        if not waiting(st):
            end_round(st)
        return
    if kind == "ready":
        if st["phase"] != "between":
            raise ValueError("The word isn't finished.")
        if seat not in st["ready"]:
            st["ready"].append(seat)
        if not waiting(st):
            st["round"] += 1
            start_round(st)
        return
    if kind == "resign":
        raise ValueError("No resigning here: just keep guessing.")
    raise ValueError("Unknown action.")


def view(st, seat):
    reveal = st["phase"] != "play"
    v = {"n": st["n"], "phase": st["phase"], "round": st["round"], "rounds": ROUNDS, "scores": st["scores"], "ready": st["ready"],
         "waiting": waiting(st), "turn": None, "result": st["result"], "draw_offer": None, "history": st["history"],
         "others": [[c for _, c in g] for g in st["guesses"]], "secret": st["secret"] if reveal else None}
    if seat is not None:
        v["mine"] = st["guesses"][seat]
    if reveal:
        v["all"] = st["guesses"]
    return v


# ---------------------------------------------------------------- computer
def bot(st, seat, level, rng=random):
    if st["result"]:
        return None
    if st["phase"] == "between":
        return {"type": "ready"} if seat not in st["ready"] else None
    if finished(st, seat):
        return None
    g = st["guesses"][seat]
    pool = answers() if level != "easy" else five()
    cands = [w for w in pool if all(colors(x, w) == c for x, c in g)]
    if level == "easy":
        # forgets some clues: only uses the greens
        cands = [w for w in five() if all(all(w[i] == x[i] for i in range(5) if c[i] == "g") for x, c in g)] or five()
        if rng.random() < 0.5 and len(g) >= 3:
            cands = [w for w in answers() if all(colors(x, w) == c for x, c in g)] or cands
    if not cands:
        cands = answers()
    if level == "hard" and len(cands) > 2:
        freq = {}
        for w in cands:
            for ch in set(w):
                freq[ch] = freq.get(ch, 0) + 1
        return {"type": "guess", "word": max(cands, key=lambda w: sum(freq[c] for c in set(w)) + rng.random())}
    return {"type": "guess", "word": rng.choice(cands)}

"""Crosswords: one player. A free-form crossword (words cross like a criss-cross puzzle) with clues taken
from the library's own dictionary, Wiktionary in Kiwix. Sizes: easy 9x9 with everyday words, medium 11x11,
hard 13x13 with less common words.

Puzzles are made on the Pi from data/xwords.txt (common words, most frequent first; tools/xwords_gen.py):
words are placed one at a time where they cross a word already down, never touching side by side, and each
placed word must have a usable Wiktionary definition, which becomes its clue (the word itself is blanked out
of it). Words Wiktionary marks offensive, vulgar or derogatory are skipped.
"""
import os
import random
import re
import threading
import time

from . import define as DEFINE

ID = "crossword"
CATEGORY = "words"
TITLE = "Crossword"
BLURB = "A fresh crossword every time, with clues from the library's dictionary. Easy, medium or hard."
SEATS = (1, 1)
SEAT_NAMES = ["Player"]
LEVELS = []
DIFFS = ["easy", "medium", "hard"]
SIZE = {"easy": 9, "medium": 11, "hard": 13}
TARGET = {"easy": 9, "medium": 13, "hard": 18}
POOLSIZE = {"easy": 4000, "medium": 10000, "hard": 26000}
_sys = random.SystemRandom()
HERE = os.path.dirname(os.path.abspath(__file__))
_words = None
_bad = set()
FORM_OF = re.compile(r"^(alternative|archaic|obsolete|dated|nonstandard|misspelling|plural|simple past|past participle|present participle|"
                     r"third-person|comparative|superlative|abbreviation|initialism|acronym|eye dialect|clipping|synonym) ", re.I)
SKIP = re.compile(r"\b(offensive|vulgar|derogatory|slur|pejorative|obscene|ethnic)\b", re.I)


def words():
    global _words
    if _words is None:
        _words = []
        for line in open(os.path.join(HERE, "..", "data", "xwords.txt"), encoding="utf-8"):
            w = line.split("\t")[0].strip()
            if w:
                _words.append(w)
    return _words


def clue_for(word):
    """A usable clue from Wiktionary, or None."""
    if word in _bad:
        return None
    d = DEFINE.define(word)
    defs = d.get("defs") or []
    if not defs:
        if d.get("error") and "isn't answering" in d.get("error", ""):
            raise RuntimeError(d["error"])
        _bad.add(word)
        return None
    for pos, text in defs:
        if SKIP.search(text):
            _bad.add(word)
            return None
    for pos, text in defs:
        t = re.sub(r"\s+", " ", text).strip()
        if not t or FORM_OF.match(t) or len(t) < 6:
            continue
        stem = word[:-1] if len(word) > 4 and word.endswith("s") else word
        t = re.sub(r"(?i)\b%s\w*" % re.escape(stem), "___", t)
        if t.count("___") > 1 or t.replace("___", "").strip(" .,;:") == "":
            continue
        t = t.rstrip(".")
        if len(t) > 110:
            t = t[:107].rsplit(" ", 1)[0] + "…"
        return t
    _bad.add(word)
    return None


def fits(grid, n, w, r, c, dr, dc):
    """Number of crossings if w fits at (r, c) going (dr, dc), else -1."""
    er, ec = r + dr * (len(w) - 1), c + dc * (len(w) - 1)
    if r < 0 or c < 0 or er >= n or ec >= n:
        return -1
    pr, pc = r - dr, c - dc
    if 0 <= pr < n and 0 <= pc < n and grid.get((pr, pc)):
        return -1
    nr, nc = er + dr, ec + dc
    if 0 <= nr < n and 0 <= nc < n and grid.get((nr, nc)):
        return -1
    cross = 0
    for k, ch in enumerate(w):
        rr, cc = r + dr * k, c + dc * k
        g = grid.get((rr, cc))
        if g:
            if g != ch:
                return -1
            cross += 1
        else:
            for sr, sc in ((rr + dc, cc + dr), (rr - dc, cc - dr)):        # the two side neighbors
                if 0 <= sr < n and 0 <= sc < n and grid.get((sr, sc)):
                    return -1
    return cross if cross < len(w) else -1


def make(diff, budget=25.0):
    n, target = SIZE[diff], TARGET[diff]
    rng = random.Random(_sys.random())
    ws = words()[:POOLSIZE[diff]]
    ws = [w for w in ws if 3 <= len(w) <= n and w not in _bad]
    end = time.time() + budget
    best = None
    while time.time() < end:
        grid, placed, used = {}, [], set()
        first = None
        for w in rng.sample([w for w in ws if n - 3 <= len(w) <= n - 1] or ws, 40):
            cl = clue_for(w)
            if cl:
                first = (w, cl)
                break
        if not first:
            break
        w, cl = first
        r, c = n // 2, (n - len(w)) // 2
        for k, ch in enumerate(w):
            grid[(r, c + k)] = ch
        placed.append({"w": w, "r": r, "c": c, "d": "a", "clue": cl})
        used.add(w)
        tries = 0
        while len(placed) < target and tries < 900 and time.time() < end:
            tries += 1
            w = rng.choice(ws)
            if w in used:
                continue
            opts = []
            for (gr, gc), ch in list(grid.items()):
                for k, x in enumerate(w):
                    if x != ch:
                        continue
                    for dr, dc, d in ((1, 0, "d"), (0, 1, "a")):
                        r0, c0 = gr - dr * k, gc - dc * k
                        x2 = fits(grid, n, w, r0, c0, dr, dc)
                        if x2 > 0:
                            opts.append((x2, r0, c0, d))
            if not opts:
                continue
            top = max(o[0] for o in opts)
            x2, r0, c0, d = rng.choice([o for o in opts if o[0] == top])
            cl = clue_for(w)
            if not cl:
                continue
            dr, dc = (1, 0) if d == "d" else (0, 1)
            for k, ch in enumerate(w):
                grid[(r0 + dr * k, c0 + dc * k)] = ch
            placed.append({"w": w, "r": r0, "c": c0, "d": d, "clue": cl})
            used.add(w)
        if best is None or len(placed) > len(best[1]):
            best = (grid, placed)
        if len(placed) >= target:
            break
    if not best:
        raise RuntimeError("Couldn't make a crossword: the library's dictionary isn't available.")
    return number(n, *best)


def number(n, grid, placed):
    starts = {}
    for p in placed:
        starts.setdefault((p["r"], p["c"]), []).append(p)
    num, k = {}, 0
    for r in range(n):
        for c in range(n):
            if (r, c) in starts:
                k += 1
                num[(r, c)] = k
    entries = []
    for p in placed:
        dr, dc = (1, 0) if p["d"] == "d" else (0, 1)
        entries.append({"n": num[(p["r"], p["c"])], "d": p["d"], "w": p["w"], "clue": p["clue"], "len": len(p["w"]),
                        "cells": [(p["r"] + dr * k) * n + p["c"] + dc * k for k in range(len(p["w"]))]})
    entries.sort(key=lambda e: (e["d"] != "a", e["n"]))
    sol = [""] * (n * n)
    for (r, c), ch in grid.items():
        sol[r * n + c] = ch.upper()
    nums = [0] * (n * n)
    for (r, c), k in num.items():
        nums[r * n + c] = k
    return {"n": n, "sol": sol, "nums": nums, "entries": entries}


POOL = {d: [] for d in DIFFS}
_pool_lock = threading.Lock()
_filling = threading.Event()


def _fill():
    try:
        while True:
            short = [d for d in DIFFS if len(POOL[d]) < 1]
            if not short:
                return
            try:
                item = make(short[0], budget=40.0)
            except Exception:
                return
            with _pool_lock:
                POOL[short[0]].append(item)
    finally:
        _filling.clear()


def _top_up():
    if not _filling.is_set():
        _filling.set()
        threading.Thread(target=_fill, daemon=True).start()


def take(diff):
    with _pool_lock:
        item = POOL[diff].pop() if POOL[diff] else None
    _top_up()
    return item or make(diff, budget=12.0)


def new(nseats, rng=random):
    _top_up()
    return {"phase": "pick", "result": None, "draw_offer": None}


def turn(st):
    return None if st["result"] else 0


def result(st):
    return st["result"]


def _finish(st):
    if all(st["fill"][i] == st["sol"][i] for i in range(len(st["sol"])) if st["sol"][i]):
        st["ended_at"] = time.time()
        secs = int(st["ended_at"] - st["started"])
        st["result"] = {"winner": 0, "winners": [], "solo": True, "totals": [secs], "headline": "Solved!",
                        "why": "%d words in %d:%02d with %d letter%s revealed" % (len(st["entries"]), secs // 60, secs % 60, st["revealed"], "" if st["revealed"] == 1 else "s")}


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    if st["phase"] == "pick":
        if kind != "start" or a.get("diff") not in DIFFS:
            raise ValueError("Pick a size.")
        try:
            p = take(a["diff"])
        except Exception as e:
            raise ValueError(str(e))
        st.update({"phase": "play", "diff": a["diff"], "n": p["n"], "sol": p["sol"], "nums": p["nums"], "entries": p["entries"],
                   "fill": [""] * (p["n"] * p["n"]), "wrong": [], "revealed": 0, "started": time.time()})
        return
    N = st["n"] * st["n"]
    i = a.get("i")
    if kind in ("letter", "clear"):
        if not isinstance(i, int) or not 0 <= i < N or not st["sol"][i]:
            raise ValueError("Pick a square.")
        ch = (a.get("ch") or "").upper()[:1] if kind == "letter" else ""
        if kind == "letter" and not ("A" <= ch <= "Z"):
            raise ValueError("Type a letter.")
        st["fill"][i] = ch
        st["wrong"] = [j for j in st["wrong"] if j != i]
        _finish(st)
        return
    if kind == "check":
        st["wrong"] = [j for j in range(N) if st["fill"][j] and st["fill"][j] != st["sol"][j]]
        return
    if kind in ("reveal_letter", "reveal_word"):
        cells = [i] if kind == "reveal_letter" else next((e["cells"] for e in st["entries"] if e["n"] == a.get("n") and e["d"] == a.get("d")), [])
        if not cells or not all(isinstance(j, int) and 0 <= j < N and st["sol"][j] for j in cells):
            raise ValueError("Pick a square first.")
        for j in cells:
            if st["fill"][j] != st["sol"][j]:
                st["fill"][j] = st["sol"][j]
                st["revealed"] += 1
        st["wrong"] = [j for j in st["wrong"] if j not in cells]
        _finish(st)
        return
    if kind == "give_up":
        st["fill"] = list(st["sol"])
        st["result"] = {"winner": None, "winners": [], "solo": True, "totals": [0], "headline": "Here are the answers", "why": "Gave up"}
        st["ended_at"] = time.time()
        return
    raise ValueError("Unknown action.")


def view(st, seat):
    if st["phase"] == "pick":
        return {"phase": "pick", "diffs": DIFFS, "sizes": SIZE, "result": None, "turn": turn(st), "draw_offer": None}
    over = bool(st["result"])
    return {"phase": "play", "diff": st["diff"], "n": st["n"], "open": [1 if x else 0 for x in st["sol"]], "nums": st["nums"],
            "fill": st["fill"], "wrong": st["wrong"], "revealed": st["revealed"], "started": st["started"], "ended_at": st.get("ended_at"),
            "entries": [{"n": e["n"], "d": e["d"], "clue": e["clue"], "len": e["len"], "cells": e["cells"], "word": e["w"] if over else None} for e in st["entries"]],
            "result": st["result"], "turn": turn(st), "draw_offer": None}


def bot(st, seat, level, rng=random):
    return None

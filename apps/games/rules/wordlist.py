"""The word list shared by the word games: data/words.txt (ENABLE, public domain), loaded once, upper case."""
import bisect
import os

WORDS_FILE = os.environ.get("GAMES_WORDS", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "words.txt"))
_w = {"set": None, "list": None}


def load():
    if _w["set"] is None:
        with open(WORDS_FILE, encoding="utf-8") as f:
            lst = sorted(w.strip().upper() for w in f if 2 <= len(w.strip()) <= 15 and w.strip().isalpha())
        _w["list"], _w["set"] = lst, set(lst)
    return _w["set"]


def is_word(w):
    return w.upper() in load()


def has_prefix(p):
    load()
    lst = _w["list"]
    i = bisect.bisect_left(lst, p)
    return i < len(lst) and lst[i].startswith(p)


def all_words():
    load()
    return _w["list"]

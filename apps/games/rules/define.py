"""Word definitions from the library's own Wiktionary (served by kiwix-serve on the Pi), for the word games.
Finds the Wiktionary book in Kiwix's catalog, looks the word up with Kiwix's suggest API, and pulls the
numbered definitions out of the English section of the page. Everything stays on the Pi."""
import html
import json
import os
import re
import time
import urllib.parse
import urllib.request

KIWIX = os.environ.get("GAMES_KIWIX", "http://127.0.0.1:8080/kiwix")
_book = {"name": None, "t": 0}
_cache = {}


def _get(path, timeout=6):
    with urllib.request.urlopen(KIWIX + path, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def book():
    """Kiwix's URL name for the Wiktionary book (from the file name, e.g. wiktionary_en_all_maxi_2025-01).
    The catalog's <name> is the ZIM's short name (wiktionary_en_all), which the content and suggest URLs reject."""
    if _book["name"] and time.time() - _book["t"] < 3600:
        return _book["name"]
    xml = _get("/catalog/v2/entries?q=wiktionary&count=50")
    names = []
    for entry in re.findall(r"(?is)<entry\b.*?</entry>", xml):
        if "wiktionary" not in entry.lower():
            continue
        for href in re.findall(r'(?is)<link\b[^>]*type="text/html"[^>]*href="([^"]+)"', entry) + \
                re.findall(r'(?is)<link\b[^>]*href="([^"]+)"[^>]*type="text/html"', entry):
            n = urllib.parse.unquote(href.rstrip("/").rsplit("/", 1)[-1])
            if "wiktionary" in n.lower() and n not in names:
                names.append(n)
    names.sort(key=lambda n: (not n.lower().startswith("wiktionary_en"), "nopic" not in n, n))
    _book["name"], _book["t"] = (names[0] if names else None), time.time()
    return _book["name"]


def _text(fragment):
    fragment = re.split(r"(?i)<(?:ul|dl|ol|table)\b", fragment)[0]
    fragment = re.sub(r"(?is)<(style|script|sup)\b.*?</\1>", " ", fragment)
    t = html.unescape(re.sub(r"<[^>]+>", "", fragment))
    return re.sub(r"\s+", " ", t).strip()


def parse(page):
    """[(part of speech, definition)] from the English section of a Wiktionary page."""
    m = re.search(r'(?is)<h2[^>]*>\s*(?:<[^>]+>\s*)*English\b', page) or re.search(r'(?i)id="English"', page)
    if not m:
        return []
    rest = page[m.end():]
    nxt = re.search(r"(?i)<h2\b", rest)
    sec = rest[:nxt.start()] if nxt else rest
    out = []
    pos = ""
    toks = []
    i = 0
    while True:
        m2 = re.compile(r"(?is)<h[3-5][^>]*>(.*?)</h[3-5]>|<ol\b[^>]*>").search(sec, i)
        if not m2:
            break
        if m2.group(1) is not None:
            toks.append(("h", m2.group(1)))
            i = m2.end()
            continue
        depth, j = 1, m2.end()
        for t in re.finditer(r"(?is)<(/?)ol\b[^>]*>", sec[j:]):
            depth += -1 if t.group(1) else 1
            if depth == 0:
                toks.append(("ol", sec[j:j + t.start()]))
                i = j + t.end()
                break
        else:
            toks.append(("ol", sec[j:]))
            break
    for kind, val in toks:
        if kind == "h":
            h = _text(val)
            if h and h.lower() not in ("etymology", "pronunciation", "references", "anagrams", "see also", "derived terms",
                                       "translations", "synonyms", "antonyms", "related terms", "usage notes", "further reading"):
                pos = re.sub(r"\s*\d+$", "", h)
        else:
            body = val
            # top-level list items only
            depth, start, items = 0, None, []
            for t in re.finditer(r"(?is)<(/?)(ol|ul|dl|li)\b[^>]*>", body):
                close, tag = t.group(1), t.group(2).lower()
                if tag in ("ol", "ul", "dl"):
                    depth += -1 if close else 1
                elif depth == 0:
                    if not close:
                        start = t.end()
                    elif start is not None:
                        items.append(body[start:t.start()])
                        start = None
            if start is not None:
                items.append(body[start:])
            for it in items:
                d = _text(it)
                if d and len(d) > 2:
                    out.append([pos, d])
        if len(out) >= 8:
            break
    return out[:8]


def define(word):
    w = re.sub(r"[^A-Za-z'-]", "", word or "")[:30]
    if not w:
        return {"word": word, "defs": [], "error": "No word given."}
    key = w.lower()
    if key in _cache:
        return _cache[key]
    res = {"word": w.upper(), "defs": [], "link": None}
    try:
        b = book()
    except Exception as e:
        res["error"] = "The library's dictionary isn't answering (%s)." % e.__class__.__name__
        return res
    if not b:
        res["error"] = "The library doesn't have a Wiktionary book."
        return res
    res["link"] = "/kiwix/search?books.name=%s&pattern=%s" % (urllib.parse.quote(b), urllib.parse.quote(key))
    paths = []
    try:
        sug = json.loads(_get("/suggest?books.name=%s&term=%s&count=10" % (urllib.parse.quote(b), urllib.parse.quote(key))))
        for s in sug:
            p = s.get("path")
            label = re.sub(r"<[^>]+>", "", s.get("label") or "").strip().lower()
            if p and s.get("kind") != "pattern" and label == key:
                paths.append(p)
    except Exception:
        pass
    paths += [key, "A/" + key]
    seen = set()
    for p in paths:
        if p in seen:
            continue
        seen.add(p)
        page = None
        for fmt in ("/content/%s/%s", "/%s/%s"):  # newer and older kiwix-serve URL layouts
            try:
                page = _get(fmt % (urllib.parse.quote(b), urllib.parse.quote(p, safe="/")))
                break
            except Exception:
                pass
        if not page:
            continue
        defs = parse(page)
        if defs:
            res["defs"] = defs
            res["link"] = "/kiwix/viewer#%s/%s" % (b, p)
            break
    if not res["defs"]:
        res["error"] = "No English definition found in the library's Wiktionary."
    _cache[key] = res
    if len(_cache) > 500:
        _cache.clear()
    return res

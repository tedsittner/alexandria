#!/usr/bin/env python3
"""Resolve or search Kiwix book names against the live catalog.

Kiwix publishes one NAME per title with several FLAVOURS behind it:
wikipedia_en_all exists at roughly 14 GB (mini), 53 GB (nopic) and 127 GB
(maxi). A bare name is therefore ambiguous, so write it as name:flavour.
ZIM filenames also carry a build date, so this resolves at run time rather
than trusting a hardcoded URL.

  kiwix-resolve.py <name>[:<flavour>]       resolve -> name TAB bytes TAB url
                                            flavour may be a real flavour
                                            (nopic, maxi) or largest/smallest
  kiwix-resolve.py --search <term> [lang]   list entries (default lang eng;
                                            pass 'all' for every language)

Exit: 0 found, 3 no match or ambiguous, 4 catalog unreachable
"""

import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

CATALOG = "https://library.kiwix.org/catalog/v2/entries"
TIMEOUT = 90
UA = "alexandria-acquire/1.2"


def localname(tag):
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def fetch(**params):
    url = CATALOG + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return ET.fromstring(r.read())


def entries(root):
    for el in root.iter():
        if localname(el.tag) == "entry":
            yield el


def field(entry, want):
    for child in entry:
        if localname(child.tag) == want:
            return (child.text or "").strip()
    return ""


def flavour(entry):
    """Kiwix leaves the smallest build's flavour empty; call it 'mini' so
    every variant has a name you can actually write down."""
    return field(entry, "flavour") or "mini"


def acquisition(entry):
    """Return (url, bytes). Prefer a .meta4 — aria2c reads the mirrors and
    the published checksum straight out of it."""
    direct = None
    for child in entry:
        if localname(child.tag) != "link":
            continue
        href = child.get("href") or ""
        ctype = child.get("type") or ""
        if not href:
            continue
        if "zim" not in ctype and not href.endswith((".zim", ".meta4")):
            continue
        size = child.get("length") or "0"
        if href.endswith(".meta4"):
            return href, size
        direct = (href, size)
    return direct if direct else (None, "0")


def cache_path(lang):
    return os.path.join(tempfile.gettempdir(), f"alexandria-kiwix-{lang}.xml")


def full_catalog(lang="eng", max_age=6 * 3600):
    """The whole catalogue for a language, cached on disk.

    The server's `q` searches titles and descriptions, not file names, so a
    term that only appears in the name finds nothing: every Stack Exchange
    ZIM is called something like 'ham.stackexchange.com_en_all' but titled
    'Amateur Radio Q&A', and a search for 'stackexchange' misses all of
    them. Matching locally against the full list is the only reliable way.
    """
    path = cache_path(lang)
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < max_age:
        try:
            return ET.parse(path).getroot()
        except ET.ParseError:
            pass
    params = {"count": "-1"}
    if lang != "all":
        params["lang"] = lang
    url = CATALOG + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=TIMEOUT * 3) as r:
        raw = r.read()
    try:
        with open(path, "wb") as fh:
            fh.write(raw)
    except OSError:
        pass
    return ET.fromstring(raw)


def candidates(term, **extra):
    """`name` is an exact server-side filter, so a near-miss returns nothing.
    Fall back to free-text search, then to scanning the whole catalogue."""
    try:
        found = list(entries(fetch(name=term, count="-1", **extra)))
        if found:
            return found
        found = list(entries(fetch(q=term.replace("_", " "), count="-1", **extra)))
        if found:
            return found
        lang = extra.get("lang", "eng")
        needle = term.lower()
        return [e for e in entries(full_catalog(lang))
                if needle in field(e, "name").lower()
                or needle in field(e, "title").lower()]
    except (urllib.error.URLError, OSError, ET.ParseError) as exc:
        raise ConnectionError(exc)


def do_search(term, lang="eng"):
    """Always scan the whole catalogue.

    Searching the server first and stopping when it returns something is
    what `candidates` does for resolving one exact name, and it is wrong
    here: a title search for 'stackexchange' finds the two sites with the
    word in their title and silently hides the forty whose identity is in
    the file name. A short, confident, incomplete answer is worse than none.
    """
    try:
        root = full_catalog(lang)
    except (urllib.error.URLError, OSError, ET.ParseError) as exc:
        print(f"catalog unreachable: {exc}", file=sys.stderr)
        return 4

    needle = term.lower()
    found = [e for e in entries(root)
             if needle in field(e, "name").lower()
             or needle in field(e, "title").lower()]

    if not found:
        print(f"nothing matching '{term}' in lang={lang}", file=sys.stderr)
        print(f"Scanned the full catalogue, so this is definitive for that "
              f"language.", file=sys.stderr)
        if lang != "all":
            print(f"Try: make search Q={term} L=all", file=sys.stderr)
        return 3

    rows = set()
    for entry in found:
        nm = field(entry, "name")
        if not nm:
            continue
        _, size = acquisition(entry)
        rows.add((nm, flavour(entry), int(size or 0), field(entry, "title")))

    for nm, fl, size, title in sorted(rows):
        label = f"{nm}:{fl}"
        print(f"{label:<50} {size/1e9:>8.2f} GB   {title[:38]}")
    print(f"\n{len(rows)} entries, lang={lang}. "
          f"Use the full name:flavour in sources.psv.", file=sys.stderr)
    return 0


def do_resolve(spec):
    want, _, want_fl = spec.partition(":")

    try:
        found = candidates(want)
    except ConnectionError as exc:
        print(f"catalog unreachable: {exc}", file=sys.stderr)
        return 4

    matches = [e for e in found if field(e, "name") == want]
    if not matches:
        near = sorted({field(e, "name") for e in found if field(e, "name")})
        print(f"no exact entry named '{want}'.", file=sys.stderr)
        for n in near[:12]:
            print(f"    {n}", file=sys.stderr)
        return 3

    if want_fl in ("largest", "smallest"):
        # An explicit size intent, for titles whose flavours differ trivially
        # and where naming the flavour string adds nothing. Still deliberate:
        # the choice is written in sources.psv, not guessed at run time.
        matches.sort(key=lambda e: int(acquisition(e)[1] or 0),
                     reverse=(want_fl == "largest"))
        matches = matches[:1]
    elif want_fl:
        matches = [e for e in matches if flavour(e) == want_fl]
        if not matches:
            print(f"'{want}' has no flavour '{want_fl}'", file=sys.stderr)
            return 3
    elif len(matches) > 1:
        # Never guess here: the difference between flavours can be 100 GB.
        print(f"'{want}' is ambiguous — pick a flavour:", file=sys.stderr)
        for e in sorted(matches, key=lambda e: int(acquisition(e)[1] or 0)):
            _, size = acquisition(e)
            print(f"    {want}:{flavour(e):<10} {int(size or 0)/1e9:>8.2f} GB",
                  file=sys.stderr)
        return 3

    entry = matches[0]
    url, size = acquisition(entry)
    if not url:
        print(f"'{want}' has no downloadable link", file=sys.stderr)
        return 3

    # A fourth field carries the catalog's own metadata, so the catalog stage
    # never has to re-query the network or parse a ZIM to learn a title.
    meta = json.dumps({
        "zim_name": want,
        "flavour": flavour(entry),
        "title": field(entry, "title"),
        "description": field(entry, "summary") or field(entry, "content"),
        "publisher": field(entry, "publisher"),
        "lang": field(entry, "language"),
        "article_count": int(field(entry, "articleCount") or 0) or None,
        "media_count": int(field(entry, "mediaCount") or 0) or None,
    }, separators=(",", ":"))

    print(f"{want}_{flavour(entry)}\t{size}\t{url}\t{meta}")
    return 0


def do_list(lang="eng"):
    """Every book in the catalogue, largest first. The authority on what
    exists, when guessing a search term keeps coming up empty."""
    try:
        root = full_catalog(lang)
    except (urllib.error.URLError, OSError, ET.ParseError) as exc:
        print(f"catalog unreachable: {exc}", file=sys.stderr)
        return 4

    rows = set()
    for e in entries(root):
        nm = field(e, "name")
        if not nm:
            continue
        _, size = acquisition(e)
        rows.add((nm, flavour(e), int(size or 0), field(e, "title")))

    for nm, fl, size, title in sorted(rows, key=lambda r: -r[2]):
        label = f"{nm}:{fl}"
        print(f"{label:<50} {size/1e9:>8.2f} GB   {title[:38]}")
    print(f"\n{len(rows)} entries, lang={lang}. Pipe through grep to narrow.",
          file=sys.stderr)
    return 0


def main():
    args = sys.argv[1:]
    if args and args[0] in ("--list", "-l") and len(args) in (1, 2):
        return do_list(args[1] if len(args) == 2 else "eng")
    if args and args[0] in ("--search", "-s") and len(args) in (2, 3):
        return do_search(args[1], args[2] if len(args) == 3 else "eng")
    if len(args) == 1 and not args[0].startswith("-"):
        return do_resolve(args[0])
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())

"""Check a ZIM's front page: which links, images and scripts resolve inside the book. Reads only.
usage: python3 zimlinks.py BOOK.zim [BOOK2.zim ...]"""
import posixpath, re, sys, urllib.parse, collections
from libzim.reader import Archive


BRIEF = "--brief" in sys.argv


def check(path):
    z = Archive(path)

    def item_of(e):
        while e.is_redirect:
            e = e.get_redirect_entry()
        return e, e.get_item()

    def resolve(base, href):
        if href.startswith(("#", "mailto:", "javascript:", "data:")):
            return "other", href
        if re.match(r"^[a-z]+://|^//", href):
            return "external", href
        p = urllib.parse.unquote(href.split("#")[0].split("?")[0])
        if not p:
            return "other", href
        full = posixpath.normpath(posixpath.join(posixpath.dirname(base), p)).lstrip("/")
        return ("ok" if z.has_entry_by_path(full) else "missing"), full

    def refs(html):
        return ([("link", h) for h in re.findall(r'<a\b[^>]*\shref="([^"]+)"', html)] +
                [("img", h) for h in re.findall(r'<img\b[^>]*\ssrc="([^"]+)"', html)] +
                [("script", h) for h in re.findall(r'<script\b[^>]*\ssrc="([^"]+)"', html)] +
                [("css", h) for h in re.findall(r'<link\b[^>]*\shref="([^"]+)"', html)])

    e, it = item_of(z.main_entry)
    html = bytes(it.content).decode("utf-8", "replace")
    if BRIEF:
        c = collections.Counter(resolve(e.path, h)[0] for kind, h in refs(html) if kind == "link")
        bad = collections.Counter(resolve(e.path, h)[0] for kind, h in refs(html) if kind in ("img", "script", "css"))
        flag = "CHECK" if (c["ok"] < 5 or c["missing"] + c["external"] > c["ok"] or bad["missing"]) else "ok"
        print("%-5s %-52.52s %7d articles | front page links: %3d work, %3d missing, %3d internet | assets missing: %d"
              % (flag, path.rsplit("/", 1)[-1], z.article_count, c["ok"], c["missing"], c["external"], bad["missing"]),
              flush=True)
        return
    print("\n######## %s" % path.rsplit("/", 1)[-1])
    print("entries %d, articles %d, main page %s" % (z.entry_count, z.article_count, z.main_entry.path))
    print("main page -> %s (%s, %d bytes)" % (e.path, it.mimetype, len(html)))
    c = collections.Counter()
    shown = collections.Counter()
    for kind, h in refs(html):
        k, v = resolve(e.path, h)
        c[(kind, k)] += 1
        if k != "ok" or kind == "script":
            if shown[(kind, k)] < 6:
                print("   %-6s %-8s %s" % (kind, k, v))
                shown[(kind, k)] += 1
    print(" main page refs:", ", ".join("%s %s: %d" % (a, b, n) for (a, b), n in sorted(c.items())))
    for kind, h in refs(html):
        if kind != "script":
            continue
        k, v = resolve(e.path, h)
        if k == "ok":
            js = bytes(z.get_entry_by_path(v).get_item().content).decode("utf-8", "replace")
            for m in sorted(set(re.findall(r'["\']([\w./-]+\.(?:json|js|db|txt))["\']', js)))[:12]:
                kk, vv = resolve(v, m)
                print("   %s asks for %s -> %s" % (v.rsplit("/", 1)[-1], m, kk))
    c2 = collections.Counter()
    ex = collections.defaultdict(list)
    n = 0
    for _ in range(300):
        try:
            e2, it2 = item_of(z.get_random_entry())
        except Exception:
            continue
        if "html" not in it2.mimetype:
            continue
        n += 1
        for kind, h in refs(bytes(it2.content).decode("utf-8", "replace")):
            if kind != "link":
                continue
            k, v = resolve(e2.path, h)
            c2[k] += 1
            if k in ("missing", "external") and len(ex[k]) < 4:
                ex[k].append("%s -> %s" % (e2.path, v))
    print(" %d random pages, links: %s" % (n, dict(c2)))
    for k in ("missing", "external"):
        for v in ex[k]:
            print("   %-8s %s" % (k, v))
    print(" first part of the main page:")
    print("   " + re.sub(r"\s+", " ", html[:900]))


for p in [a for a in sys.argv[1:] if a != "--brief"]:
    try:
        check(p)
    except Exception as ex:
        print("\n######## %s\n  could not read: %s" % (p, ex))

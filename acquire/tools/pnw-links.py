#!/usr/bin/env python3
"""Make the saved pnwhandbooks.org mirror work offline on the library.

1. Cloudflare decoys: the folder cdn-cgi/ holds pages Cloudflare serves to crawlers (made-up text on unrelated topics,
   hidden links on every real page). The folder is moved out of the library to
   /mnt/workbench/work/pnw/cdn-cgi-decoys, and the hidden links to it are taken out of the pages.
2. Links: every link, image, stylesheet and script that points at pnwhandbooks.org (written as https://pnwhandbooks.org/...,
   //pnwhandbooks.org/... or /...) is pointed at the saved copy, as a relative link, so it works under any folder on
   the Pi. Links to pages that were not saved (robots.txt keeps the crawler out of search, login and the like) are
   written as full https://pnwhandbooks.org/ links: they work again when the internet is back. Links to other sites
   are left alone.
3. Off-site scripts and fonts that a page loads before it can show (Google Tag Manager, jQuery and fonts from Google,
   Font Awesome, html5shiv) are taken out: with no internet they only make the page wait. The site's own saved jQuery
   is used instead.
4. MANIFEST.sha256 gets a line for every file of the mirror (changed files get their new checksum, the decoys' lines
   are dropped).

Every page or stylesheet that is changed is first copied, as it was, to /mnt/workbench/work/pnw/originals/<same path>
(only the first time, so a re-run keeps the true originals). Nothing is deleted. Running it again changes nothing more.

    python3 pnw-links.py          PREVIEW: counts what it would do, changes nothing
    python3 pnw-links.py --go     does it
"""
import hashlib, html, os, re, shutil, sys, time
from urllib.parse import quote, unquote_to_bytes, urljoin, urlsplit


def _site_settings():
    """catalog/sitecfg.py from this repo (site.local.env), or None outside the repo."""
    d = os.path.dirname(os.path.abspath(__file__))
    while not os.path.isfile(os.path.join(d, "catalog", "sitecfg.py")):
        if os.path.dirname(d) == d:
            return None
        d = os.path.dirname(d)
    sys.path.insert(0, os.path.join(d, "catalog"))
    import sitecfg
    return sitecfg


_S = _site_settings()
_ALX_WORKBENCH = _S.WORKBENCH if _S else os.environ.get("ALX_WORKBENCH", "/mnt/workbench")
_ALX_STAGING = _S.STAGING if _S else os.environ.get("ALX_STAGING", _ALX_WORKBENCH + "/staging")
_ALX_DELIVERY = _S.DELIVERY if _S else os.environ.get("ALX_DELIVERY", os.path.expanduser("~"))
_ALX_WIN_HOME = _S.WIN_HOME if _S else os.environ.get("ALX_WIN_HOME", os.path.expanduser("~"))

HOST = "pnwhandbooks.org"
STAGING = os.environ.get("ALX_STAGING", _ALX_STAGING)
MIRROR_REL = "reference/pnwhandbooks/" + HOST
ROOT = os.path.join(STAGING, MIRROR_REL)
WORK = os.environ.get("ALX_PNWWORK", _ALX_WORKBENCH + "/work/pnw")
ORIG = os.path.join(WORK, "originals")
DECOYS = os.path.join(WORK, "cdn-cgi-decoys")
MANIFEST = os.path.join(STAGING, "MANIFEST.sha256")

# ---- wget's file naming (--restrict-file-names=windows, -x, -E), as in pnw-resume.py
UNSAFE = set(b'\\|/:?"*<>') | set(range(0, 32)) | set(range(128, 160))


def esc(b):
    return b"".join(b"%%%02X" % c if c in UNSAFE else bytes([c]) for c in b)


def local_name(path, query):
    if path.endswith("/"):
        path += "index.html"
    segs = [esc(unquote_to_bytes(s)) for s in path.lstrip("/").split("/")]
    if query:
        segs[-1] += b"@" + esc(unquote_to_bytes(query))
    return b"/".join(segs)


def page_url(rel):
    return "https://%s/%s" % (HOST, rel.replace("@", "?", 1))


NOSCHEME = ("#", "mailto:", "javascript:", "tel:", "data:", "about:")
ATTR = re.compile(r'(\b(?:href|src|action)\s*=\s*)("([^"]*)"|\'([^\']*)\'|([^\s>"\']+))', re.I)
SRCSET = re.compile(r'(\bsrcset\s*=\s*)(["\'])([^"\']+)\2', re.I)
CSSURL = re.compile(r'url\(\s*(["\']?)([^"\')]+)\1\s*\)', re.I)
CSSIMPORT = re.compile(r'(@import\s+)(["\'])([^"\']+)\2', re.I)
OFFSITE = r'(?:https?:)?//(?:www\.googletagmanager\.com|ajax\.googleapis\.com|html5shiv\.googlecode\.com|fonts\.googleapis\.com|maxcdn\.bootstrapcdn\.com)/'
STRIP_SCRIPT = re.compile(r'<script\b[^>]*\bsrc\s*=\s*["\']' + OFFSITE + r'[^>]*>\s*</script>', re.I)
STRIP_LINK = re.compile(r'<link\b[^>]*\bhref\s*=\s*["\']' + OFFSITE + r'[^>]*>', re.I)
DECOY_A = re.compile(r'<a\b[^>]*\bhref\s*=\s*["\'][^"\']*/cdn-cgi/content[^"\']*["\'][^>]*>.*?</a>', re.I | re.S)


class Mirror:
    def __init__(self):
        self.lc = {}                                  # lowercase rel bytes -> actual rel bytes
        self.files = []
        rootb = os.fsencode(ROOT)
        for d, dirs, files in os.walk(rootb):
            if os.path.relpath(d, rootb) == b".":
                dirs[:] = [x for x in dirs if x != b"cdn-cgi"]
            for f in files:
                rel = os.path.relpath(os.path.join(d, f), rootb)
                self.files.append(rel)
                self.lc.setdefault(rel.lower(), rel)

    def find(self, rel):
        for c in (rel, rel + b".html", rel + b".css"):
            hit = self.lc.get(c.lower())
            if hit:
                return hit
        return None


def is_page(rel):
    return re.search(r"\.html?$", rel, re.I) is not None


def is_css(rel):
    return re.search(r"\.css(@[^/]*)?(\.css)?$", rel, re.I) is not None


class Fixer:
    def __init__(self, mirror):
        self.m = mirror
        self.n = dict(local=0, online=0)

    def target(self, raw, base, here_dir, in_html=True):
        """New text for one link value, or None to leave it."""
        u = html.unescape(raw).strip()
        if not u or u.lower().startswith(NOSCHEME):
            return None
        frag = ""
        if "#" in u:
            u, frag = u.split("#", 1)
            frag = "#" + frag
            if not u:
                return None
        full = urljoin(base, u)
        try:
            sp = urlsplit(full)
        except ValueError:
            return None
        if sp.scheme not in ("http", "https") or (sp.hostname or "").lower() != HOST:
            return None
        path = quote(sp.path or "/", safe="/%:@!$&'()*+,;=-._~")
        query = quote(sp.query, safe="/%:@!$&'()*+,;=-._~?")
        hit = None if path.startswith("/cdn-cgi/") else self.m.find(local_name(path, query))
        if hit is None:
            new = "https://%s%s%s%s" % (HOST, path, "?" + query if query else "", frag)
            kind = "online"
        else:
            relp = os.path.relpath(os.fsdecode(hit), here_dir or ".")
            new = "/".join(quote(s, safe="!$&'()*+,;=:@-._~") for s in relp.split(os.sep)) + frag
            kind = "local"
        if new == raw:
            return None
        self.n[kind] += 1
        return html.escape(new, quote=True) if in_html and ("&" in new or '"' in new or "'" in new) else new

    def fix(self, text, rel):
        base = page_url(rel)
        here = os.path.dirname(rel)
        css = is_css(rel)
        if not css:
            text = DECOY_A.sub("", text)
            text = STRIP_SCRIPT.sub("", text)
            text = STRIP_LINK.sub("", text)

            def attr(m):
                raw = m.group(3) if m.group(3) is not None else m.group(4) if m.group(4) is not None else m.group(5)
                new = self.target(raw, base, here)
                if new is None:
                    return m.group(0)
                q = '"' if m.group(3) is not None or m.group(5) is not None else "'"
                return m.group(1) + q + new + q
            text = ATTR.sub(attr, text)

            def srcset(m):
                parts = []
                for c in m.group(3).split(","):
                    bits = c.strip().split(None, 1)
                    if not bits:
                        continue
                    new = self.target(bits[0], base, here)
                    parts.append(" ".join([new or bits[0]] + bits[1:]))
                return m.group(1) + m.group(2) + ", ".join(parts) + m.group(2)
            text = SRCSET.sub(srcset, text)

        def cssurl(m):
            new = self.target(m.group(2), base, here, in_html=not css)
            return m.group(0) if new is None else "url(%s%s%s)" % (m.group(1), new, m.group(1))
        text = CSSURL.sub(cssurl, text)

        def cssimp(m):
            new = self.target(m.group(3), base, here, in_html=not css)
            return m.group(0) if new is None else m.group(1) + m.group(2) + new + m.group(2)
        return CSSIMPORT.sub(cssimp, text)


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    go = "--go" in sys.argv
    if not os.path.isfile(os.path.join(os.path.dirname(STAGING), ".alexandria-workbench")) and "ALX_STAGING" not in os.environ:
        sys.exit("STOP: the workbench drive is not mounted")
    if not os.path.isdir(ROOT):
        sys.exit("STOP: %s is missing" % ROOT)
    running = [p for p in os.listdir("/proc") if p.isdigit() and _is_crawl(p)]
    if running and go:
        sys.exit("STOP: the crawl (pnw-resume.py or its wget) is still running; let it finish first")

    t0 = time.time()
    decoy_dir = os.path.join(ROOT, "cdn-cgi")
    n_decoys = sum(len(f) for _, _, f in os.walk(decoy_dir)) if os.path.isdir(decoy_dir) else 0
    m = Mirror()
    fx = Fixer(m)
    changed, pages = [], 0
    for relb in m.files:
        rel = os.fsdecode(relb)
        if not (is_page(rel) or is_css(rel)):
            continue
        pages += 1
        full = os.path.join(ROOT, rel)
        raw = open(full, "rb").read()
        text = raw.decode("utf-8", "surrogateescape")
        new = fx.fix(text, rel)
        if new != text:
            changed.append(rel)
            if go:
                keep = os.path.join(ORIG, rel)
                if not os.path.exists(keep):
                    os.makedirs(os.path.dirname(keep), exist_ok=True)
                    shutil.copy2(full, keep)
                tmp = full + ".pnwfix"
                with open(tmp, "wb") as f:
                    f.write(new.encode("utf-8", "surrogateescape"))
                shutil.copymode(full, tmp)
                os.replace(tmp, full)
        if pages % 2000 == 0:
            print("  %d pages read, %d to change" % (pages, len(changed)), flush=True)

    print("== %s" % ("DONE" if go else "PREVIEW (nothing changed; run with --go to do it)"))
    print("  %d files in the mirror, %d pages and stylesheets read, %d %s" % (len(m.files), pages, len(changed),
          "changed" if go else "would change"))
    print("  links pointed at the saved copy: %d; links to pages not saved, written as full https:// links: %d"
          % (fx.n["local"], fx.n["online"]))
    print("  Cloudflare decoy pages in cdn-cgi/: %d %s" % (n_decoys, ("moved to " + DECOYS) if go else "(would be moved out)"))
    for rel in changed[:3]:
        print("    e.g. %s" % rel)
    if not go:
        return

    if n_decoys:
        os.makedirs(WORK, exist_ok=True)
        dest = DECOYS
        k = 1
        while os.path.exists(dest):
            k += 1
            dest = "%s.%d" % (DECOYS, k)
        shutil.move(decoy_dir, dest)

    # manifest: every mirror file listed with its current checksum; decoys dropped
    print("== checksums for the manifest (%d files)..." % len(m.files), flush=True)
    prefix = MIRROR_REL + "/"
    lines = open(MANIFEST, encoding="utf-8", errors="surrogateescape").read().splitlines() if os.path.exists(MANIFEST) else []
    kept = [ln for ln in lines if not (len(ln) > 66 and ln[66:].startswith(prefix))]
    old = {ln[66:]: ln[:64] for ln in lines if len(ln) > 66 and ln[66:].startswith(prefix)}
    changed_set = set(changed)
    add = []
    for relb in m.files:
        rel = os.fsdecode(relb)
        key = prefix + rel
        d = old.get(key) if rel not in changed_set and key in old else sha256(os.path.join(ROOT, rel))
        add.append("%s  %s" % (d, key))
    with open(MANIFEST + ".part", "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write("\n".join(kept + add) + "\n")
    os.replace(MANIFEST + ".part", MANIFEST)
    print("== manifest: %d lines for the mirror (%d were listed before), %.0f min" % (len(add), len(old), (time.time() - t0) / 60))


def _is_crawl(pid):
    try:
        argv = open("/proc/%s/cmdline" % pid, "rb").read().split(b"\0")
    except OSError:
        return False
    return any(b"pnw-resume" in a for a in argv) or (os.path.basename(argv[0]) == b"wget" and any(HOST.encode() in a for a in argv[1:]))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Resume the pnwhandbooks.org mirror without re-fetching what is already saved.

Reads every saved page and stylesheet, works out which same-site links have no
local copy yet (using wget's own file-naming rules), and hands only those to
wget, in batches, until nothing is left. Honours the site's robots.txt and its
10-second crawl delay.

  python3 ~/pnw-resume.py pnwhandbooks.org --dry-run   # report only, fetch nothing
  nohup python3 ~/pnw-resume.py pnwhandbooks.org >/dev/null 2>&1 &

Progress:  tail ~/pnw-resume/progress.log     wget output: staging/pnwhandbooks.out
"""
import html, os, re, subprocess, sys, time
from collections import Counter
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

args = [a for a in sys.argv[1:] if not a.startswith('-')]
HOST = (args[0] if args else 'pnwhandbooks.org').lower()
DRY = '--dry-run' in sys.argv
S = os.environ.get('ALEX_STAGING', _ALX_STAGING)
P = f'{S}/reference/pnwhandbooks'
ROOT = f'{P}/{HOST}'
LOG = f'{S}/pnwhandbooks.out'
STATE = os.path.expanduser('~/pnw-resume')
FAILED = f'{STATE}/failed.txt'
PROGRESS = f'{STATE}/progress.log'
BATCH = 500
SEEDS = ['/insect', '/plantdisease', '/weed']
WGET = ['wget', '-nc', '-x', '-E', '--restrict-file-names=windows', '--wait=10',
        '--timeout=60', '--tries=5', '-nv', '-a', LOG, '-P', P]

os.makedirs(STATE, exist_ok=True)


def say(msg):
    line = time.strftime('%Y-%m-%d %H:%M:%S ') + msg
    print(line, flush=True)
    if not DRY:
        with open(PROGRESS, 'a') as f:
            f.write(line + '\n')


# ---------- robots.txt (User-agent: *; Allow/Disallow with * and $; longest match wins)
def load_robots():
    rules, mine, ua_block = [], False, False
    try:
        lines = open(f'{ROOT}/robots.txt', encoding='utf-8', errors='replace').read().splitlines()
    except OSError:
        sys.exit(f'robots.txt not found under {ROOT} - is the workbench drive mounted?')
    for raw in lines:
        line = raw.split('#', 1)[0].strip()
        if ':' not in line:
            continue
        k, v = (x.strip() for x in line.split(':', 1))
        k = k.lower()
        if k == 'user-agent':
            if not ua_block:
                mine = False
            ua_block = True
            mine = mine or v == '*' or v.lower() == 'wget'
            continue
        ua_block = False
        if mine and k in ('allow', 'disallow') and v:
            pat = re.escape(v).replace(r'\*', '.*')
            if pat.endswith(r'\$'):
                pat = pat[:-2] + '$'
            rules.append((len(v), k == 'allow', re.compile(pat)))
    return rules


def allowed(rules, pathq):
    best = None
    for ln, allow, rx in rules:
        if rx.match(pathq) and (best is None or ln > best[0] or (ln == best[0] and allow)):
            best = (ln, allow)
    return best is None or best[1]


# ---------- wget's local file name for a URL (--restrict-file-names=windows, -x, -E)
UNSAFE = set(b'\\|/:?"*<>') | set(range(0, 32)) | set(range(128, 160))


def esc(b):
    return b''.join(b'%%%02X' % c if c in UNSAFE else bytes([c]) for c in b)


def local_name(path, query):
    if path.endswith('/'):
        path += 'index.html'
    segs = [esc(unquote_to_bytes(s)) for s in path.lstrip('/').split('/')]
    if query:
        segs[-1] += b'@' + esc(unquote_to_bytes(query))
    return b'/'.join(segs)


# ---------- link extraction
SKIP_LINK = re.compile(r'<link\b[^>]*\brel\s*=\s*["\']?(?:shortlink|canonical)\b[^>]*>', re.I)
ATTR = re.compile(r'\b(?:href|src)\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s>"\']+))', re.I)
SRCSET = re.compile(r'\bsrcset\s*=\s*["\']([^"\']+)["\']', re.I)
CSSURL = re.compile(r'url\(\s*["\']?([^"\')]+)["\']?\s*\)|@import\s+["\']([^"\']+)["\']', re.I)
NOSCHEME = ('#', 'mailto:', 'javascript:', 'tel:', 'data:', 'about:')


def page_url(rel):
    """URL a saved file came from (good enough to resolve relative links)."""
    r = rel.replace('@', '?', 1)
    return f'https://{HOST}/{r}'


def links_in(fpath, rel):
    try:
        text = open(fpath, encoding='utf-8', errors='replace').read()
    except OSError:
        return []
    base = page_url(rel)
    found = []
    if not is_css(rel):
        text = SKIP_LINK.sub(' ', text)
        for m in ATTR.finditer(text):
            found.append(m.group(1) or m.group(2) or m.group(3) or '')
        for m in SRCSET.finditer(text):
            found += [c.strip().split()[0] for c in m.group(1).split(',') if c.strip()]
    for m in CSSURL.finditer(text):
        found.append(m.group(1) or m.group(2) or '')
    out = []
    for u in found:
        u = html.unescape(u).strip()
        if not u or u.lower().startswith(NOSCHEME):
            continue
        out.append(urljoin(base, u))
    return out


def is_page(rel):
    return re.search(r'\.html?$', rel, re.I) is not None


def is_css(rel):
    return re.search(r'\.css(@[^/]*)?(\.css)?$', rel, re.I) is not None


def norm(u):
    """-> (fetch_url, path_with_query_for_robots, local_rel_bytes) or None if off-site."""
    try:
        sp = urlsplit(u)
    except ValueError:
        return None
    if sp.scheme not in ('http', 'https'):
        return None
    host = (sp.hostname or '').lower()
    if host != HOST:
        return None
    path = quote(sp.path or '/', safe="/%:@!$&'()*+,;=-._~")
    query = quote(sp.query, safe="/%:@!$&'()*+,;=-._~?")
    pq = path + ('?' + query if query else '')
    return f'https://{HOST}{pq}', pq, local_name(path, query)


# ---------- state on disk
def scan_files():
    have, have_lc, pages = set(), set(), []
    rootb = os.fsencode(ROOT)
    def warn(e):
        say(f'WARNING: cannot read folder {e.filename!r}: {e.strerror}')
    for d, _, files in os.walk(rootb, onerror=warn):
        for f in files:
            full = os.path.join(d, f)
            rel = os.path.relpath(full, rootb)
            have.add(rel)
            have_lc.add(rel.lower())
            r = os.fsdecode(rel)
            if is_page(r) or is_css(r):
                pages.append((full, r))
    return have, have_lc, pages


def present(have, have_lc, rel):
    for c in (rel, rel + b'.html', rel + b'.css'):
        if c in have or c.lower() in have_lc:
            return True
    return False


def remove_partial():
    """Delete anything written after the last download wget logged as complete."""
    last = None
    try:
        with open(LOG, 'rb') as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 200000))
            for line in f.read().decode('utf-8', 'replace').splitlines():
                m = re.search(r' -> "(.+)" \[\d+\]$', line)
                if m:
                    last = m.group(1)
    except OSError:
        return
    if not last or not os.path.exists(last):
        return
    cutoff = os.stat(last).st_ctime + 2
    newer = []
    for d, _, files in os.walk(ROOT):
        for f in files:
            full = os.path.join(d, f)
            if os.stat(full).st_ctime > cutoff:
                newer.append(full)
    if len(newer) > 3:
        # More than an interrupted download could leave: something else touched the files.
        say(f'NOT removing anything: {len(newer)} files look newer than the last logged download')
        return
    for full in newer:
        say(f'removing half-written file: {full}')
        os.remove(full)


def old_crawl_running():
    for pid in os.listdir('/proc'):
        if not pid.isdigit():
            continue
        try:
            argv = open(f'/proc/{pid}/cmdline', 'rb').read().split(b'\0')
        except OSError:
            continue
        if os.path.basename(argv[0]) == b'wget' and any(HOST.encode() in a for a in argv[1:]):
            return True
    return False


def main():
    if old_crawl_running():
        sys.exit('The old wget crawl is still running. Stop it first:  pkill -f "wget.*pnwhandbooks.org"')
    rules = load_robots()
    failed = set()
    if os.path.exists(FAILED):
        failed = set(open(FAILED).read().split())
    if not DRY:
        remove_partial()

    parsed = {}   # file -> list of links (cache across rounds)
    rnd = 0
    while True:
        rnd += 1
        have, have_lc, pages = scan_files()
        for full, r in pages:
            if full not in parsed:
                parsed[full] = links_in(full, r)
        seen, missing, blocked = set(), [], 0
        for u in [f'https://{HOST}{s}' for s in SEEDS] + [l for ls in parsed.values() for l in ls]:
            n = norm(u)
            if not n or n[0] in seen:
                continue
            seen.add(n[0])
            if n[1].startswith('/cdn-cgi/') or not allowed(rules, n[1]):
                blocked += 1
                continue
            if n[0] in failed or present(have, have_lc, n[2]):
                continue
            missing.append(n[0])
        # pages first, so new links are found as early as possible
        missing.sort(key=lambda u: (re.search(r'\.[a-z0-9]{2,4}$', urlsplit(u).path, re.I) is not None, u))
        n_pages = sum(1 for u in missing if not re.search(r'\.[a-z0-9]{2,4}$', urlsplit(u).path, re.I))
        say(f'round {rnd}: {len(have)} files on disk, {len(parsed)} pages read, {len(seen)} site links, '
            f'{blocked} blocked by robots.txt, {len(failed)} failed earlier, '
            f'{len(missing)} still to fetch ({n_pages} pages, {len(missing) - n_pages} images/files)')

        if DRY:
            report(missing)
            return
        if not missing:
            with open(LOG, 'a') as f:
                f.write(time.strftime('FINISHED --%Y-%m-%d %H:%M:%S-- resume complete, ')
                        + f'{len(failed)} links failed (see {FAILED})\n')
            say('FINISHED - nothing left to fetch')
            return

        batch = missing[:BATCH]
        bf = f'{STATE}/batch.txt'
        open(bf, 'w').write('\n'.join(batch) + '\n')
        say(f'fetching {len(batch)} (about {len(batch) * 10 // 60} min at 10 s each)')
        subprocess.run(WGET + ['-i', bf])

        have, have_lc, _ = scan_files()
        newly_failed = [u for u in batch if not present(have, have_lc, norm(u)[2])]
        if newly_failed:
            failed.update(newly_failed)
            with open(FAILED, 'a') as f:
                f.write('\n'.join(newly_failed) + '\n')
        say(f'batch done: {len(batch) - len(newly_failed)} saved, {len(newly_failed)} failed')


def report(missing):
    if not missing:
        print('Nothing left to fetch.')
        return
    tops = Counter(urlsplit(u).path.strip('/').split('/')[0] or '(root)' for u in missing)
    qkeys = Counter(k.split('=')[0] for u in missing for k in urlsplit(u).query.split('&') if k)
    print('\nstill to fetch, by section:')
    for k, v in tops.most_common(12):
        print(f'  {v:6}  /{k}')
    if qkeys:
        print('query-string keys:', ', '.join(f'{k} {v}' for k, v in qkeys.most_common(8)))
    print('\nfirst 12:')
    for u in missing[:12]:
        print('  ' + u)
    print(f'\nAt 10 s each that is about {len(missing) * 10 / 3600:.1f} hours, '
          'plus whatever the new pages link to.')


if __name__ == '__main__':
    main()

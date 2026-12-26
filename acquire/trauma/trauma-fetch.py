#!/usr/bin/env python3
"""Fetch current trauma and casualty-care guidance into the library: medical/trauma/ in staging.

    stop-the-bleed/   ACS Stop the Bleed course manual (v3), bleeding control toolkit, posters and handouts
    tccc-tecc/        TCCC Guidelines 2026 (CoTCCC/JTS), TECC BLS/ALS Guidelines 2024 (C-TECC),
                      ATP 4-02.11 Casualty Response, TCCC and First Aid (Army, March 2026), DD 1380 TCCC card
    jts-cpgs/         every Joint Trauma System clinical practice guideline listed on jts.health.mil
    war-surgery/      Emergency War Surgery 5th US revision (Borden Institute; the 44 chapter PDFs joined into one
                      book, plus the EPUB), ICRC War Surgery volumes 1 and 2
    emergency-care/   ICRC First Aid in Armed Conflicts, WHO-ICRC Basic Emergency Care and its quick cards

Every download is checked before it goes into staging: a real PDF (starts %PDF, ends %%EOF, pdfinfo reads its page
count), and for the ICRC books the English title on the first pages. robots.txt is honored, 3 seconds between
requests. Files already in staging and healthy are skipped, so it can be run again. Nothing is deleted.
New files get MANIFEST.sha256 lines; the list to push is written to /mnt/workbench/work/trauma/topush.txt.

    python3 trauma-fetch.py
"""
import hashlib, html, os, re, subprocess, sys, time, zipfile
from urllib.parse import quote, urljoin, urlsplit, unquote
from urllib.robotparser import RobotFileParser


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

STAGING = os.environ.get("ALX_STAGING", _ALX_STAGING)
REL = "medical/trauma"
DEST = os.path.join(STAGING, REL)
WORK = os.environ.get("ALX_TRAUMAWORK", _ALX_WORKBENCH + "/work/trauma")
MANIFEST = os.path.join(STAGING, "MANIFEST.sha256")
UA = "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"
DELAY = 3

# folder, file name, candidate URLs (first good one wins), words that must appear in the first pages (or None)
SINGLE = [
    ("stop-the-bleed", "Stop the Bleed course manual (ACS, version 3).pdf",
     ["https://stopthebleed.org/media/12yhd4ze/acs-stop-the-bleed-course-version-3.pdf"], None),
    ("stop-the-bleed", "Bleeding control toolkit (ACS).pdf",
     ["https://ww2.facs.org/media/v3kbeg1z/bleeding-control-toolkit.pdf"], None),
    ("tccc-tecc", "TCCC Guidelines 2026 (CoTCCC, Joint Trauma System).pdf",
     ["https://learning-media.allogy.com/api/v1/pdf/99629399-ee04-4359-97a1-67ef557f1520/contents"], "TCCC"),
    ("tccc-tecc", "TECC Guidelines for BLS and ALS Medical Providers 2024 (C-TECC).pdf",
     ["https://www.c-tecc.org/images/F_TECC_ALS_BLS_Guidelines_2024_FINAL.pdf"], None),
    ("tccc-tecc", "ATP 4-02.11 Casualty Response, Tactical Combat Casualty Care, and First Aid (2026).pdf",
     ["https://armypubs.army.mil/epubs/DR_pubs/DR_a/ARN46159-ATP_4-02.11-000-WEB-1.pdf"], None),
    ("tccc-tecc", "DD Form 1380 TCCC Casualty Card.pdf",
     ["https://jts.health.mil/assets/docs/forms/DD_Form_1380_TCCC_Card.pdf"], None),
    ("war-surgery", "ICRC War Surgery, volume 1 (2009).pdf",
     ["https://www.icrc.org/en/doc/assets/files/other/icrc-002-0973.pdf",
      "https://www.icrc.org/eng/assets/files/other/icrc_002_0973.pdf",
      "https://icrc.org/eng/assets/files/other/icrc_002_0973.pdf"], "WAR SURGERY"),
    ("war-surgery", "ICRC War Surgery, volume 2 (2013).pdf",
     ["https://www.icrc.org/en/doc/assets/files/publications/icrc-002-4105.pdf",
      "https://www.icrc.org/eng/assets/files/publications/icrc-002-4105.pdf",
      "https://www.icrc.org/fre/assets/files/publications/icrc-002-4105.pdf"], "WAR SURGERY"),
    ("emergency-care", "ICRC First Aid in Armed Conflicts and Other Situations of Violence.pdf",
     ["https://www.icrc.org/en/doc/assets/files/other/icrc-002-0870.pdf",
      "https://www.icrc.org/eng/assets/files/other/icrc_002_0870.pdf",
      "https://www.icrc.org/en/doc/assets/files/publications/icrc-002-0870.pdf"], "FIRST AID"),
    ("emergency-care", "WHO-ICRC Basic Emergency Care - approach to the acutely ill and injured (2018).pdf",
     ["https://iris.who.int/server/api/core/bitstreams/63432b9f-8808-44c5-9692-cea717c0cbda/content"], "EMERGENCY"),
    ("emergency-care", "WHO Basic Emergency Care quick cards.pdf",
     ["https://cdn.who.int/media/docs/default-source/integrated-health-services-%28ihs%29/csy/bec-quick-cards/becp-edu29-pdf-en-finl.pdf?sfvrsn=2532d61b_4"], None),
]
POSTERS = ("stop-the-bleed/posters-and-handouts",
           "https://www.stopthebleed.org/media/fpmm3xor/stb-handout-and-poster-release-files-2.zip")
EWS_BASE = "https://medcoe.army.mil/pfw-images/dbimages/"
EWS_PARTS = ["EWS%205%20FM.pdf"] + ["%s%%20%d.pdf" % ("ch" if n in (4, 6, 8, 28) else "Ch", n) for n in range(1, 38)] + \
            ["Envoi.pdf", "App%201.pdf", "App%202.pdf", "App%203.pdf", "AbbrevAcro.pdf", "ProdMfg.pdf", "Index.pdf"]
EWS_PDF = ("war-surgery", "Emergency War Surgery, 5th US revision (Borden Institute, 2018).pdf")
EWS_EPUB = ("war-surgery", "Emergency War Surgery, 5th US revision (Borden Institute, 2018).epub",
            EWS_BASE + "Emergency%20War%20Surgery.epub")
JTS_PAGE = "https://jts.health.mil/index.cfm/PI_CPGs/cpgs"

robots, last = {}, [0.0]
report = []


def say(s):
    print(s, flush=True)


def allowed(url):
    sp = urlsplit(url)
    host = sp.scheme + "://" + sp.netloc
    if host not in robots:
        rp = RobotFileParser()
        r = subprocess.run(["curl", "-sS", "-L", "-m", "30", "-A", UA, host + "/robots.txt"], capture_output=True)
        txt = r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""
        rp.parse(txt.splitlines() if "<html" not in txt.lower()[:500] else [])
        robots[host] = rp
    return robots[host].can_fetch("*", url)


def fetch(url, out):
    if not allowed(url):
        return False, "robots.txt disallows it"
    wait = DELAY - (time.time() - last[0])
    if wait > 0:
        time.sleep(wait)
    last[0] = time.time()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    r = subprocess.run(["curl", "-sS", "-L", "--fail", "--retry", "2", "--retry-delay", "5", "-m", "600", "-A", UA,
                        "-o", out + ".part", url], capture_output=True)
    if r.returncode or not os.path.exists(out + ".part"):
        if os.path.exists(out + ".part"):
            os.replace(out + ".part", out + ".failed")
        return False, "download failed (curl %d %s)" % (r.returncode, r.stderr.decode("utf-8", "replace").strip()[-80:])
    os.replace(out + ".part", out)
    return True, ""


def pdf_ok(path, must=None):
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            head = f.read(2048)
            f.seek(max(0, size - 16384))
            tail = f.read()
    except OSError as e:
        return False, str(e)
    if b"%PDF" not in head[:1024]:
        return False, "not a PDF (starts %r)" % head[:15]
    if b"%%EOF" not in tail:
        return False, "cut off (no end marker)"
    r = subprocess.run(["pdfinfo", path], capture_output=True, timeout=120)
    m = re.search(rb"^Pages:\s+(\d+)", r.stdout, re.M)
    if not m or int(m.group(1)) == 0:
        return False, "pdfinfo can't read it"
    pages = int(m.group(1))
    if must:
        t = subprocess.run(["pdftotext", "-l", "6", "-q", path, "-"], capture_output=True, timeout=120).stdout
        info = r.stdout.upper()
        if must.encode() not in t.upper() and must.encode() not in info:
            return False, "the first pages don't say %r (wrong document or language?)" % must
    return True, "%d pages, %.1f MB" % (pages, size / 1e6)


def get_pdf(folder, name, urls, must):
    final = os.path.join(DEST, folder, name)
    if os.path.exists(final) and pdf_ok(final, must)[0]:
        report.append(("have", folder, name, "already in the library"))
        return
    tmp = os.path.join(WORK, "dl", folder, name)
    why = "no source"
    for u in urls:
        ok, why = fetch(u, tmp)
        if ok:
            ok, why = pdf_ok(tmp, must)
            if ok:
                os.makedirs(os.path.dirname(final), exist_ok=True)
                os.replace(tmp, final)
                report.append(("new", folder, name, why))
                return
            os.replace(tmp, tmp + ".bad")
    report.append(("FAILED", folder, name, why))


def jts_list():
    page = os.path.join(WORK, "jts-cpgs.html")
    ok, why = fetch(JTS_PAGE, page)
    if not ok:
        say("  JTS guideline list: %s" % why)
        return []
    text = open(page, encoding="utf-8", errors="replace").read()
    found = {}
    for m in re.finditer(r'<a\b[^>]*href="([^"]*?/assets/docs/cpgs/[^"]+?\.pdf)"[^>]*>(.*?)</a>', text, re.I | re.S):
        url = quote(urljoin(JTS_PAGE, html.unescape(m.group(1)).strip()), safe=":/?#[]@!$&'()*+,;=%~")   # some links hold spaces
        title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", m.group(2)))).strip()
        base = unquote(url.rsplit("/", 1)[-1])
        d = re.search(r"_(\d{1,2})_?([A-Za-z]{3,9})_?(\d{4})", base)
        date = ("%s %s %s" % (d.group(1), d.group(2)[:3].capitalize(), d.group(3))) if d else ""
        if not title or len(title) < 4 or title.lower() in ("pdf", "download", "here", "link"):
            title = re.sub(r"_(\d{1,2}_?[A-Za-z]{3,9}_?\d{4}).*$", "", base[:-4]).replace("_", " ")
        title = re.sub(r'[\\/:*?"<>|]+', "-", title).strip(" .-")[:150]
        name = "%s (%s).pdf" % (title, date) if date else title + ".pdf"
        found.setdefault(url, name)
    # same guideline listed twice under different names: keep one
    out, seen = [], set()
    for url, name in found.items():
        if name.lower() not in seen:
            seen.add(name.lower())
            out.append((url, name))
    return sorted(out, key=lambda x: x[1].lower())


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    if not os.path.isfile(os.path.join(os.path.dirname(STAGING), ".alexandria-workbench")) and "ALX_STAGING" not in os.environ:
        sys.exit("STOP: the workbench drive is not mounted")
    for t in ("curl", "pdfinfo", "pdftotext", "pdfunite"):
        if subprocess.run(["which", t], capture_output=True).returncode:
            sys.exit("STOP: %s is missing (sudo apt-get install -y curl poppler-utils)" % t)
    os.makedirs(WORK, exist_ok=True)
    t0 = time.time()

    say("== single documents")
    for folder, name, urls, must in SINGLE:
        get_pdf(folder, name, urls, must)
        say("  %-7s %s" % (report[-1][0], name))

    say("== Stop the Bleed posters and handouts")
    pdir = os.path.join(DEST, POSTERS[0])
    zpath = os.path.join(WORK, "stb-posters.zip")
    if os.path.isdir(pdir) and os.listdir(pdir):
        report.append(("have", POSTERS[0], "posters and handouts", "already in the library"))
    else:
        ok, why = fetch(POSTERS[1], zpath)
        if ok and zipfile.is_zipfile(zpath):
            n = 0
            with zipfile.ZipFile(zpath) as z:
                for zi in z.infolist():
                    base = os.path.basename(zi.filename)
                    if zi.is_dir() or base.startswith(("._", ".")) or "__MACOSX" in zi.filename:
                        continue
                    if not re.search(r"\.(pdf|png|jpe?g)$", base, re.I):
                        continue
                    out = os.path.join(pdir, base)
                    os.makedirs(pdir, exist_ok=True)
                    with z.open(zi) as src, open(out, "wb") as dst:
                        dst.write(src.read())
                    n += 1
            report.append(("new", POSTERS[0], "posters and handouts", "%d files" % n))
        else:
            report.append(("FAILED", POSTERS[0], "posters and handouts", why or "not a zip"))
    say("  %-7s posters and handouts" % report[-1][0])

    say("== Emergency War Surgery (44 chapter PDFs, joined into one book)")
    final = os.path.join(DEST, *EWS_PDF)
    if os.path.exists(final) and pdf_ok(final)[0]:
        report.append(("have", EWS_PDF[0], EWS_PDF[1], "already in the library"))
    else:
        parts, bad = [], None
        for p in EWS_PARTS:
            out = os.path.join(WORK, "ews", unquote(p))
            if not (os.path.exists(out) and pdf_ok(out)[0]):
                ok, why = fetch(EWS_BASE + p, out)
                ok, why = pdf_ok(out) if ok else (False, why)
                if not ok:
                    bad = "%s: %s" % (unquote(p), why)
                    break
            parts.append(out)
        if bad:
            report.append(("FAILED", EWS_PDF[0], EWS_PDF[1], bad))
        else:
            os.makedirs(os.path.dirname(final), exist_ok=True)
            r = subprocess.run(["pdfunite"] + parts + [final + ".part"], capture_output=True)
            ok, why = pdf_ok(final + ".part") if r.returncode == 0 else (False, "pdfunite failed: %s" % r.stderr.decode()[-120:])
            if ok:
                os.replace(final + ".part", final)
                report.append(("new", EWS_PDF[0], EWS_PDF[1], why + " (chapters kept in %s/ews)" % WORK))
            else:
                report.append(("FAILED", EWS_PDF[0], EWS_PDF[1], why))
    say("  %-7s %s" % (report[-1][0], EWS_PDF[1]))
    efinal = os.path.join(DEST, EWS_EPUB[0], EWS_EPUB[1])
    if os.path.exists(efinal) and zipfile.is_zipfile(efinal):
        report.append(("have", EWS_EPUB[0], EWS_EPUB[1], "already in the library"))
    else:
        tmp = os.path.join(WORK, "dl", EWS_EPUB[1])
        ok, why = fetch(EWS_EPUB[2], tmp)
        if ok and zipfile.is_zipfile(tmp):
            os.replace(tmp, efinal)
            report.append(("new", EWS_EPUB[0], EWS_EPUB[1], "%.1f MB" % (os.path.getsize(efinal) / 1e6)))
        else:
            report.append(("FAILED", EWS_EPUB[0], EWS_EPUB[1], why or "not an EPUB"))
    say("  %-7s %s" % (report[-1][0], EWS_EPUB[1]))

    say("== Joint Trauma System clinical practice guidelines")
    cpgs = jts_list()
    say("  %d guidelines listed on jts.health.mil" % len(cpgs))
    for url, name in cpgs:
        get_pdf("jts-cpgs", name, [url], None)
        if report[-1][0] != "have":
            say("  %-7s %s" % (report[-1][0], name))

    # manifest and push list
    new = []
    for d, _, files in os.walk(DEST):
        for f in files:
            if not f.endswith((".part", ".bad", ".failed")):
                new.append(os.path.relpath(os.path.join(d, f), STAGING))
    listed = set()
    if os.path.exists(MANIFEST):
        for ln in open(MANIFEST, encoding="utf-8", errors="surrogateescape"):
            if len(ln) > 66:
                listed.add(ln[66:].rstrip("\n"))
    add = [r for r in sorted(new) if r not in listed]
    with open(MANIFEST, "a", encoding="utf-8", errors="surrogateescape") as f:
        for r in add:
            f.write("%s  %s\n" % (sha256(os.path.join(STAGING, r)), r))
    with open(os.path.join(WORK, "topush.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(sorted(new)) + "\n")

    n = {k: sum(1 for x in report if x[0] == k) for k in ("new", "have", "FAILED")}
    size = sum(os.path.getsize(os.path.join(STAGING, r)) for r in new)
    say("\n== %d new, %d already here, %d failed; medical/trauma now %d files, %.0f MB; %d manifest lines added, %.0f min"
        % (n["new"], n["have"], n["FAILED"], len(new), size / 1e6, len(add), (time.time() - t0) / 60))
    for st, folder, name, why in report:
        if st == "FAILED":
            say("  FAILED  %s/%s: %s" % (folder, name, why))
    say("== to push: %s/topush.txt" % WORK)


if __name__ == "__main__":
    main()

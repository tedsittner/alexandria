#!/usr/bin/env python3
"""Fetch the two new shelves' content into staging: security/ and weather/.

security/
    preparedness/       FEMA Are You Ready?, CERT Basic Training participant manual, WA Prepare in a Year,
                        WA 2 Weeks Ready (individual and community), FEMA P-530 Earthquake Safety at Home,
                        IAFC Ready, Set, Go! wildfire action guide
    personal-security/  CISA de-escalation action guide, the four-part series and reference card,
                        CISA personal security considerations
    mount-rainier/      USGS Mount Rainier hazard brochure (2026) and hazard report (1998), Pierce County volcano
                        plan, USGS map of the 1980 Mount St. Helens ash downwind, USGS volcanic ash pages
    nuclear/            FEMA nuclear detonation planning guidance and 72-hour guide, DHS and CDC sheets,
                        FEMA Nuclear Attack Planning Base 1990 (risk and fallout maps), EMP Commission reports,
                        CISA EMP guidelines
weather/
    skywarn/            NWS basic and advanced spotter field guides, NWS Portland spotter guide (Northwest)
    local/              Climate of Seattle (NOAA), and saved copies of three web pages: NWS Puget Sound
                        Convergence Zone, WRCC Climate of Washington, NOAA atmospheric rivers in the Northwest
    fire-weather/nwcg/  NWCG Fire Weather (PMS 425-1, Schroeder and Buck) and Guide to Fire Weather Forecasts (PMS 425)
    marine/             NWS marine weather brochure, NWS Portland marine hazard criteria, NWS Seattle marine zones page
    clouds/             NASA/JPL cloud chart
    jetstream/          a browsable copy of NOAA's JetStream weather school (noaa.gov/jetstream)
    Climate of Seattle is NWS Western Region technical memorandum 257.

Every PDF is checked before it goes into staging (starts %PDF, ends %%EOF, pdfinfo reads it; some must show a
word on their first pages). robots.txt is honored, 3 seconds between requests; the JetStream copy waits 1-2 s
between pages. Anything already in staging and healthy is skipped, so it can be run again. Nothing is deleted.
New files get MANIFEST.sha256 lines; the list to push is written to /mnt/workbench/work/shelves/topush.txt.

    python3 shelf-fetch.py               everything
    python3 shelf-fetch.py --no-mirrors     skip the web-publication copies (the slow part)
    python3 shelf-fetch.py --refresh-mirrors   copy web publications again even if already here
"""
import hashlib, os, re, shutil, subprocess, sys, time
from urllib.parse import unquote, urlsplit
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
WORK = os.environ.get("ALX_SHELFWORK", _ALX_WORKBENCH + "/work/shelves")
MANIFEST = os.path.join(STAGING, "MANIFEST.sha256")
ROOTS = ["security", "weather"]
UA = "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"
DELAY = 3

S, W = "security/", "weather/"
# folder (under staging), file name, candidate URLs (first good one wins), word that must show on the first pages
PDFS = [
    (S + "preparedness", "Are You Ready - an in-depth guide to citizen preparedness (FEMA).pdf",
     ["https://dpbh.nv.gov/uploadedFiles/dpbhnvgov/content/Programs/Are_You_Prepared/Docs/FEMAAreYouReady.pdf",
      "https://uno.edu/media/9786/download"], "READY"),
    (S + "preparedness", "CERT Basic Training participant manual (FEMA).pdf",
     ["https://em.uci.edu/training/_pdf/cert-participant-manual-english.pdf"], "CERT"),
    (S + "preparedness", "Prepare in a Year (Washington Emergency Management).pdf",
     ["https://newportoregon.gov/emergency/docs/Prepare_in_a_Year_2023.pdf"], "PREPARE"),
    (S + "preparedness", "2 Weeks Ready - individuals and families (Washington EMD).pdf",
     ["https://mil.wa.gov/asset/6866e0b1009ac/2-Weeks-Ready-Individual-Family-Brochure-02-Press-ENGLISH.pdf"], None),
    (S + "preparedness", "2 Weeks Ready - communities (Washington EMD).pdf",
     ["https://mil.wa.gov/asset/6852c3721b57b/2-Weeks-Ready-Community-Brochure-04-Press.pdf"], None),
    (S + "preparedness", "Earthquake Safety at Home (FEMA P-530, 2020).pdf",
     ["https://fema.gov/sites/default/files/2020-08/fema_earthquakes_fema-p-530-earthquake-safety-at-home-march-2020.pdf",
      "https://www.fema.gov/sites/default/files/2020-08/fema_earthquakes_fema-p-530-earthquake-safety-at-home-march-2020.pdf",
      "https://multco.us/file/27414/download",
      "https://pdp.sjsu.edu/ihouse/docs/fema-530.pdf"],
     "EARTHQUAKE"),
    (S + "preparedness", "Ready, Set, Go! Your personal wildfire action guide (IAFC).pdf",
     ["https://www.iafc.org/docs/default-source/pdf/rsg-eag-v9.pdf"], None),
    (S + "personal-security", "De-escalation action guide (CISA, 2025).pdf",
     ["https://www.cisa.gov/sites/default/files/2025-01/De-escalation-Action-Guide_v508_20250127.pdf"], None),
    (S + "personal-security", "De-escalation series 1 - Recognize (CISA).pdf",
     ["https://www.cisa.gov/sites/default/files/2025-09/De-escalation_Series_1-Recognize_508_202509.pdf"], None),
    (S + "personal-security", "De-escalation series 2 - Assess (CISA).pdf",
     ["https://www.cisa.gov/sites/default/files/2025-09/De-escalation_Series_2-Assess_508_202509.pdf"], None),
    (S + "personal-security", "De-escalation series 3 - De-escalate (CISA).pdf",
     ["https://www.cisa.gov/sites/default/files/2025-09/De-escalation_Series_3-De-escalate_508_202509.pdf"], None),
    (S + "personal-security", "De-escalation series 4 - Report (CISA).pdf",
     ["https://www.cisa.gov/sites/default/files/2025-09/De-escalation_Series_4-Report_508_202509.pdf"], None),
    (S + "personal-security", "De-escalation reference card (CISA).pdf",
     ["https://www.cisa.gov/sites/default/files/2025-09/CISA-De-escalation-Reference-Card_508_Final_2025_0818.pdf"], None),
    (S + "personal-security", "Personal security considerations action guide (CISA).pdf",
     ["https://www.cisa.gov/sites/default/files/2024-01/Personal%20Security%20Considerations%20Action%20Guide%20Critical%20Infrastructure%20Workers_508.pdf",
      "https://www.cisa.gov/sites/default/files/2024-01/Personal%2520Security%2520Considerations%2520Action%2520Guide%2520Critical%2520Infrastructure%2520Workers_508.pdf",
      "https://www.cisa.gov/sites/default/files/2024-01/Personal_Security_Considerations_Action_Guide_Critical_Infrastructure_Workers_508.pdf"],
     None),
    (S + "personal-security", "Personal security considerations fact sheet (CISA).pdf",
     ["https://www.cisa.gov/sites/default/files/publications/CISA%2520Fact%2520Sheet_Personal%2520Security%2520Considerations_0208222_508.pdf",
      "https://www.cisa.gov/sites/default/files/publications/CISA%20Fact%20Sheet_Personal%20Security%20Considerations_0208222_508.pdf"],
     None),
    (S + "mount-rainier", "Mount Rainier volcanic hazard information (USGS GIP 265, 2026).pdf",
     ["https://pubs.usgs.gov/gip/265/gip265.pdf"], None),
    (S + "mount-rainier", "Volcano Hazards from Mount Rainier, revised 1998 (USGS OFR 98-428).pdf",
     ["https://pubs.usgs.gov/of/1998/0428/report.pdf",
      "https://pubs.usgs.gov/of/1998/of98-428/of98-428.pdf",
      "https://people.wou.edu/~taylors/g473/rainier.pdf"], "RAINIER"),
    (S + "mount-rainier", "Mount Rainier volcanic hazards plan (Pierce County, 2020).pdf",
     ["https://www.piercecountywa.gov/DocumentCenter/View/115034/2020-PC-Volcano-Final"], "RAINIER"),
    (S + "mount-rainier", "Downwind ash from the May 18, 1980 eruption of Mount St. Helens (USGS OFR 80-1078).pdf",
     ["https://pubs.usgs.gov/of/1980/1078/report.pdf"], "ASH"),
    (S + "nuclear", "Planning Guidance for Response to a Nuclear Detonation, 3rd edition (FEMA, 2022).pdf",
     ["https://www.fema.gov/sites/default/files/documents/fema_nuc-detonation-planning-guide.pdf",
      "https://fema.gov/sites/default/files/documents/fema_nuc-detonation-planning-guide.pdf",
      "https://waldocountyme.gov/wp-content/uploads/2024/01/2021-FEMA-NUDET-planning-guidance.pdf"], "NUCLEAR"),
    (S + "nuclear", "Nuclear detonation response guidance, the first 72 hours (FEMA).pdf",
     ["https://remm.hhs.gov/fema_oet-72-hour-nuclear-detonation-response-guidance.pdf"], "NUCLEAR"),
    (S + "nuclear", "Visualizing a nuclear detonation and response (DHS fact sheet, 2023).pdf",
     ["https://www.dhs.gov/sites/default/files/2023-04/Visualizing%20a%20Nuclear%20Detonation%20and%20Response%20Fact%20Sheet.pdf"], None),
    (S + "nuclear", "Resources for nuclear and radiation emergencies (CDC, 2025).pdf",
     ["https://cdc.gov/radiation-emergencies/media/pdfs/2025/01/Resources-for-Nuclear-Radiation-Emergency-Planners-508.pdf",
      "https://www.cdc.gov/radiation-emergencies/media/pdfs/2025/01/Resources-for-Nuclear-Radiation-Emergency-Planners-508.pdf"], None),
    (S + "nuclear/attack-planning-base-1990", "0 Front matter.pdf",
     ["https://nuke.fas.org/guide/usa/napb-90/front.pdf"], None),
    (S + "nuclear/attack-planning-base-1990", "1 Part 1.pdf",
     ["https://nuke.fas.org/guide/usa/napb-90/part1.pdf"], None),
    (S + "nuclear/attack-planning-base-1990", "2 Part 2.pdf",
     ["https://nuke.fas.org/guide/usa/napb-90/part2.pdf"], None),
    (S + "nuclear/attack-planning-base-1990", "3 Part 3.pdf",
     ["https://nuke.fas.org/guide/usa/napb-90/part3.pdf"], None),
    (S + "nuclear/attack-planning-base-1990", "4 Annex A - direct effects and fire risk maps.pdf",
     ["https://nuke.fas.org/guide/usa/napb-90/annexa.pdf"], None),
    (S + "nuclear/attack-planning-base-1990", "5 Annex B - fallout risk maps.pdf",
     ["https://nuke.fas.org/guide/usa/napb-90/annexb.pdf"], None),
    (S + "nuclear/emp", "EMP Commission - assessing the threat from EMP attack, executive report (2018).pdf",
     ["http://www.firstempcommission.org/uploads/1/1/9/5/119571849/executive_report_on_assessing_the_threat_from_emp_-_final_april2018.pdf"],
     "EMP"),
    (S + "nuclear/emp", "EMP Commission - critical national infrastructures (2008).pdf",
     ["https://commons.lib.jmu.edu/cgi/viewcontent.cgi?article=1092&context=selectedworks",
      "https://apps.dtic.mil/sti/pdfs/ADA484672.pdf"], "ELECTROMAGNETIC"),
    (S + "nuclear/emp", "EMP protection and resilience guidelines (CISA, 2019).pdf",
     ["https://www.cisa.gov/sites/default/files/publications/19_0307_CISA_EMP-Protection-Resilience-Guidelines.pdf"], None),
    (S + "nuclear/emp", "EMP and geomagnetic disturbance resiliency (DHS fact sheet, 2024).pdf",
     ["https://dhs.gov/sites/default/files/2024-06/24_0627_st_CIR_ElectromagneticPulseandGeomagnetic_Disturbance_Resiliency_FactSheet.pdf",
      "https://www.dhs.gov/sites/default/files/2024-06/24_0627_st_CIR_ElectromagneticPulseandGeomagnetic_Disturbance_Resiliency_FactSheet.pdf"], None),
    (W + "skywarn", "Skywarn basic spotters field guide (NWS).pdf",
     ["https://www.weather.gov/media/grr/brochures/nwsbasicspottersfieldguide.pdf"], None),
    (W + "skywarn", "Skywarn advanced spotters field guide (NWS).pdf",
     ["https://repository.library.noaa.gov/view/noaa/26823/noaa_26823_DS1.pdf",
      "https://www.weather.gov/media/grr/brochures/advspg.pdf"], None),
    (W + "skywarn", "Skywarn spotter guide for the Northwest (NWS Portland, 2011).pdf",
     ["https://www.weather.gov/media/pqr/skywarn/SpotterGuide-2011.pdf"], None),
    (W + "local", "Climate of Seattle (NOAA technical memorandum, 1998).pdf",
     ["https://www.weather.gov/media/wrh/online_publications/TMs/TM-257.pdf",
      "https://repository.library.noaa.gov/view/noaa/14740/noaa_14740_DS1.pdf"], "SEATTLE"),
    (W + "marine", "Marine weather brochure (NWS).pdf",
     ["https://www.weather.gov/media/owlie/mw_coastal.pdf"], None),
    (W + "marine", "Marine and coastal hazard criteria (NWS Portland).pdf",
     ["https://www.weather.gov/media/pqr/WFO%20PQR%20Marine%20and%20Coastal%20Hazard%20Criteria.pdf"], None),
    (W + "clouds", "Cloud chart (NASA JPL).pdf",
     ["https://www.jpl.nasa.gov/edu/pdfs/sky_cloudchart.pdf"], None),
]
# folder, short name, URL: saved as one page with its images and styles
PAGES = [
    (W + "local", "puget-sound-convergence-zone", "https://www.weather.gov/zse/PSCZ"),
    (W + "local", "climate-of-washington", "https://wrcc.dri.edu/Climate/narrative_wa.php"),
    (W + "local", "atmospheric-rivers-northwest", "https://www.nesdis.noaa.gov/news/atmospheric-rivers-drench-the-pacific-northwest"),
    (W + "marine", "seattle-marine-zones", "https://www.weather.gov/marine/sewmz"),
    (S + "nuclear/attack-planning-base-1990", "summary", "https://nuke.fas.org/guide/usa/napb-90/execsum.html"),
]
# browsable copies of whole web publications: folder, name, start URLs, the site folders the copy may enter
# (bounded by folder rather than wget's --no-parent: noaa.gov redirects /jetstream/ to /jetstream, which
# --no-parent then treats as outside the start folder and stops after one page)
MIRRORS = [
    (W + "jetstream", "JetStream weather school", ["https://www.noaa.gov/jetstream"],
     "/jetstream,/sites/default/files,/themes"),
    (W + "fire-weather/nwcg", "NWCG fire weather publications",
     ["https://www.nwcg.gov/publications/pms425-1/fire-weather-pms-425-1",
      "https://www.nwcg.gov/publications/pms425/nwcg-guide-to-fire-weather-forecasts-pms-425"],
     "/publications/pms425,/sites/default/files,/themes"),
    (S + "mount-rainier/usgs-volcanic-ash", "USGS volcanic ash pages (impacts, health, cleanup)",
     ["https://volcanoes.usgs.gov/volcanic_ash/"], "/volcanic_ash,/images,/css,/js,/assets"),
]

# where hand-downloaded copies are looked for (by exact file name only)
INBOXES = [os.environ.get("ALX_INBOX", _ALX_DELIVERY + "/inbox"), _ALX_WIN_HOME + "/Downloads"]

robots, last, report = {}, [0.0], []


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


def pause():
    wait = DELAY - (time.time() - last[0])
    if wait > 0:
        time.sleep(wait)
    last[0] = time.time()


def fetch(url, out):
    if not allowed(url):
        return False, "robots.txt disallows it"
    pause()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    r = subprocess.run(["curl", "-sS", "-L", "--fail", "--retry", "2", "--retry-delay", "5", "-m", "900", "-A", UA,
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
        if must.encode() not in t.upper() and must.encode() not in r.stdout.upper():
            return False, "the first pages don't say %r (wrong document?)" % must
    return True, "%d pages, %.1f MB" % (pages, size / 1e6)


def get_pdf(folder, name, urls, must):
    final = os.path.join(STAGING, folder, name)
    if os.path.exists(final) and pdf_ok(final, must)[0]:
        report.append(("have", folder, name, "already in the library"))
        return
    # a copy downloaded by hand in a browser (sites that refuse scripts): looked for by the file name in the URL
    for u in urls:
        base = unquote(urlsplit(u).path.rsplit("/", 1)[-1])
        for box in INBOXES:
            cand = os.path.join(box, base)
            if base and os.path.isfile(cand):
                ok, why = pdf_ok(cand, must)
                if ok:
                    os.makedirs(os.path.dirname(final), exist_ok=True)
                    shutil.copy2(cand, final + ".part")       # copied, the downloaded file is left where it is
                    os.replace(final + ".part", final)
                    report.append(("new", folder, name, why + ", from " + cand))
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


def wget(args, log):
    # robots=on: wget reads robots.txt itself; quota keeps a runaway crawl in check
    cmd = ["wget", "-e", "robots=on", "-U", UA, "--tries=2", "--timeout=60", "-nv", "-a", log, "--quota=2g"] + args
    return subprocess.run(cmd).returncode


def get_page(folder, short, url):
    dest = os.path.join(STAGING, folder, short)
    if os.path.isfile(os.path.join(dest, "index.html")):
        report.append(("have", folder, short, "already in the library"))
        return
    if not allowed(url):
        report.append(("FAILED", folder, short, "robots.txt disallows it"))
        return
    pause()
    tmp = os.path.join(WORK, "pages", "%s-%d" % (short, time.time()))   # fresh folder each try; old tries are left alone
    os.makedirs(tmp, exist_ok=True)
    before = set()
    rc = wget(["-p", "-k", "-E", "-H", "-nd", "-P", tmp, url], os.path.join(WORK, "pages.log"))
    htmls = [f for f in os.listdir(tmp) if f.endswith(".html") and f not in before]
    if not htmls:
        report.append(("FAILED", folder, short, "nothing saved (wget %d, see %s/pages.log)" % (rc, WORK)))
        return
    main = max(htmls, key=lambda f: os.path.getsize(os.path.join(tmp, f)))
    os.replace(os.path.join(tmp, main), os.path.join(tmp, "index.html"))
    # the other pages' links still point at the old name
    for f in os.listdir(tmp):
        if f.endswith((".html", ".css")):
            p = os.path.join(tmp, f)
            t = open(p, encoding="utf-8", errors="surrogateescape").read()
            if main in t:
                open(p, "w", encoding="utf-8", errors="surrogateescape").write(t.replace(main, "index.html"))
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.move(tmp, dest)
    n = len(os.listdir(dest))
    report.append(("new", folder, short, "%d files" % n))


def get_mirror(folder, name, urls, dirs):
    dest = os.path.join(STAGING, folder)
    have = sum(1 for d, _, fs in os.walk(dest) for f in fs if f.endswith(".html")) if os.path.isdir(dest) else 0
    if have > len(urls) and "--refresh-mirrors" not in sys.argv:
        report.append(("have", folder, name, "%d pages already in the library" % have))
        return
    log = os.path.join(WORK, re.sub(r"\W+", "-", folder) + ".log")
    say("  copying %s (pages 1-2 s apart; progress in %s)" % (name, log))
    t0 = time.time()
    # images carry ?itok= tokens, so only search, facet, print and paging links are refused
    rc = wget(["-r", "-l", "inf", "-p", "-k", "-E", "-nH", "-I", dirs, "--wait=1", "--random-wait",
               "--reject-regex", r"(/search|f%5B|f\[|/print/|[?&]page=|[?&]q=|/node([?/]|$))", "-P", dest] + urls, log)
    pages = sum(1 for d, _, fs in os.walk(dest) for f in fs if f.endswith(".html"))
    st = "FAILED" if pages <= len(urls) else ("new" if rc in (0, 8) else "partial")
    report.append((st, folder, name, "%d pages in %.0f min (wget %d, log %s)" % (pages, (time.time() - t0) / 60, rc, log)))


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def read_manifest():
    lines, where = [], {}
    with open(MANIFEST, encoding="utf-8", errors="surrogateescape") as f:
        for ln in f:
            ln = ln.rstrip("\n")
            if len(ln) > 66:
                where[ln[66:]] = len(lines)
            lines.append(ln)
    return lines, where


def merge_manifest(files):
    """Give every file under security/ and weather/ its manifest line, and keep it there.

    ocr-batch.py (batch 2 is still running) rewrites the whole manifest after each PDF it finishes: it reads the file,
    writes a new copy and swaps it in. Lines appended between its read and its swap are lost; that happened on 2 Nov.
    So: hashes are worked out first, the merge itself takes a fraction of a second, and afterwards the manifest is
    read back and re-merged until every line is there (an OCR swap lands at most once every few minutes)."""
    mprefix = tuple(m[0] + "/" for m in MIRRORS)
    if not os.path.exists(MANIFEST):
        sys.exit("STOP: %s is missing" % MANIFEST)
    shutil.copy2(MANIFEST, os.path.join(WORK, "MANIFEST.sha256.before-%d" % time.time()))
    lines, where = read_manifest()
    want = {}
    for r in files:
        full = os.path.join(STAGING, r)
        if r in where and not r.startswith(mprefix):
            want[r] = lines[where[r]]          # already listed, not a page a re-run rewrites: keep its line as is
        else:
            want[r] = "%s  %s" % (sha256(full), r)
    added = sum(1 for r in want if r not in where)
    refreshed = sum(1 for r in want if r in where and lines[where[r]] != want[r])
    for attempt in range(1, 21):
        lines, where = read_manifest()
        missing = [r for r in sorted(want) if r not in where]
        stale = [r for r in want if r in where and lines[where[r]] != want[r]]
        if not missing and not stale:
            if attempt > 1:
                say("  manifest: all %d lines in place (merge needed %d tries; the OCR batch rewrote it meanwhile)"
                    % (len(want), attempt - 1))
            return added, refreshed
        if stale:
            for r in stale:
                lines[where[r]] = want[r]
            with open(MANIFEST + ".part", "w", encoding="utf-8", errors="surrogateescape") as f:
                f.write("\n".join(lines + [want[r] for r in missing]) + "\n")
            os.replace(MANIFEST + ".part", MANIFEST)
        else:
            with open(MANIFEST, "a", encoding="utf-8", errors="surrogateescape") as f:
                f.write("".join(want[r] + "\n" for r in missing))
        time.sleep(5)
    sys.exit("STOP: the manifest kept losing lines after 20 tries; is something else rewriting it?")


def main():
    if not os.path.isfile(os.path.join(os.path.dirname(STAGING), ".alexandria-workbench")) and "ALX_STAGING" not in os.environ:
        sys.exit("STOP: the workbench drive is not mounted")
    for t in ("curl", "wget", "pdfinfo", "pdftotext"):
        if subprocess.run(["which", t], capture_output=True).returncode:
            sys.exit("STOP: %s is missing (sudo apt-get install -y curl wget poppler-utils)" % t)
    os.makedirs(WORK, exist_ok=True)
    t0 = time.time()

    say("== documents")
    for folder, name, urls, must in PDFS:
        get_pdf(folder, name, urls, must)
        say("  %-7s %s" % (report[-1][0], name))

    say("== web pages")
    for folder, short, url in PAGES:
        get_page(folder, short, url)
        say("  %-7s %s" % (report[-1][0], short))

    if "--no-mirrors" not in sys.argv:
        say("== web publications")
        for folder, name, urls, dirs in MIRRORS:
            get_mirror(folder, name, urls, dirs)
            say("  %-7s %s: %s" % (report[-1][0], name, report[-1][3]))

    # manifest and push list
    files = []
    for root in ROOTS:
        for d, _, fs in os.walk(os.path.join(STAGING, root)):
            for f in fs:
                if not f.endswith((".part", ".bad", ".failed")):
                    files.append(os.path.relpath(os.path.join(d, f), STAGING))
    added, refreshed = merge_manifest(files)
    with open(os.path.join(WORK, "topush.txt"), "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write("\n".join(sorted(files)) + "\n")

    n = {k: sum(1 for x in report if x[0] == k) for k in ("new", "have", "partial", "FAILED")}
    size = sum(os.path.getsize(os.path.join(STAGING, r)) for r in files)
    say("\n== %d new, %d already here, %d partial, %d failed; security/ and weather/ now %d files, %.0f MB; "
        "%d manifest lines added, %d refreshed, %.0f min" % (n["new"], n["have"], n["partial"], n["FAILED"], len(files),
                                               size / 1e6, added, refreshed, (time.time() - t0) / 60))
    for st, folder, name, why in report:
        if st in ("FAILED", "partial"):
            say("  %s  %s/%s: %s" % (st, folder, name, why))
    say("== to push: %s/topush.txt" % WORK)


if __name__ == "__main__":
    main()

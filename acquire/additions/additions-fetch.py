#!/usr/bin/env python3
r"""Download the Library Additions list (7 Nov 2026): everything with a direct, checkable source.

  python3 additions-fetch.py --plan            # resolve every file and its size, download nothing
  python3 additions-fetch.py                   # download everything not yet here (resumes; safe to rerun)
  python3 additions-fetch.py --only faa-flying,robinson-poh   # just those items
  python3 additions-fetch.py --only round2     # the 24 Dec 2026 round (add --plan to look first)
  python3 additions-fetch.py --list            # the items and where their files go

Files go to /mnt/workbench/staging/<item folder> (below). Kiwix books come from Kiwix's public mirrors and are
checked against their built-in checksum; archive.org files against archive.org's MD5; every other file against its
Content-Length and, for PDFs, the %PDF header. robots.txt is checked on every host (RFC 9309), and requests to one
host are spaced 3 seconds apart, or by the host's own Crawl-delay if that is longer. Sources that keep scripts out (robots.txt, a refusal, or a certificate outside the
standard trust list) are listed at the end with their links: download those in your browser and this script copies
them from C:\Alexandria\Downloads (or your Windows Downloads folder) into place.

Nothing here is deleted, and MANIFEST.sha256 is not touched: new files are listed in
/mnt/workbench/work/additions/new-files.txt for additions-push.sh. Material that still has to be built into something
(folders below that start with work/) goes to the workbench's work folder and is never listed for the push; nor is the
eCFR XML, which only feeds acquire/law/law_zim.py.
"""
import argparse, hashlib, html, os, re, shutil, subprocess, sys, time, urllib.error, urllib.parse
import urllib.request, urllib.robotparser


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

STAGING = _ALX_STAGING
WORK = _ALX_WORKBENCH + "/work/additions"
DOWNLOADS = [_ALX_DELIVERY + "/Downloads", _ALX_WIN_HOME + "/Downloads"]   # checked in this order
UA = "Alexandria-offline-library/1.0 (household reference archive)"
GAP = 3.0
KIWIX = "https://download.kiwix.org/zim/"
# download.kiwix.org's robots.txt keeps scripts out; Kiwix's public mirrors carry the same files. Tried in order;
# the first whose robots.txt allows the folder and that lists a matching book is used.
KIWIX_MIRRORS = ["https://mirrors.dotsrc.org/kiwix/zim/", "https://ftp.fau.de/kiwix/zim/",
                 "https://mirror.accum.se/mirror/kiwix.org/zim/", "https://cdimage.debian.org/mirror/kiwix.org/zim/",
                 KIWIX]

FAA = "https://www.faa.gov/"
RB = "https://robinsonstrapistorprod.blob.core.windows.net/uploads/assets/"

# id: (folder under staging, [sources])
# source kinds:
#   ("url", url, filename or None)
#   ("kiwix", dir, regex)                newest matching ZIM in that Kiwix folder, sha256-checked
#   ("harvest", page, regex, pick, fallback_urls)   links found on a page at run time; pick = "all" | "current"
#   ("ia", item, [file names])           Internet Archive item files
#   ("mirror", url[, levels])            a small website, copied with wget (robots.txt honored); levels: how many links
#                                        deep to follow, "inf" for a book whose pages are chained by "next page" links
#   ("catalog", [index pages], regex)    each publication page linked from the index pages (regex on the link), then the
#                                        first PDF that page links to; a page with no PDF is counted and passed over
#   ("manual", page, [glob patterns], note)   download by hand; copied from Downloads by name
ITEMS = {
  "armypubs":     ("reference/armypubs", [("kiwix", "zimit", r"^armypubs_en_.*\.zim$")]),
  "msf":          ("medical/msf", [
      ("url", "https://medicalguidelines.msf.org/sites/default/files/2026-05/guideline-170-en.pdf", "MSF-Clinical-guidelines.pdf"),
      ("url", "https://medicalguidelines.msf.org/sites/default/files/pdf/guideline-339-en.pdf", "MSF-Essential-drugs.pdf"),
      ("url", "https://medicalguidelines.msf.org/sites/default/files/pdf/guideline-449-en.pdf", "MSF-Essential-obstetric-and-newborn-care.pdf"),
      ("url", "https://medicalguidelines.msf.org/sites/default/files/2022-06/Public_health_engineering_2010.pdf", "MSF-Public-health-engineering-2010.pdf"),
      ("url", "https://medicalguidelines.msf.org/sites/default/files/pdf/guideline-800-en.pdf", "MSF-Management-of-a-cholera-epidemic.pdf"),
      ("url", "https://medicalguidelines.msf.org/sites/default/files/2026-05/Measles_2025_EN.pdf", "MSF-Management-of-a-measles-epidemic-2025.pdf"),
      ("url", "https://medicalguidelines.msf.org/sites/default/files/2025-06/Tuberculosis%202025_EN.pdf", "MSF-Tuberculosis-2025.pdf")]),
  "fas-milmed":   ("medical/fas-military-medicine", [("kiwix", "zimit", r"^irp\.fas\.org_en_military-medicine_.*\.zim$")]),
  "cdc-travel":   ("medical/cdc-travel", [("kiwix", "zimit", r"^wwwnc\.cdc\.gov_en_.*\.zim$")]),
  "nhs-meds":     ("medical/nhs-medicines", [("kiwix", "zimit", r"^nhs\.uk_en_medicines.*\.zim$")]),
  "pfa":          ("medical/psychological-first-aid", [
      ("url", "https://psychiatry.uw.edu/wp-content/uploads/2020/04/2.-NCTSN-pfa_field_operations_guide.pdf", "Psychological-First-Aid-Field-Operations-Guide-2nd-ed.pdf")]),
  "usace":        ("reference/usar", [
      ("url", "https://firemarshal.ks.gov/DocumentCenter/View/189/US-Army-Corps-of-Engineers-Field-Operations-Guide---05-2022-PDF", "USACE-USandR-Field-Operations-Guide-2022-05.pdf"),
      ("url", "https://firemarshal.ks.gov/DocumentCenter/View/190/US-Army-Corps-of-Engineers-Shoring-Operations-Guide---10-2021-PDF", "USACE-USandR-Shoring-Operations-Guide-2021-10.pdf")]),
  "fema-p530":    ("reference/earthquake", [
      ("manual", "https://www.fema.gov/sites/default/files/2020-08/fema_earthquakes_fema-p-530-earthquake-safety-at-home-march-2020.pdf",
       ["fema_earthquakes_fema-p-530*.pdf", "*P-530*.pdf", "fema-530*.pdf", "fema530*.pdf"], "FEMA P-530, Earthquake Safety at Home: www.fema.gov refuses scripts")]),

  "fema-woodgas": ("reference/energy/wood-gas", [
      ("first", ["https://www.osti.gov/servlets/purl/6054362", "https://apps.dtic.mil/sti/pdfs/ADA208249.pdf",
                 "https://www.driveonwood.com/static/media/uploads/pdf/fema_plans.pdf"],
       "FEMA-Simplified-Wood-Gas-Generator-1989.pdf")]),
  "faa-amt":      ("reference/aviation/faa", [
      ("url", FAA + "regulations_policies/handbooks_manuals/aviation/amtg_handbook.pdf", "FAA-H-8083-30B-AMT-General.pdf"),
      ("url", FAA + "regulations_policies/handbooks_manuals/aviation/FAA-H-8083-31B_Aviation_Maintenance_Technician_Handbook.pdf", "FAA-H-8083-31B-AMT-Airframe.pdf"),
      ("url", FAA + "regulations_policies/handbooks_manuals/aviation/amt_powerplant_handbook.pdf", "FAA-H-8083-32B-AMT-Powerplant.pdf")]),
  "faa-wx":       ("reference/aviation/faa", [
      ("url", FAA + "sites/faa.gov/files/FAA-H-8083-28B.pdf", "FAA-H-8083-28B-Aviation-Weather-Handbook.pdf")]),
  "faa-flying":   ("reference/aviation/faa", [
      ("url", FAA + "sites/faa.gov/files/regulations_policies/handbooks_manuals/aviation/airplane_handbook/00_afh_full.pdf", "FAA-H-8083-3C-Airplane-Flying-Handbook.pdf"),
      ("url", FAA + "regulations_policies/handbooks_manuals/aviation/AFH_Addendum_%28MOSAIC%29.pdf", "FAA-H-8083-3C-Airplane-Flying-Handbook-Addendum-MOSAIC.pdf"),
      ("url", FAA + "sites/faa.gov/files/regulations_policies/handbooks_manuals/aviation/helicopter_flying_handbook/helicopter_flying_handbook.pdf", "FAA-H-8083-21-Helicopter-Flying-Handbook.pdf"),
      ("url", FAA + "regulations_policies/handbooks_manuals/aviation/faa-h-8083-25c.pdf", "FAA-H-8083-25C-Pilots-Handbook-of-Aeronautical-Knowledge.pdf"),
      ("url", FAA + "regulations_policies/handbooks_manuals/aviation/PHAK_Addendum_%28MOSAIC%29.pdf", "FAA-H-8083-25C-PHAK-Addendum-MOSAIC.pdf"),
      ("url", FAA + "sites/faa.gov/files/regulations_policies/handbooks_manuals/aviation/FAA-H-8083-1.pdf", "FAA-H-8083-1B-Weight-and-Balance-Handbook.pdf"),
      ("url", FAA + "regulations_policies/handbooks_manuals/aviation/Weight_Balance_HB_Addendum_%28MOSAIC%29.pdf", "FAA-H-8083-1B-Weight-and-Balance-Addendum-MOSAIC.pdf"),
      ("url", FAA + "sites/faa.gov/files/regulations_policies/handbooks_manuals/aviation/FAA-H-8083-15B.pdf", "FAA-H-8083-15B-Instrument-Flying-Handbook.pdf"),
      ("url", FAA + "sites/faa.gov/files/regulations_policies/handbooks_manuals/aviation/ifh_addendum.pdf", "FAA-H-8083-15B-Instrument-Flying-Addendum-A.pdf"),
      ("url", FAA + "sites/faa.gov/files/regulations_policies/handbooks_manuals/aviation/ifh_addendum_b.pdf", "FAA-H-8083-15B-Instrument-Flying-Addendum-B.pdf"),
      ("harvest-manual", FAA + "air_traffic/flight_info/aeronav/digital_products/aero_guide",
       r"https://aeronav\.faa\.gov/user_guide/cug-complete_(\d{8})\.pdf", "current",
       ["https://aeronav.faa.gov/user_guide/cug-complete_20260709.pdf"], ["cug-complete*.pdf"],
       "FAA Chart User's Guide: aeronav.faa.gov's robots.txt keeps scripts out")]),
  "boating":      ("reference/navigation", [
      ("url", "https://nauticalcharts.noaa.gov/publications/coast-pilot/files/cp10/CPB10_WEB.pdf", "US-Coast-Pilot-10-Oregon-Washington-Hawaii.pdf"),
      ("manual", "https://webarchive.library.unt.edu/web/20121030100950/http://www.uscg.mil/directives/cim/16000-16999/CIM_16114_5C.pdf",
       ["CIM_16114_5C*.pdf", "*16114*5C*.pdf", "*Boat*Crew*Seamanship*.pdf"],
       "USCG Boat Crew Seamanship Manual: the web archive sends scripts a holding page, not the PDF"),
      ("manual", "https://msi.nga.mil/Publications/APN", ["*Pub*9*.pdf", "*American*Practical*Navigator*.pdf", "*Bowditch*.pdf"],
       "Bowditch, Pub. 9, Volume 1 (the text; you have Volume 2, the tables): NGA's site blocks scripts",
       [r"vol(ume)?[ _.-]*(1|i)(?![0-9iv])|pub[ _.-]*9[ _.-]*v(ol)?[ _.-]*1(?!\d)"])]),
  "navrules":     ("reference/navigation", [
      ("manual", "https://www.navcen.uscg.gov/navigation-rules-amalgamated", ["navrules*.pdf", "*Navigation*Rules*.pdf", "*Amalgamated*.pdf"],
       "USCG Navigation Rules handbook, the full one (yours is the 4-page abbreviated guide): navcen.uscg.gov blocks scripts",
       [r"^(?!abbreviated).*(navrules|navigation.?rules|amalgamated|16672)"])]),
  "fundamentals": ("reference/fundamentals/neets", [
      ("ia", "NEETSModules", None)]),
  "wood":         ("reference/wood", [
      ("manual", "https://www.fpl.fs.usda.gov/products/publications/specific_pub.php?posting_id=95155", ["fpl_gtr282*.pdf", "*Wood*Handbook*.pdf", "fpl_gtr190*.pdf"],
       "Wood Handbook: the Forest Products Lab blocks scripts")]),
  "lowtech":      ("reference/lowtech-magazine", [("kiwix", "zimit", r"^solar\.lowtechmagazine\.com_.*\.zim$")]),
  "cooking":      ("reference/cooking", [("kiwix", "zimit", r"^foss\.cooking_.*\.zim$"),
                                         ("kiwix", "zimit", r"^publicdomainrecipes\.com_.*\.zim$")]),
  "phet":         ("reference/phet", [("kiwix", "phet", r"^phet_en_all_.*\.zim$")]),
  "robinson-poh": ("reference/aviation/robinson", [
      ("harvest", "https://www.robinsonheli.com/publications",
       r"https://robinsonstrapistorprod\.blob\.core\.windows\.net/uploads/assets/(?:r22|r44|r44ii|r44_cadet|r66)_poh_full_book[^\"' <>]*\.pdf|https://robinsonstrapistorprod\.blob\.core\.windows\.net/uploads/assets/SN_[^\"' <>]*\.pdf",
       "all",
       [RB + "r22_poh_full_book_b79e920713.pdf", RB + "r44_poh_full_book_562b42362c.pdf", RB + "r44ii_poh_full_book_0586eefd22.pdf",
        RB + "r44_cadet_poh_full_book_86d74ecdd8.pdf", RB + "r66_poh_full_book_rev_e4398f06e3.pdf",
        RB + "SN_11_July_2025_36d68b4576.pdf", RB + "SN_32_July_2025_af72f54e5a.pdf", RB + "SN_41_July_2025_81e205e13f.pdf"])]),
  "robinson-mm":  ("reference/aviation/robinson", [
      ("harvest", "https://www.robinsonheli.com/publications",
       r"https://robinsonstrapistorprod\.blob\.core\.windows\.net/uploads/assets/(?:r22_mm_full_book|R44_MM_[^\"' <>]*Full_Book|r66_mm_full_book)[^\"' <>]*\.pdf",
       "all",
       [RB + "r22_mm_full_book_8d63cb3039.pdf", RB + "R44_MM_OCT_2026_Full_Book_File_8da9629241.pdf", RB + "r66_mm_full_book_d79c550ef0.pdf"])]),
  "sectional":    ("maps/aviation", [
      ("harvest-manual", FAA + "air_traffic/flight_info/aeronav/digital_products/vfr/",
       r"https://aeronav\.faa\.gov/visual/(\d\d-\d\d-\d{4})/(?:sectional-files/Seattle\.zip|tac-files/Seattle_TAC\.zip|PDFs/Seattle\.pdf|PDFs/Seattle_TAC\.pdf)",
       "current",
       ["https://aeronav.faa.gov/visual/10-29-2026/sectional-files/Seattle.zip", "https://aeronav.faa.gov/visual/10-29-2026/PDFs/Seattle.pdf",
        "https://aeronav.faa.gov/visual/10-29-2026/tac-files/Seattle_TAC.zip", "https://aeronav.faa.gov/visual/10-29-2026/PDFs/Seattle_TAC.pdf"],
       ["Seattle*.zip", "Seattle*.pdf"],
       "Seattle sectional and terminal-area charts, each as PDF and as GeoTIFF zip: aeronav.faa.gov's robots.txt keeps scripts out",
       [r"^seattle( \(\d+\))?\.zip$", r"^seattle_tac.*\.zip$", r"^seattle( \(\d+\))?\.pdf$", r"^seattle_tac.*\.pdf$"])]),
  # ---- 8 Nov: the map's step 1 beyond Washington (Oregon, Idaho, Montana)
  "nw-osm":       ("maps", [
      ("url-or-manual", "https://download.geofabrik.de/north-america/us/%s-latest.osm.pbf" % st, None,
       ["%s-*.osm.pbf" % st], "OpenStreetMap, %s (Geofabrik)" % st.capitalize()) for st in ("washington", "oregon", "idaho", "montana")]),
      # Washington too: the four files must be from the same day, or streets-build.sh's merge holds two versions of
      # the same border roads and Planetiler stops ("Nodes must be sorted ascending by ID")
  "nw-enc":       ("maps", [
      ("url-or-manual", "https://charts.noaa.gov/ENCs/OR_ENCs.zip", None, ["OR_ENCs*.zip"], "NOAA electronic charts, Oregon")]),
  "nw-sectionals": ("maps/aviation", [
      ("harvest-manual", FAA + "air_traffic/flight_info/aeronav/digital_products/vfr/",
       r"https://aeronav\.faa\.gov/visual/(\d\d-\d\d-\d{4})/sectional-files/(?:Klamath_Falls|Great_Falls|Billings|Salt_Lake_City)\.zip",
       "current",
       ["https://aeronav.faa.gov/visual/10-29-2026/sectional-files/%s.zip" % c for c in ("Klamath_Falls", "Great_Falls", "Billings", "Salt_Lake_City")],
       ["Klamath_Falls*.zip", "Great_Falls*.zip", "Billings*.zip", "Salt_Lake_City*.zip"],
       "Klamath Falls, Great Falls, Billings and Salt Lake City sectionals (GeoTIFF zips): aeronav.faa.gov's robots.txt keeps scripts out",
       [r"^klamath_falls.*\.zip$", r"^great_falls.*\.zip$", r"^billings.*\.zip$", r"^salt_lake_city.*\.zip$"])]),
  "chartsupp":    ("maps/aviation", [
      ("harvest-manual", FAA + "air_traffic/flight_info/aeronav/digital_products/dafd/",
       r"https://aeronav\.faa\.gov/Upload_313-d/supplements/CS_NW_(\d{8})\.pdf", "current",
       ["https://aeronav.faa.gov/Upload_313-d/supplements/CS_NW_20261029.pdf"], ["CS_NW_*.pdf"],
       "Chart Supplement, Northwest: aeronav.faa.gov's robots.txt keeps scripts out")]),
  "aviation-se":  ("reference/aviation", [("kiwix", "stack_exchange", r"^aviation\.stackexchange\.com_en_all_.*\.zim$")]),


  "seehowitflies": ("reference/aviation/see-how-it-flies", [("mirror", "https://www.av8n.com/how/")]),
  "mil-flight":   ("reference/aviation/military", [
      ("manual", "https://irp.fas.org/doddir/army/tc3-04-4.pdf", ["tc3-04-4*.pdf", "*TC*3-04*4*.pdf"],
       "Army TC 3-04.4 Fundamentals of Flight: irp.fas.org sends scripts a holding page, not the PDF")]),
      # the Navy's CNATRA P-480 series: moved behind a military ID login, no longer public (Dec 2026)
  # ---- 24 Dec 2026: round two
  "doe-hb":       ("reference/fundamentals/doe", [
      ("url", "https://www.energy.gov/sites/default/files/2026-04/DOE-HDBK-%d-%d%sVOL%d.pdf" % (n, y, "-" if n == 1013 else "_", v), None)
      for n, y, vols in ((1011, 92, 4), (1012, 92, 3), (1013, 92, 2), (1014, 92, 2), (1015, 93, 2), (1016, 93, 2),
                         (1017, 93, 2), (1018, 93, 2), (1019, 93, 2)) for v in range(1, vols + 1)]
      + [("url", "https://www.energy.gov/sites/default/files/2026-04/DOE-HDBK-1010-92.pdf", None)]),
  "sare":         ("food/sare", [
      ("url", "https://www.sare.org/wp-content/uploads/Building-Soils-for-Better-Crops.pdf", None),
      ("url", "https://www.sare.org/wp-content/uploads/Managing-Cover-Crops-Profitably.pdf", None)]),
  "wa-cascadia":  ("security/cascadia", [
      ("harvest", "https://mil.wa.gov/plans",
       r"https://mil\.wa\.gov/asset/[0-9a-f]+/(?:CIA[-_][^\"'<> ]*|FEMA-Region-X-CSZ[^\"'<> ]*|Catastrophic-Incident-Planning[^\"'<> ]*|Washington-State-Airport-Seismic[^\"'<> ]*|Resiliency-Assessment)\.pdf",
       "all",
       ["https://mil.wa.gov/asset/" + a for a in (
           "68389c4056387/CIA-Plan.pdf", "68389c40e12bc/CIA-Tab-A-Critical-Transportation.pdf",
           "68389c41827c1/CIA-Tab-B-Mass-Care-Services.pdf", "68389c4212a56/CIA-Tab-C-Infrastructure-Systems.pdf",
           "6a84697ce5fc6/CIA_Tab-D_Public-Health-Healthcare-and-Emergency-Services-FINAL.pdf",
           "68389c42aa11f/CIA-Tab-F-Operational-Coordination.pdf", "68389c434cb0b/CIA-Tab-G-Situational-Assessment.pdf",
           "68389c43d1913/CIA-Tab-H-Logistics-and-Supply-Chain-Management.pdf",
           "68389c446e8ce/CIA-Tab-I-Operational-Communication.pdf",
           "68404ea51bc02/FEMA-Region-X-CSZ-Earthquake-and-Tsunami-Plan.pdf",
           "68404f1608959/Catastrophic-Incident-Planning-Framework-2017.pdf",
           "68404f6c592d5/Washington-State-Airport-Seismic-Resilience-Project-2021.pdf",
           "68404f48d9171/Resiliency-Assessment.pdf")])]),
  "cawst":        ("water/cawst", [
      ("url", "https://assets-global.echocommunity.org/books/431bc155-e633-4786-a6ff-7bc2a17fd1f0/en/en_biosand-filter-co_screen.pdf",
       "CAWST-Biosand-Filter-Construction-Manual.pdf"),
      ("url", "https://www.ctahr.hawaii.edu/hawaiirain/Library/Guides&Manuals/CAWST%20files/Biosand%20Filter%20Manual_Version%2010_Sep%2009%5B1%5D.pdf",
       "CAWST-Biosand-Filter-Manual-2009.pdf"),
      ("manual", "https://washresources.cawst.org/en/resources/e1a8a28f/household-water-treatment-and-safe-storage-fact-sheets",
       ["*Household*Water*Treatment*.pdf", "*HWTS*.pdf"],
       "CAWST household water treatment fact sheets (choose English, PDF): the file link is only made in a browser")]),
  "fao":          ("food/fao", [
      ("url", "https://www.fao.org/4/i0959e/i0959e00.pdf", "FAO-On-farm-post-harvest-management-of-food-grains-2009.pdf"),
      ("url", "https://www.fao.org/4/i2469e/i2469e00.pdf", "FAO-Small-animals-for-small-farms-2011.pdf"),
      ("url", "https://www.fao.org/3/bp072e/bp072e.pdf", "FAO-Better-Farming-36-Raising-rabbits-1.pdf"),
      ("url", "https://www.fao.org/4/i2433e/i2433e00.pdf", "FAO-Rural-structures-in-the-tropics.pdf")]
      + [("url", "https://www.fao.org/docrep/pdf/011/t1265e/t%de.pdf" % n, "FAO-Small-scale-dairy-farming-manual-vol-%d.pdf" % v)
         for v, n in enumerate((1265, 1270, 1275, 1280, 1285, 1290), 1)]
      + [("mirror", "https://www.fao.org/4/x0209e/x0209e00.htm"), ("mirror", "https://www.fao.org/4/x5039e/x5039e00.htm"),
         ("mirror", "https://www.fao.org/4/x5082e/x5082e00.htm"), ("mirror", "https://www.fao.org/4/t0690e/t0690e00.htm")]),
  "osu":          ("food/osu-extension", [
      ("url", "https://extension.oregonstate.edu/sites/default/files/catalog/auto/EC871.pdf", "EC871-Vegetable-Gardening-in-Oregon.pdf"),
      ("url", "https://extension.oregonstate.edu/sites/default/files/documents/lommena/pnw-590-fire-resistant-plants-compressed.pdf",
       "PNW590-Fire-resistant-Plants-for-Home-Landscapes.pdf"),
      ("url", "https://extension.oregonstate.edu/sites/default/files/documents/em9032.pdf", "EM9032-Educators-Guide-to-Vegetable-Gardening.pdf"),
      ("catalog", ["https://extension.oregonstate.edu/" + p for p in (
          "mfp/publications", "crop-production/fruit-trees", "gardening/vegetables", "crop-production/soil",
          "animals-livestock/poultry-rabbits", "animals-livestock/sheep-goats", "water/residential-water",
          "forests/fire", "forests/health-management")],
       r"^/(?:catalog/|food/preservation/.)")]),
  "tides":        ("reference/navigation/tides-2027", [
      ("url", "https://tidesandcurrents.noaa.gov/annual-tide-tables-pdf/pdfservlet?stationId=%s&year=2027&clock=12hour"
              "&datum=MLLW&timezone=LST_LDT" % s, "Tides-2027-%s.pdf" % n)
      for s, n in (("9447130", "Seattle"), ("9447659", "Everett"), ("9444900", "Port-Townsend"), ("9446484", "Tacoma"),
                   ("9445958", "Bremerton"), ("9449880", "Friday-Harbor"), ("9444090", "Port-Angeles"),
                   ("9449424", "Cherry-Point"))]),
  "tcds":         ("reference/aviation/type-certificates", [
      ("harvest", "https://resources.univair.com/docs/tcds-for-cessna",
       r"https://dyzz9obi78pm5\.cloudfront\.net/app/image/id/[0-9a-f]+/n/[^\"' <>]+\.pdf", "all", []),
      ("harvest", "https://resources.univair.com/docs/tcds-for-piper",
       r"https://dyzz9obi78pm5\.cloudfront\.net/app/image/id/[0-9a-f]+/n/[^\"' <>]+\.pdf", "all", []),
      ("manual", "https://drs.faa.gov/browse/TCDSMODEL/doctypeDetails", ["2A13*.pdf", "H10WE*.pdf", "H11NM*.pdf", "R00015LA*.pdf", "H2SW*.pdf"],
       "FAA data sheets for the Piper PA-28 (2A13), Robinson R22 (H10WE), R44 (H11NM), R66 (R00015LA) and Bell 206 (H2SW): "
       "the FAA's site needs a browser. Name each file by its number", [r"^2a13", r"^h10we", r"^h11nm", r"^r00015la", r"^h2sw"])]),
  "aopa-asi":     ("reference/aviation/aopa", [
      ("url", "https://www.aopa.org/-/media/Files/AOPA/Home/Pilot%%20Resources/ASI/Safety%%20Advisors/sa%d.pdf" % n, "AOPA-Safety-Advisor-%d.pdf" % n)
      for n in (14, 15, 24, 26)]),

  "cfr14":        ("reference", [
      ("url", "https://www.govinfo.gov/bulkdata/ECFR/title-14/ECFR-title14.xml", None)]),
  "factbook":     ("work/factbook", [
      ("url", "https://codeload.github.com/factbook/factbook.json/zip/refs/heads/master", "factbook-json.zip")]),
  "wa-hazards":   ("work/hazards", [
      ("manual", "https://fortress.wa.gov/dnr/geologydata/publications/data_download/ger_portal_%s.zip" % n,
       ["ger_portal_%s*.zip" % n], "WA DNR hazard map data, %s: the site's robots.txt keeps scripts out" % n.replace("_", " "))
      for n in ("tsunami_hazard", "landslide_database", "ground_response", "volcano_hazards", "earthquakes_faults")]),
  "statpearls":   ("work/statpearls", [
      ("manual", "https://ftp.ncbi.nlm.nih.gov/pub/litarch/3d/12/statpearls_NBK430685.tar.gz", ["statpearls_NBK430685*.tar.gz"],
       "StatPearls, the publisher's archive at NCBI: its robots.txt keeps scripts out")]),
  # instead of StoryWeaver, which has no bulk download: not part of round2, ask for it by name (about 11 GB)
  "bookdash":     ("reference/bookdash", [("kiwix", "zimit", r"^booksdash_en_all_.*\.zim$")]),
}
ROUND2 = ["sare", "doe-hb", "wa-cascadia", "cawst", "fao", "osu", "tides", "tcds", "aopa-asi", "mil-flight", "cfr14",
          "factbook", "statpearls", "wa-hazards"]
ORDER = ["msf", "pfa", "usace", "fema-p530", "fema-woodgas", "faa-wx", "faa-amt", "faa-flying", "boating", "navrules", "wood",
         "fundamentals", "robinson-poh", "robinson-mm", "mil-flight", "sectional", "chartsupp", "nw-osm", "nw-enc", "nw-sectionals", "seehowitflies",
         "fas-milmed", "cdc-travel", "nhs-meds", "cooking", "phet", "lowtech", "aviation-se", "armypubs"]
ORDER += [i for i in ROUND2 if i not in ORDER] + ["bookdash"]


def dest_of(folder):
    """work/... is on the workbench, outside staging; everything else is in staging."""
    return os.path.join(_ALX_WORKBENCH if folder.startswith("work/") else STAGING, folder)


def for_pi(rel):
    """Is this file (path from staging) one additions-push.sh should copy?"""
    return not rel.startswith("..") and not re.fullmatch(r"reference/ECFR-title\d+\.xml", rel)

# ------------------------------------------------------------------------------------------------ http
_last, _robots = {}, {}
KNOWN_SIZE = {}
ALTS = {}          # url -> other copies of the same file, tried in turn if it fails (archive.org's storage servers)


def host(u):
    return urllib.parse.urlsplit(u).netloc.lower()


def allowed(u):
    h = host(u)
    if h not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        rp.set_url("%s://%s/robots.txt" % (urllib.parse.urlsplit(u).scheme, h))
        try:
            req = urllib.request.Request(rp.url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                rp.parse(r.read().decode("utf-8", "replace").splitlines())
        except urllib.error.HTTPError as e:
            # RFC 9309: a 4xx answer means there are no rules; a 5xx answer means keep out for now
            rp.parse(["User-agent: *", "Disallow: /"] if e.code >= 500 else [])
        except Exception:
            rp.parse(["User-agent: *", "Disallow: /"])   # robots.txt unreachable: keep out for now (RFC 9309)
        _robots[h] = rp
    return _robots[h].can_fetch(UA, u)


def wait(u):
    h = host(u)
    rp = _robots.get(h)
    d = max(GAP, float((rp.crawl_delay(UA) if rp else 0) or 0)) - (time.time() - _last.get(h, 0))
    if d > 0:
        time.sleep(d)
    _last[h] = time.time()


def opener(u, method="GET", headers=None):
    wait(u)
    req = urllib.request.Request(u, method=method, headers=dict({"User-Agent": UA}, **(headers or {})))
    return urllib.request.urlopen(req, timeout=120)


def page(u):
    with opener(u) as r:
        return r.read().decode("utf-8", "replace")


def head_size(u):
    try:
        with opener(u, "HEAD") as r:
            return int(r.headers.get("Content-Length") or 0), r.geturl()
    except urllib.error.HTTPError as e:
        if e.code in (400, 403, 404, 405, 500, 501, 502, 503):   # some servers refuse HEAD; ask for one byte instead
            try:
                with opener(u, headers={"Range": "bytes=0-0"}) as r:
                    cr = r.headers.get("Content-Range", "")
                    return (int(cr.rsplit("/", 1)[-1]) if cr.rsplit("/", 1)[-1].isdigit() else 0), r.geturl()
            except Exception:
                pass
        raise


# ------------------------------------------------------------------------------------------------ resolving
def name_from(u, given=None, cd=None):
    if given:
        return given
    if cd:
        m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)', cd)
        if m:
            return urllib.parse.unquote(m.group(1)).strip()
    return urllib.parse.unquote(u.rsplit("/", 1)[-1].split("?")[0]) or "download"


def resolve(item):
    """-> list of (kind, url, filename, sha256_url or None); manual entries -> ("manual", page, patterns, note)."""
    folder, sources = ITEMS[item]
    out = []
    for s in sources:
        kind = s[0]
        if kind == "url":
            out.append(("file", s[1], name_from(s[1], s[2]), None))
        elif kind == "url-or-manual":                     # fetch it if robots.txt allows; otherwise ask for a browser download
            if allowed(s[1]):
                out.append(("file", s[1], name_from(s[1], s[2]), None))
            else:
                out.append(("manual", s[1], s[3], s[4] + ": its robots.txt keeps scripts out", None))
        elif kind == "kiwix":
            tried, got = [], None
            for m in KIWIX_MIRRORS:
                base = m + s[1] + "/"
                if not allowed(base):
                    tried.append("%s (robots.txt)" % host(base))
                    continue
                try:
                    names = sorted(set(re.findall(r'href="([^"?/]+\.zim)"', page(base))))
                except Exception as e:
                    tried.append("%s (%s)" % (host(base), e))
                    continue
                hits = [n for n in names if re.match(s[2], n)]
                if not hits:
                    tried.append("%s (not listed)" % host(base))
                    continue
                date = lambda n: (re.findall(r"(\d{4}-\d{2})", n) or ["0000-00"])[-1]
                best = max(hits, key=lambda n: (date(n), "nopic" not in n, n))
                got = ("file", base + best, best, "zim")
                break
            out.append(got or ("missing", "%s/ on the Kiwix mirrors (%s)" % (s[1], "; ".join(tried)), s[2], None))
        elif kind in ("harvest", "harvest-manual"):
            urls = []
            if allowed(s[1]):
                try:
                    urls = sorted(set(html.unescape(m.group(0)) for m in re.finditer(s[2], page(s[1]))))
                except Exception as e:
                    print("   (couldn't read %s: %s - using the links known on 7 Nov)" % (s[1], e))
            if not urls:
                urls = list(s[4])
            if s[3] == "current":                         # the newest edition already in effect
                def key(u):
                    m = re.search(s[2], u)
                    d = m.group(1) if m and m.groups() else ""
                    d = d[6:] + d[:2] + d[3:5] if re.match(r"\d\d-\d\d-\d{4}$", d) else d   # MM-DD-YYYY -> YYYYMMDD
                    return d
                today = time.strftime("%Y%m%d")
                dates = sorted({key(u) for u in urls})
                now = [d for d in dates if d and d <= today] or dates[:1]
                urls = [u for u in urls if key(u) == now[-1]]
            if kind == "harvest-manual":                  # the current links, for a browser download
                out.append(("manual", "\n    ".join(urls), s[5], s[6], s[7] if len(s) > 7 else None))
                continue
            for u in urls:
                n = name_from(u)
                m = re.search(s[2], u)
                d = m.group(1) if m and m.groups() else ""
                if d and d not in n:                      # Seattle.zip -> Seattle_10-29-2026.zip
                    stem, ext = os.path.splitext(n)
                    n = "%s_%s%s" % (stem, d, ext)
                out.append(("file", u, n, None))
        elif kind == "first":                             # one file, from the first of these sources that answers
            out.append(("first", s[1], s[2], None))
        elif kind == "ia":
            import json
            meta = json.loads(page("https://archive.org/metadata/%s" % s[1]))
            for f in meta.get("files", []):
                if f.get("name", "").lower().endswith(".pdf") and f.get("source") == "original" and (s[2] is None or f["name"] in s[2]):
                    u = "https://archive.org/download/%s/%s" % (s[1], urllib.parse.quote(f["name"]))
                    q = urllib.parse.quote(f["name"])
                    ALTS[u] = ["https://%s%s/%s" % (meta[k], meta["dir"], q) for k in ("d1", "d2", "server")
                               if meta.get(k) and meta.get("dir")]
                    ALTS[u] = list(dict.fromkeys(ALTS[u]))
                    if str(f.get("size", "")).isdigit():
                        KNOWN_SIZE[u] = int(f["size"])        # archive.org often refuses HEAD; its metadata has the size
                    out.append(("file", u, f["name"].replace("%27", "'"), "md5:" + f["md5"] if f.get("md5") else None))
        elif kind == "mirror":
            out.append(("mirror", s[1], s[2] if len(s) > 2 else 3, None))
        elif kind == "catalog":
            pubs, bare = [], 0
            for ix in s[1]:
                if not allowed(ix):
                    print("   (robots.txt disallows %s)" % ix)
                    continue
                try:
                    links = re.findall(r'href="([^"#?]+)"', page(ix))
                except Exception as e:
                    print("   (couldn't read %s: %s)" % (ix, e))
                    continue
                for l in links:
                    u = urllib.parse.urljoin(ix, html.unescape(l))
                    if host(u) == host(ix) and re.search(s[2], urllib.parse.urlsplit(u).path) and u not in pubs:
                        pubs.append(u)
            print("   reading %d publication pages, about %d minutes" % (len(pubs), len(pubs) * 4 // 60 + 1), flush=True)
            seen = set()
            for u in pubs:
                if not allowed(u):
                    continue
                try:
                    m = re.search(r'href="([^"]+\.pdf)(?:\?[^"]*)?"', page(u), re.I)
                except Exception as e:
                    print("   (couldn't read %s: %s)" % (u, e))
                    continue
                if not m:
                    bare += 1
                    continue
                pdf = urllib.parse.urljoin(u, html.unescape(m.group(1)))
                if pdf not in seen and host(pdf) == host(u):
                    seen.add(pdf)                         # named after its page, which says what it is; the PDF often doesn't
                    out.append(("file", pdf.replace(" ", "%20"), u.rstrip("/").rsplit("/", 1)[-1] + ".pdf", None))
            if bare:
                print("   (%d publications are web pages with no PDF, passed over)" % bare)
        elif kind == "manual":
            out.append(("manual", s[1], s[2], s[3], s[4] if len(s) > 4 else None))
    return folder, out


# ------------------------------------------------------------------------------------------------ fetching
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(8 << 20), b""):
            h.update(b)
    return h.hexdigest()


def fetch(url, dest, sha_url=None):
    if not allowed(url):
        return "robots.txt disallows it"
    part = dest + ".part"
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    for attempt in range(1, 6):
        have = os.path.getsize(part) if os.path.exists(part) else 0
        try:
            r = opener(url, headers={"Range": "bytes=%d-" % have} if have else None)
        except urllib.error.HTTPError as e:
            if e.code == 416 and have:
                break
            if e.code in (404, 410):
                return "not found (HTTP %d)" % e.code
            print("   HTTP %d, try %d of 5" % (e.code, attempt))
            time.sleep(30)
            continue
        except Exception as e:
            print("   %s, try %d of 5" % (e, attempt))
            time.sleep(30)
            continue
        total = None
        if r.status == 206:
            t = r.headers.get("Content-Range", "").rsplit("/", 1)[-1]
            total = int(t) if t.isdigit() else None
        else:
            have = 0
            cl = r.headers.get("Content-Length")
            total = int(cl) if cl and cl.isdigit() else None
        last = time.time()
        try:
            with open(part, "ab" if have else "wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
                    if time.time() - last > 30:
                        last = time.time()
                        got = os.path.getsize(part)
                        print("   %.1f of %s MB" % (got / 1e6, ("%.0f" % (total / 1e6)) if total else "?"), flush=True)
        except Exception as e:
            print("   cut off (%s), try %d of 5" % (e, attempt))
            time.sleep(30)
            continue
        finally:
            r.close()
        if total and os.path.getsize(part) != total:
            print("   got %d of %d bytes, try %d of 5" % (os.path.getsize(part), total, attempt))
            continue
        break
    else:
        return "didn't finish after 5 tries - run again to resume"
    with open(part, "rb") as f:
        head = f.read(8)
    if dest.lower().endswith(".pdf") and not head.startswith(b"%PDF"):
        os.replace(part, dest + ".not-a-pdf")
        return "the server sent something that isn't a PDF (kept as %s.not-a-pdf)" % os.path.basename(dest)
    if sha_url == "zim":
        ok = zim_ok(part)
        if ok is False:
            os.replace(part, dest + ".bad-checksum")
            return "the book's built-in checksum didn't match (kept as .bad-checksum; run again to download afresh)"
        if ok is None:
            print("   (libzim isn't installed here, so the book's checksum wasn't checked: pip install libzim)")
    elif sha_url and sha_url.startswith("md5:"):
        h = hashlib.md5()
        with open(part, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
        if h.hexdigest() != sha_url[4:].lower():
            os.replace(part, dest + ".bad-checksum")
            return "MD5 didn't match archive.org's (kept as .bad-checksum; run again to download afresh)"
    elif sha_url:
        try:
            want = page(sha_url).split()[0].strip().lower()
        except Exception as e:
            return "couldn't read the published checksum (%s) - file kept as .part" % e
        if sha256(part) != want:
            os.replace(part, dest + ".bad-checksum")
            return "checksum didn't match (kept as .bad-checksum; run again to download afresh)"
    os.replace(part, dest)
    return None


def zim_ok(path):
    """A ZIM file carries an MD5 of itself; libzim checks it. True / False / None (can't check)."""
    try:
        from libzim.reader import Archive
    except ImportError:
        return None
    try:
        a = Archive(path)
        return bool(a.check()) if hasattr(a, "check") else None
    except Exception:
        return False


def mirror(url, dest, levels=3):
    if not shutil.which("wget"):
        return "wget isn't installed (sudo apt install wget)"
    if not allowed(url):
        return "robots.txt disallows it"
    os.makedirs(dest, exist_ok=True)
    # the pages link to www.av8n.com and load their pictures from av8n.com: allow both, and only those
    dom = host(url)
    doms = ",".join(sorted({dom, dom[4:] if dom.startswith("www.") else "www." + dom}))
    rc = subprocess.call(["wget", "--recursive", "--no-parent", "--level=%s" % levels, "--page-requisites", "--convert-links",
                          "--span-hosts", "--domains=" + doms,
                          "--adjust-extension", "--no-host-directories", "--cut-dirs=0", "-e", "robots=on",
                          "--wait=2", "--random-wait", "--user-agent=" + UA, "--quiet", "--show-progress",
                          "--directory-prefix", dest, url])
    return None if rc in (0, 8) else "wget stopped with code %d" % rc      # 8 = some pages missing on the server


def globlike(pat, name):
    return re.fullmatch(pat.replace(".", r"\.").replace("*", ".*"), name, re.I) is not None


def manual(patterns, dest_dir, dry=False):
    found = []
    for pat in patterns:
        for root in DOWNLOADS + [os.path.join(WORK, "inbox")]:
            if os.path.isdir(root):
                found += [os.path.join(root, f) for f in os.listdir(root) if globlike(pat, f)]
    if dry:
        return sorted(set(found))
    copied = []
    for src in sorted(set(found)):
        dst = os.path.join(dest_dir, os.path.basename(src))
        if os.path.exists(dst) and os.path.getsize(dst) == os.path.getsize(src):
            copied.append(dst)
            continue
        with open(src, "rb") as f:
            magic = f.read(5)
            head = magic + f.read(27)
        if not (magic.startswith(b"%PDF") or (src.lower().endswith(".tar.gz") and magic.startswith(b"\x1f\x8b")) or (src.lower().endswith(".zip") and magic.startswith(b"PK\x03\x04"))
                or (src.lower().endswith(".osm.pbf") and b"OSMHeader" in head)):
            print("   %s isn't a PDF, zip, tar.gz or OpenStreetMap file - skipped" % src)
            continue
        os.makedirs(dest_dir, exist_ok=True)
        shutil.copy2(src, dst)
        copied.append(dst)
    return copied


# ------------------------------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--report", metavar="FILE", help="also write what happened to each item as JSON (for fetch-queue.py)")
    a = ap.parse_args()
    only = [i for o in a.only.split(",") if o for i in (ROUND2 if o == "round2" else [o])]
    items = [i for i in ORDER if (i in only if only else i != "bookdash")]
    bad = [i for i in only if i not in ITEMS]
    if bad:
        sys.exit("STOP: no item called %s. Items: %s" % (", ".join(bad), ", ".join(ORDER)))
    if a.list:
        for i in items:
            print("  %-14s -> %s%s" % (i, "" if ITEMS[i][0].startswith("work/") else "staging/", ITEMS[i][0]))
        return
    if not os.path.isfile(os.path.join(_ALX_WORKBENCH, ".alexandria-workbench")):
        sys.exit("STOP: the workbench drive isn't mounted at /mnt/workbench")
    os.makedirs(os.path.join(WORK, "inbox"), exist_ok=True)
    free = shutil.disk_usage(STAGING).free
    print("Workbench free: %.1f GB" % (free / 1e9))
    new_list = os.path.join(WORK, "new-files.txt")
    done, problems, manuals, total_plan = [], [], [], 0
    for item in items:
        print("== %s" % item, flush=True)
        try:
            folder, files = resolve(item)
        except Exception as e:
            problems.append((item, "couldn't work out its files: %s" % e))
            print("   !! %s" % problems[-1][1])
            continue
        dest_dir = dest_of(folder)
        for kind, url, fname, sha_url, *rest in files:
            if kind == "blocked":
                problems.append((item, "robots.txt blocks %s" % url))
            elif kind == "missing":
                problems.append((item, "no file matching %s in %s" % (fname, url)))
            elif kind == "manual":
                got = manual(fname, dest_dir, dry=a.plan)
                if got and a.plan:
                    print("   found in Downloads, to copy: %s" % ", ".join(os.path.basename(g) for g in got))
                elif got:
                    print("   copied from Downloads: %s" % ", ".join(os.path.basename(g) for g in got))
                    done += [os.path.relpath(g, STAGING) for g in got]
                must = rest[0] if rest else None
                short = [rx for rx in (must or []) if not any(re.search(rx, os.path.basename(g), re.I) for g in got)]
                if got and not short:
                    continue
                if url:
                    manuals.append((item, sha_url, url))
                else:
                    problems.append((item, "nothing matching %s in the Downloads folders" % ", ".join(fname)))
            elif kind == "first":
                dest = os.path.join(dest_dir, fname)
                if os.path.exists(dest):
                    print("   have  %s" % fname)
                    done.append(os.path.relpath(dest, STAGING))
                    continue
                why = []
                for u in url:
                    if not allowed(u):
                        why.append("%s: robots.txt" % host(u))
                        continue
                    if a.plan:
                        try:
                            size, final = head_size(u)
                        except Exception as e:
                            why.append("%s: %s" % (host(u), e))
                            continue
                        total_plan += size
                        print("   %8.1f MB  %s  (from %s)" % (size / 1e6, fname, host(u)))
                        break
                    print("   fetch %s from %s" % (fname, host(u)), flush=True)
                    err = fetch(u, dest)
                    if not err:
                        done.append(os.path.relpath(dest, STAGING))
                        break
                    why.append("%s: %s" % (host(u), err))
                else:
                    problems.append((item, "%s: no source answered (%s)" % (fname, "; ".join(why))))
                    print("   !! %s" % problems[-1][1])
            elif kind == "mirror":
                if a.plan:
                    print("   %s: a small website copied with wget (a few MB)" % url)
                    continue
                err = mirror(url, dest_dir, fname)
                if err:
                    problems.append((item, err))
                else:
                    for root, _, fs in os.walk(dest_dir):
                        done += [os.path.relpath(os.path.join(root, f), STAGING) for f in fs]
            else:
                dest = os.path.join(dest_dir, fname)
                if os.path.exists(dest):
                    print("   have  %s" % fname)
                    done.append(os.path.relpath(dest, STAGING))
                    continue
                if a.plan:
                    if not allowed(url):
                        problems.append((item, "robots.txt disallows %s" % url))
                        continue
                    if url in KNOWN_SIZE:
                        total_plan += KNOWN_SIZE[url]
                        print("   %8.1f MB  %s" % (KNOWN_SIZE[url] / 1e6, fname))
                        continue
                    try:
                        size, final = head_size(url)
                        total_plan += size
                        print("   %8.1f MB  %s" % (size / 1e6, fname))
                    except Exception as e:
                        problems.append((item, "%s: %s" % (fname, e)))
                        print("   !! %s: %s" % (fname, e))
                    continue
                print("   fetch %s" % fname, flush=True)
                err = fetch(url, dest, sha_url)
                for alt in (ALTS.get(url, []) if err and "checksum" not in err and "MD5" not in err else []):
                    print("   trying another copy at %s" % host(alt), flush=True)
                    err = fetch(alt, dest, sha_url)
                    if not err:
                        break
                if err:
                    problems.append((item, "%s: %s" % (fname, err)))
                    print("   !! %s" % err)
                else:
                    done.append(os.path.relpath(dest, STAGING))
    if a.report:
        import json
        with open(a.report, "w") as f:
            json.dump({i: {"problems": [p for j, p in problems if j == i],
                           "by_hand": [[n, u] for j, n, u in manuals if j == i]} for i in items}, f)
    if a.plan:
        print("\nIn all about %.1f GB to download (Workbench has %.1f GB free)" % (total_plan / 1e9, free / 1e9))
    else:
        done = [d for d in done if for_pi(d)]
        old = set(open(new_list).read().split("\n")) if os.path.exists(new_list) else set()
        with open(new_list, "w") as f:
            f.write("\n".join(sorted((old | set(done)) - {""})) + "\n")
        print("\n%d files for the Pi in place (listed in %s for additions-push.sh)" % (len(set(done)), new_list))
    if manuals:
        print("\nDownload these in your browser (they block scripts), then run this again to copy them in:")
        for item, note, url in manuals:
            print("  - %s\n    %s" % (note, url))
    if problems:
        print("\nProblems (%d):" % len(problems))
        for item, p in problems:
            print("  - %s: %s" % (item, p))
    elif not manuals:
        print("Everything resolved.")


if __name__ == "__main__":
    main()

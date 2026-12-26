"""Alexandria catalog configuration: shelves, which files belong to each item, and public blurbs.

The shelf list artifact is authoritative for WHAT is in the library (items_base.json is exported from it).
This file adds what the interface needs: the 13 interface shelves, the files on disk for each item
(glob patterns relative to the staging root; * also matches across folders), a one-line description
written for a stranger, and the curation (Start here picks, featured collections).
"""
import sitecfg as _S                   # this household's places, names and paths (site.local.env)


# ---- interface shelves (November 2026 design). Home shows them in SHELF_GROUPS, below.
SHELVES = [
    # id, name, (unused since Nov 2026), hint (one line under the name on Home), blurb (the shelf page's lede), icon (svg path data, 24x24 stroke)
    ("med", "Medical", True, "Injury, illness, drugs, and when to worry",
     "Injury, illness, drugs, and when to worry. The first three answer most questions without reading further.",
     '<rect x="3" y="6" width="18" height="13" rx="2"></rect><path d="M12 9.5v6M9 12.5h6"></path>'),
    ("fire", "Fire, rescue and hazmat", True, "ERG, IRPG, incident forms",
     "Hazardous materials, wildland and structure fire, and incident command.",
     '<path d="M12 3c.8 3.4 5 5.6 5 10.2a5 5 0 01-10 0c0-2.4 1.3-4 2.4-5 .3 1.9 1.2 3 2.4 3 0-2.8-.9-5.3.2-8.2z"></path>'),
    ("security", "Security and disasters", True, "Earthquake, flood, wildfire, volcano, nuclear, unrest",
     "What can happen here, how to get ready, and what to do during and after: earthquake, flood, wildfire, volcanoes, "
     "storms, nuclear attack and civil unrest.",
     '<path d="M12 3l7 3v5.5c0 4.4-3 8-7 9.5-4-1.5-7-5.1-7-9.5V6l7-3z"></path><path d="M9 12l2.2 2.2L15.5 10"></path>'),
    ("water", "Water and power", True, "Treating and storing water, solar and off-grid power",
     "Safe water and your own electricity: treating, storing and hauling water, the solar and battery system, "
     "and how to make power off the grid.",
     '<path d="M9 3s4.5 4.8 4.5 7.8a4.5 4.5 0 01-9 0C4.5 7.8 9 3 9 3z"></path><path d="M17.5 11l-3 5h3l-1 5 4-6h-3l1-4z"></path>'),
    ("weather", "Weather", True, "Our stations, local patterns, reading the sky",
     "What's coming and how to read it: readings from our own stations, how weather works here, "
     "and how to read the sky and a barometer when there's no internet.",
     '<path d="M7 18h10.5a3.5 3.5 0 00.4-7 5.5 5.5 0 00-10.6-1.2A4.2 4.2 0 007 18z"></path><path d="M9 21l1-1.5M13 21l1-1.5"></path>'),
    ("land", "Food and land", True, "Growing, canning, livestock",
     "Growing, preserving and raising food. Old bulletins are history; for current canning times use the USDA guide.",
     '<path d="M7 9h10l-1 11H8L7 9z"></path><path d="M9 9V5.5h6V9M6 5.5h12"></path>'),
    ("shop", "Repair and build", True, "Trades, Army manuals, repair guides",
     "Fixing and making things: trade books from before 1930, Army manuals and repair guides.",
     '<path d="M14.7 6.3a4 4 0 00-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 005.4-5.4l-2.6 2.6-2.4-.6-.6-2.4 2.6-2.6z"></path>'),
    ("maps", "Maps and navigation", True, "Aerial photos, topo quads, charts, soils",
     "Aerial imagery, topo quads, street maps for OsmAnd and nautical charts for every Washington water.",
     '<path d="M9 3L3 5.5v15L9 18l6 3 6-2.5v-15L15 6 9 3z"></path><path d="M9 3v15M15 6v15"></path>'),
    ("comms", "Comms and radio", True, "Frequencies, licensing, field guides",
     "Every radio frequency in the library in one place: weather radio, public safety, repeaters, family and marine channels. "
     "The rules, field guides and programming tools are below.",
     '<path d="M12 13v8"></path><circle cx="12" cy="10.5" r="2.5"></circle><path d="M7.5 6a7 7 0 000 9M16.5 6a7 7 0 010 9"></path>'),
    ("core", "General reference", False, "Wikipedia, dictionary, how-to guides",
     "Wikipedia with images, the dictionary, how-to guides and the general Gutenberg shelves.",
     '<path d="M5 4h11a3 3 0 013 3v13H8a3 3 0 01-3-3V4z"></path><path d="M5 17a3 3 0 013-3h11"></path>'),
    ("law", "Law and records", False, "Washington and federal law",
     "Washington law (RCW and WAC), the US Code and core federal regulations, and Gutenberg's law and political science.",
     '<path d="M12 4v16M6 20h12M5 8h14M7 8l-3 6a3 3 0 006 0L7 8zM17 8l-3 6a3 3 0 006 0l-3-6z"></path>'),
    ("learn", "Learning and family", False, "Khan Academy, textbooks, children",
     "Courses and video for every age: Khan Academy, Crash Course, TED, LibreTexts and a children's encyclopedia.",
     '<path d="M3 8l9-4 9 4-9 4-9-4z"></path><path d="M7 10v5c0 1.5 2.2 3 5 3s5-1.5 5-3v-5"></path>'),
    ("lit", "Literature", False, "Fiction, poetry, criticism",
     "Fiction, poetry, criticism and music from Project Gutenberg.",
     '<path d="M4 5h6a2 2 0 012 2v12a2 2 0 00-2-2H4V5zM20 5h-6a2 2 0 00-2 2v12a2 2 0 012-2h6V5z"></path>'),
    ("history", "History", False, "World and American history",
     "World and American history, archaeology and genealogy from Project Gutenberg.",
     '<circle cx="12" cy="12" r="8"></circle><path d="M12 8v4l3 2"></path>'),
]
# Home's four groups (2 Nov 2026). The group's color follows its shelves onto their pages.
SHELF_GROUPS = [
    ("emer", "Emergency", ["med", "fire", "security"]),
    ("home", "Homestead", ["water", "weather", "land", "shop"]),
    ("way", "In The Field", ["maps", "comms"]),
    ("read", "Reference and Reading", ["core", "law", "learn", "lit", "history"]),
]
# Old shelf addresses that now live elsewhere: a page there forwards to the new one.
SHELF_MOVED = {"power": "water"}

# shelf list code -> interface shelf, for items not listed in SHELF_OF below
DEFAULT_SHELF = {"core": "core", "med": "med", "fire": "fire", "land": "land", "shop": "shop",
                 "maps": "maps", "law": "law", "learn": "learn", "lit": "lit"}

SHELF_OF = {
    "gb-c": "history", "gb-d": "history", "gb-e": "history", "gb-f": "history",
    "zimgit-water": "water", "cistern": "water", "rainwater": "water", "waterguides": "water",
    "haulwater": "water", "freeze": "water",
    "energypedia": "water", "solar": "water", "linux": "water", "genset": "water", "image": "water",
    "ham": "comms", "license": "comms", "interop": "comms", "radiotm": "comms", 
    "software": "water", "erg": "fire", "niosh": "fire",
    "wells": "water",
}

# Items that never appear on a shelf (build plumbing, or planned with nothing on disk yet).
# Files that are build plumbing or deliberate duplicates: never listed, never reported as unassigned.
IGNORE = ["**.txt", "**.tsv", "**/SHA256SUMS",
          "medical/hesperian/*/*",   # Hesperian chapter PDFs: the whole books are listed instead
          "medical/dm_spl_release_*.zip", "medical/dailymed*.md5", "medical/dailymed-md5.out",
          # Practical Action: only the PDFs are listed (and go to the Pi); the rest is the package's
          # old-browser page pictures and its own index
          "reference/en-practical_action.zip", "reference/en-practical_action/*",
          "reference/en-practical_action/search/**", "reference/en-practical_action/tmp/**",
          "reference/en-practical_action/**.html", "reference/en-practical_action/**.png",
          "reference/en-practical_action/**.php", "reference/en-practical_action/**.css",
          "reference/en-practical_action/**.js", "reference/en-practical_action/**.gif",
          "reference/en-practical_action/**.db", "reference/en-practical_action/**.htmlf",
          "maps/*.obf.zip",
          "maps/fonts/**", "maps/styles/**",
          "reference/ECFR-title*.xml", "reference/xml_uscAll*.zip",
          "reference/comms/noaa-weather-radio-wa.html",
          "reference/comms/radioreference-wa-*.json", "reference/comms/RB-chirp-*.csv",   # shown in the radio finder
          "reference/comms/license/*.docx"]   # question pool sources, kept for a practice quiz   # RadioReference data: shown on /radio/, raw file stays on the workbench
            # an empty shell (the table loads by script): see /radio/   # US Code and CFR source XML: the ZIM is listed     # the map page's own fonts and street style, not library items
          # the zips stay on the workbench as the source; what's listed is what was unpacked

HIDDEN = {"gutenberg", "scripts", "calcs", "wp-nopic", }

# ---- files on disk for each item: glob patterns relative to the staging root
FILES = {
    "wp-maxi": ["reference/wikipedia_en_all_maxi_*.zim"],
    "wp-simple": ["reference/wikipedia_en-simple_all_maxi_*.zim"],
    "wp-knots": ["reference/wikipedia_en_knots_maxi_*.zim"],
    "wiktionary": ["reference/wiktionary_en_all_*.zim"],
    "wikibooks": ["reference/wikibooks_en_all_*.zim"],
    "wikisource": ["reference/wikisource_en_all_*.zim"],
    "wikivoyage": ["geography/wikivoyage_en_all_*.zim"],
    "wikihow": ["reference/wikihow_en_*.zim"],
    "wpmed": ["medical/wikipedia_en_medicine_*.zim"],
    "wikem": ["medical/wikem_en_*.zim"],
    "zimgit-med": ["medical/zimgit-medicine_*.zim"],
    "medlineplus": ["medical/medlineplus.gov_*.zim"],
    "hesperian": ["medical/hesperian/*.pdf"],
    "trauma": ["medical/trauma/**"],
    "erg": ["manual-pdfs/ERG*.pdf"],
    "niosh": ["manual-pdfs/2005-149.pdf"],
    "who": ["manual-pdfs/9241545755.pdf", "manual-pdfs/9789240045064-eng.pdf"],
    "vet": ["reference/livestock/**", "reference/y5169e.pdf"],
    "dailymed": ["medical/dailymed_en_all_*.zim"],
    "readygov": ["shelter/ready.gov_*.zim"],
    "zimgit-disaster": ["shelter/zimgit-post-disaster_*.zim"],
    "irpg": ["manual-pdfs/IRPG-*.pdf"],

    "fema": ["reference/nims ics forms booklet*.pdf"],
    "nist": ["reference/NIST.TN.*.pdf", "reference/nbstechnicalnote*.pdf", "reference/firefighter-fatalities-*.pdf"],
    "basedcooking": ["food/based.cooking_*.zim"],
    "canning": ["manual-pdfs/GUIDE0*_HomeCan*.pdf", "manual-pdfs/INTRO_HomeCan*.pdf"],
    "wsu": ["reference/wsu-extension/historical/*/*.pdf", "reference/Vegetable-Gardening-in-Washington-State.pdf",
            "reference/TS2-Gardening-Publications*.pdf", "reference/Drought-Tolerant-Plants*.pdf"],
    "pnw": ["reference/pnwhandbooks/**"],
    "soils": ["maps/layers/soils.pmtiles", "maps/soils/*.zip"],
    "appropedia": ["power/appropedia_*.zim"],
    "soap": ["reference/soap/*"],
    "practical": ["reference/en-practical_action/**.pdf"],
    "seed": ["food/seed-saving/*.pdf", "reference/01-FULL-BINDER.pdf"],
    "forage": ["reference/foraging/**.pdf", "reference/wdfw*.pdf", "reference/332-059.pdf", "reference/EH-SF2012.pdf"],
    "ifixit": ["repair/ifixit_*.zim"],
    "stackex": ["*/*.stackexchange.com_en_all_*.zim"],


    "survivor": ["survivor/*/*.pdf", "survivor/*/*.epub"],
    "armytm": ["repair/army-manuals/*/*.pdf"],
    "loghome": ["reference/HowToApplyBorates_TT.pdf", "reference/56597.pdf", "reference/5889.pdf"],
    "zimgit-water": ["water/zimgit-water_*.zim"],
    "cistern": ["reference/Cistern Disinfection Fact Sheet*.pdf", "reference/Procedures for Cleaning Cisterns.pdf"],
    "rainwater": ["reference/RainwaterHarvestingManual_*.pdf", "reference/Dept*Ecology*Rainwater*.pdf"],
    "waterguides": ["reference/emergency_disinfection_of_drinking_water*.pdf", "reference/DOH-PUB-331-115*.pdf"],
    "haulwater": ["reference/Truck Transport of Water.pdf"],
    "freeze": ["reference/winter-storms-frozen-pipes.pdf", "reference/freeze/*.pdf"],
    "energypedia": ["power/energypedia_*.zim"],
    "solar": ["reference/*Cerbo_GX*.pdf", "reference/*MPPT_solar_charger*.pdf", "reference/*MultiPlus-II*.pdf",
              "reference/*Wiring_Unlimited*.pdf", "reference/*BMV_and_SmartShunt*.pdf", "reference/GX_Tank_140*.pdf",
              "reference/solar/*/*.pdf"],
    "software": ["reference/venus-*", "reference/VictronConnectInstaller.exe", "reference/comms/chirp/*",
                 "reference/fldigi-*", "reference/flmsg-*"],
    "linux": ["reference/debian-reference.en.pdf", "reference/documentation-master.zip"],
    "image": ["reference/*raspios*.img.xz", "reference/kiwix-tools_*.tar.gz", "reference/maplibre-gl.*", "reference/pmtiles.js"],
    "ham": ["reference/CFR-*-part97.pdf", "reference/Hambands4_*.pdf"],
    "license": ["reference/comms/license/*.pdf"],
    "interop": ["reference/NIFOG*.pdf", "reference/AUXFOG*.pdf"],
    "radiotm": ["reference/comms/Tm11-*/*.pdf"],


    "osm-pbf": ["maps/layers/streets.pmtiles", "maps/washington-*.osm.pbf"],
    "osm": ["maps/osmand/*.obf"],
    "topo": ["maps/topo/*.pdf"],
    "charts": ["maps/layers/chart.pmtiles", "maps/WA_ENCs.zip", "maps/WA_ENCProdCat_*.xml"],
    "imagery-state": ["maps/naip/wa-z16.pmtiles"],

    "flood": ["maps/layers/flood.pmtiles", "maps/flood/*.zip"],


    "wells": ["reference/wells/*.html", "reference/wells/*.csv"],
    "rcw": ["reference/wa-law/**.pdf"],
    "cfr": ["reference/uslaw_en_all_*.zim"],
    "schools": ["reference/vikidia_*.zim"],
    "openstax": ["*/libretexts.org_en_*.zim"],
    "khan": ["science/khanacademy_*.zim"],
    "ted": ["culture/ted_mul_*.zim"],
    "crashcourse": ["science/crashcourse_*.zim"],


}
# Gutenberg subject shelves: gb-x -> */gutenberg_en_lcc-x_*.zim
for _c in "a b c d e f g h j k l m n pe pn pq pr ps pz q r s t u v z".split():
    FILES["gb-" + _c] = ["*/gutenberg_en_lcc-%s_*.zim" % _c]

# Rebuild material: off the shelves, listed on the System page instead.
REBUILD = ["image", "linux", "software"]

# Items that are data for an app (GIS, OsmAnd, chart plotter) rather than reading: listed, not browsed.
DATA_ITEMS = {"osm", "linux", "image", "software"}
# Items whose main use is the map viewer.
MAP_ITEMS = {"imagery-state", "flood", "soils", "charts", "osm-pbf"}
# where a map item opens: the map page with its overlay switched on
MAP_LINK = {"flood": "/map/?layers=flood", "soils": "/map/?layers=soils",
            "charts": "/map/?layers=chart", "osm-pbf": "/map/?base=streets"}
# Mirrored websites: the item page opens these entry pages.
SITE_ITEMS = {"pnw": [("Insect management handbook", "reference/pnwhandbooks/pnwhandbooks.org/insect.html"),
                      ("Plant disease management handbook", "reference/pnwhandbooks/pnwhandbooks.org/plantdisease.html"),
                      ("Weed management handbook", "reference/pnwhandbooks/pnwhandbooks.org/weed.html")]}

# How each big collection groups its files on the item page.
FACETS = {
    "survivor": ("folder", "Subject"),
    "wsu": ("decade", "Decade"),
    "armytm": ("series", "Series"),
    "topo": ("letter", "Quad"),
    "rcw": ("rcwwac", "Code"),
    "hesperian": (None, None),
    "practical": ("pacat", "Subject"),
    "trauma": ("sub", "Section"),
}
# names for the "sub" facet: the folder under the item's own folder
SUB_NAMES = {
    "stop-the-bleed": "Stop the Bleed",
    "tccc-tecc": "TCCC, TECC and Army first aid",
    "jts-cpgs": "Joint Trauma System clinical practice guidelines",
    "war-surgery": "War surgery",
    "emergency-care": "First aid and emergency care (ICRC, WHO)",
}

# ---- a note shown on an item's page in place of the standard one
# library pages listed first on an item's page
# titles for files whose names say nothing (identified by hand)
FILE_NAMES = {
    _S.slug(_S.HOME_B[0]) + "-wells.html": "Well logs within 8 miles — page with filters",   # written by acquire/codes/wells-page.py
    _S.slug(_S.HOME_B[0]) + "-wells.csv": "Well logs within 8 miles — spreadsheet (CSV)",
    "2026-2030 Technician Pool and Syllabus Public Release Feb 19 2026.pdf": "Technician question pool and syllabus, July 2026 to June 2030 (Feb 2026 errata)",
    "2026-2030 Technician Pool 3 Diagrams.pdf": "Technician pool diagrams T-1 to T-3",
    "General Class Pool and Syllabus 2023-2027 Public Release with 6th Errata Feb 4 2026.pdf": "General question pool and syllabus, July 2023 to June 2027 (6th errata, Feb 2026)",
    "G7-1.pdf": "General pool diagram G7-1",
    "2024-2028 Extra Class Question Pool and Syllabus Public Release with 4th Errata Feb 4 2026.pdf": "Extra question pool and syllabus, July 2024 to June 2028 (4th errata, Feb 2026)",
    "Extra_Figures_2024-2028-1.pdf": "Extra pool diagrams",
    "2026-no-nonsense-tech-study-guide-v2-pdf.pdf": "No-Nonsense Technician Class License Study Guide, 2026-2030 (KB6NU)",
    "ARRL-Antenna-Book-24th-Edition.pdf": "The ARRL Antenna Book for Radio Communications, 24th edition",
    "NIFOG 2.01 508 FINAL.pdf": "NIFOG: National Interoperability Field Operations Guide 2.01",
    "AUXFOG June 2016 - 508 Reviewed - Final (2-16-17).pdf": "AUXFOG: Auxiliary Communications Field Operations Guide (2016)",
    "CFR-2025-title47-vol5-part97.pdf": "47 CFR Part 97: Amateur Radio Service rules (2025)",
    "Hambands4_Color_11x8_5.pdf": "ARRL band plan chart (color)",
    "Hambands4_Grayscale_11x8_5.pdf": "ARRL band plan chart (grayscale, for printing)",
    "56597.pdf": "Protecting log homes from decay and insects",
              "5889.pdf": "Protecting log cabins from decay",
              "01-FULL-BINDER.pdf": "Step-by-step guide to saving seeds",
              "y5169e.pdf": "Small-scale poultry production"}

EXTRA_LINKS = {}

# Comms & Radio shelf: the radio finder on top, then these sections. (label, item ids, extra links (title, href, note))
COMMS_SECTIONS = [
    ("RULES AND LICENSING", ["ham", "license"], []),
    ("FIELD GUIDES AND INTEROPERABILITY", ["interop"], []),

    ("PROGRAMMING AND SOFTWARE", [], [("Software kit: CHIRP, fldigi, flmsg, Victron", "/item/software/",
                                       "Installers for programming radios and sending data over radio")]),
    ("LEARNING MORSE", ["radiotm"], [("Morse code trainer", "/calcs/morse.html", "Learn and practice Morse by ear, offline")]),
]

NOTES = {
    "trauma": "Current guidance as published (fetched November 2026): TCCC Guidelines 2026, TECC 2024, ATP 4-02.11 (March 2026) and the Joint Trauma System guidelines as listed on jts.health.mil. "
              "These are revised often: refresh them about once a year with trauma-fetch.py. The older Army first-aid manuals elsewhere in the library (FM 21-11, FM 4-25.11, TC 4-02.1) are superseded by these. "
              "Written for trained responders and clinicians; Stop the Bleed is the place to start for everyone else.",
    "software": "Installers and firmware, to download onto a laptop or phone when something needs reinstalling: "
                "Victron Venus OS firmware for the Cerbo GX (SD-card image and update file) and the VictronConnect app "
                "for Windows; CHIRP for programming radios (Windows installer, plus the Python package for Linux); "
                "fldigi and flmsg for digital radio modes and forms (Windows installers and source).",
    "osm": "To put this map on a tablet or phone: tap the street map below, let Chrome download it (about 1 GB, "
           "a few minutes over the library WiFi), then tap Open and choose OsmAnd. OsmAnd adds it to its maps and "
           "it stays on the device. Do the same for the protected-areas layer if wanted. OsmAnd itself must already "
           "be installed: the installer is not in the library.",
}

# ---- one line each, written for someone who has never seen the library
BLURBS = {
    "wp-maxi": "The whole English Wikipedia, with its images. Searchable word for word.",
    "wp-simple": "Wikipedia in plain English. Quicker to read under stress, and better for children.",
    "wp-knots": "Every knot article from Wikipedia, with the diagrams.",
    "wiktionary": "The full English dictionary, with pronunciations and word origins.",
    "wikibooks": "Open textbooks and step-by-step manuals, heavier on practice than Wikipedia.",
    "wikisource": "Original texts: laws, speeches, historical documents and public-domain books.",
    "wikivoyage": "Travel guides for places worldwide, including getting around and staying safe.",
    "wikihow": "Illustrated how-to articles for everyday tasks (2023 archive).",
    "wpmed": "First stop for any injury or illness question. The illustrated build: diagrams matter here.",
    "wikem": "Emergency medicine reference written for clinicians: dosing, protocols, differentials.",
    "zimgit-med": "Austere medicine: care when professional help is hours or days away.",
    "medlineplus": "Conditions, drugs and tests, in patient-facing language from the National Library of Medicine.",
    "hesperian": "Field health manuals written for places with no hospital, including Where There Is No Doctor.",
    "erg": "The Emergency Response Guidebook: identify a hazardous material and the first actions to take.",
    "niosh": "Exposure limits, protection and first aid for hundreds of industrial chemicals.",
    "trauma": "Current bleeding control and casualty care: Stop the Bleed, the TCCC and TECC guidelines, the Army's 2026 first-aid manual, the Joint Trauma System's clinical practice guidelines, and war surgery references.",
    "who": "World Health Organization guides to surgery and emergency care with limited equipment.",
    "vet": "Keeping livestock and poultry healthy, and farm biosecurity checklists.",
    "dailymed": "Every US drug label (prescription, over-the-counter and veterinary) as the FDA publishes them: indications, dosage, warnings, interactions and package photos. Search by drug name, or browse A to Z.",
    "readygov": "FEMA's preparedness guidance for every kind of disaster.",
    "zimgit-disaster": "Rebuilding after a disaster: shelter, sanitation, water and community recovery.",
    "irpg": "The wildland fire Incident Response Pocket Guide.",

    "fema": "Incident Command System forms for running an incident.",
    "nist": "Fire research and firefighter fatality reports from NIST and the US Fire Administration.",
    "basedcooking": "Simple, ad-free recipes for everyday cooking.",
    "canning": "The USDA Complete Guide to Home Canning: current, tested times and pressures.",
    "wsu": "Washington State University Extension bulletins, 1890s to 2000s, plus current gardening guides.",
    "soils": "Tap anywhere on the map for the soil: its name, drainage, depth to water and bedrock, and whether it's farmland.",
    "appropedia": "Appropriate technology: low-cost, locally built solutions for water, energy, food and shelter.",
    "soap": "Soap making from scratch, with saponification tables. Two classic manuals.",
    "practical": "Practical Action's illustrated technical briefs: small-scale energy, food processing, building, water, farming and making, written for places without much money or power.",
    "seed": "How to save seed from your own vegetables, crop by crop.",
    "forage": "Edible plants, fish, shellfish and game identification for the Pacific Northwest.",
    "ifixit": "Repair guides with photos for phones, appliances, vehicles and tools.",
    "stackex": "Questions and answers from 16 Stack Exchange sites: DIY, mechanics, electronics, gardening and more.",


    "survivor": "Over 11,000 books from before 1930 on trades and skills that don't depend on modern supply chains.",
    "armytm": "US Army field and technical manuals: survival, first aid, engineering, signals, vehicles and more.",
    "loghome": "Caring for a log home: checking, chinking and borate treatment against decay and insects.",
    "zimgit-water": "A library on treating and supplying drinking water at small scale.",
    "cistern": "Cleaning a cistern and disinfecting it before it goes back into service.",
    "rainwater": "Collecting and storing rainwater, and Washington's rules for it.",
    "waterguides": "Making water safe to drink in an emergency: bleach, boiling and storage.",
    "haulwater": "Hauling potable water by truck: tank sanitation and safe transfer.",
    "freeze": "Keeping pipes, tanks, cisterns and pumps from freezing: quick fixes for a cold snap, and how cold-country systems are built to survive a long winter.",
    "energypedia": "Renewable energy and energy access: solar, batteries, small hydro, cooking fuels.",
    "solar": "Manuals for the solar and battery system.",
    "linux": "Raspberry Pi and Debian documentation, for maintaining this library's computer.",
    "image": "The operating system image and Kiwix software needed to rebuild this library.",
    "ham": "The amateur radio rules (47 CFR Part 97) and the ARRL band plan charts, in color and grayscale for printing.",

    "license": "The official question pools for all three amateur license exams, with their diagrams, and a free Technician study guide.",
    "interop": "The national field operations guides: every interoperability channel, plan and procedure, for land and maritime use.",
    "radiotm": "The Army's 1957 course for learning to send and receive International Morse Code by ear.",

    "osm-pbf": "Street map of Washington on the library map: roads, trails, water, buildings and place names, drawn from the library's own OpenStreetMap data.",
    "osm": "Washington street map for the OsmAnd app: roads, trails, addresses and places, with turn-by-turn directions and GPS, fully offline.",
    "topo": "Every current USGS 7.5-minute topographic quad in Washington, as GeoPDFs.",
    "charts": "NOAA nautical charts for Washington waters on the library map: depths in feet, buoys, lights, rocks and wrecks. A reference, not for navigation.",
    "imagery-state": "Aerial imagery of all of Washington, about 1.6 m per pixel. Opens in the map viewer.",

    "flood": "Flood zones on the map: tap a spot for its flood risk.",
    "rcw": "The Revised Code of Washington and Washington Administrative Code, chapter by chapter.",
    "cfr": "Every section of the US Code, its appendices (including the federal court rules) and the library's CFR titles, one page per section, searchable word for word.",
    "schools": "Vikidia: an encyclopedia written for children 8 to 13.",
    "openstax": "LibreTexts open textbooks across 13 subjects, from K-12 to university.",
    "khan": "Khan Academy's video lessons and exercises: math, science, economics and more.",
    "ted": "TED talks with subtitles in many languages.",
    "crashcourse": "Crash Course video series across science, history and the humanities.",


}
_GB = {"a": "General works", "b": "Philosophy, psychology and religion", "c": "Archaeology and genealogy",
       "d": "World history", "e": "History of the Americas", "f": "Regional American history",
       "g": "Geography, anthropology and recreation", "h": "Social sciences", "j": "Political science",
       "k": "Law", "l": "Education", "m": "Music and scores", "n": "Fine arts", "pe": "English language and grammar",
       "pn": "Literary history and criticism", "pq": "Romance-language literature", "pr": "British literature",
       "ps": "American literature", "pz": "Children's and juvenile fiction", "q": "Science", "r": "Medicine",
       "s": "Agriculture", "t": "Technology", "u": "Military science", "v": "Naval science",
       "z": "Bibliography and library science"}
_PROPER = ("American", "British", "English", "Romance")
for _c, _t in _GB.items():
    _n = _t if _t.startswith(_PROPER) else _t[0].lower() + _t[1:]
    BLURBS.setdefault("gb-" + _c, "Project Gutenberg's %s shelf: public-domain books, searchable word for word." % _n)

# ---- curation: the top of each shelf, in order (others follow, largest first)
START_HERE = {
    "water": ["solar", "zimgit-water", "waterguides"],
    "med": ["wpmed", "trauma", "zimgit-med", "wikem"],
    "fire": ["erg", "irpg", ],
    "land": ["canning", "wsu", "seed"],
    "shop": ["survivor", "armytm", "ifixit"],
    "comms": ["license", "ham", "interop"],
    "maps": ["topo", "osm"],
    "core": ["wp-maxi", "wiktionary", "wikihow"],
    "learn": ["khan", "openstax", "schools"],
    "lit": ["gb-ps", "gb-pr"],
    "history": ["gb-e", "gb-d"],
    "law": ["rcw", "cfr"],
}
FEATURED = ["topo", "survivor", "armytm", "wsu"]   # Home's Collections row
FEATURED_HINT = {"topo": "Every current quad in Washington", "survivor": "Pre-1930 trades and skills",
                 "armytm": "Field and technical manuals", "wsu": "Washington farm and home, 1890s–2000s"}

# Shorter display titles where the shelf list's working title is long
TITLES = {
    "practical": "Practical Action technical briefs",
    "osm-pbf": "Street map — Washington (OpenStreetMap)",
    "charts": "Nautical charts — Washington waters (NOAA)","wsu": "WSU Extension archive", "survivor": "Survivor Library", "armytm": "US Army field and technical manuals",
          "topo": "USGS topo quads — Washington", "stackex": "Stack Exchange Q&A — 17 sites",
          "openstax": "LibreTexts open textbooks", "image": "Rebuild kit: OS image and software",
          "flood": "FEMA flood maps", "cfr": "US Code and Code of Federal Regulations"}

# ---- naming pass (31 Oct): one convention for every title on the tablet.
# "Subject — specifics": the subject first (what it is, in plain words), then whatever tells it apart.
# Brand names keep their own spelling but get a plain description after the dash. No "EN", no scraper or
# file-format names, no counts (the line under the title already shows how many files).
TITLES.update({


    "loghome": "Log home maintenance",
    "armytm": "Army manuals — field and technical manuals",
    "stackex": "Stack Exchange — questions and answers",
    "ifixit": "iFixit — repair guides",
    "survivor": "Survivor Library — pre-1930 trades and skills",

    "imagery-state": "Aerial imagery — Washington statewide",
    "topo": "Topographic maps — Washington (USGS)",
    "flood": "Flood zones (FEMA)",
    "osm-pbf": "Street map — Washington",
    "charts": "Nautical charts — Washington waters",
    "soils": "Soil survey (NRCS)",
    "waterguides": "Emergency drinking water — WHO, EPA and WA guidance",
    "cistern": "Cisterns — cleaning and disinfection",
    "rainwater": "Rainwater harvesting — Texas manual and WA rules",
    "haulwater": "Hauled water — tank sanitation and transfer",
    "zimgit-water": "Water treatment library",
    "zimgit-med": "Austere medicine library",
    "zimgit-disaster": "Post-disaster recovery library",
    "wpmed": "WikiMed — medical encyclopedia",
    "wikem": "WikEM — emergency medicine",
    "medlineplus": "MedlinePlus — health information",
    "hesperian": "Hesperian health guides",
    "vet": "Livestock and poultry health",
    "who": "WHO surgical and emergency care guides",
    "erg": "Emergency Response Guidebook (ERG)",
    "niosh": "NIOSH Pocket Guide to Chemical Hazards",
    "irpg": "Incident Response Pocket Guide (NWCG)",

    "readygov": "Ready.gov — disaster preparedness",
    "nist": "Fire research and firefighter fatality reports",
    "fema": "ICS forms — FEMA booklet",
    "canning": "USDA Complete Guide to Home Canning",
    "wsu": "WSU Extension archive",
    "seed": "Seed saving",
    "appropedia": "Appropedia — appropriate technology",
    "forage": "Foraging, fish and game — Pacific Northwest",
    "basedcooking": "Based Cooking — recipes",
    "soap": "Soap making",
    "practical": "Practical Action — technical briefs",
    "energypedia": "Energypedia — renewable energy wiki",
    "khan": "Khan Academy — video lessons",
    "openstax": "LibreTexts — open textbooks",
    "schools": "Vikidia — children's encyclopedia",
    "ted": "TED talks",
    "crashcourse": "Crash Course — video lessons",
    "wp-maxi": "Wikipedia — with images",
    "wp-simple": "Simple English Wikipedia",
    "wp-knots": "Knots — from Wikipedia",
    "wiktionary": "Wiktionary — dictionary",
    "wikisource": "Wikisource — original texts",
    "wikibooks": "Wikibooks — open textbooks and manuals",
    "wikivoyage": "Wikivoyage — travel guides",
    "wikihow": "wikiHow — how-to guides",
    "rcw": "Washington law — RCW and WAC",
    "cfr": "Federal law — US Code and CFR",


    "license": "Amateur license study — question pools and study guide",
    "ham": "Amateur radio rules — FCC Part 97 and band plans",

    "interop": "Interoperability field guides — NIFOG and AUXFOG",
    "radiotm": "Morse code course — Army TM 11-459 (1957)",

    "freeze": "Freeze protection — tanks, lines and pumps",
    "solar": "Solar and battery system — manuals and firmware",
    "software": "Software kit — firmware and installers",
    "image": "Rebuild kit — OS image and software",
    "pnw": "PNW handbooks — pests, plant diseases and weeds",
    "trauma": "Modern trauma care — Stop the Bleed to war surgery",
})
BLURBS.update({


    "irpg": "The NWCG wildland fire Incident Response Pocket Guide.",
    "fema": "The NIMS Incident Command System forms booklet for running an incident.",
    "erg": "Identify a hazardous material by placard or UN number and find the first actions to take.",


    "wikihow": "Illustrated how-to articles for everyday tasks, from the 2023 archive.",
})

# Books whose own front page is a dead end offline get a library-made start page: a search box for the book, a link
# to open it, and topic buttons (each runs a search inside the book, so they keep working whatever the articles are
# called). links = (title, article path inside the book, description).
START_PAGES = {
    "energypedia": {
        "placeholder": "Search energypedia, e.g. solar home system",
        "note": "energypedia's own front page shows topic icons that only work online. Use the search or the topics below.",
        "topics_label": "TOPICS",
        "topics": [("Solar", "solar"), ("Solar home systems", "solar home system"), ("Batteries", "battery storage"),
                   ("Hydro", "hydropower"), ("Bioenergy and biogas", "biogas"), ("Wind", "wind energy"),
                   ("Cooking", "clean cooking stove"), ("Productive use", "productive use of energy"),
                   ("Mobility", "electric mobility"), ("Mini-grids", "mini-grid"), ("The grid", "grid extension"),
                   ("Energy access", "energy access"), ("Solar water pumping", "solar water pumping"),
                   ("Water, energy and food", "solar irrigation"), ("Financing", "financing"),
                   ("Climate change", "climate change")],
        "links": [("Solar home systems (SHS)", "Solar_Home_Systems_(SHS)", "The overview article on small solar systems.")],
    },
    "wikem": {
        "placeholder": "Search WikEM, e.g. anaphylaxis",
        "note": "WikEM's own front page is mostly news and app links. Search, browse the categories, or start from a topic.",
        "links": [("All categories", "Portal:Categories", "WikEM's notes grouped by specialty.")],
        "topics_label": "COMMON TOPICS",
        "topics": [("Anaphylaxis", "anaphylaxis"), ("Sepsis", "sepsis"), ("Cardiac arrest", "cardiac arrest"),
                   ("Chest pain", "chest pain"), ("Stroke", "stroke"), ("Trauma", "trauma"), ("Burns", "burns"),
                   ("Fractures", "fracture"), ("Head injury", "head injury"), ("Hypothermia", "hypothermia"),
                   ("Heat illness", "heat stroke"), ("Overdose and poisoning", "toxicology overdose"),
                   ("Smoke inhalation", "smoke inhalation"), ("Pediatrics", "pediatric")],
    },
    "wiktionary": {
        "lookup": True, "placeholder": "A word, e.g. water",
        "note": "Type a word to open its entry: meanings, pronunciation and origins. The book's own front page links mostly to the internet.",
    },
}

# Calculators (site/calcs pages already built). title, href
CALC_GROUPS = [
    # (heading, page, [(calculator, link)])
    ("Everyday", "/calcs/units.html", [("Unit converter", "/calcs/units.html"), ("Morse code", "/calcs/morse.html")]),
    ("Water, wells and tanks", "/calcs/field.html#water", [
        ("Water disinfection", "/calcs/field.html#water"), ("Cistern dosing", "/calcs/field.html#water"), ("Days of supply", "/calcs/field.html#water"),
        ("Well shock chlorination", "/calcs/field.html#water"), ("Tank and cistern volume", "/calcs/field.html#water"), ("Rainwater from a roof", "/calcs/field.html#water"),
        ("Pump head loss", "/calcs/field.html#pump")]),
    ("Power", "/calcs/power.html", [
        ("Battery runtime", "/calcs/power.html#bat"), ("Battery charge from voltage", "/calcs/power.html#bat"), ("Load planner", "/calcs/power.html#load"),
        ("Solar output by month", "/calcs/power.html#solar"), ("Generator fuel", "/calcs/power.html#gen"), ("Ohm's law", "/calcs/power.html#gen"),
        ("Wire size & voltage drop", "/calcs/field.html#wire")]),
    ("Fire and EMS", "/calcs/fire-ems.html", [
        ("Pump discharge pressure", "/calcs/fire-ems.html#pump"), ("Nozzle flow and reaction", "/calcs/fire-ems.html#pump"), ("Fire hose friction loss", "/calcs/field.html#pump"),
        ("Needed fire flow", "/calcs/fire-ems.html#water"), ("Water supply and tender shuttle", "/calcs/fire-ems.html#water"),
        ("Burn size and fluids", "/calcs/fire-ems.html#burn"), ("Drug dose arithmetic", "/calcs/fire-ems.html#meds"), ("IV drip rate", "/calcs/fire-ems.html#meds"),
        ("Oral rehydration solution", "/calcs/fire-ems.html#meds"), ("Glasgow Coma Scale", "/calcs/fire-ems.html#assess"), ("Heat index and wind chill", "/calcs/fire-ems.html#assess"),
        ("Medicine labels (OTC dosing)", "/calcs/fire-ems.html#otc"), ("Drug label dose helper (DailyMed)", "/calcs/druglabel.html")]),
    ("Radio", "/calcs/radio.html", [
        ("Antenna lengths", "/calcs/radio.html#ant"), ("Coax loss", "/calcs/radio.html#coax"), ("SWR and return loss", "/calcs/radio.html#swr"),
        ("dBm, watts and microvolts", "/calcs/radio.html#swr"), ("Effective radiated power", "/calcs/radio.html#swr"), ("Radio horizon", "/calcs/radio.html#range"),
        ("Path loss", "/calcs/radio.html#range")]),
    ("Navigation", "/calcs/nav.html", [
        ("Coordinates, UTM and MGRS", "/calcs/nav.html#coord"), ("Distance and bearing", "/calcs/nav.html#coord"), ("Sunrise, sunset and moon", "/calcs/nav.html#sun"),
        ("Compass declination", "/calcs/nav.html#compass"), ("Tides", "/calcs/nav.html#tide"), ("Slope and grade", "/calcs/nav.html#slope"),
        ("Map scale", "/calcs/nav.html#slope"), ("Pace count", "/calcs/nav.html#slope")]),
    ("Farm and kitchen", "/calcs/farm.html", [
        ("Canning altitude", "/calcs/field.html#canning"), ("Due dates and hatching", "/calcs/farm.html#due"), ("Planting calendar", "/calcs/farm.html#plant"),
        ("Curing meat", "/calcs/farm.html#cure"), ("Brine for ferments", "/calcs/farm.html#cure"), ("Food storage", "/calcs/farm.html#store"),
        ("Livestock water and feed", "/calcs/farm.html#stock"), ("Lye & saponification", "/calcs/field.html#soap")]),
    ("Build and shop", "/calcs/field.html#build", [
        ("Board feet", "/calcs/field.html#build"), ("Concrete volume", "/calcs/field.html#build"), ("Rafters and roof pitch", "/calcs/field.html#build"),
        ("Stairs", "/calcs/field.html#build"), ("Gravel and fill", "/calcs/field.html#build"), ("Log home stain and chinking", "/calcs/field.html#build"),
        ("Two-stroke fuel mix", "/calcs/field.html#shop"), ("Pulleys and gears", "/calcs/field.html#shop")]),
]
CALCS = [c for _, _, cs in CALC_GROUPS for c in cs]

LIBRARY_CAPACITY = 1.979e12      # bytes on the Pi's library partition (483,188,224 x 4 KiB blocks)
HOSTNAME = _S.HOSTNAME                 # site.local.env: ALX_HOSTNAME

# Well logs (1 Nov 2026)
TITLES.update({


    "wells": "Well logs — {{SITE_B}} property",
})
BLURBS.update({


    "wells": "Every water well within 8 miles of the {{SITE_B}} property: depth, water level, yield and ground elevation, filterable by distance and by elevation.",
})


# =====================================================================================================
# November 2026 design (from the approved mockup): two new shelves, Water and Power merged, and the
# parts every shelf page and the Home and Tools pages are built from. Paths are relative to the staging root.
# =====================================================================================================

# ---- Security and disasters (security/ in staging, fetched 2 Nov with shelves/shelf-fetch.py)
FILES.update({

    "prep": ["security/preparedness/*.pdf"],
    "personalsec": ["security/personal-security/*.pdf"],
    "rainier": ["security/mount-rainier/*.pdf"],
    "ashpages": ["security/mount-rainier/usgs-volcanic-ash/**"],
    "nuclear": ["security/nuclear/*.pdf"],
    "napb": ["security/nuclear/attack-planning-base-1990/*.pdf", "security/nuclear/attack-planning-base-1990/summary/**"],
    "emp": ["security/nuclear/emp/*.pdf"],
    # ---- Weather (weather/ in staging)
    "wxlocal": ["weather/local/**"],
    "skywarn": ["weather/skywarn/*.pdf", "weather/clouds/*.pdf"],
    "marinewx": ["weather/marine/**"],
    "jetstream": ["weather/jetstream/**"],
    "nwcgfw": ["weather/fire-weather/**"],
})
SHELF_OF.update({k: "security" for k in ("readygov", "zimgit-disaster", "prep", "personalsec", "rainier",
                                         "ashpages", "nuclear", "napb", "emp")})
SHELF_OF.update({k: "weather" for k in ("wxlocal", "skywarn", "marinewx", "jetstream", "nwcgfw")})
# saved web pages: the item opens these entry pages (their images and styles sit beside them)
SITE_ITEMS.update({
    "ashpages": [("Volcanic ash: what to do", "security/mount-rainier/usgs-volcanic-ash/volcanic_ash/index.html"),
                 ("Ash and your health", "security/mount-rainier/usgs-volcanic-ash/volcanic_ash/health.html"),
                 ("Protecting buildings and roofs", "security/mount-rainier/usgs-volcanic-ash/volcanic_ash/buildings.html"),
                 ("Water supplies and roof catchment tanks", "security/mount-rainier/usgs-volcanic-ash/volcanic_ash/roof_catchment_tanks.html"),
                 ("Vehicles and roads", "security/mount-rainier/usgs-volcanic-ash/volcanic_ash/roads_highways.html"),
                 ("Cleaning up", "security/mount-rainier/usgs-volcanic-ash/volcanic_ash/cleanup_disposal.html")],
    "jetstream": [("JetStream: the course", "weather/jetstream/jetstream/index.html")],
    "nwcgfw": [("Fire Weather (PMS 425-1, Schroeder and Buck)", "weather/fire-weather/nwcg/publications/pms425-1/fire-weather-pms-425-1.html"),
               ("Guide to Fire Weather Forecasts (PMS 425)", "weather/fire-weather/nwcg/publications/pms425/nwcg-guide-to-fire-weather-forecasts-pms-425.html")],
})
# list items whose saved web pages are opened from a link above the files, not listed file by file
EXTRA_LINKS.update({
    "wxlocal": [("Puget Sound Convergence Zone (NWS Seattle)", "/files/weather/local/puget-sound-convergence-zone/index.html"),
                ("Climate of Washington (Western Regional Climate Center)", "/files/weather/local/climate-of-washington/index.html"),
                ("Atmospheric rivers in the Northwest (NOAA)", "/files/weather/local/atmospheric-rivers-northwest/index.html")],
    "marinewx": [("Seattle marine forecast zones (NWS)", "/files/weather/marine/seattle-marine-zones/index.html")],
    "napb": [("Summary (FAS web page)", "/files/security/nuclear/attack-planning-base-1990/summary/index.html")],
})
# only these file types are listed on a list item's page; the rest are a saved page's images and styles
LIST_ONLY = {"wxlocal": (".pdf",), "marinewx": (".pdf",), "napb": (".pdf",)}
FILE_NAMES.update({
    "0 Front matter.pdf": "Front matter", "1 Part 1.pdf": "Part 1", "2 Part 2.pdf": "Part 2", "3 Part 3.pdf": "Part 3",
    "4 Annex A - direct effects and fire risk maps.pdf": "Part 4: Annex A, blast and fire risk maps",
    "5 Annex B - fallout risk maps.pdf": "Part 5: Annex B, fallout risk maps",
})
TITLES.update({
    "readygov": "Ready.gov",
    "zimgit-disaster": "Post Disaster Resource Library",

    "prep": "Getting ready: FEMA, CERT and Washington guides",
    "personalsec": "De-escalation and personal security (CISA)",
    "rainier": "Mount Rainier: hazard reports and ash",
    "ashpages": "USGS volcanic ash pages",
    "nuclear": "Nuclear detonation: planning and response",
    "napb": "Nuclear Attack Planning Base 1990 (FEMA)",
    "emp": "EMP: Commission report and protection guidelines",
    "wxlocal": "Weather here: how Washington's weather works",
    "skywarn": "Reading the sky: Skywarn spotter guides and cloud chart",
    "marinewx": "Marine weather for Washington waters",
    "jetstream": "JetStream: the Weather Service's weather school",
    "nwcgfw": "Fire weather (NWCG)",
    "solar": "The solar and battery system",
    "zimgit-water": "Water Treatment Library",
    "waterguides": "Emergency drinking water",
})
BLURBS.update({
    "readygov": "FEMA's plain-language guidance for every kind of disaster: make a plan, build a kit, and what to do before, during and after.",
    "zimgit-disaster": "Rebuilding after a disaster: shelter, sanitation, water and community recovery.",

    "prep": "FEMA's Are You Ready? and CERT course manual, Washington's Prepare in a Year and 2 Weeks Ready, earthquake safety at home, and the Ready, Set, Go! wildfire plan.",
    "personalsec": "CISA guides to spotting, assessing and defusing a confrontation, and to staying safe at home and on the road during unrest.",
    "rainier": "The USGS hazard brochure (2026) and hazard assessment (1998), Pierce County's volcano plan, and where the 1980 Mount St. Helens ash fell across eastern Washington.",
    "ashpages": "USGS advice on volcanic ash: health and masks, roofs and gutters, vehicles, water supplies, power systems and cleanup.",
    "nuclear": "FEMA's planning guidance for a nuclear detonation and its 72-hour guide, with the DHS and CDC sheets on damage zones, fallout and sheltering.",
    "napb": "FEMA's 1987 assessment of likely targets, with risk maps for blast, fire and fallout by county.",
    "emp": "What a high-altitude EMP would do to the grid, communications, fuel, water and food supply, and how to protect equipment.",
    "wxlocal": "How weather works here: the convergence zone, atmospheric rivers, Washington's climate, and the climate of Seattle.",
    "skywarn": "Reading storms and clouds and reporting what you see: the Weather Service's basic and advanced spotter guides, the Northwest guide, and a cloud chart.",
    "marinewx": "Marine forecast zones, small-craft and gale criteria, and how to read a marine forecast.",
    "jetstream": "How weather works and how to read a weather map, from the National Weather Service's own course.",
    "nwcgfw": "Humidity, wind, stability and red flag conditions: the classic Fire Weather handbook and NWCG's guide to fire weather forecasts.",
})
for _id, _t, _src in [("prep", "Preparedness guides", "FEMA, Washington EMD, IAFC"),
                      ("personalsec", "De-escalation and personal security", "CISA"), ("rainier", "Mount Rainier", "USGS, Pierce County"),
                      ("ashpages", "USGS volcanic ash pages", "USGS"), ("nuclear", "Nuclear detonation", "FEMA, DHS, CDC"),
                      ("napb", "Nuclear Attack Planning Base 1990", "FEMA via FAS"), ("emp", "EMP", "EMP Commission, CISA, DHS"),
                      ("wxlocal", "Weather here", "NWS, NOAA, WRCC"), ("skywarn", "Skywarn spotter guides", "NWS, NASA"),
                      ("marinewx", "Marine weather", "NWS"), ("jetstream", "JetStream", "NOAA"), ("nwcgfw", "Fire weather", "NWCG")]:
    NEW_ITEMS = globals().setdefault("NEW_ITEMS", [])
    NEW_ITEMS.append({"id": _id, "s": SHELF_OF[_id], "title": _t, "source": _src, "url": "", "format": "PDF", "tier": 1})
START_HERE.update({
    "security": ["readygov", "prep"],
    "weather": ["wxlocal", "jetstream", "skywarn"],
})

# ---- The parts of each shelf page, top to bottom: tools, Start here (START_HERE), features, the rest, related.
# A row is an item id, or a dict: t (title), d (one line), href or file (a path in staging), k (tag on the right).
SHELF_TOOLS = {
    "med": [("dose", "Drug label dose helper", "/calcs/druglabel.html"), ("calc", "Children's OTC doses", "/calcs/fire-ems.html#otc"),
            ("calc", "Burns and fluids", "/calcs/fire-ems.html#burn"), ("calc", "Glasgow Coma Scale", "/calcs/fire-ems.html#assess")],
    "fire": [("calc", "Pump pressure and nozzles", "/calcs/fire-ems.html#pump"), ("calc", "Fire flow and tender shuttle", "/calcs/fire-ems.html#water"),
             ("calc", "Hose friction loss", "/calcs/field.html#pump"), ("maps", "Map", "/map/")],
    "security": [("maps", "Flood zones on the map", "/map/?layers=flood"), ("water", "Days of water supply", "/calcs/field.html#water"),
                 ("power", "Generator fuel", "/calcs/power.html#gen"), ("radio", "Emergency radio channels", "/shelf/comms/")],
    "water": [("water", "Water disinfection", "/calcs/field.html#water"), ("water", "Days of supply", "/calcs/field.html#water"),
              ("power", "Battery runtime", "/calcs/power.html#bat"), ("power", "Solar by month", "/calcs/power.html#solar"),
              ("power", "Load planner", "/calcs/power.html#load"), ("power", "Generator fuel", "/calcs/power.html#gen")],
    "weather": [("weather", "Our weather stations", "/weather/"), ("calc", "Heat index and wind chill", "/calcs/fire-ems.html#assess"),
                ("land", "Frost dates and planting", "/calcs/farm.html#plant"), ("tide", "Tides", "/calcs/nav.html#tide"),
                ("sun", "Sunrise, sunset and moon", "/calcs/nav.html#sun"), ("radio", "NOAA Weather Radio", "/shelf/comms/")],
    "land": [("land", "Planting calendar", "/calcs/farm.html#plant"), ("calc", "Canning altitude", "/calcs/field.html#canning"),
             ("calc", "Due dates and hatching", "/calcs/farm.html#due"), ("calc", "Food storage", "/calcs/farm.html#store")],
    "shop": [("calc", "Board feet and concrete", "/calcs/field.html#build"), ("calc", "Rafters and stairs", "/calcs/field.html#build"),
             ("calc", "Two-stroke fuel mix", "/calcs/field.html#shop"), ("calc", "Wire size", "/calcs/field.html#wire")],
    "maps": [("maps", "Open the map", "/map/"), ("calc", "Coordinates, UTM and MGRS", "/calcs/nav.html#coord"),
             ("calc", "Distance and bearing", "/calcs/nav.html#coord"), ("calc", "Compass declination", "/calcs/nav.html#compass")],
    "comms": [("calc", "Antenna lengths", "/calcs/radio.html#ant"), ("calc", "Coax loss and SWR", "/calcs/radio.html#coax"),
              ("calc", "Radio horizon", "/calcs/radio.html#range"), ("calc", "Morse code trainer", "/calcs/morse.html")],
    "core": [("books", "All books", "/books/"), ("calc", "Unit converter", "/calcs/units.html")],
}
SHELF_FEATURES = {
    "water": [{"title": "Making your own power",
               "intro": "The best guides to off-grid generation, pulled up from Practical Action, the Survivor Library and the Army "
                        "manuals so you don't have to dig.",
               "groups": [
                   ("Solar", [
                       {"t": "Off-grid solar installation manual", "d": "Sizing, mounting, wiring and commissioning a stand-alone PV system.",
                        "file": "reference/en-practical_action/Energy/Solar energy/off-grid-solar-install-manual.pdf"},
                       {"t": "Solar PV system design", "d": "Working out panel, battery and controller sizes from your loads.",
                        "file": "reference/en-practical_action/Energy/Solar energy/solar-pv-system-design-info-sheet.pdf"},
                       {"t": "Wiring Unlimited (Victron)", "d": "Cable sizes, fuses, busbars and grounding for battery systems.",
                        "file": "reference/43562-Wiring_Unlimited-pdf-en.pdf"},
                       {"t": "Solar water heating", "d": "Hot water from the sun: collectors, tanks and freeze protection.",
                        "file": "reference/en-practical_action/Energy/Solar energy/KnO-100170_Solar Water Heating.pdf"}]),
                   ("Wind", [
                       {"t": "Wind for electricity generation", "d": "Is a site windy enough, and what size turbine it can support.",
                        "file": "reference/en-practical_action/Energy/Wind power/wind-for-electricity-generation.pdf"},
                       {"t": "Building a small wind turbine", "d": "A hand-built permanent-magnet generator, step by step.",
                        "file": "reference/en-practical_action/Energy/Wind power/wind_turbine_pmg_manual.pdf"},
                       {"t": "Carving the blades", "d": "Making wooden turbine blades by hand.",
                        "file": "reference/en-practical_action/Energy/Wind power/KnO-100146_blade_manufacture_guide.pdf"},
                       {"t": "Windmills and wind motors: how to build and run them", "d": "A 1910 classic on wind power for farms.",
                        "file": "survivor/wind_and_water/windmills_and_wind_motors_-_how_to_build_and_run_them_1910.pdf"}]),
                   ("Engines and fuel", [
                       {"t": "Wood gas: FEMA's emergency gasifier", "d": "Running an engine on wood when fuel runs out.",
                        "file": "survivor/survival_individual/fema-emergency-gassifer-1.pdf"},
                       {"t": "Producer gas", "d": "Gas from charcoal and wood for engines.",
                        "file": "reference/en-practical_action/Energy/Fuels and engines/producer_gas.pdf"},
                       {"t": "Diesel engines", "d": "How they work and how to keep one running.",
                        "file": "reference/en-practical_action/Energy/Fuels and engines/Diesel Engines_KnO-100140.pdf"}]),
                   ("Water power", [
                       {"t": "Micro-hydro, start to finish", "d": "Measuring a stream, intakes and pipes, low-head turbines, and upkeep.",
                        "href": "/item/practical/#q=hydro", "k": "Practical Action"},
                       {"t": "How to use water power", "d": "1907 guide to wheels and small turbines.",
                        "file": "survivor/wind_and_water/how_to_use_water_power_1907.pdf"}]),
               ]}],
    "security": [
        {"title": "Mount Rainier",
         "intro": "Its lahars run down the Puyallup, White, Carbon, Nisqually and Cowlitz valleys. Away from those, ash is the threat, "
                  "and where ash goes depends on the wind. Winds aloft here blow most often from the southwest.",
         "groups": [("Hazard reports", ["rainier"]), ("Living with ash", ["ashpages"])]},
        {"title": "Nuclear attack, fallout and EMP",
         "intro": "What a detonation does and how far, how fallout drifts with the wind and decays, how long to shelter, and what "
                  "an EMP does to the grid and electronics.",
         "groups": [("Planning and response", ["nuclear"]), ("Targets and fallout patterns", ["napb",
                     {"t": "The Effects of Nuclear Weapons (1977) and the civil defense library",
                      "d": "Glasstone and Dolan, the Attack Environment Manual, fallout shelters and the DoD EMP protection manual, in the Survivor Library.",
                      "href": "/item/survivor/#f=Nbc", "k": "41 PDFs"},
                     {"t": "Nuclear War Survival Skills", "d": "Shelters, fallout meters, ventilation, food and water.",
                      "file": "survivor/survival_individual/nuclear-war-survival-skills.pdf"}]),
                    ("EMP", ["emp"])]},
    ],
}
SHELF_RELATED = {
    "med": [{"t": "Emergency drinking water", "d": "On Water and power", "href": "/item/waterguides/", "k": "PDFs"}],
    "security": [{"t": "Army civil disturbance manual", "d": "Crowd control from the police side, in the Survivor Library",
                  "file": "survivor/survival_individual/civil-disturbance-operations.pdf"},
                 {"t": "Incident Response Pocket Guide and ICS forms", "d": "On Fire, rescue and hazmat", "href": "/shelf/fire/", "k": "PDFs"},
                 {"t": "Emergency drinking water", "d": "On Water and power", "href": "/item/waterguides/", "k": "PDFs"}],
    "weather": [{"t": "Meteorology, barometers and weather lore", "d": "96 older books, including how to use an aneroid barometer, in the Survivor Library",
                 "href": "/item/survivor/#f=Meteorology", "k": "96 PDFs"},
                {"t": "Cold weather survival manuals", "d": "In the Survivor Library", "href": "/item/survivor/#q=cold%20weather", "k": "PDFs"},
                {"t": "Night sky", "d": "Star chart, planets, moon and eclipses", "href": "/sky/", "k": "Tool"}],
    "water": [{"t": "Practical Action: energy", "d": "Biogas, cookstoves, human-powered machines and more, on Food and land",
               "href": "/item/practical/#f=Energy", "k": "Library"},
              {"t": "Electrical engineering and steam engines", "d": "Older books on dynamos, batteries and engines, in the Survivor Library",
               "href": "/item/survivor/#f=Engineering%20electrical", "k": "PDFs"}],
}
# an item page's first button: item id -> (label, file in staging)
ITEM_FIRST = {"trauma": ("Start with Stop the Bleed", "medical/trauma/stop-the-bleed/Stop the Bleed course manual (ACS, version 3).pdf")}

# ---- Home's tool belt: icon, label, link (2 Nov: Map, Books, Calculators, Games / Weather, Radio, Night sky, Files)
TOOL_BELT = [("maps", "Map", "/map/"), ("books", "Books", "/books/"), ("calc", "Calculators", "/tools/"), ("games", "Games", "/games/"),
             ("weather", "Weather", "/shelf/weather/"), ("radio", "Radio", "/shelf/comms/"), ("sky", "Night sky", "/sky/"),
             ("files", "Files", "/files/")]
# ---- the Tools page: icon, name, line, link, group color
TOOL_CARDS = [
    ("maps", "Map", "Aerial, topo, streets, charts, flood, soils", "/map/", "way"),
    ("radio", "Radio finder", "Every frequency: weather radio, public safety, repeaters, CHIRP export", "/shelf/comms/", "way"),
    ("weather", "Our weather stations", "Readings from the household's own stations", "/weather/", "home"),
    ("tide", "Tides", "Puget Sound stations, two weeks ahead", "/calcs/nav.html#tide", "way"),
    ("sky", "Night sky", "Star chart, planets, moon, eclipses", "/sky/", "way"),
    ("dose", "Drug label dose helper", "Any DailyMed label, weight-based doses", "/calcs/druglabel.html", "emer"),
    ("games", "Games", "32 games: board, tiles, cards, dice, words, puzzles", "/games/", "read"),
    ("ask", "Ask Alex", "Questions answered from the library, with sources", "/ask/", "read"),
    ("inside", "Search inside the books", "The words inside every PDF", "/search/?t=text", "read"),
]
# calculator groups (CALC_GROUPS headings) in the shelf groups' order and colors
CALC_GROUP_COLOR = {"Fire and EMS": "emer", "Water, wells and tanks": "home", "Power": "home", "Farm and kitchen": "home",
                    "Build and shop": "home", "Navigation": "way", "Radio": "way", "Night sky": "way", "Everyday": "read"}
_SKY = ("Night sky", "/sky/", [("Star chart", "/sky/#chart"), ("Planets and darkness tonight", "/sky/#tonight"),
        ("Moon phases and full moon names", "/sky/#moon"), ("Eclipses", "/sky/#eclipses"), ("Meteor showers", "/sky/#meteors")])
if not any(g[0] == "Night sky" for g in CALC_GROUPS):
    CALC_GROUPS.append(_SKY)
CALCS = [c for _, _, cs in CALC_GROUPS for c in cs]

# ---- 2 Nov 2026 extras (tracker APP-14 to APP-16; pages written by extras.py)
SHELF_TOOLS["security"] = [("wind", "Ash and fallout drift", "/tools/downwind/"), ("rad", "Fallout decay", "/tools/fallout/")] + SHELF_TOOLS["security"]
SHELF_TOOLS["weather"].insert(1, ("weather", "Forecast and barometer", "/tools/forecast/"))
for _sec in SHELF_FEATURES["security"]:
    if _sec["title"].startswith("Nuclear"):
        _sec["groups"].insert(0, ["Tools", [{"t": "Fallout decay calculator", "d": "Dose rate over time, dose inside and out, when to come out.", "href": "/tools/fallout/"}]])
TOOL_CARDS[4:4] = [("weather", "Forecast and barometer", "Last saved NWS forecast, and a forecast from our barometers", "/tools/forecast/", "home"),
                   ("wind", "Ash and fallout drift", "Where a plume goes and when it arrives", "/tools/downwind/", "emer"),
                   ("rad", "Fallout decay", "Dose rate over time and when to come out", "/tools/fallout/", "emer")]
CALC_GROUPS.append(("Disasters", "/tools/downwind/", [("Ash and fallout drift", "/tools/downwind/"), ("Fallout decay", "/tools/fallout/")]))
CALC_GROUPS.append(("Weather", "/tools/forecast/", [("Forecast and barometer", "/tools/forecast/")]))
CALC_GROUP_COLOR.update({"Disasters": "emer", "Weather": "home"})
CALCS = [c for _, _, cs in CALC_GROUPS for c in cs]

# ---- 4 Nov 2026: case law (tracker LIB-09; built by caselaw/caselaw_zim.py and caselaw/scotus_pdfs.py)
NEW_ITEMS = globals().setdefault("NEW_ITEMS", [])
NEW_ITEMS += [
    {"id": "caselaw", "s": "law", "title": "Case law — Supreme Court, Washington courts, Ninth Circuit",
     "source": "CourtListener (Free Law Project)", "url": "https://www.courtlistener.com/help/api/bulk-info/",
     "format": "ZIM", "tier": 1},
    {"id": "usreports", "s": "law", "title": "US Reports — the Supreme Court's official volumes",
     "source": "Supreme Court of the United States", "url": "https://www.supremecourt.gov/opinions/USReports.aspx",
     "format": "PDF", "tier": 2},
]
FILES["caselaw"] = ["reference/caselaw/caselaw_en_*.zim"]
FILES["usreports"] = ["reference/caselaw/us-reports/*.pdf"]
TITLES.update({"caselaw": "Case law — Supreme Court, Washington courts, Ninth Circuit",
               "usreports": "US Reports — official Supreme Court volumes"})
BLURBS.update({
    "caselaw": "Every published opinion of the US Supreme Court, the Washington Supreme Court and Court of Appeals, the "
               "Ninth Circuit and the federal courts in Washington, with Washington Attorney General opinions: one page "
               "per case, citations linked, and the later cases that cite each one. As of September 30, 2026. "
               "A research copy: it can't show whether a case was later overruled.",
    "usreports": "The printed, official text of the Supreme Court's decisions, volume by volume, as the Court publishes "
                 "them. Recent volumes are preliminary prints until the bound volume comes out.",
})
START_HERE["law"] = ["rcw", "caselaw", "cfr"]
for _v in range(1, 700):
    FILE_NAMES["US-Reports-v%d.pdf" % _v] = "Volume %d" % _v
    for _p in range(1, 5):
        FILE_NAMES["US-Reports-v%d-part%d-preliminary.pdf" % (_v, _p)] = "Volume %d, part %d (preliminary print)" % (_v, _p)
SHELVES = [(s[0], s[1], s[2], "Washington and federal law, and case law",
            "Washington law (RCW and WAC), the US Code and core federal regulations, case law from the "
            "Supreme Court, Washington's courts and the Ninth Circuit, and Gutenberg's law and political science.", s[5])
           if s[0] == "law" else s for s in SHELVES]

# ---- 7 Nov 2026: library additions, round 1 (built by additions/additions-fetch.py; see the Library Additions list)
NEW_ITEMS += [
    {"id": "msf", "s": "med", "title": "MSF field guides", "source": "Médecins Sans Frontières",
     "url": "https://medicalguidelines.msf.org/", "format": "PDF", "tier": 1},
    {"id": "pfa", "s": "med", "title": "Psychological First Aid", "source": "National Child Traumatic Stress Network and National Center for PTSD",
     "url": "https://www.nctsn.org/resources/psychological-first-aid-pfa-field-operations-guide-2nd-edition", "format": "PDF", "tier": 1},

    {"id": "fas-milmed", "s": "med", "title": "Military medicine manuals", "source": "Federation of American Scientists (Kiwix)",
     "url": "https://irp.fas.org/doddir/milmed/", "format": "ZIM", "tier": 2},
    {"id": "cdc-travel", "s": "med", "title": "CDC Travelers' Health", "source": "CDC (Kiwix)",
     "url": "https://wwwnc.cdc.gov/travel", "format": "ZIM", "tier": 2},
    {"id": "nhs-meds", "s": "med", "title": "NHS medicines guide", "source": "NHS (Kiwix)",
     "url": "https://www.nhs.uk/medicines/", "format": "ZIM", "tier": 1},
    {"id": "usar", "s": "fire", "title": "US&R field and shoring guides", "source": "US Army Corps of Engineers",
     "url": "https://www.usace.army.mil/", "format": "PDF", "tier": 1},
    {"id": "quake-home", "s": "core", "title": "Earthquake Safety at Home", "source": "FEMA",
     "url": "https://www.fema.gov/emergency-managers/risk-management/earthquake", "format": "PDF", "tier": 1},
    {"id": "woodgas", "s": "core", "title": "Wood gas generator plans", "source": "FEMA and Oak Ridge National Laboratory",
     "url": "https://www.osti.gov/biblio/6054362", "format": "PDF", "tier": 2},
    {"id": "lowtech", "s": "core", "title": "Low-tech Magazine", "source": "Kris De Decker (Kiwix)",
     "url": "https://solar.lowtechmagazine.com/", "format": "ZIM", "tier": 2},
    {"id": "faa-wx", "s": "core", "title": "Aviation Weather Handbook", "source": "FAA",
     "url": "https://www.faa.gov/regulations_policies/handbooks_manuals/aviation", "format": "PDF", "tier": 2},
    {"id": "cooking", "s": "land", "title": "Recipe collections", "source": "foss.cooking and publicdomainrecipes.com (Kiwix)",
     "url": "https://publicdomainrecipes.com/", "format": "ZIM", "tier": 2},

    {"id": "faa-amt", "s": "shop", "title": "FAA aviation mechanic handbooks", "source": "FAA",
     "url": "https://www.faa.gov/regulations_policies/handbooks_manuals/aviation", "format": "PDF", "tier": 2},

    {"id": "mil-flight", "s": "shop", "title": "Military flight training", "source": "US Army",
     "url": "https://irp.fas.org/doddir/army/", "format": "PDF", "tier": 2},
    {"id": "seehowitflies", "s": "shop", "title": "See How It Flies", "source": "John S. Denker",
     "url": "https://av8n.com/how/", "format": "website", "tier": 2},
    {"id": "woodhb", "s": "shop", "title": "Wood Handbook", "source": "USDA Forest Products Laboratory",
     "url": "https://research.fs.usda.gov/treesearch/62200", "format": "PDF", "tier": 1},
    {"id": "neets", "s": "shop", "title": "Navy electricity and electronics course (NEETS)", "source": "US Navy, via the Internet Archive",
     "url": "https://archive.org/details/NEETSModules", "format": "PDF", "tier": 1},
    {"id": "armypubs", "s": "shop", "title": "Current Army publications", "source": "Army Publishing Directorate (Kiwix)",
     "url": "https://armypubs.army.mil/", "format": "ZIM", "tier": 1},
    {"id": "seamanship", "s": "maps", "title": "Navigation and seamanship", "source": "NOAA, NGA and US Coast Guard",
     "url": "https://nauticalcharts.noaa.gov/publications/coast-pilot/index.html", "format": "PDF", "tier": 1},
    {"id": "flying", "s": "maps", "title": "FAA flying handbooks", "source": "FAA",
     "url": "https://www.faa.gov/regulations_policies/handbooks_manuals/aviation", "format": "PDF", "tier": 1},
    {"id": "aerocharts", "s": "maps", "title": "Aeronautical charts — Seattle", "source": "FAA",
     "url": "https://www.faa.gov/air_traffic/flight_info/aeronav/digital_products/vfr/", "format": "PDF", "tier": 2},
    {"id": "phet", "s": "learn", "title": "PhET science simulations", "source": "University of Colorado Boulder (Kiwix)",
     "url": "https://phet.colorado.edu/", "format": "ZIM", "tier": 1},
]
SHELF_OF.update({"quake-home": "security", "woodgas": "water", "lowtech": "water", "faa-wx": "weather"})
FILES.update({
    "msf": ["medical/msf/*.pdf"],
    "pfa": ["medical/psychological-first-aid/*.pdf"],

    "fas-milmed": ["medical/fas-military-medicine/*.zim"],
    "cdc-travel": ["medical/cdc-travel/*.zim"],
    "nhs-meds": ["medical/nhs-medicines/*.zim"],
    "usar": ["reference/usar/*.pdf"],
    "quake-home": ["reference/earthquake/*.pdf"],
    "woodgas": ["reference/energy/wood-gas/*.pdf"],
    "lowtech": ["reference/lowtech-magazine/*.zim"],
    "faa-wx": ["reference/aviation/faa/FAA-H-8083-28*.pdf"],
    "cooking": ["reference/cooking/*.zim"],

    "faa-amt": ["reference/aviation/faa/FAA-H-8083-30*.pdf", "reference/aviation/faa/FAA-H-8083-31*.pdf",
                "reference/aviation/faa/FAA-H-8083-32*.pdf"],

    "mil-flight": ["reference/aviation/military/*.pdf"],
    "seehowitflies": ["reference/aviation/see-how-it-flies/**"],
    "woodhb": ["reference/wood/*.pdf"],
    "neets": ["reference/fundamentals/neets/*.pdf"],
    "armypubs": ["reference/armypubs/*.zim"],
    "seamanship": ["reference/navigation/*.pdf"],
    "flying": ["reference/aviation/faa/FAA-H-8083-*.pdf", "reference/aviation/faa/cug-complete_*.pdf"],
    "aerocharts": ["maps/aviation/*.pdf", "maps/aviation/*.zip"],
    "phet": ["reference/phet/*.zim"],
})
FILES["stackex"] = FILES["stackex"] + ["reference/aviation/*.stackexchange.com_en_all_*.zim"]
IGNORE = IGNORE + ["**.not-a-pdf", "**.bad-checksum"]   # failed downloads, kept to look at
SITE_ITEMS["seehowitflies"] = [("See How It Flies (start here)", "reference/aviation/see-how-it-flies/how/index.html")]
TITLES.update({
    "msf": "MSF field guides — clinical, drugs, obstetrics, epidemics",
    "pfa": "Psychological First Aid field guide",

    "fas-milmed": "Military medicine manuals (FAS collection)",
    "cdc-travel": "CDC Travelers' Health — diseases and vaccines by country",
    "nhs-meds": "NHS medicines guide",
    "usar": "US&R Field Operations and Shoring guides",
    "quake-home": "FEMA 530 — Earthquake safety for homeowners",
    "woodgas": "Wood gas generator plans (FEMA, 1989)",
    "lowtech": "Low-tech Magazine",
    "faa-wx": "FAA Aviation Weather Handbook",
    "cooking": "Recipe collections",

    "faa-amt": "FAA aviation mechanic handbooks — General, Airframe, Powerplant",

    "mil-flight": "Army Fundamentals of Flight",
    "seehowitflies": "See How It Flies — how airplanes fly, in plain words",
    "woodhb": "Wood Handbook — wood as an engineering material",
    "neets": "NEETS — Navy electricity and electronics course, 24 modules",
    "armypubs": "Current Army publications — FMs, ATPs, TCs",
    "seamanship": "Navigation and seamanship — Coast Pilot, Navigation Rules, Bowditch",
    "flying": "FAA flying handbooks — airplane, helicopter, instruments",
    "aerocharts": "Aeronautical charts — Seattle sectional and terminal area",
    "phet": "PhET interactive science simulations",
})
BLURBS.update({
    "msf": "Médecins Sans Frontières' field manuals: diagnosis and treatment, essential drugs, childbirth and newborn care, "
           "water and sanitation for a camp, and handling cholera, measles and tuberculosis outbreaks.",
    "pfa": "What to say and do for people in the first hours and days after a disaster, step by step.",

    "fas-milmed": "US military medical manuals collected by the Federation of American Scientists: field care, "
                  "preventive medicine, and chemical, biological and radiation casualties.",
    "cdc-travel": "CDC's travel health pages: what diseases are where, and the vaccines and precautions for each country.",
    "nhs-meds": "Plain-language guides to common medicines: what each is for, how to take it, side effects and interactions. "
                "British, so some brand names differ.",
    "usar": "The Corps of Engineers' guides for structural collapse rescue: hazard assessment, marking, and building shores.",
    "quake-home": "How to brace a house and its contents before an earthquake, and what to do during and after one.",
    "woodgas": "FEMA's 1989 plans for building a simple wood gasifier from common parts to run a car, truck, tractor or "
               "generator when there is no gasoline.",
    "lowtech": "Articles on doing more with less energy: old and overlooked technologies, solar and human power, heat and light.",
    "faa-wx": "How weather works and how to read forecasts, reports and charts: the FAA's current aviation weather handbook, "
              "useful well beyond flying.",
    "cooking": "Two collections of simple, free recipes, searchable by ingredient.",

    "faa-amt": "The FAA's textbooks for aviation mechanics: tools, materials, hardware, electricity, structures, engines and inspection.",

    "mil-flight": "The Army's training circular on how aircraft fly: aerodynamics, helicopter and airplane flight, performance.",
    "seehowitflies": "A pilot and physicist explains how airplanes really fly: lift, stalls, turns, takeoffs and landings, without the myths.",
    "woodhb": "The Forest Products Laboratory's reference on wood: species, strength, moisture, fasteners, glues, finishes and decay.",
    "neets": "The Navy's 24-module course in electricity and electronics, from basic circuits to radio, radar and digital computers.",
    "armypubs": "Current US Army doctrine and training publications, searchable: field manuals, ATPs and training circulars.",
    "seamanship": "The Coast Pilot for Washington and Oregon waters, the Navigation Rules, Bowditch's American Practical Navigator "
                  "and the Coast Guard's Boat Crew Seamanship Manual.",
    "flying": "The FAA's handbooks for pilots: airplane and helicopter flying, aeronautical knowledge, weight and balance, "
              "instrument flying, and the Chart User's Guide.",
    "aerocharts": "The FAA's Seattle sectional and Seattle terminal area charts (29 October 2026 edition), as printable PDFs and "
                  "GeoTIFF files, with the Northwest Chart Supplement airport directory. Charts expire: for reference, not navigation.",
    "phet": "Interactive physics, chemistry, math and biology simulations from the University of Colorado. They run in the browser.",
})
BLURBS["stackex"] = BLURBS["stackex"].replace("16 Stack Exchange sites", "17 Stack Exchange sites").replace("gardening and", "gardening, aviation and")
NOTES.update({


    "seehowitflies": "Text only. The site asks automated copiers (in its robots.txt) to leave its diagrams alone, so the "
                     "pictures are missing here; the words carry most of it. The full illustrated book is at av8n.com/how.",
    "aerocharts": "Sectionals are reissued every 56 days and the Chart Supplement on the same cycle. These are a reference copy for "
                  "when the internet is down, not current charts.",
})
FILE_NAMES.update({
    "Wood Handbook.pdf": "Wood Handbook (FPL-GTR-282, 2021)",
    "FEMA-Simplified-Wood-Gas-Generator-1989.pdf": "Construction of a Simplified Wood Gas Generator for Fueling Internal Combustion Engines in a Petroleum Emergency (1989)",
    "fema_earthquakes_fema-p-530-earthquake-safety-at-home-march-2020.pdf": "FEMA P-530 — Earthquake Safety at Home (2020)",
    "fema-530.pdf": "FEMA 530 — Earthquake Safety Guide for Homeowners (2005)",
    "US-Coast-Pilot-10-Oregon-Washington-Hawaii.pdf": "US Coast Pilot 10 — Oregon, Washington, Hawaii and the Pacific Islands",
    "USCG-Boat-Crew-Seamanship-Manual-M16114.5C.pdf": "USCG Boat Crew Seamanship Manual (COMDTINST M16114.5C)",
    "bowditch_Vol_2_2019.pdf": "Bowditch, The American Practical Navigator — Volume 2, tables (2019)",
    "NOAANavigationRulesStandardSize.pdf": "Navigation Rules, International and Inland (2022 printing)",
    "Abbreviated-Guide-To-Navigation-Rules-of-the-Road.pdf": "Navigation Rules — abbreviated quick guide",
    "Seattle.pdf": "Seattle sectional chart (PDF)", "Seattle.zip": "Seattle sectional chart (GeoTIFF, for mapping software)",
    "Seattle_TAC.pdf": "Seattle terminal area chart (PDF)", "Seattle_TAC.zip": "Seattle terminal area chart (GeoTIFF)",
    "CS_NW_20261029.pdf": "Chart Supplement, Northwest (29 October 2026)",
    "cug-complete_20260709.pdf": "FAA Chart User's Guide (9 July 2026)",
    "Army-TC-3-04.4-Fundamentals-of-Flight.pdf": "TC 3-04.4 — Fundamentals of Flight",
    "tc3-04-4.pdf": "TC 3-04.4 — Fundamentals of Flight",
    "CIM_16114_5C.pdf": "USCG Boat Crew Seamanship Manual (COMDTINST M16114.5C)",
    "USACE-USandR-Field-Operations-Guide-2022-05.pdf": "US&R Field Operations Guide (May 2022)",
    "USACE-USandR-Shoring-Operations-Guide-2021-10.pdf": "US&R Shoring Operations Guide (October 2021)",
    "Psychological-First-Aid-Field-Operations-Guide-2nd-ed.pdf": "Psychological First Aid — Field Operations Guide, 2nd edition",
})
FILE_NAMES.update({
    "MSF-Clinical-guidelines.pdf": "Clinical guidelines — diagnosis and treatment manual",
    "MSF-Essential-drugs.pdf": "Essential drugs — practical guidelines",
    "MSF-Essential-obstetric-and-newborn-care.pdf": "Essential obstetric and newborn care",
    "MSF-Public-health-engineering-2010.pdf": "Public health engineering in precarious situations (2010)",
    "MSF-Management-of-a-cholera-epidemic.pdf": "Management of a cholera epidemic",
    "MSF-Management-of-a-measles-epidemic-2025.pdf": "Management of a measles epidemic (2025)",
    "MSF-Tuberculosis-2025.pdf": "Tuberculosis (2025)",
    "FAA-H-8083-28B-Aviation-Weather-Handbook.pdf": "Aviation Weather Handbook (FAA-H-8083-28B)",
    "FAA-H-8083-30B-AMT-General.pdf": "Aviation Maintenance Technician Handbook — General (FAA-H-8083-30B)",
    "FAA-H-8083-31B-AMT-Airframe.pdf": "Aviation Maintenance Technician Handbook — Airframe (FAA-H-8083-31B)",
    "FAA-H-8083-32B-AMT-Powerplant.pdf": "Aviation Maintenance Technician Handbook — Powerplant (FAA-H-8083-32B)",
    "FAA-H-8083-3C-Airplane-Flying-Handbook.pdf": "Airplane Flying Handbook (FAA-H-8083-3C)",
    "FAA-H-8083-3C-Airplane-Flying-Handbook-Addendum-MOSAIC.pdf": "Airplane Flying Handbook — MOSAIC addendum",
    "FAA-H-8083-21-Helicopter-Flying-Handbook.pdf": "Helicopter Flying Handbook (FAA-H-8083-21)",
    "FAA-H-8083-25C-Pilots-Handbook-of-Aeronautical-Knowledge.pdf": "Pilot's Handbook of Aeronautical Knowledge (FAA-H-8083-25C)",
    "FAA-H-8083-25C-PHAK-Addendum-MOSAIC.pdf": "Pilot's Handbook of Aeronautical Knowledge — MOSAIC addendum",
    "FAA-H-8083-1B-Weight-and-Balance-Handbook.pdf": "Aircraft Weight and Balance Handbook (FAA-H-8083-1B)",
    "FAA-H-8083-1B-Weight-and-Balance-Addendum-MOSAIC.pdf": "Weight and Balance Handbook — MOSAIC addendum",
    "FAA-H-8083-15B-Instrument-Flying-Handbook.pdf": "Instrument Flying Handbook (FAA-H-8083-15B)",
    "FAA-H-8083-15B-Instrument-Flying-Addendum-A.pdf": "Instrument Flying Handbook — Addendum A",
    "FAA-H-8083-15B-Instrument-Flying-Addendum-B.pdf": "Instrument Flying Handbook — Addendum B",
})

# ---- 8 Nov 2026: the aeronautical chart map layer
EXTRA_LINKS["aerocharts"] = [("Open the charts on the library map", "/map/?layers=aero")]
NOTES["aerocharts"] = ("The chart PDFs are one enormous page each, so they're slow on a tablet; they're here for printing. "
                       "On the library map the same charts load only the part you're looking at. " + NOTES["aerocharts"])
FILES["aerocharts"] = FILES["aerocharts"] + ["maps/layers/aero-sectional.pmtiles", "maps/layers/aero-tac.pmtiles"]
FILE_NAMES.update({"aero-sectional.pmtiles": "Map tiles: sectional (used by the library map)",
                   "aero-tac.pmtiles": "Map tiles: terminal area charts (used by the library map)"})

# ---- 8 Nov 2026: the map beyond Washington, step 1 (streets, charts, shaded relief and contours for WA, OR, ID, MT)
NEW_ITEMS += [
    {"id": "relief", "s": "maps", "title": "Shaded relief and contour lines — Washington, Oregon, Idaho, Montana",
     "source": "USGS 3D Elevation Program", "url": "https://www.usgs.gov/3d-elevation-program", "format": "PMTiles", "tier": 1},
]
FILES["relief"] = ["maps/layers/relief.pmtiles", "maps/layers/contours.pmtiles"]
FILES["osm-pbf"] = ["maps/layers/streets.pmtiles"] + ["maps/%s-*.osm.pbf" % st for st in ("washington", "oregon", "idaho", "montana")]
FILES["charts"] = FILES["charts"] + ["maps/OR_ENCs.zip", "maps/OR_ENCProdCat_*.xml"]
MAP_ITEMS = set(MAP_ITEMS) | {"relief"}
MAP_LINK["relief"] = "/map/?layers=relief,contour&base=streets"
TITLES.update({
    "relief": "Shaded relief and contour lines — WA, OR, ID, MT",
    "osm-pbf": "Street map — Washington, Oregon, Idaho, Montana",
    "charts": "Nautical charts — Washington and Oregon waters",
    "aerocharts": "Aeronautical charts — the Northwest",
})
BLURBS.update({
    "relief": "Hills and valleys shaded on the library map, with contour lines every 200 ft (the 1,000 ft lines heavier and "
              "labeled), for all four states. Built from the USGS 30-meter elevation data. Clearest over the street map.",
    "osm-pbf": "Street map of Washington, Oregon, Idaho and Montana on the library map: roads, trails, water, buildings and "
               "place names, drawn from the library's own OpenStreetMap data.",
    "charts": "NOAA nautical charts for Washington and Oregon waters, the coast and the Columbia River included, on the "
              "library map: depths in feet, buoys, lights, rocks and wrecks. A reference, not for navigation.",
    "aerocharts": "The FAA's Seattle, Klamath Falls, Great Falls, Billings and Salt Lake City sectionals and the Seattle and "
                  "Portland terminal area charts on the library map, with the Seattle charts and the Northwest Chart "
                  "Supplement airport directory as printable PDFs. Charts expire: for reference, not navigation.",
})
FILE_NAMES.update({"relief.pmtiles": "Map tiles: shaded relief (used by the library map)",
                   "contours.pmtiles": "Map tiles: contour lines (used by the library map)",
                   "OR_ENCs.zip": "NOAA electronic charts, Oregon (S-57)"})

# ---- 9 Nov 2026: the map beyond Washington, step 2 (NAIP aerial photos for Idaho, Oregon and Montana; naip-state.sh)
# The statewide photos item names the states whose files are in staging, so each state shows up as its file arrives.
import os as _os
_NAIP_STATES = [(st, n) for st, n in (("wa", "Washington"), ("or", "Oregon"), ("id", "Idaho"), ("mt", "Montana"))
                if st == "wa" or _os.path.exists(_os.path.join(_S.STAGING, "maps/naip/%s-z16.pmtiles" % st))]
FILES["imagery-state"] = ["maps/naip/%s-z16.pmtiles" % st for st in ("wa", "or", "id", "mt")]
if len(_NAIP_STATES) > 1:
    _n = [n for _, n in _NAIP_STATES]
    _names = ", ".join(_n[:-1]) + " and " + _n[-1]
    TITLES["imagery-state"] = "Aerial imagery — " + ", ".join(_n)
    BLURBS["imagery-state"] = ("Aerial imagery of all of %s, about 1.6 m per pixel (USDA NAIP photos). Opens in the "
                               "map viewer." % _names)
FILE_NAMES.update({"%s-z16.pmtiles" % st: "Map tiles: %s aerial photos (used by the library map)" % n
                   for st, n in (("wa", "Washington"), ("or", "Oregon"), ("id", "Idaho"), ("mt", "Montana"))})

# ---- 12 Nov 2026: the shapes calculator (calcs/shapes.html, from calcs-src shapes.py)
CALC_GROUPS = [(g[0], g[1], g[2] + [("Shapes: area and perimeter", "/calcs/shapes.html#flat"),
                                    ("Shapes: volume and surface area", "/calcs/shapes.html#solid"),
                                    ("Triangle solver and roof pitch", "/calcs/shapes.html#tri")]) if g[0] == "Everyday" else g
               for g in CALC_GROUPS]
CALCS = [c for _, _, cs in CALC_GROUPS for c in cs]

# ---- 13 Nov 2026: stairs and railings (calcs/stairs.html, from apps/calcs/src/stairs.py): stringer layout and balusters
CALC_GROUPS = [(g[0], g[1], [(("Stair stringer", "/calcs/stairs.html#st") if c[0] == "Stairs" else c) for c in g[2]]
                + [("Baluster spacing", "/calcs/stairs.html#bal")]) if g[0] == "Build and shop" else g
               for g in CALC_GROUPS]
CALCS = [c for _, _, cs in CALC_GROUPS for c in cs]

# ---- 4 Dec 2026: the map's "Show on map" layers, built by maps/places/places-build.sh
FILES["osm-pbf"] = FILES["osm-pbf"] + ["maps/layers/places.pmtiles"]     # hospitals to springs, from OpenStreetMap (+ dams, mines, fish lakes)
FILES["soils"] = FILES["soils"] + ["maps/layers/crops.pmtiles"]          # USDA 2025 orchards, vineyards, berries

# ---- 16 Dec 2026: the big map (maps/bigmap/bigmap-build.sh): North America street by street, the rest of the world at
# town and main-road level under it, and the map's search box
FILES["osm-pbf"] = FILES["osm-pbf"] + ["maps/layers/world.pmtiles", "maps/search/places.sqlite"]
TITLES["osm-pbf"] = "Street map — North America, with the world (OpenStreetMap)"
BLURBS["osm-pbf"] = ("The library map's street map: every road, trail, river, lake and building in North America, and the rest "
                     "of the world at town and main-road level, drawn from the library's own OpenStreetMap data. The search "
                     "box at the top of the map finds towns, streets, trails, peaks, lakes, parks, airports, hospitals and "
                     "more, nearest first.")

# ---- 24 Dec 2026: library additions, round 2 (fetched by acquire/queue/fetch-queue.py). An item shows once its files are here.
NEW_ITEMS += [
    {"id": "doe-hb", "s": "shop", "title": "DOE Fundamentals Handbooks", "source": "US Department of Energy",
     "url": "https://www.energy.gov/ehss/doe-technical-standards-program", "format": "PDF", "tier": 2},
    {"id": "tcds", "s": "shop", "title": "Type certificate data sheets", "source": "FAA",
     "url": "https://drs.faa.gov/", "format": "PDF", "tier": 3},
    {"id": "aopa-asi", "s": "shop", "title": "AOPA safety advisors", "source": "AOPA Air Safety Institute",
     "url": "https://www.aopa.org/training-and-safety/air-safety-institute", "format": "PDF", "tier": 3},

    {"id": "sare", "s": "land", "title": "SARE soil and cover crop books", "source": "Sustainable Agriculture Research and Education",
     "url": "https://www.sare.org/resources/", "format": "PDF", "tier": 2},
    {"id": "fao", "s": "land", "title": "FAO small farm manuals", "source": "Food and Agriculture Organization of the UN",
     "url": "https://www.fao.org/publications", "format": "PDF", "tier": 2},
    {"id": "osu", "s": "land", "title": "OSU Extension publications", "source": "Oregon State University Extension Service",
     "url": "https://extension.oregonstate.edu/catalog", "format": "PDF", "tier": 2},
    {"id": "cawst", "s": "power", "title": "Biosand filter manuals", "source": "CAWST",
     "url": "https://washresources.cawst.org/", "format": "PDF", "tier": 2},
    {"id": "wa-cascadia", "s": "core", "title": "Washington catastrophic incident and Cascadia plans",
     "source": "Washington Emergency Management Division and FEMA", "url": "https://mil.wa.gov/plans", "format": "PDF", "tier": 1},
    {"id": "tides", "s": "maps", "title": "Tide tables 2027", "source": "NOAA",
     "url": "https://tidesandcurrents.noaa.gov/", "format": "PDF", "tier": 2},
    {"id": "statpearls", "s": "med", "title": "StatPearls", "source": "StatPearls Publishing, from NCBI Bookshelf (CC BY-NC-ND 4.0)",
     "url": "https://www.ncbi.nlm.nih.gov/books/NBK430685/", "format": "ZIM", "tier": 1},
    {"id": "wa-hazards", "s": "maps", "title": "Earthquake, tsunami, landslide and volcano maps", "source": "Washington DNR, Geology",
     "url": "https://geologyportal.dnr.wa.gov/", "format": "map layers", "tier": 1},
    {"id": "factbook", "s": "core", "title": "The World Factbook", "source": "CIA, saved by the factbook.json project",
     "url": "https://github.com/factbook/factbook.json", "format": "ZIM", "tier": 3},
]
SHELF_OF.update({"wa-cascadia": "security", "cawst": "water"})
FILES.update({
    "doe-hb": ["reference/fundamentals/doe/*.pdf"],
    "tcds": ["reference/aviation/type-certificates/*.pdf"],
    "aopa-asi": ["reference/aviation/aopa/*.pdf"],

    "sare": ["food/sare/*.pdf"],
    "fao": ["food/fao/**"],
    "osu": ["food/osu-extension/*.pdf"],
    "cawst": ["water/cawst/*.pdf"],
    "wa-cascadia": ["security/cascadia/*.pdf"],
    "tides": ["reference/navigation/tides-2027/*.pdf"],
    "factbook": ["reference/factbook/*.zim"],
    "statpearls": ["medical/statpearls/*.zim"],
    "wa-hazards": ["maps/layers/%s.pmtiles" % n for n in ("tsunami", "landslide", "liquefy", "faults", "volcano")],
})
MAP_ITEMS.add("wa-hazards")
MAP_LINK["wa-hazards"] = "/map/?layers=tsunami,volcano,faults"

EXTRA_LINKS["fao"] = [("Small-scale processing of fruits and vegetables", "/files/food/fao/4/x0209e/x0209e00.htm"),
                      ("Preventing post-harvest food losses", "/files/food/fao/4/x5039e/x5039e00.htm"),
                      ("The rabbit: husbandry, health and production", "/files/food/fao/4/x5082e/x5082e00.htm"),
                      ("Manual for the primary animal health care worker", "/files/food/fao/4/t0690e/t0690e00.htm")]
LIST_ONLY["fao"] = (".pdf",)
BLURBS.update({
    "doe-hb": "First-principles courses written for plant operators: electricity, heat and fluid flow, instruments, math, "
              "chemistry, engineering drawings, materials, machinery and nuclear physics.",
    "tcds": "The FAA's official limits for common light aircraft: engines, propellers, speeds, weights and fuel.",
    "aopa-asi": "Short safety guides for pilots from the AOPA Air Safety Institute.",

    "sare": "Building Soils for Better Crops and Managing Cover Crops Profitably: the standard handbooks on soil health and cover crops.",
    "fao": "Practical manuals for small farms: storing grain, processing fruit and vegetables, dairy cows, rabbits and other small "
           "animals, animal health and farm buildings.",
    "osu": "Oregon State's guides for this region: preserving food, vegetables, fruit trees, soil, poultry, sheep and goats, wells and "
           "woodland fire safety.",
    "cawst": "How to build, install and look after a household biosand water filter.",
    "wa-cascadia": "How the state and FEMA expect a Cascadia earthquake and tsunami response to unfold: transport, mass care, medical, "
                   "fuel and supplies, communications.",
    "tides": "NOAA's predicted high and low tides for every day of 2027 at stations around Puget Sound and the Strait. For reference, "
             "not navigation.",
    "statpearls": "About 8,400 medical articles written for clinicians: conditions, medicines, procedures and anatomy, with pictures and "
                  "references. More detailed than MedlinePlus.",
    "wa-hazards": "What the ground can do here, as layers on the map: tsunami depths and walking routes, landslides, ground that turns soft "
                  "in an earthquake, active faults, and volcano zones. Tap a spot to see what applies there.",
    "factbook": "The CIA's facts on every country, as they stood when the CIA took the Factbook offline in February 2026. Text only.",
})
NOTES["tcds"] = "Reference copies; the FAA revises these. Check the FAA's site for the current sheet before using one for maintenance."
FILE_NAMES.update({
    "DOE-HDBK-%d-%d%s.pdf" % (n, y, "%sVOL%d" % ("-" if n == 1013 else "_", v) if v else ""): "%s%s" % (t, ", volume %d" % v if v else "")
    for n, y, t, vols in ((1010, 92, "Classical physics", (0,)), (1011, 92, "Electrical science", (1, 2, 3, 4)),
                          (1012, 92, "Thermodynamics, heat transfer and fluid flow", (1, 2, 3)),
                          (1013, 92, "Instrumentation and control", (1, 2)), (1014, 92, "Mathematics", (1, 2)),
                          (1015, 93, "Chemistry", (1, 2)), (1016, 93, "Engineering symbology, prints and drawings", (1, 2)),
                          (1017, 93, "Material science", (1, 2)), (1018, 93, "Mechanical science", (1, 2)),
                          (1019, 93, "Nuclear physics and reactor theory", (1, 2))) for v in vols})

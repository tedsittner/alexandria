"""Page templates for the November 2026 design (from the approved mockup).

build.py builds the data (items, shelves, stats); this module turns it into pages. One look for every catalog
page: assets/alx.css. Every page has the same trail at the top (Library / Shelf) and the same bar at the bottom
(Library, Search, Map, Tools, Ask). Shelves are shown in config.SHELF_GROUPS, and a group's color (g-emer,
g-home, g-way, g-read on <body>) follows its shelves onto their pages.
"""
import html, urllib.parse
import config as C

# 24x24 stroke icons; the shelf icons themselves live in config.SHELVES
ICONS = {
    "wind": '<path d="M3 8.5h10.5a2.5 2.5 0 10-2.5-2.5M3 12.5h15a2.5 2.5 0 11-2.5 2.5M3 16.5h7"/>',
    "rad": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="1.6"/><path d="M12 9.5V4.5M14.2 13.3l4.3 2.5M9.8 13.3l-4.3 2.5"/>',
    "maps": '<path d="M9 3L3 5.5v15L9 18l6 3 6-2.5v-15L15 6 9 3z"/><path d="M9 3v15M15 6v15"/>',
    "water": '<path d="M12 3s6 6.4 6 10.4A6 6 0 016 13.4C6 9.4 12 3 12 3z"/>',
    "power": '<path d="M13 2L5 13.5h5.5L10 22l8-11.5h-5.5L13 2z"/>',
    "land": '<path d="M7 9h10l-1 11H8L7 9z"/><path d="M9 9V5.5h6V9M6 5.5h12"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
    "home": '<path d="M4 11l8-6.5 8 6.5"/><path d="M6 9.5V20h12V9.5"/><path d="M10 20v-5h4v5"/>',
    "tools": '<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/>'
             '<rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>',
    "mail": '<rect x="3.5" y="5.5" width="17" height="13" rx="2"/><path d="M4 7l8 6 8-6"/>',
    "ask": '<path d="M5 5h14v10H10l-4 4v-4H5z"/><path d="M10 9.2a2 2 0 113 1.7c-.6.3-1 .8-1 1.5"/><path d="M12 13.8v.1"/>',
    "calc": '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M8 7h8M8 11h2M11.5 11h1M15 11h1M8 14.5h2M11.5 14.5h1M15 14.5h1M8 18h2M11.5 18h1M15 18h1"/>',
    "radio": '<rect x="4" y="9" width="16" height="11" rx="2"/><path d="M8 9l9-5"/><circle cx="9" cy="14.5" r="2.2"/><path d="M14 13h3M14 16h3"/>',
    "sky": '<path d="M18 14.5A7 7 0 019.5 6a7 7 0 108.5 8.5z"/><path d="M17 4v3M15.5 5.5h3"/>',
    "games": '<rect x="4" y="4" width="16" height="16" rx="3"/><circle cx="9" cy="9" r="1.2"/><circle cx="15" cy="15" r="1.2"/>'
             '<circle cx="15" cy="9" r="1.2"/><circle cx="9" cy="15" r="1.2"/>',
    "dose": '<path d="M10.5 3.5l-7 7a4 4 0 005.7 5.7l7-7a4 4 0 00-5.7-5.7z"/><path d="M7 7l5.7 5.7"/>',
    "books": '<path d="M4 4h4v16H4zM10 4h4v16h-4z"/><path d="M15.5 5.2l3.8-1 3.2 15.2-3.8 1z"/>',
    "files": '<path d="M3 6.5A1.5 1.5 0 014.5 5H9l2 2h8.5A1.5 1.5 0 0121 8.5v9a1.5 1.5 0 01-1.5 1.5h-15A1.5 1.5 0 013 17.5z"/>',
    "inside": '<path d="M5 4h9l5 5v11H5z"/><path d="M14 4v5h5"/><circle cx="11" cy="14" r="2.6"/><path d="M13 16l2.2 2.2"/>',
    "tide": '<path d="M3 15c2 0 2-2 4.5-2s2.5 2 4.5 2 2-2 4.5-2 2.5 2 4.5 2"/><path d="M3 19c2 0 2-2 4.5-2s2.5 2 4.5 2 2-2 4.5-2 2.5 2 4.5 2"/>'
            '<path d="M12 4v6M9.5 7.5L12 10l2.5-2.5"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M5.6 18.4L7 17M17 7l1.4-1.4"/>',
    "status": '<path d="M4 13h3l2-5 4 10 2-5h5"/>',
    "read": '<path d="M5 4h10a3 3 0 013 3v13H8a3 3 0 01-3-3z"/><path d="M9 8h6M9 11.5h6"/>',
    "weather": '<path d="M7 18h10.5a3.5 3.5 0 00.4-7 5.5 5.5 0 00-10.6-1.2A4.2 4.2 0 007 18z"/><path d="M9 21l1-1.5M13 21l1-1.5"/>',
    "security": '<path d="M12 3l7 3v5.5c0 4.4-3 8-7 9.5-4-1.5-7-5.1-7-9.5V6l7-3z"/><path d="M9 12l2.2 2.2L15.5 10"/>',
}


def esc(s):
    return html.escape(str(s), quote=True)


def ic(name_or_paths, size=24, sw="1.7"):
    p = ICONS.get(name_or_paths, name_or_paths)
    return ('<svg class="ico" width="%d" height="%d" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="%s" '
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">%s</svg>') % (size, size, sw, p)


def group_of(shelf_id):
    for gid, gname, ids in C.SHELF_GROUPS:
        if shelf_id in ids:
            return gid, gname
    return "read", ""


# What the top-left link back to the home page says, on every page (3 Nov 2026: "Alexandria", never "Library").
# The catalog trail (crumb), Ask Alex and the calculator trail use this; build.py check_home_name() reports any page
# whose trail says something else. Pages from other packages (Mail, Weather, Night sky, Games, Kiwix search via
# alx-chrome-setup.sh) spell it out themselves: keep them saying Alexandria too.
HOME_NAME = "Alexandria"


# The bottom bar, one list for every page that carries it: the catalog pages (page() below), and the calculator and map
# pages, whose copies build.py rewrites at every build (sync_tabbars). Mail added 3 Nov 2026 (APP-18).
TABS = [("home", "Library", ""), ("search", "Search", "search/"), ("maps", "Map", "/map/"), ("tools", "Tools", "tools/"),
        ("mail", "Mail", "/mail/"), ("ask", "Ask", "ask/")]


def tabbar_links(tab, up=None):
    """The links inside the bar. up: the relative way back to the site root (catalog pages), or None for the
    absolute addresses that pages outside the catalog use."""
    def href(h):
        if h.startswith("/"):
            return h
        if up is None:
            return "/" + h
        return up + h if h else up or "./"
    return "".join('<a href="%s"%s>%s<span>%s</span></a>' % (
        href(h), ' aria-current="page"' if i == tab else "", ic(i, 24, "2.1" if i == tab else "1.7"), n) for i, n, h in TABS)


def tabbar(tab, up=None):
    return '<div class="tabbar"><nav aria-label="Main">%s</nav></div>' % tabbar_links(tab, up)


def page(title, body, depth, extra_head="", scripts="", g=None, tab="home"):
    """The shell for every catalog page: stylesheet, body (with its group color), the bottom bar."""
    up = "../" * depth
    bar = tabbar_links(tab, up)
    return ("<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1,viewport-fit=cover\">\n"
            "<meta name=\"theme-color\" content=\"#142233\">\n"
            "<title>%s</title>\n<script src=\"%sassets/theme.js\"></script>\n<link rel=\"stylesheet\" href=\"%sassets/alx.css\">\n%s</head>\n<body class=\"g-%s\">\n"
            "<main class=\"wrap\">\n%s\n</main>\n<div class=\"tabbar\"><nav aria-label=\"Main\">%s</nav></div>\n%s</body>\n</html>\n") % (
        esc(title), up, up, extra_head, g or "read", body, bar, scripts)


# Day or Night colors: the switch on Home and the System page (assets/theme.js remembers the choice on the device).
DAYNIGHT = ('<span class="daynight" role="group" aria-label="Screen colors">'
            '<button type="button" data-theme-set="light" aria-pressed="false">Day</button>'
            '<button type="button" data-theme-set="dark" aria-pressed="true">Night</button></span>')


def crumb(up, parts):
    """The trail at the top: Library / Shelf. parts: (label, href or None, show the group square)."""
    out = ['<a href="%s">%s</a>' % (up or "./", HOME_NAME)]
    for label, href, square in parts:
        inner = ('<span class="grp"><b></b>%s</span>' % esc(label)) if square else esc(label)
        out.append('<a href="%s">%s</a>' % (esc(href), inner) if href else inner)
    return '<nav class="crumb" aria-label="Where you are">%s</nav>' % "<span>/</span>".join(out)


def searchbox(up, placeholder, action="search/", hidden=None, fid="q", value=""):
    hid = "".join('<input type="hidden" name="%s" value="%s">' % (esc(k), esc(v)) for k, v in (hidden or {}).items())
    return ('<form class="search" action="%s%s" method="get" role="search">%s<label class="field">%s'
            '<span class="vh">%s</span><input id="%s" name="q" type="search" placeholder="%s" value="%s" autocomplete="off"></label>'
            '<button type="submit">Search</button></form>') % (
        up, action, hid, ic("search", 22), esc(placeholder), fid, esc(placeholder), esc(value))


def redirect(to, label):
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="refresh" content="0; url=%s">'
            '<title>%s</title></head><body style="background:#142233;color:#ece4d3;font-family:sans-serif">'
            '<p>This page has moved: <a style="color:#ece4d3" href="%s">%s</a>.</p></body></html>\n') % (esc(to), esc(label), esc(to), esc(label))

"""Conquest: Washington. The same game as rules/conquest.py (same turn, dice, cards and computer players) on a map of
Washington's 39 counties in eight regions. Dashed lines on the map are water crossings: ferries and bridges.
This module loads its own copy of conquest.py and gives it this map, so the two games never share state.
"""
import importlib.util
import os

ID = "conquestwa"
CATEGORY = "board"
TITLE = "Conquest: Washington"
BLURB = "World Conquest on a map of Washington's 39 counties: hold the Puget Sound, the Palouse or the Okanogan for bonus armies."
SEATS = (2, 4)
SEAT_NAMES = ["Player 1", "Player 2", "Player 3", "Player 4"]
LEVELS = ["easy", "medium", "hard"]
ASSETS = ["conquestmapwa.js", "conquest.js"]      # the map drawing and the World Conquest table, loaded before web/conquestwa.js
BOT_DELAY = 0.5

CONTINENTS = [("ns", "North Sound", 3), ("ps", "Puget Sound", 4), ("oc", "Olympic Coast", 2),
              ("sw", "Southwest", 3), ("nc", "North Central", 3), ("ne", "Northeast", 3),
              ("sc", "South Central", 3), ("se", "Southeast", 4)]
T = [  # id, name, region, neighbors (land borders, plus ferries and bridges), county FIPS code
    ("whatcom", "Whatcom", "ns", ["skagit", "okanogan", "sanjuan"], 53073),
    ("sanjuan", "San Juan", "ns", ["whatcom", "skagit"], 53055),
    ("skagit", "Skagit", "ns", ["whatcom", "sanjuan", "island", "snohomish", "chelan", "okanogan"], 53057),
    ("island", "Island", "ns", ["skagit", "snohomish", "jefferson"], 53029),
    ("snohomish", "Snohomish", "ns", ["skagit", "island", "king", "chelan", "kitsap"], 53061),
    ("king", "King", "ps", ["snohomish", "chelan", "kittitas", "pierce", "kitsap"], 53033),
    ("kitsap", "Kitsap", "ps", ["king", "snohomish", "pierce", "mason", "jefferson"], 53035),
    ("pierce", "Pierce", "ps", ["king", "kitsap", "mason", "thurston", "lewis", "yakima"], 53053),
    ("thurston", "Thurston", "ps", ["pierce", "mason", "graysharbor", "lewis"], 53067),
    ("mason", "Mason", "ps", ["kitsap", "pierce", "thurston", "graysharbor", "jefferson"], 53045),
    ("clallam", "Clallam", "oc", ["jefferson"], 53009),
    ("jefferson", "Jefferson", "oc", ["clallam", "graysharbor", "mason", "kitsap", "island"], 53031),
    ("graysharbor", "Grays Harbor", "oc", ["jefferson", "mason", "thurston", "lewis", "pacific"], 53027),
    ("pacific", "Pacific", "oc", ["graysharbor", "lewis", "wahkiakum"], 53049),
    ("lewis", "Lewis", "sw", ["pierce", "thurston", "graysharbor", "pacific", "wahkiakum", "cowlitz", "skamania", "yakima"], 53041),
    ("wahkiakum", "Wahkiakum", "sw", ["pacific", "lewis", "cowlitz"], 53069),
    ("cowlitz", "Cowlitz", "sw", ["wahkiakum", "lewis", "skamania", "clark"], 53015),
    ("clark", "Clark", "sw", ["cowlitz", "skamania"], 53011),
    ("skamania", "Skamania", "sw", ["clark", "cowlitz", "lewis", "yakima", "klickitat"], 53059),
    ("okanogan", "Okanogan", "nc", ["whatcom", "skagit", "chelan", "douglas", "grant", "lincoln", "ferry"], 53047),
    ("chelan", "Chelan", "nc", ["okanogan", "skagit", "snohomish", "king", "kittitas", "douglas"], 53007),
    ("douglas", "Douglas", "nc", ["chelan", "okanogan", "grant", "kittitas"], 53017),
    ("grant", "Grant", "nc", ["douglas", "okanogan", "lincoln", "adams", "franklin", "benton", "yakima", "kittitas"], 53025),
    ("ferry", "Ferry", "ne", ["okanogan", "stevens", "lincoln"], 53019),
    ("stevens", "Stevens", "ne", ["ferry", "pendoreille", "spokane", "lincoln"], 53065),
    ("pendoreille", "Pend Oreille", "ne", ["stevens", "spokane"], 53051),
    ("spokane", "Spokane", "ne", ["pendoreille", "stevens", "lincoln", "whitman"], 53063),
    ("lincoln", "Lincoln", "ne", ["ferry", "stevens", "spokane", "whitman", "adams", "grant", "okanogan"], 53043),
    ("kittitas", "Kittitas", "sc", ["king", "chelan", "douglas", "grant", "yakima"], 53037),
    ("yakima", "Yakima", "sc", ["kittitas", "grant", "benton", "klickitat", "skamania", "lewis", "pierce"], 53077),
    ("klickitat", "Klickitat", "sc", ["yakima", "benton", "skamania"], 53039),
    ("benton", "Benton", "sc", ["yakima", "grant", "franklin", "wallawalla", "klickitat"], 53005),
    ("adams", "Adams", "se", ["grant", "lincoln", "whitman", "franklin"], 53001),
    ("franklin", "Franklin", "se", ["adams", "grant", "benton", "wallawalla", "columbia", "whitman"], 53021),
    ("whitman", "Whitman", "se", ["spokane", "lincoln", "adams", "franklin", "columbia", "garfield", "asotin"], 53075),
    ("wallawalla", "Walla Walla", "se", ["benton", "franklin", "columbia"], 53071),
    ("columbia", "Columbia", "se", ["wallawalla", "franklin", "whitman", "garfield"], 53013),
    ("garfield", "Garfield", "se", ["columbia", "whitman", "asotin"], 53023),
    ("asotin", "Asotin", "se", ["garfield", "whitman"], 53003),
]
LABEL = {}      # hand-placed army badges for counties too small to hold one (filled in from the map; see tools/conquestwa_gen.py)

_spec = importlib.util.spec_from_file_location(__name__ + "_game", os.path.join(os.path.dirname(os.path.abspath(__file__)), "conquest.py"))
_g = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_g)
_g.use_map(T, CONTINENTS)
_g.WIN_TEXT = "Washington conquered"

IDS, IDX, NAME, CONT, ADJ, BONUS = _g.IDS, _g.IDX, _g.NAME, _g.CONT, _g.ADJ, _g.BONUS
new, waiting, turn, result, act, view, bot = _g.new, _g.waiting, _g.turn, _g.result, _g.act, _g.view, _g.bot

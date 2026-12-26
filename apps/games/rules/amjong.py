"""American-style mahjong, four players; the computer plays any empty seat. Played with the library's own
hand card (CARD below; written for TAP, not copied from any published card).

152 tiles: three suits 1-9 (craks, bams, dots), four winds, three dragons (red goes with craks, green with
bams, white with dots; white also stands for zero in the year hands), eight flowers and eight jokers.
Dealer starts with 14, everyone else 13. First the Charleston: pass three tiles right, across, then left;
if everyone agrees, a second Charleston (left, across, right); then an optional courtesy pass across (0-3).
Jokers are never passed. Then play: the dealer discards; each turn draw one and discard one. A discard can
be called to expose a pung, kong or quint (3, 4 or 5 alike) that is part of a hand on the card, or to win
(Mahjong). Jokers can stand in for any tile in a group of three or more, never in a single or a pair. If
someone has an exposed joker and you hold the tile it stands for, swap it on your turn. Concealed hands (C)
can't expose anything; they can only call the tile that wins.
Win with a hand that exactly matches a line on the card. The winner collects the hand's value from each
player; the discarder pays double, and on a self-drawn win everyone pays double. A hand with no jokers
(other than singles-and-pairs hands) counts double. Four hands (each player deals once); highest total wins.
"""
import itertools
import random

ID = "amjong"
CATEGORY = "tiles"
TITLE = "American Mahjong"
BLURB = "The American game with jokers, the Charleston and a hand card (our own). Four players or the computer."
SEATS = (1, 4)
FILL_TO = 4
SEAT_NAMES = ["East", "South", "West", "North"]
LEVELS = ["easy", "medium", "hard"]
BOT_DELAY = 0.5
ASSETS = ["mjtiles.js"]
SUITS = "mps"                                   # craks, dots, bams (codes shared with the other mahjong games)
SUITNAME = {"m": "Craks", "s": "Bams", "p": "Dots"}
DRAGON = {"m": "dR", "s": "dG", "p": "dW"}
HONORS = ["wE", "wS", "wW", "wN", "dR", "dG", "dW"]
TILES = [s + str(n) for s in SUITS for n in range(1, 10)] + HONORS + ["F", "J"]
ORDER = {t: i for i, t in enumerate(TILES)}
WINDS = ["wE", "wS", "wW", "wN"]
HANDS = 4
_sys = random.SystemRandom()

# ---------------------------------------------------------------- the card
# Each line: (section, pattern, value, concealed). Pattern groups are separated by spaces. A group is one
# symbol repeated (the count), with A, B or C at the end for its suit (three different suits). Symbols: 1-9 a
# number; x y z u v = some number and the next four after it; F flower; N E W S winds; D the dragon of the
# group's suit; O or 0 white dragon used as zero. A group of mixed symbols ("2026A", "2468B") is a row of singles.
CARD = [
    ("2026", "FF 2026A 2222B 6666C", 25, False),
    ("2026", "2222A OOO 2222B 666C", 30, False),
    ("2026", "FF 2026A 2026B DDDDC", 35, False),
    ("2026", "NN 2026A 2026B 2026C", 50, True),
    ("2468", "222A 4444A 666A 8888A", 25, False),
    ("2468", "FF 2222A 4444B 6666C", 25, False),
    ("2468", "FF 4444A 6666B 8888C", 25, False),
    ("2468", "22A 444A 66A 888A DDDDA", 30, False),
    ("2468", "FF 2468A 8888B 8888C", 30, False),
    ("Like numbers", "FF xxxxA xxxxB xxxxC", 25, False),
    ("Like numbers", "FFFF xxxA DDDDB xxxC", 30, False),
    ("Like numbers", "xxxA xxxxB xxxC DDDDA", 30, False),
    ("Runs", "FF xxxxA yyyyB zzzzC", 25, False),
    ("Runs", "FF xxxxA yyyyA zzzzA", 25, False),
    ("Runs", "xxxA yyyA xxxB yyyB DDC", 30, False),
    ("Runs", "FFF xyzA xxxxB yyyyC", 30, False),
    ("Runs", "xxA yyyA zzzzA uuuuuA", 40, False),
    ("13579", "11A 333A 5555A 777A 99A", 25, False),
    ("13579", "FF 1111A 3333B 5555C", 25, False),
    ("13579", "FF 5555A 7777B 9999C", 25, False),
    ("13579", "FFF 135A 7777B 9999C", 30, False),
    ("13579", "11A 33A 555A 777B 9999B", 30, False),
    ("369", "333A 6666A 999A DDDDA", 25, False),
    ("369", "FF 3333A 6666B 9999C", 25, False),
    ("369", "FF 33A 666A 999A 3333B", 30, False),
    ("Winds and dragons", "NNNN EEE WWW SSSS", 25, False),
    ("Winds and dragons", "FF NNN EEE WWW SSS", 25, False),
    ("Winds and dragons", "NNN SSS DDDDA DDDDB", 30, False),
    ("Winds and dragons", "FFFF DDDA DDDB DDDDC", 30, False),
    ("Winds and dragons", "EE WW NNN SSS xxxxA", 35, False),
    ("Quints", "xxxxxA NNNN xxxxxB", 40, False),
    ("Quints", "FFFFF xxxxA DDDDDA", 45, False),
    ("Singles and pairs", "NN EE WW SS xxA xxB xxC", 50, True),
    ("Singles and pairs", "FF 2468A 2468B 2468C", 50, True),
    ("Singles and pairs", "xxA yyA zzA uuA vvA DDB DDC", 50, True),
    ("Singles and pairs", "NN FF 13579A 13579B", 50, True),
]
OFF = {"x": 0, "y": 1, "z": 2, "u": 3, "v": 4}


def parse(pattern):
    groups = []
    for tok in pattern.split():
        suit = tok[-1] if tok[-1] in "ABC" else None
        body = tok[:-1] if suit else tok
        if len(set(body)) == 1:
            groups.append((body[0], len(body), suit))
        else:
            groups.extend((ch, 1, suit) for ch in body)
    assert sum(n for _, n, _ in groups) == 14, pattern
    return groups


def _tile(sym, suit, x):
    if sym in "123456789":
        return suit + sym
    if sym in OFF:
        return suit + str(x + OFF[sym])
    if sym == "F":
        return "F"
    if sym in "O0":
        return "dW"
    if sym == "D":
        return DRAGON[suit]
    return "w" + sym


def expand():
    """Every concrete hand on the card: list of dicts (line index, groups [(tile, n)], value, concealed, sp)."""
    out, seen = [], set()
    for li, (sec, pat, val, conc) in enumerate(CARD):
        gs = parse(pat)
        svars = sorted({s for _, _, s in gs if s})
        maxoff = max([OFF[s] for s, _, _ in gs if s in OFF] or [-1])
        xs = range(1, 10 - maxoff) if maxoff >= 0 else [0]
        for perm in itertools.permutations(SUITS, len(svars)):
            sm = dict(zip(svars, perm))
            for x in xs:
                groups = [(_tile(sym, sm.get(s), x), n) for sym, n, s in gs]
                key = (li, tuple(sorted(groups)))
                if key in seen:
                    continue
                seen.add(key)
                tot = {}
                for t, n in groups:
                    tot[t] = tot.get(t, 0) + n
                if not all(joker_ok(groups, t, v) for t, v in tot.items()):
                    continue
                out.append({"line": li, "groups": groups, "value": val, "concealed": conc, "sp": sec == "Singles and pairs"})
    return out


def joker_ok(groups, t, total):
    """Can a tile be needed more times than exist (a quint)? Only if jokers can make up the difference."""
    real = 8 if t == "F" else 4
    flex = sum(n for g, n in groups if g == t and n >= 3)
    strict = total - flex
    return strict <= real


CONCRETE = expand()


def match(H, concealed, exposures, jokers_ok=True):
    """How many more tiles hand H needs, given the concealed tiles and the exposures, or None if impossible.
    0 with 14 tiles in all means it's a winning hand."""
    groups = list(H["groups"])
    if exposures and H["concealed"]:
        return None
    for e in exposures:                       # every exposure must be one of the hand's groups
        for k, (t, n) in enumerate(groups):
            if t == e["tile"] and n == e["n"]:
                groups.pop(k)
                break
        else:
            return None
    have = {}
    jok = 0
    for t in concealed:
        if t == "J":
            jok += 1
        else:
            have[t] = have.get(t, 0) + 1
    strict, flex = {}, {}
    for t, n in groups:
        if n >= 3 and not H["sp"]:
            flex[t] = flex.get(t, 0) + n
        else:
            strict[t] = strict.get(t, 0) + n
    short = 0
    flex_short = 0
    for t in set(strict) | set(flex):
        h = have.get(t, 0)
        s = strict.get(t, 0)
        short += max(0, s - h)
        flex_short += max(0, flex.get(t, 0) - max(0, h - s))
    if H["sp"] and jok:
        return None if len(concealed) >= 14 else short + flex_short + jok
    return short + max(0, flex_short - jok)


def is_win(concealed, exposures):
    total = len(concealed) + sum(e["n"] for e in exposures)
    if total != 14:
        return None
    best = None
    for H in CONCRETE:
        if match(H, concealed, exposures) == 0:
            if best is None or H["value"] > best["value"]:
                best = H
    return best


def best_targets(concealed, exposures, k=5):
    sc = []
    for H in CONCRETE:
        d = match(H, concealed, exposures)
        if d is not None:
            sc.append((d, -H["value"], H["line"], H))
    sc.sort(key=lambda x: x[:3])
    return [(d, H) for d, _, _, H in sc[:k]]


def distinct_targets(concealed, exposures, k):
    """The closest hands, one per line of the card."""
    out, lines = [], set()
    for d, H in best_targets(concealed, exposures, 60):
        if H["line"] not in lines:
            lines.add(H["line"])
            out.append((d, H))
        if len(out) == k:
            break
    return out


def needed_tiles(H, concealed, exposures):
    """Tiles of H not yet covered (for showing the player what they still need)."""
    groups = list(H["groups"])
    for e in exposures:
        for k, (t, n) in enumerate(groups):
            if t == e["tile"] and n == e["n"]:
                groups.pop(k)
                break
    have = {}
    for t in concealed:
        have[t] = have.get(t, 0) + 1
    out = []
    for t, n in groups:
        use = min(n, have.get(t, 0))
        have[t] = have.get(t, 0) - use
        out += [t] * (n - use)
    return out


# ---------------------------------------------------------------- game flow
PASSES = [("right", 1), ("across", 2), ("left", 3), ("left", 3), ("across", 2), ("right", 1)]


def sort_tiles(ts):
    return sorted(ts, key=lambda t: ORDER[t])


def deal(st):
    wall = [s + str(n) for s in SUITS for n in range(1, 10) for _ in range(4)] + [h for h in HONORS for _ in range(4)] + ["F"] * 8 + ["J"] * 8
    _sys.shuffle(wall)
    st["wall"] = wall
    st["hands"] = [sort_tiles([wall.pop() for _ in range(13)]) for _ in range(4)]
    st["hands"][st["dealer"]].append(wall.pop())
    st["hands"][st["dealer"]] = sort_tiles(st["hands"][st["dealer"]])
    st["exposed"] = [[] for _ in range(4)]
    st["discards"] = []
    st["phase"] = "charleston"
    st["stage"] = 0
    st["picks"] = [None] * 4
    st["votes"] = [None] * 4
    st["turn"] = st["dealer"]
    st["drawn"] = None
    st["claim"] = None
    st["summary"] = None
    st["ready"] = []
    st["last"] = None


def new(nseats, rng=random):
    st = {"dealer": 0, "hand_no": 1, "scores": [0] * 4, "result": None, "draw_offer": None}
    deal(st)
    return st


def seat_wind(st, s):
    return WINDS[(s - st["dealer"]) % 4]


def stage_name(st):
    if st["phase"] == "vote":
        return "vote"
    if st["stage"] < 6:
        return PASSES[st["stage"]][0]
    return "courtesy"


def waiting(st):
    if st["result"]:
        return []
    if st["phase"] == "charleston":
        return [s for s in range(4) if st["picks"][s] is None]
    if st["phase"] == "vote":
        return [s for s in range(4) if st["votes"][s] is None]
    if st["phase"] == "discard":
        return [st["turn"]]
    if st["phase"] == "claim":
        return [int(s) for s in st["claim"]["options"] if s not in st["claim"]["resp"]]
    return [s for s in range(4) if s not in st["ready"]]


def turn(st):
    return st["turn"] if st["phase"] == "discard" and not st["result"] else None


def result(st):
    return st["result"]


def do_pass(st):
    stage = st["stage"]
    if stage < 6:
        off = PASSES[stage][1]
        gifts = st["picks"]
        for s in range(4):
            for t in gifts[s]:
                st["hands"][s].remove(t)
        for s in range(4):
            st["hands"][(s + off) % 4] += gifts[s]
    else:                                       # courtesy: across partners swap as many as the smaller offer
        for a in (0, 1):
            b = a + 2
            n = min(len(st["picks"][a]), len(st["picks"][b]))
            ga, gb = st["picks"][a][:n], st["picks"][b][:n]
            for t in ga:
                st["hands"][a].remove(t)
            for t in gb:
                st["hands"][b].remove(t)
            st["hands"][a] += gb
            st["hands"][b] += ga
    for s in range(4):
        st["hands"][s] = sort_tiles(st["hands"][s])
    st["picks"] = [None] * 4
    st["last"] = {"passed": stage_name(st)}
    if stage == 2:
        st["phase"] = "vote"
        st["votes"] = [None] * 4
        return
    if stage < 5:
        st["stage"] += 1
    elif stage == 5:
        st["stage"] = 6
    else:
        start_play(st)


def start_play(st):
    st["phase"] = "discard"
    st["turn"] = st["dealer"]
    st["drawn"] = None
    st["picks"] = [None] * 4


def draw(st, s):
    if not st["wall"]:
        end_hand(st, None)
        return False
    t = st["wall"].pop()
    st["hands"][s].append(t)
    st["drawn"] = t
    st["turn"] = s
    st["phase"] = "discard"
    return True


def exposure_options(st, s, tile):
    """Sizes (3, 4, 5) of exposure seat s could make with this discard, keeping some hand on the card possible."""
    if tile == "J":
        return []
    hand = st["hands"][s]
    nat, jok = hand.count(tile), hand.count("J")
    out = []
    for n in (3, 4, 5):
        if nat + jok < n - 1:
            continue
        use_nat = min(nat, n - 1)
        rest = list(hand)
        for _ in range(use_nat):
            rest.remove(tile)
        for _ in range(n - 1 - use_nat):
            rest.remove("J")
        exps = st["exposed"][s] + [{"tile": tile, "n": n, "j": n - 1 - use_nat}]
        if any(match(H, rest, exps) is not None for H in CONCRETE if not H["concealed"]):
            out.append(n)
    return out


def claim_options(st, s, tile):
    opts = []
    if tile != "J" and is_win(st["hands"][s] + [tile], st["exposed"][s]):
        opts.append("mahjong")
    opts += ["expose:%d" % n for n in exposure_options(st, s, tile)]
    return opts


def discard(st, s, t):
    st["hands"][s].remove(t)
    st["hands"][s] = sort_tiles(st["hands"][s])
    st["discards"].append({"t": t, "s": s})
    st["drawn"] = None
    st["last"] = {"seat": s, "discard": t}
    opts = {}
    for o in range(4):
        if o != s:
            c = claim_options(st, o, t)
            if c:
                opts[str(o)] = c
    if opts:
        st["claim"] = {"tile": t, "from": s, "options": opts, "resp": {}}
        st["phase"] = "claim"
    else:
        draw(st, (s + 1) % 4)


def resolve_claims(st):
    c = st["claim"]
    src, tile = c["from"], c["tile"]
    order = [(src + k) % 4 for k in range(1, 4)]
    choice = None
    for want in ("mahjong", "expose"):
        for o in order:
            r = c["resp"].get(str(o))
            if r and r.split(":")[0] == want:
                choice = (o, r)
                break
        if choice:
            break
    st["claim"] = None
    if not choice:
        draw(st, (src + 1) % 4)
        return
    o, r = choice
    st["discards"].pop()
    hand = st["hands"][o]
    if r == "mahjong":
        hand.append(tile)
        end_hand(st, o, tile=tile, discarder=src)
        return
    n = int(r.split(":")[1])
    use_nat = min(hand.count(tile), n - 1)
    for _ in range(use_nat):
        hand.remove(tile)
    for _ in range(n - 1 - use_nat):
        hand.remove("J")
    st["exposed"][o].append({"tile": tile, "n": n, "j": n - 1 - use_nat})
    st["last"] = {"seat": o, "exposed": n, "tile": tile}
    st["turn"] = o
    st["phase"] = "discard"
    st["drawn"] = None


def swaps(st, s):
    """Joker swaps open to seat s: list of [owner, exposure index, tile]."""
    hand = st["hands"][s]
    out = []
    for o in range(4):
        for k, e in enumerate(st["exposed"][o]):
            if e["j"] and e["tile"] in hand:
                out.append([o, k, e["tile"]])
    return out


def end_hand(st, winner, tile=None, discarder=None):
    st["phase"] = "summary"
    st["drawn"] = None
    if winner is None:
        st["summary"] = {"draw": True, "pay": [0] * 4}
    else:
        H = is_win(st["hands"][winner], st["exposed"][winner])
        jokers = st["hands"][winner].count("J") + sum(e["j"] for e in st["exposed"][winner])
        val = H["value"] * (2 if not jokers and not H["sp"] else 1)
        pay = [0] * 4
        for o in range(4):
            if o != winner:
                pay[o] = -val * (2 if discarder is None or o == discarder else 1)
        pay[winner] = -sum(pay)
        for i in range(4):
            st["scores"][i] += pay[i]
        sec, pat, v, conc = CARD[H["line"]]
        st["summary"] = {"winner": winner, "self_drawn": discarder is None, "discarder": discarder, "tile": tile,
                         "line": H["line"], "section": sec, "pattern": pat, "value": H["value"], "jokerless": not jokers and not H["sp"],
                         "pay": pay, "hand": sort_tiles(st["hands"][winner]), "exposed": st["exposed"][winner]}
    if st["hand_no"] >= HANDS:
        best = max(st["scores"])
        w = [i for i in range(4) if st["scores"][i] == best]
        st["result"] = {"winner": w[0] if len(w) == 1 else None, "winners": w, "totals": st["scores"], "why": "%d points" % best}


def act(st, seat, a):
    if st["result"]:
        raise ValueError("The game is over.")
    kind = a.get("type")
    if kind == "ready":
        if st["phase"] != "summary":
            raise ValueError("The hand isn't over.")
        if seat not in st["ready"]:
            st["ready"].append(seat)
        if len(st["ready"]) == 4:
            st["hand_no"] += 1
            st["dealer"] = (st["dealer"] + 1) % 4
            deal(st)
        return
    if st["phase"] == "charleston":
        if kind != "pass" or st["picks"][seat] is not None:
            raise ValueError("Choose the tiles to pass.")
        ts = a.get("tiles") or []
        if not isinstance(ts, list):
            raise ValueError("Choose the tiles to pass.")
        need = 3 if st["stage"] < 6 else None
        if need and len(ts) != 3:
            raise ValueError("Pass exactly three tiles.")
        if len(ts) > 3:
            raise ValueError("Pass at most three tiles.")
        if "J" in ts:
            raise ValueError("Jokers can't be passed.")
        h = list(st["hands"][seat])
        for t in ts:
            if t not in h:
                raise ValueError("Those tiles aren't all in your hand.")
            h.remove(t)
        st["picks"][seat] = list(ts)
        if all(p is not None for p in st["picks"]):
            do_pass(st)
        return
    if st["phase"] == "vote":
        if kind != "vote" or st["votes"][seat] is not None:
            raise ValueError("Say whether to do a second Charleston.")
        st["votes"][seat] = bool(a.get("yes"))
        if all(v is not None for v in st["votes"]):
            st["stage"] = 3 if all(st["votes"]) else 6
            st["phase"] = "charleston"
            st["last"] = {"vote": all(st["votes"])}
        return
    if st["phase"] == "claim":
        c = st["claim"]
        if kind != "claim" or str(seat) not in c["options"] or str(seat) in c["resp"]:
            raise ValueError("Nothing for you to call.")
        ch = a.get("choice") or "pass"
        if ch != "pass" and ch not in c["options"][str(seat)]:
            raise ValueError("You can't call that.")
        c["resp"][str(seat)] = None if ch == "pass" else ch
        ahead = [(c["from"] + k) % 4 for k in range(1, 4)]
        ahead = ahead[:ahead.index(seat)]
        win_now = ch == "mahjong" and all(str(o) in c["resp"] or "mahjong" not in c["options"].get(str(o), []) for o in ahead)
        if win_now or len(c["resp"]) == len(c["options"]):
            resolve_claims(st)
        return
    if st["phase"] != "discard" or seat != st["turn"]:
        raise ValueError("It isn't your turn.")
    hand = st["hands"][seat]
    if kind == "discard":
        t = a.get("tile")
        if t not in hand:
            raise ValueError("That tile isn't in your hand.")
        discard(st, seat, t)
        return
    if kind == "mahjong":
        if not is_win(hand, st["exposed"][seat]):
            raise ValueError("That hand isn't on the card yet.")
        end_hand(st, seat, tile=st["drawn"])
        return
    if kind == "swap":
        o, k = a.get("owner"), a.get("index")
        if [o, k] not in [x[:2] for x in swaps(st, seat)]:
            raise ValueError("There's no joker to swap there.")
        e = st["exposed"][o][k]
        hand.remove(e["tile"])
        hand.append("J")
        st["hands"][seat] = sort_tiles(hand)
        e["j"] -= 1
        st["last"] = {"seat": seat, "swap": e["tile"], "owner": o}
        return
    raise ValueError("Unknown action.")


def view(st, seat):
    v = {"phase": st["phase"], "stage": stage_name(st) if st["phase"] in ("charleston", "vote") else None, "turn": turn(st),
         "waiting": waiting(st), "dealer": st["dealer"], "hand_no": st["hand_no"], "hands": HANDS,
         "winds": [seat_wind(st, s) for s in range(4)], "exposed": st["exposed"], "discards": st["discards"][-40:],
         "ndiscards": len(st["discards"]), "wall": len(st["wall"]), "counts": [len(h) for h in st["hands"]], "scores": st["scores"],
         "last": st["last"], "summary": st["summary"], "ready": st["ready"], "result": st["result"], "draw_offer": None,
         "card": CARD, "picked": [p is not None for p in st["picks"]] if st["phase"] == "charleston" else None,
         "claim": {"tile": st["claim"]["tile"], "from": st["claim"]["from"]} if st["claim"] else None}
    if seat is not None:
        hand = st["hands"][seat]
        v["hand"] = hand
        mine = st["phase"] == "discard" and st["turn"] == seat
        v["drawn"] = st["drawn"] if mine else None
        v["can_mahjong"] = bool(mine and is_win(hand, st["exposed"][seat]))
        v["swaps"] = swaps(st, seat) if mine else []
        v["claim_opts"] = st["claim"]["options"].get(str(seat), []) if st["claim"] and str(seat) not in st["claim"]["resp"] else []
        v["my_pick"] = st["picks"][seat] if st["phase"] == "charleston" else None
        if st["phase"] != "summary":
            v["targets"] = [{"line": H["line"], "away": d, "need": needed_tiles(H, hand, st["exposed"][seat]), "tiles": [t for t, n in H["groups"] for _ in range(n)]}
                            for d, H in distinct_targets(hand, st["exposed"][seat], 3)]
    if st["phase"] == "summary":
        v["all_hands"] = st["hands"]
    return v


def card():
    """The card for the Rules sheet and the table: [(section, pattern, value, concealed)]."""
    return CARD


# ---------------------------------------------------------------- computer
def _keep_score(hand, exposures, level, rng):
    """Value of keeping each tile: how often it is used by the closest few hands on the card."""
    tg = best_targets(hand, exposures, {"easy": 2, "medium": 4, "hard": 6}[level])
    use = {}
    for rank, (d, H) in enumerate(tg):
        w = 1.0 / (1 + d) / (1 + rank * 0.3)
        left = {}
        for t in hand:
            left[t] = left.get(t, 0) + 1
        for t, n in H["groups"]:
            k = min(n, left.get(t, 0))
            if k:
                use[t] = use.get(t, 0) + w * k / max(1, hand.count(t))
                left[t] -= k
    return use


def bot(st, seat, level, rng=random):
    if st["result"] or seat not in waiting(st):
        return None
    hand = st["hands"][seat]
    if st["phase"] == "summary":
        return {"type": "ready"}
    if st["phase"] == "vote":
        return {"type": "vote", "yes": level != "easy" or rng.random() < 0.5}
    if st["phase"] == "charleston":
        if st["stage"] == 6:
            return {"type": "pass", "tiles": []}
        use = _keep_score(hand, [], level, rng)
        cands = sorted([t for t in hand if t != "J"], key=lambda t: (use.get(t, 0) + rng.random() * (0.6 if level == "easy" else 0.05)))
        return {"type": "pass", "tiles": cands[:3]}
    exps = st["exposed"][seat]
    if st["phase"] == "claim":
        opts = st["claim"]["options"][str(seat)]
        if "mahjong" in opts:
            return {"type": "claim", "choice": "mahjong"}
        tile = st["claim"]["tile"]
        now = best_targets(hand, exps, 1)
        nd = now[0][0] if now else 99
        for o in sorted(opts, reverse=True):
            n = int(o.split(":")[1])
            rest = list(hand)
            use_nat = min(rest.count(tile), n - 1)
            for _ in range(use_nat):
                rest.remove(tile)
            for _ in range(n - 1 - use_nat):
                rest.remove("J")
            after = best_targets(rest, exps + [{"tile": tile, "n": n, "j": n - 1 - use_nat}], 1)
            if after and after[0][0] < nd and (level != "easy" or rng.random() < 0.6):
                return {"type": "claim", "choice": o}
        return {"type": "claim", "choice": "pass"}
    if is_win(hand, exps):
        return {"type": "mahjong"}
    if level != "easy":
        for o, k, t in swaps(st, seat):
            return {"type": "swap", "owner": o, "index": k}
    use = _keep_score(hand, exps, level, rng)
    cands = sorted(set(t for t in hand if t != "J"), key=lambda t: (use.get(t, 0) + rng.random() * (0.6 if level == "easy" else 0.05)))
    return {"type": "discard", "tile": cands[0] if cands else hand[0]}

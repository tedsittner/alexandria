"""Riichi mahjong (Japanese rules), four players; the computer plays any empty seat.

136 tiles (no flowers, no red fives). Everyone starts with 25,000 points and holds 13 tiles; draw one,
discard one. Claims as in other mahjong: pon (three alike) or kan (four) from anyone, chi (a run) from the
player on your left, and ron (win on a discard). A winning hand is four sets and a pair, seven pairs or thirteen
orphans, and it must have at least one yaku (scoring pattern); dora (bonus tiles) add han but aren't a yaku.
Riichi: with a closed hand one tile from winning, put up 1,000 points and declare; from then on you can't
change your hand, but riichi is a yaku, and ura dora are counted if you win. Furiten: you can't win on a
discard if you've discarded any of your winning tiles yourself (or let one go by since your last turn, or at
all since declaring riichi); you can still win by drawing it.
Score: han and fu give the hand's base value (mangan and up are fixed amounts). One East round (each player
deals once; a dealer who wins or is ready when the wall runs out deals again). Highest score wins.
Implementation notes: the dead wall is 14 tiles at the end of the wall (dora indicators, kan replacements).
"""
import random

from .mahjong import (TILES, ORDER, sort_tiles, is_suit, terminal_or_honor, counts_of, decompositions,
                      seven_pairs, thirteen_orphans, shanten)

ID = "riichi"
CATEGORY = "tiles"
TITLE = "Riichi Mahjong"
BLURB = "Japanese mahjong: declare riichi, chase yaku and dora, mind the furiten. One East round."
SEATS = (1, 4)
FILL_TO = 4
SEAT_NAMES = ["East", "South", "West", "North"]
LEVELS = ["easy", "medium", "hard"]
BOT_DELAY = 0.5
ASSETS = ["mjtiles.js"]
WINDS = ["wE", "wS", "wW", "wN"]
START = 25000
MAX_HANDS = 12                  # a long run of repeat deals still ends the game
_sys = random.SystemRandom()


def dora_of(ind):
    if is_suit(ind):
        return ind[0] + str(int(ind[1]) % 9 + 1)
    if ind[0] == "w":
        return WINDS[(WINDS.index(ind) + 1) % 4]
    return {"dW": "dG", "dG": "dR", "dR": "dW"}[ind]


def simple(t):
    return is_suit(t) and t[1] not in "19"


def complete(concealed, melds):
    need = 4 - len(melds)
    if len(concealed) != need * 3 + 2:
        return False
    if not melds and (seven_pairs(concealed) or thirteen_orphans(concealed)):
        return True
    return bool(decompositions(concealed, need))


def waits(concealed13, melds):
    return [t for t in TILES if counts_of(concealed13 + [t])[ORDER[t]] <= 4 and complete(concealed13 + [t], melds)]


def closed(melds):
    return all(m["k"] == "ckong" for m in melds)


# ---------------------------------------------------------------- scoring
def _interpretations(concealed, melds, win, tsumo):
    """Every way to read a complete hand: list of (pair, sets, wait) where sets are (kind, first tile, open)."""
    out = []
    mel = [("pung" if m["k"] == "pung" else "kong" if m["k"] in ("kong", "ckong") else "chow",
            sort_tiles(m["t"])[0], m["k"] != "ckong") for m in melds]
    for pair, sets in decompositions(concealed, 4 - len(melds)):
        roles = []
        if pair == win:
            roles.append(("tanki", None))
        for k, (kind, t) in enumerate(sets):
            if kind == "pung" and t == win:
                roles.append(("shanpon", k))
            if kind == "chow" and t[0] == win[0]:
                a = int(t[1])
                v = int(win[1])
                if v == a + 1:
                    roles.append(("kanchan", k))
                elif v == a and a == 7 or v == a + 2 and a == 1:
                    roles.append(("penchan", k))
                elif v in (a, a + 2):
                    roles.append(("ryanmen", k))
        for wait, k in roles:
            ss = []
            for j, (kind, t) in enumerate(sets):
                ss.append((kind, t, wait == "shanpon" and j == k and not tsumo))   # a pung finished by ron counts as open
            out.append((pair, ss + mel, wait))
    return out


def score_hand(concealed, melds, win, tsumo, seat_wind, flags, dora_tiles, ura_tiles):
    """Best reading of a complete hand: dict(han, fu, yaku=[(name, han)], yakuman, base) or None if no yaku."""
    is_closed = closed(melds)
    tiles_all = list(concealed) + [t for m in melds for t in m["t"]]
    nd = sum(tiles_all.count(d) for d in dora_tiles)
    nu = sum(tiles_all.count(d) for d in ura_tiles) if flags.get("riichi") else 0
    common = []
    if flags.get("riichi"):
        common.append(("Riichi", 1))
    if flags.get("ippatsu"):
        common.append(("Ippatsu (win within a turn of riichi)", 1))
    if tsumo and is_closed:
        common.append(("Closed hand, self-drawn (menzen tsumo)", 1))
    if flags.get("haitei"):
        common.append(("Last tile from the wall (haitei)" if tsumo else "Last discard (houtei)", 1))
    if flags.get("rinshan"):
        common.append(("Win on a kan replacement (rinshan)", 1))
    if all(simple(t) for t in tiles_all):
        common.append(("All simples (tanyao)", 1))
    suits = set(t[0] for t in tiles_all if is_suit(t))
    honors = any(not is_suit(t) for t in tiles_all)
    flush = []
    if len(suits) == 1 and honors:
        flush = [("Half flush (honitsu)", 3 if is_closed else 2)]
    elif len(suits) == 1:
        flush = [("Full flush (chinitsu)", 6 if is_closed else 5)]

    cands = []
    ykm = []
    if all(not is_suit(t) for t in tiles_all):
        ykm.append(("All honors (tsuuiisou)", 13))
    if all(is_suit(t) and t[1] in "19" for t in tiles_all):
        ykm.append(("All terminals (chinroutou)", 13))
    if is_closed and not melds and thirteen_orphans(concealed):
        return {"han": 13, "fu": 0, "yaku": [("Thirteen orphans (kokushi)", 13)], "yakuman": True, "base": 8000}
    if is_closed and not melds and seven_pairs(concealed):
        ys = common + flush + [("Seven pairs (chiitoitsu)", 2)]
        if all(terminal_or_honor(t) for t in tiles_all):
            ys.append(("All terminals and honors (honroutou)", 2))
        cands.append((ys, 25))
    for pair, sets, wait in _interpretations(concealed, melds, win, tsumo):
        ys = list(common) + list(flush)
        y_ykm = list(ykm)
        pungs = [(k, t, o) for k, t, o in sets if k in ("pung", "kong")]
        chows = [(k, t, o) for k, t, o in sets if k == "chow"]
        yakuhai = 0
        for k, t, o in pungs:
            if t[0] == "d":
                ys.append(("Dragon pung (yakuhai)", 1))
                yakuhai += 1
            if t == "wE":
                ys.append(("Round wind pung (yakuhai)", 1))
            if t == seat_wind:
                ys.append(("Seat wind pung (yakuhai)", 1))
        pair_val = (pair[0] == "d") or pair == "wE" or pair == seat_wind
        pinfu = is_closed and len(chows) == 4 and not pair_val and wait == "ryanmen"
        if pinfu:
            ys.append(("All runs (pinfu)", 1))
        if is_closed:
            cs = sorted(t for _, t, _ in chows)
            dup = sum(cs.count(t) // 2 for t in set(cs))
            if dup >= 2:
                ys.append(("Two double runs (ryanpeikou)", 3))
            elif dup == 1:
                ys.append(("Double run (iipeikou)", 1))
        if len(pungs) == 4:
            ys.append(("All pungs (toitoi)", 2))
        concealed_pungs = sum(1 for k, t, o in pungs if not o)
        if concealed_pungs == 4:
            y_ykm.append(("Four concealed pungs (suuankou)", 13))
        elif concealed_pungs == 3:
            ys.append(("Three concealed pungs (sanankou)", 2))
        starts = {(t[0], t[1]) for _, t, _ in chows}
        if any(all((s, n) in starts for s in "mps") for n in "1234567"):
            ys.append(("Same run in all three suits (sanshoku)", 2 if is_closed else 1))
        if any(all((s, n) in starts for n in "147") for s in "mps"):
            ys.append(("Straight 1-9 (ittsu)", 2 if is_closed else 1))
        groups = [[t] if k != "chow" else [t, t[0] + str(int(t[1]) + 2)] for k, t, _ in sets]
        if all(any(terminal_or_honor(x) for x in gr) for gr in groups) and terminal_or_honor(pair) and chows:
            if honors:
                ys.append(("Terminal or honor in every set (chanta)", 2 if is_closed else 1))
            else:
                ys.append(("Terminal in every set (junchan)", 3 if is_closed else 2))
        if not chows and all(terminal_or_honor(t) for t in tiles_all) and honors and suits:
            ys.append(("All terminals and honors (honroutou)", 2))
        dr = [t for k, t, o in pungs if t[0] == "d"]
        if len(dr) == 3:
            y_ykm.append(("Big three dragons (daisangen)", 13))
        elif len(dr) == 2 and pair[0] == "d":
            ys.append(("Little three dragons (shousangen)", 2))
        wp = [t for k, t, o in pungs if t[0] == "w"]
        if len(wp) == 4:
            y_ykm.append(("Big four winds (daisuushii)", 13))
        elif len(wp) == 3 and pair[0] == "w":
            y_ykm.append(("Little four winds (shousuushii)", 13))
        if y_ykm:
            cands.append((y_ykm, -1))
            continue
        # fu
        if pinfu:
            fu = 20 if tsumo else 30
        else:
            fu = 20 + (10 if is_closed and not tsumo else 0) + (2 if tsumo else 0)
            for k, t, o in pungs:
                v = 2 if simple(t) else 4
                if not o:
                    v *= 2
                if k == "kong":
                    v *= 4
                fu += v
            if pair[0] == "d" or pair == "wE":
                fu += 2
            if pair == seat_wind:
                fu += 2
            if wait in ("kanchan", "penchan", "tanki"):
                fu += 2
            if fu == 20:
                fu = 30                  # an open hand of runs still counts 30
            fu = -(-fu // 10) * 10
        cands.append((ys, fu))
    best = None
    for ys, fu in cands:
        if fu == -1:
            han = 13 * len(ys)
            r = {"han": han, "fu": 0, "yaku": ys, "yakuman": True, "base": 8000 * len(ys)}
        else:
            if not ys:
                continue
            han = sum(h for _, h in ys)
            yk = list(ys)
            if nd:
                yk.append(("Dora", nd))
            if nu:
                yk.append(("Ura dora", nu))
            han += nd + nu
            r = {"han": han, "fu": fu, "yaku": yk, "yakuman": False, "base": base_points(han, fu)}
        if best is None or (r["base"], r["han"], r["fu"]) > (best["base"], best["han"], best["fu"]):
            best = r
    return best


def base_points(han, fu):
    if han >= 13:
        return 8000
    if han >= 11:
        return 6000
    if han >= 8:
        return 4000
    if han >= 6:
        return 3000
    if han >= 5:
        return 2000
    return min(2000, fu * 2 ** (han + 2))


def limit_name(han, base):
    return {8000: "Yakuman", 6000: "Sanbaiman", 4000: "Baiman", 3000: "Haneman", 2000: "Mangan"}.get(base) if base >= 2000 else None


def up100(x):
    return -(-x // 100) * 100


# ---------------------------------------------------------------- game flow
def deal(st):
    wall = [t for t in TILES for _ in range(4)]
    _sys.shuffle(wall)
    st["dead"] = wall[-14:]
    wall = wall[:-14]
    st["wall"] = wall
    st["kans"] = 0
    st["hands"] = [sort_tiles([wall.pop() for _ in range(13)]) for _ in range(4)]
    st["melds"] = [[] for _ in range(4)]
    st["discards"] = [[] for _ in range(4)]
    st["riichi"] = [None] * 4           # discard index where each player declared
    st["ippatsu"] = [False] * 4
    st["furiten_tmp"] = [False] * 4
    st["turn"] = st["dealer"]
    st["drawn"] = None
    st["claim"] = None
    st["summary"] = None
    st["ready"] = []
    st["last"] = None
    st["rinshan"] = False
    st["passed_by"] = [[], [], [], []]           # tiles others discarded since your last discard
    draw(st, st["dealer"])


def new(nseats, rng=random):
    st = {"dealer": 0, "hand_no": 1, "deals": 1, "honba": 0, "pot": 0, "scores": [START] * 4, "result": None, "draw_offer": None}
    deal(st)
    return st


def seat_wind(st, s):
    return WINDS[(s - st["dealer"]) % 4]


def indicators(st):
    return st["dead"][:1 + st["kans"]]


def dora(st):
    return [dora_of(t) for t in indicators(st)]


def ura(st):
    return [dora_of(t) for t in st["dead"][7:8 + st["kans"]]]


def draw(st, s, replacement=False):
    if replacement:
        t = st["dead"].pop()
        st["dead"].insert(5, st["wall"].pop(0))          # keep the dead wall at 14
        st["rinshan"] = True
    else:
        if not st["wall"]:
            exhaust(st)
            return False
        t = st["wall"].pop()
        st["rinshan"] = False
    st["hands"][s].append(t)
    st["drawn"] = t
    st["turn"] = s
    st["phase"] = "discard"
    return True


def waiting(st):
    if st["result"]:
        return []
    if st["phase"] == "discard":
        return [st["turn"]]
    if st["phase"] == "claim":
        return [int(s) for s in st["claim"]["options"] if s not in st["claim"]["resp"]]
    return [s for s in range(4) if s not in st["ready"]]


def turn(st):
    return st["turn"] if st["phase"] == "discard" and not st["result"] else None


def result(st):
    return st["result"]


def furiten(st, s):
    if st["furiten_tmp"][s]:
        return True
    hand = st["hands"][s]
    if len(hand) % 3 != 1:
        return False
    w = waits(hand, st["melds"][s])
    return any(t in st["discards"][s] for t in w) or any(t in w for t in st["passed_by"][s])


def win_score(st, s, tile, tsumo):
    hand = st["hands"][s] + ([] if tsumo else [tile])
    if not complete(hand, st["melds"][s]):
        return None
    flags = {"riichi": st["riichi"][s] is not None, "ippatsu": st["ippatsu"][s],
             "haitei": not st["wall"], "rinshan": tsumo and st["rinshan"]}
    return score_hand(hand, st["melds"][s], tile, tsumo, seat_wind(st, s), flags, dora(st), ura(st))


def claim_options(st, s, tile, discarder):
    hand = st["hands"][s]
    opts = []
    if not furiten(st, s) and win_score(st, s, tile, False):
        opts.append("win")
    if st["riichi"][s] is not None or not st["wall"]:
        return opts
    n = hand.count(tile)
    if n >= 2:
        opts.append("pung")
    if n >= 3:
        opts.append("kong")
    if s == (discarder + 1) % 4 and is_suit(tile):
        su, v = tile[0], int(tile[1])
        for a in (v - 2, v - 1, v):
            if a >= 1 and a + 2 <= 9:
                seq = [su + str(x) for x in (a, a + 1, a + 2)]
                if all(x in hand for x in seq if x != tile):
                    opts.append("chow:" + seq[0])
    return opts


def own_kongs(st, s):
    if not st["wall"] or st["kans"] >= 4:
        return []
    hand = st["hands"][s]
    out = [t for t in set(hand) if hand.count(t) == 4]
    for m in st["melds"][s]:
        if m["k"] == "pung" and m["t"][0] in hand:
            out.append(m["t"][0])
    if st["riichi"][s] is not None:
        # in riichi: only a closed kan of the tile just drawn that doesn't change the waits
        d = st["drawn"]
        before = waits([x for x in hand if x != d] + [d] * (hand.count(d) - 1), st["melds"][s]) if d else []
        ok = []
        for t in out:
            if t != d or any(m["k"] == "pung" and m["t"][0] == t for m in st["melds"][s]):
                continue
            rest = [x for x in hand if x != t]
            if sorted(waits(rest, st["melds"][s] + [{"k": "ckong", "t": [t] * 4}])) == sorted(before):
                ok.append(t)
        out = ok
    return sorted(set(out), key=lambda t: ORDER[t])


def riichi_discards(st, s):
    """Tiles you can discard to declare riichi (closed hand, ready after the discard)."""
    if st["riichi"][s] is not None or not closed(st["melds"][s]) or st["scores"][s] < 1000 or len(st["wall"]) < 4:
        return []
    hand = st["hands"][s]
    out = []
    for t in sorted(set(hand), key=lambda t: ORDER[t]):
        rest = list(hand)
        rest.remove(t)
        if shanten(rest, st["melds"][s]) == 0 and waits(rest, st["melds"][s]):
            out.append(t)
    return out


def discard(st, s, t, riichi=False):
    st["hands"][s].remove(t)
    st["hands"][s] = sort_tiles(st["hands"][s])
    st["discards"][s].append(t)
    st["drawn"] = None
    st["rinshan"] = False
    if st["riichi"][s] is None:                   # in riichi, a missed winning tile stays missed
        st["furiten_tmp"][s] = False
        st["passed_by"][s] = []
    if st["ippatsu"][s] and not riichi:
        st["ippatsu"][s] = False
    if riichi:
        st["riichi"][s] = len(st["discards"][s]) - 1
        st["ippatsu"][s] = True
        st["scores"][s] -= 1000
        st["pot"] += 1000
    st["last"] = {"seat": s, "discard": t, "riichi": riichi}
    opts = {}
    for o in range(4):
        if o != s:
            c = claim_options(st, o, t, s)
            if c:
                opts[str(o)] = c
    for o in range(4):                            # a riichi hand that lets its winning tile go is furiten for good
        if o != s:
            st["passed_by"][o].append(t)
    if opts:
        st["claim"] = {"tile": t, "from": s, "options": opts, "resp": {}}
        st["phase"] = "claim"
    else:
        draw(st, (s + 1) % 4)


def resolve_claims(st):
    c = st["claim"]
    src, tile = c["from"], c["tile"]
    order = [(src + k) % 4 for k in range(1, 4)]
    for o in order:                               # passing up a win: furiten until your next discard (riichi: for good)
        if "win" in c["options"].get(str(o), []) and c["resp"].get(str(o)) != "win":
            st["furiten_tmp"][o] = True
    choice = None
    for want in ("win", "kong", "pung", "chow"):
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
    if r == "win":
        end_win(st, o, tile, discarder=src)
        return
    st["discards"][src].pop()
    st["ippatsu"] = [False] * 4                   # any call breaks ippatsu
    hand = st["hands"][o]
    if r in ("pung", "kong"):
        k = 2 if r == "pung" else 3
        for _ in range(k):
            hand.remove(tile)
        st["melds"][o].append({"k": r, "t": [tile] * (k + 1), "from": src})
        st["last"] = {"seat": o, "claimed": r, "tile": tile}
        if r == "kong":
            st["kans"] += 1
            draw(st, o, replacement=True)
            return
    else:
        first = r.split(":")[1]
        seq = [first[0] + str(int(first[1]) + i) for i in range(3)]
        for x in seq:
            if x != tile:
                hand.remove(x)
        st["melds"][o].append({"k": "chow", "t": seq, "from": src})
        st["last"] = {"seat": o, "claimed": "chow", "tile": tile}
    st["turn"] = o
    st["phase"] = "discard"
    st["drawn"] = None
    st["rinshan"] = False


def end_win(st, w, tile, discarder=None):
    tsumo = discarder is None
    sc = win_score(st, w, tile, tsumo)
    if not tsumo:
        st["hands"][w].append(tile)
    base = sc["base"]
    dealer = w == st["dealer"]
    pay = [0] * 4
    hb = st["honba"]
    if tsumo:
        for o in range(4):
            if o == w:
                continue
            amt = up100(base * 2) if dealer or o == st["dealer"] else up100(base)
            pay[o] = -(amt + 100 * hb)
    else:
        pay[discarder] = -(up100(base * (6 if dealer else 4)) + 300 * hb)
    pay[w] = -sum(pay) + st["pot"]
    st["pot"] = 0
    for i in range(4):
        st["scores"][i] += pay[i]
    st["summary"] = {"winner": w, "self_drawn": tsumo, "discarder": discarder, "tile": tile, "han": sc["han"], "fu": sc["fu"],
                     "yaku": sc["yaku"], "limit": limit_name(sc["han"], base) if not sc["yakuman"] else "Yakuman",
                     "pay": pay, "hand": sort_tiles(st["hands"][w]), "melds": st["melds"][w],
                     "ura": st["dead"][7:8 + st["kans"]] if st["riichi"][w] is not None else []}
    next_deal(st, repeat=dealer)


def exhaust(st):
    ten = [s for s in range(4) if len(st["hands"][s]) % 3 == 1 and waits(st["hands"][s], st["melds"][s])]
    pay = [0] * 4
    if 0 < len(ten) < 4:
        for s in range(4):
            pay[s] = 3000 // len(ten) if s in ten else -3000 // (4 - len(ten))
    for i in range(4):
        st["scores"][i] += pay[i]
    st["summary"] = {"draw": True, "tenpai": ten, "pay": pay}
    next_deal(st, repeat=st["dealer"] in ten, drawn=True)


def next_deal(st, repeat, drawn=False):
    st["phase"] = "summary"
    st["drawn"] = None
    st["claim"] = None
    st["next"] = {"repeat": repeat, "drawn": drawn}
    over = min(st["scores"]) < 0 or st["hand_no"] >= MAX_HANDS or (not repeat and st["deals"] >= 4)
    if over:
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
            nx = st["next"]
            st["hand_no"] += 1
            st["honba"] = st["honba"] + 1 if nx["repeat"] or nx["drawn"] else 0
            if not nx["repeat"]:
                st["dealer"] = (st["dealer"] + 1) % 4
                st["deals"] += 1
            deal(st)
        return
    if st["phase"] == "claim":
        c = st["claim"]
        if kind != "claim" or str(seat) not in c["options"] or str(seat) in c["resp"]:
            raise ValueError("Nothing for you to claim.")
        ch = a.get("choice") or "pass"
        if ch != "pass" and ch not in c["options"][str(seat)]:
            raise ValueError("You can't claim that.")
        c["resp"][str(seat)] = None if ch == "pass" else ch
        ahead = [(c["from"] + k) % 4 for k in range(1, 4)]
        ahead = ahead[:ahead.index(seat)]
        win_now = ch == "win" and all(str(o) in c["resp"] or "win" not in c["options"].get(str(o), []) for o in ahead)
        if win_now or len(c["resp"]) == len(c["options"]):
            resolve_claims(st)
        return
    if st["phase"] != "discard" or seat != st["turn"]:
        raise ValueError("It isn't your turn.")
    hand = st["hands"][seat]
    if kind in ("discard", "riichi"):
        t = a.get("tile")
        if t not in hand:
            raise ValueError("That tile isn't in your hand.")
        if st["riichi"][seat] is not None and t != st["drawn"]:
            raise ValueError("After riichi you discard each tile you draw (unless it wins).")
        if kind == "riichi" and t not in riichi_discards(st, seat):
            raise ValueError("You can declare riichi only with a closed hand that's one tile from winning after this discard.")
        discard(st, seat, t, riichi=kind == "riichi")
        return
    if kind == "tsumo":
        if not win_score(st, seat, st["drawn"], True):
            raise ValueError("That hand has no yaku, so it can't win." if complete(hand, st["melds"][seat]) else "That isn't a winning hand yet.")
        end_win(st, seat, st["drawn"])
        return
    if kind == "kong":
        t = a.get("tile")
        if t not in own_kongs(st, seat):
            raise ValueError("You can't make a kan with that.")
        pung = next((m for m in st["melds"][seat] if m["k"] == "pung" and m["t"][0] == t), None)
        if pung:
            hand.remove(t)
            pung["k"] = "kong"
            pung["t"].append(t)
        else:
            for _ in range(4):
                hand.remove(t)
            st["melds"][seat].append({"k": "ckong", "t": [t] * 4, "from": seat})
        st["ippatsu"] = [False] * 4
        st["kans"] += 1
        st["last"] = {"seat": seat, "claimed": "kong", "tile": t}
        draw(st, seat, replacement=True)
        return
    raise ValueError("Unknown action.")


def view(st, seat):
    v = {"phase": st["phase"], "turn": turn(st), "waiting": waiting(st), "dealer": st["dealer"], "hand_no": st["hand_no"],
         "deals": st["deals"], "honba": st["honba"], "pot": st["pot"], "indicators": indicators(st), "dora": dora(st),
         "winds": [seat_wind(st, s) for s in range(4)], "melds": st["melds"], "discards": st["discards"], "wall": len(st["wall"]),
         "riichi": st["riichi"], "counts": [len(h) for h in st["hands"]], "scores": st["scores"], "last": st["last"],
         "summary": st["summary"], "ready": st["ready"], "result": st["result"], "draw_offer": None,
         "claim": {"tile": st["claim"]["tile"], "from": st["claim"]["from"]} if st["claim"] else None}
    if seat is not None:
        hand = st["hands"][seat]
        v["hand"] = hand
        mine = st["phase"] == "discard" and st["turn"] == seat
        v["drawn"] = st["drawn"] if mine else None
        v["can_tsumo"] = bool(mine and st["drawn"] and win_score(st, seat, st["drawn"], True))
        v["no_yaku"] = bool(mine and not v["can_tsumo"] and complete(hand, st["melds"][seat]))
        v["kongs"] = own_kongs(st, seat) if mine else []
        v["riichi_ok"] = riichi_discards(st, seat) if mine else []
        v["claim_opts"] = st["claim"]["options"].get(str(seat), []) if st["claim"] and str(seat) not in st["claim"]["resp"] else []
        if len(hand) % 3 == 1 and st["phase"] != "summary":
            v["waits"] = waits(hand, st["melds"][seat])
            v["furiten"] = bool(v["waits"]) and furiten(st, seat)
    if st["phase"] == "summary":
        v["all_hands"] = st["hands"]
    return v


# ---------------------------------------------------------------- computer
def best_discard(st, s, level, rng):
    hand = st["hands"][s]
    melds = st["melds"][s]
    seen = counts_of([t for d in st["discards"] for t in d] + [t for ms in st["melds"] for m in ms for t in m["t"]])
    danger = [o for o in range(4) if o != s and st["riichi"][o] is not None]
    dor = dora(st)
    best, bv = None, None
    for t in sorted(set(hand), key=lambda t: ORDER[t]):
        rest = list(hand)
        rest.remove(t)
        sh = shanten(rest, melds)
        v = sh * 10
        if level != "easy":
            v += (1 if not terminal_or_honor(t) else 0) * 0.5 - seen[ORDER[t]] * 0.3 + (2 if t in dor else 0)
            if not is_suit(t) and t[0] == "d" and hand.count(t) == 1:
                v -= 0.5
        if danger and level == "hard" and sh >= 1:
            safe = all(t in st["discards"][o] for o in danger)
            v += -30 if safe else 0
        v += rng.random() * (6 if level == "easy" else 0.2)
        if bv is None or v < bv:
            best, bv = t, v
    return best


def bot(st, seat, level, rng=random):
    if st["result"] or seat not in waiting(st):
        return None
    if st["phase"] == "summary":
        return {"type": "ready"}
    if st["phase"] == "claim":
        opts = st["claim"]["options"][str(seat)]
        if "win" in opts:
            return {"type": "claim", "choice": "win"}
        tile = st["claim"]["tile"]
        yakuhai = tile[0] == "d" or tile == "wE" or tile == seat_wind(st, seat)
        if "pung" in opts and yakuhai and level != "easy":
            return {"type": "claim", "choice": "pung"}
        if "pung" in opts and level == "easy" and rng.random() < 0.25 and yakuhai:
            return {"type": "claim", "choice": "pung"}
        return {"type": "claim", "choice": "pass"}
    hand = st["hands"][seat]
    if st["drawn"] and win_score(st, seat, st["drawn"], True):
        return {"type": "tsumo"}
    if st["riichi"][seat] is not None:
        ks = own_kongs(st, seat)
        if ks and level == "hard":
            return {"type": "kong", "tile": ks[0]}
        return {"type": "discard", "tile": st["drawn"]}
    ks = [t for t in own_kongs(st, seat) if hand.count(t) == 4]
    if ks and level != "easy":
        return {"type": "kong", "tile": ks[0]}
    rd = riichi_discards(st, seat)
    t = best_discard(st, seat, level, rng)
    if rd and (level != "easy" or rng.random() < 0.6):
        return {"type": "riichi", "tile": t if t in rd else rd[0]}
    return {"type": "discard", "tile": t}

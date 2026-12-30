"""Poker (Texas Hold'em, Omaha, Pineapple) : table de 2 à 9 places, jetons FICTIFS (SPEC poker, 30.12.2026).

Le serveur fait tout : paquet mélangé par secrets.SystemRandom, mises validées, pots, abattage. Seule view() sort vers
le navigateur : jamais une carte d'un autre (seulement leur nombre), ni le paquet, ni une carte avant son heure, ni un
gid. Tout passe sous le verrou unique des jeux (@serialized) ; l'état n'a que des types JSON (pas de set, de tuple ni
de clé entière) et des échéances en float (la pause de games.py les décale).

Jetons : gratuits, sans valeur, propres à la partie ; aucun achat, don ni transfert. Seuls mouvements : blindes et
mises → pot, pot → gagnants, mise non suivie → son auteur, recharge gratuite plafonnée, abandon de tournoi (jetons
retirés du jeu, donnés à personne).
"""
import math
import secrets
import time
from functools import wraps

from . import poker_hands as H
from .game_lock import LOCK

RNG = secrets.SystemRandom()

STREET_GAP, RUNOUT_GAP, RIVER_PAUSE = 1.0, 1.5, 0.4
DISCARD_SECS, OFFER_SECS, CLOCK_SECS, OFFLINE_SECS = 20.0, 30.0, 30.0, 30.0
CLOCK_AFTER, SKIP_AFTER, NEXT_AFTER = 60.0, 30.0, 1.5
LOG_SIZE = 80
LADDER = [(10, 20), (15, 30), (25, 50), (50, 100), (75, 150), (100, 200), (150, 300), (200, 400), (300, 600),
          (400, 800), (600, 1200), (800, 1600), (1000, 2000), (1500, 3000), (2000, 4000)]
SPEED = {"fast": 1.0, "normal": 1.5, "long": 2.0}
VARIANTS = {"nlhe": ("Texas Hold'em", 2), "plo": ("Omaha", 4), "pine": ("Pineapple", 3)}
FORMATS = {"libre": "Partie libre", "tournoi": "Tournoi", "eclair": "Éclair"}
BLINDS = {"5/10": (5, 10), "10/20": (10, 20), "25/50": (25, 50)}
SIZES = range(2, 10)
FACES = {"J": "Valet", "Q": "Dame", "K": "Roi", "A": "As"}
SUITS = {"C": "trèfle", "D": "carreau", "H": "cœur", "S": "pique"}
AHEAD = {"checkfold": "Parole ou couché", "check": "Parole", "call": "Suivre", "callany": "Suivre tout",
         "fold": "Se coucher"}
LOBBY_KEYS = {"variant", "structure", "discard_at", "format", "size", "start_stack", "blinds", "speed", "rebuy_max",
              "entry", "think", "bank", "help", "open_showdown", "confirm_allin", "burn", "random_seats"}
BETWEEN_KEYS = {"size", "entry", "think", "bank", "help", "open_showdown", "confirm_allin", "blinds"}


class PokerError(Exception):
    pass


class Stale(PokerError):
    """Le jeton de mise a changé entre l'affichage et le toucher : refus silencieux côté écran."""


def _now() -> float:
    return time.time()


def serialized(fn):
    @wraps(fn)
    def call(*args, **kwargs):
        with LOCK:
            return fn(*args, **kwargs)
    return call


def card(c: str) -> dict:
    r, s = c[:-1], c[-1]
    return {"id": c, "rank": r, "suit": s, "red": s in "HD", "label": f"{FACES.get(r, r)} de {SUITS[s]}"}


# ───────────────────────────── état ─────────────────────────────
def _defaults(fmt: str = "libre") -> dict:
    base = {"variant": "nlhe", "structure": "nl", "discard_at": "flop", "format": fmt, "size": 7, "start_stack": 1000,
            "unit": 5, "sb": 5, "bb": 10, "ante": 0, "level": 0, "speed": "normal", "hands_in_level": 0,
            "late_levels": 3, "rebuy_max": 3, "entry": "post", "think": 0, "bank": 0, "help": "all",
            "help_next": None, "open_showdown": False, "confirm_allin": True, "burn": True, "random_seats": False,
            "last_round": None}
    if fmt == "tournoi":
        base.update(sb=10, bb=20, rebuy_max=1, think=45, bank=60, random_seats=True)
    if fmt == "eclair":
        base.update(sb=10, bb=20, start_stack=500, rebuy_max=0, think=45, bank=60, random_seats=True, size=6,
                    speed="fast")
    return base


def _fresh_hand() -> dict:
    return {"street": "idle", "button": None, "sb_seat": None, "bb_seat": None, "dead_sb": False,
            "dead_button": False, "prev_payers": [], "dealt": [], "deck": [], "burn_pile": [], "hole": {},
            "board": [], "folded": [], "allin": [], "discarded": {}, "street_commit": {}, "hand_commit": {},
            "current_bet": 0, "last_full_raise": 0, "acted": {}, "to_act": None, "turn_at": None,
            "last_aggressor": None, "clock": None, "ahead": {}, "ahead_dropped": {}, "ahead_done": {}, "made": {},
            "outs": {}, "pots": [], "due": None, "runout": False, "next_at": None, "hand_end_at": None, "acts": {},
            "shown": {}, "results": None, "blinds_of": {}, "discard_done": False}


@serialized
def init(g: dict):
    g["options"]["sips"] = 0  # jamais de gorgées au poker
    s = _defaults()
    s.update(seats=[{"gid": None} for _ in range(s["size"])], people={}, names={}, pids={}, waitlist=[], offer=None,
             busted=[], hand_no=0, deal="00000000", act=0, removed=0, log=[], seq=0, notice="", scores={},
             ranking=None, stood=[], offered=[])
    s.update(_fresh_hand())
    g["poker"] = s


def _s(g: dict) -> dict:
    if g.get("type") != "poker" or "poker" not in g:
        raise PokerError("Ce n'est pas une partie de poker")
    return g["poker"]


def _player(g, gid):
    return next((p for p in g["players"] if p["id"] == gid), None)


def _name(g, s, gid):
    p = _player(g, gid)
    return p["name"] if p else s["names"].get(gid, "Joueur parti")


def _away(g, gid) -> bool:
    p = _player(g, gid)
    return bool(p.get("away")) if p else True


def _seat_of(s, gid):
    return next((i for i, x in enumerate(s["seats"]) if x["gid"] == gid), None)


def _gid_at(s, seat):
    return s["seats"][seat]["gid"] if seat is not None and 0 <= seat < len(s["seats"]) else None


def _token(s) -> str:
    return f"{s['deal']}:{s['act']}"


def _log(s, k, **kw):
    s["seq"] += 1
    s["log"].append({"n": s["seq"], "k": k, **kw, "t": _now()})
    del s["log"][:-LOG_SIZE]
    return s["seq"]


def _tourney(s) -> bool:
    return s["format"] != "libre"


def _person(s, gid):
    return s["people"][gid]


def _new_person(s) -> dict:
    return {"stack": s["start_stack"], "given": s["start_stack"], "rebuys": 0, "hands": 0, "status": "in",
            "choice": None, "wait": None, "sat_out": False, "free": False, "asked": False, "missed_bb": False,
            "timeouts": 0, "bank_left": s["bank"], "rebuy_pending": False, "stand_after": False, "broke_hands": 0,
            "leaving": False, "start": s["start_stack"], "quit": False, "reentry": None}


def _live(s):
    return [p for p in s["dealt"] if p not in s["folded"]]


def _active(s):
    return [p for p in s["dealt"] if p not in s["folded"] and p not in s["allin"]]


def _sc(s, gid):
    return s["street_commit"].get(gid, 0)


def _stack(s, gid):
    return s["people"][gid]["stack"]


def to_call(s, gid) -> int:
    """Montant à suivre, plafonné par ce que les autres peuvent encore mettre (règle des salles, § 6.4)."""
    active = _active(s)
    others = [q for q in _live(s) if q != gid]
    if not others:
        return 0
    m = max(_sc(s, q) + (_stack(s, q) if q in active else 0) for q in others)
    return max(0, min(s["current_bet"], m) - _sc(s, gid))


def _pot_total(s) -> int:
    return sum(s["hand_commit"].values())


def _commit(s, gid, amount):
    st = s["people"][gid]
    amount = min(amount, st["stack"])
    st["stack"] -= amount
    s["street_commit"][gid] = _sc(s, gid) + amount
    s["hand_commit"][gid] = s["hand_commit"].get(gid, 0) + amount
    if st["stack"] == 0 and gid not in s["allin"]:
        s["allin"].append(gid)
    return amount


# ───────────────────────────── places, bouton ─────────────────────────────
def _after(size, seat, ok):
    for i in range(1, size + 1):
        t = (seat + i) % size
        if ok(t):
            return t
    return None


def _first(*seats):
    """Première place trouvée (la place 0 compte : jamais `a or b` sur des places)."""
    return next((t for t in seats if t is not None), None)


def _arc(size, d, bb):
    """Places du D compris à la GB exclue."""
    out, t = [], d
    while t != bb and len(out) <= size:
        out.append(t)
        t = (t + 1) % size
    return out


def _present(g, s, gid) -> bool:
    return _tourney(s) or not _away(g, gid)


def _kind(g, s, seat):
    gid = _gid_at(s, seat)
    if not gid:
        return None
    st = s["people"][gid]
    if st["leaving"] or st["status"] in ("busted", "out"):
        return None
    if st["status"] == "broke" or st["stack"] <= 0 or not _present(g, s, gid):
        return "sitout"
    return "new" if st["status"] == "new" else "in"


def _positions(g, s, rng):
    """Ordre de calcul du § 3.3.2 (porté de arbitre/bouton2.py, vérifié) -> (servis, places des GB d'entrée)."""
    size = s["size"]
    kinds = [_kind(g, s, i) for i in range(size)]
    cand = lambda t: kinds[t] in ("in", "new")
    cont = [i for i in range(size) if kinds[i] == "in"]
    news = [i for i in range(size) if kinds[i] == "new"]
    gid = lambda t: s["seats"][t]["gid"]
    paid = set(s["prev_payers"])
    if s["bb_seat"] is None or len(cont) < 2:  # 1re donne, ou reprise : tout le monde entre gratuitement
        dealt = cont + news
        if len(dealt) < 2:
            return None, []
        for i in news:
            s["people"][gid(i)]["status"] = "in"
        dealt.sort()
        inn = lambda t: t in dealt
        before = lambda x: _after(size, x, lambda t: t in dealt and _after(size, t, inn) == x)
        if s["bb_seat"] is None:
            d = rng.choice(dealt)
            bb = _after(size, d if len(dealt) == 2 else _after(size, d, inn), inn)
        else:
            bb = _first(_after(size, s["bb_seat"], lambda t: inn(t) and gid(t) not in paid), _after(size, s["bb_seat"], inn))
        sb = before(bb)
        d = sb if len(dealt) == 2 else before(sb)
        s.update(button=d, sb_seat=sb, bb_seat=bb, dead_sb=False, dead_button=False)
        return dealt, []
    old_bb, old_sb = s["bb_seat"], s["sb_seat"]
    bb = _after(size, old_bb, lambda t: cand(t) and gid(t) not in paid)
    if bb is None:
        bb = _after(size, old_bb, cand)
    for t in _arc(size, (old_bb + 1) % size, bb):
        if kinds[t] == "sitout":
            s["people"][gid(t)]["missed_bb"] = True
    sb, d = old_bb, old_sb
    if d == bb:
        back = [t for t in ((bb - i) % size for i in range(1, size)) if t != sb and kinds[t] == "in"]
        if back:
            d = back[0]
    arc = set(_arc(size, d, bb)) if d != bb else set(range(size))
    nxt = _after(size, bb, cand)
    dealt, entries = [], []
    for t in range(size):
        k = kinds[t]
        if k is None or k == "sitout":
            continue
        st = s["people"][gid(t)]
        if k == "in" or t == bb:
            st["status"] = "in"
            dealt.append(t)
            continue
        if t in arc:
            st["wait"] = "button"
            continue
        if st["free"]:
            st.update(status="in", free=False)
            dealt.append(t)
            continue
        if st["choice"] == "wait" or t == nxt:
            st["wait"] = "bb"
            continue
        st["status"] = "in"
        dealt.append(t)
        entries.append(t)
    if len(dealt) < 3 or d == bb:  # repli tête-à-tête : D = PB = l'autre servi
        others = [t for t in dealt if t != bb]
        if len(others) != 1:
            return None, []
        d = sb = others[0]
        entries = [t for t in entries if t != sb]
        dead_sb = False
    else:
        dead_sb = sb not in dealt
    s.update(button=d, sb_seat=sb, bb_seat=bb, dead_sb=dead_sb, dead_button=d not in dealt)
    return dealt, entries


def _order_from(s, seat, gids):
    """gids dans l'ordre des places, en partant de la place à gauche de `seat`."""
    size = s["size"]
    rank = {g: (_seat_of(s, g) - seat - 1) % size for g in gids}
    return sorted(gids, key=lambda g: rank[g])


# ───────────────────────────── donne ─────────────────────────────
def _candidates(g, s):
    return [i for i in range(s["size"]) if _kind(g, s, i) in ("in", "new")]


def _offer_next(g, s):
    """Une place libre et une liste d'attente : le premier présent reçoit une offre de 30 s."""
    if s["offer"] or not s["waitlist"]:
        return
    free = [i for i, x in enumerate(s["seats"]) if not x["gid"]]
    if not free:
        return
    for gid in s["waitlist"]:
        if gid not in s["offered"] and _player(g, gid) and not _away(g, gid):
            s["offer"] = {"gid": gid, "seat": free[0], "until": _now() + OFFER_SECS}
            return
    s["offered"] = []


def _free_seat(g, s, gid):
    i = _seat_of(s, gid)
    if i is not None:
        s["seats"][i]["gid"] = None
    st = s["people"].get(gid)
    if st:
        st.update(leaving=False, stand_after=False, rebuy_pending=False)
        if st["status"] != "busted":
            st["status"] = "out"
    _offer_next(g, s)


def _stand_up(g, s, gid, by="self"):
    """Le moteur lève lui-même un joueur (fin de temps, recharge oubliée, « après cette main »). `by` : "lead" (⏭ ou
    pendule de l'animateur, levé demandé en pleine main), "time" (deux fins de temps), "offline", "chips", "self".
    Seul "lead" vaut « L'animateur t'a marqué·e absent·e »."""
    p = _player(g, gid)
    if p and not p.get("away"):
        p["away"], p["away_by_lead"], p["away_by"] = True, by == "lead", by
        s["stood"].append(gid)
        if (i := _seat_of(s, gid)) is not None:
            _log(s, "away", seat=i)


def _level_up(s):
    if not _tourney(s):
        return
    served = max(2, len(s["dealt"]) or 2)
    if s["hands_in_level"] >= math.ceil(SPEED.get(s["speed"], 1.5) * served) and s["level"] < len(LADDER) - 1:
        s["level"] += 1
        s["hands_in_level"] = 0
        s["sb"], s["bb"] = LADDER[s["level"]]
        _log(s, "level", n=s["level"] + 1, sb=s["sb"], bb=s["bb"], ante=0)


def _late_open(s) -> bool:
    return s["format"] == "tournoi" and s["level"] < s["late_levels"]


def _new_hand(g, rng=None):
    s = g["poker"]
    if s["street"] not in ("between", "idle"):  # jamais deux donnes : les mises de la main en cours seraient perdues
        raise PokerError("Une main est en cours")
    rng = rng or RNG
    now = _now()
    # remises de fin de main
    for gid in [x["gid"] for x in s["seats"] if x["gid"]]:
        st = s["people"][gid]
        if st["leaving"] or not _player(g, gid):
            if st["quit"] and st["stack"]:
                s["removed"] += st["stack"]
                st["stack"] = 0
            _free_seat(g, s, gid)
    for gid, st in s["people"].items():
        if st["rebuy_pending"]:
            st["rebuy_pending"] = False
            if _seat_of(s, gid) is not None and _can_rebuy_now(s, st):
                _apply_rebuy(s, gid)
        if _seat_of(s, gid) is None:
            continue
        if st["status"] == "broke" and st["stack"] == 0:
            st["broke_hands"] += 1
            if _tourney(s) and (not _late_open(s) or st["reentry"] is not None and s["hand_no"] >= st["reentry"] + 1):
                _bust(s, [gid])
            elif not _tourney(s) and st["broke_hands"] >= 3:
                _stand_up(g, s, gid, "chips")
        if not _tourney(s):  # partie libre : un levé n'est plus servi ; revenu, il repasse par l'arrivée
            if _away(g, gid):
                st["sat_out"] = st["sat_out"] or st["status"] == "in"
            elif st["sat_out"] and st["status"] == "in":
                st.update(status="new", sat_out=False, free=not st["missed_bb"],
                          choice=(st["choice"] if st["asked"] else s["entry"]) if st["missed_bb"] else "post")
    if s["help_next"]:
        s["help"], s["help_next"] = s["help_next"], None
    _level_up(s)
    old_bb = s["bb_seat"]
    hand = _fresh_hand()
    keep = {k: s[k] for k in ("button", "sb_seat", "bb_seat", "prev_payers")}
    s.update(hand)
    s.update(keep)
    dealt_seats, entries = _positions(g, s, rng)
    if not dealt_seats:
        s["street"] = "idle"
        s["notice"] = "En attente d'un 2e joueur" if len(_candidates(g, s)) < 2 else s["notice"]
        return False
    if s["last_round"] is not None:
        passed = _arc(s["size"], (old_bb + 1) % s["size"], (s["bb_seat"] + 1) % s["size"]) if old_bb is not None else []
        s["last_round"] = [x for x in s["last_round"] if _seat_of(s, x) is not None and _seat_of(s, x) not in passed]
    s["dealt"] = _order_from(s, s["button"], [s["seats"][i]["gid"] for i in dealt_seats])
    s["deal"] = secrets.token_hex(4)
    s["hand_no"] += 1
    g["round"] = s["hand_no"]
    s["act"] += 1
    s["hands_in_level"] += 1
    s["notice"] = ""
    deck = H.deck()
    rng.shuffle(deck)
    s["deck"] = deck
    for gid in s["dealt"]:
        st = s["people"][gid]
        st.update(start=st["stack"], hands=st["hands"] + 1, wait=None, choice=None, asked=False, broke_hands=0)
        if s["bank"]:
            st["bank_left"] = min(s["bank"], st["bank_left"] + 5)
    _log(s, "hand", hand_no=s["hand_no"], button=s["button"], sb=s["sb_seat"], bb=s["bb_seat"],
         dealt=[_seat_of(s, x) for x in s["dealt"]], dead_sb=s["dead_sb"])
    if s["dead_sb"]:
        s["notice"] = "Pas de petite blinde cette donne."
    bbg = _gid_at(s, s["bb_seat"])
    posts = [] if s["dead_sb"] else [(_gid_at(s, s["sb_seat"]), "sb", s["sb"])]
    posts += [(bbg, "bb", s["bb"])] + [(_gid_at(s, t), "entry", s["bb"]) for t in entries]
    for gid, kind, amount in posts:
        put = _commit(s, gid, amount)
        s["blinds_of"][gid] = kind
        s["acts"][gid] = {"k": "post"}
        s["people"][gid]["missed_bb"] = s["people"][gid]["missed_bb"] and kind not in ("bb", "entry")
        _log(s, "post", seat=_seat_of(s, gid), blind=kind, amount=put, bet=_sc(s, gid), stack=_stack(s, gid),
             allin=gid in s["allin"])
    s["prev_payers"] = [bbg] + [_gid_at(s, t) for t in entries]
    s["current_bet"], s["last_full_raise"] = s["bb"], s["bb"]
    per = VARIANTS[s["variant"]][1]
    for gid in s["dealt"]:
        s["hole"][gid] = []
    for _ in range(per):
        for gid in s["dealt"]:
            s["hole"][gid].append(s["deck"].pop())
    _log(s, "deal", order=[_seat_of(s, x) for x in s["dealt"]], per=per)
    s["street"] = "preflop"
    _compute_made(s)
    if len(s["dealt"]) == 2:
        first = _seek(s, (s["button"] - 1) % s["size"])
    else:
        first = _seek(s, s["bb_seat"])
    _set_turn(s, first)
    if first is None:
        _end_round(g, s)
    _advance(g, s)
    s["_t"] = now
    return True


def _compute_made(s):
    """Nom de main et tirages : une fois par carte sortie, jamais à chaque lecture (§ 6.10)."""
    if s["help"] == "serious":
        s["made"], s["outs"] = {}, {}
        return
    omaha = s["variant"] == "plo"
    for gid in _live(s):
        hole = s["hole"].get(gid) or []
        s["made"][gid] = H.made(hole, s["board"], omaha)
        if s["help"] == "all" and len(hole) <= 4 and len(s["board"]) in (3, 4) and not (
                s["variant"] == "pine" and len(hole) == 3):
            s["outs"][gid] = H.outs(hole, s["board"], omaha)
        else:
            s["outs"].pop(gid, None)


# ───────────────────────────── tour d'enchères ─────────────────────────────
def _needs(s, gid) -> bool:
    if len(_active(s)) <= 1:
        return to_call(s, gid) > 0
    return gid not in s["acted"] or to_call(s, gid) > 0


def _seek(s, seat):
    """Premier actif qui doit parler, à gauche de `seat`."""
    active = _active(s)
    size = s["size"]
    for i in range(1, size + 1):
        gid = _gid_at(s, (seat + i) % size)
        if gid in active and _needs(s, gid):
            return gid
    return None


def _set_turn(s, gid):
    if s["to_act"] != gid:
        s["act"] += 1
    s["to_act"] = gid
    s["turn_at"] = _now() if gid else None
    s["clock"] = None


def _may_raise(s, gid) -> bool:
    return gid not in s["acted"] or s["current_bet"] - s["acted"][gid] >= s["last_full_raise"]


def _bounds(s, gid):
    """(peut relancer, pourquoi pas, min, max) d'une mise « mettre à »."""
    stack, sc, tc = _stack(s, gid), _sc(s, gid), to_call(s, gid)
    if tc >= stack:
        return False, "limit", None, None
    if not [q for q in _active(s) if q != gid]:
        return False, "nobody", None, None
    if not _may_raise(s, gid):
        return False, "incomplete", None, None
    hi = sc + stack
    if s["structure"] == "pl":
        hi = min(hi, s["current_bet"] + _pot_total(s) + tc)
    lo = s["current_bet"] + s["last_full_raise"] if s["current_bet"] else s["bb"]
    lo = min(lo, hi)
    if hi <= s["current_bet"]:
        return False, "limit", None, None
    return True, None, lo, hi


def _round_unit(s, x, lo, hi):
    u = s["unit"]
    return max(lo, min(hi, int((x + u / 2) // u * u)))


def _presets(s, gid, lo, hi):
    sc, tc, bb, pot = _sc(s, gid), to_call(s, gid), s["bb"], _pot_total(s)
    allin = sc + _stack(s, gid)
    if s["street"] == "preflop" and s["current_bet"] <= bb:
        rows = [("2,5 GB", 2.5 * bb), ("3 GB", 3 * bb), ("Pot", s["current_bet"] + pot + tc)]
    elif s["street"] == "preflop":
        rows = [("Min", lo), ("Pot", s["current_bet"] + pot + tc)]
    else:
        rows = [("Min", lo)] + [(n, s["current_bet"] + f * (pot + tc)) for n, f in (("½ pot", .5), ("¾ pot", .75), ("Pot", 1))]
    out, seen = [], set()
    for label, x in rows + [("Tapis", allin)]:
        to = _round_unit(s, x, lo, hi) if label != "Tapis" else hi
        if label == "Tapis" and hi < allin:
            label = "Pot"
        if to in seen:
            continue
        seen.add(to)
        row = {"label": "Tapis" if to == allin else label, "to": to}
        if to == allin:
            row["allin"] = True
        out.append(row)
    return sorted(out, key=lambda r: r["to"])


def _did(s, gid, kind, to=None):
    k = "allin" if gid in s["allin"] and kind in ("call", "bet", "raise") else kind
    s["acts"][gid] = {"k": k, **({"to": to} if to is not None and k != "fold" else {})}


def _do(g, s, gid, kind, amount=0, by=None):
    """Applique un coup (déjà autorisé). Renvoie le numéro du journal."""
    tc = to_call(s, gid)
    seat = _seat_of(s, gid)
    extra = {"by": by} if by else {}
    if kind == "fold":
        s["folded"].append(gid)
        _did(s, gid, "fold")
        n = _log(s, "fold", seat=seat, **extra)
    elif kind == "check":
        if tc:
            raise PokerError(f"Il y a {tc} à suivre")
        s["acted"][gid] = s["current_bet"]
        _did(s, gid, "check")
        n = _log(s, "check", seat=seat, **extra)
    elif kind == "call":
        if not tc:
            raise PokerError("Rien à suivre : fais parole")
        put = _commit(s, gid, tc)
        s["acted"][gid] = s["current_bet"]
        _did(s, gid, "call", _sc(s, gid))
        n = _log(s, "call", seat=seat, amount=put, to=_sc(s, gid), bet=_sc(s, gid), stack=_stack(s, gid),
                 allin=gid in s["allin"], **extra)
    else:  # bet / raise, « mettre à » amount
        ok, why, lo, hi = _bounds(s, gid)
        if not ok:
            raise PokerError("Relance impossible : la relance n'est pas complète" if why == "incomplete"
                             else "Relance impossible")
        to = amount
        if isinstance(to, bool) or not isinstance(to, int) or to <= 0:
            raise PokerError("Montant non valable")
        allin_to = _sc(s, gid) + _stack(s, gid)
        if to > allin_to:
            raise PokerError(f"Tu n'as que {_stack(s, gid)} jetons")
        if to % s["unit"] and to != allin_to:
            raise PokerError(f"Mise par {s['unit']} jetons")
        if to < lo and to != allin_to or to > hi:
            raise PokerError(f"Relance au moins à {lo}" if to < lo else f"Au plus {hi}")
        if to <= s["current_bet"]:
            raise PokerError(f"Relance au moins à {lo}")
        word = "raise" if s["current_bet"] else "bet"
        inc = to - s["current_bet"]
        if inc >= s["last_full_raise"]:
            s["last_full_raise"] = inc
        s["current_bet"] = to
        put = _commit(s, gid, to - _sc(s, gid))
        s["acted"][gid] = to
        s["last_aggressor"] = gid
        _did(s, gid, word, to)
        n = _log(s, word, seat=seat, amount=put, to=to, bet=_sc(s, gid), stack=_stack(s, gid),
                 allin=gid in s["allin"], **extra)
    s["act"] += 1
    s["ahead"].pop(gid, None)
    _drop_ahead(s)
    if len(_live(s)) == 1:
        _set_turn(s, None)
        _end_round(g, s)
        return n
    nxt = _seek(s, seat)
    _set_turn(s, nxt)
    if nxt is None:
        _end_round(g, s)
    return n


def _drop_ahead(s):
    """Une case d'avance qui ne vaut plus (la mise a changé) tombe : on prévient son auteur, à lui seul."""
    for gid, a in list(s["ahead"].items()):
        tc, stack = to_call(s, gid), _stack(s, gid)
        kind = a["kind"]
        drop = (kind == "check" and tc > 0) or (kind == "call" and (tc != a["seen"] or tc >= stack)) \
            or (kind == "callany" and tc >= stack and tc > 0)
        if drop:
            del s["ahead"][gid]
            s["ahead_dropped"][gid] = {"text": "La mise a changé : ton choix d'avance est annulé", "t": _now()}


def _auto(g, s, gid, by):
    return _do(g, s, gid, "check" if not to_call(s, gid) else "fold", by=by)


def _advance(g, s):
    """La parole arrive à quelqu'un qui ne la prendra pas : action d'avance, absent, parti (§ 6.9, § 7)."""
    for _ in range(40):
        gid = s["to_act"]
        if not gid or s["street"] in ("between", "idle", "discard"):
            return
        st = s["people"][gid]
        if st["leaving"]:
            _do(g, s, gid, "fold", by="leave")
        elif _away(g, gid):
            _auto(g, s, gid, "away")
        elif gid in s["ahead"]:
            kind = s["ahead"].pop(gid)["kind"]
            tc = to_call(s, gid)
            move = {"checkfold": "check" if not tc else "fold", "check": "check", "call": "call",
                    "callany": "call" if tc else "check", "fold": "fold" if tc else "check"}[kind]
            n = _do(g, s, gid, move)
            s["ahead_done"][gid] = {"n": n, "k": move}
        else:
            return


def _collect_pots(s):
    """Pots par niveaux (§ 6.6), depuis hand_commit (mise non suivie déjà rendue à la fin)."""
    c = dict(s["hand_commit"])
    live = _live(s)
    order = s["dealt"]
    levels = sorted({c.get(p, 0) for p in live})
    out, prev = [], 0
    for L in levels:
        amt = sum(min(v, L) - min(v, prev) for v in c.values())
        elig = [p for p in order if p in live and c.get(p, 0) >= L]
        if out and out[-1]["eligible"] == elig:
            out[-1]["amount"] += amt
        elif amt:
            out.append({"amount": amt, "eligible": elig})
        prev = L
    rest = sum(max(0, v - prev) for v in c.values())
    if rest and out:
        out[-1]["amount"] += rest
    return out


def _uncalled(s):
    c = s["hand_commit"]
    if len(c) < 1:
        return
    vals = sorted(c.values(), reverse=True)
    top = max(c, key=lambda p: c[p])
    second = vals[1] if len(vals) > 1 else 0
    if vals[0] > second:
        back = vals[0] - second
        c[top] -= back
        s["people"][top]["stack"] += back
        if top in s["allin"] and s["people"][top]["stack"]:
            s["allin"].remove(top)
        s["results_uncalled"] = {"seat": _seat_of(s, top), "amount": back}
        _log(s, "uncalled", seat=_seat_of(s, top), amount=back, stack=_stack(s, top))


def _end_round(g, s):
    if len(_active(s)) <= 1 or len(s["board"]) == 5:
        _uncalled(s)  # mise non suivie rendue AVANT le ramassage : jamais un faux pot annexe dans la vue
    pots = _collect_pots(s)
    s["pots"] = pots
    _log(s, "collect", pots=[{"id": i, "amount": p["amount"]} for i, p in enumerate(pots)], pot_total=_pot_total(s))
    s["street_commit"], s["acted"] = {}, {}
    # nouvelle rue : seule « Parole » d'avance reste cochée (SPEC § 7 : elle ne tombe que si une mise arrive) ; les
    # autres tombent avec la rue
    s["ahead"] = {k: v for k, v in s["ahead"].items() if v["kind"] == "check" and k in _active(s)}
    s["acts"] = {k: v for k, v in s["acts"].items() if v["k"] in ("fold", "allin")}
    s["current_bet"], s["last_full_raise"], s["last_aggressor_prev"] = 0, s["bb"], s["last_aggressor"]
    _set_turn(s, None)
    s["act"] += 1
    if len(_live(s)) == 1:
        _uncalled(s)
        _award(g, s, showdown=False)
        return
    if len(s["board"]) == 5:
        _uncalled(s)
        _showdown(g, s)
        return
    if s["variant"] == "pine" and not s["discard_done"] and (
            (s["discard_at"] == "preflop" and not s["board"]) or (s["discard_at"] == "flop" and len(s["board"]) == 3)):
        s["street"] = "discard"
        s["due"] = {"kind": "discard", "at": _now() + DISCARD_SECS, "key": f"{s['hand_no']}:discard"}
        return
    _continue(g, s)


def _continue(g, s):
    if len(_active(s)) <= 1:  # plus d'enchères possibles : toutes les mains montrées, puis le tableau à l'heure
        _uncalled(s)
        s["runout"] = True
        if not (s["variant"] == "pine" and not s["discard_done"]):  # Pineapple : montrées après la défausse
            for gid in _order_from(s, s["button"], _live(s)):
                _show(s, gid)
        s["due"] = {"kind": "runout", "at": _now() + RUNOUT_GAP, "key": f"{s['hand_no']}:{len(s['board'])}:runout"}
    else:
        s["due"] = {"kind": "street", "at": _now() + STREET_GAP, "key": f"{s['hand_no']}:{len(s['board'])}:street"}


def _show(s, gid):
    if gid in s["shown"]:
        return
    s["shown"][gid] = list(s["hole"][gid])
    _log(s, "show", seat=_seat_of(s, gid), cards=list(s["hole"][gid]), label=_key_label(s, gid))


def _key(s, gid):
    omaha = s["variant"] == "plo"
    hole = s["hole"][gid]
    board = s["board"]
    if len(board) < 3:
        return None, []
    k, five = H.best_omaha(hole, board) if omaha else H.best(hole + board)
    return k, five


def _key_label(s, gid):
    k, five = _key(s, gid)
    return H.label(k, five) if k else H.label_preflop(s["hole"][gid])


def _deal_next(g, s):
    n = 3 if not s["board"] else 1
    if s["burn"]:
        s["burn_pile"].append(s["deck"].pop())
    cards = [s["deck"].pop() for _ in range(n)]
    s["board"] += cards
    s["street"] = {3: "flop", 4: "turn", 5: "river"}[len(s["board"])]
    s["act"] += 1
    _log(s, "board", street=s["street"], cards=cards, burn=s["burn"])
    _compute_made(s)
    if s["runout"]:
        if len(s["board"]) == 5:
            _showdown(g, s)
        elif len(s["board"]) == 3 and s["variant"] == "pine" and not s["discard_done"]:
            s["street"] = "discard"
            s["due"] = {"kind": "discard", "at": _now() + DISCARD_SECS, "key": f"{s['hand_no']}:discard"}
        else:
            gap = RUNOUT_GAP + (RIVER_PAUSE if len(s["board"]) == 4 else 0)
            s["due"] = {"kind": "runout", "at": _now() + gap, "key": f"{s['hand_no']}:{len(s['board'])}:runout"}
        return
    s["last_aggressor"] = None
    _set_turn(s, _seek(s, s["button"]))
    if s["to_act"] is None:
        _end_round(g, s)
    _advance(g, s)


def _discard_auto(s, gid):
    """Choix automatique du Pineapple (§ 6.2, 4)."""
    hole = s["hole"][gid]
    if not s["board"]:
        vals = [H.value(c) for c in hole]
        pair = [c for c in hole if vals.count(H.value(c)) >= 2]
        keep = pair[:2] if pair else sorted(hole, key=lambda c: (H.value(c),), reverse=True)[:2]
    else:
        keep = max(([a, b] for i, a in enumerate(hole) for b in hole[i + 1:]),
                   key=lambda kb: (H.best(kb + s["board"])[0], sorted(map(H.value, kb), reverse=True)))
    return next(c for c in hole if c not in keep)


def _discard(s, gid, c):
    s["hole"][gid].remove(c)
    s["discarded"][gid] = c


def _finish_discard(g, s):
    for gid in _live(s):
        if gid not in s["discarded"]:
            _discard(s, gid, _discard_auto(s, gid))
    s["discard_done"] = True
    s["due"] = None
    _log(s, "discard", seats=[_seat_of(s, x) for x in _live(s)])
    s["street"] = {0: "preflop", 3: "flop"}[len(s["board"])]
    _compute_made(s)
    _continue(g, s)


def _showdown(g, s):
    s["street"] = "showdown"
    live = _live(s)
    keys = {p: _key(s, p)[0] for p in live}
    pots = _collect_pots(s)
    s["pots"] = pots
    agg = s.get("last_aggressor_prev")
    start = agg if agg in live else None
    order = _order_from(s, s["button"], live)
    if start:
        order = order[order.index(start):] + order[:order.index(start)]
    tourney_allin = _tourney(s) and any(p in s["allin"] for p in live)
    best_in = {}  # pot -> meilleure clé montrée
    for gid in order:
        mine = [i for i, p in enumerate(pots) if gid in p["eligible"]]
        must = s["open_showdown"] or gid in s["shown"] or (tourney_allin and any(
            any(q in s["allin"] for q in pots[i]["eligible"]) for i in mine))
        good = any(i not in best_in or keys[gid] >= best_in[i] for i in mine)
        if must or good:
            _show(s, gid)
            for i in mine:
                best_in[i] = max(best_in.get(i, keys[gid]), keys[gid])
        else:
            s["mucked"] = s.get("mucked", []) + [gid]
            _log(s, "muck", seat=_seat_of(s, gid))
    _award(g, s, showdown=True, keys=keys)


def _award(g, s, showdown, keys=None):
    pots = _collect_pots(s)
    res = {"hand_no": s["hand_no"], "uncontested": not showdown, "uncalled": s.pop("results_uncalled", None),
           "shown": [], "mucked": [_seat_of(s, x) for x in s.pop("mucked", [])], "pots": [], "odd": None}
    for gid in _order_from(s, s["button"], list(s["shown"])):
        k, five = _key(s, gid)
        res["shown"].append({"seat": _seat_of(s, gid), "cards": [card(c) for c in s["shown"][gid]],
                             "label": H.label(k, five) if k else H.label_preflop(s["hole"][gid]),
                             "five": H.shown(five) if k else []})
    u = s["unit"]
    for i in range(len(pots) - 1, -1, -1):
        pot = pots[i]
        elig = pot["eligible"]
        if showdown:
            top = max(keys[p] for p in elig)
            winners = [p for p in elig if keys[p] == top]
        else:
            winners = list(elig)
        winners = _order_from(s, s["button"], winners)
        units, rest = divmod(pot["amount"], u)
        q, r = divmod(units, len(winners))
        shares = {w: (q + (1 if j < r else 0)) * u for j, w in enumerate(winners)}
        shares[winners[0]] += rest  # reste sous l'unité (impossible avec des multiples de l'unité)
        if r and res["odd"] is None:
            res["odd"] = {"pot": i, "seat": _seat_of(s, winners[0])}
        for w, amt in shares.items():
            st = s["people"][w]
            if st["quit"]:
                s["removed"] += amt
            else:
                st["stack"] += amt
        why = None
        if showdown:  # comparé aux seules mains MONTRÉES : une main jetée ne se devine jamais par « why »
            losers = [keys[p] for p in elig if p not in winners and p in s["shown"]]
            why = H.why(keys[winners[0]], max(losers)) if losers else None
        _log(s, "award", pot=i, amount=pot["amount"],
             winners=[{"seat": _seat_of(s, w), "amount": shares[w], "stack": _stack(s, w)} for w in winners])
        res["pots"].append({"id": i, "amount": pot["amount"], "seats": [_seat_of(s, p) for p in elig],
                            "winners": [{"seat": _seat_of(s, w), "amount": shares[w],
                                         "label": _key_label(s, w) if showdown else None} for w in winners],
                            "why": why})
    s["hand_commit"] = {}
    s["pots"] = []
    s["results"] = res
    _hand_end(g, s, showdown, len(pots))


def _bust(s, gids):
    gids = [x for x in gids if s["people"][x]["status"] != "busted"]
    if not gids:
        return
    for x in gids:
        s["people"][x]["status"] = "busted"
    # TDA : le plus gros tapis au début de la main finit devant ; à égalité, même place
    by = sorted({s["people"][x]["start"] for x in gids})
    for st in by:
        group = [x for x in gids if s["people"][x]["start"] == st]
        s["busted"].append(group)
        for x in group:
            if (i := _seat_of(s, x)) is not None:
                _log(s, "bust", seat=i, place=_alive_count(s) + 1)


def _alive_count(s):
    # un joueur à tapis en pleine main (tapis 0, toujours dans le coup) est encore en vie : sinon un éliminé qui quitte
    # la table finissait le tournoi au milieu d'un tapis (relecture finale, 30.12)
    live = s["street"] not in ("between", "idle")
    return sum(1 for x, st in s["people"].items() if st["status"] not in ("busted",) and not st["quit"]
               and (st["stack"] > 0 or st["status"] == "broke" or (live and x in s["dealt"] and x in s["allin"])))


def _tourney_settle(g, s):
    """Tournoi qui ne peut plus donner (moins de 2 joueurs servables) : re-entrées échues éliminées ; un seul joueur
    en vie -> fin. Sinon la salle restait à « En attente d'un 2e joueur » pour toujours."""
    if not _tourney(s) or g["phase"] != "play":
        return False
    if len(_candidates(g, s)) < 2:
        due = [x for x, st in s["people"].items() if st["status"] == "broke" and st["stack"] == 0
               and _now() >= st.get("reentry_until", 0)]
        if due:
            _bust(s, due)
    if _alive_count(s) <= 1:
        _finish(g, s)
        return True
    return False


def _hand_end(g, s, showdown, npots):
    now = _now()
    s["street"] = "between"
    s["due"] = None
    s["hand_end_at"] = now
    _set_turn(s, None)
    s["act"] += 1
    # le temps de VOIR le pot glisser vers le gagnant et de lire la phrase : l'écran rejoue les coups avec 1,5 à 2 s
    # de retard ; avec les aides, un débutant lit aussi pourquoi il a perdu (relectures beauté et ergonomie, 30.12)
    pause = max(5.0, 1.5 + 0.3 * len(s["shown"]) + 0.8 * npots) + (2.0 if showdown else 1.5)
    if s["help"] == "all":
        pause = max(pause, 9.0 if showdown else 7.0)
    s["next_at"] = now + pause
    zero = [x for x in s["dealt"] if s["people"][x]["stack"] == 0 and not s["people"][x]["quit"]]
    for x in zero:
        st = s["people"][x]
        if _tourney(s):
            if _late_open(s) and st["rebuys"] < s["rebuy_max"]:
                st.update(status="broke", reentry=s["hand_no"], reentry_until=now + NEXT_AFTER + OFFER_SECS)
            else:
                st["status"] = "broke"  # passe en busted juste après, avec les autres de la main
        else:
            st["status"] = "broke" if st["rebuys"] < s["rebuy_max"] else "busted"
    if _tourney(s):
        _bust(s, [x for x in zero if s["people"][x]["reentry"] is None])
    elif s["waitlist"]:  # partie libre : la place d'un joueur sans recharge va à la liste d'attente
        _free_busted(g, s)
    for x in s["dealt"]:
        if s["people"][x]["stand_after"]:
            s["people"][x]["stand_after"] = False
            _stand_up(g, s, x, "lead" if s["people"][x].pop("stand_by_lead", False) else "self")
    if s["last_round"] is not None and not s["last_round"]:
        _finish(g, s)
    elif _tourney(s) and _alive_count(s) <= 1 and g["phase"] == "play":
        _finish(g, s)


# ───────────────────────────── actions ─────────────────────────────
def _check_token(s, token):
    if token != _token(s):
        raise Stale("La table a changé")


def _my_turn(s, gid):
    if s["to_act"] != gid:
        raise PokerError("Ce n'est pas ton tour")


@serialized
def act(g, gid, kind, token, amount=0):
    """pkfold / pkcheck / pkcall / pkbet : le coup est toujours joué pour soi."""
    s = _s(g)
    _check_token(s, token)
    _my_turn(s, gid)
    st = s["people"][gid]
    if kind not in ("fold", "check", "call", "bet", "raise"):
        raise PokerError("Coup inconnu")
    used = max(0, int(_now() - s["turn_at"] - s["think"])) if s["think"] and s["turn_at"] else 0
    _do(g, s, gid, kind, amount)  # un coup refusé ne change rien (ni réserve ni fins de temps)
    st["bank_left"] = max(0, st["bank_left"] - used)
    st["timeouts"] = 0
    _advance(g, s)


@serialized
def discard(g, gid, c, token):
    s = _s(g)
    _check_token(s, token)
    if s["street"] != "discard" or gid not in _live(s):
        raise PokerError("Rien à jeter maintenant")
    if gid in s["discarded"]:
        raise PokerError("Déjà fait")
    if c not in s["hole"][gid]:
        raise PokerError("Tu ne possèdes pas cette carte")
    _discard(s, gid, c)
    if all(x in s["discarded"] for x in _live(s)):
        _finish_discard(g, s)


@serialized
def ahead(g, gid, kind, amount, token):
    s = _s(g)
    _check_token(s, token)
    if kind == "off":
        s["ahead"].pop(gid, None)
        return
    if kind not in AHEAD:
        raise PokerError("Choix inconnu")
    if gid not in _active(s) or s["street"] in ("between", "idle", "discard") or not s["to_act"]:
        raise PokerError("Pas de choix d'avance maintenant")
    if s["to_act"] == gid:
        raise PokerError("C'est ton tour : joue directement")
    tc = to_call(s, gid)
    if amount != tc:
        raise Stale("La table a changé")
    allowed = {"checkfold", "check", "callany"} if not tc else {"fold", "call", "callany"}
    if kind not in allowed or kind in ("call", "callany") and tc >= _stack(s, gid):
        raise PokerError("Choix indisponible")
    s["ahead"][gid] = {"kind": kind, "seen": tc}
    s["ahead_dropped"].pop(gid, None)


@serialized
def show(g, gid):
    s = _s(g)
    if gid not in s["dealt"] or gid in s["shown"] or s["street"] != "between" or not s["hole"].get(gid):
        raise PokerError("Rien à montrer")
    _show(s, gid)


def _empty_seat(s, seat, gid):
    if isinstance(seat, bool) or not isinstance(seat, int) or not 0 <= seat < s["size"]:
        raise PokerError("Choisis une place")
    if s["seats"][seat]["gid"]:
        raise PokerError("Cette place est prise")
    o = s["offer"]
    if o and o["seat"] == seat and o["gid"] != gid:
        raise PokerError("Cette place est proposée à la liste d'attente")


@serialized
def sit(g, gid, seat, choice=""):
    s = _s(g)
    if not _player(g, gid):
        raise PokerError("Rejoins d'abord la partie")
    if _seat_of(s, gid) is not None:
        raise PokerError("Tu es déjà assis")
    st = s["people"].get(gid)
    if st and st["leaving"]:
        raise PokerError("Ta main précédente n'est pas finie : attends la fin de la main")
    _empty_seat(s, seat, gid)
    if g["phase"] == "end":
        raise PokerError("La partie est finie")
    if g["phase"] == "play" and s["format"] == "eclair" or g["phase"] == "play" and s["format"] == "tournoi" \
            and not (_late_open(s) and (not st or st["status"] != "busted")):
        raise PokerError("Les inscriptions sont fermées")
    if st and (st["status"] == "busted" or st["quit"]):
        raise PokerError("Tu n'as plus de jetons dans cette partie")
    if choice not in ("", "post", "wait"):
        raise PokerError("Choix inconnu")
    if not st:
        st = s["people"][gid] = _new_person(s)
    s["names"][gid] = _name(g, s, gid)
    s["pids"][gid] = (_player(g, gid) or {}).get("pid", "")
    s["seats"][seat]["gid"] = gid
    if gid in s["waitlist"]:
        s["waitlist"].remove(gid)
    if s["offer"] and s["offer"]["gid"] == gid:
        s["offer"] = None
    if g["phase"] == "lobby":
        st["status"] = "in"
    else:
        # une arrivée paie une GB d'entrée (ou attend la sienne) ; en tournoi, l'inscription tardive entre gratuitement
        st.update(status="broke" if st["stack"] == 0 else "new", choice=choice or s["entry"], free=_tourney(s),
                  sat_out=False)
    _log(s, "sit", seat=seat, stack=st["stack"])


def _leave_seat(g, s, gid, by):
    """Quitter la table (pkstand) ou la partie (leave) : à tapis, la main va au bout ; sinon couchée à son tour."""
    i = _seat_of(s, gid)
    if gid in s["waitlist"]:
        s["waitlist"].remove(gid)
    if s["offer"] and s["offer"]["gid"] == gid:
        s["offer"] = None
        _offer_next(g, s)
    if i is None:
        return
    st = s["people"][gid]
    if _tourney(s) and g["phase"] == "play" and st["status"] != "busted":
        st["quit"] = True
        _bust(s, [gid])
    in_hand = gid in s["dealt"] and s["street"] not in ("between", "idle")  # place (et mise) gardée jusqu'à la fin
    if in_hand:
        st["leaving"] = True
        _log(s, "stand", seat=i, by=by)
        if s["to_act"] == gid:
            _do(g, s, gid, "fold", by=by)
            _advance(g, s)
            if g.get("paused") and s["turn_at"]:  # en pause : le suivant repart avec tout son temps à la reprise
                s["turn_at"] = g["paused"]["at"]
        return
    if st["quit"] and st["stack"]:
        s["removed"] += st["stack"]
        st["stack"] = 0
    _log(s, "stand", seat=i, by=by)
    _free_seat(g, s, gid)
    if g["phase"] == "lobby":
        s["people"].pop(gid, None)  # assis puis levé en salle d'attente : il n'a jamais joué
    elif _tourney(s) and g["phase"] == "play" and _alive_count(s) <= 1:
        _finish(g, s)  # le dernier adversaire abandonne entre deux mains : le tournoi est fini


@serialized
def stand(g, gid):
    s = _s(g)
    if _seat_of(s, gid) is None:
        raise PokerError("Tu n'es pas assis")
    _leave_seat(g, s, gid, "stand")


@serialized
def leave(g, gid):
    """Crochet de games.leave (la personne est déjà retirée de g["players"]) : ne lève jamais d'erreur."""
    try:
        s = g["poker"]
        _leave_seat(g, s, gid, "leave")
    except (PokerError, KeyError, ValueError):
        pass


@serialized
def stand_after(g, gid, on):
    s = _s(g)
    if gid not in s["dealt"] or s["street"] in ("between", "idle"):
        raise PokerError("Pas de main en cours pour toi")
    s["people"][gid].update(stand_after=on == "on", stand_by_lead=False)


@serialized
def defer_exit(g, gid, kind):
    """L'animateur lève (« away »), exclut (« remove ») ou bannit (« ban ») un joueur encore dans la main en cours :
    l'effet attend la fin de la main (SPEC § 3.6 ; § 6.8 : l'animateur ne couche jamais une main, il a ⏭). Levé :
    « Je me lève après cette main » (levé par l'animateur) ; exclu / banni : `exits`, appliqué par main.poker_exits
    entre deux mains. True si l'effet est différé ; False : à appliquer tout de suite (rien en jeu)."""
    s = g.get("poker")
    if g.get("type") != "poker" or not s or g["phase"] != "play" or s["street"] in ("between", "idle") \
            or gid not in _live(s) or kind not in ("away", "remove", "ban"):
        return False
    if kind == "away":
        s["people"][gid].update(stand_after=True, stand_by_lead=True)
    elif s.setdefault("exits", {}).get(gid) != "ban":
        s["exits"][gid] = kind
    name = _name(g, s, gid)
    _log(s, "notice", text=f"{name} se lèvera à la fin de la main." if kind == "away"
         else f"{name} quittera la table à la fin de la main.")
    return True


@serialized
def cancel_lead_away(g, gid):
    """« Je reviens » (ou l'animateur qui se ravise) : le levé demandé par l'animateur pour la fin de la main tombe."""
    st = (g.get("poker") or {}).get("people", {}).get(gid) if g.get("type") == "poker" else None
    if st and st.get("stand_by_lead"):
        st.update(stand_after=False, stand_by_lead=False)


@serialized
def move(g, gid, seat):
    s = _s(g)
    i = _seat_of(s, gid)
    if i is None:
        raise PokerError("Tu n'es pas assis")
    if g["phase"] == "play" and s["street"] not in ("between", "idle"):
        raise PokerError("Change de place entre deux mains")
    _empty_seat(s, seat, gid)
    st = s["people"][gid]
    if g["phase"] == "play" and s["bb_seat"] is not None:
        # prochaine GB comme _positions : jamais quelqu'un qui vient de la payer (sinon changer de place juste après
        # sa GB évitait la PB à chaque orbite)
        paid = set(s["prev_payers"])
        cand = lambda t: t == seat or (t != i and _kind(g, s, t) in ("in", "new"))
        who = lambda t: gid if t == seat else _gid_at(s, t)
        nb = _first(_after(s["size"], s["bb_seat"], lambda t: cand(t) and who(t) not in paid),
                    _after(s["size"], s["bb_seat"], cand))
        dist = lambda t: (t - nb) % s["size"]
        # gardé seulement en se rapprochant de la GB, jamais pour atterrir entre le prochain D et la GB (servi gratis)
        if not (st["status"] == "in" and dist(seat) < dist(i) and seat not in _arc(s["size"], s["sb_seat"], nb)):
            st.update(status="new", choice="wait", free=False)
    s["seats"][i]["gid"], s["seats"][seat]["gid"] = None, gid
    _log(s, "stand", seat=i, by="move")
    _log(s, "sit", seat=seat, stack=st["stack"])
    _offer_next(g, s)


@serialized
def _free_busted(g, s):
    """Partie libre : un éliminé sans recharge garde sa place tant que personne n'attend (SPEC § 4.2)."""
    if _tourney(s):
        return
    for i, seat in enumerate(s["seats"]):
        x = seat["gid"]
        if x and s["people"].get(x, {}).get("status") == "busted" and not (
                x in s["dealt"] and s["street"] not in ("between", "idle")):
            _log(s, "stand", seat=i, by="self")
            _free_seat(g, s, x)


def waitlist(g, gid, on):
    s = _s(g)
    if on == "on":
        if _seat_of(s, gid) is not None:
            raise PokerError("Tu es déjà assis")
        if gid not in s["waitlist"]:
            s["waitlist"].append(gid)
        if g["phase"] == "play":
            _free_busted(g, s)
        _offer_next(g, s)
    elif gid in s["waitlist"]:
        s["waitlist"].remove(gid)
        if s["offer"] and s["offer"]["gid"] == gid:
            s["offer"] = None
            _offer_next(g, s)


@serialized
def ret(g, gid, choice):
    s = _s(g)
    st = s["people"].get(gid)
    if choice not in ("post", "wait") or not st or not st["missed_bb"]:
        raise PokerError("Rien à choisir")
    st.update(choice=choice, asked=True)


def _can_rebuy_now(s, st):
    return not _tourney(s) and st["stack"] < s["start_stack"] / 2 and st["rebuys"] < s["rebuy_max"] \
        or s["format"] == "tournoi" and _late_open(s) and st["stack"] == 0 and st["rebuys"] < s["rebuy_max"] \
        and st["status"] == "broke"


def _apply_rebuy(s, gid):
    st = s["people"][gid]
    st["given"] += s["start_stack"] - st["stack"]
    st["stack"] = s["start_stack"]
    st["rebuys"] += 1
    if st["status"] == "broke":
        st.update(status="new", reentry=None, free=_tourney(s) or not st["missed_bb"],
                  choice=s["entry"], broke_hands=0)
    _log(s, "rebuy", seat=_seat_of(s, gid), stack=st["stack"], rebuys=st["rebuys"])


@serialized
def rebuy(g, gid, target=""):
    s = _s(g)
    st = s["people"].get(gid)
    if not st or _seat_of(s, gid) is None:
        raise PokerError("Assieds-toi d'abord")
    if target == "off":
        st["rebuy_pending"] = False
        return
    if s["format"] == "eclair" or not _can_rebuy_now(s, st):
        raise PokerError("Recharge impossible maintenant")
    if gid in _live(s) and s["street"] not in ("between", "idle"):
        st["rebuy_pending"] = True
        return
    _apply_rebuy(s, gid)


@serialized
def clock(g, gid):
    s = _s(g)
    p = s["to_act"]
    if _seat_of(s, gid) is None or not p or p == gid:
        raise PokerError("Pendule impossible")
    if s["clock"] or _now() - s["turn_at"] < CLOCK_AFTER:
        raise PokerError("Attends encore un peu avant de demander la pendule")
    s["clock"] = {"gid": p, "until": _now() + CLOCK_SECS, "by": gid, "away": False}
    _log(s, "clock", seat=_seat_of(s, p), secs=CLOCK_SECS)


@serialized
def skip(g, gid, target, token, online=None):
    """⏭ de l'animateur : lance la pendule (jamais un couché tout de suite, sauf joueur hors ligne)."""
    s = _s(g)
    _check_token(s, token)
    p = s["to_act"]
    if not p or p == gid:
        raise PokerError("Personne à faire avancer")
    off = online is not None and not online(p)
    if not off and _now() - s["turn_at"] < SKIP_AFTER:
        raise PokerError("Laisse-lui encore un peu de temps")
    if off:
        _auto(g, s, p, "offline")
        if target == "away":
            _stand_up(g, s, p, "lead")
        _advance(g, s)
        return
    if s["clock"]:
        s["clock"]["away"] = s["clock"]["away"] or target == "away"
        return
    s["clock"] = {"gid": p, "until": _now() + CLOCK_SECS, "by": gid, "away": target == "away"}
    _log(s, "clock", seat=_seat_of(s, p), secs=CLOCK_SECS)


@serialized
def next_hand(g, rng=None):
    s = _s(g)
    if g["phase"] != "play" or s["street"] not in ("between", "idle"):
        raise PokerError("Une main est en cours")
    if s["street"] == "between" and _now() - (s["hand_end_at"] or 0) < NEXT_AFTER:
        raise PokerError("Un instant : la main vient de finir")
    _new_hand(g, rng)


@serialized
def last_round(g):
    s = _s(g)
    if g["phase"] != "play":
        raise PokerError("La partie n'est pas lancée")
    s["last_round"] = None if s["last_round"] is not None else [x["gid"] for x in s["seats"] if x["gid"]]
    _log(s, "notice", text="Dernier tour annoncé" if s["last_round"] is not None else "Dernier tour annulé")


@serialized
def attach(g, who, target, online=None):
    """L'animateur rattache une personne (pid gardé) à un nouvel appareil (spectateur), entre deux mains : seulement
    une personne partie, ou assise hors ligne (SPEC § 10.3). Jamais quelqu'un de présent (l'animateur lirait sa main)."""
    from . import seat_rename
    s = _s(g)
    if s["street"] not in ("between", "idle") and g["phase"] == "play":
        raise PokerError("Entre deux mains seulement")
    old = next((gid for gid, pid in s["pids"].items() if pid == who), "")
    new = next((p["id"] for p in g["players"] if p["pid"] == target), "")
    if not old or not new or old == new:
        raise PokerError("Choisis la personne et le nouvel appareil")
    if _seat_of(s, new) is not None or new in s["people"]:
        raise PokerError("Cet appareil joue déjà")
    if _player(g, old) and (online is None or online(old)):
        raise PokerError("Cette personne est encore là : elle garde sa place")
    name = s["names"].get(old, "")
    devices = [a for a, o in (g.get("aliases") or {}).items() if o == old]  # ses anciens appareils
    np = _player(g, new)
    g["players"].remove(np)
    if _player(g, old) and seat_rename.can_rename(g, old, new):
        seat_rename.rename_player(g, old, new)
    else:
        _rename(s, old, new)
        np.update(pid=s["pids"].get(new, np["pid"]))
        g["players"].append(np)
    for a in devices + [old]:  # l'ancien appareil ne joue plus cette place (ni ne lit ses cartes)
        (g.get("aliases") or {}).pop(a, None)
    if new not in s["shown"]:  # main de la donne finie, jamais montrée : le nouvel appareil ne la lit pas
        for k in ("hole", "made", "outs"):
            s[k].pop(new, None)
    _log(s, "notice", text=f"La place de {name} a été rattachée à un nouvel appareil.")


def _rename(node, old, new):
    if isinstance(node, dict):
        for k in list(node):
            v = node.pop(k)
            node[new if k == old else k] = _rename(v, old, new)
        return node
    if isinstance(node, list):
        node[:] = [_rename(v, old, new) for v in node]
        return node
    return new if node == old else node


def _ranking(g, s):
    """Classement : partie libre au résultat net ; tournoi : survivants au tapis, puis ordre d'élimination inverse."""
    people = s["people"]
    if not _tourney(s):
        rows = sorted(people, key=lambda x: -(people[x]["stack"] - people[x]["given"]))
        out, place, prev = [], 0, None
        for i, x in enumerate(rows):
            net = people[x]["stack"] - people[x]["given"]
            place = place if net == prev else i + 1
            prev = net
            out.append((x, place, net))
        return out
    gone = {x for grp in s["busted"] for x in grp}
    alive = sorted((x for x in people if x not in gone), key=lambda x: -people[x]["stack"])
    out, place = [], 0
    for i, x in enumerate(alive):
        place = place if i and people[x]["stack"] == people[alive[i - 1]]["stack"] else i + 1
        out.append((x, place, people[x]["stack"] - people[x]["given"]))
    nxt = len(alive) + 1
    for grp in reversed(s["busted"]):
        for x in grp:
            out.append((x, nxt, people[x]["stack"] - people[x]["given"]))
        nxt += len(grp)
    return out


def _finish(g, s):
    if s["street"] not in ("between", "idle"):  # main en cours : mises rendues
        for gid, c in s["hand_commit"].items():
            s["people"][gid]["stack"] += c
        s.update(_fresh_hand(), street="idle")
    rows = _ranking(g, s)
    n = len(rows)
    s["scores"] = {x: n - place for x, place, _ in rows
                   if _tourney(s) or s["people"][x]["hands"] >= 10}
    s["ranking"] = [{"gid": x, "place": place, "net": net} for x, place, net in rows]
    s["street"], s["due"], s["next_at"] = "idle", None, None
    for x in s["people"]:
        s["names"].setdefault(x, _name(g, s, x))
    g["phase"] = "end"
    # un seul premier, et qui a vraiment gagné quelque chose (tournoi, ou jetons en plus) : sinon pas de 🏆
    top = [r for r in rows if r[1] == 1]
    g["winner"] = _name(g, s, top[0][0]) if len(top) == 1 and (_tourney(s) or top[0][2] > 0) else None


@serialized
def finish(g):
    s = _s(g)
    if g["phase"] == "end":
        return
    _finish(g, s)


# ───────────────────────────── partie ─────────────────────────────
@serialized
def configure(g, settings: dict):
    s = _s(g)
    if not isinstance(settings, dict) or not settings:
        raise PokerError("Rien à régler")
    unknown = set(settings) - LOBBY_KEYS
    if unknown:
        raise PokerError("Réglage inconnu")
    if any(isinstance(v, (dict, list)) for v in settings.values()):
        raise PokerError("Réglage non valable")
    if g["phase"] == "end":
        raise PokerError("La partie est finie")
    if g["phase"] == "play":
        if set(settings) - BETWEEN_KEYS or "blinds" in settings and _tourney(s):
            raise PokerError("Ce réglage se change dans la salle d'attente")
        if s["street"] not in ("between", "idle"):
            raise PokerError("Change les réglages entre deux mains")
    new = dict(s)
    if "format" in settings:
        if settings["format"] not in FORMATS:
            raise PokerError("Format inconnu")
        d = _defaults(settings["format"])
        for k in ("sb", "bb", "start_stack", "rebuy_max", "think", "bank", "random_seats", "speed", "level"):
            new[k] = d[k]
        new["format"] = settings["format"]
        if new["format"] == "eclair":
            new["size"] = min(new["size"], 6)
    for k, v in settings.items():
        if k == "format":
            continue
        if k == "variant":
            if v not in VARIANTS:
                raise PokerError("Variante inconnue")
            new["variant"] = v
            if "structure" not in settings:
                new["structure"] = "pl" if v == "plo" else "nl"
        elif k == "structure":
            if v not in ("nl", "pl"):
                raise PokerError("Structure inconnue")
            new[k] = v
        elif k == "discard_at":
            if v not in ("preflop", "flop"):
                raise PokerError("Choix inconnu")
            new[k] = v
        elif k == "size":
            if isinstance(v, bool) or v not in SIZES:
                raise PokerError("Taille de table : 2 à 9 places")
            new[k] = v
        elif k == "blinds":
            if v not in BLINDS or _tourney(new):
                raise PokerError("Blindes inconnues")
            new["sb"], new["bb"] = BLINDS[v]
        elif k == "start_stack":
            ok = {"libre": {50 * new["bb"], 100 * new["bb"], 200 * new["bb"]}, "tournoi": {1000, 1500, 2000},
                  "eclair": {500}}[new["format"]]
            if isinstance(v, bool) or v not in ok:
                raise PokerError("Tapis de départ non valable")
            new[k] = v
        elif k == "speed":
            if v not in SPEED:
                raise PokerError("Vitesse inconnue")
            new[k] = v
        elif k == "rebuy_max":
            ok = {"libre": (0, 1, 3, 5), "tournoi": (0, 1), "eclair": (0,)}[new["format"]]
            if isinstance(v, bool) or v not in ok:
                raise PokerError("Nombre de recharges non valable")
            new[k] = v
        elif k == "entry":
            if v not in ("post", "wait"):
                raise PokerError("Choix inconnu")
            new[k] = v
        elif k == "think":
            if isinstance(v, bool) or v not in ((0, 20, 30, 45, 60) if new["format"] == "libre" else (20, 30, 45, 60)):
                raise PokerError("Temps de parole non valable")
            new[k] = v
        elif k == "bank":
            if isinstance(v, bool) or v not in (0, 30, 60, 120):
                raise PokerError("Réserve non valable")
            new[k] = v
        elif k == "help":
            if v not in ("all", "name", "serious"):
                raise PokerError("Niveau d'aide inconnu")
            if g["phase"] == "play":
                new["help_next"] = v
            else:
                new["help"] = v
        else:  # booléens
            if not isinstance(v, bool):
                raise PokerError("Réglage non valable")
            new[k] = v
    if new["format"] == "eclair" and new["size"] > 6:
        raise PokerError("Éclair : 6 places au plus")
    if g["phase"] == "lobby" and "start_stack" not in settings and ("format" in settings or "blinds" in settings) \
            and new["format"] == "libre":
        new["start_stack"] = 100 * new["bb"]
    seated = [x["gid"] for x in s["seats"] if x["gid"]]
    if new["size"] < len(seated):
        raise PokerError("Moins de places que de joueurs assis")
    if new["size"] != s["size"]:
        _resize(s, new["size"])
    help_changed = g["phase"] == "play" and "help" in settings and new["help_next"] != s["help_next"]
    bank_changed = new["bank"] != s["bank"]
    for k in (LOBBY_KEYS - {"blinds", "size"}) | {"sb", "bb", "help_next", "level"}:
        s[k] = new[k]
    if help_changed:  # annoncé seulement une fois tout le réglage accepté
        _log(s, "notice", text="L'animateur a changé les aides (à partir de la prochaine main).")
    if bank_changed:  # nouvelle réserve de temps : chacun repart avec elle
        for st in s["people"].values():
            st["bank_left"] = s["bank"]
    if g["phase"] == "lobby":
        for gid in s["people"]:
            s["people"][gid].update(stack=s["start_stack"], given=s["start_stack"], bank_left=s["bank"])


def _resize(s, size):
    old = s["seats"]
    if size > len(old):
        s["seats"] = old + [{"gid": None} for _ in range(size - len(old))]
        s["size"] = size
        return
    keep = [i for i, x in enumerate(old) if x["gid"]]
    drop = len(old) - size
    # d'abord les places vides sans D, PB ni GB ; sinon la donne repart à neuf (jamais deux blindes sur une place)
    pos = {s["button"], s["sb_seat"], s["bb_seat"]}
    empty = [i for i in range(len(old) - 1, -1, -1) if not old[i]["gid"]]
    removable = ([i for i in empty if i not in pos] + [i for i in empty if i in pos])[:drop]
    if pos & set(removable):
        s["button"] = s["sb_seat"] = s["bb_seat"] = None
        s["prev_payers"] = []
    if s["offer"] and s["offer"]["seat"] in removable:
        s["offer"] = None
    kept = [i for i in range(len(old)) if i not in removable]
    remap = {o: n for n, o in enumerate(kept)}

    def m(seat):
        if seat is None:
            return None
        while seat not in remap:
            seat = (seat - 1) % len(old)
        return remap[seat]
    for k in ("button", "sb_seat", "bb_seat"):
        s[k] = m(s[k])
    if s["offer"]:
        s["offer"]["seat"] = m(s["offer"]["seat"])
    s["seats"] = [old[i] for i in kept]
    s["size"] = size
    assert all(old[i]["gid"] for i in keep)


@serialized
def seat_room(g, rng=None):
    """Lancement depuis la salle : taille juste au-dessus du nombre de personnes avec téléphone, assises d'office."""
    s = _s(g)
    people = [p for p in g["players"] if not p.get("manual")]
    n = len(people)
    size = next((x for x in (2, 5, 6, 7, 9) if x > n), 9) if n < 9 else 9
    if s["format"] == "eclair":
        size = min(size, 6)
    if size != s["size"]:
        s["size"] = size
        s["seats"] = [{"gid": None} for _ in range(size)]
        for x in s["people"].values():
            x["status"] = "out"
    if s["random_seats"]:
        people = list(people)
        (rng or RNG).shuffle(people)
    for p in people:
        free = [i for i, x in enumerate(s["seats"]) if not x["gid"]]
        if not free or _seat_of(s, p["id"]) is not None:
            continue
        s["people"].setdefault(p["id"], _new_person(s))
        s["people"][p["id"]]["status"] = "in"
        s["names"][p["id"]], s["pids"][p["id"]] = p["name"], p["pid"]
        s["seats"][free[0]]["gid"] = p["id"]


@serialized
def start(g, rng=None):
    s = _s(g)
    if g["phase"] != "lobby":  # un 2e « start » (double toucher, ou en pleine main) détruirait les mises en jeu
        raise PokerError("La partie a déjà commencé")
    seated = [x["gid"] for x in s["seats"] if x["gid"] and _player(g, x["gid"])]
    if len(seated) < 2:
        raise PokerError("Il faut au moins 2 joueurs assis")
    if s["random_seats"] and s["hand_no"] == 0:
        (rng or RNG).shuffle(s["seats"])
    g["phase"] = "play"
    for gid in seated:
        s["people"][gid]["status"] = "in"
    _new_hand(g, rng)


@serialized
def reset(g):
    """« Rejouer » : nouvelle partie, mêmes places, tapis remis au départ ; le journal continue (seq)."""
    s = _s(g)
    if g["phase"] == "play":  # jamais en pleine partie : « Terminer » d'abord (classement, jetons rendus)
        raise PokerError("Termine d'abord la partie en cours")
    seq, log = s["seq"], s["log"]
    keep = {k: s[k] for k in (LOBBY_KEYS - {"blinds"}) | {"sb", "bb"}}
    seats = [x["gid"] if x["gid"] and _player(g, x["gid"]) else None for x in s["seats"]]
    init(g)
    s = g["poker"]
    s.update(keep)
    s["level"] = 0
    if _tourney(s):
        s["sb"], s["bb"] = LADDER[0]
    s["seats"] = [{"gid": x} for x in seats]
    for gid in filter(None, seats):
        s["people"][gid] = _new_person(s)
        s["names"][gid] = _name(g, s, gid)
        s["pids"][gid] = _player(g, gid)["pid"]
    s["seq"], s["log"] = seq, log
    g["phase"], g["round"], g["winner"] = "lobby", 0, None


@serialized
def settle(g, away):
    """« Je me lève » : ce qui attendait l'absent avance (parole sinon couché à son tour)."""
    s = g.get("poker")
    if s and g["phase"] == "play":
        _advance(g, s)


@serialized
def tick(g, online=None) -> bool:
    """Le temps avance à la lecture (sous le verrou) : étape de la main à l'heure (une seule fois), offres, pendule,
    temps de parole, joueur hors ligne, donne suivante."""
    s = g.get("poker")
    if not s or g.get("type") != "poker" or g["phase"] != "play" or g.get("paused"):
        return False
    changed = False
    for _ in range(20):
        now = _now()
        before = (s["act"], s["seq"])
        d = s["due"]
        p = s["to_act"]
        if d and now >= d["at"]:
            s["due"] = None  # une étape ne part qu'une fois
            if d["kind"] == "discard":
                _finish_discard(g, s)
            else:
                _deal_next(g, s)
        elif s["offer"] and now >= s["offer"]["until"]:
            s["offered"].append(s["offer"]["gid"])
            s["offer"] = None
            _offer_next(g, s)
            changed = True
        elif p and s["clock"] and now >= s["clock"]["until"]:
            away = s["clock"]["away"]
            _auto(g, s, p, "clock")
            if away:
                _stand_up(g, s, p, "lead")
            _advance(g, s)
        elif p and s["think"] and now >= s["turn_at"] + s["think"] + s["people"][p]["bank_left"]:
            st = s["people"][p]
            st["bank_left"] = 0
            st["timeouts"] += 1
            _auto(g, s, p, "timeout")
            if st["timeouts"] >= 2:
                _stand_up(g, s, p, "time")
            _advance(g, s)
        elif p and online is not None and not online(p) and now >= s["turn_at"] + OFFLINE_SECS:
            _auto(g, s, p, "offline")
            _stand_up(g, s, p, "offline")
            _advance(g, s)
        elif s["street"] == "between" and s["next_at"] and now >= s["next_at"]:
            if not _new_hand(g):
                _tourney_settle(g, s)
        elif s["street"] == "idle" and _tourney_settle(g, s):
            changed = True
        elif s["street"] == "idle" and len(_candidates(g, s)) >= 2:
            if not _new_hand(g):
                break
        elif p and (_away(g, p) or p in s["ahead"] or s["people"][p]["leaving"]):
            _advance(g, s)
        if (s["act"], s["seq"]) == before and not changed:
            break
        changed = True
        if g["phase"] != "play":
            break
    return changed


# ───────────────────────────── vue ─────────────────────────────
def _status(g, s, gid):
    st = s["people"][gid]
    if st["status"] in ("broke", "busted"):
        return st["status"]
    if st["status"] == "new":
        return "wait_button" if st["wait"] == "button" else "wait_bb" if st["wait"] == "bb" or st["choice"] == "wait" \
            else "in"
    if not _tourney(s) and _away(g, gid) and g["phase"] == "play":
        return "sitout"
    return "in"


def _joins(g, s, seat):
    if g["phase"] != "play" or s["bb_seat"] is None:
        return {"post": "next", "wait": 0}
    size = s["size"]
    cont = [i for i in range(size) if _kind(g, s, i) == "in"]
    if len(cont) < 2:
        return {"post": "next", "wait": 0}
    paid = set(s["prev_payers"])
    ok = lambda t: t == seat or _kind(g, s, t) in ("in", "new")
    nb = _first(_after(size, s["bb_seat"], lambda t: ok(t) and _gid_at(s, t) not in paid), _after(size, s["bb_seat"], ok))
    if seat == nb:
        return {"post": "next", "wait": 0}
    if seat in _arc(size, s["sb_seat"], nb):
        return {"post": "button", "wait": 0}
    wait = sum(1 for t in _arc(size, nb, seat) if ok(t))
    if wait <= 1:
        return {"post": "bb", "wait": 1}
    return {"post": "next", "wait": wait}


def _chance(p):
    if p >= .45:
        return "1 chance sur 2"
    m = round(1 / p)
    if p >= 1 / m - 1e-9:
        return f"1 chance sur {m}"
    if p >= .9 / m:
        return f"presque 1 sur {m}"
    return f"1 chance sur {math.ceil(1 / p)}"


def _tier(hole):
    a, b = sorted((H.value(c) for c in hole), reverse=True)
    suited = hole[0][-1] == hole[1][-1]
    if a == b:
        return 0 if a >= 10 else 1 if a >= 7 else 2
    if (a, b) == (14, 13):
        return 0
    if (a, b) in ((14, 12), (14, 11), (13, 12)):
        return 1
    if a == 14 and suited or b >= 11 or suited and a - b == 1:
        return 2
    return 3


TIERS = (("Main de départ très forte", "Très forte main de départ."),
         ("Bonne main de départ", "Bonne main de départ."),
         ("Main jouable", "Main jouable : elle gagne parfois."),
         ("Main de départ faible", "Main de départ faible : elle gagne rarement."))


def _advice(s, gid, tc):
    if s["help"] != "all" or gid not in _live(s):
        return None
    hole = s["hole"].get(gid) or []
    if not s["board"]:
        if len(hole) == 2 and s["variant"] != "plo":
            short, full = TIERS[_tier(hole)]
            return {"short": short, "full": full}
        return None
    o = s["outs"].get(gid)
    pot = _pot_total(s)
    need = f"Suivre {tc} pour un pot de {pot} : il suffit que ça marche 1 fois sur {(pot + tc) // tc}." if tc else ""
    if not o:
        if not tc:
            return None
        made = s["made"].get(gid) or {}
        if made.get("cat") == H.HIGH:  # rien en main : jamais un conseil qui pousse à suivre
            return {"short": f"Rien pour l'instant · il faudrait gagner 1 fois sur {(pot + tc) // tc}",
                    "full": f"Ta main : rien pour l'instant. Suivre {tc} pour un pot de {pot} ne "
                            f"vaut le coup que si tu gagnes au moins 1 fois sur {(pot + tc) // tc}."}
        return {"short": f"Pot : 1 fois sur {(pot + tc) // tc} suffit", "full": need}
    n, unseen = o["n"], 52 - len(hole) - len(s["board"])
    nxt = n / unseen
    end = nxt if len(s["board"]) == 4 else 1 - (unseen - n) * (unseen - n - 1) / (unseen * (unseen - 1))
    p = nxt if tc and _stack(s, gid) > tc else end
    when = "à la prochaine carte" if p is nxt and len(s["board"]) == 3 else "d'ici la fin"
    full = f"{n} cartes t'aident : {_chance(p)} {when}." + (" " + need if tc else "")
    short = f"{n} cartes t'aident" if not tc else f"{_chance(p).replace('1 chance sur', '1 sur')} · il faut 1 sur {(pot + tc) // tc}"
    return {"short": short, "full": full}


def _table(s):
    lvl = None
    if _tourney(s):
        served = max(2, len(s["dealt"]) or 2)
        left = max(0, math.ceil(SPEED.get(s["speed"], 1.5) * served) - s["hands_in_level"])
        lvl = {"n": s["level"] + 1, "sb": s["sb"], "bb": s["bb"], "ante": 0, "hands_left": left}
    return {"variant": s["variant"], "variant_label": VARIANTS[s["variant"]][0], "structure": s["structure"],
            "format": s["format"], "size": s["size"], "unit": s["unit"], "start_stack": s["start_stack"],
            "blinds": {"sb": s["sb"], "bb": s["bb"], "ante": 0}, "level": lvl,
            "speed": s["speed"] if _tourney(s) else None, "late_levels": s["late_levels"] if s["format"] == "tournoi" else None,
            "help": s["help"], "help_next": s["help_next"], "think": s["think"], "bank": s["bank"],
            "open_showdown": s["open_showdown"], "confirm_allin": s["confirm_allin"], "burn": s["burn"],
            "random_seats": s["random_seats"], "rebuy_max": s["rebuy_max"], "rebuy_below": s["start_stack"] // 2,
            "entry": s["entry"], "discard_at": s["discard_at"] if s["variant"] == "pine" else None,
            "last_round": s["last_round"] is not None}


def mode_label(g) -> str:
    s = g["poker"]
    return f"{VARIANTS[s['variant']][0]} · {FORMATS[s['format']]}"


@serialized
def view(g, gid):
    s = g["poker"]
    now = _now()
    in_hand = s["street"] not in ("between", "idle")
    seat_me = _seat_of(s, gid) if gid else None
    stm = s["people"].get(gid) if gid else None
    if stm and stm["leaving"]:
        seat_me = None  # revenu pendant que sa main à tapis finit : spectateur
    is_lead = bool(gid) and (gid == g.get("host") or gid in g.get("leads", []))
    seats = []
    for i, x in enumerate(s["seats"]):
        pg = x["gid"]
        if not pg:
            seats.append({"seat": i, "empty": True, "joins": _joins(g, s, i)})
            continue
        st = s["people"][pg]
        live = pg in s["dealt"] and pg not in s["folded"]
        p = _player(g, pg)
        seats.append({
            "seat": i, "pid": p["pid"] if p else s["pids"].get(pg, ""), "name": p["name"] if p else s["names"].get(pg, ""),
            "stack": st["stack"], "bet": _sc(s, pg), "did": s["acts"].get(pg), "status": _status(g, s, pg),
            "away": _away(g, pg) and bool(p), "online": True, "folded": pg in s["folded"], "allin": pg in s["allin"],
            "cards": len(s["hole"].get(pg, [])) if live and in_hand else 0, "button": i == s["button"],
            "blind": s["blinds_of"].get(pg) if s["street"] == "preflop" else None, "turn": s["to_act"] == pg,
            "me": i == seat_me, "shown": [card(c) for c in s["shown"][pg]] if pg in s["shown"] else None,
            "rebuys": st["rebuys"], "leaving": st["leaving"] or not p})
    turn = None
    if s["to_act"]:
        st = s["people"][s["to_act"]]
        turn = {"seat": _seat_of(s, s["to_act"]), "secs": round(now - s["turn_at"], 1), "limit": s["think"],
                "bank_left": st["bank_left"] if s["think"] else 0,
                "clock": {"secs_left": max(0.0, round(s["clock"]["until"] - now, 1))} if s["clock"] else None}
    # pots ramassés à la fin du dernier tour ; les mises du tour en cours restent devant les joueurs
    collected = [{"id": i, "amount": p["amount"], "seats": [_seat_of(s, q) for q in p["eligible"]]}
                 for i, p in enumerate(s["pots"])] if in_hand else []
    out = {
        "table": _table(s),
        "lobby": {"can_start": len([x for x in s["seats"] if x["gid"]]) >= 2,
                  "why": None if len([x for x in s["seats"] if x["gid"]]) >= 2 else "Il faut au moins 2 joueurs assis"}
        if g["phase"] == "lobby" else None,
        "hand_no": s["hand_no"], "street": s["street"], "token": _token(s),
        "button": s["button"], "sb_seat": s["sb_seat"], "bb_seat": s["bb_seat"], "dead_sb": s["dead_sb"],
        "dead_button": s["dead_button"], "board": [card(c) for c in s["board"]], "pots": collected,
        "pot_total": _pot_total(s) if in_hand else 0, "current_bet": s["current_bet"] if in_hand else 0,
        "to_act": _seat_of(s, s["to_act"]) if s["to_act"] else None, "turn": turn, "seats": seats,
        "spectators": sum(1 for p in g["players"] if _seat_of(s, p["id"]) is None),
        "waitlist": [{"pid": (_player(g, x) or {}).get("pid", ""), "name": _name(g, s, x)} for x in s["waitlist"]],
        "notice": s["notice"],
        "next_in": max(0.0, round(s["next_at"] - now, 1)) if s["street"] == "between" and s["next_at"] else None,
        "due_in": max(0.0, round(s["due"]["at"] - now, 1)) if s["due"] else None,
        "log": [{**{k: v for k, v in e.items() if k != "t"}, "age": round(now - e["t"], 1)} for e in s["log"]],
        "seq": s["seq"], "results": s["results"] if s["street"] == "between" or g["phase"] == "end" else None,
        "ranking": None,
    }
    if g["phase"] == "end" and s["ranking"]:
        out["ranking"] = [{"pid": (_player(g, r["gid"]) or {}).get("pid") or s["pids"].get(r["gid"], ""),
                           "name": _name(g, s, r["gid"]), "place": r["place"], "net": r["net"],
                           "rebuys": s["people"][r["gid"]]["rebuys"], "points": s["scores"].get(r["gid"], 0),
                           "me": r["gid"] == gid} for r in s["ranking"]]
    if not gid:
        out["me"] = None
        return out
    rank = s["waitlist"].index(gid) + 1 if gid in s["waitlist"] else None
    offer = s["offer"] if s["offer"] and s["offer"]["gid"] == gid else None
    free = any(not x["gid"] and not (s["offer"] and s["offer"]["seat"] == i and s["offer"]["gid"] != gid)
               for i, x in enumerate(s["seats"]))
    open_ = g["phase"] == "lobby" or s["format"] == "libre" or s["format"] == "tournoi" and _late_open(s)
    me = {"seat": seat_me, "status": _status(g, s, gid) if seat_me is not None else None, "waitlist_rank": rank,
          "offer": {"seat": offer["seat"], "secs_left": max(0.0, round(offer["until"] - now, 1))} if offer else None,
          "can_sit": seat_me is None and free and open_ and g["phase"] != "end" and not (stm and stm["leaving"]),
          "can_wait": seat_me is None and not free and open_ and g["phase"] != "end"}
    if seat_me is None:
        out["me"] = me
        return out
    st = stm
    dealt = gid in s["dealt"] and in_hand
    mine = gid in s["dealt"] and s["street"] != "idle"
    my_turn = s["to_act"] == gid
    tc = to_call(s, gid) if dealt else 0
    can_raise, why, lo, hi = _bounds(s, gid) if my_turn else (False, None, None, None)
    ahead_options = []
    if dealt and not my_turn and gid in _active(s) and s["to_act"] and s["street"] != "discard":
        kinds = ("checkfold", "check", "callany") if not tc else ("fold", "call", "callany")
        for k in kinds:
            if k in ("call", "callany") and tc >= st["stack"]:
                continue
            row = {"kind": k, "label": f"Suivre {tc}" if k == "call" else AHEAD[k]}
            if k == "call":
                row["amount"] = tc
            ahead_options.append(row)
    dropped = s["ahead_dropped"].get(gid)
    disc = None
    if s["street"] == "discard" and gid in _live(s):
        disc = {"secs_left": max(0.0, round(s["due"]["at"] - now, 1)) if s["due"] else 0.0,
                "done": gid in s["discarded"], "suggested": None if gid in s["discarded"] else _discard_auto(s, gid)}
    p_to_act = s["to_act"]
    me.update({
        "hole": [card(c) for c in s["hole"].get(gid, [])] if mine else [],
        # gardé entre deux mains après un abattage : on voit encore ce qu'on avait (pourquoi on a perdu)
        "made": s["made"].get(gid) if (dealt or s["street"] == "between" and gid in s["dealt"] and s["results"]
                                       and not s["results"]["uncontested"]) and gid not in s["folded"]
        and s["help"] != "serious" else None,
        "advice": _advice(s, gid, tc) if dealt and gid not in s["folded"] else None,
        "my_turn": my_turn, "to_call": tc, "can_check": my_turn and not tc,
        "call": {"amount": min(tc, st["stack"]), "allin": tc >= st["stack"]} if my_turn and tc else None,
        "can_raise": can_raise, "raise_why": why if my_turn else None, "min_to": lo, "max_to": hi,
        "presets": _presets(s, gid, lo, hi) if can_raise else [],
        "ahead": s["ahead"].get(gid), "ahead_options": ahead_options,
        "ahead_dropped": dropped["text"] if dropped and now - dropped["t"] < 5 else None,
        "ahead_done": s["ahead_done"].get(gid),
        "can_clock": bool(p_to_act) and p_to_act != gid and not s["clock"] and now - (s["turn_at"] or now) >= CLOCK_AFTER,
        "can_skip": is_lead and bool(p_to_act) and p_to_act != gid and now - (s["turn_at"] or now) >= SKIP_AFTER,
        "can_show": s["street"] == "between" and gid in s["dealt"] and gid not in s["shown"] and bool(s["hole"].get(gid)),
        "discard": disc,
        "can_rebuy": s["format"] != "eclair" and _can_rebuy_now(s, st) and not st["rebuy_pending"],
        "rebuy_pending": st["rebuy_pending"], "rebuys_left": max(0, s["rebuy_max"] - st["rebuys"]),
        "stand_after": st["stand_after"],
        "net": st["stack"] + s["hand_commit"].get(gid, 0) - st["given"],
        "return_choice": "ask" if st["missed_bb"] and not st["asked"] and not _tourney(s)
        and not _away(g, gid) and (st["sat_out"] or st["status"] == "new") else None,
        "attachable": [{"pid": s["pids"].get(x, ""), "name": s["names"].get(x, "")} for x, y in s["people"].items()
                       if (not _player(g, x)) and y["status"] != "busted" and s["pids"].get(x)] if is_lead else None,
    })
    out["me"] = me
    return out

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

STREET_GAP = 1.0
DISCARD_SECS, OFFER_SECS, CLOCK_SECS, OFFLINE_SECS = 20.0, 30.0, 30.0, 30.0
CLOCK_AFTER, SKIP_AFTER, NEXT_AFTER = 60.0, 30.0, 1.5
LOG_SIZE = 80
LADDER = [(10, 20), (15, 30), (25, 50), (50, 100), (75, 150), (100, 200), (150, 300), (200, 400), (300, 600),
          (400, 800), (600, 1200), (800, 1600), (1000, 2000), (1500, 3000), (2000, 4000)]
SPEED = {"fast": 1.0, "normal": 1.5, "long": 2.0}
VARIANTS = {"nlhe": ("Texas Hold'em", 2), "plo": ("Omaha", 4), "pine": ("Pineapple", 3)}
FORMATS = {"libre": "Partie libre", "tournoi": "Tournoi", "eclair": "Éclair", "sprint": "Sprint à 3"}
KO = ("eclair", "sprint")  # petits tournois : ni arrivée en cours ni recharge
CAP = {"eclair": 6, "sprint": 3}


def min_players(fmt):
    return 3 if fmt == "sprint" else 2


def _room_size(fmt, size):
    return max(min_players(fmt), min(size, CAP.get(fmt, 9)))


LEVEL_SECS = 120  # Sprint à 3 : un niveau toutes les 2 min de jeu (la pause de games.py décale `level_at`)
BLINDS = {"5/10": (5, 10), "10/20": (10, 20), "25/50": (25, 50)}
SIZES = range(2, 10)
FACES = {"J": "Valet", "Q": "Dame", "K": "Roi", "A": "As"}
SUITS = {"C": "trèfle", "D": "carreau", "H": "cœur", "S": "pique"}
AHEAD = {"checkfold": "Parole ou couché", "check": "Parole", "call": "Suivre", "callany": "Suivre tout",
         "fold": "Se coucher"}
LOBBY_KEYS = {"variant", "structure", "discard_at", "format", "size", "start_stack", "blinds", "speed", "rebuy_max",
              "entry", "think", "bank", "help", "open_showdown", "confirm_allin", "burn", "random_seats"}
BETWEEN_KEYS = {"size", "entry", "think", "bank", "help", "open_showdown", "confirm_allin", "blinds"}
FL_CAP = 4  # limite fixe : 1 mise + 3 relances par tour, même à deux (règle maison, SPEC-v3 § 11)
# La partition des cartes (SPEC-v3 § 5.1), en secondes : copie identique de TEMPO dans app/static/poker-fx.js.
# Aucun réglage ne la raccourcit (demande de l'admin : « laisser le temps de défiler les cartes »).
TEMPO = {"collect": 0.46, "flop": 1.16, "flop_runout": 1.66, "street": 0.60, "river_slow": 1.97, "hold": 0.90,
         "sweat": 0.50, "reveal_min": 0.32, "reveal_max": 0.75, "reveal_total": 2.6, "verdict": 0.45,
         "tier": [0, 0, 0.45, 0.50, 0.80, 0.80, 1.50, 1.30, 1.80, 2.00], "cooler": 0.90, "river": 1.00, "split": 0.30,
         "award": 1.35, "merge": 0.25, "award_max": 4.0, "bust": 1.20, "lag": 1.00, "read": 2.5, "read_help": 3.5,
         "pause_max": 18.0, "floor": 7.0, "floor_showdown": 9.0,
         "reveal_until": {"flop": 1.2, "turn": 0.6, "river": 0.6}}
# Préréglages (SPEC-v3 § 3) : un seul pkset {"preset": <clé>}, en salle d'attente. Clés dans l'ordre d'écriture
# (format, variante, mises, défausse, blindes, tapis, puis le reste) ; `size` est calculé (room_size, assis).
def _preset(fmt, variant, structure, stack, think, bank, help_, shown, speed="normal", rebuy=3):
    blinds = {"blinds": "5/10"} if fmt == "libre" else {}  # tournoi, éclair : l'échelle, départ 10/20
    return {"format": fmt, "variant": variant, "structure": structure, "discard_at": "flop", **blinds,
            "start_stack": stack, "speed": speed, "rebuy_max": rebuy, "think": think, "bank": bank, "help": help_,
            "open_showdown": shown, "random_seats": fmt != "libre", "entry": "post", "confirm_allin": True, "burn": True}


PRESETS = {
    "decouverte": _preset("libre", "nlhe", "nl", 1000, 0, 0, "all", True),
    "classique": _preset("libre", "nlhe", "nl", 1000, 30, 60, "name", False),
    "limite_fixe": _preset("libre", "nlhe", "fl", 1000, 0, 0, "all", True),
    "tournoi": _preset("tournoi", "nlhe", "nl", 1500, 45, 60, "name", False, rebuy=1),
    "eclair": _preset("eclair", "nlhe", "nl", 500, 30, 30, "name", False, speed="fast", rebuy=0),
    "sprint": _preset("sprint", "nlhe", "nl", 500, 15, 15, "name", False, speed="fast", rebuy=0),
    "omaha": _preset("libre", "plo", "pl", 1000, 0, 0, "all", True),
    "crazy_pineapple": _preset("libre", "pine", "nl", 1000, 0, 0, "all", True),
}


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
            "help_next": None, "open_showdown": True, "confirm_allin": True, "burn": True, "random_seats": False,
            "last_round": None}
    if fmt != "libre":
        preset = PRESETS[fmt]
        base.update(sb=LADDER[0][0], bb=LADDER[0][1], size=_room_size(fmt, base["size"]))
        for key in ("start_stack", "rebuy_max", "think", "bank", "random_seats", "speed"):
            base[key] = preset[key]
    return base


def _fresh_hand() -> dict:
    return {"street": "idle", "button": None, "sb_seat": None, "bb_seat": None, "dead_sb": False,
            "dead_button": False, "prev_payers": [], "dealt": [], "deck": [], "burn_pile": [], "hole": {},
            "board": [], "folded": [], "allin": [], "discarded": {}, "street_commit": {}, "hand_commit": {},
            "current_bet": 0, "last_full_raise": 0, "acted": {}, "to_act": None, "turn_at": None,
            "last_aggressor": None, "clock": None, "ahead": {}, "ahead_dropped": {}, "ahead_done": {}, "made": {},
            "outs": {}, "pots": [], "due": None, "runout": False, "next_at": None, "hand_end_at": None, "acts": {},
            "shown": {}, "results": None, "blinds_of": {}, "discard_done": False, "reveal_until": None, "fl_lvl": 0,
            "fl_count": 0, "fl_seen": {}, "blind_short": 0, "sweat": None, "show_until": None}


@serialized
def init(g: dict):
    g["options"]["sips"] = 0  # jamais de gorgées au poker
    s = _defaults()
    s.update(seats=[{"gid": None} for _ in range(s["size"])], people={}, names={}, pids={}, waitlist=[], offer=None,
             busted=[], hand_no=0, deal="00000000", act=0, removed=0, log=[], seq=0, notice="", scores={},
             ranking=None, stood=[], offered=[], room_size=s["size"], next_settings={}, finish_at=None,
             level_at=None)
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


# entrées qui n'ont de sens qu'avec le début de leur main (cartes, mises, pots)
HAND_LOG = {"post", "deal", "fold", "check", "call", "bet", "raise", "allin", "board", "show", "muck", "discard",
            "uncalled", "collect", "award", "bust", "broke"}


def _log(s, k, **kw):
    s["seq"] += 1
    log = s["log"]
    log.append({"n": s["seq"], "k": k, **kw, "t": _now()})
    if len(log) > LOG_SIZE:  # coupé au début d'une main : jamais un pot sans les mains montrées qui le gagnent
        del log[:-LOG_SIZE]
        # table arrêtée (annonces en série) et plus aucun début de main : la fin de la main coupée part aussi ; une
        # main en cours ou qu'on regarde encore (plus de LOG_SIZE entrées) garde tout ce qui reste
        idle = s["street"] == "idle"
        cut = next((i for i, e in enumerate(log) if e["k"] == "hand"), None)
        if cut is None:
            cut = next((i + 1 for i in range(len(log) - 1, -1, -1) if log[i]["k"] in HAND_LOG), 0) if idle else 0
        while cut and log[cut - 1]["k"] not in HAND_LOG and log[cut - 1]["k"] != "hand":
            cut -= 1  # entre deux mains (recharge, niveau, annonce, arrivée) : jamais coupé par la donne suivante
        del log[:cut]
    return s["seq"]


def _tourney(s) -> bool:
    return s["format"] != "libre"


def _person(s, gid):
    return s["people"][gid]


def _new_person(s) -> dict:
    return {"stack": s["start_stack"], "given": s["start_stack"], "rebuys": 0, "hands": 0, "status": "in",
            "choice": None, "wait": None, "sat_out": False, "free": False, "asked": False, "missed_bb": False,
            "timeouts": 0, "bank_left": s["bank"], "rebuy_pending": False, "stand_after": False, "broke_hands": 0,
            "leaving": False, "start": s["start_stack"], "quit": False, "reentry": None, "out": None, "held": False}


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
    def reprise():  # 1re donne, ou reprise : tout le monde entre gratuitement
        dealt = sorted(cont + news)
        if len(dealt) < 2:
            return None, []
        inn = lambda t: t in dealt
        before = lambda x: _after(size, x, lambda t: t in dealt and _after(size, t, inn) == x)
        if s["bb_seat"] is None:
            d = rng.choice(dealt)
            bb = _after(size, d if len(dealt) == 2 else _after(size, d, inn), inn)
        else:
            bb = _first(_after(size, s["bb_seat"], lambda t: inn(t) and gid(t) not in paid), _after(size, s["bb_seat"], inn))
            # « J'attends ma GB » tenu en reprise aussi (SPEC-v3 § 4.8) : l'arrivant attend, sauf si la GB tombe
            # sur lui ; s'il faut quelqu'un pour jouer à deux, le 1er qui attend après la GB joue (tête-à-tête forcé)
            st_ = lambda t: s["people"][gid(t)]
            rest = [t for t in dealt if t == bb or kinds[t] == "in" or st_(t)["choice"] != "wait" or st_(t)["free"]]
            for t in sorted(dealt, key=lambda t: (t - bb) % size):
                if len(rest) < 2 and t not in rest:
                    rest.append(t)
            for t in dealt:
                if t not in rest:
                    s["people"][gid(t)]["wait"] = "bb"
            dealt = sorted(rest)
        for i in dealt:
            s["people"][gid(i)]["status"] = "in"
        sb = before(bb)
        d = sb if len(dealt) == 2 else before(sb)
        s.update(button=d, sb_seat=sb, bb_seat=bb, dead_sb=False, dead_button=False)
        return dealt, []

    def normal():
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

    if s["bb_seat"] is None or not cont:
        return reprise()
    if len(cont) < 2:
        # un seul joueur qui continue : la règle normale d'abord (un arrivant n'est jamais servi au D ni à la PB,
        # un « J'attends ma GB » attend) ; la reprise seulement si elle ne sert pas deux joueurs
        saved = {x["gid"]: dict(s["people"][x["gid"]]) for x in s["seats"] if x["gid"]}
        dealt, entries = normal()
        if dealt:
            return dealt, entries
        for x, st in saved.items():
            s["people"][x].clear()
            s["people"][x].update(st)
        return reprise()
    return normal()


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
        if gid not in s["offered"] and _player(g, gid) and not _away(g, gid) and not _sit_refusal(g, s, gid):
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


def _drop_quit(s, st):
    """Abandon de tournoi : les jetons qui restent sortent du jeu (`removed`, invariant 1), jamais à un autre."""
    if st["quit"] and st["stack"]:
        s["removed"] += st["stack"]
        st["stack"] = 0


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
    if s["format"] == "sprint":  # au temps : entre deux mains, une fois l'échéance passée
        if s["level_at"] is not None and _now() >= s["level_at"] and s["level"] < len(LADDER) - 1:
            s["level"] += 1
            s["level_at"] = _now() + LEVEL_SECS
            s["sb"], s["bb"] = LADDER[s["level"]]
            _log(s, "level", level=s["level"] + 1, sb=s["sb"], bb=s["bb"], ante=0)
        return
    served = max(2, len(s["dealt"]) or 2)
    if s["hands_in_level"] >= math.ceil(SPEED.get(s["speed"], 1.5) * served) and s["level"] < len(LADDER) - 1:
        s["level"] += 1
        s["hands_in_level"] = 0
        s["sb"], s["bb"] = LADDER[s["level"]]
        _log(s, "level", level=s["level"] + 1, sb=s["sb"], bb=s["bb"], ante=0)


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
            _drop_quit(s, st)
            _free_seat(g, s, gid)
    lapsed = []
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
                lapsed.append(gid)
            elif not _tourney(s) and st["broke_hands"] >= 3:
                _stand_up(g, s, gid, "chips")
        if not _tourney(s):  # partie libre : un levé n'est plus servi ; revenu, il repasse par l'arrivée
            if _away(g, gid):
                st["sat_out"] = st["sat_out"] or st["status"] == "in"
            elif st["sat_out"] and st["status"] == "in":
                st.update(status="new", sat_out=False, free=not st["missed_bb"],
                          choice=(st["choice"] if st["asked"] else s["entry"]) if st["missed_bb"] else "post")
    if s["next_settings"]:
        _apply_pending(g, s)
    if lapsed:  # tous ensemble, rangés par tapis au départ de la main où ils ont sauté (SPEC-v3 § 4.6) ; après un
        # changement du nombre de places, pour que `seat` du journal soit la place qu'on lira
        for gid in lapsed:
            s["people"][gid]["reentry"] = None
        _bust(s, lapsed)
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
    s["blind_short"] = s["sb"] + s["bb"]  # Pot limite : ce qui manque aux blindes pleines (PB morte, GB courte)
    for gid, kind, amount in posts:
        put = _commit(s, gid, amount)
        if kind in ("sb", "bb"):
            s["blind_short"] -= put
        s["blinds_of"][gid] = kind
        s["acts"][gid] = {"k": "post"}
        s["people"][gid]["missed_bb"] = s["people"][gid]["missed_bb"] and kind not in ("bb", "entry")
        _log(s, "post", seat=_seat_of(s, gid), blind=kind, amount=put, bet=_sc(s, gid), stack=_stack(s, gid),
             allin=gid in s["allin"])
    s["prev_payers"] = [bbg] + [_gid_at(s, t) for t in entries]
    s["current_bet"], s["last_full_raise"] = s["bb"], s["bb"]
    s["fl_lvl"], s["fl_count"], s["fl_seen"] = s["bb"], 1, {}  # limite fixe : la GB est la 1re mise, même courte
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
        if s["help"] == "all" and len(hole) <= 4 and len(s["board"]) in (3, 4):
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
    # le temps de réflexion part une fois la carte retournée à l'écran (SPEC-v3 § 5.3), à chaque tour de parole
    s["turn_at"] = max(_now(), s["reveal_until"] or 0) if gid else None
    s["clock"] = None


def _may_raise(s, gid) -> bool:
    if s["structure"] == "fl":  # pas encore parlé, ou une mise pleine depuis son dernier coup (SPEC-v3 R4)
        return gid not in s["fl_seen"] or s["fl_count"] > s["fl_seen"][gid]
    return gid not in s["acted"] or s["current_bet"] - s["acted"][gid] >= s["last_full_raise"]


def _fl_size(s):
    return s["bb"] if s["street"] in ("preflop", "flop") else 2 * s["bb"]


def _pot_limit(s):
    """Pot compté par le Pot limite : au préflop, comme si la PB et la GB pleines étaient posées (SPEC-v3 E3)."""
    return _pot_total(s) + (s["blind_short"] if s["street"] == "preflop" else 0)


def _bounds(s, gid):
    """(peut relancer, pourquoi pas, min, max) d'une mise « mettre à »."""
    stack, sc, tc = _stack(s, gid), _sc(s, gid), to_call(s, gid)
    if tc >= stack:
        return False, "limit", None, None
    if not [q for q in _active(s) if q != gid]:
        return False, "nobody", None, None
    if s["structure"] == "fl" and s["fl_count"] >= FL_CAP:
        return False, "cap", None, None
    if not _may_raise(s, gid):
        return False, "incomplete", None, None
    hi = sc + stack
    if s["structure"] == "fl":  # une seule cible : le niveau plein + la taille, ou le tapis pour moins
        hi = min(hi, s["fl_lvl"] + _fl_size(s))
        return (True, None, hi, hi) if hi > s["current_bet"] else (False, "limit", None, None)
    if s["structure"] == "pl":
        hi = min(hi, s["current_bet"] + _pot_limit(s) + tc)
    lo = s["current_bet"] + s["last_full_raise"] if s["current_bet"] else s["bb"]
    lo = min(lo, hi)
    if hi <= s["current_bet"]:
        return False, "limit", None, None
    return True, None, lo, hi


def _round_unit(s, x, lo, hi):
    u = s["unit"]
    return max(lo, min(hi, int((x + u / 2) // u * u)))


def _presets(s, gid, lo, hi):
    if s["structure"] == "fl":  # limite fixe : un seul montant, pas de raccourcis
        return []
    sc, tc, bb = _sc(s, gid), to_call(s, gid), s["bb"]
    pot = _pot_limit(s) if s["structure"] == "pl" else _pot_total(s)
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
        s["fl_seen"][gid] = s["fl_count"]
        _did(s, gid, "check")
        n = _log(s, "check", seat=seat, **extra)
    elif kind == "call":
        if not tc:
            raise PokerError("Rien à suivre : fais parole")
        put = _commit(s, gid, tc)
        s["acted"][gid] = s["current_bet"]
        s["fl_seen"][gid] = s["fl_count"]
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
        if s["structure"] == "fl" and to != hi:
            raise PokerError(f"Limite fixe : la mise va à {hi}")
        if to < lo and to != allin_to or to > hi:
            raise PokerError(f"Relance au moins à {lo}" if to < lo else f"Au plus {hi}")
        if to <= s["current_bet"]:
            raise PokerError(f"Relance au moins à {lo}")
        word = "raise" if s["current_bet"] else "bet"
        inc = to - s["current_bet"]
        if inc >= s["last_full_raise"]:
            s["last_full_raise"] = inc
        if s["structure"] == "fl" and 2 * (to - s["fl_lvl"]) >= _fl_size(s):  # mise pleine (R3), même un tapis
            s["fl_lvl"], s["fl_count"] = to, s["fl_count"] + 1
        s["fl_seen"][gid] = s["fl_count"]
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
    bets = any(s["street_commit"].values())  # des mises à ramasser : l'écran les fait glisser vers le pot
    _log(s, "collect", pots=[{"id": i, "amount": p["amount"]} for i, p in enumerate(pots)], pot_total=_pot_total(s))
    s["street_commit"], s["acted"] = {}, {}
    # nouvelle rue : toute case d'avance tombe, « Parole » comprise (décision v3 : valable pour la rue seulement)
    s["ahead"] = {}
    s["acts"] = {k: v for k, v in s["acts"].items() if v["k"] in ("fold", "allin")}
    s["current_bet"], s["last_full_raise"], s["last_aggressor_prev"] = 0, s["bb"], s["last_aggressor"]
    s["fl_lvl"], s["fl_count"], s["fl_seen"] = 0, 0, {}
    _set_turn(s, None)
    s["act"] += 1
    if len(_live(s)) == 1:
        _uncalled(s)
        _award(g, s, showdown=False, collected=bets)
        return
    if len(s["board"]) == 5:
        _uncalled(s)
        _showdown(g, s, collected=bets)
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
        n = 0
        if not (s["variant"] == "pine" and not s["discard_done"]):  # Pineapple : montrées après la défausse
            for gid in _order_from(s, s["button"], _live(s)):
                n += gid not in s["shown"]
                _show(s, gid)
            if n:
                s["log"][-1]["lead"] = _show_lead(s)
        wait = _reveal(n) + TEMPO["hold"]  # chaque main se retourne, puis le temps de lire qui mène
        if len(s["board"]) == 4 and s["sweat"] is None:
            s["sweat"] = _sweat(s)
            wait += TEMPO["sweat"] if s["sweat"] else 0
        s["due"] = {"kind": "runout", "at": _now() + wait, "key": f"{s['hand_no']}:{len(s['board'])}:runout"}
    else:
        s["due"] = {"kind": "street", "at": _now() + STREET_GAP, "key": f"{s['hand_no']}:{len(s['board'])}:street"}


def _show(s, gid):
    if gid in s["shown"]:
        return
    s["shown"][gid] = list(s["hole"][gid])
    _log(s, "show", seat=_seat_of(s, gid), cards=list(s["hole"][gid]), label=_key_label(s, gid))


def _key(s, gid, board=None):
    hole = s["hole"][gid]
    board = s["board"] if board is None else board
    if len(board) < 3:
        return None, []
    return H.best_omaha(hole, board) if s["variant"] == "plo" else H.best_hold(hole, board)


def _cat(key):
    """Catégorie 0 à 8 de la clé ; 9 = quinte flush royale (SPEC-v3 § 5.4)."""
    return 9 if key[1] == H.STRAIGHT_FLUSH and key[2] == 14 else key[1]


def _reveal(n):
    return n * min(TEMPO["reveal_max"], max(TEMPO["reveal_min"], TEMPO["reveal_total"] / n)) if n else 0.0


def _in_play_shown(s):
    return [x for x in _live(s) if x in s["shown"]]


def _leaders(s, gids, board):
    keys = {x: _key(s, x, board)[0] for x in gids}
    top = max(keys.values())
    return sorted(_seat_of(s, x) for x in gids if keys[x] == top)


def _show_lead(s):
    """Meneurs après le dernier retournement d'un passage à tapis : au tableau, la meilleure main ; avant le flop, en
    Hold'em seulement, la paire servie la plus haute (rien sans paire, ni en Omaha ni en Pineapple)."""
    gids = _in_play_shown(s)
    if len(s["board"]) >= 3:
        return _leaders(s, gids, s["board"]) if gids else []
    if s["variant"] != "nlhe":
        return []
    pairs = {x: H.value(s["shown"][x][0]) for x in gids if H.value(s["shown"][x][0]) == H.value(s["shown"][x][1])}
    top = max(pairs.values(), default=None)
    return sorted(_seat_of(s, x) for x, v in pairs.items() if v == top)


def _sweat(s):
    """La river peut-elle encore changer les meneurs ? Calculé sur les cartes invisibles pour TOUS (paquet, mains
    couchées, cartes jetées, brûlées) : jamais sur le seul paquet, qui trahirait une carte dans une main couchée."""
    gids = _in_play_shown(s)
    if len(gids) < 2:
        return False
    seen = set(s["board"]) | {c for x in gids for c in s["shown"][x]}
    base = _leaders(s, gids, s["board"])
    return any(_leaders(s, gids, s["board"] + [c]) != base for c in H.deck() if c not in seen)


def _trips2(s, gid):
    """Deux brelans dans les 7 cartes (main de 2 + tableau) : c'est un Full, nommé comme tel (SPEC-v3 C1)."""
    k, _ = _key(s, gid)
    if s["variant"] == "plo" or not k or k[1] != H.FULL:
        return False
    vals = [H.value(c) for c in s["hole"][gid] + s["board"]]
    return sum(1 for v in set(vals) if vals.count(v) >= 3) >= 2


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
    s["reveal_until"] = _now() + TEMPO["reveal_until"][s["street"]]
    s["act"] += 1
    extra = {}
    if s["runout"]:  # l'anneau « En tête » et les noms des mains montrées suivent chaque carte
        gids = _in_play_shown(s)
        extra = {"lead": _leaders(s, gids, s["board"]) if gids else [],
                 "labels": {str(_seat_of(s, x)): _key_label(s, x) for x in gids}}
        if len(s["board"]) == 4:
            s["sweat"] = _sweat(s)
        if len(s["board"]) >= 4:
            extra["sweat"] = bool(s["sweat"])
    _log(s, "board", street=s["street"], cards=cards, burn=s["burn"], **extra)
    _compute_made(s)
    if s["runout"]:
        if len(s["board"]) == 5:
            _showdown(g, s)
        elif len(s["board"]) == 3 and s["variant"] == "pine" and not s["discard_done"]:
            s["street"] = "discard"
            s["due"] = {"kind": "discard", "at": _now() + DISCARD_SECS, "key": f"{s['hand_no']}:discard"}
        else:
            gap = TEMPO["flop_runout"] if len(s["board"]) == 3 else \
                TEMPO["street"] + (TEMPO["sweat"] if s["sweat"] else 0)
            s["due"] = {"kind": "runout", "at": _now() + gap + TEMPO["hold"],
                        "key": f"{s['hand_no']}:{len(s['board'])}:runout"}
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


def _showdown(g, s, collected=False):
    s["street"] = "showdown"
    before = len(s["shown"])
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
    _award(g, s, showdown=True, keys=keys, collected=collected, revealed=len(s["shown"]) - before)


def _winner_info(s, gid, showdown):
    """Nom, 5 cartes, catégorie, deux brelans : seulement pour une main MONTRÉE à l'abattage, sinon null."""
    if not showdown or gid not in s["shown"]:
        return {"cat": None, "five": None, "label": None, "trips2": None}
    k, five = _key(s, gid)
    return {"cat": _cat(k), "five": H.shown(five), "label": H.label(k, five), "trips2": _trips2(s, gid)}


def _moments(s, pots, keys, won):
    """Moments forts (SPEC-v3 § 5.5), sur les seules mains montrées : une main jetée ou couchée ne compte jamais."""
    out, order = [], list(s["shown"])
    for pot in pots:  # un seul cooler par main, pot principal d'abord : les deux meilleures mains du pot
        el = [x for x in order if x in pot["eligible"]]
        if len(el) < 2:
            continue
        a, b = sorted(el, key=lambda x: keys[x], reverse=True)[:2]
        ka, kb = keys[a][1], keys[b][1]
        if keys[a] == keys[b]:  # même main (le tableau joué par les deux) : un partage, pas un duel
            continue
        if ka == kb >= H.TRIPS or min(ka, kb) >= H.FULL:
            pair = [x for x in order if x in (a, b)]
            out.append({"k": "cooler", "seats": [_seat_of(s, x) for x in pair], "cats": [_cat(keys[x]) for x in pair]})
            break
    el = [x for x in order if x in pots[0]["eligible"]]
    if len(s["board"]) == 5 and len(el) >= 2:
        turn = set(_leaders(s, el, s["board"][:4]))
        if not turn & {_seat_of(s, x) for x in won[0]}:
            out.append({"k": "river", "seats": [_seat_of(s, x) for x in won[0]]})
    for i, ws in sorted(won.items()):
        if len(ws) >= 2:
            out.append({"k": "split", "pot": i, "seats": [_seat_of(s, x) for x in ws]})
    return out


def _choreo(s, showdown, collected, revealed, cat, moments, won):
    """Durée de ce que l'écran joue après le dernier coup (SPEC-v3 § 5.3), élimination exceptée."""
    T, ks = TEMPO, {m["k"] for m in moments}
    c = T["collect"] if collected else 0.0
    if showdown:
        if s["runout"]:  # la river d'un déroulé à tapis : lente seulement si elle peut tout changer
            c += T["river_slow"] if s["sweat"] else T["street"]
        c += _reveal(revealed) + T["verdict"] + T["tier"][cat]
        c += (T["cooler"] if "cooler" in ks else 0) + (T["river"] if "river" in ks else 0)
    n = len(won)
    one = len({tuple(sorted(w)) for w in won.values()}) == 1
    c += T["award"] + T["merge"] * (n - 1) if one else min(T["award"] * n, T["award_max"])
    return c + (T["split"] if "split" in ks else 0)


def _award(g, s, showdown, keys=None, collected=False, revealed=0):
    pots = _collect_pots(s)
    res = {"hand_no": s["hand_no"], "uncontested": not showdown, "uncalled": s.pop("results_uncalled", None),
           "shown": [], "mucked": [_seat_of(s, x) for x in s.pop("mucked", [])], "pots": [], "odd": None}
    for gid in _order_from(s, s["button"], list(s["shown"])):
        k, five = _key(s, gid)
        res["shown"].append({"seat": _seat_of(s, gid), "cards": [card(c) for c in s["shown"][gid]],
                             "label": H.label(k, five) if k else H.label_preflop(s["hole"][gid]),
                             "five": H.shown(five) if k else [],
                             "cat": _cat(k) if showdown and k else None,
                             "trips2": bool(showdown and _trips2(s, gid))})
    u = s["unit"]
    won = {}
    for i in range(len(pots) - 1, -1, -1):
        pot = pots[i]
        elig = pot["eligible"]
        if showdown:
            top = max(keys[p] for p in elig)
            winners = [p for p in elig if keys[p] == top]
        else:
            winners = list(elig)
        winners = _order_from(s, s["button"], winners)
        won[i] = winners
        units, rest = divmod(pot["amount"], u)
        q, r = divmod(units, len(winners))
        shares = {w: (q + (1 if j < r else 0)) * u for j, w in enumerate(winners)}
        shares[winners[0]] += rest  # reste sous l'unité (impossible avec des multiples de l'unité)
        if r and res["odd"] is None:
            res["odd"] = {"pot": i, "seat": _seat_of(s, winners[0])}
        for w, amt in shares.items():
            # abandon de tournoi : le gain va aussi sur son tapis, qui sort du jeu en entier à la donne suivante
            # (_drop_quit) ; le retirer ici faisait fondre tapis + pot à l'écran pendant la pause (banc, 01.01)
            s["people"][w]["stack"] += amt
        why = None
        if showdown:  # comparé aux seules mains MONTRÉES : une main jetée ne se devine jamais par « why »
            losers = [keys[p] for p in elig if p not in winners and p in s["shown"]]
            why = H.why(keys[winners[0]], max(losers)) if losers else None
        info = {w: _winner_info(s, w, showdown) for w in winners}
        _log(s, "award", pot=i, amount=pot["amount"],
             winners=[{"seat": _seat_of(s, w), "amount": shares[w], "stack": _stack(s, w), **info[w]} for w in winners])
        res["pots"].append({"id": i, "amount": pot["amount"], "seats": [_seat_of(s, p) for p in elig],
                            "winners": [{"seat": _seat_of(s, w), "amount": shares[w],
                                         **info[w], "label": _key_label(s, w) if showdown else None} for w in winners],
                            "why": why})
    res["moments"] = _moments(s, pots, keys, won) if showdown else []
    cat = _cat(max(keys[w] for ws in won.values() for w in ws)) if showdown else 0
    choreo = _choreo(s, showdown, collected, revealed, cat, res["moments"], won)
    s["hand_commit"] = {}
    s["pots"] = []
    s["results"] = res
    _hand_end(g, s, showdown, len(pots), choreo)


def _out_key(s, x):
    """Rang d'une élimination : la main où le tapis est tombé à 0, puis le tapis au départ de cette main ; abandon :
    juste avant ou juste après la main, puis l'ordre des départs. Une clé plus grande finit devant ; égales = même
    place."""
    st = s["people"][x]
    out = st["out"] if st.get("out") is not None else s["hand_no"]
    # abandon : classé au moment du départ, le dernier parti devant (jamais à égalité ni par son tapis)
    return (out, st["quit_seq"]) if st.get("quit_seq") is not None else (out, st["start"])


def _bust(s, gids):
    """Tournoi : ces joueurs sont éliminés (tapis à 0 sans re-entrée, ou abandon). Leur place ne s'annonce que si elle
    ne peut plus changer : tant qu'une re-entrée est ouverte pour quelqu'un qui finirait à leur hauteur ou derrière
    eux (clé ≤ la leur), ils attendent (`held`) et partent tous ensemble quand elle se décide (SPEC-v3 § 4.6)."""
    for x in gids:
        st = s["people"][x]
        if st["status"] != "busted":
            st["held"] = True
            if st.get("out") is None:
                st["out"] = s["hand_no"]
    _release(s)


def _release(s, everyone=False):
    people = s["people"]
    gone = {x for grp in s["busted"] for x in grp}
    pending = [] if everyone else [_out_key(s, x) for x, st in people.items()
                                   if x not in gone and st["status"] == "broke" and st["reentry"] is not None]
    lim = min(pending, default=None)
    go = [x for x, st in people.items() if st.get("held") and x not in gone and (lim is None or _out_key(s, x) < lim)]
    if not go:
        return
    for x in go:
        people[x].update(status="busted", held=False)
    # TDA : s["busted"] va de la pire place à la meilleure (_ranking le lit à l'envers), un groupe par clé ; le
    # journal dit la même place que le classement : 1 + ceux qui restent + les groupes devant.
    keys = sorted({_out_key(s, x) for grp in s["busted"] for x in grp} | {_out_key(s, x) for x in go})
    every = [x for grp in s["busted"] for x in grp] + go
    s["busted"] = [[x for x in every if _out_key(s, x) == k] for k in keys]
    place = 1 + sum(1 for x in people if x not in gone and x not in go)
    for grp in reversed(s["busted"]):
        if any(x in go for x in grp):
            for x in grp:
                if x in go and (i := _seat_of(s, x)) is not None:
                    _log(s, "bust", seat=i, place=place)
        place += len(grp)


def _alive_count(s):
    # un joueur à tapis en pleine main (tapis 0, toujours dans le coup) est encore en vie : sinon un éliminé qui quitte
    # la table finissait le tournoi au milieu d'un tapis (relecture finale, 30.12)
    live = s["street"] not in ("between", "idle")
    return sum(1 for x, st in s["people"].items() if st["status"] not in ("busted",) and not st["quit"]
               and not st.get("held") and (st["stack"] > 0 or st["status"] == "broke" or (live and x in s["dealt"] and x in s["allin"])))


def _tourney_settle(g, s):
    """Tournoi qui ne peut plus donner (moins de 2 joueurs servables) : re-entrées échues éliminées ; un seul joueur
    en vie -> fin. Sinon la salle restait à « En attente d'un 2e joueur » pour toujours."""
    if not _tourney(s) or g["phase"] != "play":
        return False
    if len(_candidates(g, s)) < 2:
        due = [x for x, st in s["people"].items() if st["status"] == "broke" and st["stack"] == 0
               and _now() >= st.get("reentry_until", 0)]
        if due:
            for x in due:
                s["people"][x]["reentry"] = None
            _bust(s, due)
    if _alive_count(s) <= 1:
        _finish(g, s)
        return True
    return False


def _hand_end(g, s, showdown, npots, choreo=0.0):
    now = _now()
    s["street"] = "between"
    s["due"] = None
    s["hand_end_at"] = now
    _set_turn(s, None)
    s["act"] += 1
    zero = [x for x in s["dealt"] if s["people"][x]["stack"] == 0 and not s["people"][x]["quit"]]
    for x in zero:
        st = s["people"][x]
        if _tourney(s):
            st["out"] = s["hand_no"]
            if _late_open(s) and st["rebuys"] < s["rebuy_max"]:
                st.update(status="broke", reentry=s["hand_no"], reentry_until=now + NEXT_AFTER + OFFER_SECS)
            else:
                st["status"] = "broke"  # passe en busted juste après, avec les autres de la main
        else:
            st["status"] = "broke" if st["rebuys"] < s["rebuy_max"] else "busted"
            _log(s, "broke", seat=_seat_of(s, x))  # « Léa n'a plus de jetons. », sans pousser à recharger
    if _tourney(s):
        _bust(s, [x for x in zero if s["people"][x]["reentry"] is None])
    elif s["waitlist"]:  # partie libre : la place d'un joueur sans recharge va à la liste d'attente
        _free_busted(g, s)
    for x in s["dealt"]:
        if s["people"][x]["stand_after"]:
            s["people"][x]["stand_after"] = False
            _stand_up(g, s, x, "lead" if s["people"][x].pop("stand_by_lead", False) else "self")
    # la main suivante attend la fin de ce que l'écran joue, puis la lecture (SPEC-v3 § 5.3, formule unique)
    T = TEMPO
    choreo += T["bust"] if zero else 0.0
    read = T["read_help"] if s["help"] == "all" else T["read"]
    floor = max(max(5.0, 1.5 + 0.3 * len(s["shown"]) + 0.8 * npots) + (2.0 if showdown else 1.5),
                T["floor_showdown"] if showdown else T["floor"])
    pause = min(T["pause_max"], max(floor, T["lag"] + choreo + read))
    s["next_at"] = now + pause
    if s["results"] is not None:
        s["results"]["tempo"] = {"ms": round(choreo * 1000), "read": round(read * 1000), "pause": round(pause * 1000)}
    if s["last_round"] is not None and not s["last_round"] \
            or _tourney(s) and _alive_count(s) <= 1 and g["phase"] == "play":
        # fin de partie : le classement attend que la river soit retournée et la phrase lue (tick appelle _finish)
        s["finish_at"] = s["next_at"] = now + T["lag"] + choreo + read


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
    if not tc and gid in s["acted"]:  # déjà parlé, rien à suivre : la parole ne revient que sur une relance
        allowed.discard("check")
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
    # montrée au dernier moment : les autres téléphones (lus chaque seconde) la voient avant la donne suivante
    hold = _now() + TEMPO["lag"] + TEMPO["read"]
    s["show_until"] = hold  # « Donne suivante » de l'animateur attend aussi (jamais effacée avant d'être vue)
    for k in ("next_at", "finish_at"):
        if s[k]:
            s[k] = max(s[k], hold)


def _empty_seat(s, seat, gid):
    if isinstance(seat, bool) or not isinstance(seat, int) or not 0 <= seat < s["size"]:
        raise PokerError("Choisis une place")
    if s["seats"][seat]["gid"]:
        raise PokerError("Cette place est prise")
    o = s["offer"]
    if o and o["seat"] == seat and o["gid"] != gid:
        raise PokerError("Cette place est proposée à la liste d'attente")


def _sit_refusal(g, s, gid):
    """Pourquoi cette personne ne peut pas s'asseoir maintenant (None : elle peut). Lu par sit, la vue (can_sit,
    can_wait), la liste d'attente et ses offres : jamais proposer une place qu'on refusera."""
    st = s["people"].get(gid)
    if g["phase"] == "end":
        return "La partie est finie"
    if st and (st["status"] == "busted" or st["quit"] or st.get("held")):
        return "Tu n'as plus de jetons dans cette partie"
    if g["phase"] == "play" and (s["format"] in KO or s["format"] == "tournoi" and not _late_open(s)):
        return "Les inscriptions sont fermées"
    if g["phase"] == "play" and s["format"] == "tournoi" and not st and s["busted"]:
        # une place annoncée (« Léa sort 4e ») ne change plus : après la 1re élimination, plus de nouvel inscrit
        return "Les inscriptions sont fermées : quelqu'un est déjà éliminé"
    return None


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
    if why := _sit_refusal(g, s, gid):
        raise PokerError(why)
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
        if st["status"] == "broke" and st["stack"] == 0:
            st["reentry"] = None  # il renonce à revenir : rangé dans la main où il a sauté
        elif not st.get("held"):  # abandon avec des jetons : juste avant la main en cours, ou juste après la dernière
            st["out"] = s["hand_no"] - 0.5 if s["street"] not in ("between", "idle") else s["hand_no"] + 0.5
            st["quit_seq"] = s["seq"]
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
    _drop_quit(s, st)
    _log(s, "stand", seat=i, by=by)
    _free_seat(g, s, gid)
    if g["phase"] == "lobby":
        s["people"].pop(gid, None)  # assis puis levé en salle d'attente : il n'a jamais joué
    elif _tourney(s) and g["phase"] == "play" and _alive_count(s) <= 1 and not s["finish_at"]:
        _finish(g, s)  # le dernier adversaire abandonne entre deux mains : le tournoi est fini (sinon tick, à l'heure)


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
    st = s["people"][gid]
    if st["status"] == "busted" or st["quit"] or st.get("held"):
        raise PokerError("Tu n'as plus de jetons dans cette partie")
    _empty_seat(s, seat, gid)
    if st["status"] == "broke":
        st["moved"] = True  # à sec, il le reste ; rechargé, il attendra sa GB comme un arrivant (partie libre)
    elif g["phase"] == "play" and s["bb_seat"] is not None:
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
        if why := _sit_refusal(g, s, gid):
            raise PokerError(why)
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
        and st["status"] == "broke" and not st.get("held")


def _apply_rebuy(s, gid):
    st = s["people"][gid]
    st["given"] += s["start_stack"] - st["stack"]
    st["stack"] = s["start_stack"]
    st["rebuys"] += 1
    moved = st.pop("moved", False)
    if st["status"] == "broke" and not _tourney(s) and moved:
        st.update(status="new", choice="wait", free=False, broke_hands=0)
    elif st["status"] == "broke" and not _tourney(s) and st["broke_hands"] == 0 and not st["missed_bb"]:
        st.update(status="in")  # rechargé avant la donne suivante, à sa place : il n'a rien manqué, il continue
    elif st["status"] == "broke":
        st.update(status="new", reentry=None, out=None, free=_tourney(s) or not st["missed_bb"],
                  choice=s["entry"], broke_hands=0)
    _log(s, "rebuy", seat=_seat_of(s, gid), stack=st["stack"], rebuys=st["rebuys"])
    if _tourney(s):
        _release(s)  # sa re-entrée décidée : les éliminés qui attendaient sa réponse ont leur place


@serialized
def rebuy(g, gid, target=""):
    s = _s(g)
    st = s["people"].get(gid)
    if not st or _seat_of(s, gid) is None:
        raise PokerError("Assieds-toi d'abord")
    if target == "off":
        st["rebuy_pending"] = False
        return
    if s["format"] in KO or not _can_rebuy_now(s, st):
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
    if s["finish_at"]:
        raise PokerError("La partie se termine")
    if not _next_ready(s):
        raise PokerError("Encore un instant : les cartes se retournent.")
    _new_hand(g, rng)


def _next_ready(s):
    """« Donne suivante » acceptée maintenant ? Tout couché : elle coupe le plancher ; abattage : elle attend les
    cartes, la lecture et le plancher de 9 s, c'est-à-dire la donne automatique elle-même."""
    res = (s["results"] or {}) if s["street"] == "between" else {}
    tempo = res.get("tempo")
    wait = tempo and (TEMPO["lag"] + tempo["ms"] / 1000 if res.get("uncontested") else tempo["pause"] / 1000)
    return not (wait and _now() < (s["hand_end_at"] or 0) + wait
                or s["street"] == "between" and _now() < (s.get("show_until") or 0))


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
    if not old or not new or old == new or old.startswith("bot:") or new.startswith("bot:"):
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
    for st in s["people"].values():  # abandon pendant la dernière main : ses jetons sortent, comme entre deux mains
        _drop_quit(s, st)
    if _tourney(s):  # re-entrées encore ouvertes : refusées, tout le monde a sa place
        for st in s["people"].values():
            if st["status"] == "broke" and st["stack"] == 0:
                st.update(reentry=None, held=True, out=st["out"] if st.get("out") is not None else s["hand_no"])
        _release(s, everyone=True)
    rows = _ranking(g, s)
    # Points de la soirée : n et les places se comptent parmi les humains (les bots ne prennent ni ne donnent de points).
    people = [(x, place) for x, place, _ in rows if not x.startswith("bot:")]
    n = len(people)
    s["scores"] = {x: n - sum(q < place for _, q in people) - 1 for x, place in people
                   if _tourney(s) or s["people"][x]["hands"] >= 10}
    s["ranking"] = [{"gid": x, "place": place, "net": net} for x, place, net in rows]
    s["street"], s["due"], s["next_at"], s["finish_at"] = "idle", None, None, None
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
    if settings.get("think") == 0 and "bank" not in settings:
        settings = {**settings, "bank": 0}
    if "preset" in settings:
        settings = _expand_preset(g, s, settings)
    unknown = set(settings) - LOBBY_KEYS
    if unknown:
        raise PokerError("Réglage inconnu")
    if any(isinstance(v, (dict, list)) for v in settings.values()):
        raise PokerError("Réglage non valable")
    if g["phase"] == "end":
        raise PokerError("La partie est finie")
    if g["phase"] == "play":
        if set(settings) - BETWEEN_KEYS or (_tourney(s) and settings.keys() & {"blinds", "entry"}):
            raise PokerError("Ce réglage se change dans la salle d'attente")
        if s["format"] in KO and "size" in settings and settings["size"] != s["size"]:
            raise PokerError("Les inscriptions sont fermées, les places sont fixées")
        new = _validate(g, s, settings)  # validé tout de suite sur l'état présent, même pendant une main
        if s["street"] != "idle":  # main en cours (ou sa fin à l'écran) : compte à la main suivante (SPEC-v3 § 4.4)
            _queue(g, s, new, settings)
            return
        before = dict(s)
        _apply(g, s, new, settings)
        _announce(s, settings, before, later=False)
        return
    new = _validate(g, s, settings)
    if "help" in settings and "open_showdown" not in settings:  # salle d'attente : les débutants voient tout
        new["open_showdown"] = new["help"] == "all"
    if "start_stack" not in settings and ("format" in settings or "blinds" in settings) and new["format"] == "libre":
        new["start_stack"] = 100 * new["bb"]
    _apply(g, s, new, settings)


def _expand_preset(g, s, settings):
    """{"preset": clé} -> toutes les valeurs du préréglage, `size` compris (jamais une taille d'avant qui fuit)."""
    if g["phase"] != "lobby":
        raise PokerError("Ce réglage se change dans la salle d'attente")
    name = settings["preset"]
    if not isinstance(name, str) or name not in PRESETS:
        raise PokerError("Table inconnue")
    seated = len([x for x in s["seats"] if x["gid"]])
    room = _room_size(PRESETS[name]["format"], s["room_size"])
    return {**PRESETS[name], "size": max(room, seated), **{k: v for k, v in settings.items() if k != "preset"}}


def _validate(g, s, settings):
    """Même contrôle partout (salle d'attente, pleine main, donne suivante) -> nouvel état, sans rien écrire."""
    new = dict(s)
    if "format" in settings:
        if settings["format"] not in FORMATS:
            raise PokerError("Format inconnu")
        d = _defaults(settings["format"])
        for k in ("sb", "bb", "start_stack", "rebuy_max", "think", "bank", "random_seats", "speed", "level"):
            new[k] = d[k]
        new["format"] = settings["format"]
        new["size"] = _room_size(new["format"], new["size"])
        new["entry"] = d["entry"]
    # Le tapis en grosses blindes dépend de la nouvelle valeur, quel que soit l’ordre des clés JSON.
    if "blinds" in settings:
        if settings["blinds"] not in BLINDS or _tourney(new):
            raise PokerError("Blindes inconnues")
        new["sb"], new["bb"] = BLINDS[settings["blinds"]]
    for k, v in settings.items():
        if k in ("format", "blinds"):
            continue
        if k == "variant":
            if v not in VARIANTS:
                raise PokerError("Variante inconnue")
            new["variant"] = v
            if "structure" not in settings:
                new["structure"] = "pl" if v == "plo" else "nl"
        elif k == "structure":
            if v not in ("nl", "pl", "fl"):
                raise PokerError("Structure inconnue")
            new[k] = v
        elif k == "discard_at":
            if v not in ("preflop", "flop"):
                raise PokerError("Choix inconnu")
            new[k] = v
        elif k == "size":
            if type(v) is not int or v not in SIZES:
                raise PokerError("Taille de table : 2 à 9 places")
            new[k] = v
        elif k == "start_stack":
            ok = {"libre": {50 * new["bb"], 100 * new["bb"], 200 * new["bb"]}, "tournoi": {1000, 1500, 2000},
                  "eclair": {500}, "sprint": {500}}[new["format"]]
            if type(v) is not int or v not in ok:
                raise PokerError("Tapis de départ non valable")
            new[k] = v
        elif k == "speed":
            if v not in SPEED:
                raise PokerError("Vitesse inconnue")
            new[k] = v
        elif k == "rebuy_max":
            ok = {"libre": (0, 1, 3, 5), "tournoi": (0, 1), "eclair": (0,), "sprint": (0,)}[new["format"]]
            if type(v) is not int or v not in ok:
                raise PokerError("Nombre de recharges non valable")
            new[k] = v
        elif k == "entry":
            if v not in ("post", "wait"):
                raise PokerError("Choix inconnu")
            new[k] = v
        elif k == "think":
            ok = (0, 20, 30, 45, 60) if new["format"] == "libre" else (15, 20, 30, 45, 60) if new["format"] == "sprint" \
                else (20, 30, 45, 60)
            if type(v) is not int or v not in ok:
                raise PokerError("Temps de parole non valable")
            new[k] = v
        elif k == "bank":
            if type(v) is not int or v not in ((0, 15, 30, 60, 120) if new["format"] == "sprint" else (0, 30, 60, 120)):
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
    # Les réglages cachés ne doivent pas contaminer le format suivant.
    think = settings.get("think", s["next_settings"].get("think", new["think"]))
    if settings.get("bank") and not think:
        raise PokerError("Choisis un temps de jeu avant d’ajouter une réserve")
    if _tourney(new) and settings.get("entry", "post") != "post":
        raise PokerError("Le choix d’entrée est réservé aux parties libres")
    if new["format"] == "sprint" and settings.get("speed", "fast") != "fast":
        raise PokerError("Sprint à 3 : les blindes montent toutes les 2 minutes")
    if new["format"] == "libre" and settings.get("speed", "normal") != "normal":
        raise PokerError("Les blindes sont fixes en partie libre")
    if new["variant"] != "pine":
        if settings.get("discard_at", "flop") != "flop":
            raise PokerError("La défausse est réservée au Pineapple")
        new["discard_at"] = "flop"
    if new["structure"] == "fl" and new["variant"] == "plo":
        raise PokerError("Limite fixe : Hold'em et Pineapple seulement")
    seated = len([x for x in s["seats"] if x["gid"]])
    if new["format"] == "sprint" and max(new["size"], seated) > 3:
        raise PokerError("3 joueurs au plus à cette table")
    if new["format"] == "sprint" and new["size"] != 3:
        raise PokerError("Sprint à 3 : la table a exactement 3 places")
    if new["format"] == "eclair" and new["size"] > 6:
        raise PokerError("Éclair : 6 places au plus")
    if new["size"] < seated:
        raise PokerError("Moins de places que de joueurs assis")
    return new


def _apply(g, s, new, settings):
    if new["size"] != s["size"]:
        _resize(s, new["size"])
        if new["size"] != s["size"]:  # la place vide de la GB d'avant porte encore la PB morte : donne d'après
            s["next_settings"]["size"] = new["size"]
            _log(s, "notice", text=f"La table passera à {new['size']} places à la main d'après.")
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


def _current(s, k):
    return f"{s['sb']}/{s['bb']}" if k == "blinds" else s[k]


def _queue(g, s, new, settings):
    """Pleine main : la valeur (déjà validée) attend la donne suivante ; égale à l'actuelle, elle retire l'attente."""
    if "help" in settings:
        _apply(g, s, _validate(g, s, {"help": settings["help"]}), {"help": settings["help"]})
    pending = s["next_settings"]
    changed = {}
    for k, v in settings.items():
        if k == "help":
            continue
        if v == _current(s, k):
            if pending.pop(k, None) is not None:
                changed[k] = v
        elif pending.get(k) != v:
            pending[k] = changed[k] = v
    _announce(s, changed, s, later=True)


def _announce(s, settings, before, later):
    """Annonces du journal (SPEC-v3 § 4.4), au moment où la valeur est acceptée ; help a la sienne (_apply)."""
    nxt, frm = (" à la prochaine main", " à partir de la prochaine main") if later else ("", "")
    for k, v in settings.items():
        if k != "help" and not later and _current(s, k) == _current(before, k):
            continue
        text = {
            "blinds": f"Blindes {v}{frm}.",
            "size": f"La table passe à {v} places{nxt}.",
            "think": f"Temps pour jouer : {f'{v} s' if v else 'libre'}{frm}.",
            "bank": (f"Nouvelle réserve de temps : {v} s pour chacun{',' if later else ''}{nxt}." if v
                     else f"Plus de réserve de temps{nxt}."),
            "open_showdown": "À l’abattage, toutes les mains encore en jeu seront montrées." if v
            else "À l’abattage, une main battue pourra rester cachée.",
            "confirm_allin": "Le tapis demandera un 2e toucher." if v else "Le tapis partira d'un seul toucher.",
            "entry": "Qui arrive en cours attendra la grosse blinde." if v == "wait"
            else "Qui arrive en cours jouera tout de suite.",
        }.get(k)
        if text:
            _log(s, "notice", text=text)


def _apply_pending(g, s):
    """Début de la donne suivante : chaque réglage en attente est revalidé puis appliqué ; impossible, il tombe."""
    pending, s["next_settings"] = s["next_settings"], {}
    # La réserve dépend du chrono, même quand les deux ont changé dans la même main.
    if "bank" in pending:
        pending["bank"] = pending.pop("bank")
    for k, v in pending.items():
        try:
            _apply(g, s, _validate(g, s, {k: v}), {k: v})
        except PokerError:
            if k == "size":
                n = len([x for x in s["seats"] if x["gid"]])
                _log(s, "notice", text=f"La table garde {s['size']} places : {n} joueurs sont assis.")


def _resize(s, size):
    old = s["seats"]
    if size > len(old):
        s["seats"] = old + [{"gid": None} for _ in range(size - len(old))]
        s["size"] = size
        return
    keep = [i for i, x in enumerate(old) if x["gid"]]
    drop = len(old) - size
    # d'abord les places vides sans D, PB ni GB ; une place vide de D ou de PB qui disparaît glisse sur la place
    # gardée d'avant : la GB repart de là et avance comme d'habitude (TDA 34 : ni deux GB de suite, ni une GB
    # sautée). La place vide de la GB d'avant, elle, doit porter la PB morte de la donne suivante : la table garde
    # sa taille une donne de plus (_apply remet la réduction en attente), jamais deux blindes sur une place.
    pos = (s["button"], s["sb_seat"], s["bb_seat"])
    empty = [i for i in range(len(old) - 1, -1, -1) if not old[i]["gid"]]
    removable = sorted(empty, key=lambda i: pos.index(i) + 1 if i in pos else 0)[:drop]
    if s["bb_seat"] in removable:
        return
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
    s["room_size"] = size
    size = _room_size(s["format"], size)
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


def _lobby(g, s):
    # Même décision pour l’écran et le lancement. Un spectateur ou un joueur
    # levé ne complète pas une table. Après la première donne, le duel est normal.
    count = sum(1 for x in s["seats"] if x["gid"] and not _away(g, x["gid"]))
    why = None
    minimum = min_players(s["format"])
    if s["format"] == "sprint" and count != minimum:
        reason = "il faut 3 joueurs assis" if any(not x["gid"] for x in s["seats"]) else "les 3 joueurs doivent être présents"
        why = f"{count}/3 présents · {reason}"
    elif count < minimum:
        why = "Il faut au moins 2 joueurs assis"
    return {"can_start": why is None, "why": why}


@serialized
def start(g, rng=None):
    s = _s(g)
    if g["phase"] != "lobby":  # un 2e « start » (double toucher, ou en pleine main) détruirait les mises en jeu
        raise PokerError("La partie a déjà commencé")
    seated = [x["gid"] for x in s["seats"] if x["gid"] and _player(g, x["gid"])]
    if why := _lobby(g, s)["why"]:
        raise PokerError(why)
    if s["random_seats"] and s["hand_no"] == 0:
        (rng or RNG).shuffle(s["seats"])
    g["phase"] = "play"
    for gid in seated:
        s["people"][gid]["status"] = "in"
    s["level_at"] = _now() + LEVEL_SECS if s["format"] == "sprint" else None
    _new_hand(g, rng)


@serialized
def reset(g):
    """« Rejouer » : nouvelle partie, mêmes places, tapis remis au départ ; le journal continue (seq)."""
    s = _s(g)
    if g["phase"] == "play":  # jamais en pleine partie : « Terminer » d'abord (classement, jetons rendus)
        raise PokerError("Termine d'abord la partie en cours")
    seq, log = s["seq"], s["log"]
    keep = {k: s[k] for k in (LOBBY_KEYS - {"blinds"}) | {"sb", "bb", "room_size"}}
    seats = [x["gid"] if x["gid"] and _player(g, x["gid"]) else None for x in s["seats"]]
    init(g)
    s = g["poker"]
    s.update(keep)
    s["level"] = 0
    if _tourney(s):
        s["sb"], s["bb"] = LADDER[0]
    s["seats"] = [{"gid": x} for x in seats]
    if s["format"] == "sprint" and s["size"] < 3:  # revanche d’une ancienne table à deux places
        _resize(s, 3)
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
        elif s["finish_at"] and now >= s["finish_at"]:
            _finish(g, s)
        elif s["street"] == "between" and s["next_at"] and now >= s["next_at"] and not s["finish_at"]:
            if not _new_hand(g):
                _tourney_settle(g, s)
        elif s["street"] == "idle" and _tourney_settle(g, s):
            changed = True
        elif s["street"] == "idle" and s["last_round"] is not None and len(_candidates(g, s)) < 2:
            _finish(g, s)  # dernier tour annoncé, plus personne à servir : la partie se termine (SPEC § 6.11)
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
    if st.get("held"):
        return "busted"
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
    if not cont:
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
    if s["structure"] == "fl":  # limite fixe : aucun montant ni calcul de pot dans le conseil (SPEC-v3 R9)
        if o:
            nxt = o["n"] / (52 - len(hole) - len(s["board"]))
            return {"short": f"{o['n']} cartes t'aident", "full": f"{o['n']} cartes t'aident : {_chance(nxt)} "
                    "à la prochaine carte."}
        made = s["made"].get(gid) or {}
        return {"short": "Rien pour l'instant", "full": "Ta main : rien pour l'instant."} \
            if tc and made.get("cat") == H.HIGH else None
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


def _table(s, now):
    lvl = None
    if _tourney(s):
        served = max(2, len(s["dealt"]) or 2)
        left = max(0, math.ceil(SPEED.get(s["speed"], 1.5) * served) - s["hands_in_level"])
        lvl = {"n": s["level"] + 1, "sb": s["sb"], "bb": s["bb"], "ante": 0, "hands_left": left}
        if s["format"] == "sprint":  # niveau au temps : secondes avant la montée (à la main qui suit l'échéance)
            lvl["hands_left"] = None
            lvl["secs_left"] = max(0, round(s["level_at"] - now)) if s["level_at"] is not None else LEVEL_SECS
    return {"variant": s["variant"], "variant_label": _variant_label(s), "structure": s["structure"],
            "format": s["format"], "size": s["size"], "unit": s["unit"], "start_stack": s["start_stack"],
            "blinds": {"sb": s["sb"], "bb": s["bb"], "ante": 0}, "level": lvl,
            "speed": s["speed"] if _tourney(s) else None, "late_levels": s["late_levels"] if s["format"] == "tournoi" else None,
            "help": s["help"], "help_next": s["help_next"], "think": s["think"], "bank": s["bank"],
            "open_showdown": s["open_showdown"], "confirm_allin": s["confirm_allin"], "burn": s["burn"],
            "random_seats": s["random_seats"], "rebuy_max": s["rebuy_max"], "rebuy_below": s["start_stack"] // 2,
            "entry": s["entry"], "discard_at": s["discard_at"] if s["variant"] == "pine" else None,
            "last_round": s["last_round"] is not None, "room_size": s["room_size"], "next": dict(s["next_settings"]),
            "limit": {"small": s["bb"], "big": 2 * s["bb"], "cap": FL_CAP} if s["structure"] == "fl" else None}


def _variant_label(s) -> str:
    if s["variant"] == "pine":
        return "Crazy Pineapple" if s["discard_at"] == "flop" else "Pineapple"
    return VARIANTS[s["variant"]][0]


def mode_label(g) -> str:
    s = g["poker"]
    return f"{_variant_label(s)} · {FORMATS[s['format']]}"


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
            seats.append({"seat": i, "empty": True, "joins": _joins(g, s, i),
                          "offered": bool(s["offer"] and s["offer"]["seat"] == i and s["offer"]["gid"] != gid)})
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
        turn = {"seat": _seat_of(s, s["to_act"]), "secs": max(0.0, round(now - s["turn_at"], 1)), "limit": s["think"],
                "bank_left": st["bank_left"] if s["think"] else 0,
                "clock": {"secs_left": max(0.0, round(s["clock"]["until"] - now, 1))} if s["clock"] else None}
    # pots ramassés à la fin du dernier tour ; les mises du tour en cours restent devant les joueurs
    collected = [{"id": i, "amount": p["amount"], "seats": [_seat_of(s, q) for q in p["eligible"]]}
                 for i, p in enumerate(s["pots"])] if in_hand else []
    out = {
        "table": _table(s, g["paused"]["at"] if g.get("paused") else now),
        "registration_open": _sit_refusal(g, s, None) is None,
        "lobby": _lobby(g, s) if g["phase"] == "lobby" else None,
        "hand_no": s["hand_no"], "street": s["street"], "token": _token(s),
        "button": s["button"], "sb_seat": s["sb_seat"], "bb_seat": s["bb_seat"], "dead_sb": s["dead_sb"],
        "dead_button": s["dead_button"], "board": [card(c) for c in s["board"]], "pots": collected,
        "pot_total": _pot_total(s) if in_hand else 0, "current_bet": s["current_bet"] if in_hand else 0,
        "to_act": _seat_of(s, s["to_act"]) if s["to_act"] else None, "turn": turn, "seats": seats,
        "spectators": sum(1 for p in g["players"] if _seat_of(s, p["id"]) is None),
        "waitlist": [{"pid": (_player(g, x) or {}).get("pid", ""), "name": _name(g, s, x)} for x in s["waitlist"]],
        "notice": s["notice"],
        "next_in": max(0.0, round(s["next_at"] - now, 1)) if s["street"] == "between" and s["next_at"] else None,
        # le bouton « Donne suivante » : seulement quand le serveur l'accepterait, et jamais après un abattage (la
        # main part toute seule quand les cartes ont défilé : « Prochaine main dans N s »)
        "next_ok": s["street"] == "between" and bool((s["results"] or {}).get("uncontested")) and _next_ready(s),
        "due_in": max(0.0, round(s["due"]["at"] - now, 1)) if s["due"] else None,
        "log": [{**{k: v for k, v in e.items() if k != "t"}, "age": round(now - e["t"], 1)} for e in s["log"]],
        "seq": s["seq"], "results": s["results"] if s["street"] == "between" or g["phase"] == "end" else None,
        "bets": {"n": s["fl_count"], "max": FL_CAP} if s["structure"] == "fl" and s["street"] in (
            "preflop", "flop", "turn", "river") and not s["runout"] else None,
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
    open_ = _sit_refusal(g, s, gid) is None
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
        if not tc and gid in s["acted"]:  # « Parole » ne servirait jamais : la parole ne revient que sur une relance
            kinds = ("checkfold", "callany")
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
        "can_rebuy": s["format"] not in KO and _can_rebuy_now(s, st) and not st["rebuy_pending"],
        "rebuy_pending": st["rebuy_pending"], "rebuys_left": max(0, s["rebuy_max"] - st["rebuys"]),
        "stand_after": st["stand_after"],
        "net": st["stack"] + s["hand_commit"].get(gid, 0) - st["given"],
        "return_choice": "ask" if st["missed_bb"] and not st["asked"] and not _tourney(s)
        and not _away(g, gid) and (st["sat_out"] or st["status"] == "new") else None,
        "attachable": [{"pid": s["pids"].get(x, ""), "name": s["names"].get(x, "")} for x, y in s["people"].items()
                       if (not _player(g, x)) and y["status"] != "busted" and s["pids"].get(x) and not x.startswith("bot:")] if is_lead else None,
    })
    out["me"] = me
    return out

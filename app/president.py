"""Président : paquet privé de 54 cartes, plis, classement et échanges.

Les identifiants des cartes sont stables dans une donne. Seule view() sort vers
le navigateur ; ni l'animateur ni un spectateur ne reçoit les mains adverses.
"""
import random
import re
import time
import secrets
from functools import wraps

RANKS = ("3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A", "2")
SUITS = {"C": ("♣", "trèfle"), "D": ("♦", "carreau"), "H": ("♥", "cœur"), "S": ("♠", "pique")}
FACES = {"J": "Valet", "Q": "Dame", "K": "Roi", "A": "As"}
from .game_lock import LOCK  # verrou commun à toutes les parties (voir game_lock.py)


class PresidentError(Exception):
    pass


def serialized(fn):
    @wraps(fn)
    def call(*args, **kwargs):
        with LOCK:
            return fn(*args, **kwargs)
    return call


def deck():
    return [rank + suit for rank in RANKS for suit in SUITS] + ["JK1", "JK2"]


def rank(card):
    return 0 if card.startswith("JK") else RANKS.index(card[:-1])


def card_view(card):
    if card.startswith("JK"):
        return {"id": card, "rank": "Joker", "value": 0, "suit": "", "red": card == "JK2", "joker": True,
                "label": "Joker " + ("rouge" if card == "JK2" else "noir")}
    face, suit = card[:-1], card[-1]
    return {"id": card, "rank": face, "value": rank(card), "suit": SUITS[suit][0], "red": suit in "DH", "joker": False,
            "label": FACES.get(face, face) + " de " + SUITS[suit][1]}


def role(pos, total):
    if pos == 0:
        return "Président"
    if pos == total - 1:
        return "Dernier"
    if total >= 4 and pos == 1:
        return "Vice-président"
    if total >= 4 and pos == total - 2:
        return "Vice-dernier"
    return "Neutre"


def _state(g):
    if g["type"] != "president" or not g.get("president", {}).get("hands"):
        raise PresidentError("Distribue d'abord les cartes")
    return g["president"]


def _name(g, gid):
    return next((p["name"] for p in g["players"] if p["id"] == gid), g.get("president", {}).get("names", {}).get(gid, "Joueur parti"))


def _label(value, n=1):
    """Valeur en toutes lettres : « Valet », « paire de Dames », « As »."""
    word = FACES.get(RANKS[value], RANKS[value])
    return word + "s" if n > 1 and word in ("Valet", "Dame", "Roi") else word


def _de(word):
    return ("d'" if word[:1] in "AEIOUYÉÈÊÀÂÎaeiouyéèêàâî" else "de ") + word


COMBOS = {1: "un", 2: "une paire", 3: "un brelan", 4: "un carré"}


def _combo(value, n):
    if n == 1:
        return ("une " if RANKS[value] == "Q" else "un ") + _label(value)
    return f"{COMBOS[n]} {_de(_label(value, n))}"


def _active(s):
    return [i for i in s["seats"] if s["hands"].get(i) and i not in s["departed"]]


def _next(s, after):
    seats, active = s["seats"], _active(s)
    if not active:
        return None
    pos = seats.index(after) if after in seats else -1
    return next(seats[(pos + n) % len(seats)] for n in range(1, len(seats) + 1) if seats[(pos + n) % len(seats)] in active)


def _next_in_trick(s, after):
    """Joueur suivant pour ce pli : ceux qui ont passé en sont sortis jusqu'au prochain pli."""
    seats, live = s["seats"], [i for i in _active(s) if i not in s["passed"]]
    pos = seats.index(after) if after in seats else -1
    return next((seats[(pos + n) % len(seats)] for n in range(1, len(seats) + 1) if seats[(pos + n) % len(seats)] in live), None)


def _everyone_else_passed(s, author):
    return all(i == author or i in s["passed"] for i in _active(s))


def _touch(s, g=None):
    """Nouvelle version de la table. Avec g : les « Passer » choisis d'avance partent d'abord (une seule fois, sous le
    verrou des jeux, même si le téléphone dort) ; l'heure du tour sert au compteur de réflexion de la table."""
    paused = (g or {}).get("paused")
    if g is not None and not paused:  # en pause, rien ne part tout seul : « Reprendre » le rappelle (wake)
        _fire_ahead(g, s)
    # Le compteur repart aussi quand le même joueur rouvre un pli (il l'a fermé avec un 2 ou une famille). En pause, il
    # part de l'heure de la pause : la reprise le décale (games.resume_game), il repart alors de zéro.
    if s.get("turn_of") != [s.get("turn"), s.get("trick")]:
        s["turn_of"], s["turn_at"] = [s.get("turn"), s.get("trick")], paused["at"] if paused else time.time()
    s["revision"] += 1


@serialized
def wake(g):
    """Reprise d'une pause : le « Passer en avance » de celui dont c'est le tour part maintenant (relecture du 30.12)."""
    s = g.get("president") or {}
    if g["type"] == "president" and g["phase"] == "play" and s.get("turn") in s.get("ahead", []):
        _touch(s, g)


def _fire_ahead(g, s):
    """Passer en avance (demande du 29.12, « comme au poker ») : à son tour, le joueur passe tout seul (« Pas de … »
    sous un « … ou rien », il reste alors dans le pli). Valable pour le pli en cours seulement : un pli ramassé (il
    faudrait ouvrir, on ne passe pas pour ouvrir) l'efface. Sous un « … ou rien », « Pas de … » est dit pour lui et la
    case reste cochée : « Je passerai ce pli » vaut jusqu'au vrai passe."""
    ahead = s.setdefault("ahead", [])
    for _ in range(len(s.get("seats", [])) + 1):
        gid = s.get("turn")
        if g["phase"] != "play" or not s.get("pile"):
            ahead.clear()
            return
        if gid not in ahead:
            return
        if s["pile"].get("locked"):  # « Pas de … » dit pour lui ; il reste coché : au prochain passage, vrai passe
            _lack(g, s, gid, f"{_name(g, gid)} dit « Pas {_de(_label(s['pile']['rank']))} » (choisi d'avance)")
        else:
            ahead.remove(gid)
            _pass(g, s, gid, f"{_name(g, gid)} passe (choisi d'avance)", f"{_name(g, gid)} passe (choisi d'avance) et attend le prochain pli.")


@serialized
def pass_ahead(g, gid, on):
    """Coche ou décoche « Passer » d'avance, hors de son tour, pour le pli en cours (privé : seul le joueur le voit)."""
    s = _state(g)
    ahead = s.setdefault("ahead", [])
    # Réglage privé : la version de la table (le jeton des coups et du saut) ne change pas, sinon le « Passer en avance »
    # d'un joueur faisait refuser le coup d'un autre et le saut de l'animateur (relecture du 30.12).
    if not on:
        if gid in ahead:
            ahead.remove(gid)
        return
    if g["phase"] != "play" or gid not in _active(s) or gid in s["passed"]:
        raise PresidentError("Tu ne joues pas ce pli")
    if not s["pile"]:
        raise PresidentError("Le pli est vide : on ne passe pas pour l'ouvrir")
    if s["turn"] == gid:
        raise PresidentError("C'est ton tour : passe directement")
    if gid not in ahead:
        ahead.append(gid)


def _token(s):
    return f"{s['deal']}:{s['revision']}"


def _clear(g, reason="passed", cards=()):
    """Ramasse le pli. Le coup qui l'a fermé (2, famille, Président) est gardé pour que la table le montre."""
    s = g["president"]
    leader = s["pile"]["by"]
    s["closed"] = {"key": f"{s['deal']}:{s['trick']}", "reason": reason, "by": leader, "cards": list(cards)}
    s["discard"].extend(s["pile"]["cards"])
    s["pile"], s["passed"], s["trail"], s["acts"], s["ahead"] = None, [], [], {}, []
    s["turn"] = leader if leader in _active(s) else _next(s, leader)
    s["trick"] += 1
    s["notice"] = f"Pli remporté par {_name(g, leader)}. {_name(g, s['turn'])} ouvre le suivant."


def _finish_if_needed(g):
    s = g["president"]
    active = _active(s)
    if len(active) > 1:
        return False
    # Classement : ceux qui ont fini normalement, le dernier en jeu, ceux qui ont fini sur un 2 (le plus récent
    # tout en bas : il pousse l'ancien Dernier d'un rang vers le haut), puis les abandons.
    bottom = s.get("dunce", []) + list(reversed(s["departed"]))
    s["finished"] += [i for i in active + bottom if i not in s["finished"]]
    for pos, gid in enumerate(s["finished"]):
        # Un abandon ne rapporte pas de points.
        pts = 0 if gid in s["departed"] else len(s["seats"]) - pos - 1
        s["scores"][gid] = s["scores"].get(gid, 0) + pts
    s["turn"] = None
    g["phase"] = "end"
    s["notice"] = "Manche terminée. Les places déterminent les échanges de la prochaine donne."
    return True


@serialized
def start(g, rng=None):
    if g["type"] != "president":
        raise PresidentError("Ce n'est pas une partie de Président")
    if g["phase"] not in ("lobby", "end"):
        raise PresidentError("Termine cette manche avant de redistribuer")
    players = g["players"]
    if not 3 <= len(players) <= 6:
        raise PresidentError("Il faut de 3 à 6 joueurs, chacun sur son téléphone")
    if any(p.get("manual") for p in players):
        raise PresidentError("Chaque joueur a besoin de son téléphone pour garder ses cartes secrètes")
    seats = [p["id"] for p in players]
    previous = g.get("president", {})
    order = previous.get("finished", [])
    exchange = len(order) == len(seats) and set(order) == set(seats) and not previous.get("departed")
    cards = deck()
    (rng or secrets.SystemRandom()).shuffle(cards)  # vrai hasard du système ; un random.Random(seed) reste possible pour les tests
    hands = {gid: sorted(cards[n::len(seats)], key=lambda c: (rank(c), c)) for n, gid in enumerate(seats)}
    s = {"hands": hands, "seats": seats, "names": {**previous.get("names", {}), **{p["id"]: p["name"] for p in players}},
         "pids": {p["id"]: p["pid"] for p in players}, "turn": None, "pile": None, "passed": [],
         "finished": [], "dunce": [], "departed": [], "discard": [], "scores": dict(previous.get("scores", {})),
         "roles": {gid: role(pos, len(order)) for pos, gid in enumerate(order)} if exchange else {},
         "exchange": {}, "offered": {}, "deal": secrets.token_hex(8), "revision": 0, "trick": 1, "trail": [], "acts": {}, "ahead": [],
         "notice": "Le 3 de trèfle donne la première main. Les jokers seuls valent des 3."}
    g["president"] = s
    g["round"] += 1
    g["results"] = None
    for p in players:
        p["waiting"] = False
    if exchange:
        pairs = [(order[0], order[-1], 2)]
        if len(order) >= 4:
            pairs.append((order[1], order[-2], 1))
        for high, low, count in pairs:
            s["exchange"][high] = {"to": low, "count": count, "best": False}
            s["exchange"][low] = {"to": high, "count": count, "best": True}
            # Variante de la soirée : un joker vaut aussi un 3 lors des échanges.
            s["offered"][low] = sorted(hands[low], key=lambda c: (rank(c), c), reverse=True)[:count]
        s["starter"] = order[-1]
        s["notice"] = "Les mieux classés choisissent leurs cartes à donner ; les meilleures cartes des derniers sont réservées automatiquement."
        g["phase"] = "exchange"
    else:
        s["turn"] = next(gid for gid, hand in hands.items() if "3C" in hand)
        s["turn_of"], s["turn_at"] = [s["turn"], s["trick"]], time.time()  # compteur de réflexion dès le premier tour
        g["phase"] = "play"


def combination(cards):
    if not 1 <= len(cards) <= 4 or len(set(cards)) != len(cards):
        raise PresidentError("Choisis de 1 à 4 cartes différentes")
    real = {rank(c) for c in cards if not c.startswith("JK")}
    if len(real) > 1:
        raise PresidentError("Les cartes doivent avoir la même valeur ; un joker peut les compléter")
    return next(iter(real)) if real else 0


def _turn(g, gid, token):
    s = _state(g)
    if g["phase"] != "play" or gid != s["turn"] or gid not in _active(s):
        raise PresidentError("Ce n'est pas ton tour")
    if token != _token(s):
        raise PresidentError("La table a changé. Vérifie les cartes avant de rejouer")
    return s


FAMILY = 4  # les quatre cartes d'une valeur (jokers joués comme elle compris)
TRAIL = 5  # derniers coups du pli en cours montrés à la table (un nouveau pli repart de zéro)
TWO = RANKS.index("2")  # un 2 (seul, double, triple, carré) ferme le pli : son auteur rouvre


@serialized
def play(g, gid, cards, token):
    """Poser une combinaison. Même valeur et même nombre de cartes que le pli : autorisé, puis « … ou rien »
    pour les suivants. Le coup qui complète la famille (4 cartes de la valeur) ramasse le pli, et son auteur
    rouvre ; en double (paire sur paire), ce coup-là peut être joué par n'importe qui, même hors tour.
    Un 2 ferme aussi le pli."""
    s = _state(g)
    if g["phase"] != "play" or gid not in _active(s):
        raise PresidentError("Ce n'est pas ton tour")
    if gid in s["passed"]:
        raise PresidentError("Tu as passé : tu rejoueras au prochain pli")
    if token != _token(s):
        raise PresidentError("La table a changé. Vérifie les cartes avant de rejouer")
    hand = s["hands"][gid]
    if any(c not in hand for c in cards):
        raise PresidentError("Tu ne possèdes pas ces cartes")
    value = combination(cards)
    pile = s["pile"]
    same = bool(pile) and len(cards) == len(pile["cards"]) and value == pile["rank"]
    family = pile.get("family", len(pile["cards"])) + len(cards) if same else len(cards)
    completes = family >= FAMILY  # famille complétée, ou carré posé d'un coup (décision du 28.12 : personne ne joue dessus)
    out = gid != s["turn"]
    if out and not (completes and len(cards) == 2):
        raise PresidentError("Ce n'est pas ton tour (hors tour, on complète seulement une famille en double)")
    if out and pile["by"] == gid:
        raise PresidentError("On ne joue jamais sur son propre coup : attends ton tour")
    if pile and not same:
        if pile.get("locked"):
            raise PresidentError(f"{_label(pile['rank'])} ou rien : pose la même valeur, ou dis « Pas {_de(_label(pile['rank']))} »")
        if len(cards) != len(pile["cards"]) or value <= pile["rank"]:
            raise PresidentError("Pose le même nombre de cartes, d'une valeur égale ou supérieure, ou passe")
    if pile:
        s["discard"].extend(pile["cards"])
    for c in cards:
        hand.remove(c)
    s["pile"] = {"cards": list(cards), "rank": value, "by": gid, "family": family, "locked": same}
    s["trail"] = (s.get("trail", []) + [{"cards": list(cards), "rank": value, "by": gid}])[-TRAIL:]
    s.setdefault("acts", {})[gid] = {"kind": "play", "cards": list(cards)}
    if gid in s.get("ahead", []):  # il a posé (paire hors tour) : son « Passer » d'avance tombe
        s["ahead"].remove(gid)
    label = _label(value)
    lock = f" {label} ou rien." if same else ""
    s["notice"] = f"{_name(g, gid)} pose {_combo(value, len(cards))}." + lock
    if not hand and value == TWO:  # interdit de finir sur un 2 : Dernier
        s["dunce"] = s.get("dunce", []) + [gid]
        s["notice"] = f"{_name(g, gid)} finit sur un 2 : interdit, il sera Dernier !"
    elif not hand:
        s["finished"].append(gid)
        s["notice"] = f"{_name(g, gid)} pose {_combo(value, len(cards))} et termine à la place {len(s['finished'])}." + lock
    if not _finish_if_needed(g):
        # On ne joue pas sur le Président : les dernières cartes du premier à terminer ferment le pli, le suivant
        # ouvre. Sur ceux qui terminent ensuite, on peut encore jouer pareil ou au-dessus.
        president_out = not hand and s["finished"] == [gid]
        if completes or value == TWO or president_out or _everyone_else_passed(s, gid):
            notice = s["notice"]
            reason = ("family" if same else "square") if completes else "two" if value == TWO else "president" if president_out else "passed"
            _clear(g, reason, cards if reason != "passed" else ())
            opener = _name(g, s["turn"])
            if president_out:
                s["notice"] = f"{notice} On ne joue pas sur le Président : {opener} ouvre le pli suivant."
            elif gid in s.get("dunce", []):
                s["notice"] = f"{notice} {opener} ouvre le pli suivant."
            elif completes or value == TWO:
                done = (f"complète la famille {_de(_label(value, 2))}{' hors tour' if out else ''}" if same else f"ferme le pli avec {_combo(value, 4)}") if completes else f"ferme le pli avec {_combo(value, len(cards))}"
                place = f" et termine à la place {len(s['finished'])}" if not hand else ""
                s["notice"] = f"{_name(g, gid)} {done}{place} ! {opener} ouvre le pli suivant."
            else:  # tous les autres avaient passé : on garde ce qui vient d'être posé
                s["notice"] = f"{notice} {s['notice']}"
        else:
            s["turn"] = _next_in_trick(s, gid)
            # Nouvelle occasion (la paire qui complète la famille, hors tour) : le « Passer » choisi d'avance tombe,
            # sinon il passerait tout seul sans l'avoir vue (relecture du 30.12).
            s["ahead"] = [i for i in s.get("ahead", []) if not _hint_out(s, i)]
    _touch(s, g)


@serialized
def pass_turn(g, gid, token):
    s = _turn(g, gid, token)
    if not s["pile"]:
        raise PresidentError("Tu ouvres le pli : choisis au moins une carte")
    if s["pile"].get("locked"):
        _lack(g, s, gid, f"{_name(g, gid)} dit « Pas {_de(_label(s['pile']['rank']))} »")
    else:
        _pass(g, s, gid, f"{_name(g, gid)} passe", f"{_name(g, gid)} passe et attend le prochain pli.")
    _touch(s, g)


def _move_on(g, s, gid, said):
    """Tour suivant après un passe, un « Pas de … », un saut ou un départ. Le tour ne revient jamais à l'auteur du
    pli (il jouerait contre lui-même) : personne ne l'a battu, il le ramasse ; s'il a fini, le suivant ouvre."""
    nxt = _next_in_trick(s, gid)
    if nxt in (None, gid, s["pile"]["by"]):
        _clear(g)
        s["notice"] = f"{said}. {s['notice']}"
        return False
    s["turn"] = nxt
    return True


def _pass(g, s, gid, said, waiting):
    s["passed"].append(gid)
    s.setdefault("acts", {})[gid] = {"kind": "pass", "cards": []}
    if _move_on(g, s, gid, said):
        s["notice"] = waiting


@serialized
def skip_turn(g, token):
    """L'animateur saute le tour d'un joueur trop long : passe pour lui (« Pas de … » si « … ou rien ») ; s'il
    devait ouvrir, le suivant ouvre à sa place. Le jeton évite de sauter deux joueurs sur un double appui."""
    s = _state(g)
    gid = s["turn"]
    if g["phase"] != "play" or not gid:
        raise PresidentError("Aucun tour à sauter")
    if token != _token(s):
        raise PresidentError("La table a changé : ce tour est déjà passé")
    _skip(g, s, gid, f"L'animateur saute le tour {_de(_name(g, gid))}")
    _touch(s, g)


def _skip(g, s, gid, who, waiting=""):
    pile = s["pile"]
    if not pile:
        s["turn"] = _next(s, gid)
        s["notice"] = f"{who} : {_name(g, s['turn'])} ouvre le pli."
    elif pile.get("locked"):
        _lack(g, s, gid, who)
    else:
        _pass(g, s, gid, who, waiting or f"{who}, qui attend le prochain pli.")


@serialized
def settle(g, away):
    """Absents (« Je me lève ») : à leur tour, ils passent tout seuls (« Pas de … » sous un « … ou rien ») ; s'ils
    devaient ouvrir, le suivant ouvre ; à l'échange, leurs cartes à donner partent d'office (les plus faibles).
    Tout le monde absent : la table attend."""
    s = g.get("president") or {}
    if g["phase"] == "exchange":
        for gid, job in list(s.get("exchange", {}).items()):
            if gid in away and gid not in s["offered"] and not job["best"]:
                exchange_cards(g, gid, exchange_hint(s["hands"][gid], job["count"]), s["deal"])  # jamais un joker ni un 2
                if g["phase"] != "exchange":
                    break
        if g["phase"] == "exchange":
            return
    for _ in range(4 * len(s.get("seats", []))):
        turn = s.get("turn")
        if g["phase"] != "play" or turn not in away or all(i in away for i in _active(s)):
            return
        _skip(g, s, turn, f"{_name(g, turn)} est absent·e", f"{_name(g, turn)} est absent·e : le jeu passe pour ce pli.")
        _touch(s, g)


def _hint_out(s, gid):
    """Hors tour, en double seulement : la paire qui complète la famille (rien d'autre ne se joue hors tour)."""
    pile = s["pile"]
    if not pile or len(pile["cards"]) != 2 or pile.get("family", 2) + 2 < FAMILY or gid == pile["by"] \
            or gid in s["passed"] or gid not in _active(s):
        return None
    hand = s["hands"][gid]
    same = [c for c in hand if not c.startswith("JK") and rank(c) == pile["rank"]][:2]
    play = same + [c for c in hand if c.startswith("JK")][:2 - len(same)]
    rest = [c for c in hand if c not in play]
    if len(play) < 2 or (not same and pile["rank"]) or (rest and all(not c.startswith("JK") and rank(c) == TWO for c in rest)):
        return None
    return {"cards": play, "out": True}


def _hint(s, gid):
    """Coup conseillé, encadré chez le joueur dont c'est le tour : la famille complétée, sinon la plus petite valeur
    qui passe sans casser une paire ni laisser que des 2 (les 2 et les jokers en dernier) ; aucun coup possible : « Passer ».
    À l'ouverture : la plus petite valeur entière, ou les 2 d'abord quand il ne resterait sinon que des 2 (piège du débutant)."""
    hand, pile = s["hands"][gid], s["pile"]
    if gid in s["passed"]:
        return None
    if not pile:
        return _open_hint(hand)
    n, jokers, groups = len(pile["cards"]), [c for c in hand if c.startswith("JK")], {0: []}
    for c in hand:
        if not c.startswith("JK"):
            groups.setdefault(rank(c), []).append(c)
    options, last_two, joker = [], False, False
    for value, cards in groups.items():
        if value < pile["rank"] or (pile.get("locked") and value != pile["rank"]):
            continue
        need = n - len(cards[:n])
        play = cards[:n] + jokers[:need]
        if need > len(jokers):
            continue
        if value == TWO and len(play) == len(hand):  # finir sur un 2 : Dernier
            last_two = True
            continue
        completes = value == pile["rank"] and pile.get("family", n) + n >= FAMILY
        rest = [c for c in hand if c not in play]
        if not cards and not completes and rest:  # un joker seul gâché comme un 3
            joker = True
            continue
        if rest and all(not c.startswith("JK") and rank(c) == TWO for c in rest):  # ne resteraient que des 2 : Dernier
            last_two = True
            continue
        options.append((not completes, value == TWO, len(cards) > n, need, value, play))
    if options:
        return {"cards": min(options)[-1]}
    return {"pass": True, **({"last_two": True} if last_two else {}), **({"joker": True} if joker else {})}


def _open_hint(hand):
    """Ouverture (retour du débutant, 29.12) : on peut poser ce qu'on veut, mais ouvrir avec sa dernière valeur ordinaire
    laisse une main de 2, et on ne finit pas sur un 2. Les 2 d'abord dans ce cas : ils ferment le pli, on rouvre."""
    groups = {}
    for c in hand:
        if not c.startswith("JK"):
            groups.setdefault(rank(c), []).append(c)
    twos, others = groups.pop(TWO, []), sorted(groups.items())
    if twos and not others and not any(c.startswith("JK") for c in hand):  # plus que des 2 : on finira sur un 2, quoi qu'on joue
        return {"cards": twos, "open": True, "stuck": True}
    if twos and len(others) <= 1:
        return {"cards": twos, "open": True, "twos": True}
    if others:
        return {"cards": others[0][1], "open": True}
    return {"cards": [c for c in hand if c.startswith("JK")], "open": True} if hand else None


def _did(act):
    """Ce que le joueur a fait dans le pli en cours (montré sous sa place) : posé telles cartes, passé, « Pas de … »."""
    if not act:
        return None
    return {"kind": act["kind"], "cards": [card_view(c) for c in act["cards"]],
            **({"label": _label(act["rank"])} if act["kind"] == "lack" else {})}


def exchange_hint(hand, count):
    """Échange au choix (Président, Vice-président) : les plus petites cartes, jamais un joker ni un 2 tant qu'il reste
    autre chose (retour du débutant, 29.12 : un joker donné sans mise en garde)."""
    pick = sorted((c for c in hand if not c.startswith("JK") and rank(c) != TWO), key=rank)[:count]
    rest = [c for c in hand if c not in pick]
    return pick + sorted(rest, key=lambda c: (c.startswith("JK"), rank(c)))[:count - len(pick)]


def _lack(g, s, gid, said):
    """« … ou rien » ne vise que le joueur suivant. S'il n'a pas la valeur, il le dit (ce n'est pas un vrai passe,
    il reste dans le pli) et la contrainte tombe : le suivant pose ce qu'il veut, la même valeur ou au-dessus."""
    pile = s["pile"]
    pile["locked"] = False
    s.setdefault("acts", {})[gid] = {"kind": "lack", "cards": [], "rank": pile["rank"]}
    if _move_on(g, s, gid, said):
        s["notice"] = f"{said} : {_name(g, s['turn'])} pose {_combo(pile['rank'], len(pile['cards']))} ou plus fort."


@serialized
def exchange_cards(g, gid, cards, token):
    s = _state(g)
    if g["phase"] != "exchange" or gid not in s["exchange"] or gid in s["offered"]:
        raise PresidentError("Tu n'as pas de cartes à choisir pour cet échange")
    if token != s["deal"]:
        raise PresidentError("Cette distribution a changé. Recharge la partie")
    job = s["exchange"][gid]
    if len(cards) != job["count"] or len(set(cards)) != len(cards) or any(c not in s["hands"][gid] for c in cards):
        raise PresidentError(f"Choisis exactement {job['count']} carte(s) de ta main")
    s["offered"][gid] = list(cards)
    if len(s["offered"]) == len(s["exchange"]):
        # Gardé pour l'animation des échanges au premier pli : qui donne combien à qui (public), et quelles cartes
        # (chacun ne voit que les siennes).
        s["swap"] = {"moves": [[sender, s["exchange"][sender]["to"], len(sel)] for sender, sel in s["offered"].items()],
                     "cards": {sender: list(sel) for sender, sel in s["offered"].items()}}
        for sender, selected in s["offered"].items():
            for c in selected:
                s["hands"][sender].remove(c)
        for sender, selected in s["offered"].items():
            s["hands"][s["exchange"][sender]["to"]].extend(selected)
        for hand in s["hands"].values():
            hand.sort(key=lambda c: (rank(c), c))
        s["turn"] = s["starter"]
        s["exchange"], s["offered"] = {}, {}
        s["notice"] = f"Échanges terminés. {_name(g, s['turn'])} ouvre le premier pli."
        g["phase"] = "play"
    _touch(s, g)


@serialized
def leave(g, gid):
    s = g.get("president", {})
    if gid not in s.get("seats", []) or g["phase"] not in ("play", "exchange"):
        return
    if g["phase"] == "exchange":
        # Aucun échange partiel : une nouvelle distribution est nécessaire.
        g["president"] = {"scores": s["scores"], "notice": f"{_name(g, gid)} est parti pendant les échanges. Redistribuez les cartes."}
        g["phase"] = "lobby"
        g["round"] -= 1
        return
    s["discard"].extend(s["hands"].pop(gid, []))
    if gid not in s["finished"] and gid not in s.get("dunce", []):
        s["departed"].append(gid)
    said = f"{_name(g, gid)} quitte la manche" + (" ; ses cartes sont écartées" if gid in s["departed"] else "")
    s["notice"] = said + "."
    if not _finish_if_needed(g):
        if s["pile"] and s["turn"] == gid:
            s["pile"]["locked"] = False  # « … ou rien » ne visait que lui
            if _move_on(g, s, gid, said):
                s["notice"] = f"{said}. À {_name(g, s['turn'])} de jouer."
        elif s["pile"] and _everyone_else_passed(s, s["pile"]["by"]):
            _clear(g)
            s["notice"] = f"{said}. {s['notice']}"
        elif s["turn"] == gid:
            s["turn"] = _next(s, gid)
            s["notice"] = f"{said}. {_name(g, s['turn'])} ouvre le pli."
        elif s["turn"]:
            s["notice"] = f"{said}. À {_name(g, s['turn'])} de jouer."
    _touch(s, g)


def _swap_view(g, s, gid, pid):
    """Échanges de la donne, montrés (et animés) pendant le premier pli seulement."""
    swap = s.get("swap")
    if not swap or g["phase"] != "play" or s.get("trick") != 1:
        return None
    cards = swap["cards"]
    return {"key": s["deal"], "moves": [{"from": pid(a), "to": pid(b), "count": n} for a, b, n in swap["moves"]],
            "gave": [card_view(c) for c in cards.get(gid, [])],
            "got": [card_view(c) for a, b, _ in swap["moves"] if b == gid for c in cards.get(a, [])],
            "from": next((_name(g, a) for a, b, _ in swap["moves"] if b == gid), "")}


# L'annonce de la table racontée à celui qui lit (retour du 30.12) : « Tu poses un 3 », « Pli remporté par toi ».
MINE = [(r"Pli remporté par {n}\b", "Pli remporté par toi"), (r"L'animateur saute le tour (?:de |d'){n}\b", "L'animateur saute ton tour"),
        (r"À {n} de jouer", "À toi de jouer"), (r" : {n} pose ", " : à toi, pose "), (r"(^|\. ){n} finit sur un 2 : interdit, il sera", r"\1Tu finis sur un 2 : interdit, tu seras"),
        (r"(^|[.!] |, ){n} (pose|passe|ferme|complète|ouvre)\b", r"\1Tu \2s"), (r"(^|[.!] ){n} n'a pas\b", r"\1Tu n'as pas"),
        (r"(^|\. ){n} quitte la manche ; ses cartes", r"\1Tu quittes la manche ; tes cartes"), (r"(^|\. ){n} quitte\b", r"\1Tu quittes"),
        (r"(^|\. ){n} est absent·e : le jeu passe pour ce pli", r"\1Tu es absent·e : le jeu passe pour toi"), (r"(^|\. ){n} est absent·e\b", r"\1Tu es absent·e"),
        (r"(^|[.!] ){n} dit « Pas", r"\1Tu dis « Pas"), (r" : {n} ouvre\b", " : tu ouvres"),
        (r"saute ton tour, qui attend", "saute ton tour : tu attends")]


def _reader(g, s, gid):
    """Prénom du lecteur pour _mine, ou "" quand un autre joueur porte ce prénom, ou un prénom qui le contient (deux
    « Léa », « Jean » et « Jean Paul ») : l'annonce reste alors à la 3e personne, jamais « Tu » pour le mauvais."""
    if gid not in s.get("seats", []):
        return ""
    name = _name(g, gid)
    word = re.compile(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])")
    return "" if any(word.search(_name(g, i)) for i in s["seats"] if i != gid) else name


def _mine(text, name):
    if not text or not name:
        return text
    n = r"(?<![\w-])" + re.escape(name) + r"(?![\w-])"
    for pat, rep in MINE:
        text = re.sub(pat.replace("{n}", n), rep, text)
    return re.sub(r"\bTu (pose|passe|ferme|complète)s([^.!]*?) et (termine|attend)\b", r"Tu \1s\2 et \3s", text)


@serialized
def view(g, gid):
    s = g.get("president", {})
    live = {p["id"]: p for p in g["players"]}
    pid = lambda i: (live.get(i) or {}).get("pid") or s.get("pids", {}).get(i)
    order = s.get("finished", [])
    seats = []
    for i in s.get("seats", []):
        place = order.index(i) + 1 if i in order else None
        seats.append({"pid": pid(i), "name": _name(g, i), "count": len(s.get("hands", {}).get(i, [])),
                      "dunce": i in s.get("dunce", []), "away": bool((live.get(i) or {}).get("away")),
                      "me": i == gid, "turn": s.get("turn") == i, "passed": i in s.get("passed", []),
                      "place": place, "departed": i in s.get("departed", []), "role": s.get("roles", {}).get(i),
                      "points": s.get("scores", {}).get(i, 0), "did": _did(s.get("acts", {}).get(i))})
    pile = s.get("pile")
    out = {"seats": seats, "hand": [card_view(c) for c in s.get("hands", {}).get(gid, [])] if gid in live else [],
           "turn": pid(s.get("turn")), "my_turn": g["phase"] == "play" and s.get("turn") == gid,
           "pile": {"cards": [card_view(c) for c in pile["cards"]], "rank": RANKS[pile["rank"]], "value": pile["rank"],
                    "name": _name(g, pile["by"]), "family": pile.get("family", len(pile["cards"])),
                    "label": _label(pile["rank"]), "combo": _combo(pile["rank"], len(pile["cards"])),
                    "locked": bool(pile.get("locked"))} if pile else None,
           "token": _token(s) if s.get("deal") else "", "trick": s.get("trick", 0),
           "trail": [{"name": _name(g, t["by"]), "pid": pid(t["by"]), "cards": [card_view(c) for c in t["cards"]],
                      "rank": RANKS[t["rank"]]} for t in s.get("trail", [])],
           "swap": _swap_view(g, s, gid, pid),
           "closed": {"key": c["key"], "reason": c["reason"], "pid": pid(c["by"]), "name": _name(g, c["by"]),
                      "cards": [card_view(x) for x in c["cards"]]} if (c := s.get("closed")) else None,
           "notice": _mine(s.get("notice", ""), _reader(g, s, gid)), "exchange": None, "ahead": gid in s.get("ahead", []),
           "turn_secs": int(((g.get("paused") or {}).get("at") or time.time()) - s["turn_at"]) if g["phase"] == "play" and s.get("turn") and s.get("turn_at") else 0,
           "hint": (_hint(s, gid) if s.get("turn") == gid else _hint_out(s, gid)) if g["phase"] == "play" and gid in live else None,
           "ranking": [{"pid": pid(i), "name": _name(g, i), "me": i == gid, "place": pos + 1,
                        "role": role(pos, len(order)), "points": s.get("scores", {}).get(i, 0), "dunce": i in s.get("dunce", []),
                        "gain": 0 if i in s.get("departed", []) else len(s.get("seats", [])) - pos - 1,
                        "departed": i in s.get("departed", [])} for pos, i in enumerate(order)] if g["phase"] == "end" else []}
    if g["phase"] == "exchange":
        job = s["exchange"].get(gid)
        out["exchange"] = {"count": job["count"] if job else 0, "to": _name(g, job["to"]) if job else "",
                           "automatic": bool(job and job["best"]), "sent": gid in s["offered"], "token": s["deal"],
                           "hint": exchange_hint(s["hands"].get(gid, []), job["count"]) if job and not job["best"] and gid not in s["offered"] else [],
                           "cards": [card_view(c) for c in s["offered"].get(gid, [])] if gid in live else [],
                           "pending": ["toi" if i == gid else _name(g, i) for i in s["exchange"] if i not in s["offered"]]}
    return out

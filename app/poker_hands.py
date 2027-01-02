"""Poker : évaluateur de mains (pur, sans état, sans verrou ; SPEC poker § 5).

Carte = "AS", "10H", "2C" (rang = c[:-1], symbole = c[-1] ∈ C D H S). Clé = tuple (puissance, catégorie, départages…) :
plus grand gagne, égal partage ; les symboles ne départagent jamais. Repris du prototype testé (proto_mains/mains.py).
"""
from itertools import combinations

RANKS = ("2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A")
SUITS = ("C", "D", "H", "S")
RANK = {r: i for i, r in enumerate(RANKS, 2)}
HIGH, PAIR, TWO_PAIR, TRIPS, STRAIGHT, FLUSH, FULL, QUADS, STRAIGHT_FLUSH = range(9)
NAMES = ("Carte haute", "Paire", "Double paire", "Brelan", "Quinte", "Couleur", "Full", "Carré", "Quinte flush")
SUIT_NAME = {"C": "trèfle", "D": "carreau", "H": "cœur", "S": "pique"}
SUIT_SIGN = {"C": "♣", "D": "♦", "H": "♥", "S": "♠"}


class Rules:
    """Ordre des catégories et quinte la plus basse (lot 2 : Short Deck, deck=36, wheel=9)."""
    def __init__(self, deck=52, wheel=5, order=tuple(range(9))):
        self.deck, self.wheel = deck, wheel
        self.power = {cat: i for i, cat in enumerate(order)}
        self.wheel_set = {14, 2, 3, 4, 5} if wheel == 5 else {14, 6, 7, 8, 9}


CLASSIC = Rules()


def deck(rules=CLASSIC):
    return [r + s for r in RANKS for s in SUITS]


def value(card):
    return RANK[card[:-1]]


def _straight_top(vals, rules):
    for top in range(14, rules.wheel, -1):
        if all(r in vals for r in range(top - 4, top + 1)):
            return top
    return rules.wheel if rules.wheel_set <= vals else 0


def eval5(cards, rules=CLASSIC):
    vals = sorted((value(c) for c in cards), reverse=True)
    counts = {}
    for v in vals:
        counts[v] = counts.get(v, 0) + 1
    groups = sorted(counts.items(), key=lambda kv: (kv[1], kv[0]), reverse=True)
    shape = [n for _, n in groups]
    tie = tuple(v for v, _ in groups)
    flush = len({c[-1] for c in cards}) == 1
    top = _straight_top(set(vals), rules) if len(counts) == 5 else 0
    if top and flush:
        cat, tie = STRAIGHT_FLUSH, (top,)
    elif shape[0] == 4:
        cat = QUADS
    elif shape == [3, 2]:
        cat = FULL
    elif flush:
        cat, tie = FLUSH, tuple(vals)
    elif top:
        cat, tie = STRAIGHT, (top,)
    elif shape[0] == 3:
        cat = TRIPS
    elif shape == [2, 2, 1]:
        cat = TWO_PAIR
    elif shape[0] == 2:
        cat = PAIR
    else:
        cat = HIGH
    return (rules.power[cat], cat) + tie


def best(cards, rules=CLASSIC):
    """Meilleure main de 5 parmi 5 à 7 cartes -> (clé, 5 cartes)."""
    return max(((eval5(c, rules), list(c)) for c in combinations(cards, 5)), key=lambda kc: kc[0])


def best_omaha(hole, board, rules=CLASSIC):
    """Omaha : exactement 2 cartes de la main + 3 du tableau."""
    return max(((eval5(h + b, rules), list(h + b)) for h in combinations(hole, 2) for b in combinations(board, 3)),
               key=lambda kc: kc[0])


def best_hold(hole, board, rules=CLASSIC):
    """Hold'em et Pineapple : avec 3 cartes en main (avant la défausse), la meilleure des 3 paires, chacune avec tout
    le tableau ; jamais la meilleure main de 6 cartes (SPEC-v3 E1)."""
    if len(hole) == 3 and len(board) >= 3:
        return max((best(list(p) + board, rules) for p in combinations(hole, 2)), key=lambda kc: kc[0])
    return best(hole + board, rules)


def shown(five, key=None):
    """Ordre d'affichage : groupes d'abord (K K K 7 7), roue 5-4-3-2-A."""
    vals = [value(c) for c in five]
    n = {v: vals.count(v) for v in vals}
    wheel = sorted(set(vals)) == [2, 3, 4, 5, 14]
    low = lambda v: 1 if wheel and v == 14 else v
    return sorted(five, key=lambda c: (n[value(c)], low(value(c))), reverse=True)


# ---------- libellés (rapport Débutants § 1.2) ----------
SING = {11: "Valet", 12: "Dame", 13: "Roi", 14: "As"}
PLUR = {11: "Valets", 12: "Dames", 13: "Rois", 14: "As"}


def _s(v):
    return SING.get(v, str(v))


def _p(v):
    return PLUR.get(v, str(v))


def _de(word):
    return ("d'" if word[0] in "AEIOU" else "de ") + word


def _au(v):
    return {14: "à l'As", 12: "à la Dame"}.get(v, "au " + _s(v))


def label(key, five=None):
    """« Paire d'As », « Double paire : Rois et 7 », « Full aux Rois par les 7 », « Couleur à cœur »…"""
    cat, t = key[1], key[2:]
    if cat == STRAIGHT_FLUSH:
        return "Quinte flush royale" if t[0] == 14 else f"Quinte flush {_au(t[0])}"
    if cat == QUADS:
        return "Carré " + _de(_p(t[0]))
    if cat == FULL:
        return f"Full aux {_p(t[0])} par les {_p(t[1])}"
    if cat == FLUSH:
        return f"Couleur à {SUIT_NAME[five[0][-1]]}" if five else "Couleur"
    if cat == STRAIGHT:
        return f"Quinte {_au(t[0])}"
    if cat == TRIPS:
        return "Brelan " + _de(_p(t[0]))
    if cat == TWO_PAIR:
        return f"Double paire : {_p(t[0])} et {_p(t[1])}"
    if cat == PAIR:
        return "Paire " + _de(_p(t[0]))
    return f"Hauteur {_s(t[0])}"


def label_preflop(hole):
    """Avant le flop : « Paire de Valets en main », « As et Roi ♠ » (même symbole), « 9 et 7 »."""
    vals = sorted((value(c) for c in hole), reverse=True)
    pairs = [v for v in vals if vals.count(v) >= 2]
    if pairs:
        return "Paire " + _de(_p(max(pairs))) + " en main"
    if len(hole) != 2:
        return f"Hauteur {_s(vals[0])}"
    text = f"{_s(vals[0])} et {_s(vals[1])}"
    return text + " " + SUIT_SIGN[hole[0][-1]] if hole[0][-1] == hole[1][-1] else text


def why(k_win, k_lose):
    """Pourquoi la main gagnante bat l'autre : catégorie, valeur, carte d'à côté, ou égalité."""
    if k_win == k_lose:
        return {"by": "tie", "win": NAMES[k_win[1]], "lose": NAMES[k_lose[1]]}
    if k_win[1] != k_lose[1]:
        return {"by": "category", "win": NAMES[k_win[1]], "lose": NAMES[k_lose[1]]}
    i = next(i for i in range(2, len(k_win)) if k_win[i] != k_lose[i])
    grouped = k_win[1] in (PAIR, TWO_PAIR, TRIPS, FULL, QUADS)
    rank_slots = {PAIR: 1, TRIPS: 1, QUADS: 1, TWO_PAIR: 2, FULL: 2, STRAIGHT: 1, STRAIGHT_FLUSH: 1}.get(k_win[1], 0)
    if i - 2 < rank_slots:
        name = _p if grouped else _s
        return {"by": "rank", "win": name(k_win[i]), "lose": name(k_lose[i])}
    return {"by": "kicker", "win": _s(k_win[i]), "lose": _s(k_lose[i])}


def made(hole, board, omaha=False, rules=CLASSIC):
    """Ma main du moment : {label, cat, five, board_only, preflop} ; None sans carte."""
    if not hole:
        return None
    if len(board) < 3:
        vals = [value(c) for c in hole]
        return {"label": label_preflop(hole), "cat": PAIR if len(vals) != len(set(vals)) else HIGH, "five": [],
                "board_only": False, "preflop": True}
    key, five = best_omaha(hole, board, rules) if omaha else best_hold(hole, board, rules)
    text = label(key, five)
    board_only = not omaha and not set(five) & set(hole)
    if board_only:
        text += " · à tous"
    elif not omaha and key[1] in (PAIR, TWO_PAIR, TRIPS, QUADS, FULL):
        # la partie qui définit la main est au tableau (paire du tableau, ma carte n'est qu'un kicker)
        core = [c for c in five if [value(x) for x in five].count(value(c)) >= 2]
        if core and not set(core) & set(hole):
            text += " · au tableau"
    elif omaha and len(board) >= 3:
        flat = best(board + hole, rules)[0]  # sans la règle 2 + 3 : un piège que le tableau tend
        if flat[1] in (STRAIGHT, FLUSH, STRAIGHT_FLUSH, QUADS) and flat > key:
            text += " · 2 + 3 !"
    return {"label": text, "cat": key[1], "five": shown(five, key), "board_only": board_only, "preflop": False}


def outs(hole, board, omaha=False, rules=CLASSIC):
    """Cartes qui m'aident (flop, turn) : quinte ou couleur, brelan pour une paire en main ; chacune comptée une fois et
    seulement si une de MES cartes fait partie de la main complétée. -> {"kind", "n"} ou None."""
    if len(board) not in (3, 4):
        return None
    pocket = not omaha and len(hole) == 2 and value(hole[0]) == value(hole[1])
    cur = (best_omaha(hole, board, rules) if omaha else best_hold(hole, board, rules))[0]
    seen = set(hole) | set(board)
    kinds, n = set(), 0
    for c in deck(rules):
        if c in seen:
            continue
        key, five = best_omaha(hole, board + [c], rules) if omaha else best_hold(hole, board + [c], rules)
        if key <= cur or not set(five) & set(hole):
            continue
        if key[1] in (STRAIGHT, FLUSH, STRAIGHT_FLUSH) and cur[1] < STRAIGHT:
            kinds.add("flush" if key[1] != STRAIGHT else "straight")
            n += 1
        elif pocket and cur[1] == PAIR and key[1] == TRIPS and value(c) == value(hole[0]):
            kinds.add("trips")
            n += 1
    if not n:
        return None
    return {"kind": "both" if {"flush", "straight"} <= kinds else sorted(kinds)[0], "n": n}

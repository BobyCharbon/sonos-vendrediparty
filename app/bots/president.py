"""Cerveau du Président (cerveau de référence du socle, voir CONTRAT.md).

Tout vient de la vue de son téléphone : view["president"]["hint"] (le conseil de la table, à son tour ou hors tour pour
compléter une famille) et exchange.hint à l'échange. normal : suit le conseil ; facile : s'en écarte environ une fois sur
trois (passe, ou ouvre avec une autre valeur) ; fort : garde ses 2 et ses jokers pour la fin.
"""
from . import think

ACTIONS = {"prplay", "prpass", "prexchange"}
LEVELS = ("facile", "normal", "fort")
# Animations de la table (president-fx.js) laissées à l'écran avant de jouer. shortcut: valeurs estimées, pas
# encore mesurées dans un vrai navigateur ; à mesurer puis corriger ici.
CLOSED_SECS = 2.5   # pli ramassé (2, famille, tous passés) : les cartes partent avant le pli suivant
SWAP_SECS = 3.0     # premier pli après l'échange : les cartes données / reçues défilent


def _is_keeper(card_id: str) -> bool:
    return card_id.startswith("JK") or card_id[:-1] == "2"


def _move(action, s, cards=None):
    out = {"action": action, "guess": s["token"]}
    if cards is not None:
        out["values"] = list(cards)
    return out


def decide(view: dict, ctx):
    s = view.get("president") or {}
    if view.get("phase") == "exchange":
        ex = s.get("exchange") or {}
        if not ex.get("count") or ex.get("automatic") or ex.get("sent") or not ex.get("hint"):
            return None
        return {"action": "prexchange", "values": list(ex["hint"]), "guess": ex["token"],
                "wait": think(ctx, "normal") - ctx.waited}
    hint = s.get("hint")
    if view.get("phase") != "play" or not hint:
        return None
    if not s.get("my_turn"):
        if not hint.get("out"):
            return None
        return {**_move("prplay", s, hint["cards"]), "wait": think(ctx, "normal") - ctx.waited}
    hand = [c["id"] for c in s.get("hand", [])]
    pile = s.get("pile")
    move = _move("prpass", s) if hint.get("pass") else _move("prplay", s, hint["cards"])
    if ctx.level == "facile" and ctx.rng.random() < 0.3:
        if pile and move["action"] == "prplay":
            move = _move("prpass", s)
        elif not pile:
            groups = {}
            for c in hand:
                if not c.startswith("JK"):
                    groups.setdefault(c[:-1], []).append(c)
            if groups:
                move = _move("prplay", s, groups[ctx.rng.choice(sorted(groups))])
    elif ctx.level == "fort" and pile and move["action"] == "prplay" and len(hand) > 4 \
            and any(map(_is_keeper, move["values"])) and not all(map(_is_keeper, hand)):
        move = _move("prpass", s)  # ses 2 et ses jokers attendent la fin de la manche
    last = move["action"] == "prplay" and len(move["values"]) == len(hand)
    delay = think(ctx, "evident" if move["action"] == "prpass" else "big" if last else "normal")
    if not pile and s.get("closed"):
        delay += CLOSED_SECS
    if not pile and s.get("swap") and s.get("trick") == 1:
        delay += SWAP_SECS
    return {**move, "wait": delay - max(ctx.waited, s.get("turn_secs", 0))}

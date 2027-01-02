"""Cerveau du poker (contrat : CONTRAT.md, app/bots/__init__.py).

Tout vient de la vue de son téléphone (view["poker"]) : ses cartes, le tableau, ce que l'écran lui propose (to_call,
can_check, can_raise, min_to / max_to, presets, discard.suggested), jamais les cartes des autres ni le paquet.
Les profils de jeu viennent des bancs du poker (tests/poker_bots.py, qui les importent d'ici) :
  facile = debutant (hésite entre suivre et parole, relance rarement), normal = serre ou appeleur (tiré une fois pour
  toutes par la graine du bot), fort = agressif (relance beaucoup, tapis).
Hors de sa main : il s'assoit (à la place choisie par l'animateur si elle est libre, sinon à la première libre), dit
« je paie ma GB » quand on le lui demande, recharge (gratuit) quand son tapis est vide. Jamais la pendule, « ⏭ »,
« Montrer », la liste d'attente ni les cases d'avance.
Rythme : il joue quand `turn.secs` (0 tant que la carte n'est pas retournée : la partition TEMPO n'est jamais
raccourcie) atteint son délai de réflexion, toujours sous le temps de réflexion de la table.
"""
import itertools

from .. import poker as engine
from .. import poker_hands as H
from . import think

ACTIONS = {"pksit", "pkfold", "pkcheck", "pkcall", "pkbet", "pkdiscard", "pkrebuy", "pkreturn"}
LEVELS = ("facile", "normal", "fort")
LATE_JOIN = True  # en pleine main, il s'assoit et entre à la donne suivante (comme un téléphone qui s'assoit)
MARGIN = 2.0      # jamais plus près que 2 s de la fin du temps de réflexion de la table (ni de la défausse)
# Donne à l'écran (poker-fx.js) : 2 blindes (300 + 120 ms chacune) puis les cartes (≤ 0,8 s d'écart + 260 + 220 ms),
# soit ~2,2 s, pendant lesquelles la parole est déjà donnée (turn.secs court) : le 1er à parler attend la donne.
# shortcut: lu dans le code de l'animation, pas mesuré dans un vrai navigateur.
DEAL_SECS = 2.2
FULL = "Plus de place pour un bot à cette table."
CLOSED = "Les inscriptions sont fermées : ajoute les bots avant de lancer la partie."


def refuse(view):
    """Vue spectateur : pas de bot qui resterait debout (table pleine, inscriptions fermées)."""
    p = view.get("poker") or {}
    seated = {x.get("pid") for x in p.get("seats", []) if not x.get("empty")}
    standing = sum(1 for q in view.get("players", []) if q.get("bot") and q.get("pid") not in seated)
    if sum(1 for x in p.get("seats", []) if x.get("empty") and not x.get("offered")) <= standing:
        return FULL
    t = p.get("table") or {}
    if view.get("phase") == "play" and (t.get("format") == "eclair" or t.get("format") == "tournoi" and (
            (t.get("level") or {}).get("n", 1) > (t.get("late_levels") or 0) or _someone_out(p, t))):
        return CLOSED
    return None


def _someone_out(p, t) -> bool:
    """Tournoi : quelqu'un est déjà éliminé ou a abandonné (le moteur ferme alors les inscriptions). La vue ne le dit
    pas : un assis est éliminé ou s'en va, ou les jetons sur la table diffèrent de ce qu'y ont apporté les assis
    (départ + recharges) : plus, un éliminé levé a laissé les siens ; moins, un abandon a emporté les siens.
    shortcut: déduit des jetons ; un abandon pile à son tapis de départ n'est pas vu (un champ `table.late_open` dans
    la vue serait exact). Peut dire « fermé » une donne trop tôt (éliminé annoncé avant le moteur) : sans gravité."""
    sat = [x for x in p.get("seats", []) if not x.get("empty")]
    chips = sum(x.get("stack", 0) for x in sat) + (p.get("pot_total") or 0)
    brought = t.get("start_stack", 0) * sum(1 + x.get("rebuys", 0) for x in sat)
    return any(x.get("leaving") or x.get("status") == "busted" for x in sat) or chips != brought


def pace(view):
    """Pineapple : tout le monde jette en même temps (20 s) ; chaque bot jette à SON heure, sans attendre les autres."""
    return {"gap": 0, "min_gap": 0, "batch": True} if (view.get("poker") or {}).get("street") == "discard" else {}

# Partis des profils des bancs (tests/poker_bots.py, qui gardent les leurs), retouchés pour une vraie table (campagne du
# testeur, 02.01) : « serre » se couchait sur une paire de Dames face à une mise minimum et ne misait pas un brelan,
# « appeleur » ne misait qu'avec un full, « agressif » était à tapis sur près d'un coup sur trois.
PROFILES = {
    "serre": dict(play=.55, raise_=.6, call=.42, shove=.04),
    "appeleur": dict(play=.1, raise_=.8, call=.18, shove=.01),
    "agressif": dict(play=.28, raise_=.42, call=.32, shove=.12),
    "debutant": dict(),
}


def profile(ctx) -> dict:
    """Profil du bot : suit son niveau ; « normal » tire serre / appeleur une fois pour toutes par sa graine."""
    if ctx.level == "facile":
        name = "debutant"
    elif ctx.level == "fort":
        name = "agressif"
    else:
        name = ("serre", "appeleur")[int(ctx.seed, 16) % 2]
    return {"name": name, **PROFILES[name]}


# ───────────────────────────── force d'une main ─────────────────────────────
def _pre2(a, b):
    va, vb = sorted((H.value(a), H.value(b)), reverse=True)
    if va == vb:
        return .5 + va / 30
    x = (va + vb) / 28 * .55 + (.06 if a[-1] == b[-1] else 0) + (.04 if va - vb == 1 else 0)
    return x + (.08 if va == 14 else 0)


def strength(hole, board, variant):
    """0 à 1, d'après mes cartes et le tableau seulement (jamais celles des autres)."""
    if not hole:
        return 0.0
    if len(board) < 3:
        if variant == "plo":
            pairs = [_pre2(a, b) for a, b in itertools.combinations(hole, 2)]
            return min(1.0, sorted(pairs)[-1] * .75 + sorted(pairs)[-2] * .25)
        return max(_pre2(a, b) for a, b in itertools.combinations(hole, 2))
    key, five = H.best_omaha(hole, board) if variant == "plo" else H.best_hold(hole, board)
    cat = key[1]
    base = {H.HIGH: .1, H.PAIR: .3, H.TWO_PAIR: .58, H.TRIPS: .7, H.STRAIGHT: .8, H.FLUSH: .85, H.FULL: .92,
            H.QUADS: .97, H.STRAIGHT_FLUSH: 1.0}[cat]
    if cat == H.PAIR:
        base += key[2] / 14 * .15
    if not set(five) & set(hole):
        base = .12  # la main est toute au tableau
    return base


# ───────────────────────────── décisions (profils des bancs) ─────────────────────────────
def choose(prof, me, board, variant, rng, stack):
    """(coup, montant) d'un profil, d'après la ligne `me` de la vue. Brut : `legal` le rend toujours jouable."""
    hole = [c["id"] for c in me["hole"]]
    st = strength(hole, board, variant) + rng.uniform(-.07, .07)
    tc = me["to_call"]
    pressure = tc / (stack + tc) if tc else 0.0
    can_raise, lo, hi, presets = me["can_raise"], me["min_to"], me["max_to"], me["presets"]
    name = prof["name"]

    def fold_or_check():
        return ("check", 0) if me["can_check"] else ("fold", 0)

    def raise_to():
        if rng.random() < prof.get("shove", .05) or not presets:
            return hi if rng.random() < .7 or lo is None else lo
        return rng.choice(presets)["to"]

    if name == "petit":
        if st > prof["push"] - (.1 if pressure < .05 else 0):
            if can_raise:
                return "bet", hi
            return ("call", 0) if tc else ("check", 0)
        return fold_or_check()
    if name == "debutant":
        r = rng.random()
        if r < .12 and can_raise:
            return "bet", lo if rng.random() < .8 else hi
        if r < .55 and tc:
            return ("call", 0) if pressure < .5 or st > .5 else ("fold", 0)
        if me["can_check"]:
            return "check", 0
        return ("call", 0) if r < .7 else ("fold", 0)
    if can_raise and (st > prof["raise_"] + pressure * .25 or name == "agressif" and rng.random() < .3):
        return "bet", raise_to()
    if not tc:
        return "check", 0
    if st > prof["call"] + pressure * .55 or (board == [] and st > prof["play"] and pressure < .12):
        return "call", 0
    return fold_or_check()


def legal(me, kind, amount):
    """Ramène un coup à ce que l'écran propose (le serveur ne refuse jamais un coup du bot)."""
    if kind == "bet" and (amount is None or not me["can_raise"]):
        kind, amount = ("call", 0) if me["to_call"] else ("check", 0)
    if kind == "call" and not me["to_call"]:
        kind = "check"
    if kind == "check" and me["to_call"]:
        kind = "fold"
    if kind == "bet" and not (me["min_to"] <= amount <= me["max_to"]):
        amount = me["min_to"]
    return kind, amount


def discard_choice(prof, me, board, rng):
    """Pineapple : la carte à jeter (celle conseillée par la table, ou celle qui garde la meilleure paire)."""
    hole = [c["id"] for c in me["hole"]]
    if prof["name"] == "debutant" or rng.random() < .3:
        return me["discard"]["suggested"]
    keep = max(itertools.combinations(hole, 2), key=lambda p: strength(list(p), board, "nlhe"))
    return next(c for c in hole if c not in keep)


# ───────────────────────────── contrat du socle ─────────────────────────────
def _free_seat(p, want):
    free = [x["seat"] for x in p["seats"] if x.get("empty") and not x.get("offered")]
    if not free:
        return None
    return want if want in free else free[0]


def decide(view: dict, ctx):
    p = view.get("poker") or {}
    me = p.get("me")
    if not me or view.get("phase") == "end":
        return None
    if me["seat"] is None:
        seat = _free_seat(p, ctx.seat) if me.get("can_sit") else None
        if seat is None:
            return None
        return {"action": "pksit", "amount": seat, "wait": think(ctx, "normal") - ctx.waited}
    mine = next((x for x in p["seats"] if x.get("me")), {})
    if me.get("return_choice") == "ask":
        return {"action": "pkreturn", "target": "post", "wait": think(ctx, "evident") - ctx.waited}
    if me.get("can_rebuy") and not me.get("rebuy_pending") and mine.get("stack") == 0:
        return {"action": "pkrebuy", "wait": think(ctx, "evident") - ctx.waited}
    prof = profile(ctx)
    board = [c["id"] for c in p.get("board", [])]
    disc = me.get("discard")
    if disc and not disc["done"] and disc.get("suggested"):
        c = discard_choice(prof, me, board, ctx.rng)
        shown = engine.DISCARD_SECS - disc["secs_left"]  # depuis l'arrivée de la défausse (le flop qui se retourne)
        reveal = engine.TEMPO["reveal_until"]["flop"] if len(board) >= 3 else 0.0
        wait = min(think(ctx, "normal") + reveal - shown, disc["secs_left"] - MARGIN)
        return {"action": "pkdiscard", "target": c, "guess": p["token"], "wait": wait}
    if not me.get("my_turn"):
        return None
    kind, amount = legal(me, *choose(prof, me, board, p["table"]["variant"], ctx.rng, mine.get("stack", 0)))
    allin = kind == "bet" and amount == me["max_to"] == mine.get("stack", 0) + (mine.get("bet") or 0) \
        or kind == "call" and (me.get("call") or {}).get("allin")
    delay = think(ctx, "big" if allin else "evident" if kind in ("fold", "check") else "normal")
    turn = p.get("turn") or {}
    secs = turn.get("secs", 0)
    if turn.get("limit"):  # temps de la table (sans la réserve) : toujours joué avant la fin
        delay = min(delay, turn["limit"] - MARGIN)
    move = {"action": "pk" + kind, "guess": p["token"]}
    if kind == "bet":
        move["amount"] = amount
    wait = delay - secs
    deal = next((e for e in reversed(p.get("log", [])) if e.get("k") == "deal"), None)
    if p.get("street") == "preflop" and deal:  # les cartes volent encore vers les places
        wait = max(wait, delay + DEAL_SECS - deal.get("age", DEAL_SECS))
    if turn.get("limit"):
        wait = min(wait, turn["limit"] - MARGIN - secs)
    return {**move, "wait": wait}

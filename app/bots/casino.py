"""Cerveau du Casino (roulette, en jetons seulement ; voir CONTRAT.md).

Tout vient de la vue de son téléphone (view["casino"]) : ses jetons, ses mises, qui est prêt. Chaque tour, une ou deux
mises sur des cases différentes (surtout les chances simples, parfois une douzaine, rarement un numéro), au plus 20 % de
son tapis (1 jeton au moins). Il ne se dit « prêt » qu'une fois tous les humains présents prêts (les joueurs sans
téléphone compris : l'animateur mise pour eux), puis après son délai : la bille ne part jamais sous les doigts d'un humain.
Tapis vide : il se recharge. Jamais de gorgées (le socle refuse déjà un bot dans une partie avec gorgées).
"""
import random

from . import think
from ..games import CASINO_TARGETS

ACTIONS = {"cbet", "crebuy", "cready"}
LEVELS = ("normal",)
SHARE = 0.2                     # au plus 20 % du tapis par tour
CHIPS = (1, 5, 10, 25, 50)      # les jetons de l'écran (games.js, renderCasinoHost)
# Chances de chaque sorte de mise (une par case : le moteur fusionne deux mises sur la même case).
KINDS = (("color", 35), ("parity", 22), ("half", 18), ("dozen", 20), ("n", 5))


def pace(view: dict) -> dict:
    # Mises et « prêt » : tout le monde joue en même temps, chaque bot à sa propre échéance (SPEC § 5.2).
    return {"gap": 0, "min_gap": 0, "batch": True} if view.get("phase") == "bet" else {}


def _amount(rnd: random.Random, cap: int) -> int:
    ok = [c for c in CHIPS if c <= cap]
    return rnd.choice(ok[-2:]) if ok else 1


def plan(seed: str, rnd_key, chips: int) -> list[tuple[str, int]]:
    """Mises du tour (case, montant), tirées une fois pour toutes pour ce tour et ce tapis."""
    rnd = random.Random(f"{seed}:{rnd_key}:{chips}:plan")
    budget = max(1, int(chips * SHARE))
    count = 2 if budget >= 2 and rnd.random() < 0.35 else 1
    kinds = [k for k, _ in KINDS]
    weights = [w for _, w in KINDS]
    out, used = [], set()
    left = budget
    for i in range(count):
        kind = rnd.choices(kinds, weights)[0]
        while kind in used:
            kind = rnd.choices(kinds, weights)[0]
        used.add(kind)
        cell = f"n:{rnd.randrange(37)}" if kind == "n" else f"{kind}:{rnd.choice(CASINO_TARGETS[kind])}"
        cap = left if i == count - 1 else left // 2
        if kind == "n":
            cap = min(cap, 5)  # un plein, c'est une petite mise
        amount = _amount(rnd, cap)
        out.append((cell, amount))
        left -= amount
    return out


def decide(view: dict, ctx):
    c = view.get("casino") or {}
    me = c.get("me")
    if view.get("phase") != "bet" or not me or c.get("drinks"):
        return None
    if me["chips"] < 1 and not me["staked"]:
        return {"action": "crebuy", "wait": think(ctx, "evident") - ctx.waited}
    placed = {f"{b['kind']}:{b['target']}" for b in me["bets"]}
    # Partie comprise : dans une salle, chaque Casino relancé garde la graine du bot (sinon mêmes mises à chaque fois).
    for cell, amount in plan(ctx.seed, f"{view.get('id')}:{view.get('round')}", me["chips"]):
        if cell not in placed and me["staked"] + amount <= me["chips"]:
            return {"action": "cbet", "target": cell, "amount": amount, "wait": think(ctx, "normal") - ctx.waited}
    if me["ready"] or not me["staked"]:
        return None
    ready = {t["pid"]: t["ready"] for t in c.get("table", [])}
    humans = [p for p in view.get("players", []) if not p.get("bot") and not p.get("away") and not p.get("waiting")]
    if not all(ready.get(p["pid"]) for p in humans):
        return None  # désarmé : son délai ne court qu'une fois le dernier humain prêt
    return {"action": "cready", "wait": think(ctx, "evident") - ctx.waited}

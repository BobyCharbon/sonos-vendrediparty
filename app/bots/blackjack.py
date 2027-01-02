"""Cerveau du Blackjack, en jetons seulement (voir CONTRAT.md, cerveau de référence : president.py).

Tout vient de la vue de son téléphone (view["bj"] : sa main, la carte visible du croupier, ses jetons) ; la carte cachée
du croupier reste « ?? » comme pour tout le monde. Un seul niveau : la stratégie de base.
- Mises : une mise fixe tirée une fois pour toute la partie (5, 10 ou 25), ou tout son tapis s'il en reste moins ;
  recharge quand il ne peut plus miser le minimum.
- Son tour : double sur 11 (sauf face à un As) et sur 10 (sauf face à 10 ou As) ; main souple sous 18 : carte ;
  sinon carte sous 17, et seulement sous 12 face à un 2 – 6 du croupier ; sinon reste.
Jamais de gorgées (refus, et rien à jouer si la table est en gorgées).
"""
import random

from . import think
from ..games import bj_value  # fonction pure du moteur : (total, souple)

ACTIONS = {"bet", "hit", "stand", "double", "rebuy"}
LEVELS = ("normal",)
BETS = (5, 10, 25)
# Une carte tirée se retourne en 0,42 s sur tous les écrans (g-card-flip, games.css) ; le socle attend déjà 1 s après
# tout changement (une lecture des téléphones). Le bot laisse en plus la carte finir de se retourner avant de jouer.
CARD_SECS = 0.45
# Juste après la donne, toutes les cartes arrivent en même temps : le temps de les regarder.
DEAL_SECS = 1.0


def advice(cards: list[str], dealer_up: int, can_double: bool) -> str:
    """Stratégie de base simple : "double", "hit" ou "stand"."""
    total, soft = bj_value(cards)
    if can_double and len(cards) == 2 and not soft and (total == 11 and dealer_up != 11 or total == 10 and dealer_up < 10):
        return "double"
    if soft and total < 18:
        return "hit"
    return "hit" if total < (12 if 2 <= dealer_up <= 6 else 17) else "stand"


def refuse(view: dict):
    if (view.get("bj") or {}).get("drinks"):
        return "Les bots ne jouent pas avec les gorgées : retire-les d'abord ou reste en jetons."
    return None


def pace(view: dict) -> dict:
    # Mises en même temps : chaque bot mise à sa propre échéance, sans attendre les autres (SPEC § 5.2).
    return {"gap": 0, "min_gap": 0, "batch": True} if view.get("phase") == "bet" else {}


def _stake(ctx) -> int:
    return random.Random(f"{ctx.seed}:stake").choice(BETS)  # même mise toute la partie


def decide(view: dict, ctx):
    t = view.get("bj") or {}
    me = view.get("me") or {}
    seat = next((s for s in t.get("seats", []) if s["pid"] == me.get("pid")), None)
    if t.get("drinks") or not seat or me.get("away") or me.get("waiting"):
        return None
    phase = view.get("phase")
    if phase == "bet":
        if seat["hand"]:
            return None  # déjà misé
        lo, chips = t["min_bet"], seat["chips"]
        if chips < lo:
            return {"action": "rebuy", "wait": think(ctx, "evident") - ctx.waited}
        amount = max(lo, min(_stake(ctx), chips, t["max_bet"]))
        return {"action": "bet", "amount": amount, "wait": think(ctx, "normal") - ctx.waited}
    if phase != "play" or not t.get("my_turn"):
        return None
    h = seat["hand"]
    move = advice(h["cards"], t["dealer_up"], seat["chips"] >= h["bet"])
    obvious = move == "stand" and h["total"] >= 19 or move == "hit" and h["total"] <= 11
    delay = think(ctx, "evident" if obvious else "normal")
    if _just_dealt(t.get("log") or []):
        delay += DEAL_SECS
    elif not (t.get("log") or [{}])[-1].get("text", "").startswith("reste"):
        delay += CARD_SECS  # une carte vient d'être tirée (la sienne ou celle du joueur d'avant)
    return {"action": move, "wait": delay - ctx.waited}


def _just_dealt(log: list) -> bool:
    """Rien n'a été joué depuis la donne (seules les annonces « Blackjack ! » des joueurs la suivent)."""
    for e in reversed(log):
        if e.get("pid") is None:
            return e["text"].startswith("distribue")
        if not e["text"].startswith("Blackjack"):
            return False
    return False

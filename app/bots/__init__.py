"""Bots des jeux (demande de l'admin du 01.01.2027 : « jouer contre des bots, comme un joueur sans téléphone »).

Un bot est un joueur ordinaire de g["players"] (id « bot: » + 12 hex, jamais `manual`) qui porte un dict `bot`. Il ne
joue qu'au tick de lecture (main.bots_tick, sous GAMES_LOCK), à partir de la vue qu'aurait son téléphone
(games.view(g, son id), copie profonde), jamais du dict de la partie. Contrat d'un cerveau : CONTRAT.md / ci-dessous.

Cerveau = module app/bots/<type>.py : ACTIONS (obligatoire), decide(view, ctx) (obligatoire), LEVELS, LATE_JOIN, PACE,
pace(view), refuse(view) (facultatifs). Un jeu n'accepte des bots que s'il est dans BOT_GAMES ET a un cerveau.
"""
import importlib
import json
import random
import secrets
import time
from types import SimpleNamespace

from .. import games

BOT_GAMES = frozenset({"president", "poker", "quiz", "blackjack", "casino"})
BOT_NAMES = ("Bip", "Pixel", "Volt", "Diode", "Boulon", "Puce", "Turbo", "Nova", "Octet", "Écrou", "Rouage", "Servo")
MARK = " 🤖"
MAX_BOTS = 5
LEVELS = ("facile", "normal", "fort")
LEVEL_LABELS = {"facile": "Facile", "normal": "Normal", "fort": "Fort"}
MIN_GAP, GAP, POLL = 1.0, 1.2, 0.5  # après tout changement · entre deux coups de bots · une évaluation au plus
MAX_WAIT = 30.0
BOT_FAILS = 3   # refus de suite avant qu'un bot ne joue plus (en panne)
MEM_MAX = 2048
THINK = {"evident": (0.8, 1.3), "normal": (1.2, 2.4), "big": (2.0, 3.5)}  # ne dépend jamais du niveau
# Champs de GameAction qu'un cerveau peut remplir (jamais guest_id, name, who, token, terms, step, names, slots).
MOVE_FIELDS = {"action", "target", "guess", "amount", "values", "settings", "done"}
# Jamais joués par un bot, quoi que dise le cerveau (main.bot_play y ajoute HOST_ACTIONS et REPORT_ACTIONS).
BOT_FORBIDDEN = {"join", "leave", "away", "back", "end", "pause", "resume", "handover", "addguest", "addbot", "removebot",
                 "botlevel", "nreport", "rvote", "launch", "prahead", "prskip", "pkahead", "pkclock", "pkskip", "pkattach",
                 "pkshow", "pkset", "pknext"}

_registered: dict = {}   # cerveaux posés par les tests (register)
_cache: dict = {}


class BotError(games.GameError):
    """Refus lié aux bots : texte affiché tel quel (réponse 409)."""


def now() -> float:
    return time.time()  # les tests remplacent bots.now ET time.time par la même fausse horloge (tests/bots_kit.py)


def is_bot(p_or_gid) -> bool:
    return games.is_bot(p_or_gid)


def register(kind: str, module):
    """Tests seulement : pose (module) ou retire (None) un cerveau pour un jeu, même hors de BOT_GAMES."""
    if module is None:
        _registered.pop(kind, None)
    else:
        _registered[kind] = module


def brain(kind: str):
    """Module du cerveau de ce jeu, ou None (pas de bots dans ce jeu)."""
    if kind in _registered:
        return _registered[kind]
    if kind not in BOT_GAMES:
        return None
    if kind not in _cache:
        try:
            mod = importlib.import_module(f"{__name__}.{kind}")
        except ImportError:
            mod = None
        _cache[kind] = mod if mod is not None and hasattr(mod, "decide") and hasattr(mod, "ACTIONS") else None
    return _cache[kind]


def levels(b) -> tuple:
    return tuple(getattr(b, "LEVELS", LEVELS)) if b is not None else LEVELS


def pace(b, view: dict) -> dict:
    """Planchers du socle pour cette phase : {"gap", "min_gap", "batch"} (batch : un coup par bot dû dans la lecture)."""
    out = {"gap": GAP, "min_gap": MIN_GAP, "batch": False, **getattr(b, "PACE", {})}
    if hasattr(b, "pace"):
        out.update(b.pace(view) or {})
    return out


def in_game(g: dict) -> list[dict]:
    return [p for p in g.get("players", []) if is_bot(p)]


def humans(g: dict) -> list[dict]:
    """Joueurs qui ont leur téléphone (ni bot, ni participant sans téléphone)."""
    return [p for p in g.get("players", []) if not is_bot(p) and not p.get("manual")]


def sips_on(g: dict) -> bool:
    o = g.get("options") or {}
    return bool(o.get("sips") or o.get("alcohol"))


def sips_message(g: dict) -> str:
    rest = "reste en points" if g.get("type") == "quiz" else "reste en jetons"
    return f"Les bots ne jouent pas avec les gorgées : retire-les d'abord ou {rest}."


def _name(taken: set) -> str:
    free = next((n for n in BOT_NAMES if n + MARK not in taken), None)
    if free is None:
        raise BotError("Plus de place pour un bot à cette table.")
    return free + MARK


def _data(level: str = "normal", seat=None) -> dict:
    return {"level": level, "seed": secrets.token_hex(4), "n": 0, "since": None, "at": None, "seat": seat, "mem": {}}


def add(g: dict, seat=None, taken: set = frozenset()) -> dict:
    """Ajoute un bot de niveau normal (refus en clair sinon). taken : noms déjà pris ailleurs (salle)."""
    kind = g["type"]
    b = brain(kind)
    if kind != "room" and b is None:
        raise BotError("Pas de bots dans ce jeu.")
    if sips_on(g):
        raise BotError(sips_message(g))
    if len(in_game(g)) >= MAX_BOTS or len(g["players"]) >= games.MAX_PLAYERS.get(kind, 30):
        raise BotError("Plus de place pour un bot à cette table.")
    if not humans(g):
        raise BotError("Il faut au moins un joueur avec son téléphone.")
    if kind != "room" and g["phase"] not in ("lobby", "end") and not getattr(b, "LATE_JOIN", False):
        raise BotError("Ajoute les bots avant de lancer la partie.")
    if kind != "room" and hasattr(b, "refuse") and (msg := b.refuse(json.loads(json.dumps(games.view(g, ""))))):
        raise BotError(msg)
    gid = "bot:" + secrets.token_hex(6)
    games.join(g, gid, _name({p["name"] for p in g["players"]} | set(taken)))
    p = games.player(g, gid)
    p["bot"] = _data(seat=seat)
    return p


def enter(g: dict, p: dict) -> dict | None:
    """Le bot p (d'une salle ou de son jeu) entre aussi dans g, même id et même nom, si g accepte des bots."""
    if g["type"] != "room" and (brain(g["type"]) is None or sips_on(g)):
        return None
    games.join(g, p["id"], p["name"])
    q = games.player(g, p["id"])
    q["bot"] = {**_data(p["bot"]["level"]), "seed": p["bot"]["seed"]}
    return q


def remove(g: dict, gid: str):
    if not is_bot(gid) or not games.player(g, gid):
        raise BotError("Ce joueur n'est pas un bot.")
    games.kick(g, gid)


def set_level(g: dict, gid: str, level: str):
    p = games.player(g, gid)
    if not p or not is_bot(p):
        raise BotError("Ce joueur n'est pas un bot.")
    allowed = levels(brain(g["type"]) if g["type"] != "room" else None)
    if len(allowed) < 2 or level not in allowed:
        raise BotError("Niveau indisponible.")
    p["bot"]["level"] = level


def think(ctx, kind: str = "normal") -> float:
    """Délai de réflexion humain tiré pour CET armement (même valeur à chaque appel tant que le bot est armé)."""
    lo, hi = THINK[kind]
    return random.Random(f"{ctx.seed}:{ctx.n}:think:{kind}").uniform(lo, hi)


def consult(b, p: dict, view: dict, t: float) -> dict | None:
    """Appelle decide(view, ctx). None : rien à faire (désarmé). Sinon arme le bot (même hasard ensuite) et rend le coup
    une fois son `wait` écoulé ; avant, None (l'échéance est notée dans bot["at"])."""
    d = p["bot"]
    n = d["n"] + (d["since"] is None)
    ctx = SimpleNamespace(level=d["level"], rng=random.Random(f"{d['seed']}:{n}"), seed=d["seed"], n=n,
                          waited=0.0 if d["since"] is None else max(0.0, t - d["since"]), mem=d["mem"], now=t, seat=d.get("seat"))
    move = b.decide(view, ctx)
    if len(json.dumps(ctx.mem)) > MEM_MAX:
        ctx.mem.clear()
    if move is None:
        d["since"] = d["at"] = None
        return None
    if d["since"] is None:
        d["since"], d["n"] = t, n
    move = dict(move)
    wait = min(MAX_WAIT, max(0.0, float(move.pop("wait", 0) or 0)))
    d["at"] = t + wait
    if wait > 0:
        return None
    if set(move) - MOVE_FIELDS or move.get("action") not in getattr(b, "ACTIONS", ()) or move["action"] in BOT_FORBIDDEN:
        raise BotError(f"Coup de bot refusé : {move.get('action')}")
    return move


def played(p: dict):
    p["bot"]["since"] = p["bot"]["at"] = None

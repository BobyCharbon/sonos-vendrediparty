"""Poker : bots à profils (SPEC-v3 § 10, « vrais bots »), en mémoire, pour beaucoup de parties.

Chaque bot ne lit que SA vue (`poker.view`), comme un téléphone : ses cartes, le tableau, ce que l'écran lui propose. Il
estime la force de sa main avec `poker_hands` (les aides peuvent être éteintes) et choisit d'après son profil :
  serre      joue peu, relance ses bonnes mains ;
  appeleur   suit presque tout, relance rarement ;
  agressif   relance beaucoup et fait tapis (tapis à plusieurs, pots annexes, fins de tournoi) ;
  petit      petit tapis au départ, tapis ou couché, ne recharge jamais ;
  debutant   hésite (le temps passe, pendule, temps écoulé), se sert des choix d'avance (« Parole », « Suivre tout »…),
             jette la carte conseillée au Pineapple, se déconnecte parfois ;
  baladeur   se lève, revient, change de place, part en pleine main, revient dans la salle, recharge.
L'animateur (gid 0) change des réglages en pleine main (`next_settings`), tente « Main suivante » trop tôt, lance ⏭.

À chaque étape : invariants de tests/poker_kit.py (jetons, multiples de 5, table jamais bloquée, JSON), confidentialité
de chaque vue, et les contrôles du § 10 : limite fixe (4 mises pleines au plus, cible exacte ou tapis), Pineapple (nom
de main jamais fait avec 3 cartes privées), aucune main donnée avant `hand_end_at + lag + tempo.ms`, pause de fin entre
7 / 9 s et 18 s, gagnants de chaque pot = meilleure main montrée, abattage ouvert = personne ne jette, réglages en
attente appliqués à la donne suivante, tournoi toujours fini et places du journal = classement. Plus l'arbitre
tests/poker_oracle.py s'il existe (écrit en parallèle).

Rien ne lève : `play_game` rend {stats, findings}. Longue série : `python -m tests.poker_bots --seeds 0:2000 --out f.jsonl`.
"""
import argparse
import hashlib
import itertools
import json
import random
import re
import sys
import time
import traceback
from collections import Counter
from pathlib import Path

from app import games, poker
from app import poker_hands as H
from tests.poker_kit import gid, invariants, private_ok

try:  # arbitre indépendant (autre agent) : utilisé seulement s'il est là
    from tests import poker_oracle as ORACLE
except Exception:  # noqa: BLE001 — absent ou en cours d'écriture
    ORACLE = None

ROOT = Path(__file__).resolve().parents[1]
ENGINE_SHA = hashlib.sha1((ROOT / "app" / "poker.py").read_bytes()).hexdigest()[:12]
_ORACLE_FILE = ROOT / "tests" / "poker_oracle.py"
ORACLE_SHA = hashlib.sha1(_ORACLE_FILE.read_bytes()).hexdigest()[:12] if _ORACLE_FILE.exists() else None

FORMATS = ("libre", "tournoi", "eclair", "sprint")
VARIANTS = ("nlhe", "plo", "pine")


def structures(variant):
    # Pot limite en Hold'em : accepté par le serveur (jamais proposé à l'écran, SPEC-v3 C5) ; fl refusé en Omaha
    return ("pl", "nl") if variant == "plo" else ("nl", "fl", "pl")


COMBOS = [(f, v, st, d) for f in FORMATS for v in VARIANTS for st in structures(v)
          for d in (("preflop", "flop") if v == "pine" else ("flop",))]
PRESETS = list(poker.PRESETS)
PROFILE_NAMES = ("serre", "appeleur", "agressif", "petit", "debutant", "baladeur")
PROFILES = {
    "serre": dict(play=.55, raise_=.74, call=.48, shove=.04, rebuy=.8, ahead=.05, hesitate=.04, wander=.0),
    "appeleur": dict(play=.1, raise_=.9, call=.18, shove=.01, rebuy=1., ahead=.2, hesitate=.05, wander=.0),
    "agressif": dict(play=.28, raise_=.42, call=.32, shove=.4, rebuy=1., ahead=.02, hesitate=.02, wander=.0),
    "petit": dict(push=.42, rebuy=.0, ahead=.05, hesitate=.03, wander=.0),
    "debutant": dict(rebuy=.6, ahead=.5, hesitate=.35, wander=.05),
    "baladeur": dict(play=.4, raise_=.7, call=.4, shove=.06, rebuy=.5, ahead=.1, hesitate=.1, wander=.6),
}
REFUSALS = (poker.PokerError, games.GameError)


# ───────────────────────────── horloge et hasard ─────────────────────────────
class Sim:
    """Horloge réglable et paquet à graine, remis en place à la sortie (utilisable hors de pytest)."""

    def __init__(self, seed, t=1_000_000.0):
        self.t, self.seed = t, seed

    def __enter__(self):
        self._now, self._time, self._rng = poker._now, games.time.time, poker.RNG
        poker._now = lambda: self.t
        games.time.time = lambda: self.t
        poker.RNG = random.Random(self.seed * 7919 + 17)
        return self

    def __exit__(self, *exc):
        poker._now, games.time.time, poker.RNG = self._now, self._time, self._rng
        return False

    def __call__(self, dt):
        self.t += dt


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


# ───────────────────────────── décisions ─────────────────────────────
def decide(prof, me, board, variant, rng, stack):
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


def discard_choice(prof, me, board, rng):
    hole = [c["id"] for c in me["hole"]]
    if prof["name"] == "debutant" or rng.random() < .3:
        return me["discard"]["suggested"]
    keep = max(itertools.combinations(hole, 2), key=lambda p: strength(list(p), board, "nlhe"))
    return next(c for c in hole if c not in keep)


# ───────────────────────────── réglages ─────────────────────────────
def custom_settings(rng, fmt, variant, structure, discard_at, size):
    bb = 10
    out = {"format": fmt, "variant": variant, "structure": structure, "discard_at": discard_at}
    if fmt == "libre":
        blinds = rng.choice(list(poker.BLINDS))
        bb = poker.BLINDS[blinds][1]
        out["blinds"] = blinds
        out["start_stack"] = rng.choice((50, 100, 200)) * bb
    else:
        out["start_stack"] = rng.choice((1000, 1500, 2000)) if fmt == "tournoi" else 500
        out["speed"] = rng.choice(("fast", "normal", "long"))
    out["rebuy_max"] = rng.choice({"libre": (0, 1, 3, 5), "tournoi": (0, 1), "eclair": (0,), "sprint": (0,)}[fmt])
    out["think"] = rng.choice((0, 20, 30, 45, 60) if fmt == "libre" else (15, 20, 30, 45, 60) if fmt == "sprint"
                              else (20, 30, 45, 60))
    out["bank"] = rng.choice((0, 15, 30, 60, 120) if fmt == "sprint" else (0, 30, 60, 120))
    out["help"] = rng.choice(("all", "name", "serious"))
    out["open_showdown"] = rng.random() < .5
    out["confirm_allin"] = rng.random() < .7
    out["random_seats"] = rng.random() < .5
    out["entry"] = rng.choice(("post", "wait"))
    out["size"] = size
    return out


def between_value(rng, s, k):
    """Une valeur (parfois refusée exprès) d'un réglage qu'on peut changer en partie."""
    libre = s["format"] == "libre"
    return {
        "size": lambda: rng.choice(range(2, 10)),
        "entry": lambda: rng.choice(("post", "wait")),
        "think": lambda: rng.choice((0, 20, 30, 45, 60) if libre else (20, 30, 45, 60, 0)),
        "bank": lambda: rng.choice((0, 30, 60, 120)),
        "help": lambda: rng.choice(("all", "name", "serious")),
        "open_showdown": lambda: rng.random() < .5,
        "confirm_allin": lambda: rng.random() < .5,
        "blinds": lambda: rng.choice(list(poker.BLINDS)),
    }[k]()


def current(s, k):
    return f"{s['sb']}/{s['bb']}" if k == "blinds" else s["help_next"] or s["help"] if k == "help" else s[k]


def make_spec(seed, quick=False, preset=None, combo=None, size=None, n=None):
    """Réglages d'une partie tirés de la graine : un préréglage (1 fois sur 3) ou une combinaison permise.
    `preset` / `combo` / `size` / `n` forcent un choix (banc de tests)."""
    rng = random.Random(seed * 31 + 5)
    if preset is None and combo is None:
        if seed % 3 == 0:
            preset = PRESETS[(seed // 3) % len(PRESETS)]
        else:
            combo = COMBOS[(seed // 3 * 2 + seed % 3 - 1) % len(COMBOS)]
    if preset is not None:
        fmt = poker.PRESETS[preset]["format"]
        n = n or rng.randint(2, poker.CAP.get(fmt, 9))
        if quick and fmt != "libre":
            n = min(n, rng.randint(2, 4))
        settings = {"preset": preset}
        tag = f"preset:{preset}"
        combo = (fmt, poker.PRESETS[preset]["variant"], poker.PRESETS[preset]["structure"],
                 poker.PRESETS[preset]["discard_at"])
    else:
        fmt = combo[0]
        size = size or rng.randint(2, poker.CAP.get(fmt, 9))
        n = min(n or rng.randint(2, size), size)
        if quick and fmt != "libre":
            n = min(n, rng.randint(2, 4))
        settings = custom_settings(rng, *combo, size)
        tag = "custom"
    profiles = [rng.choice(PROFILE_NAMES) for _ in range(n)]
    if n >= 3 and "agressif" not in profiles:
        profiles[rng.randrange(1, n)] = "agressif"  # de quoi provoquer des tapis à plusieurs
    return {"seed": seed, "tag": tag, "combo": "/".join(combo), "settings": settings, "n": n,
            "extra": rng.choice((0, 0, 1, 2)), "profiles": profiles}


# ───────────────────────────── partie ─────────────────────────────
class Run:
    def __init__(self, spec, hands, priv_every=1, max_steps=None):
        self.spec, self.hands_target, self.priv_every = spec, hands, priv_every
        self.rng = random.Random(spec["seed"])
        self.orng = random.Random(spec["seed"] + 1)  # tirages de l'arbitre : n'influencent pas la partie
        self.stats = Counter()
        self.findings = []
        self.seen_sig = set()
        self.max_steps = max_steps
        self.offline, self.out = set(), []
        self.last_seq = 0
        self.fl = None  # suivi indépendant de la limite fixe, depuis le journal
        self.bust_place = {}
        self.hand_busts = 0
        self.step = 0
        self.g = None
        self.rec = None
        self.quit_hands = {}  # main -> places des abandons de tournoi
        self.idle_steps = 0
        self.first_seat = {}  # personne -> étape de sa 1re place
        self.bust_step = {}
        self.size_deferred = 0  # donnes de suite où une réduction de la table attend (place vide de la GB d'avant)
        self.reentry_hands = set()  # mains dont les éliminés de la re-entrée sont sortis un par un par _new_hand
        self.late_tagged = False
        self.hu_moves = set()  # mains qui suivent un tête-à-tête dont le bouton a changé de place / s'est rassis

    # ---- constats ----
    def find(self, kind, msg, **extra):
        sig = f"{kind}|{msg}"[:200]
        if sig in self.seen_sig:
            self.stats["findings.repeat"] += 1
            return
        self.seen_sig.add(sig)
        s = self.g["poker"] if self.g else {}
        self.findings.append({"kind": kind, "msg": msg, "seed": self.spec["seed"], "step": self.step,
                              "hand_no": s.get("hand_no"), "street": s.get("street"), **extra})

    def profile(self, who):
        i = int(who.split("-")[1])
        name = self.spec["profiles"][i] if i < len(self.spec["profiles"]) else "debutant"
        return {"name": name, **PROFILES[name]}

    # ---- mise en place ----
    def setup(self):
        spec, rng = self.spec, self.rng
        g = self.g = games.new_game("poker", host=gid(0), name="P0")
        self.rec = ORACLE.Recorder(g, poker, label=f"graine {spec['seed']}") if ORACLE else None
        for i in range(1, spec["n"]):
            games.join(g, gid(i), f"P{i}")
        poker.seat_room(g)
        s = g["poker"]
        try:
            poker.configure(g, spec["settings"])
        except poker.PokerError as e:
            self.find("reglage", f"réglage de départ refusé : {e}", settings=spec["settings"])
            return False
        # le préréglage (ou la combinaison) est posé tel quel, `size` compris
        want = poker.PRESETS[spec["settings"]["preset"]] if "preset" in spec["settings"] else spec["settings"]
        for k, v in want.items():
            got = current(s, k) if k != "help" else s["help"]
            if got != v:
                self.find("reglage", f"{k} : {got!r} au lieu de {v!r} après configure", settings=spec["settings"])
        if "preset" in spec["settings"]:
            seated = len([x for x in s["seats"] if x["gid"]])
            room = min(s["room_size"], poker.CAP.get(want["format"], 9))
            if s["size"] != max(room, seated):
                self.find("reglage", f"préréglage : {s['size']} places au lieu de {max(room, seated)}")
        for j in range(spec["extra"]):
            games.join(g, gid(spec["n"] + j), f"S{j}")
            spec["profiles"].append("debutant")
        unit, bb = s["unit"], s["bb"]
        for x, st in s["people"].items():
            if self.profile(x)["name"] == "petit":
                stack = min(st["stack"], rng.choice((8, 15, 25, 40)) * bb // unit * unit)
                st["given"] -= st["stack"] - stack
                st["stack"] = st["start"] = stack
        self.stats[f"games.{spec['tag']}"] += 1
        self.stats[f"games.combo.{spec['combo']}"] += 1
        self.stats[f"games.size.{s['size']}"] += 1
        for x in [y["gid"] for y in s["seats"] if y["gid"]]:
            self.first_seat[x] = 0
        pre = self.snapshot()
        games.start(g)
        self.last_seq = 0
        self.read_log(pre)
        self.on_new_hand(pre, "start", None)
        return True

    # ---- une étape ----
    def online(self, x):
        return x not in self.offline

    def jump_time(self, sim):
        s = self.g["poker"]
        now = sim.t
        cand = []
        if s["due"]:
            cand.append(s["due"]["at"])
        for k in ("next_at", "finish_at"):
            if s[k]:
                cand.append(s[k])
        if s["offer"]:
            cand.append(s["offer"]["until"])
        if s["clock"]:
            cand.append(s["clock"]["until"])
        p = s["to_act"]
        if p and s["turn_at"]:
            if s["think"]:
                cand.append(s["turn_at"] + s["think"] + s["people"][p]["bank_left"])
            if p in self.offline:
                cand.append(s["turn_at"] + poker.OFFLINE_SECS)
        fut = [t for t in cand if t > now]
        t = min(fut) if fut else now + 1.0
        if self.rng.random() < .15 and t - now > .2:
            sim(t - now - .1)  # juste avant l'heure : rien ne doit partir
        else:
            sim(max(0.001, t - now + .001))

    def step_once(self, sim):
        g, s, rng = self.g, self.g["poker"], self.rng
        if self.spec.get("set_rate") and rng.random() < self.spec["set_rate"]:
            return self.host_settings()  # banc des réglages : l'animateur change souvent d'avis, en pleine main
        p = s["to_act"]
        if p and not self.spec.get("v1") and rng.random() < .08:
            return self.event()  # pendant qu'un joueur réfléchit : pendule, ⏭, départ, levé, réglage, choix d'avance
        if p and not self.spec.get("v1") and rng.random() < .2:  # un autre joueur coche une case d'avance (« Parole », « Suivre tout »…)
            others = [y for y in poker._active(s) if y != p and y not in s["ahead"] and games.player(g, y)
                      and not s["people"][y]["leaving"]]
            y = rng.choice(others) if others else None
            if y and rng.random() < self.profile(y)["ahead"] * 1.5:
                me = poker.view(g, y)["me"]
                opts = me.get("ahead_options") or []
                if opts:
                    o = rng.choice(opts)
                    try:
                        self.do_ahead(y, o["kind"], me["to_call"])
                        self.stats[f"ahead.{o['kind']}"] += 1
                    except poker.PokerError as e:
                        self.find("refus", f"choix d'avance proposé refusé : {o['kind']} ({e})")
                    return "ahead"
        if p and not games.is_away(g, p) and p not in self.offline and games.player(g, p):
            prof = self.profile(p)
            if rng.random() < prof["hesitate"]:
                sim(rng.choice((2, 8, 25, 65)))  # hésite : pendule, temps écoulé
                self.stats["hesitate"] += 1
                poker.tick(g, self.online)
                return "tick"
            return self.bot_turn(p, prof)
        if s["street"] == "discard" and rng.random() < .7:
            todo = [x for x in poker._live(s) if x not in s["discarded"] and games.player(g, x)
                    and not s["people"][x]["leaving"]]
            if todo and rng.random() < .85:
                x = rng.choice(todo)
                me = poker.view(g, x)["me"]
                if not me.get("discard") or me["discard"]["done"]:
                    self.find("pineapple", "défausse attendue mais non proposée dans la vue")
                    return "bad"
                c = discard_choice(self.profile(x), me, [b["id"] for b in poker.view(g, x)["board"]], rng)
                try:
                    if self.rec is not None and hasattr(self.rec, "discard"):
                        self.rec.discard(x, c)  # l'arbitre sait ainsi qui a jeté lui-même (le reste : d'office)
                    else:
                        poker.discard(g, x, c, poker._token(s))
                    self.stats["discard.manual"] += 1
                except poker.PokerError as e:
                    self.find("refus", f"défausse proposée refusée : {e}")
                return "discard"
        if s["street"] == "idle" and len(poker._candidates(g, s)) < 2 and rng.random() < .3:
            return self.unstick()
        if rng.random() < .22:
            return self.event()
        self.jump_time(sim)
        poker.tick(g, self.online)
        return "tick"

    def bot_turn(self, p, prof):
        g, s, rng = self.g, self.g["poker"], self.rng
        v = poker.view(g, p)
        me = v["me"]
        if not me["my_turn"]:
            self.find("vue", "to_act sans my_turn dans la vue")
            return "bad"
        board = [c["id"] for c in v["board"]]
        stack = next(x["stack"] for x in v["seats"] if x.get("me"))
        if s["structure"] == "fl" and me["can_raise"]:
            if me["presets"] or me["min_to"] != me["max_to"]:
                self.find("limite", f"raccourcis en limite fixe : presets={me['presets']} {me['min_to']}..{me['max_to']}")
            self.stats["fl.raise_offered"] += 1
        if s["structure"] == "fl" and me["raise_why"] == "cap":
            self.stats["fl.cap_reached"] += 1
        if self.rec is not None:
            try:
                (self.rec.probe if self.orng.random() < .04 else self.rec.decision)(p)
            except Exception as e:  # noqa: BLE001 — l'arbitre lui-même a cassé : dit, jamais bloquant
                self.find("arbitre", f"l'arbitre a levé {type(e).__name__}: {e}"[:300])
        if rng.random() < .03:
            self.probe_invalid(p, me)
        kind, amount = decide(prof, me, board, s["variant"], rng, stack)
        if kind == "bet" and (amount is None or not me["can_raise"]):
            kind, amount = ("call", 0) if me["to_call"] else ("check", 0)
        if kind == "call" and not me["to_call"]:
            kind = "check"
        if kind == "check" and me["to_call"]:
            kind = "fold"
        if kind == "bet" and not (me["min_to"] <= amount <= me["max_to"]):
            self.find("vue", f"raccourci hors bornes : {amount} hors {me['min_to']}..{me['max_to']}")
            amount = me["min_to"]
        try:
            if self.rec is not None and hasattr(self.rec, "act"):
                self.rec.act(p, kind, amount)  # même jeton que la vue (rien n'a bougé entre les deux)
            else:
                poker.act(g, p, kind, v["token"], amount)
        except poker.PokerError as e:
            self.find("refus", f"coup proposé par la vue refusé : {kind} {amount} ({e})",
                      me={k: me[k] for k in ("to_call", "can_check", "can_raise", "min_to", "max_to", "raise_why")})
            return "bad"
        self.stats[f"act.{kind}"] += 1
        if p in s["allin"]:
            self.stats["act.allin"] += 1
        return "act"

    def do_ahead(self, x, kind, tc):
        """Case d'avance ; par l'arbitre s'il sait la suivre (il note qui l'a cochée et à combien)."""
        s = self.g["poker"]
        if self.rec is not None and hasattr(self.rec, "ahead"):
            if not self.rec.ahead(x, kind):
                raise poker.PokerError("refusée (par l'arbitre)")
            return
        poker.ahead(self.g, x, kind, tc, poker._token(s))

    def probe_invalid(self, p, me):
        """Coup refusé = aucun effet (ni réserve, ni fins de temps, ni jeton)."""
        g, s, rng = self.g, self.g["poker"], self.rng
        tok = poker._token(s)
        tries = [("check", 0)] if me["to_call"] else [("call", 0)]
        if me["can_raise"] and me["min_to"] is not None:
            tries.append(("bet", me["max_to"] + s["unit"]))
            if s["structure"] != "fl" and me["min_to"] - s["unit"] > s["current_bet"]:
                allin = me["max_to"]
                if me["min_to"] - s["unit"] != allin:
                    tries.append(("bet", me["min_to"] - s["unit"]))
            if s["structure"] == "fl" and me["min_to"] - s["unit"] > s["current_bet"]:
                tries.append(("bet", me["min_to"] - s["unit"]))
        tries.append(("bet", 7))
        kind, amount = rng.choice(tries)
        before = json.dumps(g, sort_keys=True)
        try:
            poker.act(g, p, kind, tok, amount)
        except poker.PokerError:
            self.stats["probe.refused"] += 1
            if json.dumps(g, sort_keys=True) != before:
                self.find("refus", f"coup refusé ({kind} {amount}) mais la partie a changé")
            return
        self.find("refus", f"coup invalide accepté : {kind} {amount} (bornes {me['min_to']}..{me['max_to']}, "
                           f"à suivre {me['to_call']}, structure {s['structure']})")

    def event(self):
        g, s, rng = self.g, self.g["poker"], self.rng
        players = [p["id"] for p in g["players"]]
        r = rng.random()
        try:
            if r < .16:
                return self.host_settings()
            if r < .24 and s["street"] == "between":
                before_ok = (s["hand_end_at"] or 0) + poker.TEMPO["lag"] + ((s["results"] or {}).get("tempo") or {}).get(
                    "ms", 0) / 1000
                now = poker._now()
                try:
                    poker.next_hand(g)
                except poker.PokerError:
                    self.stats["next.refused"] += 1
                    return "next"
                self.stats["next.accepted"] += 1
                if now < before_ok - 1e-6:
                    self.find("tempo", f"« Main suivante » acceptée {before_ok - now:.2f} s avant la fin des cartes")
                return "next"
            # les autres événements viennent des profils
            x = rng.choice(players) if players else None
            prof = self.profile(x) if x else {"name": "", "wander": 0, "ahead": 0, "rebuy": 0}
            me = poker.view(g, x)["me"] if x else None
            if me and me.get("offer"):
                poker.sit(g, x, me["offer"]["seat"], rng.choice(("post", "wait")))
                self.stats["ev.offer_taken"] += 1
                return "ev"
            if me and me.get("return_choice") == "ask":
                poker.ret(g, x, rng.choice(("post", "wait")))
                return "ev"
            if me and me.get("ahead_options") and rng.random() < prof["ahead"] * 2:
                o = rng.choice(me["ahead_options"])
                try:
                    self.do_ahead(x, o["kind"], me["to_call"])
                    self.stats[f"ahead.{o['kind']}"] += 1
                except poker.PokerError as e:
                    self.find("refus", f"choix d'avance proposé refusé : {o['kind']} ({e})")
                return "ev"
            if me and me.get("can_rebuy") and rng.random() < prof["rebuy"]:
                poker.rebuy(g, x)
                self.stats["ev.rebuy"] += 1
                return "ev"
            if me and me["seat"] is None and (me["can_sit"] or me["can_wait"]) and rng.random() < .5:
                if me["can_sit"]:
                    free = [i for i, y in enumerate(s["seats"]) if not y["gid"]]
                    poker.sit(g, x, rng.choice(free), rng.choice(("post", "wait", "")))
                    self.stats["ev.sit"] += 1
                else:
                    poker.waitlist(g, x, "on")
                    self.stats["ev.waitlist"] += 1
                return "ev"
            if me and me.get("can_clock") and rng.random() < .5:
                poker.clock(g, x)
                self.stats["ev.clock"] += 1
                return "ev"
            host = poker.view(g, gid(0))["me"]
            if host.get("can_skip") and rng.random() < .3:
                poker.skip(g, gid(0), rng.choice(("", "away")), poker._token(s), self.online)
                self.stats["ev.skip"] += 1
                return "ev"
            away = [y for y in players if games.is_away(g, y)]
            if away and rng.random() < .35:
                y = rng.choice(away)
                games.set_away(g, y, y, False)
                poker.cancel_lead_away(g, y)
                self.stats["ev.back"] += 1
                return "ev"
            if x and rng.random() < max(prof["wander"], .04):
                return self.wander(x, me)
            if x and x != gid(0) and prof["name"] == "debutant" and rng.random() < .1:
                self.offline.symmetric_difference_update({x})
                self.stats["ev.offline_toggle"] += 1
                return "ev"
            if self.out and rng.random() < .3:
                y = self.out.pop(rng.randrange(len(self.out)))
                games.join(g, y, "Revenu")
                self.stats["ev.rejoin"] += 1
                return "ev"
        except REFUSALS:
            self.stats["ev.refused"] += 1
        return "ev"

    def unstick(self):
        """Table à l'arrêt faute de 2e joueur : un levé revient, un joueur sans jetons recharge, un spectateur s'assoit."""
        g, s, rng = self.g, self.g["poker"], self.rng
        try:
            for x in [p["id"] for p in g["players"]]:
                if games.is_away(g, x):
                    games.set_away(g, x, x, False)
                    self.stats["unstick.back"] += 1
                    return "ev"
                me = poker.view(g, x)["me"]
                if me.get("can_rebuy"):
                    poker.rebuy(g, x)
                    self.stats["unstick.rebuy"] += 1
                    return "ev"
                if me["seat"] is None and me["can_sit"]:
                    free = [i for i, y in enumerate(s["seats"]) if not y["gid"]]
                    poker.sit(g, x, rng.choice(free), "post")
                    self.stats["unstick.sit"] += 1
                    return "ev"
            if self.out:
                games.join(g, self.out.pop(), "Revenu")
                self.stats["unstick.rejoin"] += 1
        except REFUSALS:
            self.stats["ev.refused"] += 1
        return "ev"

    def wander(self, x, me):
        g, s, rng = self.g, self.g["poker"], self.rng
        r = rng.random()
        if r < .3:
            games.set_away(g, x, x, not games.is_away(g, x))
            games.settle_away(g)
            self.stats["ev.away_toggle"] += 1
        elif r < .45 and x != gid(0):
            games.leave(g, x)  # parti, même en pleine main
            self.out.append(x)
            self.stats["ev.leave" + (".in_hand" if x in s["dealt"] and s["street"] not in ("between", "idle") else "")] += 1
        elif r < .65 and me and me["seat"] is not None:
            free = [i for i, y in enumerate(s["seats"]) if not y["gid"]]
            if free:
                poker.move(g, x, rng.choice(free))
                self.stats["ev.move"] += 1
        elif r < .75 and x in s["dealt"] and s["street"] not in ("between", "idle"):
            poker.stand_after(g, x, "on")
            self.stats["ev.stand_after"] += 1
        elif r < .85 and me and me["seat"] is not None:
            poker.stand(g, x)
            self.stats["ev.stand"] += 1
        elif s["format"] == "libre" and x == gid(0) and rng.random() < .1:
            poker.last_round(g)
            self.stats["ev.last_round"] += 1
        return "ev"

    def host_settings(self):
        g, s, rng = self.g, self.g["poker"], self.rng
        keys = sorted(poker.BETWEEN_KEYS - ({"blinds"} if s["format"] != "libre" else set()))
        k = rng.choice(keys)
        v = between_value(rng, s, k)
        settings = {k: v}
        if rng.random() < .2:
            k2 = rng.choice(keys)
            settings[k2] = between_value(rng, s, k2)
        before = json.dumps(g, sort_keys=True)
        street = s["street"]
        try:
            poker.configure(g, settings)
        except poker.PokerError:
            self.stats["set.refused"] += 1
            if json.dumps(g, sort_keys=True) != before:
                self.find("reglage", f"réglage refusé {settings} mais la partie a changé")
            return "set"
        self.stats["set.accepted"] += 1
        for k, v in settings.items():
            if k == "help":
                if s["help_next"] != v and not (s["help"] == v and not s["help_next"]):
                    self.find("reglage", f"aides {v!r} acceptées mais help_next={s['help_next']!r}")
                continue
            if street == "idle":
                # table à l'arrêt : appliqué tout de suite, sauf une réduction qui retirerait la place vide de la GB
                # d'avant (elle porte la PB morte de la donne suivante) : en attente d'une donne (_resize, TDA 34)
                deferred = k == "size" and s["next_settings"].get("size") == v and s["bb_seat"] is not None \
                    and not s["seats"][s["bb_seat"]]["gid"]
                if current(s, k) != v and not deferred:
                    self.find("reglage", f"{k}={v!r} accepté à table arrêtée mais pas appliqué ({current(s, k)!r})")
            else:
                pend = s["next_settings"]
                if not (pend.get(k) == v or (k not in pend and current(s, k) == v)):
                    self.find("reglage", f"{k}={v!r} accepté en pleine main mais next_settings={pend}")
                self.stats["set.queued"] += 1
        return "set"

    # ---- contrôles après chaque étape ----
    def snapshot(self):
        s = self.g["poker"]
        return {"hand_no": s["hand_no"], "street": s["street"], "hand_end_at": s["hand_end_at"],
                "tempo": ((s["results"] or {}).get("tempo") if s["street"] == "between" else None),
                "next_at": s["next_at"], "pending": dict(s["next_settings"]), "help_next": s["help_next"],
                "seats": [x["gid"] for x in s["seats"]], "phase": self.g["phase"], "finish_at": s["finish_at"],
                "structure": s["structure"], "bb": s["bb"]}

    def check(self, pre, how, sim):
        g, s = self.g, self.g["poker"]
        try:
            invariants(g)
        except AssertionError as e:
            line = traceback.extract_tb(e.__traceback__)[-1]
            if "button" in (line.line or "") and s["street"] == "idle" and s["button"] is None:
                self.stats["kit.button_none_idle"] += 1  # table réduite à l'arrêt : la donne repart à neuf (_resize)
            else:
                self.find("invariant", f"kit l.{line.lineno} `{line.line}` : {e}"[:300])
        if how == "tick" and g["phase"] == "play" and s["street"] == "idle" and s["dealt"] \
                and len(poker._candidates(g, s)) >= 2:
            self.find("blocage", "table à l'arrêt avec 2 joueurs servables")
        if self.step % self.priv_every == 0 or s["street"] == "between":
            for r in [p["id"] for p in g["players"]] + ["", *self.out]:
                try:
                    private_ok(g, r)
                except AssertionError as e:
                    five = {c for x in s["log"] if x["k"] == "award" for w in x["winners"] for c in (w.get("five") or [])}
                    extra = e.args[0][2] if e.args and isinstance(e.args[0], tuple) and len(e.args[0]) == 3 else None
                    if not any(x["k"] == "hand" for x in s["log"]) and extra and set(extra) <= five:
                        # journal coupé à 80 entrées sans aucune entrée « hand » (longue attente à l'arrêt, annonces) :
                        # il garde un `award` (cartes `five` d'une main montrée) sans ses `show` ni son tableau
                        self.find("journal", "journal coupé sans « hand » : un award garde ses cartes five sans ses "
                                             "show (main montrée, pas un secret)")
                    else:
                        self.find("secret", f"vue de {r or 'télé'} : {e}")
        self.read_log(pre)
        new_hand = s["hand_no"] != pre["hand_no"]
        if new_hand:
            self.on_new_hand(pre, how, sim)
        if s["street"] == "between" and (pre["street"] != "between" or new_hand):
            self.on_hand_end()
        if s["structure"] == "fl" and s["fl_count"] > poker.FL_CAP:
            self.find("limite", f"fl_count {s['fl_count']} > {poker.FL_CAP}")
        if s["variant"] == "pine" and s["street"] not in ("between", "idle") and len(s["board"]) >= 3:
            for x in poker._live(s):
                made = s["made"].get(x)
                hole = s["hole"].get(x) or []
                if made and len(hole) == 3 and len(set(made["five"]) & set(hole)) > 2:
                    self.find("pineapple", f"nom de main fait avec 3 cartes privées : {made['label']}")
        if self.rec is not None:
            try:
                self.rec.observe()
            except Exception as e:  # noqa: BLE001
                self.find("arbitre", f"l'arbitre a levé {type(e).__name__}: {e}"[:300])

    def read_log(self, pre):
        s = self.g["poker"]
        log = s["log"]
        # lu par position ; l'entrée « level » garde son propre contrôle plus bas (son n ne doit jamais reculer)
        pos = next((i for i in range(len(log) - 1, -1, -1) if log[i]["k"] != "level" and log[i]["n"] == self.last_seq),
                   None)
        new = log[pos + 1:] if pos is not None else [e for e in log if e["n"] > self.last_seq]
        real = [e for e in new if e["k"] != "level"]
        if pos is None and self.last_seq and real and real[0]["n"] != self.last_seq + 1:
            self.stats["log.gap"] += 1
            self.fl = None  # suivi perdu jusqu'à la prochaine main
        for e in new:
            if e["k"] == "hand" and e["hand_no"] == 1:
                self.level_t = e["t"]  # 1re donne : l'horloge des niveaux part
            if e["k"] == "level":
                self.stats["log.level"] += 1
                s = self.g["poker"]
                if s["format"] == "sprint":  # niveaux au temps : au moins LEVEL_SECS (hors pause) entre deux montées
                    start = getattr(self, "level_t", e["t"] - poker.LEVEL_SECS)
                    if e["t"] - start < poker.LEVEL_SECS - 1e-6:
                        self.find("niveau", f"Sprint : niveau {e['level']} après {e['t'] - start:.1f} s")
                    self.level_t = e["t"]
                if e["n"] <= self.last_seq:  # un numéro d'ordre ne recule jamais
                    self.stats["log.level_n_clobbered"] += 1
                    self.find("journal", f"entrée « level » : son champ n = {e['n']} (niveau) écrase le numéro du "
                                         f"journal (après {self.last_seq})")
                continue
            k = e["k"]
            if k == "hand":
                self.fl = {"lvl": s["bb"], "count": 1, "street": 0} if s["structure"] == "fl" else None
                self.hand_busts = 0
            elif k == "board" and self.fl:
                self.fl.update(lvl=0, count=0, street=self.fl["street"] + 1)
            elif k in ("bet", "raise") and self.fl:
                size = s["bb"] * (1 if self.fl["street"] <= 1 else 2)
                to, lvl = e["to"], self.fl["lvl"]
                if to > lvl + size or (to != lvl + size and not e.get("allin")):
                    self.find("limite", f"mise à {to} : niveau {lvl}, taille {size} (ni cible ni tapis)")
                if 2 * (to - lvl) >= size:
                    self.fl.update(lvl=to, count=self.fl["count"] + 1)
                    if self.fl["count"] > poker.FL_CAP:
                        self.find("limite", f"{self.fl['count']} mises pleines dans le tour")
                    if self.fl["count"] == poker.FL_CAP:
                        self.stats["fl.cap_hit"] += 1
            elif k == "bust":
                # qui est cette place ? l'occupant d'avant le coup ou celui de maintenant (le nombre de places change
                # à la donne) : celui qui est éliminé et pas encore compté
                who = [y for y in (pre["seats"][e["seat"]] if e["seat"] < len(pre["seats"]) else None,
                                   s["seats"][e["seat"]]["gid"] if e["seat"] < len(s["seats"]) else None) if y]
                x = next((y for y in who if y not in self.bust_place
                          and s["people"].get(y, {}).get("status") == "busted"), who[0] if who else None)
                if x:
                    self.bust_place[x] = e["place"]
                    self.bust_step[x] = self.step
                later = new[new.index(e) + 1:]
                if any(y["k"] == "hand" for y in later) and x and s["people"][x].get("reentry") is not None:
                    # sorti par _new_hand, à la donne suivante ; l'arbitre le range dans la main où il a sauté
                    self.reentry_hands |= {s["hand_no"] - 1, s["people"][x]["reentry"]}
                self.hand_busts += 1
                self.stats["bust"] += 1
                if self.hand_busts == 2:
                    self.stats["bust.double"] += 1
            elif k == "discard":
                self.stats["discard.rounds"] += 1
            if k == "stand" and s["street"] in ("between", "idle") and len(s["dealt"]) == 2 \
                    and e["seat"] == s["button"] and e.get("by") in ("move", "stand"):
                self.hu_moves.add(s["hand_no"] + 1)
            if k == "stand" and s["format"] != "libre" and e.get("by") in ("stand", "leave"):
                self.quit_hands.setdefault(s["hand_no"], set()).add(e["seat"])  # abandon : classé au départ
            elif k == "sit":
                x = s["seats"][e["seat"]]["gid"] if e["seat"] < len(s["seats"]) else None
                if x:
                    self.first_seat.setdefault(x, self.step)
            self.last_seq = e["n"]

    def on_new_hand(self, pre, how, sim):
        g, s = self.g, self.g["poker"]
        T = poker.TEMPO
        if sim and pre["street"] == "between" and pre["hand_end_at"] and pre["tempo"]:
            ready = pre["hand_end_at"] + T["lag"] + pre["tempo"]["ms"] / 1000
            if sim.t < ready - 1e-6:
                self.find("tempo", f"main donnée {ready - sim.t:.2f} s avant la fin des cartes ({how})")
            if how != "next" and pre["next_at"] and sim.t < pre["next_at"] - 1e-6:
                self.find("tempo", f"main donnée {pre['next_at'] - sim.t:.2f} s avant next_at ({how})")
        new_log = [e for e in s["log"] if e["n"] > 0]
        kept = any(e["k"] == "notice" and "garde" in e.get("text", "") for e in new_log[-12:])
        for k, v in pre["pending"].items():
            # une réduction qui retirerait la place vide de la GB d'avant attend une donne de plus (_resize, TDA 34),
            # jamais deux de suite : la GB avance sur une place occupée
            again = k == "size" and s["next_settings"].get("size") == v and self.size_deferred < 1
            if current(s, k) != v and not (k == "size" and kept) and not again:
                self.find("reglage", f"{k}={v!r} en attente mais {current(s, k)!r} à la donne suivante")
            self.stats["set.applied" if current(s, k) == v else "set.deferred" if again else "set.dropped"] += 1
        self.size_deferred = self.size_deferred + 1 if "size" in pre["pending"] and "size" in s["next_settings"] else 0
        if pre["help_next"] and s["help"] != pre["help_next"]:
            self.find("reglage", f"aides {pre['help_next']} attendues, {s['help']} données")
        if s["dealt"]:
            self.stats["hands"] += 1
            sp = self.spec
            for key in (f"variant.{s['variant']}", f"structure.{s['structure']}", f"format.{s['format']}",
                        f"tag.{sp['tag']}", f"combo.{sp['combo']}", f"size.{s['size']}",
                        f"dealt.{len(s['dealt'])}", f"help.{s['help']}", f"shown_open.{s['open_showdown']}",
                        f"think.{s['think']}", f"blinds.{s['sb']}/{s['bb']}", f"start_stack.{s['start_stack']}",
                        f"speed.{s['speed']}", f"rebuy_max.{s['rebuy_max']}", f"bank.{s['bank']}",
                        f"entry.{s['entry']}", f"confirm_allin.{s['confirm_allin']}",
                        f"random_seats.{s['random_seats']}", f"discard_at.{s['discard_at']}"):
                self.stats[f"hands.{key}"] += 1

    def on_hand_end(self):
        g, s = self.g, self.g["poker"]
        res = s["results"]
        if not res:
            return
        T = poker.TEMPO
        showdown = not res["uncontested"]
        self.stats["end.showdown" if showdown else "end.uncontested"] += 1
        pause = (s["next_at"] or 0) - (s["hand_end_at"] or 0)
        if not s["finish_at"] and g["phase"] == "play":
            floor = T["floor_showdown"] if showdown else T["floor"]
            if pause < min(floor, T["pause_max"]) - 1e-6 or pause > T["pause_max"] + 1e-6:
                self.find("tempo", f"pause de fin {pause:.2f} s hors de [{floor}, {T['pause_max']}]")
            self.stats["pause.total_ms"] += round(pause * 1000)
            self.stats["pause.n"] += 1
        if len(res["pots"]) >= 2:
            self.stats["end.sidepots"] += 1
        allin = len([x for x in s["dealt"] if x in s["allin"]])
        if allin >= 3:
            self.stats["end.allin3"] += 1
        elif allin == 2:
            self.stats["end.allin2"] += 1
        if res["odd"]:
            self.stats["end.odd_chip"] += 1
        if res.get("uncalled"):
            self.stats["end.uncalled"] += 1
        for m in res.get("moments") or []:
            self.stats[f"moment.{m['k']}"] += 1
        if any(x.get("trips2") for x in res["shown"]):
            self.stats["trips2"] += 1
        for x in res["shown"]:
            if x.get("cat") is not None:
                self.stats[f"shown.cat.{x['cat']}"] += 1
        if showdown:
            if s["open_showdown"] and res["mucked"]:
                self.find("abattage", f"abattage ouvert mais mains jetées : places {res['mucked']}")
            self.check_winners(res)

    def check_winners(self, res):
        """Chaque pot va à la (aux) meilleure(s) main(s) parmi ses ayants droit, partage au plus juste."""
        s = self.g["poker"]
        board = s["board"]
        if len(board) != 5:
            self.find("abattage", f"abattage avec {len(board)} cartes au tableau")
            return
        keys = {}
        for x in poker._live(s):
            hole = s["hole"][x]
            keys[poker._seat_of(s, x)] = (H.best_omaha(hole, board) if s["variant"] == "plo"
                                          else H.best_hold(hole, board))[0]
        for pot in res["pots"]:
            elig = [q for q in pot["seats"] if q in keys]
            if not elig:
                self.find("abattage", f"pot {pot['id']} sans ayant droit en jeu")
                continue
            top = max(keys[q] for q in elig)
            want = sorted(q for q in elig if keys[q] == top)
            got = sorted(w["seat"] for w in pot["winners"])
            if got != want:
                self.find("abattage", f"pot {pot['id']} ({pot['amount']}) à {got}, attendu {want}")
            shares = [w["amount"] for w in pot["winners"]]
            if sum(shares) != pot["amount"] or max(shares) - min(shares) > s["unit"]:
                self.find("abattage", f"partage du pot {pot['id']} : {shares} pour {pot['amount']}")

    # ---- déroulé ----
    def oracle_done(self):
        rec = self.rec
        if rec is None:
            return
        try:
            rec.observe()
            rec.check_busts()
            rec.check_ranking()
        except Exception as e:  # noqa: BLE001
            self.find("arbitre", f"l'arbitre a levé {type(e).__name__}: {e}"[:300])
        for k, v in rec.stats.items():
            self.stats[f"oracle.{k}"] += v
        for msg in rec.errors:
            body = re.sub(r"^\[[^\]]*\] ", "", msg)
            if "mains pas montrées avant la carte suivante" in body and self.g["poker"]["variant"] == "pine" \
                    and self.g["poker"]["discard_at"] == "flop" and "'street': 'flop'" in body:
                # Pineapple à tapis avant la défausse : le moteur montre les mains APRÈS la défausse (une carte jetée
                # ne se montre jamais, SPEC-v3 § 4.2) ; l'arbitre les attend avant le flop : faux positif de l'arbitre
                self.stats["oracle.fp_pine_runout"] += 1
                continue
            m = re.match(r"main (\d+) : tapis de (\d+) après le pot", body)
            if m and int(m.group(2)) in self.quit_hands.get(int(m.group(1)), ()):
                # abandon de tournoi (SPEC § 3.6, n° 21) : la main va au bout, ce qu'elle gagne sort du jeu (removed) ;
                # l'arbitre attend le pot sur le tapis : faux positif de l'arbitre
                self.stats["oracle.fp_abandon"] += 1
                continue
            m = re.match(r"main (\d+) : (meilleure place des éliminés|places des éliminés|le journal classe"
                         r"|éliminés plus tard mais classés)", body)
            if m and int(m.group(1)) in self.quit_hands:
                # un abandon dans la main : l'abandonné est classé au moment du départ (SPEC § 3.6), pas par son tapis
                # au départ de la main ; l'arbitre ne connaît pas l'abandon : faux positif
                self.stats["oracle.fp_abandon_bust"] += 1
                continue
            if "coup d'office « fold » (stand)" in body or "coup d'office « fold » (leave)" in body:
                # « Je me lève » / « Quitter » à son tour : couché, même sans mise à suivre (SPEC § 3.6 : « sinon
                # couchée à son tour ») ; l'arbitre attend « parole » : faux positif de l'arbitre
                self.stats["oracle.fp_stand_fold"] += 1
                continue
            m = re.match(r"main (\d+) : bouton en", body)
            if m and int(m.group(1)) in self.hu_moves:
                body = "[cause : le bouton d'un tête-à-tête change de place ou se rassoit] " + body
            m = re.match(r"main (\d+) : places des éliminés", body)
            if m and int(m.group(1)) in self.reentry_hands:
                body = "[cause : re-entrée, sortis un par un par _new_hand] " + body
            if re.match(r"(main \d+ : )?(le journal classe la place|éliminés plus tard mais classés)", body) \
                    and self.late_tagged and any(st > 0 for st in self.first_seat.values()):
                body = "[cause : inscrit(s) après] " + body
            elif re.match(r"(main \d+ : )?(le journal classe la place|éliminés plus tard mais classés)", body) \
                    and any(f["msg"].startswith("classement : ") for f in self.findings):
                body = "[cause : doublon du classement] " + body
            sig = re.sub(r"\d+", "#", body)[:160]
            if sig in self.seen_sig:
                self.stats["findings.repeat"] += 1
                continue
            self.seen_sig.add(sig)
            self.findings.append({"kind": "arbitre", "msg": body[:500], "seed": self.spec["seed"], "step": self.step})

    def finish_checks(self):
        g, s = self.g, self.g["poker"]
        if g["phase"] != "end":
            return
        if s["format"] != "libre":
            self.stats["tourney.finished"] += 1
            places = {r["gid"]: r["place"] for r in s["ranking"] or []}
            twice = sorted({r["gid"] for r in s["ranking"] or []
                            if [q["gid"] for q in s["ranking"]].count(r["gid"]) > 1})
            if twice:
                self.find("tournoi", f"classement : {len(twice)} joueur(s) deux fois ({twice}) — éliminé qui change de "
                                     "place (pkmove) puis ressort")
            explained = True
            for x, place in self.bust_place.items():
                if x in places and places[x] != place:
                    later = sum(1 for y, st in self.first_seat.items() if st > self.bust_step.get(x, 0) and y in places)
                    why = f"[cause : {later} inscrit(s) après]" if places[x] - place == later and later else \
                        "[cause : doublon du classement]" if twice else "[cause inconnue]"
                    explained = explained and why != "[cause inconnue]"
                    self.find("tournoi", f"journal : {x} sorti {place}e, classement {places[x]}e {why}")
            self.late_tagged = explained
            firsts = [r for r in s["ranking"] if r["place"] == 1]
            alive = [x for x, st in s["people"].items() if st["status"] != "busted" and not st["quit"] and st["stack"]]
            if len(firsts) != 1 and len(alive) == 1:
                self.find("tournoi", f"{len(firsts)} premiers pour un seul joueur en vie")

    def play(self):
        t0 = time.perf_counter()
        with Sim(self.spec["seed"]) as sim:
            t_start = sim.t
            try:
                if not self.setup():
                    return self.record(t0, 0)
            except Exception as e:  # noqa: BLE001
                self.find("exception", f"mise en place : {type(e).__name__}: {e}", tb=traceback.format_exc()[-1500:])
                return self.record(t0, 0)
            g = self.g
            tourney = g["poker"]["format"] != "libre"
            cap = self.max_steps or (self.hands_target * 80 if not tourney else 40_000)
            while g["phase"] == "play":
                self.step += 1
                s = g["poker"]
                if self.step > cap:
                    if tourney:
                        self.find("tournoi", f"tournoi pas fini après {cap} étapes ({s['hand_no']} mains, "
                                             f"{poker._alive_count(s)} en vie)")
                    break
                stalled = s["street"] == "idle" and len(poker._candidates(g, s)) < 2
                self.idle_steps = self.idle_steps + 1 if stalled else 0
                if not tourney and self.idle_steps > 150 and not self.spec.get("v1"):  # personne ne peut plus jouer (ni recharge ni spectateur)
                    poker.finish(g)
                    self.stats["libre.stalled_finish"] += 1
                    break
                if not tourney and self.stats["hands"] >= self.hands_target and s["street"] in ("between", "idle"):
                    poker.finish(g)
                    self.stats["libre.finished"] += 1
                    break
                pre = self.snapshot()
                try:
                    how = self.step_once(sim)
                except REFUSALS:
                    how = "refused"
                except Exception as e:  # noqa: BLE001
                    self.find("exception", f"{type(e).__name__}: {e}", tb=traceback.format_exc()[-1500:])
                    break
                try:
                    self.check(pre, how, sim)
                except Exception as e:  # noqa: BLE001
                    self.find("exception", f"contrôle : {type(e).__name__}: {e}", tb=traceback.format_exc()[-1500:])
                    break
            self.finish_checks()
            self.oracle_done()
            self.stats["sim_seconds"] += round(sim.t - t_start)
        return self.record(t0, self.stats["hands"])

    def record(self, t0, hands):
        return {"seed": self.spec["seed"], "tag": self.spec["tag"], "combo": self.spec["combo"],
                "settings": self.spec["settings"], "n": self.spec["n"], "profiles": self.spec["profiles"],
                "hands": hands, "steps": self.step, "secs": round(time.perf_counter() - t0, 3),
                "stats": dict(self.stats), "findings": self.findings, "engine": ENGINE_SHA,
                "digest": hashlib.sha1(json.dumps([self.g["poker"]["log"] if self.g else None, sorted(self.stats.items())],
                                                  sort_keys=True, default=str).encode()).hexdigest()[:12],
                "oracle": ORACLE_SHA}


def play_game(seed, hands=30, quick=False, priv_every=1, spec=None):
    return Run(spec or make_spec(seed, quick), hands, priv_every).play()


def repro(seed, hands, quick=False, priv=3, preset=None, combo=None, size=None, n=None, set_rate=None, v1=False):
    """Commande qui rejoue exactement la partie (mêmes choix de make_spec, même contrôle de confidentialité)."""
    opt = (" --quick" if quick else "") + (f" --preset {preset}" if preset else "") \
        + (f" --combo {'/'.join(combo)}" if combo else "") + (f" --size {size}" if size else "") \
        + (f" --n {n}" if n else "") + (f" --set-rate {set_rate}" if set_rate else "") + (" --v1" if v1 else "")
    return (f"cd {ROOT} && PYTHONHASHSEED=0 /Users/ludovictrombert/sonos-vendrediparty/.venv/bin/python "
            f"-m tests.poker_bots --seeds {seed}:{seed + 1} --hands {hands} --priv {priv}{opt} --print")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="0:100")
    ap.add_argument("--hands", type=int, default=40)
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--priv", type=int, default=3)
    ap.add_argument("--out")
    ap.add_argument("--print", action="store_true")
    ap.add_argument("--preset")
    ap.add_argument("--combo", help="format/variante/mises/défausse, ex. libre/pine/fl/flop")
    ap.add_argument("--size", type=int)
    ap.add_argument("--n", type=int)
    ap.add_argument("--set-rate", type=float)
    ap.add_argument("--v1", action="store_true", help="rejoue la 1re série (sans choix d'avance ni fin des tables à l'arrêt)")
    a = ap.parse_args(argv)
    lo, hi = map(int, a.seeds.split(":"))
    combo = tuple(a.combo.split("/")) if a.combo else None
    out = open(a.out, "a", encoding="utf-8") if a.out else None
    for seed in range(lo, hi):
        spec = make_spec(seed, a.quick, preset=a.preset, combo=combo, size=a.size, n=a.n)
        if a.set_rate:
            spec["set_rate"] = a.set_rate
        if a.v1:
            spec["v1"] = True
        rec = Run(spec, a.hands, a.priv).play()
        rec["repro"] = repro(seed, a.hands, a.quick, a.priv, a.preset, combo, a.size, a.n, a.set_rate, a.v1)
        if out:
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            out.flush()
        if a.print or rec["findings"]:
            print(json.dumps({k: rec[k] for k in ("seed", "tag", "combo", "hands", "secs", "findings")},
                             ensure_ascii=False, indent=1 if a.print else None), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

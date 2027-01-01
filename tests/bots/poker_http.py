"""Poker : de vrais bots qui jouent par le réseau, en même temps, contre un serveur Party local.

Chaque bot est un fil avec son propre client httpx ; il lit la partie chaque seconde (comme un téléphone) et joue à son
tour. Un « directeur » par table fait arriver, lever, revenir, partir des bots, rattache une place à un nouvel appareil,
rejoue de vieux jetons et des doubles touches, et envoie des requêtes fausses. Une table = une salle + un poker lancé
depuis la salle (POST /api/games type room, join, launch, pkset, start), comme sur les téléphones.

Vérifié en continu :
  - jamais de 5xx ni de trace Python dans le journal du serveur ; toute réponse refusée = 4xx avec un message en clair ;
  - jamais de table bloquée (rien ne bouge pendant `--stall` secondes en pleine partie) ;
  - jetons conservés : dans chaque vue (tapis de la main + pot constants pendant la main), dans l'état du serveur
    (session.json : tapis + mises + retirés = jetons donnés) et au classement final (partie libre : somme des nets = 0) ;
  - aucune vue ne montre la carte d'un autre avant qu'elle soit montrée (mains couchées et jetées comprises, journal
    des mains précédentes compris) ;
  - abattages recalculés par un évaluateur indépendant (gagnants, parts, catégorie, « deux brelans » = Full) ;
  - le temps laissé aux cartes : jamais une carte du tableau ni une donne avant la fin de ce que l'écran joue.

Le serveur tourne avec une horloge du poker accélérée (`--speed`, 3 par défaut : 1 s réelle = 3 s de partie) pour
jouer beaucoup de mains ; `--speed 1` = temps réel. Rien dans le code de l'app n'est modifié : le lanceur remplace
seulement, dans le processus du serveur, `app.poker._now` (horloge) et l'aléa passé à `seat_room`, `start` et
`_new_hand` (graine).

    .venv/bin/python -m tests.bots.poker_http --out <dossier> [--speed 3] [--parallel 7] [--only 5,7,9] [--quick]
                                              [--seed N]

Graine (`--seed`, tirée au hasard et écrite dans le journal si absente, rappelée dans chaque écart) : elle fixe le
paquet et le bouton de chaque main de chaque table (dérivés de la graine, de l'animateur de la table et du numéro de la
main : indépendants des autres tables) et tous les choix des bots et du directeur. Rejouer une table :
`--seed N --names <réglage> --only <taille> --parallel 1`. Les fils restent en temps réel : un levé ou un abandon qui
tombe une seconde plus tôt peut encore faire diverger la suite ; l'écart de jetons garde donc aussi le journal de la
main.
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import uuid
from collections import Counter, defaultdict
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
CARD_RE = re.compile(r"^(10|[2-9JQKA])[CDHS]$")
UA = {"User-Agent": "Mozilla/5.0 (Macintosh) poker-bots"}
IN_HAND = ("preflop", "flop", "turn", "river", "discard", "showdown")
# copie de TEMPO (app/poker.py) : ce que l'écran doit avoir le temps de jouer
LAG, STREET_GAP = 1.0, 1.0
TEMPO_FLOP_RUNOUT, TEMPO_STREET, TEMPO_HOLD = 1.66, 0.60, 0.90


def reveal(n):
    return n * min(0.75, max(0.32, 2.6 / n)) if n else 0.0
NAMES = ["Léa", "Hugo", "Inès", "Noah", "Jade", "Louis", "Chloé", "Adam", "Zoé", "Jules", "Emma", "Sacha", "Lina",
         "Tom", "Nina", "Théo", "Alice", "Nils", "Maya", "Gabin", "Rose", "Malo"]


# ───────────────────────────── évaluateur indépendant ─────────────────────────────
VAL = {r: i for i, r in enumerate(("2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A"), 2)}


def _v(c):
    return VAL[c[:-1]]


def eval5(cards):
    vals = sorted((_v(c) for c in cards), reverse=True)
    cnt = Counter(vals)
    groups = sorted(cnt.items(), key=lambda kv: (kv[1], kv[0]), reverse=True)
    shape = [n for _, n in groups]
    flush = len({c[-1] for c in cards}) == 1
    uniq = sorted(set(vals), reverse=True)
    top = 0
    if len(uniq) == 5:
        if uniq[0] - uniq[4] == 4:
            top = uniq[0]
        elif uniq == [14, 5, 4, 3, 2]:
            top = 5
    if top and flush:
        return (8, top)
    if shape[0] == 4:
        return (7,) + tuple(v for v, _ in groups)
    if shape == [3, 2]:
        return (6,) + tuple(v for v, _ in groups)
    if flush:
        return (5,) + tuple(vals)
    if top:
        return (4, top)
    if shape[0] == 3:
        return (3,) + tuple(v for v, _ in groups)
    if shape == [2, 2, 1]:
        return (2,) + tuple(v for v, _ in groups)
    if shape[0] == 2:
        return (1,) + tuple(v for v, _ in groups)
    return (0,) + tuple(vals)


def best(hole, board, variant):
    if variant == "plo":
        return max(eval5(list(h) + list(b)) for h in itertools.combinations(hole, 2)
                   for b in itertools.combinations(board, 3))
    if len(hole) == 3:
        return max(best(list(p), board, "nlhe") for p in itertools.combinations(hole, 2))
    return max(eval5(list(f)) for f in itertools.combinations(list(hole) + list(board), 5))


def trips2(hole, board):
    vals = [_v(c) for c in list(hole) + list(board)]
    return sum(1 for v in set(vals) if vals.count(v) >= 3) >= 2


def cat_of(key):
    return 9 if key[0] == 8 and key[1] == 14 else key[0]


# ───────────────────────────── relevés ─────────────────────────────
class Stats:
    def __init__(self):
        self.lock = threading.Lock()
        self.c = Counter()
        self.status = Counter()
        self.refusals = Counter()
        self.findings = {}
        self.lat = []
        self.hands = Counter()
        self.moments = Counter()
        self.cats = Counter()
        self.tempo = defaultdict(list)
        self.games = []

    def inc(self, k, n=1):
        with self.lock:
            self.c[k] += n

    def req(self, action, code, dt):
        with self.lock:
            self.status[(action, code)] += 1
            self.lat.append(dt)

    def refusal(self, action, code, msg):
        with self.lock:
            self.refusals[(action, code, msg)] += 1

    def finding(self, side, severity, summary, repro, key=None):
        key = key or summary
        with self.lock:
            f = self.findings.get(key)
            if f:
                f["count"] += 1
                if len(f["more"]) < 3 and repro != f["repro"]:
                    f["more"].append(repro)
            else:
                self.findings[key] = {"side": side, "severity": severity, "summary": summary, "repro": repro,
                                      "count": 1, "more": [], "seed": SEED}
                print(f"  !! [{severity}] {summary} (--seed {SEED}) :: {repro[:4000]}", flush=True)


STATS = Stats()
SEED = 0  # --seed : paquet (serveur) et choix des bots / du directeur ; posé par main()


def detail_of(r):
    try:
        d = r.json().get("detail")
    except ValueError:
        return None, None
    if isinstance(d, dict):
        return d.get("message"), d.get("code")
    return d, None


class NoAnswer:
    """Réponse absente (erreur réseau, déjà relevée) : se lit comme un refus."""
    status_code, text = 0, ""

    def json(self):
        return {}


class Net:
    """Un appareil : son propre client httpx (connexions à lui)."""

    def __init__(self, base):
        self.c = httpx.Client(base_url=base, timeout=20, headers=UA)

    def get(self, code, gid):
        t = time.time()
        try:
            r = self.c.get(f"/api/games/{code}", params={"guest_id": gid})
        except httpx.HTTPError as e:
            STATS.inc("erreurs_reseau")
            STATS.finding("serveur", "important", "Lecture de la partie sans réponse (réseau)", f"GET {code} : {e!r}",
                          key="net-get")
            return None
        STATS.req("GET", r.status_code, time.time() - t)
        if r.status_code >= 500:
            STATS.finding("serveur", "bloquant", f"{r.status_code} à la lecture de la partie",
                          f"GET /api/games/{code}?guest_id={gid} -> {r.text[:300]}", key=f"5xx-GET")
        return r

    def post(self, code, body, tag=""):
        t = time.time()
        try:
            r = self.c.post(f"/api/games/{code}", json=body)
        except httpx.HTTPError as e:
            STATS.inc("erreurs_reseau")
            STATS.finding("serveur", "important", "Action sans réponse (réseau)", f"POST {code} {body} : {e!r}",
                          key="net-post")
            return NoAnswer()
        a = body.get("action", "?")
        STATS.req(a, r.status_code, time.time() - t)
        if r.status_code >= 500:
            STATS.finding("serveur", "bloquant", f"{r.status_code} sur « {a} »{(' (' + tag + ')') if tag else ''}",
                          f"POST /api/games/{code} {json.dumps(body, ensure_ascii=False)} -> {r.text[:300]}",
                          key=f"5xx-{a}-{tag}")
        elif r.status_code >= 400:
            msg, _ = detail_of(r)
            STATS.refusal(f"{a} [{tag}]" if tag else a, r.status_code, msg if isinstance(msg, str) else repr(msg))
            if tag in ("assis", "offre") and msg == "Tu es déjà assis":
                STATS.finding("bot", "mineur", "Bot : s'assied alors qu'il l'est déjà (vue en retard ?)",
                              f"POST {json.dumps(body, ensure_ascii=False)}", key="deja-assis")
            if not isinstance(msg, str) or not msg.strip() or "Traceback" in msg or "Internal" in msg:
                STATS.finding("serveur", "mineur", f"Refus sans message clair sur « {a} »",
                              f"POST {json.dumps(body, ensure_ascii=False)} -> {r.status_code} {r.text[:200]}",
                              key=f"nomsg-{a}")
        return r


def cards_in(node, out):
    """Toutes les cartes (identifiants « 10H », « AS »…) d'un morceau de vue."""
    if isinstance(node, dict):
        if "id" in node and "suit" in node and isinstance(node["id"], str):
            out.add(node["id"])
        for v in node.values():
            cards_in(v, out)
    elif isinstance(node, list):
        for v in node:
            cards_in(v, out)
    elif isinstance(node, str) and CARD_RE.match(node):
        out.add(node)
    return out


# ───────────────────────────── bot ─────────────────────────────
STYLES = {  # (couché, suivre/parole, relance, tapis) face à une mise
    "prudent": (0.45, 0.45, 0.08, 0.02),
    "calleur": (0.15, 0.75, 0.08, 0.02),
    "agressif": (0.20, 0.40, 0.30, 0.10),
    "lent": (0.30, 0.55, 0.12, 0.03),
    "avance": (0.30, 0.55, 0.12, 0.03),
    "fou": (0.10, 0.35, 0.30, 0.25),
}


class Bot(threading.Thread):
    def __init__(self, table, name, style, host=False):
        super().__init__(daemon=True)
        self.t, self.name, self.style, self.host = table, name, style, host
        self.gid = f"pkbot-{uuid.uuid4().hex[:12]}"
        self.net = Net(table.base)
        self.rng = random.Random(f"{SEED}:{table.label}:{name}")  # choix du bot rejoués par --seed
        self.last = None
        self.pid = None
        self.gone = False
        self.offline = False      # téléphone éteint : ne lit plus
        self.want_seat = True     # s'assied dès qu'il peut
        self.keep_away = False    # levé exprès (« Je me lève ») : ne revient pas tout seul
        self.act_after = None
        self.stop = threading.Event()
        self.sat_choice = ""
        self.last_token = None

    def post(self, body, tag=""):
        return self.net.post(self.t.child, {"guest_id": self.gid, **body}, tag)

    def run(self):
        while not self.stop.is_set() and not self.t.done.is_set():
            if self.offline or self.gone:
                time.sleep(0.3)
                continue
            r = self.net.get(self.t.child, self.gid)
            if r is not None and r.status_code == 200:
                v = r.json()
                self.last = v
                try:
                    self.t.observe(self, v)
                    self.play(v)
                except Exception:
                    STATS.finding("bot", "mineur", "Exception dans un bot (banc)", traceback.format_exc()[-600:],
                                  key="bot-exc-" + traceback.format_exc().splitlines()[-1][:80])
            elif r is not None and r.status_code == 404:
                if self.t.ending:
                    break
            time.sleep(self.rng.uniform(0.8, 1.2))

    # ---- jeu ----
    def play(self, v):
        if v.get("phase") != "play":
            return
        pk = v["poker"]
        me = pk.get("me") or {}
        seat = next((s for s in pk["seats"] if s.get("me")), None)
        if seat:
            self.pid = seat["pid"]
        elif isinstance(v.get("me"), str):
            self.pid = v["me"]
        tok = pk["token"]
        if me.get("offer"):
            r = self.post({"action": "pksit", "amount": me["offer"]["seat"], "target": self.sat_choice}, "offre")
            if r.status_code == 409:
                msg = detail_of(r)[0]
                STATS.finding("serveur", "important", f"Place proposée (liste d'attente) à qui ne peut pas s'asseoir : {msg}",
                              f"{self.t.label} : {self.name} reçoit l'offre du siège {me['offer']['seat']} "
                              f"({me['offer']['secs_left']} s), pksit -> 409 {msg}", key=f"offer-{msg}")
            return
        if me.get("seat") is None:
            if self.want_seat and not self.keep_away:
                free = [s["seat"] for s in pk["seats"] if s.get("empty")]
                if me.get("can_sit") and free:
                    r = self.post({"action": "pksit", "amount": self.rng.choice(free), "target": self.sat_choice}, "assis")
                    if r.status_code == 200:
                        STATS.inc("assis_en_cours")
                    elif r.status_code == 409:
                        msg = detail_of(r)[0]
                        if msg not in ("Cette place est prise", "Cette place est proposée à la liste d'attente"):
                            self.sit_refused = getattr(self, "sit_refused", 0) + 1
                            STATS.finding("serveur", "mineur", f"« Tu peux t'asseoir » affiché mais refusé : {msg}",
                                          f"{self.t.label} : {self.name} can_sit=true, pksit -> 409 {msg}",
                                          key=f"cansit-{msg}")
                            if self.sit_refused >= 3:
                                self.want_seat = False
                elif me.get("can_wait") and not me.get("waitlist_rank") and self.rng.random() < 0.5:
                    if self.post({"action": "pkwait", "target": "on"}, "attente").status_code == 200:
                        STATS.inc("liste_attente")
            return
        if seat and seat.get("away") and not self.keep_away:
            self.post({"action": "back"}, "je reviens")
            STATS.inc("je_reviens")
            return
        if me.get("return_choice") == "ask":
            self.post({"action": "pkreturn", "target": self.rng.choice(["post", "wait"])}, "retour")
        if me.get("can_rebuy") and seat and seat["stack"] < pk["table"]["start_stack"] / 2 and self.rng.random() < 0.6:
            if self.post({"action": "pkrebuy"}, "recharge").status_code == 200:
                STATS.inc("recharges")
        d = me.get("discard")
        if d and not d.get("done"):
            c = d.get("suggested") if self.rng.random() < 0.6 else self.rng.choice([h["id"] for h in me["hole"]])
            if self.post({"action": "pkdiscard", "target": c, "guess": tok}, "défausse").status_code == 200:
                STATS.inc("defausses")
            return
        if me.get("my_turn"):
            self.turn(v, pk, me, tok)
        else:
            self.act_after = None
            opts = me.get("ahead_options") or []
            if opts and not me.get("ahead") and self.style == "avance" and self.rng.random() < 0.35:
                o = self.rng.choice(opts)
                r = self.post({"action": "pkahead", "target": o["kind"], "amount": me["to_call"], "guess": tok}, "avance")
                if r is not None and r.status_code == 200:
                    STATS.inc("avances")
            if pk["street"] == "between" and me.get("can_show") and self.rng.random() < 0.08:
                if self.post({"action": "pkshow"}, "montrer").status_code == 200:
                    STATS.inc("montrees_volontaires")
                    with self.t.lock:
                        self.t.shows[pk["hand_no"]].add(self.gid)
            if me.get("can_clock") and self.rng.random() < 0.3:
                if self.post({"action": "pkclock"}, "pendule").status_code == 200:
                    STATS.inc("pendules")
            if me.get("can_skip") and self.rng.random() < 0.3:
                if self.post({"action": "pkskip", "guess": tok}, "passer").status_code == 200:
                    STATS.inc("skips")

    def turn(self, v, pk, me, tok):
        t = pk["table"]
        if self.style == "lent" and self.act_after is None:
            limit = (t["think"] + (pk["turn"] or {}).get("bank_left", 0)) / self.t.speed if t["think"] else 0
            if limit and self.rng.random() < 0.15:
                self.act_after = time.time() + limit + 3  # dépasse le temps de parole : le serveur joue pour lui
                STATS.inc("depassements_voulus")
            elif self.rng.random() < 0.4:
                self.act_after = time.time() + self.rng.uniform(2, 5)
            else:
                self.act_after = 0
        if self.act_after and time.time() < self.act_after:
            return
        self.act_after = None
        body = self.choose(pk, me, tok)
        # vieux jeton : refus propre « La table a changé », puis le vrai coup
        if self.rng.random() < 0.04:
            deal, act = tok.split(":")
            old = f"{deal}:{int(act) - 1}" if self.rng.random() < 0.7 else (self.last_token or "00000000:0")
            r = self.post({**body, "guess": old}, "vieux jeton")
            STATS.inc("vieux_jetons")
            if r is not None and r.status_code == 200 and old != tok:
                STATS.finding("serveur", "bloquant", "Coup accepté avec un vieux jeton",
                              f"{body['action']} jeton {old} (actuel {tok}) -> 200")
            elif r is not None and r.status_code == 409 and detail_of(r)[1] != "stale":
                STATS.finding("serveur", "mineur", "Vieux jeton refusé sans le code « stale »",
                              f"{body['action']} jeton {old} -> {r.text[:200]}", key="stale-code")
        self.last_token = tok
        if self.rng.random() < 0.06:  # double touche : deux appareils… non, deux doigts, en même temps
            out = [None, None]
            nets = [self.net, Net(self.t.base)]

            def tap(i):
                out[i] = nets[i].post(self.t.child, {"guest_id": self.gid, **body}, "double touche")
            th = [threading.Thread(target=tap, args=(i,)) for i in range(2)]
            [x.start() for x in th]
            [x.join() for x in th]
            nets[1].c.close()
            codes = sorted(r.status_code for r in out if r is not None)
            STATS.inc("doubles_touches")
            STATS.inc(f"double_touche_{'-'.join(map(str, codes))}")
            if codes == [200, 200]:
                STATS.finding("serveur", "bloquant", "Double touche jouée deux fois",
                              f"{json.dumps(body, ensure_ascii=False)} deux fois en même temps -> 200 et 200")
            return
        r = self.post(body, "coup")
        if r is not None and r.status_code == 200:
            STATS.inc("coups")
            STATS.inc(f"coup_{body['action']}")
        elif r is not None and r.status_code == 409:
            STATS.inc("coups_refuses")
            msg = detail_of(r)[0]
            if body["action"] == "pkbet" and msg and "stale" not in str(detail_of(r)[1]):
                STATS.finding("serveur", "important", "Mise proposée par la vue refusée par le serveur",
                              f"{json.dumps(body)} min_to={me.get('min_to')} max_to={me.get('max_to')} -> {msg}",
                              key="bet-refused-" + str(msg)[:40])

    def choose(self, pk, me, tok):
        tc = me.get("to_call", 0)
        f, c, rz, ai = STYLES[self.style]
        lvl = (pk["table"].get("level") or {}).get("n", 0) or 0
        if pk["table"]["format"] != "libre":
            ai += 0.03 * lvl
            f = max(0.05, f - 0.02 * lvl)
        x = self.rng.random()
        raise_ = me.get("can_raise") and x > f + c
        if raise_:
            presets = me.get("presets") or []
            allins = [p for p in presets if p.get("allin")]
            if x > 1 - ai and (allins or me.get("max_to")):
                to = allins[0]["to"] if allins else me["max_to"]
            elif presets and self.rng.random() < 0.7:
                to = self.rng.choice(presets)["to"]
            else:
                u = pk["table"]["unit"]
                lo, hi = me["min_to"], me["max_to"]
                to = lo if lo == hi else min(hi, max(lo, (self.rng.randint(lo, hi) // u) * u))
            return {"action": "pkbet", "amount": to, "guess": tok}
        if not tc:
            if self.rng.random() < 0.01:
                return {"action": "pkfold", "guess": tok}  # se coucher sans rien à suivre : permis
            return {"action": "pkcheck", "guess": tok}
        if x < f:
            return {"action": "pkfold", "guess": tok}
        return {"action": "pkcall", "guess": tok}


# ───────────────────────────── table ─────────────────────────────
class Table:
    def __init__(self, base, speed, n, spec, data_dir, stall, out):
        self.base, self.speed, self.n, self.spec = base, speed, n, spec
        self.label = f"{n} bots · {spec['name']}"
        self.stall = stall
        self.out = out
        self.lock = threading.Lock()
        self.done = threading.Event()
        self.ending = False
        self.bots: list[Bot] = []
        self.room = self.child = None
        self.holes = defaultdict(lambda: defaultdict(set))   # main -> gid -> cartes vues dans SA vue
        self.public = defaultdict(set)                       # main -> cartes montrées / tableau
        self.pending = defaultdict(list)                     # main -> vues à contrôler
        self.chips_base = {}
        self.results = {}
        self.finalized = set()
        self.logs = {}
        self.variant = {}
        self.unit = {}
        self.hand_log = {}
        self.shows = defaultdict(set)   # main -> gid qui a touché « Montrer »
        self.progress = (None, time.time())
        self.max_hand = 0
        self.events = []
        self.blocked = 0
        self.attach_checks = []
        self.quit_tourney = False
        self.rng = random.Random(f"{SEED}:{self.label}")  # choix du directeur rejoués par --seed

    def ev(self, text):
        self.events.append(f"{time.strftime('%H:%M:%S')} m{self.max_hand} {text}")

    # ---- observation d'une vue ----
    def observe(self, bot, v):
        pk = v.get("poker")
        if not pk:
            return
        with self.lock:
            h, street = pk["hand_no"], pk["street"]
            sig = (v.get("phase"), h, pk["token"], street, pk["seq"])
            if sig != self.progress[0]:
                self.progress = (sig, time.time())
            self.max_hand = max(self.max_hand, h)
            self.variant[h] = pk["table"]["variant"]
            self.unit[h] = pk["table"]["unit"]
            me = pk.get("me") or {}
            hole = {c["id"] for c in me.get("hole") or []}
            if hole and street != "idle":
                self.holes[h][bot.gid] |= hole
            pub = self.public[h]
            pub |= {c["id"] for c in pk["board"]}
            for s in pk["seats"]:
                if s.get("shown"):
                    pub |= {c["id"] for c in s["shown"]}
            res = pk.get("results")
            if res and res.get("hand_no") == h:
                for x in res.get("shown") or []:
                    pub |= {c["id"] for c in x["cards"]}
                if h not in self.results:
                    self.results[h] = json.loads(json.dumps(res))
                    self.results[h]["_board"] = [c["id"] for c in pk["board"]]
                    self.results[h]["_seats"] = {s["seat"]: s.get("pid") for s in pk["seats"] if not s.get("empty")}
            if street == "between":
                self.logs[h] = pk["log"]
            if h >= 1:
                self.logs.setdefault(f"any{h}", pk["log"])
            self._queue_privacy(bot, v, pk, h, hole)
            if v.get("phase") == "play":
                self._chips(pk, h, street)
            for old in [x for x in list(self.pending) if x <= h - 2 and x not in self.finalized]:
                self._finalize(old)

    def _queue_privacy(self, bot, v, pk, h, hole):
        allowed = {c["id"] for c in pk["board"]} | hole
        for s in pk["seats"]:
            if s.get("shown"):
                allowed |= {c["id"] for c in s["shown"]}
        res = pk.get("results")
        if res:
            for x in res.get("shown") or []:
                allowed |= {c["id"] for c in x["cards"]}
        body = {k: w for k, w in v.items() if k != "poker"}
        body["poker"] = {k: w for k, w in pk.items() if k != "log"}
        seen = cards_in(body, set())
        bylog, cur = defaultdict(dict), None
        for e in pk["log"]:
            if e.get("k") == "hand":
                cur = e.get("hand_no")
            if cur is not None:
                for c in cards_in(e, set()):
                    bylog[cur][c] = {k: w for k, w in e.items() if k in ("n", "k", "seat", "street", "cards", "by")}
                self.hand_log.setdefault(cur, {})[e["n"]] = {k: w for k, w in e.items()
                                                             if k in ("n", "k", "seat", "cards", "by", "street")}
        winners_no_show = []
        if res and res.get("hand_no") == h and not res.get("uncontested"):
            shown_seats = {x["seat"] for x in res.get("shown") or []}
            for p in res.get("pots") or []:
                for w in p.get("winners") or []:
                    if w.get("label") and w["seat"] not in shown_seats:
                        winners_no_show.append(w)
        if winners_no_show:
            STATS.finding("serveur", "bloquant", "Nom de la main d'un gagnant non montré visible",
                          f"{self.label} main {h} : {winners_no_show}")
        self.pending[h].append((bot.gid, bot.name, pk["street"], seen - allowed, dict(bylog), allowed))

    def _finalize(self, h):
        self.finalized.add(h)
        holes = self.holes.get(h, {})
        owner = {c: g for g, cs in holes.items() for c in cs}
        for gid, name, street, extra, bylog, allowed in self.pending.pop(h, []):
            STATS.inc("vues_controlees")
            for c in extra:
                o = owner.get(c)
                if o and o != gid:
                    STATS.finding("serveur", "bloquant", "Carte d'un autre joueur visible avant d'être montrée",
                                  f"{self.label} main {h} ({street}) : {name} voit {c} de {self._name(o)}",
                                  key=f"leak-{self.label}-{h}-{c}")
                elif not o:
                    STATS.inc("cartes_inconnues_vues")
                    STATS.finding("serveur", "important", "Carte hors du tableau et hors des mains visible",
                                  f"{self.label} main {h} ({street}) : {name} voit {c}", key=f"unk-{self.label}-{h}-{c}")
            for hh, ent in bylog.items():
                cs = set(ent)
                if hh == h:
                    bad = cs - allowed - self.public.get(hh, set())  # « idle » : plus de résultats, journal gardé
                else:
                    bad = cs - self.public.get(hh, set()) - self.holes.get(hh, {}).get(gid, set())
                own = {c: g for g, x in self.holes.get(hh, {}).items() for c in x}
                for c in bad:
                    if own.get(c) and own[c] != gid and own[c] in self.shows.get(hh, ()):
                        STATS.inc("cartes_montrees_volontairement_vues_au_journal")
                    elif own.get(c) and own[c] != gid:
                        STATS.finding("serveur", "bloquant", "Journal : carte jamais montrée d'un autre joueur",
                                      f"{self.label} vue de la main {h}, journal de la main {hh} : {name} voit {c} "
                                      f"de {self._name(own[c])} dans {ent[c]} ; montrées de la main {hh} (vues) : "
                                      f"{sorted(self.public.get(hh, set()))} ; « Montrer » touché par "
                                      f"{[self._name(x) for x in self.shows.get(hh, ())]} ; évènements "
                                      f"{[e for e in self.events if f' m{hh} ' in e or f' m{hh + 1} ' in e]} ; journal "
                                      f"{sorted(self.hand_log.get(hh, {}).items())}",
                                      key=f"logleak-{self.label}-{hh}-{c}")
        self._check_result(h)
        self._check_tempo(h)

    def _name(self, gid):
        return next((b.name for b in self.bots if b.gid == gid), gid)

    # ---- jetons dans la vue ----
    def _chips(self, pk, h, street):
        seats = {s["pid"]: s for s in pk["seats"] if not s.get("empty")}
        pot = pk["pot_total"] if street in IN_HAND else 0
        base = self.chips_base.get(h)
        if base is None:
            self.chips_base[h] = (set(seats), sum(s["stack"] for s in seats.values()) + pot,
                                  {p: s["rebuys"] for p, s in seats.items()}, street)
            return
        pids, total, rebuys, st0 = base
        if not pids <= set(seats):
            return
        if any(seats[p]["rebuys"] != rebuys[p] for p in pids):
            self.chips_base[h] = (set(seats), sum(s["stack"] for s in seats.values()) + pot,
                                  {p: s["rebuys"] for p, s in seats.items()}, street)
            return
        now = sum(seats[p]["stack"] for p in pids) + pot
        STATS.inc("controles_jetons_vue")
        if now != total:
            STATS.finding("serveur", "bloquant", "Jetons non conservés pendant une main (vue)",
                          f"{self.label} main {h} : {total} ({st0}) puis {now} ({street}) ; "
                          f"tapis {[(seats[p]['name'], seats[p]['stack']) for p in pids]} pot {pot} ; journal "
                          f"{[{k: v for k, v in e.items() if k != 't'} for e in self._hand_entries(pk['log'])]}",
                          key=f"chips-{self.label}-{h}")

    @staticmethod
    def _hand_entries(log):
        """Entrées de la main en cours (depuis son « hand ») : de quoi rejouer l'écart sans la graine."""
        i = max((j for j, e in enumerate(log) if e["k"] == "hand"), default=0)
        return log[i:]

    # ---- abattage recalculé ----
    def _check_result(self, h):
        res = self.results.get(h)
        if not res:
            return
        STATS.hands[self.spec["name"]] += 1
        board = res["_board"]
        variant = self.variant.get(h, "nlhe")
        pots = res.get("pots") or []
        STATS.inc("mains_jouees")
        if res.get("uncontested"):
            STATS.moments["sans_abattage"] += 1
        else:
            STATS.moments["abattages"] += 1
        if len(pots) > 1:
            STATS.moments["pots_annexes"] += 1
        for m in res.get("moments") or []:
            STATS.moments[m["k"]] += 1
        tempo = res.get("tempo") or {}
        if tempo:
            STATS.tempo["pause_s"].append(tempo.get("pause", 0) / 1000)
            STATS.tempo["choreo_s"].append(tempo.get("ms", 0) / 1000)
        shown = {x["seat"]: [c["id"] for c in x["cards"]] for x in res.get("shown") or []}
        for x in res.get("shown") or []:
            if x.get("trips2"):
                STATS.moments["deux_brelans"] += 1
                if "Full" not in (x.get("label") or ""):
                    STATS.finding("serveur", "important", "« Deux brelans » pas nommé Full",
                                  f"{self.label} main {h} : {x}")
        if res.get("uncontested") or len(board) < 5:
            for p in pots:
                if sum(w["amount"] for w in p["winners"]) != p["amount"]:
                    STATS.finding("serveur", "bloquant", "Parts d'un pot ≠ pot", f"{self.label} main {h} : {p}")
            return
        keys = {seat: best(c, board, variant) for seat, c in shown.items()}
        for seat, c in shown.items():
            x = next(y for y in res["shown"] if y["seat"] == seat)
            if x.get("cat") is not None and x["cat"] != cat_of(keys[seat]):
                STATS.finding("serveur", "bloquant", "Catégorie de main fausse à l'abattage",
                              f"{self.label} main {h} : siège {seat} {c} tableau {board} -> serveur {x['cat']} "
                              f"({x.get('label')}), recalcul {cat_of(keys[seat])}")
            if variant != "plo" and len(c) == 2 and bool(x.get("trips2")) != (trips2(c, board) and keys[seat][0] == 6):
                STATS.finding("serveur", "important", "« Deux brelans » mal repéré",
                              f"{self.label} main {h} : {c} + {board} -> serveur {x.get('trips2')}")
            if keys[seat][0] == 6 and trips2(c, board) and variant != "plo":
                STATS.moments["deux_brelans_recalcul"] += 1
            STATS.cats[cat_of(keys[seat])] += 1
        holes = self.holes.get(h, {})
        by_pid = {b.pid: b.gid for b in self.bots if b.pid}
        seat_gid = {seat: by_pid.get(pid) for seat, pid in res["_seats"].items()}
        for p in pots:
            elig = [s for s in p["seats"] if s in keys]
            if not elig:
                STATS.finding("serveur", "important", "Pot d'abattage sans main montrée", f"{self.label} main {h} : {p}")
                continue
            top = max(keys[s] for s in elig)
            want = sorted(s for s in elig if keys[s] == top)
            got = sorted(w["seat"] for w in p["winners"])
            STATS.inc("pots_verifies")
            if want != got:
                STATS.finding("serveur", "bloquant", "Mauvais gagnant d'un pot",
                              f"{self.label} main {h} ({variant}) tableau {board} pot {p['amount']} éligibles "
                              f"{ {s: shown.get(s) for s in p['seats']} } -> serveur {got}, recalcul {want}")
            amounts = [w["amount"] for w in p["winners"]]
            if sum(amounts) != p["amount"] or (amounts and max(amounts) - min(amounts) > self.unit.get(h, 5)):
                STATS.finding("serveur", "bloquant", "Partage d'un pot faux", f"{self.label} main {h} : {p}")
            for s in p["seats"]:  # main jetée à l'abattage : jamais meilleure que le gagnant
                if s in keys:
                    continue
                g = seat_gid.get(s)
                c = holes.get(g)
                if c and len(c) in (2, 4):
                    if best(sorted(c), board, variant) >= top:
                        STATS.finding("serveur", "bloquant", "Main jetée à l'abattage meilleure que le gagnant",
                                      f"{self.label} main {h} : siège {s} {sorted(c)} tableau {board}")
                    STATS.inc("mains_jetees_verifiees")

    # ---- temps laissé aux cartes ----
    def _check_tempo(self, h):
        log = self.logs.get(h + 1) or self.logs.get(f"any{h + 1}")
        res = self.results.get(h)
        if not log:
            return
        cur, evs = None, defaultdict(list)
        for e in log:
            if e.get("k") == "hand":
                cur = e.get("hand_no")
            if cur is not None:
                evs[cur].append(e)
        this, nxt = evs.get(h), evs.get(h + 1)
        if this:
            prev, shows = None, 0
            for e in this:
                if e["k"] in ("collect", "board", "show"):
                    if e["k"] == "board" and prev is not None:
                        gap = prev["age"] - e["age"]
                        if prev["k"] == "board":  # passage à tapis : la carte d'avant a eu son temps
                            need = (TEMPO_FLOP_RUNOUT if prev.get("street") == "flop" else TEMPO_STREET) + TEMPO_HOLD
                            STATS.tempo["deroule_s"].append(gap)
                        elif prev["k"] == "show":  # mains retournées une à une, puis le temps de lire qui mène
                            need = reveal(shows) + TEMPO_HOLD
                            STATS.tempo["apres_mains_montrees_s"].append(gap)
                        else:
                            need = STREET_GAP
                            STATS.tempo["rue_s"].append(gap)
                        if gap < need - 0.15:
                            STATS.finding("serveur", "important", "Carte du tableau retournée trop tôt",
                                          f"{self.label} main {h} : {prev['k']} puis {e.get('street')} après {gap:.2f} s "
                                          f"de partie pour {need:.2f} s", key=f"tempo-rue-{self.label}-{prev['k']}")
                    shows = shows + 1 if e["k"] == "show" else 0
                    prev = e
        if this and nxt and res and res.get("tempo"):
            end = [e for e in this if e["k"] in ("award",)]
            start = [e for e in nxt if e["k"] == "hand"]
            if end and start:
                gap = end[-1]["age"] - start[0]["age"]
                need = LAG + res["tempo"]["ms"] / 1000
                STATS.tempo["entre_mains_s"].append(gap)
                STATS.inc("pauses_verifiees")
                if gap < need - 0.15:
                    STATS.finding("serveur", "important", "Main suivante donnée avant la fin de l'animation",
                                  f"{self.label} main {h} -> {h + 1} : {gap:.2f} s pour {need:.2f} s d'animation",
                                  key=f"tempo-main-{self.label}")

    def final_checks(self):
        with self.lock:
            for h in sorted(list(self.pending)):
                if h not in self.finalized:
                    self._finalize(h)


# ───────────────────────────── scénario d'une table ─────────────────────────────
class Director:
    def __init__(self, table: Table, target_hands: int):
        self.t = table
        self.target = target_hands
        self.host: Bot | None = None
        self.done_events = set()
        self.names = iter(self.name_pool())

    def name_pool(self):
        pool = NAMES[:]
        self.t.rng.shuffle(pool)
        for i in itertools.count(1):
            for n in pool:
                yield f"{n}{i}" if i > 1 else n

    def new_bot(self, style=None, host=False):
        b = Bot(self.t, next(self.names), style or self.t.rng.choice(self.t.spec.get("styles") or list(STYLES)), host)
        self.t.bots.append(b)
        return b

    def hv(self):
        return self.host.last if self.host else None

    def pk(self):
        v = self.hv()
        return v["poker"] if v else None

    def wait(self, cond, secs, step=0.5):
        end = time.time() + secs
        while time.time() < end:
            try:
                if cond():
                    return True
            except (KeyError, TypeError, IndexError):
                pass
            time.sleep(step)
        return False

    def host_post(self, body, tag=""):
        return self.host.post(body, tag)

    def setup(self):
        t = self.t
        n = t.n
        self.host = self.new_bot("calleur", host=True)
        r = self.host.net.c.post("/api/games", json={"type": "room", "guest_id": self.host.gid, "name": self.host.name})
        if r.status_code != 200:
            raise RuntimeError(f"salle : {r.status_code} {r.text[:200]}")
        t.room = r.json()["code"]
        for _ in range(n - 1):
            b = self.new_bot()
            rr = b.net.post(t.room, {"action": "join", "guest_id": b.gid, "name": b.name})
            if rr.status_code != 200:
                raise RuntimeError(f"join : {rr.status_code} {rr.text[:200]}")
        r = self.host.net.post(t.room, {"action": "launch", "guest_id": self.host.gid, "settings": {"type": "poker"}})
        if r.status_code != 200:
            raise RuntimeError(f"launch : {r.status_code} {r.text[:200]}")
        t.child = r.json()["room_info"]["current"]["code"]
        # réglages : préréglage puis réglages en plus
        for i, st in enumerate(t.spec["settings"]):
            r = self.host_post({"action": "pkset", "settings": st}, "réglage")
            if r.status_code != 200 and "preset" in st and "Éclair : 6 places" in (detail_of(r)[0] or ""):
                # Éclair : 6 places au plus ; les bots en trop se lèvent d'abord (salle d'attente)
                STATS.inc("eclair_trop_de_joueurs")
                extra = [b for b in t.bots if not b.host][: n - 6]
                for b in extra:
                    b.post({"action": "pkstand"}, "lever pour éclair")
                    b.want_seat = False
                r = self.host_post({"action": "pkset", "settings": st}, "réglage")
            if r.status_code != 200:
                raise RuntimeError(f"pkset {st} : {r.status_code} {r.text[:200]}")
        r = self.host_post({"action": "start"}, "lancer")
        if r.status_code != 200:
            raise RuntimeError(f"start : {r.status_code} {r.text[:200]}")
        r2 = self.host_post({"action": "start"}, "relancer")  # 2e « start » : refus propre, jamais deux donnes
        if r2.status_code == 200:
            STATS.finding("serveur", "bloquant", "Deuxième « start » accepté en pleine partie", t.label)
        for b in t.bots:
            b.start()
        t.ev(f"lancée ({t.room}/{t.child})")

    # ---- évènements ----
    def once(self, key, hand, fn):
        if key in self.done_events or self.t.max_hand < hand:
            return
        self.done_events.add(key)
        try:
            fn()
        except Exception:
            STATS.finding("bot", "mineur", "Exception du directeur (banc)", f"{key} : {traceback.format_exc()[-500:]}",
                          key=f"dir-{key}")

    def seated(self, exclude_host=True):
        pk = self.pk()
        pids = {s["pid"] for s in pk["seats"] if not s.get("empty")}
        return [b for b in self.t.bots if b.pid in pids and not b.gone and not b.offline
                and not (exclude_host and b.host) and not b.keep_away]

    def arrive(self, tag):
        b = self.new_bot()
        b.sat_choice = self.t.rng.choice(["", "post", "wait"])
        r = b.net.post(self.t.room, {"action": "join", "guest_id": b.gid, "name": b.name})
        self.t.ev(f"arrivée {b.name} ({r.status_code})")
        STATS.inc("arrivees")
        b.start()
        return b

    def ev_late(self):
        b = self.arrive("arrivée tardive")
        time.sleep(4)
        me = ((b.last or {}).get("poker") or {}).get("me") or {}
        lvl = (self.pk()["table"].get("level") or {}).get("n")
        self.t.ev(f"arrivée tardive {b.name} au niveau {lvl} : can_sit={me.get('can_sit')} siège={me.get('seat')}")
        STATS.inc("arrivees_tardives")
        if lvl and lvl > 3 and me.get("seat") is not None:
            STATS.finding("serveur", "bloquant", "Inscription acceptée après la fin des inscriptions",
                          f"{self.t.label} niveau {lvl} : {b.name} assis")

    def ev_stand(self):
        c = self.seated()
        if c:
            b = self.t.rng.choice(c)
            b.keep_away = True
            r = b.post({"action": "pkstand"}, "je me lève")
            if self.t.spec["format"] != "libre":
                self.t.quit_tourney = True  # en tournoi, se lever de la table = abandonner
            self.t.ev(f"{b.name} se lève ({r.status_code})")
            STATS.inc("leves")
            self.stood = b

    def ev_return(self):
        b = getattr(self, "stood", None)
        if b:
            b.keep_away = False  # il se rassied à la prochaine lecture (place libre, sinon liste d'attente)
            self.t.ev(f"{b.name} revient")
            STATS.inc("retours")

    def ev_away(self):
        c = self.seated()
        if c:
            b = self.t.rng.choice(c)
            b.keep_away = True
            r = b.post({"action": "away", "target": ""}, "absent")
            self.t.ev(f"{b.name} absent ({r.status_code})")
            STATS.inc("absents")
            self.away = b

    def ev_back(self):
        b = getattr(self, "away", None)
        if b:
            r = b.post({"action": "back"}, "je reviens")
            b.keep_away = False
            self.t.ev(f"{b.name} revient ({r.status_code})")

    def ev_stand_after(self):
        pk = self.pk()
        if pk["street"] not in IN_HAND:
            self.done_events.discard("standafter")
            return
        for b in self.seated():
            r = b.post({"action": "pkstandafter", "target": "on"}, "après cette main")
            if r.status_code == 200:
                b.keep_away = True
                self.t.ev(f"{b.name} : je me lève après cette main")
                STATS.inc("leves_apres_main")
                self.after = b
                return
        self.done_events.discard("standafter")

    def ev_after_back(self):
        b = getattr(self, "after", None)
        if b:
            b.keep_away = False
            b.post({"action": "back"}, "je reviens")

    def ev_leave(self):
        c = self.seated()
        if len(c) > 2:
            b = self.t.rng.choice(c)
            r = b.net.post(self.t.room, {"action": "leave", "guest_id": b.gid})
            b.gone = True
            if self.t.spec["format"] != "libre":
                self.t.quit_tourney = True
            self.t.ev(f"{b.name} quitte la partie ({r.status_code})")
            STATS.inc("departs")

    def ev_phone_dies(self):
        c = self.seated()
        if len(c) < 3:
            return
        b = self.t.rng.choice(c)
        b.offline = True
        self.dead = b
        self.dead_at = time.time()
        self.t.ev(f"téléphone de {b.name} éteint")
        STATS.inc("telephones_eteints")

    def ev_attach(self):
        b = getattr(self, "dead", None)
        if not b:
            return
        t = self.t
        old_pid = b.pid
        d = Bot(t, b.name + "bis", b.style)
        t.bots.append(d)
        r = d.net.post(t.room, {"action": "join", "guest_id": d.gid, "name": d.name})
        d.want_seat = False
        d.start()
        # jamais le rattachement d'une personne présente (l'animateur lirait sa main)
        here = [x for x in self.seated() if x.pid and x.pid != old_pid]
        time.sleep(1.5)
        hv = self.hv()
        newp = next((p["pid"] for p in hv["players"] if p["name"] == d.name), None)
        if here and newp:
            rr = self.host_post({"action": "pkattach", "who": here[0].pid, "target": newp}, "rattacher un présent")
            STATS.inc(f"rattacher_present_{rr.status_code}")
            if rr.status_code == 200:
                STATS.finding("serveur", "bloquant", "Rattachement accepté pour une personne présente",
                              f"{t.label} : pkattach who={here[0].name} (en ligne, assis) -> 200")
        ok = False
        for _ in range(120):  # jusqu'à 60 s : il faut être entre deux mains et l'ancien appareil hors ligne
            hv = self.hv()
            pk = hv["poker"]
            newp = next((p["pid"] for p in hv["players"] if p["name"] == d.name), None)
            if newp and pk["street"] in ("between", "idle"):
                rr = self.host_post({"action": "pkattach", "who": old_pid, "target": newp}, "rattacher")
                if rr.status_code == 200:
                    ok = True
                    break
                STATS.refusal("pkattach(essai)", rr.status_code, detail_of(rr)[0])
            time.sleep(0.5)
        t.ev(f"rattachement {b.name} -> {d.name} : {'ok' if ok else 'refusé'} (ancien pid {old_pid})")
        if not ok:
            STATS.finding("serveur", "important", "Rattachement à un nouvel appareil jamais accepté",
                          f"{t.label} : {b.name} hors ligne depuis {time.time() - self.dead_at:.0f} s, pkattach refusé")
            b.offline = False
            return
        STATS.inc("rattachements")
        d.pid = old_pid
        rv = d.net.get(t.child, d.gid)  # le nouvel appareil ne lit jamais la main d'avant (jamais montrée)
        if rv is not None and rv.status_code == 200:
            pk2 = rv.json()["poker"]
            me2 = pk2.get("me") or {}
            # une main MONTRÉE (abattage ouvert, « Montrer ») est publique : le serveur la garde, exprès
            seat2 = next((x for x in pk2.get("seats") or [] if x.get("me")), {})
            shown = bool(seat2.get("shown")) or any(
                x.get("seat") == me2.get("seat") for x in ((pk2.get("results") or {}).get("shown") or []))
            if pk2["street"] in ("between", "idle") and not shown and (me2.get("hole") or me2.get("made")):
                STATS.finding("serveur", "bloquant", "Le nouvel appareil lit la main d'avant de la place rattachée",
                              f"{t.label} : {d.name} voit {me2.get('hole')} {me2.get('made')} juste après pkattach")
            STATS.inc("nouveaux_appareils_controles")
        d.want_seat = True
        time.sleep(2.5)
        # l'ancien appareil se rallume : plus aucune place, aucune carte, aucun coup
        r = b.net.get(t.child, b.gid)
        if r is not None and r.status_code == 200:
            me = r.json()["poker"].get("me") or {}
            if me.get("seat") is not None or me.get("hole"):
                STATS.finding("serveur", "bloquant", "L'ancien appareil garde la place après le rattachement",
                              f"{t.label} : {b.name} voit siège {me.get('seat')} cartes {me.get('hole')}")
            tok = r.json()["poker"]["token"]
            for a in ("pkfold", "pkcheck", "pkstand", "pkrebuy"):
                rr = b.post({"action": a, "guess": tok}, "ancien appareil")
                if rr is not None and rr.status_code == 200 and a in ("pkfold", "pkcheck"):
                    STATS.finding("serveur", "bloquant", "L'ancien appareil joue encore la place rattachée",
                                  f"{t.label} : {a} -> 200")
            STATS.inc("anciens_appareils_refuses")
        b.gone = True
        time.sleep(4)
        dv = d.last or {}
        me = (dv.get("poker") or {}).get("me") or {}
        t.attach_checks.append({"old": b.name, "new": d.name, "new_seat": me.get("seat")})
        if me.get("seat") is None:
            STATS.finding("serveur", "important", "Place rattachée : le nouvel appareil n'a pas de place",
                          f"{t.label} : {d.name} après pkattach : {me}")

    def ev_mid_settings(self):
        t = self.t
        sets = [{"think": 30, "bank": 30}, {"help": "name"}, {"open_showdown": True}]
        if t.spec["format"] == "libre":
            sets.append({"blinds": self.t.rng.choice(["10/20", "5/10", "25/50"])})
        st = self.t.rng.choice(sets)
        r = self.host_post({"action": "pkset", "settings": st}, "réglage en partie")
        t.ev(f"réglage en partie {st} ({r.status_code})")
        STATS.inc("reglages_en_partie")
        self.mid = (st, self.t.max_hand, r.status_code)

    def ev_check_mid(self):
        st, h0, code = getattr(self, "mid", (None, 0, 0))
        if not st or code != 200 or "blinds" not in st:
            return
        want = {"10/20": (10, 20), "5/10": (5, 10), "25/50": (25, 50)}[st["blinds"]]
        b = self.pk()["table"]["blinds"]
        if (b["sb"], b["bb"]) != want:
            STATS.finding("serveur", "important", "Blindes changées en partie jamais appliquées",
                          f"{self.t.label} : demandé {st['blinds']} à la main {h0}, main {self.t.max_hand} : {b}")

    def ev_bad_requests(self):
        """Requêtes fausses : refus propres (4xx, message), jamais 500 ni effet."""
        t = self.t
        pk = self.pk()
        tok = pk["token"]
        others = [b for b in t.bots if not b.host and not b.gone and not b.offline and b.last]
        if not others:
            return
        b = self.t.rng.choice(others)
        me = b.last["poker"].get("me") or {}
        bad = [
            {"action": "pkzzz"},
            {"action": "pkbet", "amount": -50, "guess": tok},
            {"action": "pkbet", "amount": 7, "guess": tok},
            {"action": "pkbet", "amount": 10 ** 9, "guess": tok},
            {"action": "pkcall", "guess": tok} if not me.get("my_turn") else {"action": "pkcheck", "guess": "x:y"},
            {"action": "pksit", "amount": 0},
            {"action": "pksit", "amount": 99},
            {"action": "pksit", "amount": True},
            {"action": "pkmove", "amount": 0},
            {"action": "pkahead", "target": "call", "amount": 12345, "guess": tok},
            {"action": "pkahead", "target": "zzz", "amount": 0, "guess": tok},
            {"action": "pkdiscard", "target": "AS", "guess": tok},
            {"action": "pkset", "settings": {"size": 9}},
            {"action": "pknext"},
            {"action": "pkattach", "who": "x", "target": "y"},
            {"action": "pkreturn", "target": "zzz"},
            {"action": "pkstandafter", "target": "on"} if pk["street"] not in IN_HAND else {"action": "pkshow"},
            {"action": "start"},
            {"action": "pkfinish"},
        ]
        for body in bad:
            r = b.post(body, "requête fausse")
            STATS.inc("requetes_fausses")
            if r is not None and r.status_code == 200 and body["action"] in ("pkzzz", "pknext", "pkattach", "start",
                                                                              "pkfinish", "pkset"):
                STATS.finding("serveur", "bloquant", f"Action d'animateur acceptée d'un simple joueur : {body['action']}",
                              f"{t.label} : {json.dumps(body)} -> 200")
            if r is not None and r.status_code == 200 and body["action"] == "pkbet":
                STATS.finding("serveur", "bloquant", "Mise fausse acceptée", f"{t.label} : {json.dumps(body)} -> 200")
        # host : réglage de salle d'attente refusé en partie, pknext pendant la main
        r = self.host_post({"action": "pkset", "settings": {"variant": "plo"}}, "réglage interdit")
        if r.status_code == 200:
            STATS.finding("serveur", "bloquant", "Variante changée en pleine partie", t.label)
        r = self.host_post({"action": "pkset", "settings": {"blinds": [1]}}, "réglage liste")
        r = self.host_post({"action": "pkset", "settings": {"think": True}}, "réglage booléen")
        if pk["street"] in IN_HAND:
            r = self.host_post({"action": "pknext"}, "main suivante pendant la main")
            if r.status_code == 200:
                STATS.finding("serveur", "bloquant", "« Main suivante » acceptée pendant une main", t.label)

    def ev_next_early(self):
        """L'animateur touche « Main suivante » dès la fin : refusé tant que les cartes se retournent."""
        pk = self.pk()
        if pk["street"] != "between":
            self.done_events.discard("nextearly")
            return
        r = self.host_post({"action": "pknext"}, "main suivante tôt")
        STATS.inc("main_suivante_demandee")
        STATS.inc(f"main_suivante_{r.status_code}")

    # ---- boucle ----
    def run(self):
        t = self.t
        self.setup()
        libre = t.spec["format"] == "libre"
        started = time.time()
        finish_sent = False
        last_round = self.t.rng.random() < 0.4
        while True:
            time.sleep(0.5)
            hv = self.hv()
            if not hv:
                continue
            if hv.get("phase") == "end":
                break
            h = t.max_hand
            sp = t.spec
            ev = sp.get("events", "all")
            if ev == "all":
                if libre or sp["format"] == "tournoi":
                    self.once("arrive", 2, lambda: self.arrive("arrivée"))
                self.once("bad", 2, self.ev_bad_requests)
                self.once("nextearly", 2, self.ev_next_early)
                self.once("stand", 3, self.ev_stand)
                self.once("away", 3, self.ev_away)
                self.once("standafter", 4, self.ev_stand_after)
                self.once("return", 5, self.ev_return)
                self.once("back", 5, self.ev_back)
                self.once("afterback", 7, self.ev_after_back)
                self.once("mid", 4, self.ev_mid_settings)
                self.once("checkmid", 7, self.ev_check_mid)
                if sp.get("late"):  # arrivée après la fin des inscriptions : refus propre, jamais une place
                    self.once("late", sp["late"], self.ev_late)
                lvl = ((self.pk() or {}).get("table") or {}).get("level") or {}
                if sp["format"] == "tournoi" and lvl.get("n", 0) >= 4:  # niveau 4 : inscriptions closes (3 niveaux)
                    self.once("late4", 0, self.ev_late)
                if libre:
                    self.once("leave", 6, self.ev_leave)
                    self.once("arrive2", 6, lambda: self.arrive("arrivée 2"))
                else:
                    self.once("leave", 8, self.ev_leave)
                if sp.get("attach"):
                    self.once("phone", 5, self.ev_phone_dies)
                    if hasattr(self, "dead") and time.time() - self.dead_at > 50:
                        self.once("attach", 0, self.ev_attach)
            if libre and h >= self.target and not finish_sent:
                if last_round:
                    r = self.host_post({"action": "pklast"}, "dernier tour")
                    t.ev(f"dernier tour ({r.status_code})")
                    STATS.inc("derniers_tours")
                else:
                    r = self.host_post({"action": "pkfinish"}, "terminer")
                    t.ev(f"terminer ({r.status_code})")
                    STATS.inc("terminer")
                finish_sent = True
            # table bloquée ?
            with t.lock:
                sig, since = t.progress
            if sig and sig[0] == "play" and time.time() - since > t.stall:
                pk = hv["poker"]
                if pk["table"].get("last_round") and pk["street"] == "idle":
                    STATS.finding("serveur", "important", "« Dernier tour » annoncé, plus assez de joueurs : la partie "
                                  "ne se termine jamais seule",
                                  f"{t.label} : main {pk['hand_no']} rue idle, notice {pk['notice']!r}, "
                                  f"depuis {time.time() - since:.0f} s", key=f"lastround-{t.label}")
                    self.host_post({"action": "pkfinish"}, "débloquer")
                    t.blocked += 1
                    with t.lock:
                        t.progress = (sig, time.time())
                    continue
                STATS.finding("serveur", "bloquant", "Table bloquée",
                              f"{t.label} : rien ne bouge depuis {time.time() - since:.0f} s ; main {pk['hand_no']} "
                              f"rue {pk['street']} à jouer {pk['to_act']} turn {pk['turn']} due_in {pk['due_in']} "
                              f"next_in {pk['next_in']} notice {pk['notice']!r}", key=f"stall-{t.label}")
                t.blocked += 1
                with t.lock:
                    t.progress = (sig, time.time())
                if t.blocked >= 3:
                    self.host_post({"action": "pkfinish"}, "débloquer")
            limit = t.spec.get("max_minutes", 45) * 60
            if time.time() - started > limit:
                STATS.finding("serveur", "important", "Partie pas finie dans le temps du banc",
                              f"{t.label} : {t.max_hand} mains en {limit / 60:.0f} min", key=f"long-{t.label}")
                self.host_post({"action": "pkfinish"}, "fin forcée")
                time.sleep(3)
                break
        self.finish()

    def finish(self):
        t = self.t
        time.sleep(1.5)
        r = self.host.net.get(t.child, self.host.gid)
        end = r.json() if r is not None and r.status_code == 200 else (self.hv() or {})
        pk = end.get("poker") or {}
        ranking = pk.get("ranking") or []
        nets = sum(x["net"] for x in ranking)
        info = {"table": t.label, "format": t.spec["format"], "hands": t.max_hand, "phase": end.get("phase"),
                "winner": end.get("winner"), "players": len(ranking), "sum_net": nets,
                "events": t.events, "attach": t.attach_checks,
                "ranking": [(x["name"], x["place"], x["net"], x["points"]) for x in ranking]}
        if end.get("phase") != "end":
            STATS.finding("serveur", "bloquant", "Partie jamais finie", f"{t.label} : phase {end.get('phase')}")
        elif t.spec["format"] == "libre":
            if nets != 0:
                STATS.finding("serveur", "bloquant", "Classement final : somme des nets ≠ 0 (partie libre)",
                              f"{t.label} : {info['ranking']}")
        else:
            firsts = [x for x in ranking if x["place"] == 1]
            if len(firsts) != 1 or not end.get("winner"):
                STATS.finding("serveur", "important", "Tournoi fini sans un seul vainqueur",
                              f"{t.label} : {info['ranking']} winner={end.get('winner')}")
            elif firsts[0]["name"] != end.get("winner"):
                STATS.finding("serveur", "important", "Vainqueur annoncé ≠ 1er du classement",
                              f"{t.label} : {end.get('winner')} / {firsts[0]}")
            if nets != 0 and not t.quit_tourney:
                STATS.finding("serveur", "bloquant", "Tournoi : jetons perdus au classement",
                              f"{t.label} : somme des nets {nets} sans départ")
            places = sorted(x["place"] for x in ranking)
            if places and places[-1] > len(places):
                STATS.finding("serveur", "mineur", "Places du classement au-delà du nombre de joueurs",
                              f"{t.label} : {info['ranking']}")
        t.ending = True
        self.host.net.post(t.child, {"action": "end", "guest_id": self.host.gid})
        self.host.net.post(t.room, {"action": "end", "guest_id": self.host.gid})
        t.done.set()
        t.final_checks()
        with STATS.lock:
            STATS.games.append(info)
        (t.out / f"table-{t.child}.json").write_text(json.dumps(info, ensure_ascii=False, indent=1))
        print(f"== {t.label} : {info['phase']} en {t.max_hand} mains, vainqueur {info['winner']}, Σnet {nets}", flush=True)


# ───────────────────────────── serveur local ─────────────────────────────
LAUNCH = """
import os, sys, time
sys.path.insert(0, os.getcwd())
K = float(os.environ["PK_SPEED"])
import app.poker as P
T0 = time.time()
P._now = lambda: T0 + (time.time() - T0) * K
import random
from functools import wraps
SEED, TABLES = os.environ["PK_SEED"], {}


def seeded(fn, what):
    # paquet et bouton tirés d'une graine par table (nom de l'animateur à la création) et par main : une table se
    # rejoue sans dépendre des autres tables qui tirent en même temps
    @wraps(fn)
    def call(g, rng=None):
        if rng is None:
            s = g.get("poker") or {}
            table = TABLES.setdefault(g.get("code"), f"{g.get('host_name', '')}:{len(g.get('players', []))}")
            rng = random.Random(f"{SEED}:{table}:{what}:{s.get('hand_no', 0) + (what == 'hand')}")
        return fn(g, rng)
    return call


P.seat_room, P.start, P._new_hand = seeded(P.seat_room, "seats"), seeded(P.start, "start"), seeded(P._new_hand, "hand")
import uvicorn
uvicorn.run("app.main:app", host="127.0.0.1", port=int(os.environ["PK_PORT"]), log_level="warning")
"""


class Server:
    def __init__(self, port, speed, out):
        self.port, self.url = port, f"http://127.0.0.1:{port}"
        self.data = Path(tempfile.mkdtemp(prefix="vp-pokerbots-"))
        env = {**os.environ, "DATA_DIR": str(self.data), "ADMIN_PIN": "4242", "COMPAGNON_ENABLED": "0",
               "DISCUSSIONS_ENABLED": "0", "GUEST_GAMES_BEFORE_ACCOUNT": "1000", "PK_SPEED": str(speed),
               "PK_PORT": str(port), "PK_SEED": str(SEED)}
        env.pop("SPOTIFY_CLIENT_ID", None)
        self.logf = out / "server.log"
        self.log = open(self.logf, "w")
        self.proc = subprocess.Popen([sys.executable, "-c", LAUNCH], cwd=ROOT, env=env, stdout=self.log,
                                     stderr=subprocess.STDOUT)
        for _ in range(600):
            try:
                if httpx.get(self.url + "/", timeout=1).status_code == 200:
                    return
            except httpx.HTTPError:
                time.sleep(0.1)
        raise RuntimeError("serveur pas démarré : " + self.logf.read_text()[-2000:])

    def tracebacks(self):
        self.log.flush()
        text = self.logf.read_text()
        return [b for b in text.split("Traceback")[1:]]

    def stop(self):
        self.proc.terminate()
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()


class Ledger(threading.Thread):
    """Jetons dans l'état du serveur (session.json) : tapis + mises de la main + retirés = jetons donnés."""

    def __init__(self, server):
        super().__init__(daemon=True)
        self.s = server
        self.stop = threading.Event()

    def run(self):
        path = self.s.data / "session.json"
        while not self.stop.is_set():
            time.sleep(0.5)
            try:
                d = json.loads(path.read_text())
            except (OSError, ValueError):
                continue
            for code, g in (d.get("games") or {}).items():
                s = g.get("poker") if g.get("type") == "poker" else None
                if not s or not s.get("people"):
                    continue
                have = sum(p["stack"] for p in s["people"].values()) + sum(s.get("hand_commit", {}).values()) \
                    + s.get("removed", 0)
                given = sum(p["given"] for p in s["people"].values())
                STATS.inc("controles_jetons_serveur")
                if have != given:
                    STATS.finding("serveur", "bloquant", "Jetons non conservés dans l'état du serveur",
                                  f"partie {code} main {s.get('hand_no')} rue {s.get('street')} : "
                                  f"tapis+mises+retirés {have} ≠ donnés {given}", key=f"ledger-{code}-{s.get('hand_no')}")
                for gid, p in s["people"].items():
                    if p["stack"] < 0:
                        STATS.finding("serveur", "bloquant", "Tapis négatif", f"partie {code} : {p}")


# ───────────────────────────── plan ─────────────────────────────
def plan(sizes, quick):
    libre = [
        ("découverte", [{"preset": "decouverte"}]),
        ("classique", [{"preset": "classique"}]),
        ("limite fixe", [{"preset": "limite_fixe"}]),
        ("omaha", [{"preset": "omaha"}]),
        ("crazy pineapple", [{"preset": "crazy_pineapple"}]),
        ("25/50 sérieux", [{"preset": "classique"}, {"blinds": "25/50", "start_stack": 5000, "help": "serious",
                                                     "open_showdown": False, "think": 20, "bank": 0}]),
        ("pineapple préflop", [{"preset": "crazy_pineapple"}, {"discard_at": "preflop", "entry": "wait",
                                                               "rebuy_max": 1, "start_stack": 500}]),
    ]
    tour = [
        ("tournoi", [{"preset": "tournoi"}, {"speed": "fast"}], "tournoi"),
        ("éclair", [{"preset": "eclair"}], "eclair"),
    ]
    specs = []
    calm = ["prudent", "calleur", "lent", "avance"]
    for n in sizes:
        if not quick:
            specs.append((n, {"name": "tournoi calme", "settings": [{"preset": "tournoi"}], "format": "tournoi",
                              "attach": False, "max_minutes": 55, "styles": calm, "late": 40}))
        for i, (name, st) in enumerate(libre[:2] if quick else libre):
            specs.append((n, {"name": name, "settings": st, "format": "libre", "hands": 5 if quick else 14,
                              "attach": i in (1, 5), "max_minutes": 30}))
        for name, st, fmt in ([] if quick else tour):
            if n == 5 and fmt == "tournoi":
                st = [{"preset": "tournoi"}]  # à 5 : le tournoi tel quel (vitesse normale, 1500)
            specs.append((n, {"name": name, "settings": st, "format": fmt, "attach": False, "max_minutes": 50}))
    return specs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--port", type=int, default=8795)
    ap.add_argument("--speed", type=float, default=3.0)
    ap.add_argument("--parallel", type=int, default=7)
    ap.add_argument("--only", default="5,7,9")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--stall", type=float, default=100.0)
    ap.add_argument("--names", default="", help="seulement ces réglages (noms séparés par des virgules)")
    ap.add_argument("--styles", default="", help="styles des bots (prudent,calleur,agressif,lent,avance,fou)")
    ap.add_argument("--late", type=int, default=0, help="main de l'arrivée tardive (tournoi)")
    ap.add_argument("--seed", type=int, default=None, help="graine (paquet de chaque main, choix des bots) ; "
                    "tirée au hasard et écrite dans le journal si absente")
    a = ap.parse_args()
    global SEED
    SEED = a.seed if a.seed is not None else random.SystemRandom().randrange(10 ** 9)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    sizes = [int(x) for x in a.only.split(",")]
    server = Server(a.port, a.speed, out)
    ledger = Ledger(server)
    ledger.start()
    t0 = time.time()
    specs = plan(sizes, a.quick)
    if a.names:
        specs = [x for x in specs if x[1]["name"] in a.names.split(",")]
    for _, sp in specs:
        if a.styles:
            sp["styles"] = a.styles.split(",")
        if a.late:
            sp["late"] = a.late
    # les longues d'abord (tournois), puis les parties libres
    specs.sort(key=lambda x: x[1]["format"] == "libre")
    print(f"{len(specs)} tables, vitesse {a.speed}, {a.parallel} en même temps, serveur {server.url}, graine {SEED}",
          flush=True)
    sem = threading.Semaphore(a.parallel)
    threads = []

    def one(n, spec):
        with sem:
            t = Table(server.url, a.speed, n, spec, server.data, a.stall, out)
            d = Director(t, spec.get("hands", 0))
            try:
                d.run()
            except Exception:
                STATS.finding("bot", "important", "Table abandonnée (banc)", f"{t.label} : {traceback.format_exc()[-800:]}",
                              key=f"abandon-{t.label}")
                t.done.set()
            finally:
                t.done.set()
                for b in t.bots:
                    b.stop.set()

    for n, spec in specs:
        th = threading.Thread(target=one, args=(n, spec), daemon=True)
        th.start()
        threads.append(th)
        time.sleep(1.0)
    for th in threads:
        th.join()
    ledger.stop.set()
    time.sleep(1)
    tbs = server.tracebacks()
    for tb in tbs:
        STATS.finding("serveur", "bloquant", "Trace Python dans le journal du serveur", tb[:1500],
                      key="tb-" + tb.strip().splitlines()[-1][:120] if tb.strip() else "tb")
    server.stop()
    lat = sorted(STATS.lat)
    pct = lambda p: round(lat[min(len(lat) - 1, int(p * len(lat)))] * 1000) if lat else None
    tempo = {k: {"n": len(v), "min": round(min(v), 2), "moy": round(sum(v) / len(v), 2), "max": round(max(v), 2)}
             for k, v in STATS.tempo.items() if v}
    summary = {
        "duree_min": round((time.time() - t0) / 60, 1), "vitesse": a.speed, "tables": len(specs), "graine": SEED,
        "parties": STATS.games, "compteurs": dict(STATS.c), "mains_par_reglage": dict(STATS.hands),
        "moments": dict(STATS.moments), "categories_montrees": {str(k): v for k, v in sorted(STATS.cats.items())},
        "tempo": tempo, "latence_ms": {"p50": pct(.5), "p95": pct(.95), "p99": pct(.99), "max": pct(1.0),
                                       "requetes": len(lat)},
        "statuts": {f"{k[0]} {k[1]}": v for k, v in sorted(STATS.status.items())},
        "refus": [{"action": k[0], "code": k[1], "message": k[2], "n": v} for k, v in STATS.refusals.most_common()],
        "ecarts": list(STATS.findings.values()), "tracebacks": len(tbs),
    }
    (out / "resultats.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    print(json.dumps({k: summary[k] for k in ("duree_min", "tables", "compteurs", "moments", "tempo", "latence_ms")},
                     ensure_ascii=False, indent=1))
    print(f"{len(STATS.findings)} écarts ; détail : {out / 'resultats.json'}")


if __name__ == "__main__":
    main()

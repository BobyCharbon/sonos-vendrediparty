"""Arbitre indépendant du poker (série v3).

Écrit d'après SPEC-v3 § 4 et regles.md (et SPEC § 6.4 à 6.7 pour les règles de base), SANS la logique de mise, de pots
ni de gagnant d'app/poker.py : il ne lit que le journal `s["log"]`, la vue et, pour ce que le journal ne dit jamais, les
cartes privées (`s["hole"]`) et les réglages de la table. Son propre évaluateur (comptes de valeurs et de couleurs sur
toutes les cartes, 2 + 3 en Omaha) et son propre calcul des mises et des pots.

Pour chaque main, il rejoue les coups du journal et recalcule : ordre de parole, montant à suivre (plafonné, § 6.4),
bornes de relance (sans limite, limite du pot avec les blindes pleines supposées avant le flop, limite fixe R1 à R7),
relance incomplète qui ne rouvre pas, mise non suivie rendue, pots par niveaux, qui montre et qui jette, gagnants de
chaque pot, jeton impair au premier à gauche du bouton, tapis de chacun après chaque pot, `cat` / `five` / `trips2`,
places du tournoi (§ 4.6), et d'une main à l'autre la GB qui avance, la PB morte et le bouton.

Tout écart est rangé dans `Recorder.errors` avec la graine et le numéro de la main, jamais levé tout de suite : un bug
du moteur n'en cache pas un autre. `Recorder.stats` compte les cas rencontrés (pots annexes, partages, plafonds…), pour
prouver que l'arbitre n'a pas jugé dans le vide.
"""
import copy
from collections import Counter
from itertools import combinations

RV = {"2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7, "8": 8, "9": 9, "10": 10, "J": 11, "Q": 12, "K": 13, "A": 14}
HIGH, PAIR, TWO, TRIPS, STRAIGHT, FLUSH, FULL, QUADS, SFLUSH = range(9)
ROYAL = 9


def rv(c):
    return RV[c[:-1]]


# ───────────────────────────── évaluateur ─────────────────────────────
def _top_straight(ranks):
    """Plus haute quinte dans un ensemble de valeurs (roue A-2-3-4-5 = quinte au 5), 0 sinon."""
    r = set(ranks)
    if 14 in r:
        r.add(1)
    for top in range(14, 4, -1):
        if all(v in r for v in range(top - 4, top + 1)):
            return top
    return 0


def best(cards):
    """Meilleure main de 5 parmi 5 à 7 cartes, par les comptes (pas par les combinaisons) : clé comparable."""
    assert 5 <= len(cards) <= 7 and len(set(cards)) == len(cards), cards
    by_suit = {}
    for c in cards:
        by_suit.setdefault(c[-1], []).append(rv(c))
    flush = next((sorted(v, reverse=True) for v in by_suit.values() if len(v) >= 5), None)
    if flush:
        top = _top_straight(flush)
        if top:
            return (SFLUSH, top)
    count = Counter(rv(c) for c in cards)
    groups = sorted(count.items(), key=lambda kv: (kv[1], kv[0]), reverse=True)  # (valeur, nombre)
    quads = [v for v, n in groups if n == 4]
    trips = sorted((v for v, n in groups if n == 3), reverse=True)
    pairs = sorted((v for v, n in groups if n == 2), reverse=True)
    if quads:
        q = quads[0]
        return (QUADS, q, max(v for v in count if v != q))
    if trips and (len(trips) >= 2 or pairs):
        t = trips[0]
        rest = trips[1:] + pairs  # un 2e brelan sert de paire (double brelan = full)
        return (FULL, t, max(rest))
    if flush:
        return (FLUSH, *flush[:5])
    top = _top_straight(count)
    if top:
        return (STRAIGHT, top)
    if trips:
        t = trips[0]
        return (TRIPS, t, *sorted((v for v in count if v != t), reverse=True)[:2])
    if len(pairs) >= 2:
        a, b = pairs[0], pairs[1]
        return (TWO, a, b, max(v for v in count if v not in (a, b)))
    if pairs:
        p = pairs[0]
        return (PAIR, p, *sorted((v for v in count if v != p), reverse=True)[:3])
    return (HIGH, *sorted(count, reverse=True)[:5])


def best_omaha(hole, board):
    """Omaha : exactement 2 cartes privées et exactement 3 du tableau."""
    return max(best(list(h) + list(b)) for h in combinations(hole, 2) for b in combinations(board, 3))


def best_for(variant, hole, board):
    """Clé de la main, selon la variante. Pineapple encore à 3 cartes : la meilleure des 3 paires (E1)."""
    if variant == "plo":
        return best_omaha(hole, board)
    if len(hole) == 3:
        return max(best(list(p) + list(board)) for p in combinations(hole, 2))
    return best(list(hole) + list(board))


def cat(key):
    return ROYAL if key[0] == SFLUSH and key[1] == 14 else key[0]


def trips2(cards):
    """Deux valeurs différentes ont chacune au moins 3 cartes, et la main est un full (SPEC-v3 § 5.4 : un carré avec
    un brelan à côté reste un carré, sans « deux brelans ! »)."""
    return sum(1 for n in Counter(rv(c) for c in cards).values() if n >= 3) >= 2 and best(cards)[0] == FULL


LABEL_WORDS = (("Quinte flush", SFLUSH), ("Carré", QUADS), ("Full", FULL), ("Couleur", FLUSH), ("Quinte", STRAIGHT),
               ("Brelan", TRIPS), ("Double paire", TWO), ("Paire", PAIR), ("Hauteur", HIGH), ("Carte haute", HIGH))


def label_cat(label):
    """Catégorie lue dans un nom de main affiché (« Full aux Rois par les 8 » → FULL) ; None si le nom n'en dit rien."""
    for word, c in LABEL_WORDS:
        if label.startswith(word):
            return c
    return None


# ───────────────────────────── calculs purs ─────────────────────────────
def uncalled(commits):
    """Mise non suivie : (place, montant) du plus gros engagement au-dessus du 2e (couchés compris), sinon None."""
    if not commits:
        return None
    ranked = sorted(commits.items(), key=lambda kv: kv[1], reverse=True)
    second = ranked[1][1] if len(ranked) > 1 else 0
    top, amount = ranked[0]
    return (top, amount - second) if amount > second else None


def pots(commits, live):
    """Pots par niveaux d'engagement des joueurs en jeu : [(montant, ayants droit)], principal d'abord ; niveaux aux
    mêmes ayants droit fusionnés ; jetons des couchés laissés dedans."""
    levels = sorted({commits.get(p, 0) for p in live if commits.get(p, 0) > 0})
    out, prev = [], 0
    for lv in levels:
        amount = sum(min(c, lv) - min(c, prev) for c in commits.values())
        elig = frozenset(p for p in live if commits.get(p, 0) >= lv)
        if out and out[-1][1] == elig:
            out[-1] = (out[-1][0] + amount, elig)
        else:
            out.append((amount, elig))
        prev = lv
    rest = sum(max(0, c - prev) for c in commits.values())
    if rest:
        if out:
            out[-1] = (out[-1][0] + rest, out[-1][1])
        else:
            out.append((rest, frozenset(live)))
    return out


def order_from(size, start, seats):
    """Places `seats` dans le sens des aiguilles, à partir de la 1re STRICTEMENT après `start`."""
    seats = set(seats)
    return [(start + i) % size for i in range(1, size + 1) if (start + i) % size in seats]


def split(amount, unit, winners):
    """Parts égales en unités ; les unités restantes, une par gagnant, dans l'ordre donné (1er à gauche du bouton)."""
    q, r = divmod(amount // unit, len(winners))
    return {w: (q + (1 if i < r else 0)) * unit for i, w in enumerate(winners)}


def bust_places(starts, alive_after):
    """§ 4.6 : {place: tapis au départ de la main} des éliminés d'une main → {place: rang}."""
    out, place = {}, alive_after + 1
    for st in sorted(set(starts.values()), reverse=True):
        group = [x for x, v in starts.items() if v == st]
        for x in group:
            out[x] = place
        place += len(group)
    return out


# ───────────────────────────── une main ─────────────────────────────
class Hand:
    """Rejoue une main à partir du journal. `cfg` : variant, structure, discard_at, sb, bb, unit, tourney,
    open_showdown, size. `start` : {place: tapis au départ de la main}. `hole` : {place: cartes servies}."""

    STREETS = ("preflop", "flop", "turn", "river")

    def __init__(self, cfg, hand_entry, start, hole, err, stats, check_post_stack=True):
        self.cfg, self.err, self.stats = cfg, err, stats
        self.size, self.unit, self.bb, self.sb = cfg["size"], cfg["unit"], cfg["bb"], cfg["sb"]
        self.fl = cfg["structure"] == "fl"
        self.pl = cfg["structure"] == "pl"
        h = hand_entry
        self.no, self.button, self.sb_seat, self.bb_seat = h["hand_no"], h["button"], h["sb"], h["bb"]
        self.dead_sb = h["dead_sb"]
        self.dealt = list(h["dealt"])
        self.start = dict(start)
        self.stack = dict(start)
        self.hole = {k: list(v) for k, v in hole.items()}
        self.dealt_hole = {k: list(v) for k, v in hole.items()}
        self.check_post_stack = check_post_stack
        self.folded, self.allin = set(), set()
        self.hc = {p: 0 for p in self.dealt}  # engagement de la main
        self.sc = {p: 0 for p in self.dealt}  # engagement du tour
        self.street = "preflop"
        self.board = []
        self.cb, self.lfr, self.acted = 0, self.bb, {}
        self.aggr = None
        self.lvl, self.count, self.seen = 0, 0, {}
        self.blind_put = {"sb": 0, "bb": 0}
        self.phase = "post"  # post → bet → (end_round) → … → showdown → award → done
        self.posted = []
        self.to_act = None
        self.pending_uncalled = None  # mise non suivie attendue
        self.uncalled_done = False
        self.discard_due = None
        self.discarded = False
        self.shows, self.mucks, self.shown_at = [], [], {}
        self.runout = False
        self.runout_board_len = None
        self.pots_award = None
        self.awarded = []
        self.done = False
        self.payers = set()
        self.decisions = 0
        self.ahead = {}  # place → (case d'avance, montant vu), posée par le Recorder
        self.judge_auto = False  # vrai quand tous les coups voulus passent par Recorder.act
        self.driven = None  # place dont le bot vient de jouer lui-même
        self.manual_discard = set()  # places qui ont jeté elles-mêmes (les autres : choix d'office, § 6.2)
        self.discard_live = []
        self.check_setup()

    # -- outils
    def e(self, msg, entry=None):
        self.err(f"main {self.no} : {msg}" + (f" · {entry}" if entry else ""))

    def live(self):
        return [p for p in self.dealt if p not in self.folded]

    def active(self):
        return [p for p in self.dealt if p not in self.folded and p not in self.allin]

    def to_call(self, p):
        others = [q for q in self.live() if q != p]
        if not others:
            return 0
        m = max(self.sc[q] + (self.stack[q] if q not in self.allin else 0) for q in others)
        return max(0, min(self.cb, m) - self.sc[p])

    def size_fl(self):
        return self.bb if self.street in ("preflop", "flop") else 2 * self.bb

    def pot_total(self):
        return sum(self.hc.values())

    def check_setup(self):
        n = len(self.dealt)
        if len(set(self.dealt)) != n:
            self.e("places servies en double", self.dealt)
        if self.dealt != order_from(self.size, self.button, self.dealt):
            self.e(f"ordre de la donne {self.dealt} : attendu depuis la gauche du bouton {self.button}")
        if n >= 3:
            if len({self.button, self.sb_seat, self.bb_seat}) != 3:
                self.e("D, PB et GB pas sur trois places différentes", (self.button, self.sb_seat, self.bb_seat))
            if self.dead_sb == (self.sb_seat in self.dealt):
                self.e(f"PB morte = {self.dead_sb} alors que la place {self.sb_seat} est servie = "
                       f"{self.sb_seat in self.dealt}")
        elif n == 2:
            if self.button != self.sb_seat or self.bb_seat == self.button or self.dead_sb:
                self.e("tête-à-tête : le bouton doit être la PB", (self.button, self.sb_seat, self.bb_seat))
            self.stats["heads_up"] += 1
        if self.bb_seat not in self.dealt:
            self.e(f"GB {self.bb_seat} pas servie")
        if self.dead_sb:
            self.stats["dead_sb"] += 1
        if self.button not in self.dealt:
            self.stats["dead_button"] += 1
        per = {"nlhe": 2, "plo": 4, "pine": 3}[self.cfg["variant"]]
        cards = [c for p in self.dealt for c in self.hole.get(p, [])]
        if any(len(self.hole.get(p, [])) != per for p in self.dealt):
            self.e(f"chacun doit recevoir {per} cartes", {p: self.hole.get(p) for p in self.dealt})
        if len(set(cards)) != len(cards):
            self.e("carte servie deux fois")

    def put(self, p, amount):
        amount = min(amount, self.stack[p])
        self.stack[p] -= amount
        self.sc[p] += amount
        self.hc[p] += amount
        if self.stack[p] == 0:
            self.allin.add(p)
        return amount

    # -- ce que doit proposer l'écran à la place p
    def bounds(self, p):
        """Ce que la règle permet à p : dict to_call, can_check, call, can_raise, why, min_to, max_to."""
        tc = self.to_call(p)
        out = {"to_call": tc, "can_check": tc == 0, "call": min(tc, self.stack[p]),
               "call_allin": 0 < tc and tc >= self.stack[p]}
        top = self.sc[p] + self.stack[p]
        others = [q for q in self.live() if q != p]
        why = []
        if not any(q not in self.allin for q in others):
            why.append("nobody")
        if top <= self.cb:
            why.append("short")
        if self.fl:
            if self.count >= 4:
                why.append("cap")
            elif p in self.seen and self.count <= self.seen[p]:
                why.append("incomplete")
        elif p in self.acted and self.cb - self.acted[p] < self.lfr:
            why.append("incomplete")
        out["can_raise"] = not why
        out["why"] = why
        if not why:
            if self.fl:
                target = self.lvl + self.size_fl()
                lo = hi = min(target, top)
            else:
                lo = self.cb + self.lfr if self.cb else self.bb
                if self.pl:
                    pot = self.pot_total()
                    if self.street == "preflop":  # E3 : blindes pleines supposées
                        pot += (self.sb - self.blind_put["sb"]) + (self.bb - self.blind_put["bb"])
                    hi = min(self.cb + pot + tc, top)
                else:
                    hi = top
                lo = min(lo, hi)
            out["min_to"], out["max_to"] = lo, hi
        return out

    def needs(self, p):
        return p in self.active() and (p not in self.acted or self.to_call(p) > 0)

    def next_after(self, seat):
        for q in order_from(self.size, seat, self.dealt):
            if self.needs(q):
                return q
        return None

    def optional_alone(self, p):
        """Seul joueur actif, rien à suivre, personne ne peut répondre : on peut ne rien lui demander (§ 6.5)."""
        return p is not None and self.active() == [p] and self.to_call(p) == 0

    def open_round(self):
        ref = self.bb_seat if self.street == "preflop" else self.button
        self.to_act = self.next_after(ref)
        if len(self.live()) >= 2 and len(self.active()) <= 1 and (self.to_act is None or self.optional_alone(self.to_act)):
            if not self.runout:
                self.runout = True
                self.runout_board_len = len(self.board)
                self.stats["runout"] += 1

    # -- journal
    def feed(self, x):
        k = x["k"]
        fn = getattr(self, "k_" + k, None)
        if fn:
            fn(x)

    def k_post(self, x):
        p, blind, amount = x["seat"], x["blind"], x["amount"]
        if self.phase != "post":
            return self.e("blinde posée après le début des enchères", x)
        want = {"sb": self.sb, "bb": self.bb, "entry": self.bb}.get(blind)
        if want is None:
            return self.e("blinde inconnue", x)
        if blind == "sb" and (p != self.sb_seat or self.dead_sb):
            self.e("PB posée par la mauvaise place", x)
        if blind == "bb" and p != self.bb_seat:
            self.e("GB posée par la mauvaise place", x)
        if p not in self.dealt:
            return self.e("blinde d'une place non servie", x)
        exp = min(want, self.stack[p])
        put = self.put(p, exp)
        if amount != put:
            self.e(f"blinde de {amount}, attendu {put}", x)
        if self.check_post_stack and x.get("stack") != self.stack[p]:
            self.e(f"tapis après la blinde {x.get('stack')}, attendu {self.stack[p]}", x)
        if bool(x.get("allin")) != (p in self.allin):
            self.e("drapeau tapis de la blinde faux", x)
        if blind in self.blind_put:
            self.blind_put[blind] = put
        if blind in ("bb", "entry"):
            self.payers.add(p)
        self.posted.append(blind)

    def k_deal(self, x):
        if x["order"] != self.dealt:
            self.e("ordre de la donne différent du « hand »", x)
        if not self.dead_sb and len(self.dealt) >= 2 and "sb" not in self.posted:
            self.e("PB jamais posée", self.posted)
        if "bb" not in self.posted:
            self.e("GB jamais posée", self.posted)
        self.begin_betting()

    def begin_betting(self):
        self.phase = "bet"
        self.cb, self.lfr, self.acted = self.bb, self.bb, {}
        self.lvl, self.count, self.seen = self.bb, 1, {}
        self.open_round()
        if self.to_act is None:  # tout le monde à tapis sur les blindes : aucun coup possible
            self.end_round(final=False)

    def action(self, x):
        k, p = x["k"], x["seat"]
        if self.phase == "post":
            self.begin_betting()
        if self.phase != "bet":
            return self.e(f"coup « {k} » hors d'un tour d'enchères ({self.phase})", x)
        if p != self.to_act:
            self.e(f"« {k} » de la place {p}, alors que c'est à {self.to_act} de parler", x)
            if p not in self.active():
                return
        b = self.bounds(p)
        self.decisions += 1
        if self.judge_auto and p != self.driven:
            self.check_auto(p, k, x, b)
        self.ahead.pop(p, None)
        if k == "fold":
            if x.get("by") in ("timeout", "clock", "offline", "away") and b["to_call"] == 0:
                self.e("couché d'office alors que la parole était gratuite", x)
            self.folded.add(p)
            self.acted.pop(p, None)
        elif k == "check":
            if b["to_call"]:
                self.e(f"parole alors qu'il y a {b['to_call']} à suivre", x)
            self.acted[p] = self.cb
            self.seen[p] = self.count
        elif k == "call":
            if not b["to_call"]:
                self.e("« suivre » alors que rien n'est à suivre", x)
            put = self.put(p, b["to_call"])
            if x.get("amount") != put:
                self.e(f"suivi de {x.get('amount')}, attendu {put}", x)
            self.acted[p] = self.cb
            self.seen[p] = self.count
        elif k in ("bet", "raise"):
            to = x.get("to")
            word = "bet" if self.cb == 0 else "raise"
            if k != word:
                self.e(f"coup nommé « {k} », attendu « {word} »", x)
            if not b["can_raise"]:
                self.e(f"relance interdite ({', '.join(b['why'])}) acceptée", x)
            else:
                top = self.sc[p] + self.stack[p]
                ok = b["min_to"] <= to <= b["max_to"] or (to == top and self.cb < to <= b["max_to"])
                if not ok:
                    self.e(f"relance à {to} hors des bornes [{b['min_to']}, {b['max_to']}]", x)
                if to % self.unit and to != top:
                    self.e("relance hors de l'unité", x)
                if self.pl and to == b["max_to"] and to < top:
                    self.stats["pl_max"] += 1
            self.raise_to(p, to, x)
        else:
            return
        self.stats["decisions"] += 1
        self.check_after(p, x)
        self.after_action(p)

    def check_auto(self, p, k, x, b):
        """Coup parti sans que le joueur touche : case d'avance (§ 7) ou absence / temps (« parole si gratuit,
        sinon couché »)."""
        tc, by = b["to_call"], x.get("by")
        if by:
            self.stats["auto_" + by] += 1
            want = "check" if tc == 0 else "fold"
            if k != want and by != "leave":
                self.e(f"coup d'office « {k} » ({by}), attendu « {want} »", x)
            return
        if p not in self.ahead:
            self.e(f"coup « {k} » parti sans case d'avance ni raison", x)
            return
        kind, seen = self.ahead[p]
        self.stats["ahead_" + kind] += 1
        free = tc == 0
        want = {"checkfold": "check" if free else "fold", "fold": "check" if free else "fold",
                "check": "check" if free else None, "callany": "check" if free else "call",
                "call": "call" if tc == seen and tc < self.stack[p] else None}[kind]
        if kind == "callany" and not free and tc >= self.stack[p]:
            want = None  # suivre demanderait tout le tapis : la case tombe
        if want is None:
            self.e(f"case d'avance « {kind} » (vu {seen}) jouée alors qu'elle devait tomber (à suivre {tc})", x)
        elif k != want:
            self.e(f"case d'avance « {kind} » (vu {seen}, à suivre {tc}) a joué « {k} », attendu « {want} »", x)

    def raise_to(self, p, to, x):
        put = self.put(p, to - self.sc[p])
        if x.get("amount") != put:
            self.e(f"relance : {x.get('amount')} ajoutés, attendu {put}", x)
        to = self.sc[p]
        if self.fl:
            if to - self.lvl >= self.size_fl() / 2:
                self.lvl = to
                self.count += 1
                if self.count == 4:
                    self.stats["fl_cap"] += 1
            else:
                self.stats["fl_short_allin"] += 1
        else:
            if to - self.cb >= self.lfr:
                self.lfr = to - self.cb
            else:
                self.stats["short_allin_raise"] += 1
        self.cb = max(self.cb, to)
        self.aggr = p
        self.acted[p] = self.cb
        self.seen[p] = self.count

    def check_after(self, p, x):
        if "stack" in x and x["stack"] != self.stack[p]:
            self.e(f"tapis après le coup {x['stack']}, attendu {self.stack[p]}", x)
        if "bet" in x and x["bet"] != self.sc[p]:
            self.e(f"mise du tour {x['bet']}, attendue {self.sc[p]}", x)
        if "allin" in x and bool(x["allin"]) != (p in self.allin):
            self.e("drapeau tapis faux", x)

    k_fold = k_check = k_call = k_bet = k_raise = action

    def after_action(self, p):
        if len(self.live()) == 1:
            self.to_act = None
            self.end_round(final=True)
            return
        self.to_act = self.next_after(p)
        if self.to_act is None:
            self.end_round(final=False)

    def end_round(self, final):
        self.phase = "end_round"
        self.pending_uncalled = uncalled(self.hc)
        self.uncalled_done = False
        self.final = final

    def k_uncalled(self, x):
        if self.phase == "bet" and self.to_act is not None and self.optional_alone(self.to_act):
            self.to_act = None
            self.end_round(final=len(self.live()) == 1)
        if self.phase != "end_round":
            return self.e("mise non suivie rendue en plein tour", x)
        exp = self.pending_uncalled
        if not exp:
            return self.e("mise rendue alors que tout a été suivi", x)
        p, amount = exp
        if (x["seat"], x["amount"]) != (p, amount):
            self.e(f"mise non suivie : place {x['seat']} reçoit {x['amount']}, attendu place {p} {amount}", x)
        self.stack[p] += amount
        self.hc[p] -= amount
        self.sc[p] -= amount
        if p in self.allin and self.stack[p]:
            self.allin.discard(p)
        if x.get("stack") != self.stack[p]:
            self.e(f"tapis après la mise rendue {x.get('stack')}, attendu {self.stack[p]}", x)
        self.uncalled_done = True
        self.stats["uncalled"] += 1

    def close_round_checks(self, x):
        if self.phase == "bet" and (self.to_act is None or self.optional_alone(self.to_act)):
            self.to_act = None
            self.end_round(final=len(self.live()) == 1)
        if self.phase == "end_round":
            if self.pending_uncalled and not self.uncalled_done:
                self.e(f"mise non suivie jamais rendue : {self.pending_uncalled}", x)
                p, amount = self.pending_uncalled
                self.stack[p] += amount
                self.hc[p] -= amount
                self.sc[p] -= amount
                self.allin.discard(p)
            self.phase = "collected"
            return True
        return self.phase == "collected"

    def k_collect(self, x):
        if not self.close_round_checks(x):
            return self.e(f"ramassage avant la fin du tour (à {self.to_act} de parler)", x)
        want = [a for a, _ in pots(self.hc, self.live())]
        got = [q["amount"] for q in x["pots"]]
        if got != want:
            self.e(f"pots ramassés {got}, attendus {want}", x)
        if x.get("pot_total") != self.pot_total():
            self.e(f"pot total {x.get('pot_total')}, attendu {self.pot_total()}", x)
        if len(want) >= 3:
            self.stats["side_pots_2plus"] += 1
        for q in self.live():
            self.sc[q] = 0

    def next_street(self):
        i = self.STREETS.index(self.street)
        return self.STREETS[i + 1] if i + 1 < 4 else None

    def k_discard(self, x):
        if self.cfg["variant"] != "pine":
            return self.e("défausse hors du Pineapple", x)
        if self.discarded:
            return self.e("deux défausses", x)
        if self.phase in ("bet", "end_round"):
            self.close_round_checks(x)
        want_at = 0 if self.cfg["discard_at"] == "preflop" else 3
        if len(self.board) != want_at:
            self.e(f"défausse avec {len(self.board)} cartes au tableau, attendu {want_at}", x)
        if sorted(x["seats"]) != sorted(self.live()):
            self.e(f"ont jeté {x['seats']}, attendu les joueurs en jeu {self.live()}", x)
        self.discarded = True
        self.discard_live = list(self.live())
        self.stats["discards"] += 1

    def k_board(self, x):
        if self.phase in ("bet", "end_round"):
            if not self.close_round_checks(x):
                return self.e(f"carte du tableau avant la fin du tour (à {self.to_act} de parler)", x)
        if self.phase not in ("collected", "runout"):
            return self.e(f"tableau en phase {self.phase}", x)
        nxt = self.next_street()
        if x["street"] != nxt:
            self.e(f"rue {x['street']}, attendue {nxt}", x)
        n = {"flop": 3, "turn": 1, "river": 1}.get(x["street"], 0)
        if len(x["cards"]) != n:
            self.e(f"{len(x['cards'])} cartes au {x['street']}, attendu {n}", x)
        if self.cfg["variant"] == "pine" and not self.discarded and len(self.live()) >= 2:
            due = 0 if self.cfg["discard_at"] == "preflop" else 3
            if len(self.board) >= due:
                self.e("tableau avant la défausse du Pineapple", x)
        self.board += list(x["cards"])
        allc = self.board + [c for p in self.dealt for c in self.dealt_hole.get(p, [])]
        if len(set(allc)) != len(allc):
            self.e("carte du tableau déjà servie", x)
        if self.runout:
            missing = [p for p in self.live() if p not in self.shown_at]
            if self.cfg["variant"] == "pine" and self.runout_board_len is not None and \
                    self.discard_board_len() > self.runout_board_len:
                first = self.discard_board_len()  # la carte jetée ne se montre jamais : on montre après la défausse
            else:
                first = self.runout_board_len
            if missing and first is not None and len(self.board) - n == first:
                self.e(f"déroulé à tapis : mains pas montrées avant la carte suivante {missing}", x)
        self.street = x["street"]
        self.ahead = {}  # nouvelle rue : toute case d'avance tombe
        self.sc = {p: 0 for p in self.dealt}
        self.cb, self.lfr, self.acted, self.aggr = 0, self.bb, {}, None
        self.lvl, self.count, self.seen = 0, 0, {}
        if self.runout:
            self.phase = "runout"
        else:
            self.phase = "bet"
            self.open_round()
            if self.runout:
                self.phase = "runout"

    def discard_board_len(self):
        return 0 if self.cfg["discard_at"] == "preflop" else 3

    def k_show(self, x):
        p = x["seat"]
        if self.done:
            self.stats["late_show"] += 1
            if x["cards"] != self.hole.get(p):
                self.e("cartes montrées après coup différentes des siennes", x)
            return
        if self.phase in ("bet", "end_round"):
            self.close_round_checks(x)
            if len(self.live()) >= 2 and len(self.active()) <= 1 and not self.runout and len(self.board) < 5:
                self.runout, self.runout_board_len = True, len(self.board)
                self.stats["runout"] += 1
        if p not in self.live():
            return self.e("main montrée d'un joueur couché", x)
        if p in self.shown_at:
            return self.e("main montrée deux fois", x)
        self.shows.append(p)
        self.shown_at[p] = len(self.board)
        self.show_cards = getattr(self, "show_cards", {})
        self.show_cards[p] = list(x["cards"])
        if self.cfg["variant"] == "pine" and len(x["cards"]) != 2:
            self.e("Pineapple : une main montrée doit avoir 2 cartes (la carte jetée ne se montre jamais)", x)
        if len(self.board) >= 3 and len(x["cards"]) in (2, 4):
            want = cat(best_for(self.cfg["variant"], x["cards"], self.board))
            got = label_cat(x.get("label", ""))
            if got is not None and got != min(want, SFLUSH):
                self.e(f"nom « {x.get('label')} », attendu la catégorie {want}", x)

    def k_muck(self, x):
        p = x["seat"]
        if p not in self.live() or p in self.shown_at:
            return self.e("main jetée d'un joueur qui n'est pas en jeu ou qui a montré", x)
        self.mucks.append(p)

    def final_hole(self, p):
        return self.show_cards[p] if p in getattr(self, "show_cards", {}) else self.hole.get(p, [])

    def key(self, p):
        hole = self.final_hole(p)
        if len(hole) + len(self.board) < 5:  # journal incohérent : l'erreur est déjà notée ailleurs
            return (HIGH, *sorted((rv(c) for c in hole + self.board), reverse=True))
        return best_for(self.cfg["variant"], hole, self.board)

    def expected_shows(self, pot_list, showdown):
        """Qui doit montrer et dans quel ordre (§ 4.3, § 6.7) ; None = on ne contrôle que l'ensemble."""
        live = self.live()
        if not showdown:
            return [], None
        if self.runout or self.cfg["open_showdown"]:
            return list(live), None
        first = self.aggr if self.aggr in live else None
        order = ([first] + [q for q in order_from(self.size, first, live)]) if first is not None \
            else order_from(self.size, self.button, live)
        order = list(dict.fromkeys(order))
        shown, best_in = [], {}
        for q in order:
            kq = self.key(q)
            must = False
            for i, (_, elig) in enumerate(pot_list):
                if q not in elig:
                    continue
                if self.cfg["tourney"] and any(r in self.allin for r in elig):
                    must = True
                if i not in best_in or kq >= best_in[i]:
                    must = True
            if must:
                shown.append(q)
                for i, (_, elig) in enumerate(pot_list):
                    if q in elig and (i not in best_in or kq > best_in[i]):
                        best_in[i] = kq
        return shown, order

    def k_award(self, x):
        if self.pots_award is None:
            if self.phase in ("bet", "end_round"):
                self.close_round_checks(x)
            if self.phase not in ("collected", "runout"):
                self.e(f"pot payé en phase {self.phase}", x)
            live = self.live()
            showdown = len(live) >= 2
            if showdown and len(self.board) != 5:
                self.e(f"abattage avec {len(self.board)} cartes au tableau", x)
            plist = pots(self.hc, live)
            self.pots_award = list(reversed(list(enumerate(plist))))
            self.showdown = showdown
            want_shown, order = self.expected_shows(plist, showdown)
            if set(self.shows) != set(want_shown):
                self.e(f"mains montrées {self.shows} ; attendu {want_shown}"
                       f"{' (ordre ' + str(order) + ')' if order else ''}")
            elif order is not None and self.shows != want_shown:
                self.e(f"ordre de l'abattage {self.shows}, attendu {want_shown}")
            if showdown and set(self.shows) | set(self.mucks) != set(live):
                self.e(f"abattage : ni montrée ni jetée {set(live) - set(self.shows) - set(self.mucks)}")
            if showdown and self.cfg["open_showdown"]:
                self.stats["open_showdown"] += 1
            if showdown and not self.cfg["open_showdown"] and self.mucks:
                self.stats["muck"] += 1
        if not self.pots_award:
            return self.e("pot payé en trop", x)
        i, (amount, elig) = self.pots_award.pop(0)
        if x["pot"] != i:
            self.e(f"pot n° {x['pot']} payé, attendu le n° {i} (de l'annexe vers le principal)", x)
        if x["amount"] != amount:
            self.e(f"pot de {x['amount']}, attendu {amount}", x)
        if self.showdown:
            keys = {q: self.key(q) for q in elig}
            top = max(keys.values())
            winners = [q for q in order_from(self.size, self.button, elig) if keys[q] == top]
        else:
            winners = list(elig)
        shares = split(amount, self.unit, winners)
        got = {w["seat"]: w["amount"] for w in x["winners"]}
        if got != shares:
            self.e(f"partage {got}, attendu {shares}", x)
        if len(winners) >= 2:
            self.stats["split"] += 1
            if (amount // self.unit) % len(winners):
                self.stats["odd_chip"] += 1
        for w, a in shares.items():
            self.stack[w] += a
        for w in x["winners"]:
            q = w["seat"]
            if q in self.stack and w.get("stack") != self.stack[q]:
                self.e(f"tapis de {q} après le pot {w.get('stack')}, attendu {self.stack[q]}", x)
            self.check_winner_info(q, w, x)
        self.awarded.append((i, amount, shares))
        if not self.pots_award:
            self.done = True
            self.phase = "done"
            self.check_auto_discards()
            total_in = sum(self.start.values())
            total_out = sum(self.stack.values())
            if total_in != total_out:
                self.e(f"jetons perdus ou créés dans la main : {total_in} → {total_out}")
            self.stats["hands"] += 1
            if self.showdown:
                self.stats["showdowns"] += 1

    def check_auto_discards(self):
        """§ 6.2 : carte jetée d'office : avant le flop, on garde la paire, sinon les deux plus hautes ; après le
        flop, la meilleure main avec le tableau."""
        for q in self.discard_live:
            if q in self.manual_discard:
                continue
            dealt, kept = self.dealt_hole.get(q, []), self.hole.get(q, [])
            if len(dealt) != 3 or len(kept) != 2:
                continue
            self.stats["auto_discard"] += 1
            if self.cfg["discard_at"] == "preflop":
                ranks = sorted((rv(c) for c in dealt), reverse=True)
                pair = next((r for r in ranks if ranks.count(r) >= 2), None)
                ok = (rv(kept[0]) == rv(kept[1]) == pair) if pair else \
                    sorted((rv(c) for c in kept), reverse=True) == ranks[:2]
            else:
                flop = self.board[:3]
                top = max(best(list(pr) + flop) for pr in combinations(dealt, 2))
                ok = best(kept + flop) == top
            if not ok:
                self.e(f"carte jetée d'office : {dealt} → garde {kept}, pas le bon choix (§ 6.2)")

    def check_winner_info(self, q, w, x):
        shown = q in self.shown_at and self.showdown
        if not shown:
            if any(w.get(f) not in (None, False) for f in ("cat", "five", "label")):
                self.e("gagnant non montré : cat / five / label publiés", x)
            return
        k = self.key(q)
        if w.get("cat") != cat(k):
            self.e(f"cat {w.get('cat')} pour la place {q}, attendu {cat(k)}", x)
        if cat(k) == ROYAL:
            self.stats["royal"] += 1
        want_t2 = self.cfg["variant"] != "plo" and trips2(self.final_hole(q) + self.board)
        if bool(w.get("trips2")) != want_t2:
            self.e(f"trips2 {w.get('trips2')} pour la place {q}, attendu {want_t2}", x)
        if want_t2:
            self.stats["trips2"] += 1
        five = w.get("five") or []
        hole = self.final_hole(q)
        if len(five) != 5 or len(set(five)) != 5 or not set(five) <= set(hole) | set(self.board):
            self.e(f"five {five} : pas 5 cartes de la main et du tableau", x)
        else:
            if self.cfg["variant"] == "plo" and len(set(five) & set(hole)) != 2:
                self.e(f"Omaha : five {five} n'utilise pas exactement 2 cartes privées", x)
            if best(five) != k:
                self.e(f"five {five} ne fait pas la meilleure main", x)
        lc = label_cat(w.get("label") or "")
        if lc is not None and lc != min(cat(k), SFLUSH):
            self.e(f"nom du gagnant « {w.get('label')} », attendu la catégorie {cat(k)}", x)
        self.stats[f"cat{cat(k)}"] += 1


# ───────────────────────────── une partie ─────────────────────────────
class Recorder:
    """Relit le journal d'une partie après chaque appel au moteur (`observe`), compare la vue à chaque décision
    (`decision`) et essaie des coups interdits sur une copie (`probe`)."""

    def __init__(self, g, poker, label="", check_post_stack=True):
        self.g, self.poker, self.label = g, poker, label
        self.errors, self.stats = [], Counter()
        self.last_n = 0
        self.driving = False
        self.last = None
        self.hand = None
        self.prev = None
        self.hands = []
        self.check_post_stack = check_post_stack
        self.busts = {}
        self.bust_new = set()
        self.bust_rows = []
        self.seat_gid = {}
        self.pre_gid = {}
        self.pre_state = {}  # place → (gid, statut, choix) à la fin de l'appel d'avant : ce que la donne a trouvé

    def err(self, msg):
        self.errors.append(f"[{self.label}] {msg}")

    def cfg(self):
        s = self.g["poker"]
        return {"variant": s["variant"], "structure": s["structure"], "discard_at": s["discard_at"], "sb": s["sb"],
                "bb": s["bb"], "unit": s["unit"], "tourney": s["format"] in ("tournoi", "eclair", "sprint"),
                "open_showdown": s["open_showdown"], "size": s["size"]}

    def observe(self):
        s = self.g["poker"]
        log = s["log"]
        pos = next((i for i in range(len(log) - 1, -1, -1) if self.last is not None and log[i] is self.last), None)
        if pos is not None:
            new = log[pos + 1:]
        else:
            new = [x for x in log if x["n"] > self.last_n]
            if new and self.last_n and new[0]["n"] != self.last_n + 1:
                self.stats["log_gaps"] += 1
                self.err(f"trou dans le journal : {self.last_n} → {new[0]['n']}")
                self.hand = None
        self.sync_holes()
        # places d'avant : un changement du nombre de places (à la donne) renumérote les places ; une entrée écrite
        # avant la donne suivante parle des places d'avant
        self.pre_gid = dict(self.seat_gid)
        self.seat_gid.update({i: t["gid"] for i, t in enumerate(s["seats"]) if t["gid"]})
        for i, x in enumerate(new):
            if x["k"] == "level" and x["n"] <= self.last_n:
                # SPEC § 9.6 : `n` croît sur toute la partie ; le champ `n` du niveau l'écrase. Compté seulement
                # (test dédié : test_the_log_number_always_grows_even_when_the_blinds_go_up), pour ne pas masquer
                # les autres écarts des tournois.
                self.stats["level_n_clobbered"] += 1
                self.last_n += 1  # elle a bien pris un numéro
            else:
                if self.last_n and x["n"] != self.last_n + 1:
                    self.stats["log_gaps"] += 1
                    self.err(f"trou dans le journal : {self.last_n} → {x['n']}")
                self.last_n = x["n"]
            self.last = x
            self.entry(x, new[i + 1:])
        self.sync_holes()
        self.check_alive()
        # « free » : entrée gratuite sans dette (retour, recharge) ; le choix « J'attends ma GB » ne compte pas
        # « sat_out » : levé (« in » gardé) ; à son retour la donne le sert comme un arrivant (« new »), jamais comme un
        # joueur qui continue
        self.pre_state = {i: (t["gid"], s["people"][t["gid"]]["status"],
                              "free" if s["people"][t["gid"]].get("free") else s["people"][t["gid"]].get("choice"),
                              bool(s["people"][t["gid"]].get("sat_out")))
                          for i, t in enumerate(s["seats"]) if t["gid"] in s["people"]}

    def check_alive(self):
        """§ 4.6 : place du 1er groupe des éliminés d'une main = joueurs encore en vie après la main + 1."""
        if not self.bust_new:
            return
        s = self.g["poker"]
        gone = {x for grp in s["busted"] for x in grp}
        pending = [x for x, p in s["people"].items() if p["stack"] == 0 and p.get("reentry") is not None
                   and x not in gone]
        for no in sorted(self.bust_new):
            rows = self.busts.get(no, [])
            if not rows:
                continue
            if pending:
                self.stats["bust_alive_skipped"] += 1
                continue
            last = {r["gid"]: next((h.no for h in reversed(self.hands) if r["gid"] in h.gids.values()), no)
                    for r in rows}
            if any(v != no for v in last.values()):
                # annoncé plus tard que la main où le tapis est tombé à 0 (re-entrée refusée, ou place en attente de
                # la réponse d'une re-entrée) : « en vie après la main » se lisait à la fin de CETTE main-là, plus
                # maintenant (un abandon entre-temps finit devant). L'ordre est vérifié par check_busts, la place par
                # check_ranking (journal = classement).
                self.stats["bust_alive_deferred"] += 1
                continue
            alive = sum(1 for x, p in s["people"].items()
                        if p["stack"] + s["hand_commit"].get(x, 0) > 0 and x not in gone)
            best_place = min(r["place"] for r in rows)
            self.stats["bust_alive_checked"] += 1
            if best_place != alive + 1:
                self.err(f"main {no} : meilleure place des éliminés {best_place}, attendu {alive + 1} "
                         f"({alive} encore en vie)")
        self.bust_new = set()

    def sync_holes(self):
        """Pineapple : la main gardée = la main servie moins la carte jetée (lue tant que la main est la même)."""
        s = self.g["poker"]
        h = self.hand
        if h is None or h.done or s["hand_no"] != h.no:
            return
        for seat, gid in h.gids.items():
            c = s["discarded"].get(gid)
            if c is not None:
                h.hole[seat] = [x for x in h.dealt_hole[seat] if x != c]

    def entry(self, x, later=()):
        k = x["k"]
        s = self.g["poker"]
        if k == "hand":
            self.pre_gid = {}
            self.close_hand()
            gid_at = {i: t["gid"] for i, t in enumerate(s["seats"])}
            start, hole = {}, {}
            for seat in x["dealt"]:
                gid = gid_at.get(seat)
                if gid is None or gid not in s["people"]:
                    self.err(f"main {x['hand_no']} : place servie {seat} sans joueur")
                    self.hand = None
                    return
                # tapis au départ = tapis maintenant + ce qu'il a mis depuis (journal de ce même appel)
                # − ce qui lui est revenu depuis ; jamais le champ `start` du moteur
                start[seat] = s["people"][gid]["stack"] + self.moved(seat, later)
                hole[seat] = list(s["hole"].get(gid, []))
            self.gids = {seat: gid_at[seat] for seat in x["dealt"]}
            if s["hand_no"] != x["hand_no"]:
                self.stats["hand_not_read"] += 1  # main entière dans un seul appel, cartes perdues : non jugée
                self.hand = None
                return
            cfg = self.cfg()
            self.hand = Hand(cfg, x, start, hole, self.err, self.stats, self.check_post_stack)
            self.hand.judge_auto = self.driving
            self.hand.gids = dict(self.gids)
            self.check_waiters(x)
            self.check_rotation(x)
            self.hands.append(self.hand)
            return
        if k == "bust":
            # tenue des comptes seulement (qui est cette place ?) : parmi l'occupant d'avant la donne et celui de
            # maintenant, celui qui est éliminé et pas encore compté
            done = {r["gid"] for r in self.bust_rows}
            who = [y for y in (self.pre_gid.get(x["seat"]), self.seat_gid.get(x["seat"])) if y]
            gid = next((y for y in who if y not in done and s["people"].get(y, {}).get("status") == "busted"),
                       who[0] if who else None)
            self.bust_rows.append({**x, "gid": gid})
            if self.hand is not None:
                self.busts.setdefault(self.hand.no, []).append({**x, "gid": gid})
                self.bust_new.add(self.hand.no)
            return
        if self.hand is not None:
            try:
                self.hand.feed(x)
            except Exception as exc:  # un journal que l'arbitre ne sait pas lire : c'est un écart aussi
                self.err(f"main {self.hand.no} : l'arbitre n'a pas pu relire « {k} » ({exc!r})")
                self.hand = None

    @staticmethod
    def moved(seat, later):
        out = 0
        for y in later:
            if y["k"] == "hand":
                break
            if y["k"] in ("post", "call", "bet", "raise") and y.get("seat") == seat:
                out += y.get("amount", 0)
            elif y["k"] == "uncalled" and y.get("seat") == seat:
                out -= y["amount"]
            elif y["k"] == "award":
                out -= sum(w["amount"] for w in y["winners"] if w["seat"] == seat)
        return out

    def close_hand(self):
        h = self.hand
        if h is not None and not h.done:
            self.stats["unfinished"] += 1  # main arrêtée en route (« Terminer la partie ») : pas jugée
        if h is not None:
            self.prev = h
        self.hand = None

    def check_rotation(self, x):
        """§ 3.3.2 : la GB avance, la PB prend la place de l'ancienne GB, le bouton celle de l'ancienne PB."""
        p, h = self.prev, self.hand
        if p is None or p.no + 1 != h.no or not p.done:
            return
        s = self.g["poker"]
        gid_at = {i: t["gid"] for i, t in enumerate(s["seats"])}
        if p.size != h.size:
            return self.check_rotation_resized(p, h, gid_at)
        # joueurs qui continuent (§ 3.3.1) : servis à la main d'avant SUR LA MÊME PLACE, pas à sec à sa fin (un
        # rechargé revient « new »), encore « in » juste avant la donne (qui change de place arrive, § 3.4) ;
        # moins de 2 : reprise (§ 3.3.2), D et PB se posent sur les deux servis juste avant la GB
        kept = {p.gids[q] for q in p.dealt if p.stack.get(q, 0) > 0}
        continuing = [q for q in h.dealt if gid_at.get(q) in kept and p.gids.get(q) == gid_at.get(q)
                      and self.pre_state.get(q, (None, "in", None, False))[1:4:2] == ("in", False)]
        if len(h.dealt) < 3 or len(p.dealt) < 2 or len(continuing) < 2:
            self.stats["rotation_skipped"] += 1
            return
        self.stats["rotation_checked"] += 1
        if h.sb_seat != p.bb_seat:
            self.err(f"main {h.no} : PB en {h.sb_seat}, attendu la place de l'ancienne GB {p.bb_seat}")
        if h.button != p.sb_seat and p.sb_seat != h.bb_seat:
            self.err(f"main {h.no} : bouton en {h.button}, attendu l'ancienne place de la PB {p.sb_seat}")
        payers = {p.gids[q] for q in p.payers}
        between = order_from(h.size, p.bb_seat, range(h.size))
        between = between[:between.index(h.bb_seat)] if h.bb_seat in between else []
        skipped = [q for q in between if q in h.dealt and gid_at.get(q) not in payers]
        if skipped:
            self.err(f"main {h.no} : la GB saute {skipped} (servis, pas payeurs) pour aller en {h.bb_seat}")

    def check_rotation_resized(self, p, h, gid_at):
        """Taille changée entre les deux mains : les places sont renumérotées (l'ordre autour de la table reste), la
        GB se suit donc par joueur : jamais la même deux fois de suite, jamais un servi de la main d'avant sauté."""
        kept = {p.gids[q] for q in p.dealt if p.stack.get(q, 0) > 0}
        now = {gid_at.get(q) for q in h.dealt} - {None}
        if len(h.dealt) < 3 or len(p.dealt) < 2 or len(kept & now) < 2:
            self.stats["rotation_skipped"] += 1
            return
        self.stats["rotation_checked"] += 1
        self.stats["rotation_resized"] += 1  # le banc tombe rarement sur ce cas : l'exemple écrit le garantit
        bbg, payers = gid_at.get(h.bb_seat), {p.gids[q] for q in p.payers}
        ring = [p.gids[q] for q in order_from(p.size, p.bb_seat, p.dealt)]  # après l'ancienne GB, elle en dernier
        if p.bb_seat in p.dealt and bbg == p.gids[p.bb_seat]:
            self.err(f"main {h.no} : {bbg} paie la GB deux fois de suite (taille {p.size} → {h.size})")
        between = ring[:ring.index(bbg)] if bbg in ring else []
        skipped = [x for x in between if x in now and x not in payers]
        if skipped:
            self.err(f"main {h.no} : la GB saute {skipped} (servis, pas payeurs) après un changement de taille")

    def check_waiters(self, x):
        """§ 3.3.2 étape 5 et SPEC-v3 § 4.8 : un arrivant qui a choisi « J'attends ma GB » n'est servi qu'à la GB, sauf
        tête-à-tête forcé (sans lui, un seul joueur à servir)."""
        h = self.hand
        gid_at = {i: t["gid"] for i, t in enumerate(self.g["poker"]["seats"])}
        waiters = [q for q in h.dealt if q != h.bb_seat and self.pre_state.get(q, (None,))[0] == gid_at.get(q)
                   and self.pre_state[q][1:3] == ("new", "wait")]
        self.stats["waiters_checked"] += 1
        if waiters and len(h.dealt) - len(waiters) >= 2:
            self.err(f"main {h.no} : {waiters} attend sa GB mais est servi hors de la GB "
                     f"(D {h.button}, PB {h.sb_seat}, GB {h.bb_seat})")

    # -- le bot joue
    def act(self, gid, kind, amount=0):
        s = self.g["poker"]
        self.observe()
        self.driving = True
        if self.hand is not None:
            self.hand.judge_auto = True
            self.hand.driven = self.poker._seat_of(s, gid)
        try:
            self.poker.act(self.g, gid, kind, self.poker._token(s), amount)
        finally:
            self.observe()
            if self.hand is not None:
                self.hand.driven = None

    def discard(self, gid, card):
        s = self.g["poker"]
        self.observe()
        self.poker.discard(self.g, gid, card, self.poker._token(s))
        if self.hand is not None:
            self.hand.manual_discard.add(self.poker._seat_of(s, gid))
        self.observe()

    def ahead(self, gid, kind):
        """Case d'avance cochée par un bot (hors de son tour)."""
        s = self.g["poker"]
        self.observe()
        tc = self.poker.to_call(s, gid)
        try:
            self.poker.ahead(self.g, gid, kind, tc, self.poker._token(s))
        except self.poker.PokerError:
            return False
        h = self.hand
        if h is not None and not h.done:
            seat = self.poker._seat_of(s, gid)
            h.ahead[seat] = (kind, tc)
            if h.to_call(seat) != tc:
                self.err(f"main {h.no} : case d'avance vue à {tc}, l'arbitre compte {h.to_call(seat)} à suivre")
        self.observe()
        return True

    # -- à chaque décision
    def decision(self, gid):
        """Compare ce que la vue propose au joueur qui a la parole à ce que permettent les règles."""
        self.observe()
        h = self.hand
        s = self.g["poker"]
        if h is None or h.done or h.phase not in ("bet", "post") or s["to_act"] != gid:
            return
        if h.phase == "post":
            h.begin_betting()
        seat = self.poker._seat_of(s, gid)
        if seat != h.to_act:
            self.err(f"main {h.no} : la table donne la parole à {seat}, l'arbitre à {h.to_act}")
            return
        v = self.poker.view(self.g, gid)
        me = v["me"]
        b = h.bounds(seat)
        self.stats["views"] += 1
        diffs = []
        for f in ("to_call", "can_check", "can_raise"):
            if me.get(f) != b[f]:
                diffs.append(f"{f} {me.get(f)} ≠ {b[f]}")
        if b["to_call"] and (me.get("call") or {}).get("amount") != b["call"]:
            diffs.append(f"suivre {(me.get('call') or {}).get('amount')} ≠ {b['call']}")
        if b["can_raise"] and me.get("can_raise"):
            for f in ("min_to", "max_to"):
                if me.get(f) != b[f]:
                    diffs.append(f"{f} {me.get(f)} ≠ {b[f]}")
        if not b["can_raise"] and len(b["why"]) == 1 and b["why"][0] in ("incomplete", "nobody", "cap") \
                and me.get("raise_why") != b["why"][0]:
            diffs.append(f"raise_why {me.get('raise_why')} ≠ {b['why'][0]}")
        if h.fl:
            if me.get("presets"):
                diffs.append("limite fixe : raccourcis proposés")
            if v.get("bets") != {"n": h.count, "max": 4}:
                diffs.append(f"bets {v.get('bets')} ≠ {{'n': {h.count}, 'max': 4}}")
        if b["why"] == ["incomplete"]:
            self.stats["no_reopen"] += 1
        if "cap" in b["why"]:
            self.stats["fl_cap_view"] += 1
        if diffs:
            self.err(f"main {h.no}, {h.street}, place {seat} : " + " ; ".join(diffs) +
                     f" (cb {h.cb}, lfr {h.lfr}, lvl {h.lvl}, n {h.count}, mise {h.sc[seat]}, tapis {h.stack[seat]})")
        made = me.get("made")
        if made and len(h.board) >= 3 and not made.get("preflop"):
            hole = [c["id"] for c in me.get("hole") or []]
            if hole:
                want = cat(best_for(h.cfg["variant"], hole, h.board))
                if made.get("cat") != want and not (want == ROYAL and made.get("cat") == SFLUSH):
                    self.err(f"main {h.no} : nom de ma main « {made.get('label')} » (cat {made.get('cat')}), "
                             f"attendu {want} avec {hole} / {h.board}")
                if len(hole) == 3:
                    self.stats["pine_three_named"] += 1
        return b

    def probe(self, gid, rng=None):
        """Sur une copie : les coups que la règle interdit doivent être refusés, les bornes exactes acceptées."""
        b = self.decision(gid)
        if not b:
            return
        h = self.hand
        poker = self.poker
        seat = h.to_act
        top = h.sc[seat] + h.stack[seat]
        tries = []
        if b["to_call"]:
            tries.append(("check", 0, False))
        if b["can_raise"]:
            tries += [("bet", b["min_to"], True), ("bet", b["max_to"], True)]
            if b["min_to"] - h.unit > h.cb and b["min_to"] < top:
                tries.append(("bet", b["min_to"] - h.unit, False))
            if b["max_to"] < top:
                tries.append(("bet", b["max_to"] + h.unit, False))
        else:
            if top > h.cb:
                tries.append(("bet", min(top, h.cb + max(h.lfr, h.bb)), False))
        for kind, amount, legal in tries:
            g2 = copy.deepcopy(self.g)
            try:
                poker.act(g2, gid, kind, poker._token(g2["poker"]), amount)
                ok = True
            except poker.PokerError:
                ok = False
            self.stats["probes"] += 1
            if ok != legal:
                self.err(f"main {h.no}, {h.street}, place {seat} : « {kind} {amount} » "
                         f"{'accepté' if ok else 'refusé'} alors que la règle le {'permet' if legal else 'interdit'} "
                         f"(bornes {b.get('min_to')}–{b.get('max_to')}, {b['why']})")

    # -- fin de main : places du tournoi
    def check_busts(self):
        """§ 4.6 : les éliminés d'une même main (celle où leur tapis est tombé à 0, même déclarés plus tard après une
        re-entrée refusée) sont rangés par tapis au départ de cette main, places consécutives ; une main plus tardive
        donne toujours de meilleures places."""
        def last_hand(gid):
            return next((h for h in reversed(self.hands) if gid in h.gids.values()), None)
        groups = {}
        for r in self.bust_rows:
            h = last_hand(r["gid"]) if r["gid"] else None
            if h is None:
                continue
            seat = next(q for q, x in h.gids.items() if x == r["gid"])
            groups.setdefault(h.no, []).append((r["gid"], h.start.get(seat), r["place"]))
        prev_best = None
        for no in sorted(groups):
            rows = groups[no]
            got = {gid: place for gid, _, place in rows}
            starts = {gid: st for gid, st, _ in rows}
            want = bust_places(starts, min(got.values()) - 1)
            if got != want:
                self.err(f"main {no} : places des éliminés {got}, attendu {want} (tapis au départ {starts})")
            if prev_best is not None and max(got.values()) >= prev_best:
                self.err(f"main {no} : éliminés plus tard mais classés {sorted(got.values())}, "
                         f"pas devant ceux d'avant ({prev_best}e)")
            prev_best = min(got.values())
            if len(rows) >= 2:
                self.stats["multi_bust"] += 1
                if len(set(starts.values())) < len(starts):
                    self.stats["multi_bust_tie"] += 1

    def check_ranking(self):
        s = self.g["poker"]
        if not s.get("ranking"):
            return
        place_of = {r["gid"]: r["place"] for r in s["ranking"]}
        self.stats["ranking_checked"] += 1
        # net = tapis final − donné (§ 4.1, invariant 1) : la somme vaut −removed ; qui abandonne (pendant une main
        # comme entre deux) repart à −donné, ses jetons sortent du jeu
        if sum(r["net"] for r in s["ranking"]) != -s["removed"]:
            self.err(f"classement : somme des nets {sum(r['net'] for r in s['ranking'])}, attendu {-s['removed']}")
        for r in s["ranking"]:
            st = s["people"].get(r["gid"], {})
            if st.get("quit") and r["net"] != -st["given"]:
                self.err(f"classement : abandon compté à {r['net']}, attendu {-st['given']}")
        for r in self.bust_rows:
            if r["gid"] in place_of and place_of[r["gid"]] != r["place"]:
                self.err(f"le journal classe la place {r['seat']} {r['place']}e, le classement final "
                         f"{place_of[r['gid']]}e")

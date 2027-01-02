"""Bots du poker (demande de l'admin du 01.01.2027) : cerveau app/bots/poker.py joué par le vrai tick de lecture.

Parties complètes, par la vraie route (addbot, pksit, start, GET de chaque téléphone) et une fausse horloge : 2 à 9
places, avec des humains qui jouent ou un animateur qui regarde sans s'asseoir, chaque niveau, tournoi et Éclair joués
jusqu'au bout, partie libre finie par l'animateur. À chaque lecture : invariants de tests/poker_kit.py (jetons), et
l'arbitre tests/poker_oracle.py relit le journal (mises, pots, gagnants, places). Aucun coup de bot refusé
(`bots_fail` jamais posé), aucun coup d'office (temps écoulé) pour un bot, et chaque coup de bot tombe après la
carte retournée et au moins 0,8 s de réflexion.
"""
import copy
import random
from types import SimpleNamespace

import pytest

from app import bots, games, main, poker
from app.bots import poker as brain
from tests import poker_oracle as ORACLE
from tests.bots_kit import HUMAN, Clock, act, bot_ids, bots_env, no_cheat, poll, request, table  # noqa: F401
from tests.poker_kit import invariants

pytestmark = pytest.mark.usefixtures("bots_env")


@pytest.fixture(autouse=True)
def seeded_deck(monkeypatch):
    monkeypatch.setattr(poker, "RNG", random.Random(1234))  # donnes rejouables (game() pose sa propre graine)

AUTO = {"timeout", "offline", "clock", "away", "leave"}  # coups joués d'office par la table (jamais pour un bot)
MOVES = ("fold", "check", "call", "bet", "raise", "allin")


def human_poker(g, gid):
    """Un téléphone qui joue vite et simplement : suit (ou parole), jette la carte conseillée, paie sa GB, recharge."""
    p = games.view(g, gid)["poker"]
    me = p["me"]
    if not me or g["phase"] == "end":
        return None
    if me["seat"] is None:
        free = [x["seat"] for x in p["seats"] if x.get("empty") and not x.get("offered")]
        return {"action": "pksit", "amount": free[0]} if me["can_sit"] and free and g["phase"] == "lobby" else None
    if me["return_choice"] == "ask":
        return {"action": "pkreturn", "target": "post"}
    stack = next(x["stack"] for x in p["seats"] if x.get("me"))
    if me["can_rebuy"] and not me["rebuy_pending"] and stack == 0:
        return {"action": "pkrebuy"}
    if me["discard"] and not me["discard"]["done"]:
        return {"action": "pkdiscard", "target": me["discard"]["suggested"], "guess": p["token"]}
    if not me["my_turn"] or not p["turn"] or p["turn"]["secs"] < 0.5:
        return None
    return {"action": "pkcall" if me["to_call"] else "pkcheck", "guess": p["token"]}


class Watch:
    """Arbitre + invariants + contrôles propres aux bots, après chaque lecture et chaque coup."""

    def __init__(self, g):
        self.g, self.rec = g, ORACLE.Recorder(g, poker, label=g["code"])
        self.bot_moves, self.bot_discards, self.seen_log, self.discards, self.due_at = 0, 0, 0, {}, None
        self.bot_kinds = {}

    def __call__(self):
        g, s = self.g, self.g["poker"]
        invariants(g)
        assert not g.get("bots_fail"), "coup de bot refusé par le moteur"
        h = self.rec.hand
        for x, c in s["discarded"].items():  # jetée par la personne (avant l'heure de la table) : dit à l'arbitre
            if self.discards.get(x) != c and h is not None and self.due_at and poker._now() < self.due_at:
                h.manual_discard.add(poker._seat_of(s, x))
                self.bot_discards += bots.is_bot(x)
        self.discards = dict(s["discarded"])
        self.due_at = s["due"]["at"] if s["due"] and s["due"]["kind"] == "discard" else None
        self.rec.observe()
        for e in s["log"]:
            if e["n"] <= self.seen_log:
                continue
            self.seen_log = e["n"]
            gid = s["seats"][e["seat"]]["gid"] if isinstance(e.get("seat"), int) and e["seat"] < len(s["seats"]) else None
            if gid and bots.is_bot(gid) and e["k"] in MOVES:
                assert e.get("by") not in AUTO, f"coup d'office pour un bot : {e}"
                self.bot_moves += 1
            if gid and bots.is_bot(gid) and e["k"] in ("sit", "rebuy"):
                self.bot_kinds[e["k"]] = self.bot_kinds.get(e["k"], 0) + 1

    def done(self):
        self.rec.observe()
        self.rec.check_busts()
        self.rec.check_ranking()
        assert not self.rec.errors, self.rec.errors[:5]
        assert self.rec.stats["hand_not_read"] == 0 and self.rec.hands, "aucune main jugée par l'arbitre"


def run(clock, g, humans, until, watch, player=human_poker, max_steps=8000):
    """play_out du kit, avec les contrôles de Watch, et l'heure de chaque coup de bot par rapport à la carte retournée."""
    for _ in range(max_steps):
        if until(g):
            return
        clock(0.5)
        for gid in humans:
            s = g["poker"]
            to_act, turn_at = s.get("to_act"), s.get("turn_at")
            seat, last = poker._seat_of(s, to_act) if to_act else None, s["log"][-1]["n"] if s.get("log") else 0
            poll(g, gid)
            if to_act and bots.is_bot(to_act):
                for e in g["poker"]["log"]:
                    if e["n"] > last and e.get("seat") == seat and e["k"] in MOVES and not e.get("by"):
                        assert e["t"] - turn_at >= 0.8 - 1e-6, f"coup de bot trop tôt : {e['t'] - turn_at:.2f} s"
            watch()
            if (move := player(g, gid)) is not None:
                act(g, gid, **copy.deepcopy(move))
                watch()
    s = g["poker"]
    raise AssertionError(f"partie bloquée : phase {g['phase']}, rue {s['street']}, main {s['hand_no']}, parole "
                         f"{s['to_act']}, assis {seated(g)}, joueurs {[p['id'] for p in g['players']]}, "
                         f"attente {g.get('bots_hold')}, échec {g.get('bots_fail')}")


def seated(g):
    return [x["gid"] for x in g["poker"]["seats"] if x["gid"]]


def game(seed, preset, n_humans, n_bots, level=None, watchers=0, hands=6, size=None):
    """Une partie complète. n_humans assis (dont l'animateur) ; watchers=1 : l'animateur regarde sans s'asseoir."""
    rng = random.Random(seed)
    saved = poker.RNG
    poker.RNG = random.Random(seed * 7919 + 17)
    try:
        with Clock() as clock:
            total = n_humans + watchers
            g = table("poker", humans=total, bots=n_bots, code=f"{seed % 10000:04d}", seed=seed)
            settings = {"preset": preset}
            if size:
                settings["size"] = size
            act(g, HUMAN, "pkset", settings=settings)
            humans = [p["id"] for p in g["players"] if not bots.is_bot(p)]
            for b in bot_ids(g):
                lv = level or rng.choice(bots.LEVELS)
                act(g, HUMAN, "botlevel", target=games.player(g, b)["pid"], guess=lv)
            sitters = humans[watchers:]
            for gid in sitters:
                free = [i for i, x in enumerate(g["poker"]["seats"]) if not x["gid"]]
                act(g, gid, "pksit", amount=free[0])
            watch = Watch(g)
            player = lambda g, gid: None if gid not in sitters else human_poker(g, gid)  # noqa: E731
            run(clock, g, humans, lambda g: len(seated(g)) == n_humans + n_bots, watch, player)
            assert set(bot_ids(g)) <= set(seated(g))
            act(g, HUMAN, "start")
            watch()
            fmt = g["poker"]["format"]
            if fmt == "libre":
                run(clock, g, humans, lambda g: g["poker"]["hand_no"] >= hands and g["poker"]["street"] == "between",
                    watch, player)
                act(g, HUMAN, "pkfinish")
            else:
                run(clock, g, humans, lambda g: g["phase"] == "end", watch, player)
            assert g["phase"] == "end"
            watch()
            watch.done()
            return g, watch
    finally:
        poker.RNG = saved


# ───────────────────────────── parties complètes (au moins 300) ─────────────────────────────
# Éclair (joué jusqu'au bout, court) surtout, parties libres de 4 mains sur tous les préréglages, et des tournois.
PRESETS = ("eclair", "decouverte", "eclair", "limite_fixe", "eclair", "omaha", "eclair", "crazy_pineapple", "classique",
           "tournoi")
CASES = []
for _i in range(300):
    _r = random.Random(_i)
    _preset = PRESETS[_i % len(PRESETS)]
    _cap = 6 if _preset == "eclair" else 9
    _watch = _i % 3 == 0                         # une partie sur trois : l'animateur regarde, seuls les bots jouent
    _bots = _r.randint(2 if _watch else 1, bots.MAX_BOTS)
    _humans = 0 if _watch else _r.randint(1, max(1, min(4, _cap - _bots)))
    _bots = min(_bots, _cap - _humans)
    _size = _r.randint(max(2, _humans + _bots), _cap)   # toutes les tailles de 2 à 9 places
    CASES.append((_i, _preset, _humans, _bots, _watch, _size))


@pytest.mark.parametrize("seed,preset,n_humans,n_bots,watch,size", CASES,
                         ids=[f"{c[0]}-{c[1]}-h{c[2]}-b{c[3]}-p{c[5]}{'-vue' if c[4] else ''}" for c in CASES])
def test_a_full_game_against_bots(seed, preset, n_humans, n_bots, watch, size):
    g, w = game(seed, preset, n_humans, n_bots, watchers=int(watch), size=size, hands=4)
    assert w.bot_moves > 0
    if poker.PRESETS[preset]["format"] != "libre":
        assert g["poker"]["ranking"] and len(g["poker"]["ranking"]) >= n_humans + n_bots


def test_levels_and_at_least_one_game_per_level_and_size():
    seen = {brain.profile(SimpleNamespace(level=lv, seed=f"{i:08x}"))["name"] for lv in bots.LEVELS for i in range(8)}
    assert seen == {"debutant", "serre", "appeleur", "agressif"}
    for lv in bots.LEVELS:  # chaque niveau seul contre un humain qui suit tout, tournoi Éclair joué jusqu'au bout
        g, w = game(5000 + bots.LEVELS.index(lv), "eclair", 1, 3, level=lv, size=4)
        assert w.bot_moves > 0 and g["poker"]["ranking"]
    sizes = {c[5] for c in CASES}
    assert sizes == set(range(2, 10)), sizes
    assert {c[2] + c[3] for c in CASES} == set(range(2, 10))  # 2 à 9 joueurs assis


# ───────────────────────────── cas à part ─────────────────────────────
def until_bot_turn(clock, g, watch):
    run(clock, g, [HUMAN], lambda g: bots.is_bot(g["poker"]["to_act"] or "") and g["poker"]["turn_at"] is not None,
        watch, human_poker)
    return g["poker"]["to_act"]


def started(seed=11, n_bots=3, preset="decouverte", size=6):
    """Table lancée : l'animateur assis, n_bots bots assis tout seuls."""
    g = table("poker", humans=1, bots=n_bots, code=f"{seed:04d}", seed=seed)
    act(g, HUMAN, "pkset", settings={"preset": preset, "size": size})
    act(g, HUMAN, "pksit", amount=0)
    return g


def test_the_bot_sees_only_its_own_phone():
    with Clock() as clock:
        g = started()
        watch = Watch(g)
        run(clock, g, [HUMAN], lambda g: len(seated(g)) == 4, watch, lambda g, gid: None)
        act(g, HUMAN, "start")
        b = until_bot_turn(clock, g, watch)

        def scramble(x):  # autres mains et paquet changés
            s = x["poker"]
            others = [k for k in s["hole"] if k != b]
            pool = [c for k in others for c in s["hole"][k]] + s["deck"]
            random.Random(3).shuffle(pool)
            for k in others:
                s["hole"][k], pool = pool[:len(s["hole"][k])], pool[len(s["hole"][k]):]
            s["deck"] = pool
        clock(5)  # sans lecture : le bot réfléchit depuis 5 s, son coup est dû
        for lv in bots.LEVELS:
            move = no_cheat(g, b, scramble, brain, lv)
            assert move and move["action"] in ("pkfold", "pkcheck", "pkcall", "pkbet")


def test_a_late_bot_sits_at_the_chosen_seat_and_plays_from_the_next_deal():
    with Clock() as clock:
        g = started(seed=12, n_bots=2)
        watch = Watch(g)
        run(clock, g, [HUMAN], lambda g: len(seated(g)) == 3, watch, lambda g, gid: None)
        act(g, HUMAN, "start")
        run(clock, g, [HUMAN], lambda g: g["poker"]["street"] == "preflop", watch, human_poker)
        s = g["poker"]
        hand = s["hand_no"]
        taken = next(i for i, x in enumerate(s["seats"]) if x["gid"])
        act(g, HUMAN, "addbot", amount=4)       # place libre choisie par l'animateur
        act(g, HUMAN, "addbot", amount=taken)   # place prise : la première libre
        late = bot_ids(g)[-2:]
        run(clock, g, [HUMAN], lambda g: all(poker._seat_of(g["poker"], x) is not None for x in late), watch, human_poker)
        assert poker._seat_of(s, late[0]) == 4
        assert poker._seat_of(s, late[1]) not in (4, taken)
        assert s["hand_no"] == hand and not set(late) & set(s["dealt"])  # pas servis dans la main en cours
        run(clock, g, [HUMAN], lambda g: set(late) <= set(g["poker"]["dealt"]) and g["poker"]["hand_no"] > hand,
            watch, human_poker)
        run(clock, g, [HUMAN], lambda g: g["poker"]["hand_no"] >= hand + 4 and g["poker"]["street"] == "between",
            watch, human_poker)
        act(g, HUMAN, "pkfinish")
        watch()
        watch.done()


@pytest.mark.parametrize("seed", range(13, 18))
def test_a_bot_removed_in_the_middle_of_a_hand_leaves_after_it(seed):
    poker.RNG = random.Random(seed)
    with Clock() as clock:
        g = started(seed=seed, n_bots=3)
        watch = Watch(g)
        run(clock, g, [HUMAN], lambda g: len(seated(g)) == 4, watch, lambda g, gid: None)
        act(g, HUMAN, "start")
        b = until_bot_turn(clock, g, watch)
        hand = g["poker"]["hand_no"]
        act(g, HUMAN, "removebot", target=games.player(g, b)["pid"])
        assert games.player(g, b)  # encore là : sa main va au bout
        run(clock, g, [HUMAN], lambda g: not games.player(g, b), watch, human_poker)
        assert g["poker"]["hand_no"] <= hand + 1 and poker._seat_of(g["poker"], b) is None
        run(clock, g, [HUMAN], lambda g: g["poker"]["hand_no"] >= hand + 3 and g["poker"]["street"] == "between",
            watch, human_poker)
        act(g, HUMAN, "pkfinish")
        watch()
        watch.done()


def test_the_bot_stays_under_the_table_clock_and_after_the_card_reveal():
    """Temps de réflexion de la table à 20 s : le bot joue toujours avant (jamais de coup d'office), et jamais pendant
    que la carte se retourne (turn.secs = 0) ; vérifié dans `run` pour chaque coup de bot."""
    with Clock() as clock:
        g = started(seed=14, n_bots=4, preset="classique")
        act(g, HUMAN, "pkset", settings={"think": 20, "bank": 0})
        watch = Watch(g)
        run(clock, g, [HUMAN], lambda g: len(seated(g)) == 5, watch, lambda g, gid: None)
        act(g, HUMAN, "start")
        run(clock, g, [HUMAN], lambda g: g["poker"]["hand_no"] >= 8 and g["poker"]["street"] == "between",
            watch, human_poker)
        act(g, HUMAN, "pkfinish")
        watch()
        watch.done()
        assert watch.bot_moves > 20


def view_for(me, seats=None, **over):
    base = {"phase": "play", "poker": {"token": "t1", "board": [], "table": {"variant": "nlhe"}, "turn": None,
                                       "seats": seats or [{"seat": 0, "me": True, "stack": 0, "bet": 0}], "me": me, **over}}
    return base


def ctx(level="normal", waited=10.0, seat=None):
    return SimpleNamespace(level=level, rng=random.Random(1), seed="0000abcd", n=1, waited=waited, mem={}, now=0.0, seat=seat)


def test_small_decisions_read_from_the_view():
    me = {"seat": 0, "return_choice": "ask", "can_rebuy": True, "rebuy_pending": False, "my_turn": False, "discard": None}
    assert brain.decide(view_for(me), ctx())["action"] == "pkreturn"
    me["return_choice"] = None
    assert brain.decide(view_for(me), ctx()) == {"action": "pkrebuy", "wait": pytest.approx(bots.think(ctx(), "evident") - 10)}
    me["rebuy_pending"] = True
    assert brain.decide(view_for(me), ctx()) is None  # rien à faire hors de son tour
    seats = [{"seat": 0, "empty": True, "offered": True}, {"seat": 1, "empty": True, "offered": False},
             {"seat": 2, "empty": True, "offered": False}]
    sit = {"seat": None, "can_sit": True}
    assert brain.decide(view_for(sit, seats), ctx(seat=2))["amount"] == 2
    assert brain.decide(view_for(sit, seats), ctx(seat=0))["amount"] == 1  # proposée à la liste d'attente
    assert brain.decide(view_for({"seat": None, "can_sit": False}, seats), ctx()) is None
    assert brain.decide({"phase": "end", "poker": {"me": sit}}, ctx()) is None


def test_the_bot_waits_for_the_card_and_stays_under_the_table_clock():
    me = {"seat": 0, "my_turn": True, "to_call": 0, "can_check": True, "call": None, "can_raise": False, "min_to": None,
          "max_to": None, "presets": [], "hole": [{"id": "2S"}, {"id": "7D"}], "discard": None, "return_choice": None,
          "can_rebuy": False}
    seats = [{"seat": 0, "me": True, "stack": 500, "bet": 0}]
    c = ctx(waited=5.0)
    during = brain.decide(view_for(me, seats, turn={"secs": 0.0, "limit": 0}), c)
    assert during["wait"] >= 0.8  # la carte se retourne encore : le temps d'armement ne compte pas
    late = brain.decide(view_for(me, seats, turn={"secs": 1.5, "limit": 3}), c)
    assert late["wait"] <= 3 - brain.MARGIN - 1.5 + 1e-9
    assert "amount" not in during and during["guess"] == "t1"


def test_no_bot_is_added_to_stand_for_ever():
    with Clock() as clock:
        g = started(seed=15, n_bots=1, size=3)
        watch = Watch(g)
        run(clock, g, [HUMAN], lambda g: len(seated(g)) == 2, watch, lambda g, gid: None)
        act(g, HUMAN, "addbot")  # la 3e place
        with pytest.raises(main.HTTPException) as e:
            act(g, HUMAN, "addbot")  # plus de place : refus en clair, jamais un bot debout
        assert e.value.status_code == 409 and e.value.detail == brain.FULL
        run(clock, g, [HUMAN], lambda g: len(seated(g)) == 3, watch, lambda g, gid: None)
    with Clock() as clock:
        g = started(seed=16, n_bots=2, preset="eclair", size=5)
        run(clock, g, [HUMAN], lambda g: len(seated(g)) == 3, Watch(g), lambda g, gid: None)
        act(g, HUMAN, "start")
        with pytest.raises(main.HTTPException) as e:
            act(g, HUMAN, "addbot")  # Éclair lancé : inscriptions fermées
        assert e.value.detail == brain.CLOSED


def test_the_first_to_speak_waits_for_the_cards_to_be_dealt():
    me = {"seat": 0, "my_turn": True, "to_call": 10, "can_check": False, "call": {"amount": 10, "allin": False},
          "can_raise": False, "min_to": None, "max_to": None, "presets": [], "hole": [{"id": "2S"}, {"id": "7D"}],
          "discard": None, "return_choice": None, "can_rebuy": False}
    seats = [{"seat": 0, "me": True, "stack": 500, "bet": 0}]
    v = view_for(me, seats, street="preflop", turn={"secs": 0.3, "limit": 0}, log=[{"k": "deal", "age": 0.3}])
    assert brain.decide(v, ctx())["wait"] >= brain.DEAL_SECS - 0.3 + 0.8 - 1e-9
    v = view_for(me, seats, street="preflop", turn={"secs": 0.3, "limit": 0}, log=[{"k": "deal", "age": 9.0}])
    assert brain.decide(v, ctx())["wait"] < 3.5


def test_a_bot_reloads_its_empty_stack_and_pays_its_way_back(monkeypatch):
    """Partie libre avec recharges : un bot à tapis vide recharge (gratuit) par le vrai tick et rejoue."""
    played = {}
    decide = brain.decide

    def spy(view, c):
        move = decide(view, c)
        if move and move["wait"] <= 0:
            played[move["action"]] = played.get(move["action"], 0) + 1
        return move
    monkeypatch.setattr(brain, "decide", spy)
    for seed in range(6000, 6040):
        saved, poker.RNG = poker.RNG, random.Random(seed)
        try:
            with Clock() as clock:
                g = started(seed=seed % 10000, n_bots=3, size=4)
                for b in bot_ids(g):
                    act(g, HUMAN, "botlevel", target=games.player(g, b)["pid"], guess="fort")
                act(g, HUMAN, "pkset", settings={"blinds": "25/50", "start_stack": 50 * 50})  # tapis courts
                watch = Watch(g)
                run(clock, g, [HUMAN], lambda g: len(seated(g)) == 4, watch, lambda g, gid: None)
                act(g, HUMAN, "start")
                run(clock, g, [HUMAN], lambda g: watch.bot_kinds.get("rebuy") or g["poker"]["hand_no"] >= 25
                    and g["poker"]["street"] == "between", watch, human_poker)
                if watch.bot_kinds.get("rebuy"):
                    hand = g["poker"]["hand_no"]
                    run(clock, g, [HUMAN], lambda g: g["poker"]["hand_no"] >= hand + 2 and g["poker"]["street"] == "between",
                        watch, human_poker)
                    act(g, HUMAN, "pkfinish")
                    watch()
                    watch.done()
                    break
        finally:
            poker.RNG = saved
    assert played.get("pkrebuy"), played


# ───────────────────────────── testeur indépendant (02.01) ─────────────────────────────
def test_a_tournament_refuses_a_bot_once_someone_is_out_and_takes_one_before():
    """Le moteur ferme les inscriptions du tournoi dès la 1re élimination : un bot ajouté resterait debout. Avant
    (niveau ouvert, personne dehors), le bot ajouté s'assoit et entre à la donne suivante."""
    with Clock() as clock:
        g = started(seed=21, n_bots=2, preset="tournoi", size=9)
        watch = Watch(g)
        run(clock, g, [HUMAN], lambda g: len(seated(g)) == 3, watch, lambda g, gid: None)
        act(g, HUMAN, "start")
        run(clock, g, [HUMAN], lambda g: g["poker"]["hand_no"] >= 2, watch, human_poker)
        assert not g["poker"]["busted"] and brain.refuse(games.view(g, "")) is None
        act(g, HUMAN, "addbot")
        late = bot_ids(g)[-1]
        run(clock, g, [HUMAN], lambda g: poker._seat_of(g["poker"], late) is not None, watch, human_poker)
        for b in bot_ids(g):
            act(g, HUMAN, "botlevel", target=games.player(g, b)["pid"], guess="fort")
        run(clock, g, [HUMAN], lambda g: g["poker"]["busted"] or g["phase"] == "end", watch, human_poker)
        assert g["phase"] == "play" and g["poker"]["busted"]
        with pytest.raises(main.HTTPException) as e:
            act(g, HUMAN, "addbot")
        assert e.value.status_code == 409 and e.value.detail == brain.CLOSED


def test_new_bots_follow_the_same_registration_rule_as_new_humans():
    with Clock() as clock:
        g = started(seed=15, n_bots=2, preset="tournoi", size=5)
        run(clock, g, [HUMAN], lambda g: len(seated(g)) == 3, Watch(g), lambda g, gid: None)
        act(g, HUMAN, "start")
        s = g["poker"]
        assert brain.refuse(games.view(g, "")) is None
        # Un abandon peut laisser les sommes de jetons inchangées. Le moteur fait foi.
        s["busted"].append("ancien")
        assert brain.refuse(games.view(g, "")) == brain.CLOSED
        s["busted"].clear()
        s["level"] = s["late_levels"]
        assert brain.refuse(games.view(g, "")) == brain.CLOSED


def test_the_bot_waits_while_no_human_is_there_and_never_times_out():
    """Temps de la table à 20 s : l'humain s'en va pendant le tour d'un bot (la télé lit seule), revient 60 s plus
    tard ; aucun coup d'office pour le bot, et son coup tombe après le retour, avec sa réflexion."""
    with Clock() as clock:
        g = started(seed=22, n_bots=3, preset="classique")
        act(g, HUMAN, "pkset", settings={"think": 20, "bank": 0})
        watch = Watch(g)
        run(clock, g, [HUMAN], lambda g: len(seated(g)) == 4, watch, lambda g, gid: None)
        act(g, HUMAN, "start")
        b = until_bot_turn(clock, g, watch)
        last = g["poker"]["log"][-1]["n"]
        main.store.last_seen[HUMAN] = clock.t - 1000
        for _ in range(120):
            clock(0.5)
            main.tv_game(g["code"], request())
        assert g.get("bots_hold") and g["poker"]["to_act"] == b and g["poker"]["log"][-1]["n"] == last
        back = clock.t
        run(clock, g, [HUMAN], lambda g: g["poker"]["to_act"] != b, watch, human_poker)
        move = next(e for e in g["poker"]["log"] if e["n"] > last and e["k"] in MOVES)
        assert not move.get("by") and move["t"] - back >= 0.8 - 1e-6
        run(clock, g, [HUMAN], lambda g: g["poker"]["street"] == "between", watch, human_poker)
        act(g, HUMAN, "pkfinish")
        watch()
        watch.done()


def test_sprint_needs_three_seated_players_including_bots():
    with Clock() as clock:
        g = started(seed=13, n_bots=1, preset="sprint", size=3)
        watch = Watch(g)
        run(clock, g, [HUMAN], lambda g: len(seated(g)) == 2, watch, lambda g, gid: None)
        with pytest.raises(main.HTTPException) as exc:
            act(g, HUMAN, "start")
        assert "3 joueurs" in exc.value.detail
        act(g, HUMAN, "addbot")
        run(clock, g, [HUMAN], lambda g: len(seated(g)) == 3, watch, lambda g, gid: None)
        act(g, HUMAN, "start")
        assert len(g["poker"]["dealt"]) == 3
        assert brain.refuse(games.view(g, HUMAN)) == brain.CLOSED


def test_sprint_two_humans_and_a_bot_wait_for_everyone_to_be_present():
    with Clock() as clock:
        g = table("poker", humans=2, bots=1)
        other = "human-00000001"
        act(g, HUMAN, "pkset", settings={"preset": "sprint"})
        act(g, HUMAN, "pksit", amount=0)
        act(g, other, "pksit", amount=1)
        run(clock, g, [HUMAN, other], lambda g: len(seated(g)) == 3, Watch(g), lambda g, gid: None)
        games.set_away(g, other, other, True)
        lobby = games.view(g, HUMAN)["poker"]["lobby"]
        assert not lobby["can_start"] and "2/3" in lobby["why"]
        with pytest.raises(main.HTTPException, match="3 joueurs"):
            act(g, HUMAN, "start")
        games.set_away(g, other, other, False)
        act(g, HUMAN, "start")
        assert set(g["poker"]["dealt"]) == {HUMAN, other, *bot_ids(g)}

"""Bots : défauts trouvés par la relecture du 02.01.2027 (un test par défaut, rouge avant la correction).

Lecture au nom d'un bot, ⏭ de l'animateur sur un bot, bot fautif qui bloquait les autres, attente sans lecteur, points
du poker en salle, niveaux du Président, Rapidité du Quiz."""
import copy
import random
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import bots, games, main, poker
from app.bots import president as pbrain
from app.bots import quiz as qbrain
from tests.bots_kit import HUMAN, Clock, act, bot_ids, bots_env, human_president, poll, request, table  # noqa: F401

pytestmark = pytest.mark.usefixtures("bots_env")


@pytest.fixture
def brains():
    posed = []

    def put(kind, module):
        posed.append(kind)
        bots.register(kind, module)
    yield put
    for kind in posed:
        bots.register(kind, None)


# ── lecture GET avec l'identifiant d'un bot : vue de spectateur ──
def test_reading_with_a_bot_id_never_gives_its_hand():
    g = table("president", humans=2, bots=1, start=True)
    bot = bot_ids(g)[0]
    v = main.game_state(g["code"], request(), guest_id=bot)
    assert not (v.get("president") or {}).get("hand"), "la main du bot est lisible par GET"


def test_reading_with_a_bot_id_never_renames_it():
    g = table("president", humans=2, bots=1)
    bot = bot_ids(g)[0]
    main.game_state(g["code"], request(), guest_id=bot, name="Camille")
    assert games.player(g, bot)["name"] == "Bip 🤖"


def test_an_admin_reading_with_a_bot_id_never_makes_it_a_lead(monkeypatch):
    g = table("president", humans=2, bots=1)
    bot = bot_ids(g)[0]
    monkeypatch.setattr(main, "is_admin", lambda request: True)
    main.game_state(g["code"], request(), guest_id=bot)
    assert bot not in g.get("leads", [])


# ── ⏭ de l'animateur : jamais pour jouer à la place d'un bot (sauf bot en panne) ──
def president_bot_turn(clock, g):
    s = g["president"]
    for _ in range(400):
        if g["phase"] == "play" and bots.is_bot(s["turn"] or ""):
            return s["turn"]
        clock(0.5)
        poll(g)
        if (m := human_president(g, HUMAN)):
            act(g, HUMAN, **m)
    raise AssertionError("jamais le tour d'un bot")


def test_the_host_never_skips_a_bot_turn_in_president():
    with Clock() as clock:
        g = table("president", humans=1, bots=2, start=True)
        bot = president_bot_turn(clock, g)
        tok = games.view(g, HUMAN)["president"]["token"]
        with pytest.raises(HTTPException) as e:
            act(g, HUMAN, "prskip", guess=tok)
        assert e.value.status_code == 409 and g["president"]["turn"] == bot
        games.player(g, bot)["bot"]["stuck"] = True  # bot en panne : l'animateur peut alors sauter son tour
        act(g, HUMAN, "prskip", guess=tok)
        assert g["president"]["turn"] != bot


def test_the_host_never_forces_a_bot_to_stand_in_blackjack():
    with Clock() as clock:
        g = table("blackjack", humans=1, bots=1)
        act(g, HUMAN, "start")
        act(g, HUMAN, "bet", amount=10)
        bj = g["bj"]
        for _ in range(200):
            clock(0.5)
            poll(g)
            if g["phase"] == "play" and bj["turn"] is not None:
                if bots.is_bot(bj["seats"][bj["turn"]]):
                    break
                act(g, HUMAN, "stand")
        assert bj["turn"] is not None and bots.is_bot(bj["seats"][bj["turn"]])
        cards = copy.deepcopy(bj["hands"][bj["seats"][bj["turn"]]])
        with pytest.raises(HTTPException) as e:
            act(g, HUMAN, "skip")
        assert e.value.status_code == 409 and bj["hands"][bj["seats"][bj["turn"]]] == cards


# ── un bot fautif n'attend que lui ──
def test_a_failing_bot_never_blocks_the_others_and_ends_up_stuck(brains):
    first = {}

    def decide(view, ctx):
        if view["phase"] != "q":
            return None
        me = view["me"]["pid"]
        first.setdefault("pid", me)
        return {"action": "qans", "amount": 99 if me == first["pid"] else 0, "guess": view["quiz"]["token"]}
    brains("quiz", SimpleNamespace(ACTIONS={"qans"}, decide=decide, pace=lambda v: {"gap": 0, "min_gap": 0, "batch": True}))
    with Clock() as clock:
        g = table("quiz", humans=1, bots=2)
        act(g, HUMAN, "start")
        for _ in range(12):
            clock(0.5)
            poll(g)
        good = [b for b in bot_ids(g) if games.player(g, b)["pid"] != first["pid"]]
        assert good and set(good) <= set(g["quiz"]["cur"]["answers"]), "le bon bot n'a pas pu répondre"
        for _ in range(40):
            clock(0.5)
            poll(g)
        bad = next(p for p in g["players"] if p.get("bot") and p["pid"] == first["pid"])
        assert bad["bot"]["stuck"]
        me = next(p for p in main.full_view(g, HUMAN, request())["players"] if p["pid"] == first["pid"])
        assert me.get("bot_stuck") is True


# ── personne ne lit pendant l'absence : l'attente commence quand même au départ du dernier humain ──
def test_no_reader_at_all_while_away_still_holds_the_clocks(brains):
    brains("quiz", SimpleNamespace(ACTIONS={"qans"}, decide=lambda v, c: None))
    with Clock() as clock:
        g = table("quiz", humans=1, bots=1)
        act(g, HUMAN, "qset", settings={"time": 60})
        act(g, HUMAN, "start")
        poll(g)
        left, r0 = g["quiz"]["cur"]["end"] - clock.t, g["round"]
        clock(600)  # téléphone fermé 10 min, pas de télé : aucune lecture
        main.game_state(g["code"], request(), guest_id=HUMAN)  # il rouvre : son signe de vie arrive avec cette lecture
        assert g["round"] == r0 and g["phase"] == "q", "la partie a avancé sans humain"
        # il a été « en ligne » encore ONLINE_WINDOW s après son dernier signe de vie, puis plus rien n'a couru
        assert g["quiz"]["cur"]["end"] - clock.t == pytest.approx(left - main.ONLINE_WINDOW, abs=1.5)


# ── poker dans la salle : points parmi les humains ──
def test_poker_points_count_only_the_humans():
    from tests.test_bots_poker import Watch, run, seated
    other = "human-00000001"
    with Clock() as clock:
        g = table("poker", humans=2, bots=2, code="0021", seed=21)
        act(g, HUMAN, "pkset", settings={"preset": "tournoi", "size": 6})
        act(g, HUMAN, "pksit", amount=0)
        act(g, other, "pksit", amount=1)
        run(clock, g, [HUMAN, other], lambda g: len(seated(g)) == 4, Watch(g), lambda g, gid: None)
        act(g, HUMAN, "start")
        s = g["poker"]
        b1, b2 = bot_ids(g)
        for gid in (other, b1, HUMAN):
            s["people"][gid]["stack"] = 0
        s["busted"] = [[other], [b1], [HUMAN]]  # b2 1er, Ana 2e, b1 3e, l'autre humain 4e
        poker._finish(g, s)
        # parmi les humains : Ana 1re sur 2 (1 point), l'autre 2e (0) ; avant : Ana 4 − 2 = 2 (les bots comptaient)
        assert s["scores"].get(HUMAN) == 1 and s["scores"].get(other) == 0, s["scores"]
        assert not any(bots.is_bot(x) for x in s["scores"])


# ── Président : « Fort » joue toujours le conseil, « Normal » laisse parfois filer un pli ──
def pview(hand, hint_cards, pile=True):
    return {"phase": "play", "president": {"my_turn": True, "token": "t1", "hand": [{"id": c} for c in hand],
                                           "hint": {"cards": hint_cards}, "pile": [{"cards": ["3h"]}] if pile else None,
                                           "turn_secs": 0}}


def pctx(level, n):
    return SimpleNamespace(level=level, rng=random.Random(f"ab:{n}"), seed="ab", n=n, waited=0.0, mem={}, now=0.0, seat=None)


def test_strong_president_bot_plays_its_twos_instead_of_keeping_them():
    v = pview(["2h", "JK1", "5c", "7d", "9s", "Kd"], ["2h"])
    for n in range(50):
        assert pbrain.decide(v, pctx("fort", n))["action"] == "prplay"


def test_normal_president_bot_sometimes_lets_a_trick_go_but_never_its_last_cards():
    v = pview(["5c", "7d", "9s", "Kd", "Qh"], ["7d"])
    passes = sum(pbrain.decide(v, pctx("normal", n))["action"] == "prpass" for n in range(300))
    assert 20 < passes < 80, passes
    last = pview(["7d"], ["7d"])
    assert all(pbrain.decide(last, pctx("normal", n))["action"] == "prplay" for n in range(100))


# ── Quiz, Rapidité : un humain qui lit normalement a sa chance ──
@pytest.mark.parametrize("dur", [8, 12, 20])
def test_speed_bots_never_answer_in_the_first_half_of_the_question(dur):
    v = {"phase": "q", "quiz": {"settings": {"mode": "speed"}, "token": "q1",
                                "q": {"text": "x", "theme": "", "d": 1, "choices": ["a", "b", "c", "d"], "dur": dur,
                                      "left": dur, "mine": None, "locked": False, "out": False}}}
    for level in bots.LEVELS:
        waits = [qbrain.decide(v, pctx(level, n))["wait"] for n in range(200)]
        assert min(waits) >= max(4.0, dur / 2) - 1e-9 and max(waits) <= dur - qbrain.MARGIN + 1e-9, (level, min(waits))


# ── retour après une longue absence sans lecteur, dans chaque jeu à bots et chaque phase : rien ne casse ──
@pytest.mark.parametrize("kind", sorted(bots.BOT_GAMES))
@pytest.mark.parametrize("stage", ["lobby", "play", "end"])
def test_coming_back_after_a_silence_never_breaks_a_game(kind, stage):
    with Clock() as clock:
        g = table(kind, humans=1, bots=2)
        if kind == "poker":
            act(g, HUMAN, "pksit", amount=0)
            for _ in range(20):
                clock(0.5)
                poll(g)
        if stage != "lobby":
            act(g, HUMAN, "start")
            if kind == "blackjack":
                act(g, HUMAN, "bet", amount=10)
            for _ in range(6):
                clock(0.5)
                poll(g)
        if stage == "end":
            g["phase"] = "end"
        clock(600)  # téléphone verrouillé 10 min, personne ne lit
        v = main.game_state(g["code"], request(), guest_id=HUMAN)
        assert v["type"] == kind and not g.get("bots_hold")
        for _ in range(10):
            clock(0.5)
            poll(g)


def test_the_tv_reading_first_after_a_silence_still_holds_the_clocks(brains):
    brains("quiz", SimpleNamespace(ACTIONS={"qans"}, decide=lambda v, c: None))
    with Clock() as clock:
        g = table("quiz", humans=1, bots=1)
        act(g, HUMAN, "qset", settings={"time": 60})
        act(g, HUMAN, "start")
        poll(g)
        left, r0 = g["quiz"]["cur"]["end"] - clock.t, g["round"]
        clock(600)
        main.tv_game(g["code"], request())  # la télé se rallume la première
        main.game_state(g["code"], request(), guest_id=HUMAN)
        assert g["round"] == r0 and g["phase"] == "q"
        assert g["quiz"]["cur"]["end"] - clock.t == pytest.approx(left - main.ONLINE_WINDOW, abs=1.5)

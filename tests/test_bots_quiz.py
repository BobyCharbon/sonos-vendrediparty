"""Bots du Quiz (app/bots/quiz.py) : parties complètes jouées par des bots, dans les 5 modes, avec et sans humains qui
répondent, de 2 joueurs à la table pleine de bots ; vue du téléphone seulement, moment de réponse, justesse par niveau,
classement général sans bot."""
import copy
import json
import logging
import random

import pytest
from fastapi import HTTPException

from app import bots, games, main, quiz
from app.bots import quiz as brain
from app import quizbank as qb
from tests.bots_kit import HUMAN, Clock, Spy, act, bot_ids, bots_env, no_cheat, play_out, poll, table  # noqa: F401

pytestmark = pytest.mark.usefixtures("bots_env")
H2 = "human-00000001"
MODES = ("classic", "speed", "survival", "chrono", "ladder")
SETTINGS = {"classic": {"count": 5, "time": 8}, "speed": {"count": 5, "time": 8}, "survival": {"lives": 1, "time": 8},
            "chrono": {"chrono": 30}, "ladder": {}}


@pytest.fixture(autouse=True)
def stats(monkeypatch, tmp_path):
    monkeypatch.setattr(quiz, "STATS_PATH", tmp_path / "quiz_stats.json")
    return tmp_path / "quiz_stats.json"


@pytest.fixture
def answers(monkeypatch):
    """Chaque réponse arrivée au moteur : qui, mode, temps écoulé / restant, juste ou non, refus éventuel."""
    log = []
    real = quiz.answer

    def spy(g, gid, choice, rng=random, tok=""):
        row = {"gid": gid, "mode": g["quiz"]["settings"]["mode"], "phase": g["phase"], "choice": choice}
        quiz.tick(g, rng)
        if g["phase"] == "q":
            c = g["quiz"]["cur"]
            row.update(t=games.time.time() - c["start"], left=c["end"] - games.time.time(), ok=choice == c["ans"],
                       d=qb.BY_ID[c["qid"]]["d"], dur=g["quiz"]["settings"]["time"])
        elif g["phase"] == "run" and gid in g["quiz"]["personal"]:
            P = g["quiz"]["personal"][gid]
            q = P["q"]
            row.update(t=games.time.time() - q["start"], left=q["end"] - games.time.time(), ok=choice == q["ans"],
                       d=qb.BY_ID[q["qid"]]["d"], between=bool(P.get("between")), done=P["done"],
                       dur=quiz.LADDER_TIME if row["mode"] == "ladder" else None)
        try:
            real(g, gid, choice, rng, tok)
        except Exception as e:
            row["refused"] = str(e)
            log.append(row)
            raise
        log.append(row)

    monkeypatch.setattr(quiz, "answer", spy)
    return log


def human_quiz(rng, silent=False):
    """Un humain : répond au hasard 2 à 5 s après l'arrivée de la question (silent : en ligne, ne répond jamais)."""
    def play(g, gid):
        if silent:
            return None
        v = games.view(g, gid)["quiz"]
        if g["phase"] == "q":
            q = v["q"]
            if q["mine"] is not None or q["locked"] or q["out"] or q["dur"] - q["left"] < 2 + 3 * rng.random():
                return None
            return {"action": "qans", "amount": rng.randrange(4), "guess": v["token"]}
        if g["phase"] == "run":
            me = v.get("me") or {}
            if me.get("done") or "between_in" in me or not me.get("q") or rng.random() < 0.5:
                return None
            return {"action": "qans", "amount": rng.randrange(4), "guess": v["token"]}
        return None
    return play


def game(mode, humans=1, nbots=2, seed=1, level="normal", theme=None, **extra):
    random.seed(seed)  # tirage des questions rejouable
    g = table("quiz", humans=humans, bots=nbots, seed=seed)
    for b in bot_ids(g):
        act(g, HUMAN, "botlevel", target=games.player(g, b)["pid"], guess=level)
    act(g, HUMAN, "qset", settings={"mode": mode, **SETTINGS[mode], **extra, **({"themes": [theme]} if theme else {})})
    act(g, HUMAN, "start")
    return g


def run(g, clock, humans=(HUMAN,), seed=1, silent=False):
    rng = random.Random(seed)
    play_out(g, clock, humans=humans, human=human_quiz(rng, silent), step=1.0, max_steps=4000)


def check_game(g, log, nbots):
    assert g["phase"] == "end"
    assert not g.get("bots_fail"), "un coup de bot a été refusé"
    mine = [r for r in log if bots.is_bot(r["gid"])]
    assert not [r for r in mine if "refused" in r], [r for r in mine if "refused" in r][:3]
    for r in mine:
        assert r["t"] >= (brain.SPEED_FIRST if r["mode"] == "speed" else brain.FIRST) - 1e-6, r  # Contre-la-montre compris
        if r["phase"] == "q" or r["mode"] == "ladder":
            assert r["left"] >= 1.0 - 1e-6, r
        assert not r.get("between") and not r.get("done"), r
    for gid, P in g["quiz"]["personal"].items():
        assert not bots.is_bot(gid) or P["jokers"] == ["5050", "swap"], "un bot a pris un joker"


# --- Parties complètes ---------------------------------------------------------------------------------------------

CASES = [(mode, humans, nbots, level, silent, seed)
         for mode in MODES
         for humans, nbots, silent in ((1, 1, False), (1, 1, True), (1, 3, False), (2, 2, False), (1, 5, True), (2, 5, False))
         for level in bots.LEVELS
         for seed in (1, 2, 3, 4)]


@pytest.mark.parametrize("mode,humans,nbots,level,silent,seed", CASES)
def test_full_quiz_games_against_bots(mode, humans, nbots, level, silent, seed, answers, caplog, stats):
    caplog.set_level(logging.WARNING)
    with Clock() as clock:
        extra = {"lives": 1 + seed % 3} if mode == "survival" else {"time": (8, 15)[seed % 2]} if mode != "chrono" and mode != "ladder" else {}
        g = game(mode, humans, nbots, seed=seed, level=level, **extra)
        run(g, clock, humans=(HUMAN, H2)[:humans], seed=seed, silent=silent)
    check_game(g, answers, nbots)
    assert not [r for r in caplog.records if "Bot " in r.getMessage()]
    mine = [r for r in answers if bots.is_bot(r["gid"])]
    assert mine, "les bots n'ont jamais répondu"
    data = json.loads(stats.read_text())["players"] if stats.exists() else {}
    assert not [k for k, x in data.items() if "🤖" in x["name"] or k.startswith("bot:")], "un bot au classement général"
    wins = sum(x["wins"] for x in data.values())
    if humans == 1:
        assert wins == 0, "une victoire au classement avec un seul humain"
    elif any(s["n"] for gid, s in g["quiz"]["scores"].items() if not bots.is_bot(gid)):
        top = quiz.board(g)[0][0]
        assert wins == (0 if bots.is_bot(top) else 1)


def test_there_are_at_least_300_full_games():
    assert len(CASES) >= 300


# --- Justesse et moment ----------------------------------------------------------------------------------------------

def test_accuracy_follows_the_level_and_the_difficulty(answers):
    """Beaucoup de questions Classique à 5 bots : justesse mesurée = 45 / 65 / 80 % − 10 points par cran de d."""
    seen = {}
    for level in bots.LEVELS:
        for seed in range(6):
            with Clock() as clock:
                g = game("classic", 1, 5, seed=100 + seed, level=level, count=20)
                run(g, clock, seed=seed, silent=True)
            for r in answers:
                if bots.is_bot(r["gid"]):
                    seen.setdefault((level, r["d"]), []).append(r["ok"])
            answers.clear()
    for (level, d), oks in seen.items():
        if len(oks) >= 60:
            assert abs(sum(oks) / len(oks) - brain.chance(level, d)) < 0.13, (level, d, len(oks), sum(oks) / len(oks))
    assert sum(len(v) for v in seen.values()) >= 1500


def test_accuracy_per_level_and_difficulty_within_four_points():
    """Vraies questions de la banque, choix mélangés, 50/50 une fois sur deux : justesse à ±4 points de la règle (un cran
    de d = 10 points, invisible au test des parties), erreurs jamais sur un choix retiré."""
    rng = random.Random(5)
    by_d = {d: [q for q in qb.BY_ID.values() if q["d"] == d] for d in (1, 2, 3)}
    for level in bots.LEVELS:
        for d, pool in by_d.items():
            ok = 0
            for i in range(1500):
                q = rng.choice(pool)
                choices = [q["a"], *q["w"]]
                rng.shuffle(choices)
                cut = rng.sample([j for j in range(4) if choices[j] != q["a"]], 2) if i % 2 else []
                v = {"phase": "q", "quiz": {"settings": {"mode": "classic"}, "token": "q1",
                                            "q": {"text": q["q"], "theme": qb.THEMES[q["t"]][0], "d": d, "choices": choices, "cut": cut,
                                                  "dur": 20, "left": 20, "mine": None, "locked": False, "out": False}}}
                a = brain.decide(v, ctx_of(level, i))["amount"]
                assert a not in cut
                ok += choices[a] == q["a"]
            assert abs(ok / 1500 - brain.chance(level, d)) < 0.04, (level, d, ok / 1500)


def test_answer_moment_spreads_over_the_question_and_keeps_a_second(answers):
    for mode in ("classic", "speed"):
        with Clock() as clock:
            g = game(mode, 1, 5, seed=5, count=12, time=20)
            run(g, clock, silent=True)
    ts = [r["t"] for r in answers if bots.is_bot(r["gid"]) and r["mode"] == "classic"]
    assert min(ts) >= 1.5 and max(ts) <= 19.0 and max(ts) - min(ts) > 8, (min(ts), max(ts))
    speed = [r["t"] for r in answers if bots.is_bot(r["gid"]) and r["mode"] == "speed"]
    assert speed and min(speed) >= 3.0


def test_short_question_of_8_s_still_leaves_a_second():
    v = {"phase": "q", "quiz": {"settings": {"mode": "classic"}, "token": "q1",
                                "q": {"text": "x", "theme": "", "d": 1, "choices": ["a", "b", "c", "d"], "dur": 8, "left": 8,
                                      "mine": None, "locked": False, "out": False}}}
    for level in bots.LEVELS:
        for n in range(40):
            ctx = ctx_of(level, n)
            assert 1.5 <= brain.decide(v, ctx)["wait"] <= 6.0
    v["quiz"]["q"]["left"] = 0.9
    assert brain.decide(v, ctx_of("normal", 0)) is None


def test_chrono_end_never_makes_the_bot_answer_in_a_rush():
    """Contre-la-montre, dernières secondes : le rythme n'est jamais raccourci (avant : réponses toutes les 0,5 s), et
    s'il ne resterait pas 1 s au moment prévu, le bot laisse filer."""
    def view(left):
        return {"phase": "run", "quiz": {"settings": {"mode": "chrono"}, "token": "p3", "deadline_in": left,
                                         "me": {"done": False, "q": {"text": "x", "theme": "", "d": 1, "choices": ["a", "b", "c", "d"],
                                                                     "dur": 30, "left": left, "cut": []}}}}
    for level in bots.LEVELS:
        for n in range(40):
            for left in (30.0, 6.0, 4.0, 3.0, 2.5):
                move = brain.decide(view(left), ctx_of(level, n))
                assert move is None or (move["wait"] >= brain.FIRST and left - move["wait"] >= brain.LAST), (level, left, move)
            assert brain.decide(view(1.4), ctx_of(level, n)) is None
        assert brain.decide(view(30.0), ctx_of(level, 0, waited=20.0))["wait"] < 0  # armé depuis longtemps : il répond


def test_answer_moments_never_pile_up_on_a_floor():
    """Rapidité 8 s : le moment est tiré dans ses bornes, jamais ramené pile sur 3,0 s (avant : 4 bots forts sur 10 y
    tombaient ensemble, et le premier de la liste gagnait deux fois plus souvent)."""
    for mode, first in (("speed", brain.SPEED_FIRST), ("classic", brain.FIRST)):
        v = {"phase": "q", "quiz": {"settings": {"mode": mode}, "token": "q1",
                                    "q": {"text": "x", "theme": "", "d": 1, "choices": ["a", "b", "c", "d"], "dur": 8, "left": 8,
                                          "mine": None, "locked": False, "out": False}}}
        for level in bots.LEVELS:
            waits = [brain.decide(v, ctx_of(level, n))["wait"] for n in range(400)]
            assert min(waits) >= first - 1e-9 and max(waits) <= 8 - brain.MARGIN + 1e-9
            assert sum(w < first + 0.05 for w in waits) < 20, (mode, level)


def ctx_of(level, n, waited=0.0):
    from types import SimpleNamespace
    return SimpleNamespace(level=level, rng=random.Random(f"ab:{n}"), seed="ab", n=n, waited=waited, mem={}, now=0.0, seat=None)


def test_several_bots_answer_in_the_same_read():
    """Phase simultanée : trois bots dus répondent dans UNE lecture (batch), un seul coup chacun."""
    with Clock() as clock:
        g = game("classic", 1, 3, seed=9, time=30)
        for p in g["players"]:
            if bots.is_bot(p):
                p["bot"].update(since=clock.t - 100, n=1)
        clock(26)  # au-delà du moment le plus tardif d'un bot normal (85 % de 30 s)
        main.store.last_seen[HUMAN] = clock.t
        g["bots_seen"] = 0
        brains = bots.brain("quiz")
        assert bots.pace(brains, json.loads(json.dumps(games.view(g, bot_ids(g)[0]))))["batch"]
        poll(g)
        assert set(g["quiz"]["cur"]["answers"]) == set(bot_ids(g))


# --- Vue du téléphone seulement ---------------------------------------------------------------------------------------

def test_the_bot_never_reads_the_answer_kept_by_the_server():
    with Clock() as clock:
        g = game("classic", 1, 1, seed=3, time=20)
        b = bot_ids(g)[0]
        clock(18.5)  # tous les niveaux ont répondu à ce moment-là : le coup part

        def scramble(other):
            other["quiz"]["cur"]["ans"] = (other["quiz"]["cur"]["ans"] + 1) % 4

        for level in bots.LEVELS:
            assert no_cheat(g, b, scramble, brain, level)["action"] == "qans"


def test_paliers_bot_never_reads_its_personal_answer():
    with Clock() as clock:
        g = game("ladder", 1, 1, seed=3)
        b = bot_ids(g)[0]
        clock(28.5)

        def scramble(other):
            q = other["quiz"]["personal"][b]["q"]
            q["ans"] = (q["ans"] + 1) % 4

        assert no_cheat(g, b, scramble, brain, "fort")["action"] == "qans"


def test_views_of_a_question_in_progress_never_carry_the_answer():
    spy = Spy(brain)
    bots.register("quiz", spy)
    try:
        with Clock() as clock:
            g = game("classic", 1, 2, seed=4)
            run(g, clock, silent=True)
    finally:
        bots.register("quiz", None)
    qs = [v for v in spy.views if v["phase"] == "q"]
    assert qs and not any("correct" in v["quiz"]["q"] or "dist" in v["quiz"]["q"] for v in qs)


def test_the_bank_lookup_finds_every_question_in_any_order():
    rng = random.Random(0)
    for q in qb.BY_ID.values():
        choices = [q["a"], *q["w"]]
        rng.shuffle(choices)
        assert brain.right_index(q["q"], qb.THEMES[q["t"]][0], choices) == choices.index(q["a"]), q["id"]
    assert brain.right_index("Question inconnue ?", "", ["a", "b", "c", "d"]) is None


def test_unknown_question_still_gets_an_answer_without_a_refusal():
    v = {"phase": "q", "quiz": {"settings": {"mode": "classic"}, "token": "q1",
                                "q": {"text": "??", "theme": "", "d": 2, "choices": ["a", "b", "c", "d"], "dur": 20, "left": 20,
                                      "mine": None, "locked": False, "out": False}}}
    move = brain.decide(v, ctx_of("fort", 1))
    assert move["action"] == "qans" and move["amount"] in range(4) and move["guess"] == "q1"


# --- Ce que le bot ne fait pas ------------------------------------------------------------------------------------------

def test_nothing_to_do_outside_a_question_or_after_answering():
    base = {"settings": {"mode": "ladder"}, "token": "p1b"}
    assert brain.decide({"phase": "lobby", "quiz": base}, ctx_of("normal", 0)) is None
    assert brain.decide({"phase": "rev", "quiz": base}, ctx_of("normal", 0)) is None
    q = {"text": "x", "theme": "", "d": 1, "choices": ["a", "b", "c", "d"], "dur": 30, "left": 20, "cut": []}
    assert brain.decide({"phase": "run", "quiz": {**base, "me": {"q": q, "between_in": 3.0, "done": False}}}, ctx_of("normal", 0)) is None
    assert brain.decide({"phase": "run", "quiz": {**base, "me": {"q": q, "done": True}}}, ctx_of("normal", 0)) is None
    for key in ("mine", "locked", "out"):
        view = {"phase": "q", "quiz": {**base, "q": {**q, "mine": None, "locked": False, "out": False, key: 1}}}
        assert brain.decide(view, ctx_of("normal", 0)) is None
    assert brain.ACTIONS == {"qans"}, "pas de joker, ni d'arrêt, ni de pause"


def test_no_bot_when_the_quiz_is_played_with_sips():
    g = games.new_game("quiz", HUMAN, "Ana", code="4343", sips=1)
    games.join(g, HUMAN, "Ana")
    main.store.session.games["4343"] = g
    main.store.last_seen[HUMAN] = games.time.time()
    with pytest.raises(HTTPException) as e:
        act(g, HUMAN, "addbot")
    assert "gorgées" in str(e.value.detail) and not bot_ids(g)


def test_a_bot_win_never_counts_and_two_humans_are_needed_for_a_win(stats):
    with Clock() as clock:
        g = game("classic", 2, 1, seed=11, level="fort")
        run(g, clock, humans=(HUMAN, H2), seed=11)
    data = json.loads(stats.read_text())["players"]
    assert len(data) == 2 and all("🤖" not in x["name"] for x in data.values())
    top = quiz.board(g)[0][0]
    assert sum(x["wins"] for x in data.values()) == (0 if bots.is_bot(top) else 1)


def test_the_game_copy_is_never_touched_by_the_brain():
    with Clock():
        g = game("classic", 1, 1, seed=2)
        view = json.loads(json.dumps(games.view(g, bot_ids(g)[0])))
        before = copy.deepcopy(view)
        brain.decide(view, ctx_of("normal", 0))
        assert view == before

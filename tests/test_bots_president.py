"""Banc du Président contre des bots (SPEC-bots § 9.4-2) : 300 manches complètes au hasard, de 3 à 6 joueurs, 1 ou 2
humains qui suivent le conseil de leur vue, bots de tous niveaux. Chaque manche va jusqu'au classement, sans aucun coup
de bot refusé ; les bots ne jouent jamais avant le plancher du socle."""
import random

import pytest

from app import bots, games
from tests.bots_kit import HUMAN, Clock, act, bot_ids, bots_env, play_out, table  # noqa: F401

pytestmark = pytest.mark.usefixtures("bots_env")

CASES = []
for _i in range(300):
    _r = random.Random(_i)
    _size = _r.randint(3, 6)
    _humans = _r.randint(1, min(2, _size - 1))
    CASES.append((_i, _humans, _size - _humans, _r.choice(bots.LEVELS)))


@pytest.mark.parametrize("seed,humans,nbots,level", CASES, ids=[f"{c[0]}-h{c[1]}-b{c[2]}-{c[3]}" for c in CASES])
def test_a_full_president_round_against_bots(seed, humans, nbots, level):
    with Clock() as clock:
        g = table("president", humans=humans, bots=nbots, code=f"{seed:04d}", seed=seed)
        for b in bot_ids(g):
            act(g, HUMAN, "botlevel", target=games.player(g, b)["pid"], guess=level)
        act(g, HUMAN, "start")
        people = [p["id"] for p in g["players"] if not bots.is_bot(p)]
        log = play_out(g, clock, humans=people)
        assert g["phase"] == "end" and not g.get("bots_fail"), "coup de bot refusé"
        ranking = games.view(g, HUMAN)["president"]["ranking"]
        assert len(ranking) == humans + nbots
        assert any(who == HUMAN for who, _ in log if who != "tick")

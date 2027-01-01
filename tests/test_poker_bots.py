"""Poker, vrais bots (SPEC-v3 § 10) : parties jouées par des bots à profils (tests/poker_bots.py) sur les 7 préréglages,
chaque combinaison Format × Variante × Mises permise (Pineapple : défausse avant et après le flop), toutes les tailles
de 2 à 9 places, réglages changés en pleine main, tournois joués jusqu'au bout. À chaque étape : invariants du kit,
confidentialité, limite fixe, Pineapple, rythme des cartes, gagnants des pots, réglages en attente, places du journal.

Court par défaut (< 60 s) ; POKER_BOTS_HANDS=… mains par partie libre pour une plus longue série. La graine et la
commande de reproduction sont dans le message d'échec. Longue série : `python -m tests.poker_bots --seeds 0:5000 …`."""
import json
import os
import re

import pytest

from tests import poker_bots as B

HANDS = int(os.environ.get("POKER_BOTS_HANDS", "8"))


# Écarts du moteur déjà rapportés (jamais corrigés ici) : la partie qui ne tombe QUE sur eux est « xfail » ; tout
# autre écart fait échouer le test. Retirer la ligne une fois le moteur corrigé.
KNOWN = {}


def check(rec, set_rate=None, **kw):
    bad = [{k: v for k, v in f.items() if k != "tb"} for f in rec["findings"]]
    new = [f for f in bad if not any(rx.search(f["msg"]) for rx, _ in KNOWN.values())]
    assert not new, json.dumps({"seed": rec["seed"], "settings": rec["settings"], "findings": new,
                                "repro": B.repro(rec["seed"], HANDS, quick=True, priv=1, set_rate=set_rate, **kw)},
                               ensure_ascii=False, indent=1)
    rec["known"] = sorted({why for f in bad for rx, why in KNOWN.values() if rx.search(f["msg"])})
    return rec


def known(*recs):
    """À la fin du test, après ses propres contrôles : xfail si la partie n'a croisé que des écarts connus."""
    why = sorted({w for r in recs for w in r.get("known", [])})
    if why:
        pytest.xfail("écart connu du moteur : " + " ; ".join(why))


def play(seed, set_rate=None, **kw):
    spec = B.make_spec(seed, quick=True, **kw)
    if set_rate:
        spec["set_rate"] = set_rate
    return check(B.Run(spec, HANDS).play(), set_rate=set_rate, **kw)


@pytest.mark.parametrize("preset", B.PRESETS)
def test_each_preset_is_played_by_bots(preset):
    recs = [play(seed * 100 + B.PRESETS.index(preset), preset=preset) for seed in (1, 2)]
    for rec in recs:
        assert rec["hands"] >= 1, rec
        if poker_format(preset) != "libre":
            assert rec["stats"].get("tourney.finished") == 1, rec["stats"]
    known(*recs)


@pytest.mark.parametrize("combo", B.COMBOS, ids=["/".join(c) for c in B.COMBOS])
def test_each_format_variant_and_structure(combo):
    rec = play(1000 + B.COMBOS.index(combo), combo=combo)
    if combo[0] != "libre":  # un tournoi se joue toujours jusqu'au bout
        assert rec["stats"].get("tourney.finished") == 1, rec["stats"]
    assert rec["hands"] >= 1, rec
    known(rec)


@pytest.mark.parametrize("size", range(2, 10))
def test_every_table_size(size):
    combo = ("libre", ["nlhe", "plo", "pine"][size % 3], "nl", "flop")
    rec = play(2000 + size, combo=combo, size=size, n=size)
    assert rec["stats"].get(f"games.size.{size}") == 1, rec["stats"]
    known(rec)


def test_settings_changed_in_the_middle_of_hands_apply_at_the_next_deal():
    total, recs = {}, []
    for seed in range(3000, 3006):
        rec = play(seed, set_rate=.12, combo=("libre", "nlhe", "nl", "flop"), size=6, n=4)
        recs.append(rec)
        for k, v in rec["stats"].items():
            total[k] = total.get(k, 0) + v
    assert total.get("set.queued", 0) >= 5 and total.get("set.applied", 0) >= 3, total
    known(*recs)


def test_a_nine_player_tournament_is_played_to_the_end():
    rec = check(B.Run(B.make_spec(4000, preset="tournoi", n=9), HANDS).play(), preset="tournoi", n=9)
    assert rec["stats"].get("tourney.finished") == 1, rec["stats"]
    assert rec["stats"].get("bust", 0) >= 2, rec["stats"]
    known(rec)


def poker_format(preset):
    return B.poker.PRESETS[preset]["format"]

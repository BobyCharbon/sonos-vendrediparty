"""Poker : l'arbitre indépendant (tests/poker_oracle.py) juge des parties entières jouées par des bots, et les exemples
chiffrés de SPEC-v3 § 4 et de regles.md.

1. L'arbitre seul, sans le moteur : évaluateur (double brelan, trois paires, roue, Omaha 2 + 3, Pineapple E1), pots
   300 / 400 / 200 rendus, 150 rendus + 200 + 250, jeton impair 40 / 35, 35 / 35 / 30, 55 / 50, places E2 ; et un
   journal faussé d'un jeton : l'arbitre doit le voir (il ne juge pas dans le vide).
2. Comparaison de l'évaluateur avec poker_hands sur des mains tirées au hasard (signe de la comparaison seulement).
3. Exemples rejoués sur le moteur par act() et la vue : FL1 à FL10, E1, E2, E3 (35, 120, 250), pots, jeton impair,
   abattage ouvert allumé et éteint, trips2 du didacticiel.
4. Parties de bots (prudent, bavard, agressif, toujours à tapis, au hasard) : chaque format × variante × mises permise,
   2 à 9 joueurs, tapis tirés au hasard ; chaque main relue par l'arbitre ; à chaque décision, la vue comparée aux
   bornes de l'arbitre, et des coups interdits essayés sur une copie. Tous les écarts sont rassemblés puis rapportés
   d'un coup (graine, main). POKER_ORACLE_HANDS=… pour une longue série.
"""
import copy
import os
import random
from collections import Counter
from itertools import combinations

import pytest

from app import games, poker
from app import poker_hands as H
from tests import poker_oracle as O
from tests.poker_kit import Clock, gid, make, rig

HANDS = int(os.environ.get("POKER_ORACLE_HANDS", "600"))


# ───────────────────────── 1. l'arbitre seul ─────────────────────────
def k(s):
    return O.best(s.split())


def test_evaluator_double_trips_is_a_full_and_other_rules_examples():
    assert k("KS 8D KH KD 8C 8H 2S") == (O.FULL, 13, 8)  # deux brelans : full aux Rois par les 8
    assert k("KS KD KH 8C 8H 8S 2D") == (O.FULL, 13, 8)
    assert O.trips2("KS 8D KH KD 8C 8H 2S".split())
    assert O.trips2("7S 7H 7D KC KH KS 2D".split()) and k("7S 7H 7D KC KH KS 2D") == (O.FULL, 13, 7)
    assert k("AS AD 9C 9H 4S 4D KC") == (O.TWO, 14, 9, 13)  # trois paires : la 3e ne compte pas
    assert k("AS 2D 3C 4H 5S 9D KC") == (O.STRAIGHT, 5)  # roue
    assert k("AS 2S 3S 4S 5S 9D KC") == (O.SFLUSH, 5)
    assert O.cat(k("AS KS QS JS 10S 2D 3C")) == O.ROYAL
    assert k("AS KS QS JS 9S 10D 3C") == (O.FLUSH, 14, 13, 12, 11, 9)
    board = "KS QS JS 5S 2D".split()
    assert O.best_omaha("AS 3D 4C 9D".split(), board)[0] == O.HIGH  # une seule pique en main : pas de couleur
    assert O.best_omaha("AC 3D 4C 9D".split(), "7S 7H 7D 7C KH".split()) == (O.TRIPS, 7, 14, 9)
    assert O.best_omaha("AS AD 3C 4H".split(), "KS KH KD 5C 2D".split()) == (O.FULL, 13, 14)
    assert O.best_omaha("AS AD AC KH".split(), "2S 7H 9D JC QD".split())[:2] == (O.PAIR, 14)
    # E1 : Crazy Pineapple au flop, encore 3 cartes
    assert O.best_for("pine", "AS KS QS".split(), "JD 10C 2H".split())[0] == O.HIGH
    assert O.best_for("pine", "AS AD KC".split(), "KD KH 2S".split())[:2] == (O.TRIPS, 13)


def test_evaluator_agrees_with_poker_hands_on_random_hands():
    rng = random.Random(7)
    deck = H.deck()
    for _ in range(4000):
        cards = rng.sample(deck, 9)
        a, b, board = cards[:2], cards[2:4], cards[4:]
        mine = (O.best(a + board) > O.best(b + board)) - (O.best(a + board) < O.best(b + board))
        ka, kb = H.best(a + board)[0], H.best(b + board)[0]
        assert mine == (ka > kb) - (ka < kb), (a, b, board)
        assert O.best(a + board)[0] == ka[1], (a, board)
    for _ in range(800):
        cards = rng.sample(deck, 13)
        a, b, board = cards[:4], cards[4:8], cards[8:]
        ma, mb = O.best_omaha(a, board), O.best_omaha(b, board)
        ka, kb = H.best_omaha(a, board)[0], H.best_omaha(b, board)[0]
        assert (ma > mb) - (ma < mb) == (ka > kb) - (ka < kb), (a, b, board)


def test_pots_uncalled_odd_chip_and_places_by_hand():
    A, B, C, D = "ABCD"
    c = {A: 100, B: 300, C: 500}
    assert O.uncalled(c) == (C, 200)
    c[C] = 300
    assert O.pots(c, [A, B, C]) == [(300, frozenset("ABC")), (400, frozenset("BC"))]
    c = {A: 50, B: 150, C: 300, D: 100}
    assert O.uncalled(c) == (C, 150)
    c[C] = 150
    assert O.pots(c, [A, B, C]) == [(200, frozenset("ABC")), (250, frozenset("BC"))]
    assert O.split(75, 5, ["x", "y"]) == {"x": 40, "y": 35}
    assert O.split(100, 5, ["x", "y", "z"]) == {"x": 35, "y": 35, "z": 30}
    assert O.split(105, 5, ["B", "D"]) == {"B": 55, "D": 50}
    assert O.bust_places({"B": 800, "C": 300}, 3) == {"B": 4, "C": 5}
    assert O.bust_places({"B": 300, "C": 300}, 3) == {"B": 4, "C": 4}
    assert O.bust_places({"X": 800, "Y": 300, "Z": 300}, 2) == {"X": 3, "Y": 4, "Z": 4}


# ───────────────────────── outils des parties ─────────────────────────
def set_stack(g, x, stack, start=False):
    """Change un tapis en gardant la compta (`given`) ; start=True : c'est aussi son tapis au départ de la main."""
    s = g["poker"]
    st = s["people"][x]
    st["given"] += stack - st["stack"]
    st["stack"] = stack
    if start:
        st["start"] = stack + s["hand_commit"].get(x, 0)


def table(monkeypatch, n, seed=1, **settings):
    """Table de n joueurs, la place i à gid(i), la 1re main donnée."""
    clock = Clock(monkeypatch)
    g = make(n, size=n, seed=seed, start=False, random_seats=False, **settings)
    games.start(g)
    return g, clock


def at(g, seat):
    return g["poker"]["seats"][seat]["gid"]


def roles(g):
    """Places dans l'ordre de la donne (depuis la gauche du bouton) : à 3 et plus, [PB, GB, UTG, …, bouton]."""
    s = g["poker"]
    return [poker._seat_of(s, x) for x in s["dealt"]]


def deal(g, holes=None, board=None, stacks=None):
    """Juste après la donne : cartes de certaines places, tableau à venir, tapis au départ de la main (blindes
    comprises) ; les autres mains sont retirées au hasard sans collision."""
    s = g["poker"]
    for seat, v in (stacks or {}).items():
        x = at(g, seat)
        set_stack(g, x, v - s["hand_commit"].get(x, 0), start=True)
    if holes or board:
        forced = {at(g, seat): list(cards) for seat, cards in (holes or {}).items()}
        board = list(board or [])
        taken = {c for cs in forced.values() for c in cs} | set(board)
        rest = [c for c in H.deck() if c not in taken]
        random.Random(len(taken)).shuffle(rest)
        for x in list(s["hole"]):
            s["hole"][x] = forced.get(x) or [rest.pop() for _ in s["hole"][x]]
        while len(board) < 5:
            board.append(rest.pop())
        seq = [rest[0], *board[:3], rest[1], board[3], rest[2], board[4]]
        s["deck"] = rest[3:] + list(reversed(seq))


def referee(g, label="script", post_stack=None):
    """L'arbitre prend la main en cours. post_stack=False quand les tapis ont été changés après les blindes."""
    rec = O.Recorder(g, poker, label, check_post_stack=post_stack if post_stack is not None else True)
    rec.observe()
    return rec


def trim(g, rec, x, stack):
    """Tapis changé en pleine main (exemples à tapis court) : le moteur et l'arbitre le savent tous les deux."""
    s = g["poker"]
    old = s["people"][x]["stack"]
    set_stack(g, x, stack, start=True)
    seat = poker._seat_of(s, x)
    rec.hand.stack[seat] = stack
    rec.hand.start[seat] += stack - old


def P(g, rec, who, kind, amount=0):
    """Un coup, après que l'arbitre a comparé la vue et essayé les coups interdits sur une copie."""
    rec.probe(who)
    rec.act(who, kind, amount)


def me(g, x):
    return poker.view(g, x)["me"]


def step(g, rec, clock):
    s = g["poker"]
    p = s["to_act"]
    if p:
        rec.decision(p)
        rec.act(p, "call" if poker.to_call(s, p) else "check")
    elif s["street"] == "discard":
        for x in poker._live(s):
            if x not in s["discarded"]:
                rec.discard(x, s["hole"][x][0])
    else:
        clock(3)
        poker.tick(g)
    rec.observe()


def run_out(g, rec, clock, steps=300):
    """Laisse la main se finir : chacun suit ou fait parole, le temps passe."""
    s = g["poker"]
    for _ in range(steps):
        if s["street"] in ("between", "idle") or g["phase"] == "end":
            break
        step(g, rec, clock)
    rec.observe()


def to_street(g, rec, clock, street):
    s = g["poker"]
    for _ in range(300):
        if s["street"] == street and s["to_act"]:
            return
        step(g, rec, clock)
    raise AssertionError(("rue jamais atteinte", street, s["street"]))


def next_hand(g, rec, clock):
    s = g["poker"]
    no = s["hand_no"]
    for _ in range(100):
        if s["hand_no"] > no and s["street"] not in ("between", "idle"):
            return
        clock(3)
        poker.tick(g)
        rec.observe()
    raise AssertionError("pas de main suivante")


def clean(rec):
    assert not rec.errors, "\n".join(rec.errors[:20])


def award(rec):
    """{place: jetons reçus} de la dernière main jugée."""
    out = Counter()
    for _, _, shares in rec.hands[-1].awarded:
        out.update(shares)
    return dict(out)


# ───────────────────────── 2. l'arbitre voit une faute ─────────────────────────
def replay(rec, log):
    """Rejoue un journal (vrai ou faussé) de la dernière main jugée, avec les mêmes cartes et tapis : écarts."""
    h0 = rec.hands[-1]
    errs = []
    start = next(i for i, x in enumerate(log) if x["k"] == "hand")
    h = O.Hand(rec.cfg(), log[start], h0.start, h0.hole, errs.append, Counter(), rec.check_post_stack)
    for x in log[start + 1:]:
        h.feed(x)
    return errs


def hand_log(g, rec):
    no = rec.hands[-1].no
    log = g["poker"]["log"]
    i = max(i for i, x in enumerate(log) if x["k"] == "hand" and x["hand_no"] == no)
    j = next((k for k in range(i + 1, len(log)) if log[k]["k"] == "hand"), len(log))
    return copy.deepcopy(log[i:j])


def forged(log, k, fn, nth=0):
    out = copy.deepcopy(log)
    fn([x for x in out if x["k"] == k][nth])
    return out


def test_the_referee_sees_every_forged_log(monkeypatch):
    """L'arbitre ne juge pas dans le vide : le vrai journal passe sans écart, chaque journal faussé d'un détail est
    vu (jeton de trop, jeton impair au mauvais gagnant, mise rendue fausse, pot annexe à un joueur qui n'y a pas
    droit, relance au-dessus de la limite du pot, tour de parole sauté, mauvaise place d'un éliminé)."""
    # jeton impair : pot de 75 à deux, 40 à la PB, 35 au bouton
    g, clock = table(monkeypatch, 3)
    sb, bb, btn = roles(g)
    deal(g, holes={sb: ["AC", "QD"], bb: ["JC", "10D"], btn: ["AD", "QC"]}, board="KS 9D 7H 4C 2S".split())
    rec = referee(g)
    P(g, rec, at(g, btn), "bet", 25)
    P(g, rec, at(g, sb), "call")
    P(g, rec, at(g, bb), "call")
    run_out(g, rec, clock)
    log = hand_log(g, rec)
    assert replay(rec, log) == []

    def swap(x):
        a, b = x["winners"]
        a["amount"], b["amount"] = b["amount"], a["amount"]
    assert replay(rec, forged(log, "award", swap))
    assert replay(rec, forged(log, "award", lambda x: x["winners"][0].update(amount=x["winners"][0]["amount"] + 5)))
    assert replay(rec, forged(log, "award", lambda x: x["winners"][0].update(stack=x["winners"][0]["stack"] + 5)))
    checks = [i for i, x in enumerate(log) if x["k"] == "check"]
    assert replay(rec, log[:checks[0]] + log[checks[0] + 1:])  # un tour de parole sauté

    # trois tapis inégaux : 200 rendus, pot annexe à B et C seulement
    g, clock = table(monkeypatch, 3)
    sb, bb, btn = roles(g)
    deal(g, holes={btn: ["2C", "3D"], sb: ["AS", "AD"], bb: ["KS", "KD"]}, board="9H 6C 4D JS 8H".split(),
         stacks={btn: 500, sb: 300, bb: 100})
    rec = referee(g, post_stack=False)
    P(g, rec, at(g, btn), "bet", 500)
    P(g, rec, at(g, sb), "call")
    P(g, rec, at(g, bb), "call")
    run_out(g, rec, clock)
    clean(rec)
    log = hand_log(g, rec)
    assert replay(rec, log) == []
    assert replay(rec, forged(log, "uncalled", lambda x: x.update(amount=x["amount"] - 5)))
    side = next(x for x in log if x["k"] == "award" and x["pot"] == 1)
    assert {w["seat"] for w in side["winners"]} == {sb}  # la paire d'As prend aussi l'annexe
    assert replay(rec, forged(log, "award", lambda x: x["winners"][0].update(seat=bb)))  # la GB n'y a pas droit

    # limite du pot : UTG au plus à 35
    g, clock = table(monkeypatch, 4, structure="pl")
    rec = referee(g)
    s = g["poker"]
    P(g, rec, s["to_act"], "bet", 35)
    run_out(g, rec, clock)
    log = hand_log(g, rec)
    assert replay(rec, log) == []
    assert replay(rec, forged(log, "raise", lambda x: x.update(to=40, amount=40, bet=40, stack=x["stack"] - 5)))

    # mauvaise place d'un éliminé
    g, clock = table(monkeypatch, 5, format="tournoi", rebuy_max=0)
    sb, bb, utg, mp, btn = roles(g)
    deal(g, holes={btn: ["AS", "AD"], utg: ["KS", "KD"], mp: ["QS", "QD"], sb: ["7C", "2D"], bb: ["8C", "3D"]},
         board="9H 6C 4D 3S 2H".split(), stacks={utg: 800, mp: 300, btn: 1500})
    rec = referee(g, post_stack=False)
    for x, kind, amount in ((utg, "bet", 800), (mp, "call", 0), (btn, "call", 0), (sb, "fold", 0), (bb, "fold", 0)):
        P(g, rec, at(g, x), kind, amount)
    run_out(g, rec, clock)
    rec.check_busts()
    clean(rec)
    bad = O.Recorder(g, poker, "faux")
    bad.hands, bad.bust_rows = rec.hands, copy.deepcopy(rec.bust_rows)
    assert len(bad.bust_rows) == 2
    for r in bad.bust_rows:
        r["place"] = 9 - r["place"]  # 4e ↔ 5e
    bad.check_busts()
    assert bad.errors


# ───────────────────────── 3. exemples de la SPEC sur le moteur ─────────────────────────
def test_e3_pot_limit_utg_35_then_120(monkeypatch):
    g, clock = table(monkeypatch, 4, structure="pl")
    rec = referee(g)
    s = g["poker"]
    utg = s["to_act"]
    assert me(g, utg)["max_to"] == 35
    P(g, rec, utg, "bet", 35)
    assert me(g, s["to_act"])["max_to"] == 120
    rec.probe(s["to_act"])
    clean(rec)


def test_e3_pot_limit_dead_small_blind_counts_the_full_blinds(monkeypatch):
    """5/10, PB morte, UTG : au plus 35 (pot supposé 5 + 10 + 10), jamais 30."""
    g, clock = table(monkeypatch, 5, structure="pl")
    rec = referee(g)
    s = g["poker"]
    run_out(g, rec, clock)
    games.leave(g, at(g, s["bb_seat"]))  # la place de la prochaine PB se vide
    next_hand(g, rec, clock)
    assert s["dead_sb"] and len(s["dealt"]) == 4
    utg = s["to_act"]
    assert me(g, utg)["max_to"] == 35
    P(g, rec, utg, "bet", 35)
    run_out(g, rec, clock)
    clean(rec)
    assert rec.stats["dead_sb"] == 1


def test_e3_flop_pot_100_a_bets_50_b_raises_to_250_at_most(monkeypatch):
    g, clock = table(monkeypatch, 4, structure="pl")
    rec = referee(g)
    s = g["poker"]
    sb, bb, utg, btn = (at(g, x) for x in roles(g))
    P(g, rec, utg, "bet", 30)
    P(g, rec, btn, "call")
    P(g, rec, sb, "call")
    P(g, rec, bb, "fold")
    to_street(g, rec, clock, "flop")
    assert poker.view(g, sb)["pot_total"] == 100 and s["to_act"] == sb
    P(g, rec, sb, "bet", 50)
    assert me(g, utg)["max_to"] == 250
    P(g, rec, utg, "bet", 250)
    run_out(g, rec, clock)
    clean(rec)


def test_pots_300_400_and_200_back_with_three_unequal_allins(monkeypatch):
    g, clock = table(monkeypatch, 3)
    sb, bb, btn = roles(g)
    deal(g, stacks={btn: 500, sb: 300, bb: 100})
    rec = referee(g, post_stack=False)
    P(g, rec, at(g, btn), "bet", 500)
    P(g, rec, at(g, sb), "call")
    P(g, rec, at(g, bb), "call")
    run_out(g, rec, clock)
    clean(rec)
    u = next(x for x in g["poker"]["log"] if x["k"] == "uncalled")
    assert (u["seat"], u["amount"]) == (btn, 200)
    col = [x for x in g["poker"]["log"] if x["k"] == "collect"][0]
    assert [p["amount"] for p in col["pots"]] == [300, 400]


def test_odd_chip_75_goes_40_to_the_first_winner_left_of_the_button(monkeypatch):
    g, clock = table(monkeypatch, 3)
    sb, bb, btn = roles(g)
    deal(g, holes={sb: ["AC", "QD"], bb: ["JC", "10D"], btn: ["AD", "QC"]}, board="KS 9D 7H 4C 2S".split())
    rec = referee(g)
    P(g, rec, at(g, btn), "bet", 25)
    P(g, rec, at(g, sb), "call")
    P(g, rec, at(g, bb), "call")
    run_out(g, rec, clock)
    clean(rec)
    assert award(rec) == {sb: 40, btn: 35}  # la PB est la 1re à gauche du bouton


def test_odd_chip_100_three_ways_is_35_35_30(monkeypatch):
    g, clock = table(monkeypatch, 4)
    sb, bb, utg, btn = roles(g)
    deal(g, holes={sb: ["AC", "QC"], bb: ["3D", "6H"], utg: ["AD", "QD"], btn: ["AH", "QH"]},
         board="KS 9S 7H 4C 2D".split())
    rec = referee(g)
    P(g, rec, at(g, utg), "bet", 25)
    P(g, rec, at(g, btn), "call")
    P(g, rec, at(g, sb), "call")
    P(g, rec, at(g, bb), "call")
    run_out(g, rec, clock)
    clean(rec)
    assert award(rec) == {sb: 35, utg: 35, btn: 30}


@pytest.mark.parametrize("on", [True, False])
def test_open_showdown_on_shows_everyone_off_lets_the_loser_muck(monkeypatch, on):
    g, clock = table(monkeypatch, 3, open_showdown=on)
    sb, bb, btn = roles(g)
    # sans mise à la river, on montre depuis la gauche du bouton : PB (paire de 9), GB (paire d'As) gagne, bouton jette
    deal(g, holes={sb: ["9C", "8D"], bb: ["AC", "3D"], btn: ["JC", "4H"]}, board="AS 9S 6H 5C 2D".split())
    rec = referee(g)
    run_out(g, rec, clock)
    clean(rec)
    h = rec.hands[-1]
    assert h.shows == ([sb, bb, btn] if on else [sb, bb]) and h.mucks == ([] if on else [btn])


def test_trips2_of_the_tutorial_is_a_full_with_two_trips(monkeypatch):
    g, clock = table(monkeypatch, 2)
    a, b = roles(g)
    deal(g, holes={a: ["7S", "7H"], b: ["QC", "JD"]}, board="7D KC KH KS 2D".split())
    rec = referee(g)
    run_out(g, rec, clock)
    clean(rec)
    w = next(x for x in g["poker"]["log"] if x["k"] == "award")["winners"][0]
    assert w["seat"] == a and w["trips2"] is True and w["label"] == "Full aux Rois par les 7" and w["cat"] == O.FULL


@pytest.mark.parametrize("hole,flop,want", [(["AS", "KS", "QS"], ["JD", "10C", "2H"], O.HIGH),
                                           (["AS", "AD", "KC"], ["KD", "KH", "2S"], O.TRIPS)])
def test_e1_crazy_pineapple_names_the_hand_with_two_of_three_cards(monkeypatch, hole, flop, want):
    g, clock = table(monkeypatch, 3, variant="pine", discard_at="flop")
    sb, bb, btn = roles(g)
    deal(g, holes={sb: hole}, board=flop + ["3C", "4D"])
    rec = referee(g)
    to_street(g, rec, clock, "flop")
    made = me(g, at(g, sb))["made"]
    assert len(g["poker"]["hole"][at(g, sb)]) == 3 and made["cat"] == want, made
    rec.decision(g["poker"]["to_act"])
    run_out(g, rec, clock)
    clean(rec)


def test_e2_two_busts_in_one_hand_bigger_start_finishes_better(monkeypatch):
    """5 en vie ; B (départ 800) et C (300) sautent dans la même main : B 4e, C 5e."""
    g, clock = table(monkeypatch, 5, format="tournoi", rebuy_max=0)
    sb, bb, utg, mp, btn = roles(g)
    deal(g, holes={btn: ["AS", "AD"], utg: ["KS", "KD"], mp: ["QS", "QD"], sb: ["7C", "2D"], bb: ["8C", "3D"]},
         board="9H 6C 4D 3S 2H".split(), stacks={utg: 800, mp: 300, btn: 1500})
    rec = referee(g, post_stack=False)
    P(g, rec, at(g, utg), "bet", 800)
    P(g, rec, at(g, mp), "call")
    P(g, rec, at(g, btn), "call")
    P(g, rec, at(g, sb), "fold")
    P(g, rec, at(g, bb), "fold")
    run_out(g, rec, clock)
    clean(rec)
    busts = {x["seat"]: x["place"] for x in g["poker"]["log"] if x["k"] == "bust"}
    assert busts == {utg: 4, mp: 5}


@pytest.mark.parametrize("stacks,places,n", [((300, 300), (4, 4), 5), ((800, 300, 300), (3, 4, 4), 5)])
def test_e2_equal_starts_share_a_place(monkeypatch, stacks, places, n):
    g, clock = table(monkeypatch, n, format="tournoi", rebuy_max=0)
    sb, bb, utg, mp, btn = roles(g)
    losers = [utg, mp, btn][:len(stacks)]
    winner = sb
    cards = iter(["KS", "KD", "QS", "QD", "JS", "JD"])
    holes = {x: [next(cards), next(cards)] for x in losers}
    holes[winner] = ["AS", "AD"]
    holes[bb] = ["7C", "2D"]
    for x in (utg, mp, btn):
        holes.setdefault(x, ["8C", "3D"])
    deal(g, holes=holes, board="9H 6C 4D 3S 2H".split(),
         stacks={**{x: v for x, v in zip(losers, stacks)}, winner: 1500})
    rec = referee(g, post_stack=False)
    for x in (utg, mp, btn):
        P(g, rec, at(g, x), "bet" if x in losers and x == utg else ("call" if x in losers else "fold"),
          g["poker"]["people"][at(g, x)]["stack"] if x == utg else 0)
    P(g, rec, at(g, sb), "call")
    P(g, rec, at(g, bb), "fold")
    run_out(g, rec, clock)
    clean(rec)
    busts = {x["seat"]: x["place"] for x in g["poker"]["log"] if x["k"] == "bust"}
    assert busts == dict(zip(losers, places)), busts


@pytest.mark.parametrize("case", ["ferme", "rouvert", "pas_parle"])
def test_no_limit_short_allins_reopen_only_with_a_full_raise(monkeypatch, case):
    """regles.md § 11 : A mise 100, B tapis 150, C suit → A suit ou se couche ; C tapis 210 → A relance à 310 au
    moins ; D, qui n'a pas parlé, face au tapis de 150 → relance à 250 au moins."""
    g, clock = table(monkeypatch, 5)
    rec = referee(g)
    s = g["poker"]
    to_street(g, rec, clock, "flop")
    seat = poker._seat_of(s, s["to_act"])
    A, B, C, D, E = (at(g, x) for x in O.order_from(5, seat - 1, range(5)))
    P(g, rec, A, "bet", 100)
    trim(g, rec, B, 150)
    P(g, rec, B, "bet", 150)
    if case == "pas_parle":
        P(g, rec, C, "fold")
        assert me(g, D)["can_raise"] and me(g, D)["min_to"] == 250
    else:
        if case == "rouvert":
            trim(g, rec, C, 210)
            P(g, rec, C, "bet", 210)
        else:
            P(g, rec, C, "call")
        P(g, rec, D, "fold")
        P(g, rec, E, "call")
        m = me(g, A)
        if case == "ferme":
            assert not m["can_raise"] and m["raise_why"] == "incomplete" and m["to_call"] == 50
        else:
            assert m["can_raise"] and m["min_to"] == 310
    rec.probe(s["to_act"])
    run_out(g, rec, clock)
    clean(rec)
    assert case == "pas_parle" or rec.stats["short_allin_raise"] >= 1


def test_dead_button_after_the_small_blind_leaves(monkeypatch):
    """regles.md § 9 : D, PB, GB en d, d+1, d+2 ; la PB part. Donne suivante : GB d+3, PB d+2, bouton mort sur d+1 ;
    préflop, la parole part de d+4 ; après le flop, de la 1re place servie à gauche du bouton mort (d+2)."""
    g, clock = table(monkeypatch, 5)
    rec = referee(g)
    s = g["poker"]
    d = s["button"]
    run_out(g, rec, clock)
    games.leave(g, at(g, (d + 1) % 5))
    next_hand(g, rec, clock)
    assert (s["button"], s["sb_seat"], s["bb_seat"]) == ((d + 1) % 5, (d + 2) % 5, (d + 3) % 5)
    assert s["seats"][s["button"]]["gid"] is None and not s["dead_sb"]
    assert poker._seat_of(s, s["to_act"]) == (d + 4) % 5
    to_street(g, rec, clock, "flop")
    assert poker._seat_of(s, s["to_act"]) == (d + 2) % 5
    run_out(g, rec, clock)
    clean(rec)
    assert rec.stats["dead_button"] >= 1 and rec.stats["rotation_checked"] >= 1


@pytest.mark.parametrize("broken,seen", [(None, None), (1, "la GB saute"), (2, "deux fois de suite")])
def test_the_referee_follows_the_big_blind_when_the_table_shrinks(monkeypatch, broken, seen):
    """D, PB, GB en 0, 1, 2 ; la PB part, l'animateur passe de 4 à 3 places : les places sont renumérotées, l'arbitre
    suit la GB par joueur (GB P3). Avec l'ancien défaut remis exprès (positions effacées, bouton tiré au hasard : P3
    saute sa GB, ou P2 la paie deux fois de suite), il le voit."""
    clock = Clock(monkeypatch)
    g = make(4, size=4, start=False, random_seats=False)
    monkeypatch.setattr(poker.RNG, "choice", lambda seq: seq[0])  # 1re donne : D 0, PB 1, GB 2
    games.start(g)
    s = g["poker"]
    assert (s["button"], s["sb_seat"], s["bb_seat"]) == (0, 1, 2)
    rec = referee(g)
    run_out(g, rec, clock)
    games.leave(g, at(g, 1))
    poker.configure(g, {"size": 3})
    if broken is not None:
        resize = poker._resize

        def old(s, size):
            resize(s, size)
            s["button"] = s["sb_seat"] = s["bb_seat"] = None
            s["prev_payers"] = []
        monkeypatch.setattr(poker, "_resize", old)
        monkeypatch.setattr(poker.RNG, "choice", lambda seq: seq[broken])
    next_hand(g, rec, clock)
    assert s["size"] == 3 and rec.stats["rotation_resized"] == 1
    if broken is not None:
        assert any(seen in e for e in rec.errors), rec.errors
        return
    assert poker._seat_of(s, gid(3)) == s["bb_seat"] and poker._seat_of(s, gid(2)) == s["sb_seat"]
    run_out(g, rec, clock)
    clean(rec)


def test_fl1_preflop_cap_at_six(monkeypatch):
    g, clock = table(monkeypatch, 6, structure="fl")
    rec = referee(g)
    s = g["poker"]
    for to in (20, 30, 40):
        x = s["to_act"]
        assert me(g, x)["min_to"] == me(g, x)["max_to"] == to and me(g, x)["presets"] == []
        P(g, rec, x, "bet", to)
    x = s["to_act"]
    assert not me(g, x)["can_raise"] and me(g, x)["raise_why"] == "cap"
    run_out(g, rec, clock)
    clean(rec)
    assert rec.stats["fl_cap"] == 1


def test_fl2_flop_10_20_30_40(monkeypatch):
    g, clock = table(monkeypatch, 3, structure="fl")
    rec = referee(g)
    s = g["poker"]
    to_street(g, rec, clock, "flop")
    for to in (10, 20, 30, 40):
        P(g, rec, s["to_act"], "bet", to)
    assert me(g, s["to_act"])["raise_why"] == "cap"
    run_out(g, rec, clock)
    clean(rec)


@pytest.mark.parametrize("case", ["FL3", "FL4", "FL5", "FL6a", "FL6b"])
def test_fl3_to_fl6_short_allins(monkeypatch, case):
    """FL3 : A 20, B tapis 35 → C relance à 55 ; FL4 : B tapis 25 → C relance à 40, A ne relance pas ;
    FL5 : B 25, C tapis 30 → D relance à 50, A relance ; FL6 : river, A tapis 5 → B mise 20 ; tapis 10 → B à 30."""
    g, clock = table(monkeypatch, 4, structure="fl")
    rec = referee(g)
    s = g["poker"]
    to_street(g, rec, clock, "river" if case.startswith("FL6") else "turn")
    seat = poker._seat_of(s, s["to_act"])
    A, B, C, D = (at(g, x) for x in O.order_from(4, seat - 1, range(4)))
    if case == "FL3":
        P(g, rec, A, "bet", 20)
        trim(g, rec, B, 35)
        P(g, rec, B, "bet", 35)
        assert me(g, C)["max_to"] == 55
        P(g, rec, C, "call")
        rec.probe(D)
    elif case == "FL4":
        P(g, rec, A, "bet", 20)
        trim(g, rec, B, 25)
        P(g, rec, B, "bet", 25)
        assert me(g, C)["max_to"] == 40
        P(g, rec, C, "call")
        P(g, rec, D, "call")
        assert not me(g, A)["can_raise"] and me(g, A)["to_call"] == 5
        rec.probe(A)
    elif case == "FL5":
        P(g, rec, A, "bet", 20)
        trim(g, rec, B, 25)
        P(g, rec, B, "bet", 25)
        trim(g, rec, C, 30)
        P(g, rec, C, "bet", 30)
        assert me(g, D)["max_to"] == 50
        P(g, rec, D, "call")
        assert me(g, A)["can_raise"]
        rec.probe(A)
    else:
        v = 5 if case == "FL6a" else 10
        trim(g, rec, A, v)
        P(g, rec, A, "bet", v)
        assert me(g, B)["max_to"] == (20 if case == "FL6a" else 30)
        rec.probe(B)
    run_out(g, rec, clock)
    clean(rec)


def test_fl7_heads_up_cap_is_four_bets(monkeypatch):
    g, clock = table(monkeypatch, 2, structure="fl")
    rec = referee(g)
    s = g["poker"]
    for to in (20, 30, 40):
        P(g, rec, s["to_act"], "bet", to)
    assert me(g, s["to_act"])["raise_why"] == "cap"
    run_out(g, rec, clock)
    clean(rec)


def test_fl8_short_bb_others_still_call_10(monkeypatch):
    g, clock = table(monkeypatch, 3, structure="fl")
    rec = referee(g)
    s = g["poker"]
    run_out(g, rec, clock)
    nxt_bb = roles(g)[2]  # le bouton d'aujourd'hui est la GB de demain (à 3)
    set_stack(g, at(g, nxt_bb), 5)
    next_hand(g, rec, clock)
    assert s["bb_seat"] == nxt_bb and at(g, nxt_bb) in s["allin"]
    utg = s["to_act"]
    assert me(g, utg)["to_call"] == 10 and me(g, utg)["max_to"] == 20
    P(g, rec, utg, "bet", 20)
    run_out(g, rec, clock)
    clean(rec)


def test_fl9_utg_all_in_15_is_a_full_bet_next_raise_25(monkeypatch):
    g, clock = table(monkeypatch, 3, structure="fl")
    rec = referee(g)
    s = g["poker"]
    utg = s["to_act"]
    trim(g, rec, utg, 15)
    assert me(g, utg)["max_to"] == 15
    P(g, rec, utg, "bet", 15)
    assert me(g, s["to_act"])["max_to"] == 25
    run_out(g, rec, clock)
    clean(rec)


def test_fl10_tournament_25_50_turn_cap_is_400(monkeypatch):
    g, clock = table(monkeypatch, 3, structure="fl", format="tournoi")
    rec = referee(g)
    s = g["poker"]
    run_out(g, rec, clock)
    s["level"], (s["sb"], s["bb"]) = 2, poker.LADDER[2]
    assert (s["sb"], s["bb"]) == (25, 50)
    next_hand(g, rec, clock)
    to_street(g, rec, clock, "turn")
    for to in (100, 200, 300, 400):
        P(g, rec, s["to_act"], "bet", to)
    assert me(g, s["to_act"])["raise_why"] == "cap"
    run_out(g, rec, clock)
    clean(rec)


# ───────────────────────── 4. parties de bots ─────────────────────────
def bot_random(me_, rng, s):
    r = rng.random()
    if r < .15:
        return "fold", 0
    if me_["can_check"]:
        if me_["can_raise"] and r < .35:
            return "bet", rng.choice([me_["min_to"], me_["max_to"]] + [p["to"] for p in me_["presets"]])
        return "check", 0
    if me_["can_raise"] and r < .3:
        lo, hi, u = me_["min_to"], me_["max_to"], s["unit"]
        return "bet", hi if r < .05 else min(hi, lo + u * rng.randrange(0, 1 + max(0, (hi - lo) // u)))
    return "call", 0


def bot_station(me_, rng, s):
    return ("check", 0) if me_["can_check"] else ("call", 0)


def bot_shove(me_, rng, s):
    if me_["can_raise"]:
        return "bet", me_["max_to"]
    return ("check", 0) if me_["can_check"] else ("call", 0)


def bot_aggro(me_, rng, s):
    if me_["can_raise"] and rng.random() < .6:
        return "bet", me_["min_to"] if rng.random() < .6 else me_["max_to"]
    return ("check", 0) if me_["can_check"] else ("call", 0)


def bot_tight(me_, rng, s):
    if me_["can_check"]:
        return "check", 0
    if me_["to_call"] > 3 * s["bb"] and rng.random() < .6:
        return "fold", 0
    return "call", 0


BOTS = [bot_random, bot_station, bot_shove, bot_aggro, bot_tight]

CONFIGS = []
for fmt in ("libre", "tournoi", "eclair", "sprint"):
    for variant, structs in (("nlhe", ("nl", "pl", "fl")), ("plo", ("pl", "nl")), ("pine", ("nl", "fl"))):
        for structure in structs:
            for discard_at in (("flop", "preflop") if variant == "pine" else ("flop",)):
                CONFIGS.append((fmt, variant, structure, discard_at))


TIE_BOARDS = ["AS KD QH JC 10S", "KS QD JH 10C 9S", "AH AD AC AS KD", "9S 9H 9D 4C 4S", "QH QD 5C 5S 2D"]


def rigged_rng(seed, g, rng, share):
    """Paquet mélangé au hasard ; une main sur `share` environ, un tableau qui fait partager (jeton impair)."""
    R = random.Random(seed)
    plain = R.shuffle

    def shuffle(deck):
        plain(deck)
        s = g["poker"]
        if len(deck) != 52 or not all(isinstance(c, str) for c in deck):  # places tirées au hasard, pas un paquet
            return
        if s["variant"] == "plo" or rng.random() > share:
            return
        board = rng.choice(TIE_BOARDS).split()
        rest = [c for c in deck if c not in board]
        n = len(s["dealt"]) * {"nlhe": 2, "pine": 3}[s["variant"]]
        if n + 3 > len(rest):
            return
        seq = rest[:n] + [rest[n], *board[:3], rest[n + 1], board[3], rest[n + 2], board[4]]
        deck[:] = rest[n + 3:] + list(reversed(seq))
    R.shuffle = shuffle
    return R


def tweak(g, rng):
    """Le bot animateur change un réglage en pleine partie (pris à la main suivante, § 4.4)."""
    s = g["poker"]
    seated = sum(1 for x in s["seats"] if x["gid"])
    key, val = rng.choice([("think", rng.choice([0, 20, 30, 45, 60])), ("bank", rng.choice([0, 30, 60, 120])),
                           ("open_showdown", rng.random() < .5), ("confirm_allin", rng.random() < .5),
                           ("entry", rng.choice(["post", "wait"])), ("help", rng.choice(["all", "name", "serious"])),
                           ("size", rng.randint(max(2, seated), poker.CAP.get(s["format"], 9))),
                           ("blinds", rng.choice(["5/10", "10/20", "25/50"]))])
    try:
        poker.configure(g, {key: val})
    except poker.PokerError:
        pass


def shake(g, rng, out):
    """Départs et retours entre les mains : bouton mort, PB morte, GB d'entrée."""
    s = g["poker"]
    players = [p["id"] for p in g["players"]]
    r = rng.random()
    if r < .4 and len(players) > 3:
        p = rng.choice(players[1:])
        games.leave(g, p)
        out.append(p)
    elif out:
        p = out.pop(rng.randrange(len(out)))
        games.join(g, p, "Revenu")
        free = [i for i, x in enumerate(s["seats"]) if not x["gid"]]
        if free:
            try:
                poker.sit(g, p, rng.choice(free), rng.choice(["post", "wait"]))
            except poker.PokerError:
                pass


def play_game(seed, monkeypatch, hands_wanted, probe_every=3):
    """Une partie de bots jugée par l'arbitre ; rend le Recorder."""
    rng = random.Random(seed)
    fmt, variant, structure, discard_at = CONFIGS[seed % len(CONFIGS)]
    clock = Clock(monkeypatch)
    top = poker.CAP.get(fmt, 9)
    n = rng.randint(poker.min_players(fmt), top)
    g = games.new_game("poker", host=gid(0), name="P0")
    poker.RNG = rigged_rng(seed, g, rng, share=.15)
    for i in range(1, n):
        games.join(g, gid(i), f"P{i}")
    poker.configure(g, {"format": fmt, "variant": variant})
    poker.configure(g, {"structure": structure, "discard_at": discard_at, "size": n,
                        "open_showdown": rng.random() < .5})
    if fmt == "tournoi" and rng.random() < .5:
        poker.configure(g, {"rebuy_max": 0})
    if fmt == "libre":
        poker.configure(g, {"blinds": rng.choice(["5/10", "10/20", "25/50"])})
    poker.seat_room(g)
    s = g["poker"]
    profile = ("deep", "mixed", "short")[seed // len(CONFIGS) % 3]
    for x in s["people"]:  # tapis inégaux : pots annexes, relances incomplètes, GB courte
        if profile == "mixed" and rng.random() < .6:
            set_stack(g, x, s["unit"] * rng.choice([1, 2, 3, 5, 8, 13, 20, 40, 80, 150, 300]))
        elif profile == "short":
            set_stack(g, x, s["unit"] * rng.randint(1, 6 * s["bb"] // s["unit"]))
    games.start(g)
    label = (f"graine {seed} · {fmt} {variant} {structure}{' ' + discard_at if variant == 'pine' else ''} · "
             f"{n} j. · {profile}")
    rec = O.Recorder(g, poker, label)
    rec.observe()
    kinds = {p["id"]: BOTS[(i + seed) % len(BOTS)] for i, p in enumerate(g["players"])}
    steps, out = 0, []
    while rec.stats["hands"] + rec.stats["unfinished"] < hands_wanted and steps < hands_wanted * 80:
        steps += 1
        s = g["poker"]
        if g["phase"] == "end":
            break
        if fmt == "libre" and (s["street"] == "idle" or (s["street"] == "between" and rng.random() < .3)):
            for x in list(s["people"]):
                if s["people"][x]["stack"] == 0:
                    try:
                        poker.rebuy(g, x)
                    except poker.PokerError:
                        pass
        if rng.random() < .02:
            tweak(g, rng)
            rec.observe()
        if s["street"] == "between" and fmt == "libre" and rng.random() < .05:
            shake(g, rng, out)
            rec.observe()
        if rng.random() < .01 and len(g["players"]) > 2:  # un joueur se met absent, ou revient
            x = rng.choice([q["id"] for q in g["players"]])
            games.set_away(g, x, x, not games.is_away(g, x))
            games.settle_away(g)
            rec.observe()
        p = s["to_act"]
        if p and rng.random() < .97:
            if steps % probe_every == 0:
                rec.probe(p)
            else:
                rec.decision(p)
            m = poker.view(g, p)["me"]
            kind, amount = kinds.get(p, bot_random)(m, rng, s)
            try:
                rec.act(p, kind, amount)
            except poker.PokerError as exc:
                rec.err(f"main {s['hand_no']} : coup proposé par la vue refusé : {kind} {amount} ({exc})")
                rec.act(p, "fold")
            if s["to_act"] and rng.random() < .3:  # un autre coche une case d'avance
                others = [x for x in poker._active(s) if x != s["to_act"]]
                if others:
                    x = rng.choice(others)
                    opts = poker.view(g, x)["me"]["ahead_options"]
                    if opts:
                        rec.ahead(x, rng.choice(opts)["kind"])
        elif s["street"] == "discard" and rng.random() < .7:
            x = next((q for q in poker._live(s) if q not in s["discarded"]), None)
            if x:
                rec.discard(x, rng.choice(s["hole"][x]))
        else:
            clock(rng.choice([0.5, 2, 5, 12, 12, 70]))  # 70 s : temps dépassé, pendule, parole ou couché d'office
            poker.tick(g)
        rec.observe()
    rec.observe()
    rec.check_busts()
    rec.check_ranking()
    return rec


SEEDS = range(3 * len(CONFIGS))  # chaque format × variante × mises, en tapis profonds, mélangés et courts


@pytest.fixture(scope="module")
def bench():
    """Les parties du banc, jouées une fois pour tout le module ; {graine: Recorder}."""
    per = max(8, HANDS // len(SEEDS))
    out = {}
    with pytest.MonkeyPatch.context() as mp:
        rng = poker.RNG
        for seed in SEEDS:
            out[seed] = play_game(seed, mp, per)
        poker.RNG = rng
    return out


@pytest.mark.parametrize("seed", SEEDS)
def test_bots_play_and_the_referee_finds_nothing(bench, seed):
    rec = bench[seed]
    assert rec.stats["hands"] >= 3 or rec.g["phase"] == "end", (rec.label, rec.stats)
    clean(rec)


def test_the_bots_met_every_case_the_referee_checks(bench):
    """Le banc n'a de valeur que s'il a vraiment rencontré les cas difficiles."""
    total = Counter()
    for rec in bench.values():
        total.update(rec.stats)
    # cas courants seulement : les cas rares (relance incomplète, tapis court en limite fixe, ex aequo, jeton impair)
    # sont garantis par les exemples écrits plus haut, pas par le hasard du banc
    for key in ("side_pots_2plus", "uncalled", "split", "heads_up", "dead_sb", "dead_button", "rotation_checked",
                "fl_cap", "pl_max", "runout", "discards", "auto_discard", "pine_three_named", "showdowns", "muck",
                "open_showdown", "multi_bust", "probes", "auto_away", "ahead_callany", "ahead_checkfold"):
        assert total[key] >= 1, (key, dict(total))
    assert total["hands"] >= len(SEEDS) * 5, dict(total)


# ───────────────────────── 5. écarts trouvés par le banc, en exemples courts ─────────────────────────
@pytest.mark.parametrize("a,b,places", [(800, 300, (4, 5)), (300, 800, (5, 4)), (300, 300, (4, 4))])
def test_busts_after_a_refused_reentry_are_ranked_by_their_start_stack(monkeypatch, a, b, places):
    """Tournoi (re-entrée permise, comme le préréglage « Tournoi de la soirée ») : UTG et MP sautent dans la même
    main et ne reviennent pas. § 4.6 : le plus gros tapis au départ finit devant, tapis égaux = même place, quel que
    soit l'ordre où tombent leurs offres de re-entrée."""
    g, clock = table(monkeypatch, 5, format="tournoi")
    s = g["poker"]
    assert s["rebuy_max"] == 1
    sb, bb, utg, mp, btn = roles(g)
    deal(g, holes={btn: ["AS", "AD"], utg: ["KS", "KD"], mp: ["QS", "QD"], sb: ["7C", "2D"], bb: ["8C", "3D"]},
         board="9H 6C 4D 3S 2H".split(), stacks={utg: a, mp: b, btn: 1500})
    rec = referee(g, post_stack=False)
    P(g, rec, at(g, utg), "bet", a)
    P(g, rec, at(g, mp), "bet" if b > a else "call", b if b > a else 0)
    P(g, rec, at(g, btn), "call")
    P(g, rec, at(g, sb), "fold")
    P(g, rec, at(g, bb), "fold")
    run_out(g, rec, clock)
    clean(rec)
    for _ in range(200):  # personne ne revient : les offres tombent
        if sum(1 for x in s["log"] if x["k"] == "bust") >= 2 or g["phase"] == "end":
            break
        step(g, rec, clock)
    busts = {x["seat"]: x["place"] for x in s["log"] if x["k"] == "bust"}
    assert busts == {utg: places[0], mp: places[1]}, busts


def test_the_log_number_always_grows_even_when_the_blinds_go_up(monkeypatch):
    """SPEC § 9.6 : `n` croît sur toute la partie ; l'entrée « level » ne doit pas le remplacer par le niveau."""
    g, clock = table(monkeypatch, 2, format="tournoi", speed="fast")
    s = g["poker"]
    for _ in range(400):
        if any(x["k"] == "level" for x in s["log"]):
            break
        p = s["to_act"]
        if p:
            poker.act(g, p, "fold" if poker.to_call(s, p) else "check", poker._token(s))
        else:
            clock(5)
            poker.tick(g)
    ns = [x["n"] for x in s["log"]]
    assert any(x["k"] == "level" for x in s["log"])
    assert ns == sorted(ns) and len(set(ns)) == len(ns), [(x["n"], x["k"]) for x in s["log"] if x["k"] == "level"]

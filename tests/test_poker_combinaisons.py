"""Poker, série v3 : combinaisons de réglages que l'arbitre (tests/poker_oracle.py) ne couvre pas (relecture des règles,
01.01.2027). Chaque test joue le cas sur le vrai moteur ; un écart confirmé est marqué xfail(strict) avec sa raison."""
import pytest

from app import games, poker
from app import poker_hands as H
from tests.poker_kit import Clock, gid, invariants, make, play


@pytest.fixture
def clock(monkeypatch):
    return Clock(monkeypatch)


def dealer(g, k=0):
    poker.RNG.choice = lambda seq: seq[k]  # 1re donne (ou reprise) : D sur la k-ième place servie


def trim(g, x, stack):
    st = g["poker"]["people"][x]
    st["given"] -= st["stack"] - stack
    st["stack"] = stack


def deal(g, hands, board):
    s = g["poker"]
    for x, cards in hands.items():
        s["hole"][x] = list(cards)
    used = set(board) | {c for cs in s["hole"].values() for c in cs}
    rest = [c for c in H.deck() if c not in used]
    burns, rest = rest[:3], rest[3:]
    s["deck"] = rest + [board[4], burns[2], board[3], burns[1], board[2], board[1], board[0], burns[0]]
    poker._compute_made(s)


def fold_out(g):
    s = g["poker"]
    while s["street"] not in ("between", "idle"):
        p = s["to_act"]
        play(g, p, "fold" if poker.to_call(s, p) else "check")


def run_out(g, clock):
    s = g["poker"]
    while s["street"] not in ("between", "idle"):
        assert s["to_act"] is None, "personne ne doit parler"
        clock(3)
        poker.tick(g)


# ───────── changement de taille de table entre deux mains ─────────
@pytest.mark.parametrize("pick", [0, 1, 2])
def test_shrinking_after_a_blind_seat_empties_keeps_the_big_blind_moving(clock, pick):
    """4 places, D 0 · PB 1 · GB 2 · P3. P1 part, l'animateur passe à 3 places : la GB avance à P3, jamais P2 deux fois."""
    g = make(4, size=4, start=False, random_seats=False)
    dealer(g)
    games.start(g)
    s = g["poker"]
    assert (s["button"], s["sb_seat"], s["bb_seat"]) == (0, 1, 2)
    fold_out(g)
    games.leave(g, gid(1))
    poker.configure(g, {"size": 3})
    dealer(g, pick)
    clock(20)
    poker.tick(g)
    assert s["size"] == 3 and s["street"] == "preflop"
    assert poker._gid_at(s, s["bb_seat"]) == gid(3)
    assert poker._gid_at(s, s["sb_seat"]) == gid(2)
    invariants(g)


@pytest.mark.parametrize("pick", [0, 1, 2])
def test_shrinking_after_the_big_blind_seat_empties_waits_one_hand(clock, pick):
    """4 places, D 0 · PB 1 · GB 2 · P3. Le joueur de la GB part, l'animateur passe à 3 places : sa place vide porte
    la PB morte de la donne suivante (GB P3, bouton P1), la table garde 4 places cette donne-là, puis passe à 3 ; la
    GB continue d'avancer (P0), personne ne la paie deux fois ni ne la saute."""
    g = make(4, size=4, start=False, random_seats=False)
    dealer(g)
    games.start(g)
    s = g["poker"]
    fold_out(g)
    games.leave(g, gid(2))
    poker.configure(g, {"size": 3})
    dealer(g, pick)
    clock(20)
    poker.tick(g)
    assert s["size"] == 4 and s["next_settings"] == {"size": 3}
    assert any(e.get("text") == "La table passera à 3 places à la main d'après." for e in s["log"])
    assert s["dead_sb"] and s["sb_seat"] == 2 and poker._gid_at(s, s["bb_seat"]) == gid(3)
    assert poker._gid_at(s, s["button"]) == gid(1)
    invariants(g)
    fold_out(g)
    clock(20)
    poker.tick(g)
    assert s["size"] == 3 and s["next_settings"] == {} and s["street"] == "preflop"
    assert poker._gid_at(s, s["bb_seat"]) == gid(0) and poker._gid_at(s, s["sb_seat"]) == gid(3)
    assert not s["dead_sb"]
    invariants(g)


@pytest.mark.parametrize("pick", [0, 1, 2])
def test_same_departure_without_resize_moves_the_big_blind(clock, pick):
    """Témoin : même départ, taille gardée : GB à P3, PB à P2 (bouton mort), quel que soit le tirage."""
    g = make(4, size=4, start=False, random_seats=False)
    dealer(g)
    games.start(g)
    s = g["poker"]
    fold_out(g)
    games.leave(g, gid(1))
    dealer(g, pick)
    clock(20)
    poker.tick(g)
    assert poker._gid_at(s, s["bb_seat"]) == gid(3) and poker._gid_at(s, s["sb_seat"]) == gid(2)
    invariants(g)


def test_growing_the_table_between_hands_keeps_the_order(clock):
    """6 → 9 places entre deux mains : les places neuves s'ajoutent après la dernière ; la GB avance normalement."""
    g = make(4, size=6, start=False, random_seats=False)
    dealer(g)
    games.start(g)
    s = g["poker"]
    bb1 = poker._gid_at(s, s["bb_seat"])
    fold_out(g)
    poker.configure(g, {"size": 9})
    clock(20)
    poker.tick(g)
    assert s["size"] == 9 and poker._gid_at(s, s["sb_seat"]) == bb1
    invariants(g)


# ───────── ante, straddle, tête-à-tête ─────────
@pytest.mark.parametrize("key,val", [("ante", 10), ("straddle", True), ("bba", True)])
def test_ante_and_straddle_do_not_exist_in_the_lobby_nor_in_a_hand(clock, key, val):
    """Plus tard (SPEC-v3 § 1) : aucune clé, refusée partout ; le tête-à-tête de tournoi n'a jamais d'ante."""
    g = make(2, start=False, format="tournoi")
    with pytest.raises(poker.PokerError, match="Réglage inconnu"):
        poker.configure(g, {key: val})
    games.start(g)
    with pytest.raises(poker.PokerError, match="Réglage inconnu"):
        poker.configure(g, {key: val})
    s = g["poker"]
    for _ in range(12):
        v = poker.view(g, gid(0))
        assert v["table"]["blinds"]["ante"] == 0 and (v["table"]["level"] or {}).get("ante", 0) == 0
        assert s["button"] == s["sb_seat"]
        fold_out(g)
        clock(20)
        poker.tick(g)
    assert s["level"] >= 1 and all(e.get("ante", 0) == 0 for e in s["log"] if e["k"] == "level")


@pytest.mark.parametrize("structure", ["nl", "fl", "pl"])
def test_heads_up_small_blind_all_in_on_its_blind(clock, structure):
    """Tête-à-tête, le bouton (= PB) n'a que 5 : à tapis sur sa blinde. La GB n'a rien à suivre, ne parle pas ;
    5 lui reviennent (mise non suivie), le pot de 10 se joue."""
    g = make(2, size=2, start=False, random_seats=False, structure=structure)
    dealer(g)
    trim(g, gid(0), 5)
    games.start(g)
    s = g["poker"]
    assert s["button"] == s["sb_seat"] == 0 and gid(0) in s["allin"]
    assert s["to_act"] is None
    run_out(g, clock)
    r = s["results"]
    assert r["uncalled"] == {"seat": 1, "amount": 5}
    assert sum(p["amount"] for p in r["pots"]) == 10
    invariants(g)


@pytest.mark.parametrize("structure", ["nl", "fl"])
def test_heads_up_big_blind_all_in_for_less_needs_no_call(clock, structure):
    """Tête-à-tête, la GB n'a que 5 : la PB (5 posés) n'a rien à suivre ; pas de relance possible."""
    g = make(2, size=2, start=False, random_seats=False, structure=structure)
    dealer(g)
    trim(g, gid(1), 5)
    games.start(g)
    s = g["poker"]
    assert s["to_act"] is None
    run_out(g, clock)
    assert s["results"]["uncalled"] is None and sum(p["amount"] for p in s["results"]["pots"]) == 10
    invariants(g)


# ───────── limite fixe + tapis court ─────────
def test_fixed_limit_crazy_pineapple_all_in_before_the_discard(clock):
    """Crazy Pineapple en limite fixe : P0 à tapis 15 préflop (mise pleine, relance suivante à 25), les autres vont au
    flop ; le joueur à tapis jette aussi sa 3e carte ; au turn la mise passe à 20, plafond 80."""
    g = make(3, size=3, start=False, random_seats=False, variant="pine", structure="fl", discard_at="flop")
    dealer(g)
    trim(g, gid(0), 15)
    games.start(g)
    s = g["poker"]
    A, B, C = gid(0), gid(1), gid(2)
    m = poker.view(g, A)["me"]
    assert m["min_to"] == m["max_to"] == 15 and m["presets"] == []
    play(g, A, "bet", 15)
    assert (s["fl_lvl"], s["fl_count"]) == (15, 2)
    assert poker.view(g, B)["me"]["max_to"] == 25
    play(g, B, "call")
    play(g, C, "call")
    while s["street"] != "flop":
        clock(3)
        poker.tick(g)
    assert poker.view(g, B)["me"]["max_to"] == 10
    play(g, B, "check")
    play(g, C, "check")
    assert s["street"] == "discard" and len(s["hole"][A]) == 3
    clock(21)
    poker.tick(g)
    assert all(len(s["hole"][x]) == 2 for x in (A, B, C)) and A in s["discarded"]
    while s["street"] != "turn":
        clock(3)
        poker.tick(g)
    p = s["to_act"]
    assert poker.view(g, p)["me"]["max_to"] == 20
    for to in (20, 40, 60, 80):
        play(g, s["to_act"], "bet", to)
    assert poker.view(g, s["to_act"])["me"]["raise_why"] == "cap"
    invariants(g)


def test_fixed_limit_turn_short_all_in_at_the_third_bet_then_the_cap(clock):
    """Turn, 3 mises faites (20, 40, 60) ; un tapis pour 65 (5 < 10) ne compte pas : le suivant peut faire la 4e (80),
    puis plafond. Un tapis pour 70 (10 ≥ 10) compte, lui : plafond tout de suite."""
    for short, cap_after in ((65, False), (70, True)):
        g = make(4, size=4, start=False, random_seats=False, structure="fl")
        dealer(g)
        games.start(g)
        s = g["poker"]
        while s["street"] != "turn":
            p = s["to_act"]
            if p:
                play(g, p, "call" if poker.to_call(s, p) else "check")
            else:
                clock(3)
                poker.tick(g)
        order = [s["to_act"]]
        play(g, order[-1], "bet", 20)
        for to in (40, 60):
            order.append(s["to_act"])
            play(g, order[-1], "bet", to)
        x = s["to_act"]
        trim(g, x, short)
        assert poker.view(g, x)["me"]["max_to"] == short
        play(g, x, "bet", short)
        m = poker.view(g, s["to_act"])["me"]
        if cap_after:
            assert s["fl_count"] == 4 and m["raise_why"] == "cap"
        else:
            assert s["fl_count"] == 3 and m["max_to"] == 80
        invariants(g)


# ───────── Pot limite, Omaha et pots annexes ─────────
def test_pot_limit_omaha_short_big_blind_still_counts_full_blinds(clock):
    """PLO, la GB n'a que 5 : UTG suit 10, relance au plus à 35 (blindes pleines supposées, SPEC-v3 E3)."""
    g = make(4, size=4, start=False, random_seats=False, variant="plo")
    dealer(g)
    trim(g, gid(2), 5)
    games.start(g)
    s = g["poker"]
    assert s["to_act"] == gid(3) and s["blind_short"] == 5
    m = poker.view(g, gid(3))["me"]
    assert m["to_call"] == 10 and m["max_to"] == 35
    assert any(p["label"] == "Pot" and p["to"] == 35 for p in m["presets"])


def test_pot_limit_omaha_side_pots_odd_chip_and_two_plus_three(clock):
    """PLO à 3, tapis 15 / 45 / 95. P0 (D) tapis 15, P1 (PB) tapis 45, P2 (GB) suit. Tableau K♠ Q♠ J♠ 5♠ 2♦ :
    P0 et P1 ont la quinte à l'As (A + 10 de la main), P2 n'a PAS de couleur (une seule pique en main).
    Principal 45 partagé 25 / 20 (jeton impair au 1er à gauche du bouton : P1), annexe 60 à P1, rien de rendu."""
    g = make(3, size=3, start=False, random_seats=False, variant="plo")
    dealer(g)
    A, B, C = gid(0), gid(1), gid(2)
    trim(g, A, 15)
    trim(g, B, 45)
    trim(g, C, 95)
    games.start(g)
    s = g["poker"]
    deal(g, {A: ["AH", "10H", "3C", "4D"], B: ["AD", "10D", "6C", "7C"], C: ["AS", "9C", "8C", "3H"]},
         ["KS", "QS", "JS", "5S", "2D"])
    assert poker._bounds(s, A)[2:] == (15, 15)
    play(g, A, "bet", 15)
    assert poker._bounds(s, B)[2:] == (25, 45)  # tapis de 15 incomplet : relance minimum toujours 10
    play(g, B, "bet", 45)
    assert not poker.view(g, C)["me"]["can_raise"]
    play(g, C, "call")
    run_out(g, clock)
    r = s["results"]
    pots = {p["amount"]: p for p in r["pots"]}
    assert set(pots) == {45, 60}
    assert [(w["seat"], w["amount"]) for w in pots[45]["winners"]] == [(1, 25), (0, 20)]
    assert [(w["seat"], w["amount"]) for w in pots[60]["winners"]] == [(1, 60)]
    assert r["odd"] == {"pot": 0, "seat": 1} and r["uncalled"] is None
    assert {x["seat"]: x["label"] for x in r["shown"]}[2] == "Hauteur As"
    assert [s["people"][x]["stack"] for x in (A, B, C)] == [20, 85, 50]
    invariants(g)


def test_pot_limit_omaha_max_after_a_short_all_in_and_a_side_pot(clock):
    """PLO au flop, pot 30 : P1 mise 30 ; P2 tapis 45 (relance incomplète) ; P0 (pas encore parlé) : suivre 45, pot
    30 + 30 + 45 + 45 = 150, au plus à 45 + 150 = 195 ; au moins à 45 + 30 = 75."""
    g = make(3, size=3, start=False, random_seats=False, variant="plo")
    dealer(g)
    games.start(g)
    s = g["poker"]
    while s["street"] != "flop":
        p = s["to_act"]
        if p:
            play(g, p, "call" if poker.to_call(s, p) else "check")
        else:
            clock(3)
            poker.tick(g)
    assert poker._pot_total(s) == 30 and s["to_act"] == gid(1)
    play(g, gid(1), "bet", 30)
    trim(g, gid(2), 45)
    play(g, gid(2), "bet", 45)
    assert poker._bounds(s, gid(0))[2:] == (75, 195)
    invariants(g)


# ───────── parties de bots : tailles changées, départs, retours, recharges ─────────
def bot_game(seed, resize=True, steps=1500):
    """Partie de bots (variante, mises et format tirés) ; entre deux mains : taille changée (si `resize`), départs,
    retours, recharges. Rend les mains où un joueur resté servi paie la GB deux fois de suite."""
    import random
    R = random.Random(seed)
    fmt = R.choice(["libre", "libre", "tournoi"])
    variant = R.choice(["nlhe", "plo", "pine"])
    structure = R.choice({"nlhe": ["nl", "pl", "fl"], "plo": ["pl", "nl"], "pine": ["nl", "fl"]}[variant])
    n = R.randint(3, 9)
    poker.RNG = random.Random(seed)
    g = games.new_game("poker", host=gid(0), name="P0")
    for i in range(1, n):
        games.join(g, gid(i), f"P{i}")
    poker.configure(g, {"format": fmt, "variant": variant})
    poker.configure(g, {"structure": structure, "size": 9, "random_seats": False})
    for i, seat in enumerate(sorted(R.sample(range(9), n))):
        poker.sit(g, g["players"][i]["id"], seat)
    games.start(g)
    s, hist, out, now = g["poker"], [], [], [poker._now()]

    def tick(dt):
        now[0] += dt
        poker._now = lambda: now[0]
        games.time.time = lambda: now[0]
        poker.tick(g)

    for _ in range(steps):
        if g["phase"] != "play":
            break
        if s["hand_no"] and (not hist or hist[-1][0] != s["hand_no"]):
            hist.append((s["hand_no"], poker._gid_at(s, s["bb_seat"]), dict(s["blinds_of"])))
        p = s["to_act"]
        if p:
            m, r = poker.view(g, p)["me"], R.random()
            if m["can_raise"] and r < .25:
                play(g, p, "bet", R.choice([m["min_to"], m["max_to"]]))
            elif r < .2 and not m["can_check"]:
                play(g, p, "fold")
            else:
                play(g, p, "check" if m["can_check"] else "call")
        elif s["street"] == "discard":
            tick(21)
        else:
            if s["street"] == "between":
                r, seated = R.random(), sum(1 for x in s["seats"] if x["gid"])
                if r < .15 and resize:
                    try:
                        poker.configure(g, {"size": R.randint(max(2, seated), 9)})
                    except poker.PokerError:
                        pass
                elif r < .25 and len(g["players"]) > 3:
                    q = R.choice([x["id"] for x in g["players"][1:]])
                    games.leave(g, q)
                    out.append(q)
                elif r < .35 and out and fmt == "libre":
                    q = out.pop()
                    games.join(g, q, "R")
                    free = [i for i, x in enumerate(s["seats"]) if not x["gid"]]
                    if free:
                        try:
                            poker.sit(g, q, R.choice(free), R.choice(["post", "wait"]))
                        except poker.PokerError:
                            pass
                for x in list(s["people"]):
                    if s["people"][x]["stack"] == 0:
                        try:
                            poker.rebuy(g, x)
                        except poker.PokerError:
                            pass
            tick(R.choice([2, 5, 20]))
        invariants(g)
    return [(b[0], b[1][-2:]) for a, b in zip(hist, hist[1:])
            if b[0] == a[0] + 1 and a[1] == b[1] and b[2].get(a[1]) == "bb"]


SHRINK_SEEDS = [18, 61, 164]  # graines où une taille réduite a fait payer la GB deux fois (relecture du 01.01)


@pytest.mark.parametrize("seed", SHRINK_SEEDS)
def test_bots_with_table_resizes_never_pay_the_big_blind_twice(monkeypatch, seed):
    Clock(monkeypatch)
    assert bot_game(seed) == []


@pytest.mark.parametrize("seed", SHRINK_SEEDS + list(range(200, 212)))
def test_bots_without_resizes_never_pay_the_big_blind_twice(monkeypatch, seed):
    Clock(monkeypatch)
    assert bot_game(seed, resize=False) == []

"""Poker, série v3 (SPEC-v3 du 01.01.2027) : préréglages, réglages pris en pleine main, limite fixe, Pineapple (E1),
places des éliminés (E2), Pot limite préflop (E3), abattage ouvert par défaut, rythme de fin de main (partition TEMPO),
moments forts, `sweat`, fin de partie à l'heure. Donnes truquées : mains et paquet posés après le lancement."""
import random

import pytest

from app import games, poker
from app import poker_hands as H
from tests.poker_kit import Clock, gid, invariants, make, play, private_ok


@pytest.fixture
def clock(monkeypatch):
    return Clock(monkeypatch)


def dealer_first(g):
    poker.RNG.choice = lambda seq: seq[0]  # 1re donne : D sur la place 0, PB 1, GB 2 (tête-à-tête : D = PB = 0)


def table(n, **settings):
    g = make(n, size=n, start=False, random_seats=False, **settings)
    dealer_first(g)
    games.start(g)
    return g


def deal(g, hands, board):
    """Mains et tableau truqués, après le lancement : le paquet donne brûle, flop, brûle, turn, brûle, river."""
    s = g["poker"]
    for x, cards in hands.items():
        s["hole"][x] = list(cards)
    used = set(board) | {c for cs in s["hole"].values() for c in cs}
    rest = [c for c in H.deck() if c not in used]
    burns, rest = rest[:3], rest[3:]
    s["deck"] = rest + [board[4], burns[2], board[3], burns[1], board[2], board[1], board[0], burns[0]]
    poker._compute_made(s)


def to_end(g, clock, river_bet=True):
    s = g["poker"]
    while s["street"] not in ("between", "idle") and g["phase"] == "play":
        p = s["to_act"]
        if not p:
            clock(3)
            poker.tick(g)
            continue
        me = poker.view(g, p)["me"]
        if river_bet and s["street"] == "river" and me["can_check"] and me["can_raise"]:
            play(g, p, "bet", me["min_to"])
        else:
            play(g, p, "call" if poker.to_call(s, p) else "check")
        invariants(g)


def to_street(g, clock, street):
    s = g["poker"]
    while s["street"] != street:
        p = s["to_act"]
        if p:
            play(g, p, "call" if poker.to_call(s, p) else "check")
        else:
            clock(3)
            poker.tick(g)


def pause(g):
    s = g["poker"]
    return round(s["next_at"] - s["hand_end_at"], 2)


def trim(g, x, stack):
    st = g["poker"]["people"][x]
    st["given"] -= st["stack"] - stack
    st["stack"] = stack


# ───────── préréglages (§ 3) ─────────
KEYS = sorted(poker.LOBBY_KEYS - {"blinds"}) + ["sb", "bb", "level"]


@pytest.mark.parametrize("name", sorted(poker.PRESETS))
def test_every_preset_sets_every_value_and_starts(name):
    want = poker.PRESETS[name]
    for n in ((3,) if want["format"] == "sprint" else (2, 3, 5, 6)):
        g = make(n, start=False)
        poker.configure(g, {"preset": name})
        s = g["poker"]
        for k, v in want.items():
            assert (f"{s['sb']}/{s['bb']}" if k == "blinds" else s[k]) == v, (name, n, k)
        assert s["size"] >= n and s["size"] <= poker.CAP.get(want["format"], 9)
        assert all(p["stack"] == want["start_stack"] for p in s["people"].values())
        games.start(g)
        invariants(g)


def test_a_preset_then_another_is_the_other_on_a_fresh_room():
    for a in poker.PRESETS:
        for b in poker.PRESETS:
            for n in (2, 5) if "sprint" not in (a, b) else (2, 3):
                g, f = make(n, start=False), make(n, start=False)
                poker.configure(g, {"preset": a})
                poker.configure(g, {"preset": b})
                poker.configure(f, {"preset": b})
                assert {k: g["poker"][k] for k in KEYS} == {k: f["poker"][k] for k in KEYS}, (a, b, n)
                assert [(p["stack"], p["given"]) for p in g["poker"]["people"].values()] == \
                       [(p["stack"], p["given"]) for p in f["poker"]["people"].values()]


def test_preset_size_follows_the_room_and_eclair_stays_at_six():
    g = make(3, start=False)  # seat_room : 5 places pour 3 personnes
    s = g["poker"]
    assert s["room_size"] == 5
    poker.configure(g, {"size": 9})
    poker.configure(g, {"preset": "classique"})
    assert s["size"] == 5  # jamais la taille d'avant qui fuit
    g = make(7, start=False)
    with pytest.raises(poker.PokerError, match="Éclair : 6 places au plus"):
        poker.configure(g, {"preset": "eclair"})
    assert g["poker"]["room_size"] == 9 and poker.configure(g, {"preset": "tournoi"}) is None


def test_preset_only_in_the_lobby_and_only_a_known_one(clock):
    g = make(3, start=False)
    with pytest.raises(poker.PokerError, match="Table inconnue"):
        poker.configure(g, {"preset": "vegas"})
    games.start(g)
    with pytest.raises(poker.PokerError, match="salle d'attente"):
        poker.configure(g, {"preset": "classique"})


def test_room_size_is_kept_by_a_replay():
    g = make(3, start=False)
    games.start(g)
    poker.finish(g)
    poker.reset(g)
    assert g["poker"]["room_size"] == 5 and poker.view(g, gid(0))["table"]["room_size"] == 5


# ───────── mises, variante, abattage ouvert ─────────
@pytest.mark.parametrize("settings", [{"variant": "plo", "structure": "fl"}, {"structure": "fl", "variant": "plo"}])
def test_fixed_limit_is_refused_in_omaha_in_both_orders(settings):
    g = make(3, start=False)
    with pytest.raises(poker.PokerError, match="Limite fixe : Hold'em et Pineapple seulement"):
        poker.configure(g, settings)


def test_omaha_on_a_fixed_limit_table_goes_back_to_pot_limit():
    g = make(3, start=False, structure="fl")
    poker.configure(g, {"variant": "plo"})
    assert g["poker"]["structure"] == "pl"


def test_pineapple_label_follows_the_discard():
    g = make(3, start=False, variant="pine")
    assert poker.view(g, gid(0))["table"]["variant_label"] == "Crazy Pineapple"
    assert poker.mode_label(g) == "Crazy Pineapple · Partie libre"
    poker.configure(g, {"discard_at": "preflop"})
    assert poker.view(g, gid(0))["table"]["variant_label"] == "Pineapple"


def test_open_showdown_is_on_and_follows_the_help_in_the_lobby_only(clock):
    g = make(3, start=False)
    s = g["poker"]
    assert s["open_showdown"] is True
    poker.configure(g, {"help": "name"})
    assert s["open_showdown"] is False
    poker.configure(g, {"help": "all"})
    assert s["open_showdown"] is True
    poker.configure(g, {"help": "serious", "open_showdown": True})
    assert s["open_showdown"] is True
    games.start(g)
    poker.configure(g, {"help": "all"})
    assert s["next_settings"] == {} and s["help_next"] == "all" and s["open_showdown"] is True


# ───────── réglages pris en pleine main (§ 4.4) ─────────
def test_a_setting_during_a_hand_waits_for_the_next_hand_and_is_announced(clock):
    g = table(3)
    s = g["poker"]
    poker.configure(g, {"blinds": "10/20", "think": 30})
    assert (s["sb"], s["bb"], s["think"]) == (5, 10, 0)
    assert s["next_settings"] == {"blinds": "10/20", "think": 30}
    assert poker.view(g, gid(0))["table"]["next"] == {"blinds": "10/20", "think": 30}
    notes = [e["text"] for e in s["log"] if e["k"] == "notice"]
    assert "Blindes 10/20 à partir de la prochaine main." in notes
    assert "Temps pour jouer : 30 s à partir de la prochaine main." in notes
    to_end(g, clock)
    assert s["bb"] == 10  # entre deux mains, la main est encore à l'écran : toujours en attente
    clock(18)
    poker.tick(g)
    assert (s["sb"], s["bb"], s["think"]) == (10, 20, 30) and s["next_settings"] == {}
    assert s["current_bet"] == 20
    invariants(g)


def test_a_setting_back_to_the_current_value_cancels_the_wait(clock):
    g = table(3)
    s = g["poker"]
    poker.configure(g, {"blinds": "25/50"})
    poker.configure(g, {"blinds": "5/10"})
    assert s["next_settings"] == {}
    poker.configure(g, {"size": 3})  # déjà la valeur : rien à attendre, rien à dire
    assert s["next_settings"] == {}


def test_a_setting_is_checked_at_once_then_again_at_the_next_deal(clock):
    g = make(3, size=5, start=False, random_seats=False)
    dealer_first(g)
    games.start(g)
    s = g["poker"]
    with pytest.raises(poker.PokerError, match="Moins de places"):
        poker.configure(g, {"size": 2})
    poker.configure(g, {"size": 4})
    assert "La table passe à 4 places à la prochaine main." in [e["text"] for e in s["log"] if e["k"] == "notice"]
    for i in (3, 4):
        games.join(g, gid(i), f"P{i}")
        poker.sit(g, gid(i), i)
    to_end(g, clock)
    clock(18)
    poker.tick(g)
    assert s["size"] == 5 and s["next_settings"] == {}
    assert "La table garde 5 places : 5 joueurs sont assis." in [e["text"] for e in s["log"] if e["k"] == "notice"]
    invariants(g)


def test_blinds_of_a_tournament_stay_in_the_lobby(clock):
    g = make(3, format="tournoi")
    with pytest.raises(poker.PokerError, match="salle d'attente"):
        poker.configure(g, {"blinds": "25/50"})


def test_a_setting_while_the_table_waits_applies_at_once(clock):
    g = make(2, size=3, start=False, random_seats=False)
    games.start(g)
    s = g["poker"]
    games.leave(g, gid(1))
    to_end(g, clock)
    clock(18)
    poker.tick(g)
    assert s["street"] == "idle"
    poker.configure(g, {"think": 20, "entry": "wait"})
    assert s["think"] == 20 and s["entry"] == "wait" and s["next_settings"] == {}
    notes = [e["text"] for e in s["log"] if e["k"] == "notice"]
    assert "Temps pour jouer : 20 s." in notes and "Qui arrive en cours attendra la grosse blinde." in notes


# ───────── limite fixe (§ 4.1, FL1 à FL10) ─────────
def me(g, x):
    return poker.view(g, x)["me"]


def test_fl1_preflop_cap_at_six(clock):
    g = table(6, structure="fl")
    s = g["poker"]
    D, SB, BB, UTG, MP, CO = (gid(i) for i in range(6))
    m = me(g, UTG)
    assert m["min_to"] == m["max_to"] == 20 and m["presets"] == []
    assert poker.view(g, UTG)["bets"] == {"n": 1, "max": 4}
    assert poker.view(g, UTG)["table"]["limit"] == {"small": 10, "big": 20, "cap": 4}
    with pytest.raises(poker.PokerError, match="Limite fixe : la mise va à 20"):
        play(g, UTG, "bet", 30)
    play(g, UTG, "bet", 20)
    play(g, MP, "bet", 30)
    play(g, CO, "bet", 40)
    m = me(g, D)
    assert not m["can_raise"] and m["raise_why"] == "cap" and m["to_call"] == 40
    play(g, D, "call")
    assert me(g, SB)["to_call"] == 35 and not me(g, SB)["can_raise"]
    play(g, SB, "call")
    play(g, BB, "call")
    m = me(g, UTG)
    assert m["to_call"] == 20 and not m["can_raise"]
    invariants(g)


def test_fl2_flop_cap(clock):
    g = table(3, structure="fl")
    s = g["poker"]
    to_street(g, clock, "flop")
    A, B, C = gid(1), gid(2), gid(0)
    assert s["to_act"] == A and me(g, A)["max_to"] == 10
    play(g, A, "bet", 10)
    play(g, B, "bet", 20)
    play(g, C, "bet", 30)
    play(g, A, "bet", 40)
    assert me(g, B)["raise_why"] == "cap" and me(g, B)["to_call"] == 20


def turn_fl(n, stacks):
    """Limite fixe au turn, tout le monde a suivi ; stacks = {gid: tapis au turn}."""
    def run(clock):
        g = table(n, structure="fl")
        to_street(g, clock, "turn")
        for x, st in stacks.items():
            trim(g, x, st)
        return g
    return run


def test_fl3_full_all_in_reopens(clock):
    g = turn_fl(3, {gid(2): 35})(clock)
    A, B, C = gid(1), gid(2), gid(0)
    play(g, A, "bet", 20)
    assert me(g, B)["min_to"] == me(g, B)["max_to"] == 35
    play(g, B, "bet", 35)
    s = g["poker"]
    assert (s["fl_lvl"], s["fl_count"]) == (35, 2)
    assert me(g, C)["to_call"] == 35 and me(g, C)["max_to"] == 55
    play(g, C, "call")
    assert me(g, A)["can_raise"] and me(g, A)["max_to"] == 55
    invariants(g)


def test_fl4_short_all_in_does_not_reopen(clock):
    g = turn_fl(3, {gid(2): 25})(clock)
    A, B, C = gid(1), gid(2), gid(0)
    play(g, A, "bet", 20)
    play(g, B, "bet", 25)
    s = g["poker"]
    assert (s["current_bet"], s["fl_lvl"], s["fl_count"]) == (25, 20, 1)
    assert me(g, C)["max_to"] == 40
    play(g, C, "call")
    m = me(g, A)
    assert m["to_call"] == 5 and not m["can_raise"] and m["raise_why"] == "incomplete"


def test_fl5_two_short_all_ins_make_a_full_bet(clock):
    g = turn_fl(4, {gid(2): 25, gid(3): 30})(clock)
    A, B, C, D = gid(1), gid(2), gid(3), gid(0)
    play(g, A, "bet", 20)
    play(g, B, "bet", 25)
    play(g, C, "bet", 30)
    s = g["poker"]
    assert (s["fl_lvl"], s["fl_count"]) == (30, 2) and me(g, D)["max_to"] == 50
    play(g, D, "call")
    assert me(g, A)["can_raise"]


@pytest.mark.parametrize("short,lvl,count,b_to", [(5, 0, 0, 20), (10, 10, 1, 30)])
def test_fl6_river_all_in_for_less(clock, short, lvl, count, b_to):
    g = table(3, structure="fl")
    to_street(g, clock, "river")
    A, B = gid(1), gid(2)
    trim(g, A, short)
    assert me(g, A)["max_to"] == short
    play(g, A, "bet", short)
    s = g["poker"]
    assert (s["fl_lvl"], s["fl_count"], s["current_bet"]) == (lvl, count, short)
    assert me(g, B)["to_call"] == short and me(g, B)["max_to"] == b_to


def test_fl7_cap_even_heads_up(clock):
    g = table(2, structure="fl")
    BTN, BB = gid(0), gid(1)
    play(g, BTN, "bet", 20)
    play(g, BB, "bet", 30)
    play(g, BTN, "bet", 40)
    assert me(g, BB)["raise_why"] == "cap"


def test_fl8_short_big_blind(clock):
    g = make(3, size=3, start=False, random_seats=False, structure="fl")
    dealer_first(g)
    trim(g, gid(2), 5)
    games.start(g)
    m = me(g, gid(0))
    assert m["to_call"] == 10 and m["max_to"] == 20


def test_fl9_short_all_in_preflop(clock):
    g = make(3, size=3, start=False, random_seats=False, structure="fl")
    dealer_first(g)
    trim(g, gid(0), 15)
    games.start(g)
    assert me(g, gid(0))["min_to"] == me(g, gid(0))["max_to"] == 15
    play(g, gid(0), "bet", 15)
    assert g["poker"]["fl_lvl"] == 15 and me(g, gid(1))["max_to"] == 25


def test_fl10_tournament_sizes(clock):
    g = make(4, size=4, start=False, random_seats=False, format="tournoi", structure="fl")
    dealer_first(g)
    s = g["poker"]
    s["level"], s["sb"], s["bb"] = 2, 25, 50
    games.start(g)
    assert me(g, gid(3))["max_to"] == 100
    to_street(g, clock, "turn")
    for i, to in zip((1, 2, 3, 0), (100, 200, 300, 400)):
        assert me(g, gid(i))["max_to"] == to
        play(g, gid(i), "bet", to)
    assert me(g, gid(1))["raise_why"] == "cap"


def test_fixed_limit_advice_gives_no_amount(clock):
    g = table(3, structure="fl")
    s = g["poker"]
    to_street(g, clock, "flop")
    for x in s["dealt"]:
        a = poker._advice(s, x, 10)
        assert a is None or not any(w in a["full"] + a["short"] for w in ("pot", "Suivre", "GB"))


def test_fixed_limit_random_hands_never_break_the_cap(clock):
    rng = random.Random(7)
    for seed in range(6):
        g = make(rng.choice([2, 3, 5, 6]), seed=seed, structure="fl", variant=rng.choice(["nlhe", "pine"]))
        s = g["poker"]
        for _ in range(400):
            p = s["to_act"]
            if s["street"] == "discard":
                x = next(x for x in poker._live(s) if x not in s["discarded"])
                poker.discard(g, x, s["hole"][x][0], poker._token(s))
            elif p:
                m = me(g, p)
                r = rng.random()
                if m["can_raise"] and r < .45:
                    lvl = s["fl_lvl"]
                    assert m["min_to"] == m["max_to"] and m["presets"] == []
                    assert m["max_to"] == min(lvl + poker._fl_size(s), poker._sc(s, p) + s["people"][p]["stack"])
                    play(g, p, "bet", m["max_to"])
                elif r < .55 and poker.to_call(s, p):
                    play(g, p, "fold")
                else:
                    play(g, p, "call" if poker.to_call(s, p) else "check")
            else:
                clock(rng.choice([3, 20]))
                poker.tick(g)
            assert s["fl_count"] <= poker.FL_CAP
            invariants(g)
            private_ok(g, rng.choice(s["dealt"] or [gid(0)]))


# ───────── Pineapple (E1) ─────────
def test_e1_pineapple_names_the_best_of_the_three_pairs():
    assert H.made(["AS", "KS", "QS"], ["JD", "10C", "2H"])["label"] == "Hauteur As"
    assert H.made(["AS", "AD", "KC"], ["KD", "KH", "2S"])["label"] == "Brelan de Rois"
    key, five = H.best_hold(["AS", "AD", "KC"], ["KD", "KH", "2S"])
    assert len(set(five) & {"AS", "AD", "KC"}) <= 2


# ───────── E2 : places des éliminés ─────────
@pytest.mark.parametrize("starts,places", [((800, 300), (4, 5)), ((300, 300), (4, 4)), ((800, 300, 300), (3, 4, 4))])
def test_e2_two_busts_in_one_hand_get_the_right_places(clock, starts, places):
    n = 3 + len(starts) if len(starts) < 3 else 5
    g = make(n, size=n, format="tournoi", random_seats=False)
    s = g["poker"]
    while s["street"] != "between":
        play(g, s["to_act"], "fold" if poker.to_call(s, s["to_act"]) else "check")
    out = [gid(n - 1 - i) for i in range(len(starts))]
    for x, st in zip(out, starts):
        s["people"][x].update(stack=0, start=st)
    poker._bust(s, out)
    logged = {poker._gid_at(s, e["seat"]): e["place"] for e in s["log"] if e["k"] == "bust"}
    assert tuple(logged[x] for x in out) == places
    rank = {x: place for x, place, _ in poker._ranking(g, s)}
    assert all(rank[x] == logged[x] for x in out)


def test_a_player_without_chips_in_a_free_game_is_logged_broke(clock):
    g = table(2)
    s = g["poker"]
    trim(g, gid(1), 100)
    while s["street"] not in ("between", "idle"):
        p = s["to_act"]
        if not p:
            clock(3)
            poker.tick(g)
            continue
        m = me(g, p)
        play(g, p, "bet", m["max_to"]) if m["can_raise"] else play(g, p, "call" if poker.to_call(s, p) else "check")
    zero = [x for x in s["dealt"] if s["people"][x]["stack"] == 0]
    assert [poker._gid_at(s, e["seat"]) for e in s["log"] if e["k"] == "broke"] == zero


# ───────── E3 : Pot limite, préflop ─────────
def test_e3_pot_limit_counts_full_blinds_preflop(clock):
    g = make(4, size=4, structure="pl")
    s = g["poker"]
    a = s["to_act"]
    assert poker._bounds(s, a)[3] == 35
    play(g, a, "bet", 35)
    assert poker._bounds(s, s["to_act"])[3] == 120


def test_e3_dead_small_blind_still_allows_35(clock):
    g = make(5, size=5, structure="pl", random_seats=False)
    s = g["poker"]
    bb = poker._gid_at(s, s["bb_seat"])
    while s["street"] != "between":
        play(g, s["to_act"], "fold")
    games.leave(g, bb)
    clock(18)
    poker.tick(g)
    assert s["dead_sb"] and s["blind_short"] == 5
    m = me(g, s["to_act"])
    assert m["max_to"] == 35 and any(p["label"] == "Pot" and p["to"] == 35 for p in m["presets"])


def test_e3_after_the_flop_the_real_pot(clock):
    g = table(4, structure="pl")
    to_street(g, clock, "flop")
    s = g["poker"]
    a = s["to_act"]
    assert s["blind_short"] == 0 and poker._pot_total(s) == 40
    play(g, a, "bet", 20)
    assert poker._bounds(s, s["to_act"])[3] == 100  # pot 40 + 20, + 20 à suivre, + 20 : pot + 3 × la mise


# ───────── rythme de fin de main (§ 5.3) ─────────
def showdown(clock, a, b, board, river_bet=True, **settings):
    """Tête-à-tête truqué joué jusqu'au bout : GB (place 1) = a, D et PB (place 0) = b."""
    g = table(2, **settings)
    deal(g, {gid(1): a, gid(0): b}, board)
    to_end(g, clock, river_bet)
    return g


def test_pause_everyone_folds(clock):
    g = table(3, help="serious")
    s = g["poker"]
    while s["street"] != "between":
        play(g, s["to_act"], "fold")
    assert pause(g) == 7.0 and s["results"]["tempo"]["pause"] == 7000


@pytest.mark.parametrize("a,b,board,want,cat", [
    (["AS", "AD"], ["KC", "QH"], ["2C", "7D", "9S", "4H", "JC"], 9.0, 1),             # paire d'As
    (["9C", "8D"], ["AS", "AD"], ["7H", "6S", "5D", "2C", "KH"], 9.06, 4),            # quinte
    (["KS", "KD"], ["7S", "7H"], ["KC", "7D", "2S", "2H", "9C"], 10.66, 6),           # full contre full (palier 1,5 s : « deux brelans » se lit)
    (["AS", "KS"], ["9H", "9D"], ["QS", "JS", "10S", "9C", "9S"], 11.16, 9),          # royale contre carré
])
def test_pause_follows_the_winning_hand(clock, a, b, board, want, cat):
    g = showdown(clock, a, b, board)
    s = g["poker"]
    assert pause(g) == want
    top = s["results"]["pots"][0]["winners"][0]
    assert top["cat"] == cat and len(top["five"]) == 5
    assert s["results"]["tempo"]["pause"] == round(want * 1000)
    assert s["next_at"] >= s["hand_end_at"] + poker.TEMPO["lag"] + s["results"]["tempo"]["ms"] / 1000


def test_pause_floor_is_the_same_with_any_help(clock):
    g = showdown(clock, ["AS", "AD"], ["KC", "QH"], ["2C", "7D", "9S", "4H", "JC"], help="name")
    assert pause(g) == 9.0


def test_worst_case_pause_stays_under_the_cap():
    s = {"runout": False, "sweat": None}
    moments = [{"k": "cooler"}, {"k": "river"}, {"k": "split"}]
    choreo = poker._choreo(s, True, True, 9, 9, moments, {i: [str(i)] for i in range(8)}) + poker.TEMPO["bust"]
    assert round(choreo, 2) == 13.19
    floor = max(5.0, 1.5 + 0.3 * 9 + 0.8 * 8) + 2.0
    assert round(min(18, max(floor, 1 + choreo + 3.5)), 2) == 17.69


def test_moments_cooler_and_a_mucked_hand(clock):
    board = ["KC", "7D", "2S", "4H", "9C"]
    g = showdown(clock, ["KS", "KD"], ["7S", "7H"], board, river_bet=False)
    m = g["poker"]["results"]["moments"]
    assert m == [{"k": "cooler", "seats": [1, 0], "cats": [3, 3]}]
    g = showdown(clock, ["KS", "KD"], ["7S", "7H"], board, river_bet=False, open_showdown=False)
    s = g["poker"]
    assert s["results"]["mucked"] == [0] and s["results"]["moments"] == []
    assert pause(g) == 9.0


def test_the_same_straight_for_both_is_a_split_not_a_cooler(clock):
    """Tableau 5 6 7 8 9 : les deux jouent le tableau. Aucun duel « Quinte contre quinte » annoncé, seulement le
    partage ; le nom de la main dit « · à tous » une seule fois (l'écran ne fait que le mettre en retrait)."""
    g = showdown(clock, ["2C", "3D"], ["2D", "3H"], ["5S", "6H", "7D", "8C", "9S"])
    assert [m["k"] for m in g["poker"]["results"]["moments"]] == ["split"]
    assert H.made(["2C", "3D"], ["5S", "6H", "7D", "8C", "9S"])["label"] == "Quinte au 9 · à tous"


def test_moments_river_and_split(clock):
    g = showdown(clock, ["AS", "AD"], ["KS", "KD"], ["2C", "7D", "9S", "4H", "KC"])
    assert {"k": "river", "seats": [0]} in g["poker"]["results"]["moments"]
    g = showdown(clock, ["AS", "2D"], ["AD", "3C"], ["KC", "KD", "QS", "QH", "JC"])
    assert {"k": "split", "pot": 0, "seats": [1, 0]} in g["poker"]["results"]["moments"]


def test_trips2_full_of_two_trips_keeps_its_name(clock):
    g = showdown(clock, ["7S", "7H"], ["4C", "5D"], ["7D", "KC", "KH", "KS", "2D"])
    s = g["poker"]
    mine = next(x for x in s["results"]["shown"] if x["seat"] == 1)
    assert mine["label"] == "Full aux Rois par les 7" and mine["trips2"] and mine["cat"] == 6
    award = [e for e in s["log"] if e["k"] == "award"][-1]
    assert award["winners"][0]["trips2"] and award["winners"][0]["label"] == "Full aux Rois par les 7"


def test_an_uncontested_pot_tells_nothing_of_the_winner(clock):
    g = table(3)
    s = g["poker"]
    while s["street"] != "between":
        play(g, s["to_act"], "fold")
    w = s["results"]["pots"][0]["winners"][0]
    assert w["cat"] is None and w["five"] is None and w["trips2"] is None and s["results"]["moments"] == []
    award = [e for e in s["log"] if e["k"] == "award"][-1]
    assert award["winners"][0]["five"] is None


# ───────── tapis : sweat, lead, labels ─────────
def shove_hu(g, clock):
    s = g["poker"]
    while s["to_act"]:
        p = s["to_act"]
        m = me(g, p)
        play(g, p, "bet", m["max_to"]) if m["can_raise"] else play(g, p, "call")


def test_sweat_is_false_when_the_river_changes_nothing(clock):
    g = table(2)
    deal(g, {gid(1): ["AS", "AD"], gid(0): ["2C", "3D"]}, ["AH", "AC", "KS", "KH", "7H"])
    shove_hu(g, clock)
    s = g["poker"]
    show = [e for e in s["log"] if e["k"] == "show"]
    assert show[-1]["lead"] == [1] and "lead" not in show[0]
    clock(3)
    poker.tick(g)
    flop = [e for e in s["log"] if e["k"] == "board"][-1]
    assert flop["lead"] == [1] and set(flop["labels"]) == {"0", "1"} and "sweat" not in flop
    assert round(s["due"]["at"] - poker._now(), 2) == 2.56
    clock(3)
    poker.tick(g)
    turn = [e for e in s["log"] if e["k"] == "board"][-1]
    assert turn["sweat"] is False and round(s["due"]["at"] - poker._now(), 2) == 1.5
    clock(3)
    poker.tick(g)
    assert s["street"] == "between"
    # river normale, verdict, carré, un pot, « plus de jetons » (aucune main à retourner : déjà montrées)
    assert s["results"]["tempo"]["ms"] == round((0.6 + 0.45 + 1.3 + 1.35 + 1.2) * 1000)


def test_sweat_counts_a_card_hidden_in_a_folded_hand(clock):
    g = table(3)
    s = g["poker"]
    deal(g, {gid(0): ["KC", "3H"], gid(1): ["AS", "AD"], gid(2): ["KS", "KD"]}, ["AH", "7C", "2D", "KH", "3S"])
    play(g, gid(0), "fold")  # la seule carte qui change tout (KC) est dans sa main couchée
    shove_hu(g, clock)
    for _ in range(2):
        clock(3)
        poker.tick(g)
    turn = [e for e in s["log"] if e["k"] == "board"][-1]
    assert s["street"] == "turn" and turn["sweat"] is True and s["sweat"] is True
    assert round(s["due"]["at"] - poker._now(), 2) == 2.0
    clock(3)
    poker.tick(g)
    assert s["results"]["tempo"]["ms"] >= 1970  # river à suspense


def test_lead_and_labels_only_in_an_all_in_run(clock):
    g = showdown(clock, ["AS", "AD"], ["KC", "QH"], ["2C", "7D", "9S", "4H", "JC"])
    assert not any("lead" in e or "labels" in e for e in g["poker"]["log"])


def test_lead_before_the_flop_is_the_highest_pair_in_holdem_only(clock):
    g = table(2)
    deal(g, {gid(1): ["9S", "9D"], gid(0): ["AC", "KD"]}, ["2C", "7D", "4S", "4H", "JC"])
    shove_hu(g, clock)
    assert [e for e in g["poker"]["log"] if e["k"] == "show"][-1]["lead"] == [1]
    g = table(2)
    deal(g, {gid(1): ["QS", "9D"], gid(0): ["AC", "KD"]}, ["2C", "7D", "4S", "4H", "JC"])
    shove_hu(g, clock)
    assert [e for e in g["poker"]["log"] if e["k"] == "show"][-1]["lead"] == []


def test_sweat_cost_in_omaha_with_nine_hands(clock):
    import time
    g = make(9, size=9, variant="plo")
    s = g["poker"]
    s["board"] = s["deck"][:4]
    for x in s["dealt"]:
        s["shown"][x] = list(s["hole"][x])
    t = time.perf_counter()
    poker._sweat(s)
    assert time.perf_counter() - t <= 0.15


# ───────── temps de réflexion, main suivante, fin de partie ─────────
def test_thinking_time_starts_once_the_flop_is_turned_even_after_an_early_check(clock):
    g = table(3, think=30)
    s = g["poker"]
    to_street(g, clock, "flop")
    SB, BB, D = gid(1), gid(2), gid(0)
    assert s["to_act"] == SB and s["turn_at"] == s["reveal_until"] > poker._now()
    assert poker.view(g, SB)["turn"]["secs"] == 0
    poker.ahead(g, BB, "check", 0, poker._token(s))  # « Parole » d'avance, cochée pendant que le flop se retourne
    play(g, SB, "check")
    assert s["to_act"] == D and s["acts"][BB]["k"] == "check"  # sa Parole est partie aussitôt
    assert s["turn_at"] == s["reveal_until"] > poker._now()  # le temps du suivant attend quand même le flop


def test_next_hand_waits_for_the_cards_to_turn(clock):
    """Après un abattage, « Donne suivante » attend les cartes, la lecture du résultat et le plancher de 9 s : elle ne
    coupe rien (demande de l'admin : « laisser le temps de défiler les cartes »)."""
    g = showdown(clock, ["KS", "KD"], ["7S", "7H"], ["KC", "7D", "2S", "2H", "9C"])
    s = g["poker"]
    tempo, end = s["results"]["tempo"], s["hand_end_at"]
    assert tempo["pause"] / 1000 >= poker.TEMPO["floor_showdown"]
    with pytest.raises(poker.PokerError, match="Encore un instant : les cartes se retournent."):
        poker.next_hand(g)
    clock(end + poker.TEMPO["lag"] + tempo["ms"] / 1000 + 0.01 - poker._now())  # cartes retournées, verdict pas lu
    with pytest.raises(poker.PokerError, match="Encore un instant"):
        poker.next_hand(g)
    clock(end + tempo["pause"] / 1000 - 0.05 - poker._now())
    with pytest.raises(poker.PokerError, match="Encore un instant"):
        poker.next_hand(g)
    clock(0.06)
    poker.next_hand(g)
    assert s["street"] == "preflop"


def test_next_hand_after_everyone_folds_only_waits_for_the_cards(clock):
    """Tout le monde couché : rien à lire, « Donne suivante » ne coupe que le plancher de 7 s."""
    g = table(3)
    s = g["poker"]
    for _ in range(10):
        if s["street"] == "between":
            break
        play(g, s["to_act"], "fold")
    assert s["results"]["uncontested"]
    tempo, end = s["results"]["tempo"], s["hand_end_at"]
    clock(end + poker.TEMPO["lag"] + tempo["ms"] / 1000 + 0.01 - poker._now())
    assert poker._now() < s["next_at"]
    poker.next_hand(g)
    assert s["street"] == "preflop"


def test_the_next_hand_button_is_never_shown_when_the_server_would_refuse_it(clock):
    """Après un abattage, « Donne suivante » n'est jamais proposée (le serveur la refuserait jusqu'à la donne
    automatique : c'était un bouton qui ment) ; tout le monde couché, elle l'est dès qu'elle serait acceptée."""
    g = showdown(clock, ["KS", "KD"], ["7S", "7H"], ["KC", "7D", "2S", "2H", "9C"])
    s = g["poker"]
    while s["street"] == "between":
        t = poker.view(g, gid(0))
        ok = True
        try:
            poker.next_hand(g)
        except poker.PokerError:
            ok = False
        assert not t["next_ok"] and (not ok or s["hand_no"] == 2)
        clock(0.5)
    g = table(3)
    s = g["poker"]
    while s["street"] != "between":
        play(g, s["to_act"], "fold")
    assert not poker.view(g, gid(0))["next_ok"]
    with pytest.raises(poker.PokerError, match="Encore un instant"):
        poker.next_hand(g)
    tempo = s["results"]["tempo"]
    clock(s["hand_end_at"] + poker.TEMPO["lag"] + tempo["ms"] / 1000 + 0.01 - poker._now())
    assert poker.view(g, gid(0))["next_ok"]
    poker.next_hand(g)
    assert s["street"] == "preflop" and not poker.view(g, gid(0))["next_ok"]


def test_the_game_ends_after_the_river_is_turned_never_in_the_same_call(clock):
    g = make(2, size=2, start=False, random_seats=False, format="tournoi", rebuy_max=0)
    dealer_first(g)
    games.start(g)
    s = g["poker"]
    deal(g, {gid(1): ["AS", "AD"], gid(0): ["2C", "3D"]}, ["AH", "AC", "KS", "KH", "7H"])
    shove_hu(g, clock)
    for _ in range(3):
        clock(3)
        poker.tick(g)
    assert s["street"] == "between" and g["phase"] == "play" and s["finish_at"]
    with pytest.raises(poker.PokerError, match="La partie se termine"):
        poker.next_hand(g)
    clock(s["finish_at"] - poker._now() - 0.1)
    poker.tick(g)
    assert g["phase"] == "play" and s["hand_no"] == 1
    clock(0.2)
    poker.tick(g)
    assert g["phase"] == "end" and g["winner"] == "P1"


# ───────── bots sur chaque préréglage (§ 10) ─────────
def _bot(g, p, rng, style):
    s = g["poker"]
    m = me(g, p)
    tc = poker.to_call(s, p)
    r = rng.random()
    if style == "shove" and m["can_raise"]:
        return play(g, p, "bet", m["max_to"])
    if style == "careful" and tc > 3 * s["bb"] and r < .6:
        return play(g, p, "fold")
    if m["can_raise"] and r < (.45 if style == "wild" else .2):
        lo, hi, u = m["min_to"], m["max_to"], s["unit"]
        return play(g, p, "bet", min(hi, lo + u * rng.randrange(0, 1 + (hi - lo) // u)))
    if tc and r > .9:
        return play(g, p, "fold")
    play(g, p, "call" if tc else "check")


@pytest.mark.parametrize("name", sorted(poker.PRESETS))
def test_bots_play_every_preset(clock, name):
    SETS = [{"think": 20}, {"bank": 30}, {"open_showdown": False}, {"confirm_allin": False}, {"help": "name"},
            {"entry": "wait"}, {"size": 6}, {"blinds": "10/20"}]
    for seed in range(4):
        rng = random.Random(seed)
        n = rng.randint(poker.min_players(poker.PRESETS[name]["format"]), min(6, poker.CAP.get(poker.PRESETS[name]["format"], 9)))
        g = make(n, seed=seed, start=False)
        poker.configure(g, {"preset": name})
        games.start(g)
        s = g["poker"]
        styles = {gid(i): rng.choice(["careful", "wild", "shove", "calm"]) for i in range(n)}
        last_end, hands = None, 0
        for _ in range(3000):
            if g["phase"] != "play" or hands >= 25:
                break
            p = s["to_act"]
            before = s["hand_no"]
            if s["street"] == "discard":
                x = next(x for x in poker._live(s) if x not in s["discarded"])
                poker.discard(g, x, rng.choice(s["hole"][x]), poker._token(s))
            elif p and rng.random() < .9:
                _bot(g, p, rng, styles[p])
            elif rng.random() < .1:
                try:  # l'animateur change un réglage en pleine main
                    poker.configure(g, rng.choice(SETS))
                except poker.PokerError:
                    pass
            elif s["street"] == "between" and rng.random() < .3:
                try:  # « Main suivante » de l'animateur, tôt ou tard
                    poker.next_hand(g)
                except poker.PokerError:
                    clock(0.5)
            else:
                clock(rng.choice([0.5, 2, 3, 9]))
                poker.tick(g)
            invariants(g)
            if s["street"] == "between" and s["hand_end_at"] != last_end:
                last_end, hands = s["hand_end_at"], hands + 1
                res = s["results"]
                ready = last_end + (poker.TEMPO["lag"] + res["tempo"]["ms"] / 1000 if res["uncontested"]
                                    else res["tempo"]["pause"] / 1000)
                assert s["next_at"] >= last_end + poker.TEMPO["lag"] + res["tempo"]["ms"] / 1000 - 1e-6
                if not s["finish_at"]:  # fin de partie : le classement suit la lecture, sans plancher
                    assert s["next_at"] - last_end >= (9.0 if not res["uncontested"] else 7.0) - 1e-6
                assert s["next_at"] - last_end <= poker.TEMPO["pause_max"] + 1e-6
                for x in s["dealt"]:  # partie libre : les bots rechargent
                    if poker.view(g, x)["me"]["can_rebuy"] and s["people"][x]["stack"] == 0:
                        poker.rebuy(g, x)
            if s["hand_no"] != before and last_end is not None:
                assert poker._now() >= ready - 1e-6, (name, seed, "main donnée avant la fin de l'abattage")
            if s["structure"] == "fl":
                assert s["fl_count"] <= poker.FL_CAP
            for x in poker._live(s):
                made = s["made"].get(x)
                if made and made["five"]:
                    assert len(set(made["five"]) & set(s["hole"][x])) <= 2
            if rng.random() < .2:
                private_ok(g, rng.choice(s["dealt"] or [gid(0)]))
        if s["format"] != "libre" and g["phase"] == "end":
            busts = {poker._gid_at(s, e["seat"]): e["place"] for e in s["log"] if e["k"] == "bust"}
            rank = {r["gid"]: r["place"] for r in s["ranking"]}
            assert all(rank[x] == p for x, p in busts.items() if x in rank)
        assert hands >= 5 or g["phase"] == "end", (name, seed, hands)


# ───────── vrai chemin du serveur : pkset ─────────
@pytest.fixture
def client(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    monkeypatch.setattr(main, "_game_creations", {})
    monkeypatch.setattr(main.store.session, "games", {})
    with TestClient(main.app) as c:
        yield c, main


def test_pkset_takes_a_preset_in_the_lobby_and_a_setting_in_a_hand(client):
    c, main = client
    code = c.post("/api/games", json={"type": "poker", "guest_id": gid(0), "name": "P0"}).json()["code"]
    for i in range(1, 3):
        c.post(f"/api/games/{code}", json={"guest_id": gid(i), "action": "join", "name": f"P{i}"})
    for i in range(3):
        c.post(f"/api/games/{code}", json={"guest_id": gid(i), "action": "pksit", "amount": i})
    post = lambda body: c.post(f"/api/games/{code}", json={"guest_id": gid(0), **body})
    assert post({"action": "pkset", "settings": {"preset": "omaha"}}).status_code == 200
    s = main.store.session.games[code]["poker"]
    assert (s["variant"], s["structure"], s["help"]) == ("plo", "pl", "all")
    post({"action": "start"})
    r = post({"action": "pkset", "settings": {"think": 30}})
    assert r.status_code == 200 and s["next_settings"] == {"think": 30} and s["think"] == 0
    r = post({"action": "pkset", "settings": {"preset": "classique"}})
    assert r.status_code >= 400 and "salle d'attente" in r.text


# ───────── relecture des bots (série v3, tour 1) : places, liste d'attente, dernier tour, journal ─────────
def _allin(g, clock, losers, winner, board="9H 6C 4D 3S 2H"):
    """Main en cours : `losers` (place → tapis au départ) vont à tapis contre `winner` (A A) ; les autres se couchent."""
    s = g["poker"]
    cards = iter(["KS", "KD", "QS", "QD", "JS", "JD", "10S", "10D"])
    hands = {gid(p): [next(cards), next(cards)] for p in losers}
    hands[gid(winner)] = ["AS", "AD"]
    for x in s["dealt"]:
        hands.setdefault(x, None)
    low = iter([["7C", "2D"], ["8C", "3D"], ["7H", "2C"], ["8H", "3C"]])
    hands = {x: c or next(low) for x, c in hands.items()}
    deal(g, hands, board.split())
    for p, v in losers.items():
        st = s["people"][gid(p)]
        trim(g, gid(p), v - s["hand_commit"].get(gid(p), 0))
        st["start"] = v
    st = s["people"][gid(winner)]
    trim(g, gid(winner), 5000 - s["hand_commit"].get(gid(winner), 0))
    st["start"] = 5000
    while s["street"] not in ("between", "idle"):
        p = s["to_act"]
        if not p:
            clock(3)
            poker.tick(g)
            continue
        seat = poker._seat_of(s, p)
        if seat in losers:
            to = s["people"][p]["stack"] + poker._sc(s, p)
            play(g, p, "call", 0) if to <= s["current_bet"] else play(g, p, "bet", to)
        elif seat == winner:
            play(g, p, "call" if poker.to_call(s, p) else "check")
        else:
            play(g, p, "fold" if poker.to_call(s, p) else "check")


def _until(g, clock, cond, n=400):
    s = g["poker"]
    for _ in range(n):
        if cond() or g["phase"] != "play":
            return
        p = s["to_act"]
        if p:
            play(g, p, "fold" if poker.to_call(s, p) else "check")
        else:
            clock(3)
            poker.tick(g)
    raise AssertionError("jamais arrivé")


def _journal_is_the_ranking(g, seats=None):
    """Places du journal = classement final, et chacun une seule fois (`seats` : place → joueur, si on s'est levé)."""
    s = g["poker"]
    seats = seats or {i: x["gid"] for i, x in enumerate(s["seats"]) if x["gid"]}
    if g["phase"] != "end":
        poker.finish(g)
    rank = {r["gid"]: r["place"] for r in s["ranking"]}
    gids = [r["gid"] for r in s["ranking"]]
    assert len(gids) == len(set(gids)), gids
    for e in s["log"]:
        if e["k"] == "bust":
            x = seats[e["seat"]]
            assert rank[x] == e["place"], (x, rank, e)


@pytest.mark.parametrize("a,b,places", [(800, 300, (4, 5)), (300, 800, (5, 4)), (300, 300, (4, 4))])
def test_same_hand_a_final_bust_waits_for_a_reentry_that_could_finish_below_it(clock, a, b, places):
    """A (re-entrée déjà prise) et B (offre ouverte) sautent dans la même main. Si B finissait à la hauteur de A ou
    derrière lui, la place de A dépend de la réponse de B : rien n'est annoncé avant ; puis tous les deux ensemble."""
    g = table(5, format="tournoi")
    s = g["poker"]
    s["people"][gid(3)]["rebuys"] = 1  # A : plus de re-entrée
    _allin(g, clock, {3: a, 4: b}, winner=0)
    assert s["people"][gid(4)]["reentry"] is not None
    early = {e["seat"]: e["place"] for e in s["log"] if e["k"] == "bust"}
    assert early == ({3: 5} if a < b else {}), early  # B devant A quoi qu'il arrive : A annoncé tout de suite
    _until(g, clock, lambda: sum(1 for e in s["log"] if e["k"] == "bust") >= 2)
    assert {e["seat"]: e["place"] for e in s["log"] if e["k"] == "bust"} == {3: places[0], 4: places[1]}
    _journal_is_the_ranking(g)


def test_a_bust_in_the_next_hand_waits_for_an_earlier_reentry_offer(clock):
    """B saute à la main 1 (offre ouverte) ; A saute pour de bon à la main 2. B finira derrière A s'il ne revient pas,
    devant s'il revient : la place de A attend la réponse de B."""
    g = table(5, format="tournoi")
    s = g["poker"]
    _allin(g, clock, {4: 300}, winner=0)
    _until(g, clock, lambda: s["hand_no"] == 2 and s["street"] == "preflop")
    s["people"][gid(3)]["rebuys"] = 1
    _allin(g, clock, {3: 800}, winner=1)
    assert not [e for e in s["log"] if e["k"] == "bust"]  # A attend : B peut encore revenir
    assert poker.view(g, gid(3))["me"]["status"] == "busted" and not poker.view(g, gid(3))["me"]["can_rebuy"]
    _until(g, clock, lambda: sum(1 for e in s["log"] if e["k"] == "bust") >= 2)
    assert {e["seat"]: e["place"] for e in s["log"] if e["k"] == "bust"} == {3: 4, 4: 5}
    _journal_is_the_ranking(g)


def test_a_bust_waiting_for_a_reentry_gets_its_place_when_the_other_comes_back(clock):
    g = table(5, format="tournoi")
    s = g["poker"]
    _allin(g, clock, {4: 300}, winner=0)
    _until(g, clock, lambda: s["hand_no"] == 2 and s["street"] == "preflop")
    s["people"][gid(3)]["rebuys"] = 1
    _allin(g, clock, {3: 800}, winner=1)
    poker.rebuy(g, gid(4))  # B revient : A sort 5e, tout de suite
    assert {e["seat"]: e["place"] for e in s["log"] if e["k"] == "bust"} == {3: 5}
    _journal_is_the_ranking(g)


def test_after_an_announced_bust_no_newcomer_can_register_so_the_place_stays_true(clock):
    """Une place annoncée (« Léa sort 3e ») ne change plus : après la 1re élimination, l'inscription tardive se ferme
    aux nouveaux (la re-entrée reste). Avant, un nouveau s'inscrit."""
    g = make(3, size=5, start=False, format="tournoi", random_seats=False, rebuy_max=0)
    dealer_first(g)
    games.start(g)
    s = g["poker"]
    games.join(g, gid(7), "Tôt")
    assert poker.view(g, gid(7))["me"]["can_sit"]
    _allin(g, clock, {2: 200}, winner=0)
    assert {e["seat"]: e["place"] for e in s["log"] if e["k"] == "bust"} == {2: 3}
    v = poker.view(g, gid(7))["me"]
    assert not v["can_sit"] and not v["can_wait"]
    with pytest.raises(poker.PokerError, match="inscriptions sont fermées"):
        poker.sit(g, gid(7), 4)
    _journal_is_the_ranking(g)


def test_an_eliminated_player_cannot_move_seats_and_shows_once_in_the_ranking(clock):
    g = make(3, size=5, start=False, format="tournoi", random_seats=False, rebuy_max=0)
    dealer_first(g)
    games.start(g)
    s = g["poker"]
    _allin(g, clock, {2: 60}, winner=0)
    assert s["people"][gid(2)]["status"] == "busted"
    with pytest.raises(poker.PokerError, match="plus de jetons"):
        poker.move(g, gid(2), 4)
    assert poker._seat_of(s, gid(2)) == 2
    seats = {i: x["gid"] for i, x in enumerate(s["seats"]) if x["gid"]}
    poker.stand(g, gid(2))
    _journal_is_the_ranking(g, seats)
    assert len(s["ranking"]) == 3


def test_a_player_waiting_to_reenter_who_moves_stays_broke_and_still_busts(clock):
    g = make(4, size=5, start=False, format="tournoi", random_seats=False)
    dealer_first(g)
    games.start(g)
    s = g["poker"]
    _allin(g, clock, {3: 300}, winner=0)
    assert s["people"][gid(3)]["status"] == "broke"
    _until(g, clock, lambda: s["street"] == "between")
    poker.move(g, gid(3), 4)
    assert s["people"][gid(3)]["status"] == "broke"
    _until(g, clock, lambda: any(e["k"] == "bust" for e in s["log"]))
    assert {e["seat"]: e["place"] for e in s["log"] if e["k"] == "bust"} == {4: 4}
    _journal_is_the_ranking(g)


def test_finishing_with_a_reentry_still_open_ranks_everyone_once(clock):
    g = table(4, format="tournoi")
    s = g["poker"]
    s["people"][gid(2)]["rebuys"] = 1
    _allin(g, clock, {2: 800, 3: 300}, winner=0)
    poker.finish(g)
    assert {e["seat"]: e["place"] for e in s["log"] if e["k"] == "bust"} == {2: 3, 3: 4}
    _journal_is_the_ranking(g)


def test_the_waitlist_never_offers_a_seat_to_someone_who_cannot_sit(clock):
    """Partie libre sans recharge : l'éliminé ne peut ni se mettre en liste d'attente, ni recevoir d'offre, ni voir
    « S'asseoir » ; la place offerte est marquée dans la vue des autres."""
    g = make(4, size=2, start=False, random_seats=False, rebuy_max=0)
    dealer_first(g)
    games.start(g)
    s = g["poker"]
    _allin(g, clock, {1: 300}, winner=0)
    assert s["people"][gid(1)]["status"] == "busted"
    poker.stand(g, gid(1))
    v = poker.view(g, gid(1))["me"]
    assert not v["can_sit"] and not v["can_wait"]
    with pytest.raises(poker.PokerError, match="plus de jetons"):
        poker.waitlist(g, gid(1), "on")
    s["waitlist"], s["offer"], s["offered"] = [gid(1), gid(2), gid(3)], None, []
    poker._offer_next(g, s)
    assert s["offer"]["gid"] == gid(2)
    seat = s["offer"]["seat"]
    assert poker.view(g, gid(3))["seats"][seat]["offered"] and not poker.view(g, gid(2))["seats"][seat]["offered"]


def test_tournament_busted_player_is_told_he_has_no_chips_not_that_registration_is_closed(clock):
    g = make(3, size=5, start=False, format="tournoi", random_seats=False, rebuy_max=0)
    dealer_first(g)
    games.start(g)
    s = g["poker"]
    _until(g, clock, lambda: s["street"] == "between")
    poker.stand(g, gid(2))  # abandon pendant l'inscription tardive
    assert not poker.view(g, gid(2))["me"]["can_sit"]
    with pytest.raises(poker.PokerError, match="plus de jetons"):
        poker.sit(g, gid(2), 4)


def test_last_round_with_a_single_player_left_ends_the_game(clock):
    g = table(3, rebuy_max=0)
    s = g["poker"]
    poker.last_round(g)
    _allin(g, clock, {1: 300, 2: 300}, winner=0)
    _until(g, clock, lambda: g["phase"] == "end", n=100)
    assert g["phase"] == "end" and s["ranking"]


def test_last_round_announced_while_the_table_waits_ends_the_game(clock):
    g = table(2, rebuy_max=0)
    s = g["poker"]
    _until(g, clock, lambda: s["street"] == "between")
    poker.stand(g, gid(1))
    clock(30)
    poker.tick(g)
    assert s["street"] == "idle" and g["phase"] == "play"
    poker.last_round(g)
    clock(1)
    poker.tick(g)
    assert g["phase"] == "end"


def test_a_trimmed_log_never_keeps_the_end_of_a_hand_without_its_start(clock):
    g = make(2, open_showdown=True)
    s = g["poker"]
    _until(g, clock, lambda: s["street"] == "between")
    poker.stand(g, gid(1))
    clock(20)
    poker.tick(g)
    for i in range(2 * poker.LOG_SIZE):
        poker.configure(g, {"confirm_allin": i % 2 == 0})
        kinds = [e["k"] for e in s["log"]]
        first = kinds.index("hand") if "hand" in kinds else len(kinds)
        assert not set(kinds[:first]) & poker.HAND_LOG, kinds[:first]
    ns = [e["n"] for e in s["log"]]
    assert ns == sorted(ns)


def test_a_late_show_is_left_on_the_table_long_enough_to_be_seen(clock):
    g = table(3)
    s = g["poker"]
    _until(g, clock, lambda: s["street"] == "between")
    loser = next(x for x in s["dealt"] if x not in s["shown"] and s["hole"].get(x))
    clock(s["next_at"] - poker._now() - 0.1)
    poker.show(g, loser)
    clock(0.2)
    poker.tick(g)
    assert s["street"] == "between" and loser in s["shown"]  # pas encore la donne suivante
    clock(poker.TEMPO["lag"] + poker.TEMPO["read"])
    poker.tick(g)
    assert s["hand_no"] == 2


def test_players_who_reload_right_away_keep_playing_and_a_newcomer_waits_for_the_button(clock):
    """Partie libre : les deux perdants rechargent avant la donne suivante, ils continuent (rien manqué). Le nouveau
    assis juste avant la GB est dans l'arc du bouton : il attend, il n'est jamais servi au D (SPEC § 3.3.3)."""
    g = make(3, size=4, start=False, random_seats=False)
    poker.RNG.choice = lambda seq: seq[1]  # D 1, PB 2, GB 0
    games.start(g)
    s = g["poker"]
    assert (s["button"], s["sb_seat"], s["bb_seat"]) == (1, 2, 0)
    _allin(g, clock, {1: 300, 2: 300}, winner=0)
    for x in (gid(1), gid(2)):
        poker.rebuy(g, x)
        assert s["people"][x]["status"] == "in"
    games.join(g, gid(5), "Nouveau")
    poker.sit(g, gid(5), 3, "wait")
    _until(g, clock, lambda: s["hand_no"] == 2)
    assert (s["button"], s["sb_seat"], s["bb_seat"]) == (2, 0, 1)
    assert gid(5) not in s["dealt"] and s["people"][gid(5)]["wait"] == "button"


@pytest.mark.parametrize("how", ["move", "stand"])
def test_after_heads_up_the_button_who_sits_again_is_never_dealt_the_button(clock, how):
    """Tête-à-tête (D = PB = A), un 3e arrive ; A change de place ou se lève et se rassoit « J'attends ma GB » : à
    la donne suivante il n'est pas au bouton (SPEC § 3.3.2 étape 3, § 3.3.4)."""
    g = make(3, size=6, start=False, random_seats=False)
    poker.stand(g, gid(1))
    poker.stand(g, gid(2))
    poker.sit(g, gid(1), 3, "post")
    dealer_first(g)
    games.start(g)
    s = g["poker"]
    assert (s["button"], s["sb_seat"], s["bb_seat"]) == (0, 0, 3)
    poker.sit(g, gid(2), 4, "post")
    _until(g, clock, lambda: s["street"] == "between")
    if how == "move":
        poker.move(g, gid(0), 5)
    else:
        poker.stand(g, gid(0))
        poker.sit(g, gid(0), 5, "wait")
    _until(g, clock, lambda: s["hand_no"] == 2)
    assert s["button"] != 5 and (s["sb_seat"], s["bb_seat"]) == (3, 4)


def test_quads_with_trips_beside_is_a_four_of_a_kind_never_two_trips():
    """SPEC-v3 § 5.4 à préciser : « deux brelans » seulement quand la main est un full ; Q Q Q Q 2 2 2 = un carré."""
    g = make(2)
    s = g["poker"]
    x = s["dealt"][0]
    s["hole"][x], s["board"] = ["QS", "QH"], ["QD", "QC", "2S", "2H", "2D"]
    poker._compute_made(s)
    assert poker._key(s, x)[0][1] == H.QUADS and not poker._trips2(s, x)
    s["hole"][x], s["board"] = ["7S", "7H"], ["7D", "KC", "KH", "KS", "2D"]
    poker._compute_made(s)
    assert poker._trips2(s, x)


def test_a_hand_longer_than_the_log_keeps_the_cards_of_its_winner(clock):
    """Une main de plus de LOG_SIZE entrées (réglages changés pendant la main) : le journal garde la fin de la main,
    les cinq cartes du gagnant restent adossées à ses entrées montrées (aucune carte cachée à la main suivante)."""
    g = table(3)
    s = g["poker"]
    to_street(g, clock, "river")
    for i in range(poker.LOG_SIZE + 5):
        poker.configure(g, {"confirm_allin": i % 2 == 0})
    assert "hand" not in [e["k"] for e in s["log"]]
    to_end(g, clock, river_bet=False)
    assert any(w.get("five") for e in s["log"] if e["k"] == "award" for w in e["winners"])
    _until(g, clock, lambda: s["hand_no"] == 2)
    for x in [gid(0), gid(1), gid(2), ""]:
        private_ok(g, x)


@pytest.mark.parametrize("stacks", [(1500, 1500), (1500, 900), (900, 1500)])
def test_two_players_who_quit_one_after_the_other_never_share_a_place(clock, stacks):
    """Abandon : classé au moment du départ, le dernier parti devant, quel que soit son tapis (SPEC § 3.6)."""
    g = make(5, size=5, start=False, format="tournoi", random_seats=False, rebuy_max=0)
    dealer_first(g)
    games.start(g)
    s = g["poker"]
    _until(g, clock, lambda: s["street"] == "between")
    seats = {i: x["gid"] for i, x in enumerate(s["seats"]) if x["gid"]}
    for x, v in zip((gid(3), gid(4)), stacks):
        trim(g, x, v)
        s["people"][x]["start"] = v
    poker.stand(g, gid(3))
    poker.stand(g, gid(4))
    assert {e["seat"]: e["place"] for e in s["log"] if e["k"] == "bust"} == {3: 5, 4: 4}
    _journal_is_the_ranking(g, seats)


def test_a_quit_between_hands_then_one_in_the_next_hand_keep_their_order(clock):
    g = make(5, size=5, start=False, format="tournoi", random_seats=False, rebuy_max=0)
    dealer_first(g)
    games.start(g)
    s = g["poker"]
    _until(g, clock, lambda: s["street"] == "between")
    seats = {i: x["gid"] for i, x in enumerate(s["seats"]) if x["gid"]}
    poker.stand(g, gid(3))  # entre la main 1 et la main 2
    _until(g, clock, lambda: s["hand_no"] == 2 and s["street"] == "preflop")
    x = next(y for y in (gid(4), gid(2), gid(1)) if y in s["dealt"] and y != s["to_act"])
    poker.stand(g, x)  # pendant la main 2
    busts = {e["seat"]: e["place"] for e in s["log"] if e["k"] == "bust"}
    assert busts == {3: 5, seats_of(seats, x): 4}, busts
    _journal_is_the_ranking(g, seats)


def seats_of(seats, x):
    return next(i for i, y in seats.items() if y == x)


@pytest.mark.parametrize("to", [4, 5])
def test_a_broke_player_who_moves_then_reloads_is_never_dealt_for_free(clock, to):
    """Partie libre : à sec, il change de place puis recharge : il attend sa GB comme un arrivant (jamais servi
    gratis entre le bouton et la GB, garde de pkmove)."""
    g = make(4, size=6, start=False, random_seats=False)
    poker.RNG.choice = lambda seq: seq[0]
    games.start(g)
    s = g["poker"]
    _allin(g, clock, {1: 300}, winner=0)
    x = gid(1)
    assert s["people"][x]["status"] == "broke"
    poker.move(g, x, to)
    poker.rebuy(g, x)
    _until(g, clock, lambda: s["hand_no"] == 2)
    assert x not in s["dealt"] or s["bb_seat"] == poker._seat_of(s, x) or s["blinds_of"].get(x), \
        (s["button"], s["sb_seat"], s["bb_seat"], s["blinds_of"])


@pytest.mark.parametrize("how", ["move0", "stand0", "stand2"])
def test_a_table_that_restarts_with_one_player_keeps_those_who_wait_for_their_bb_waiting(clock, how):
    """Reprise avec des arrivants (SPEC-v3 § 4.8) : A (GB du tête-à-tête, place 4) change de place « J'attends ma
    GB », C revient (GB manquée, il attend aussi), B seul continue. Celui qui attend n'est jamais servi au D ni à la
    PB tant que deux autres jouent ; s'il faut quelqu'un pour jouer à deux, c'est le 1er qui attend après la GB, en
    D = PB (il paie la PB, jamais de donne gratuite au bouton). Personne ne paie la GB deux fois de suite."""
    g = make(3, size=5, start=False, entry="wait")
    s = g["poker"]
    A, B, C = gid(0), gid(1), gid(2)
    poker.move(g, A, 4)
    poker.move(g, C, 3)
    dealer_first(g)
    games.start(g)
    assert (s["button"], s["sb_seat"], s["bb_seat"]) == (1, 3, 4)
    games.set_away(g, C, C, True)
    games.settle_away(g)
    _until(g, clock, lambda: s["hand_no"] == 3 and s["street"] == "between")
    assert (s["button"], s["sb_seat"], s["bb_seat"]) == (1, 1, 4) and s["prev_payers"] == [A]
    games.set_away(g, C, C, False)
    poker.cancel_lead_away(g, C)
    seat = int(how[-1])
    if how.startswith("move"):
        poker.move(g, A, seat)
    else:
        poker.stand(g, A)
        poker.sit(g, A, seat, "wait")
    payers, seen = [], []
    for no in (4, 5, 6):
        _until(g, clock, lambda: s["hand_no"] == no)
        seen.append((s["button"], s["sb_seat"], s["bb_seat"], sorted(poker._seat_of(s, x) for x in s["dealt"])))
        payers.append(s["prev_payers"][0])
        invariants(g)
    if seat == 0:  # A attend ; C (1er qui attend après la GB) joue à deux en D = PB, puis sa GB, puis celle de A
        assert seen == [(3, 3, 1, [1, 3]), (1, 1, 3, [1, 3]), (1, 3, 0, [0, 1, 3])], seen
        assert s["people"][A]["missed_bb"] is False
    else:  # A, 1er qui attend après la GB, joue à deux en D = PB (il paie la PB), puis sa GB ; C entre à sa GB
        assert seen == [(2, 2, 1, [1, 2]), (1, 1, 2, [1, 2]), (1, 2, 3, [1, 2, 3])], seen
    assert all(a != b for a, b in zip([A] + payers, payers)), payers


def test_next_hand_of_the_host_waits_for_cards_shown_at_the_last_moment(clock):
    """« Montrer » juste avant « Donne suivante » : l'animateur attend que les autres téléphones (lus chaque seconde)
    aient vu les cartes ; la donne suivante les efface."""
    g = table(3)
    s = g["poker"]
    _until(g, clock, lambda: s["street"] == "between")
    loser = next(x for x in s["dealt"] if x not in s["shown"] and s["hole"].get(x))
    clock(20)
    poker.show(g, loser)
    with pytest.raises(poker.PokerError, match="Encore un instant"):
        poker.next_hand(g)
    assert loser in s["shown"]
    clock(poker.TEMPO["lag"] + poker.TEMPO["read"])
    poker.next_hand(g)
    assert s["hand_no"] == 2 and s["show_until"] is None


def test_check_ahead_is_never_offered_once_i_have_spoken_with_nothing_to_call(clock):
    """« Parole » d'avance ne vaut que pour la rue : j'ai suivi, rien à suivre, la parole ne me revient que sur une
    relance (où la parole est impossible). La case n'est donc pas proposée, et le serveur la refuse ; la GB, qui n'a
    pas encore parlé, la garde (son option)."""
    g = table(3)
    s = g["poker"]
    D, SB, BB = gid(0), gid(1), gid(2)
    play(g, D, "call")
    assert s["to_act"] == SB and poker.to_call(s, D) == 0
    assert [o["kind"] for o in me(g, D)["ahead_options"]] == ["checkfold", "callany"]
    with pytest.raises(poker.PokerError, match="Choix indisponible"):
        poker.ahead(g, D, "check", 0, poker._token(s))
    poker.ahead(g, D, "checkfold", 0, poker._token(s))
    assert [o["kind"] for o in me(g, BB)["ahead_options"]] == ["checkfold", "check", "callany"]
    poker.ahead(g, BB, "check", 0, poker._token(s))
    play(g, SB, "call")
    assert any(e["k"] == "check" and e["seat"] == 2 for e in s["log"])  # sa Parole est partie


@pytest.mark.parametrize("when", ["during", "between"])
def test_a_tournament_quit_in_the_last_hand_counts_like_a_quit_between_hands(clock, when):
    """Tournoi à 2 : l'un abandonne en pleine main (la dernière) ou entre deux mains. Ses jetons sortent du jeu dans
    les deux cas (`removed`) : au classement il est à −donné, jamais à son tapis ; la somme des nets vaut −removed."""
    g = table(2, format="tournoi", rebuy_max=0)
    s = g["poker"]
    if when == "between":
        _until(g, clock, lambda: s["street"] == "between")
    quitter = s["dealt"][0]
    assert s["people"][quitter]["stack"] > 0
    poker.stand(g, quitter)
    _until(g, clock, lambda: g["phase"] == "end")
    net = {r["gid"]: r["net"] for r in s["ranking"]}
    assert net[quitter] == -s["people"][quitter]["given"] and s["people"][quitter]["stack"] == 0
    assert sum(net.values()) == -s["removed"] and s["removed"] > 0
    assert [r["gid"] for r in s["ranking"] if r["place"] == 1] != [quitter]
    invariants(g)


def _seen_chips(g):
    """Tapis + pot tels que la vue les montre (pot seulement en pleine main), comme le banc réseau."""
    v = poker.view(g, gid(0))
    return sum(x["stack"] for x in v["seats"] if not x.get("empty")) + \
        (v["pot_total"] if v["street"] not in ("between", "idle") else 0)


@pytest.mark.parametrize("case", ["walk", "showdown"])
def test_what_a_quitter_wins_stays_on_his_stack_until_the_next_deal(clock, case):
    """Banc réseau (Éclair, 01.01) : Tom, GB, se lève (abandon) sans que ce soit à lui ; tout le monde se couche. Son
    pot (20) partait aussitôt dans `removed` mais sa mise non suivie revenait sur son tapis (190, resté à l'écran
    jusqu'à la donne) : la vue passait de 3 000 à 2 980 pendant la pause. Même chose à tapis couvert à l'abattage.
    Ce qu'il gagne va sur son tapis (vu gagner), puis tout sort du jeu à la donne suivante, comme le reste."""
    g = table(4, preset="eclair")
    s = g["poker"]
    utg, d, sb, bb = [poker._gid_at(s, i) for i in (3, 0, 1, 2)]
    quitter = bb if case == "walk" else utg
    if case == "walk":
        trim(g, bb, 180)  # 200 au départ de la main, comme Tom
    else:
        trim(g, bb, 280)
        deal(g, {utg: ["AS", "AH"], d: ["2C", "7D"], sb: ["3C", "8D"], bb: ["KS", "KH"]},
             ["AD", "9C", "5H", "4S", "JD"])
    before = _seen_chips(g)
    if case == "walk":
        poker.stand(g, bb)
        for p in (utg, d, sb):
            play(g, p, "fold")
    else:
        play(g, utg, "raise", 300)
        play(g, d, "fold")
        play(g, sb, "fold")
        play(g, bb, "call")  # GB à tapis ; UTG garde 200 et ne reparlera plus
        poker.stand(g, utg)
        _until(g, clock, lambda: s["street"] == "between")
    assert s["street"] == "between" and s["people"][quitter]["quit"]
    won = sum(w["amount"] for p in s["results"]["pots"] for w in p["winners"] if w["seat"] == poker._seat_of(s, quitter))
    assert won > 0
    assert _seen_chips(g) == before
    seat = next(x for x in poker.view(g, gid(0))["seats"] if x["seat"] == poker._seat_of(s, quitter))
    assert seat["stack"] == (210 if case == "walk" else 810) and seat["leaving"]
    invariants(g)
    left = s["people"][quitter]["stack"]
    removed = s["removed"]
    _until(g, clock, lambda: s["street"] not in ("between", "idle"))
    assert s["removed"] == removed + left and s["people"][quitter]["stack"] == 0
    assert poker._seat_of(s, quitter) is None
    invariants(g)


def test_what_happens_between_two_hands_is_never_cut_from_the_log_by_the_next_deal(clock):
    """Main plus longue que le journal : la donne suivante coupe le début du journal à son entrée `hand`. Ce qui s'est
    passé entre les deux mains (recharge, annonce, arrivée…) reste : un téléphone qui a lu jusqu'au dernier « award »
    ne perd aucune entrée (bots, graine 657 : « trou dans le journal »)."""
    g = table(3)
    s = g["poker"]
    to_street(g, clock, "river")
    for i in range(poker.LOG_SIZE + 5):
        poker.configure(g, {"confirm_allin": i % 2 == 0})
    to_end(g, clock, river_bet=False)
    assert "hand" not in [e["k"] for e in s["log"]]
    award = max(e["n"] for e in s["log"] if e["k"] == "award")
    poker.configure(g, {"confirm_allin": not s["confirm_allin"]})
    between = [e["n"] for e in s["log"] if e["n"] > award]
    assert between
    _until(g, clock, lambda: s["hand_no"] == 2)
    ns = [e["n"] for e in s["log"]]
    assert set(between) <= set(ns) and ns == list(range(ns[0], ns[-1] + 1)), (between, ns[:5])
    kinds = [e["k"] for e in s["log"]]
    assert not set(kinds[:kinds.index("hand")]) & poker.HAND_LOG


@pytest.mark.parametrize("fmt,minimum,maximum", [
    ("libre", 2, 9), ("tournoi", 2, 9), ("eclair", 2, 6), ("sprint", 3, 3),
])
def test_seat_range_and_launch_agree_for_every_format(fmt, minimum, maximum):
    for size in range(1, 11):
        g = make(1, start=False)
        if not minimum <= size <= maximum:
            with pytest.raises(poker.PokerError):
                poker.configure(g, {"format": fmt, "size": size})
            continue
        poker.configure(g, {"format": fmt, "size": size})
        for i in range(size):
            if i:
                games.join(g, gid(i), f"P{i}")
                poker.sit(g, gid(i), i)
            lobby = poker.view(g, gid(0))["lobby"]
            assert lobby["can_start"] == (i + 1 >= minimum)
            if not lobby["can_start"]:
                with pytest.raises(games.GameError):
                    games.start(g)
        games.start(g)
        assert len(g["poker"]["dealt"]) == size


@pytest.mark.parametrize("blinds,bb", [("5/10", 10), ("10/20", 20), ("25/50", 50)])
@pytest.mark.parametrize("mult", [50, 100, 200])
def test_blinds_and_stack_do_not_depend_on_json_order(blinds, bb, mult):
    for keys in ({"blinds": blinds, "start_stack": mult * bb}, {"start_stack": mult * bb, "blinds": blinds}):
        g = make(3, start=False)
        poker.configure(g, keys)
        assert all(st["stack"] == mult * bb for st in g["poker"]["people"].values())


@pytest.mark.parametrize("settings", [
    {"size": 3.0}, {"size": True}, {"bank": 30, "think": 0}, {"think": 0, "bank": 60},
    {"variant": "nlhe", "discard_at": "preflop"}, {"format": "sprint", "speed": "long"},
    {"format": "sprint", "size": 2}, {"format": "tournoi", "entry": "wait"},
    {"format": "libre", "speed": "fast"}, {"format": "eclair", "start_stack": 1500},
    {"format": "eclair", "rebuy_max": 1}, {"format": "tournoi", "think": 0},
    {"format": "tournoi", "blinds": "25/50"}, {"format": "libre", "think": 15},
    {"format": "libre", "think": 30, "bank": 15}, {"help": "invalid"}, {"random_seats": 1},
    {"open_showdown": 0}, {"burn": "true"}, {"confirm_allin": None},
])
def test_invalid_combination_is_rejected_without_changing_the_table(settings):
    from copy import deepcopy
    g = make(2, start=False)
    before = deepcopy(g["poker"])
    with pytest.raises(poker.PokerError):
        poker.configure(g, settings)
    assert g["poker"] == before


def test_removing_the_timer_clears_the_reserve_even_in_a_hand(clock):
    g = table(3, think=30, bank=60)
    poker.configure(g, {"think": 0})
    assert g["poker"]["next_settings"] == {"think": 0, "bank": 0}
    with pytest.raises(poker.PokerError):
        poker.configure(g, {"bank": 30})
    poker.configure(g, {"think": 45, "bank": 120})
    poker._apply_pending(g, g["poker"])
    assert (g["poker"]["think"], g["poker"]["bank"]) == (45, 120)


def test_overriding_the_preset_timer_also_removes_its_reserve():
    g = make(2, start=False)
    poker.configure(g, {"preset": "classique", "think": 0})
    assert g["poker"]["think"] == g["poker"]["bank"] == 0

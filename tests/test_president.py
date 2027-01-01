"""Règles de la variante jouée à la soirée, confidentialité et transitions."""
import copy
import json
import random
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app import games, main, president as pr

# Version 1.0 de l'app App Store (16.12) : ni Jeux ni Musique dans l'app ; leur code « en mode App Store » reste,
# dormant : porte rouverte ici pour le vérifier (tests/conftest.py, store_doors_open).
pytestmark = pytest.mark.usefixtures("store_doors_open")


def new_table(n=4, seed=7):
    g = games.new_game("president", "player-0", "J0", code="8765")
    for i in range(1, n):
        games.join(g, f"player-{i}", f"J{i}")
    games.start(g, random.Random(seed))
    return g


def state_with(hands, turn="player-0"):
    g = new_table(len(hands))
    s = g["president"]
    s.update(hands=hands, turn=turn, pile=None, finished=[], departed=[], passed=[], discard=[])
    return g


def play(g, gid, cards):
    pr.play(g, gid, cards, pr.view(g, gid)["token"])


def pass_turn(g, gid):
    pr.pass_turn(g, gid, pr.view(g, gid)["token"])


@pytest.mark.parametrize("n", [3, 4, 5, 6])
def test_deal_is_complete_balanced_and_private(n):
    g = new_table(n)
    hands = g["president"]["hands"]
    all_cards = [c for hand in hands.values() for c in hand]
    assert len(all_cards) == len(set(all_cards)) == 54
    assert set(all_cards) == set(pr.deck())
    assert max(map(len, hands.values())) - min(map(len, hands.values())) <= 1
    assert "3C" in hands[g["president"]["turn"]]
    for p in g["players"]:
        v = games.view(g, p["id"])
        assert {c["id"] for c in v["president"]["hand"]} == set(hands[p["id"]])
        assert all(other not in json.dumps(v) for other in hands)
        assert "hands" not in json.dumps(v)
    games.join(g, "watcher-1", "Spectateur") if n < 6 else None
    assert not games.view(g, "watcher-1")["president"]["hand"]
    g["leads"] = ["admin-0001"]
    assert not games.view(g, "admin-0001")["president"]["hand"]


@pytest.mark.parametrize("cards,value", [(["JK1"], 0), (["JK1", "JK2"], 0), (["AH", "JK1"], 11),
                                         (["7C", "7H", "JK1", "JK2"], 4), (["2C", "JK2"], 12)])
def test_jokers_are_threes_alone_and_duplicate_the_other_rank(cards, value):
    assert pr.combination(cards) == value


@pytest.mark.parametrize("cards", [[], ["JK1", "JK1"], ["4C", "5C", "JK1"], ["3C", "3D", "3H", "3S", "JK1"]])
def test_invalid_combinations(cards):
    with pytest.raises(pr.PresidentError):
        pr.combination(cards)


def test_same_count_strictly_higher_and_no_stolen_cards():
    g = state_with({"player-0": ["4C", "4D", "AC"], "player-1": ["4H", "4S", "5H", "5S", "6H"], "player-2": ["2C"]})
    play(g, "player-0", ["4C", "4D"])
    before = copy.deepcopy(g)
    for bad in (["5H"], ["4H"], ["AC", "5H"], ["5H", "5H"], ["3C", "3D"]):
        with pytest.raises(pr.PresidentError):
            play(g, "player-1", bad)
        assert g == before
    play(g, "player-1", ["5H", "5S"])
    assert g["president"]["pile"]["rank"] == 2


def test_passing_is_final_for_the_trick_and_everyone_passing_clears_pile():
    g = state_with({"player-0": ["3C", "7C", "QC"], "player-1": ["4C", "8C", "AC"], "player-2": ["5C", "6C", "KC"]})
    play(g, "player-0", ["3C"])
    pass_turn(g, "player-1")
    play(g, "player-2", ["5C"])
    assert g["president"]["turn"] == "player-0"  # player-1 a passé : il est sauté jusqu'à la fin du pli
    with pytest.raises(pr.PresidentError):
        pr.play(g, "player-1", ["8C"], pr.view(g, "player-1")["token"])
    pass_turn(g, "player-0")  # tous les autres ont passé : le pli est ramassé
    s = g["president"]
    assert s["pile"] is None and s["turn"] == "player-2" and s["passed"] == []
    with pytest.raises(pr.PresidentError):
        pass_turn(g, "player-2")
    play(g, "player-2", ["6C"])  # nouveau pli : tout le monde peut rejouer
    play(g, "player-0", ["7C"])
    play(g, "player-1", ["8C"])


def test_turn_skips_players_who_passed():
    g = state_with({"player-0": ["JC", "JH", "3C"], "player-1": ["4C", "KC"], "player-2": ["JD", "JS", "5C"],
                    "player-3": ["QC", "QD", "9C"]})
    play(g, "player-0", ["3C"])
    pass_turn(g, "player-1")
    pass_turn(g, "player-2")
    play(g, "player-3", ["9C"])
    play(g, "player-0", ["JC"])  # player-1 et player-2 ont passé : le tour revient à player-3
    assert g["president"]["turn"] == "player-3"


def test_play_after_everyone_else_passed_closes_the_trick_for_its_author():
    g = state_with({"player-0": ["3C", "9C"], "player-1": ["4C", "KC"], "player-2": ["5C", "AC"]})
    play(g, "player-0", ["3C"])
    pass_turn(g, "player-1")
    pass_turn(g, "player-2")  # tout le monde a passé sur le 3 : player-0 rouvre
    s = g["president"]
    assert s["pile"] is None and s["turn"] == "player-0"


def test_finished_leader_hands_new_trick_to_next_active_player():
    g = state_with({"player-0": ["AC"], "player-1": ["4C", "8C"], "player-2": ["5C", "6C"]})
    play(g, "player-0", ["AC"])  # termine : on ne joue pas dessus, le pli est ramassé et le suivant ouvre
    assert g["president"]["turn"] == "player-1" and g["president"]["pile"] is None
    assert g["president"]["pile"] is None
    play(g, "player-1", ["4C"])
    play(g, "player-2", ["6C"])
    play(g, "player-1", ["8C"])
    assert g["phase"] == "end"
    assert g["president"]["finished"] == ["player-0", "player-1", "player-2"]
    assert [r["role"] for r in pr.view(g, "player-0")["ranking"]] == ["Président", "Neutre", "Dernier"]
    assert g["president"]["scores"] == {"player-0": 2, "player-1": 1, "player-2": 0}


def finish(g):
    for _ in range(1200):
        if g["phase"] == "end":
            return
        s = g["president"]
        gid = s["turn"]
        cards = sorted(s["hands"][gid], key=pr.rank)
        playable = [c for c in cards if not s["pile"] or pr.rank(c) > s["pile"]["rank"]]
        if playable:
            play(g, gid, playable[:1])
        else:
            pass_turn(g, gid)
        all_cards = [c for h in s["hands"].values() for c in h] + s["discard"] + (s["pile"] or {}).get("cards", [])
        assert len(all_cards) == len(set(all_cards)) == 54
    pytest.fail("La manche ne se termine pas")


@pytest.mark.parametrize("n", [3, 4, 5, 6])
@pytest.mark.parametrize("seed", [1, 8, 21])
def test_two_complete_rounds_with_exchange_and_card_conservation(n, seed):
    g = new_table(n, seed)
    finish(g)
    scores = dict(g["president"]["scores"])
    last = g["president"]["finished"][-1]
    games.next_step(g, random.Random(seed + 1))
    s = g["president"]
    assert g["phase"] == "exchange"
    assert len(s["exchange"]) == (2 if n == 3 else 4)
    before = copy.deepcopy(s["hands"])
    for gid, offer in s["offered"].items():
        assert sorted(map(pr.rank, offer), reverse=True) == sorted(map(pr.rank, before[gid]), reverse=True)[:len(offer)]
    for gid, job in list(s["exchange"].items()):
        if not job["best"]:
            v = pr.view(g, gid)
            pr.exchange_cards(g, gid, s["hands"][gid][:job["count"]], v["exchange"]["token"])
    assert g["phase"] == "play" and s["turn"] == last
    assert {i: len(h) for i, h in s["hands"].items()} == {i: len(h) for i, h in before.items()}
    finish(g)
    assert all(s["scores"][i] >= pts for i, pts in scores.items())
    assert sum(s["scores"].values()) == n * (n - 1)


def test_no_redistribution_mid_hand_or_duplicate_moves():
    g = new_table()
    s = g["president"]
    gid = s["turn"]
    token = pr.view(g, gid)["token"]
    cards = s["hands"][gid][:1]
    before = copy.deepcopy(g)
    with pytest.raises(pr.PresidentError):
        games.start(g)
    assert g == before
    def submit():
        try:
            pr.play(g, gid, cards, token)
            return True
        except pr.PresidentError:
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: submit(), range(2))) == [False, True]


def test_departure_turn_waiting_rejoin_and_roster_change():
    g = new_table(4)
    gid = g["president"]["turn"]
    games.leave(g, gid)
    assert g["president"]["turn"] != gid
    assert gid not in g["president"]["hands"]
    games.join(g, gid, "De retour")
    assert games.player(g, gid)["waiting"]
    assert not pr.view(g, gid)["hand"]
    finish(g)
    assert g["president"]["finished"][-1] == gid
    games.restart(g)
    assert g["phase"] == "play"  # abandon : pas d'échange issu d'un classement incomplet
    assert not games.player(g, gid)["waiting"]


def test_departure_cancels_exchange_without_awarding_points():
    g = new_table()
    finish(g)
    scores = dict(g["president"]["scores"])
    games.restart(g)
    games.leave(g, "player-2")
    assert g["phase"] == "lobby"
    assert g["president"]["scores"] == scores
    assert not pr.view(g, "player-0")["hand"]
    games.start(g)
    assert g["phase"] == "play"


def test_exchange_rejects_bad_selection_and_never_leaks_other_choices():
    g = new_table()
    finish(g)
    games.restart(g)
    s = g["president"]
    high = next(i for i, job in s["exchange"].items() if job["count"] == 2 and not job["best"])
    low = s["exchange"][high]["to"]
    v = pr.view(g, high)
    assert v["exchange"]["cards"] == []
    before = copy.deepcopy(g)
    for cards in ([], s["hands"][high][:1], [s["hands"][high][0]] * 2, s["hands"][low][:2]):
        with pytest.raises(pr.PresidentError):
            pr.exchange_cards(g, high, cards, v["exchange"]["token"])
        assert g == before


def test_api_authority_private_hands_persistence_and_room_points(monkeypatch, tmp_path):
    from app.party import PartyStore
    monkeypatch.setattr(main, "store", PartyStore(tmp_path / "session.json"))
    monkeypatch.setattr(main, "_game_creations", {})
    c = TestClient(main.app)
    host = "president-host-01"
    r = c.post("/api/games", json={"type": "room", "guest_id": host, "name": "Ludo"}).json()
    code = r["code"]
    for i in range(2):
        assert c.post(f"/api/games/{code}", json={"action": "join", "guest_id": f"president-other-{i}", "name": f"J{i}"}).status_code == 200
    r = c.post(f"/api/games/{code}", json={"action": "launch", "guest_id": host, "settings": {"type": "president"}})
    assert r.status_code == 200
    child = r.json()["room_info"]["current"]["code"]
    url = f"/api/games/{child}"
    assert c.post(url, json={"action": "start", "guest_id": "president-other-0"}).status_code == 403
    assert c.post(url, json={"action": "start", "guest_id": host}).status_code == 200
    g = main.store.session.games[child]
    turn = g["president"]["turn"]
    other = next(p for p in g["players"] if p["id"] != turn)
    view = c.get(url, params={"guest_id": turn}).json()["president"]
    # Même l'animateur ne peut pas jouer la main d'un autre via le champ "who".
    r = c.post(url, json={"action": "prplay", "guest_id": other["id"], "who": games.player(g, turn)["pid"],
                         "values": [view["hand"][0]["id"]], "guess": view["token"]})
    assert r.status_code == 409
    snapshot = json.loads(json.dumps(g))
    assert pr.view(snapshot, turn) == pr.view(g, turn)
    finish(g)
    total = sum(g["president"]["scores"].values())
    assert c.post(url, json={"action": "end", "guest_id": host}).status_code == 200
    board = c.get(f"/api/games/{code}", params={"guest_id": host}).json()["room_info"]["board"]
    assert sum(p["pts"] for p in board) == total == 3


def test_player_limits():
    g = games.new_game("president", "player-0", "J0")
    with pytest.raises(pr.PresidentError):
        games.start(g)
    for i in range(1, 6):
        games.join(g, f"player-{i}", f"J{i}")
    with pytest.raises(games.GameError):
        games.join(g, "player-6", "En trop")


# ── Compléter la famille ──
def family_table(turn="player-0"):
    return state_with({"player-0": ["7C", "JC", "JH", "QC", "QH", "AC"], "player-1": ["7H", "9C", "QD", "JK1", "KC"],
                       "player-2": ["7D", "7S", "JD", "JS", "9D", "KD"]}, turn=turn)


def test_same_value_is_allowed_then_it_is_that_value_or_nothing():
    g = family_table()
    play(g, "player-0", ["7C"])
    play(g, "player-1", ["7H"])  # même valeur : autorisé
    pile = pr.view(g, "player-2")["pile"]
    assert pile["locked"] and pile["family"] == 2
    with pytest.raises(pr.PresidentError, match="ou rien"):
        play(g, "player-2", ["9D"])  # plus fort, mais « 7 ou rien »
    play(g, "player-2", ["7D"])
    assert g["president"]["pile"]["family"] == 3


def test_completing_the_family_closes_the_trick_and_the_completer_opens():
    g = state_with({"player-0": ["7C", "7S", "QC"], "player-1": ["7H", "9C"], "player-2": ["7D", "KD"]})
    play(g, "player-0", ["7C"])
    play(g, "player-1", ["7H"])
    play(g, "player-2", ["7D"])
    play(g, "player-0", ["7S"])  # le 4e sept, à son tour
    s = g["president"]
    assert s["pile"] is None and s["turn"] == "player-0" and "famille" in s["notice"]


def test_a_pair_completes_the_family_out_of_turn():
    """Le cas de la soirée : un double valet posé, l'autre double valet complète la famille, même hors tour."""
    g = family_table()
    play(g, "player-0", ["JC", "JH"])
    assert g["president"]["turn"] == "player-1"
    play(g, "player-2", ["JD", "JS"])  # pas son tour, mais il complète les 4 valets
    s = g["president"]
    assert s["pile"] is None and s["turn"] == "player-2" and s["trick"] == 2


def test_out_of_turn_is_only_for_completing_the_family():
    g = family_table()
    play(g, "player-0", ["7C"])
    with pytest.raises(pr.PresidentError, match="pas ton tour"):
        play(g, "player-2", ["7D"])  # même valeur, mais il manque encore des 7 : il faut attendre son tour
    with pytest.raises(pr.PresidentError, match="pas ton tour"):
        play(g, "player-2", ["KD"])


def test_a_joker_counts_in_the_family():
    g = family_table()
    play(g, "player-0", ["QC", "QH"])
    play(g, "player-1", ["QD", "JK1"])  # deux dames de plus (dont un joker) : famille complète
    assert g["president"]["pile"] is None and g["president"]["turn"] == "player-1"


def test_completing_with_the_last_cards_finishes_and_the_next_player_opens():
    g = state_with({"player-0": ["JC", "JH", "3C"], "player-1": ["4C", "5C"], "player-2": ["JD", "JS"]})
    play(g, "player-0", ["JC", "JH"])
    play(g, "player-2", ["JD", "JS"])  # hors tour, et c'étaient ses dernières cartes
    s = g["president"]
    assert s["finished"] == ["player-2"] and s["pile"] is None and s["turn"] == "player-0"


# ── Le 2 ferme le pli ──
@pytest.mark.parametrize("twos", [["2C"], ["2C", "2D"], ["2C", "2D", "2H"], ["2C", "JK1"]])
def test_a_two_closes_the_trick_and_its_player_reopens(twos):
    g = state_with({"player-0": ["5C", "5D", "5H", "4C"], "player-1": ["2C", "2D", "2H", "JK1", "9C"], "player-2": ["KC", "KD", "KH"]})
    play(g, "player-0", ["5C", "5D", "5H"][: len(twos)])
    play(g, "player-1", twos)
    s = g["president"]
    assert s["pile"] is None and s["turn"] == "player-1" and s["trick"] == 2 and "2" in s["notice"]


def test_opening_with_a_two_also_closes_the_trick():
    g = state_with({"player-0": ["2C", "4C"], "player-1": ["9C"], "player-2": ["KC"]})
    play(g, "player-0", ["2C"])
    assert g["president"]["pile"] is None and g["president"]["turn"] == "player-0"


def test_finishing_on_a_two_hands_the_new_trick_to_the_next_player():
    g = state_with({"player-0": ["5C"], "player-1": ["2C"], "player-2": ["KC", "4C"], "player-3": ["QC", "6C"]})
    play(g, "player-0", ["5C"])  # player-0 termine
    play(g, "player-1", ["2C"])  # player-1 finit sur un 2 : le pli est fermé, et il sera Dernier
    s = g["president"]
    assert g["phase"] == "play" and s["finished"] == ["player-0"] and s["dunce"] == ["player-1"]
    assert s["pile"] is None and s["turn"] == "player-2"


# ── Derniers coups visibles ──
def test_the_last_five_plays_stay_visible_with_the_latest_last():
    g = state_with({"player-0": ["3C", "6C", "9C", "QC"], "player-1": ["4C", "7C", "10C", "KC"], "player-2": ["5C", "8C", "JC", "AC"]})
    for gid, card in [("player-0", "3C"), ("player-1", "4C"), ("player-2", "5C"), ("player-0", "6C"), ("player-1", "7C"), ("player-2", "8C")]:
        play(g, gid, [card])
    trail = pr.view(g, "player-0")["trail"]
    assert [(t["name"], [c["id"] for c in t["cards"]]) for t in trail] == [
        ("J1", ["4C"]), ("J2", ["5C"]), ("J0", ["6C"]), ("J1", ["7C"]), ("J2", ["8C"])]
    assert trail[-1]["rank"] == "8"


def test_a_new_trick_starts_from_zero():
    g = state_with({"player-0": ["5C", "9C"], "player-1": ["2C", "4C", "QC"], "player-2": ["KC", "KD"]})
    play(g, "player-0", ["5C"])
    play(g, "player-1", ["2C"])  # ferme le pli
    assert pr.view(g, "player-2")["trail"] == []
    play(g, "player-1", ["4C"])
    assert [t["name"] for t in pr.view(g, "player-2")["trail"]] == ["J1"]


def test_a_new_deal_clears_the_trail():
    g = state_with({"player-0": ["5C", "9C"], "player-1": ["6C", "4C"], "player-2": ["KC", "KD"]})
    play(g, "player-0", ["5C"])
    g["phase"] = "end"
    games.start(g, random.Random(3))
    assert pr.view(g, "player-0")["trail"] == []


def test_passed_player_is_out_even_for_completing_the_family():
    g = state_with({"player-0": ["9C", "9D", "4C"], "player-1": ["5C", "KC"], "player-2": ["JD", "JS", "6C"],
                    "player-3": ["JC", "JH", "8C"]})
    play(g, "player-0", ["9C", "9D"])
    pass_turn(g, "player-1")
    pass_turn(g, "player-2")  # il a pourtant deux valets
    play(g, "player-3", ["JC", "JH"])
    with pytest.raises(pr.PresidentError, match="passé"):
        pr.play(g, "player-2", ["JD", "JS"], pr.view(g, "player-2")["token"])  # compléterait, mais il a passé


# ── « … ou rien » : un tour sans complément lève la contrainte ──
def test_or_nothing_binds_only_the_next_player():
    """6, puis 6 : le joueur 3 doit mettre un 6 ; s'il n'en a pas, le joueur 4 met ce qu'il veut, 6 ou au-dessus."""
    g = state_with({"player-0": ["6C", "4C", "AC"], "player-1": ["6H", "QC", "5C"], "player-2": ["KC", "8C", "7C"],
                    "player-3": ["9C", "6D", "3D"]})
    play(g, "player-0", ["6C"])
    play(g, "player-1", ["6H"])  # « 6 ou rien » pour player-2
    with pytest.raises(pr.PresidentError, match="ou rien"):
        play(g, "player-2", ["KC"])
    pass_turn(g, "player-2")  # pas de 6 : la contrainte tombe, il reste dans le pli
    s = g["president"]
    assert s["pile"] and not s["pile"]["locked"] and s["turn"] == "player-3" and s["passed"] == []
    play(g, "player-3", ["9C"])  # au-dessus du 6
    play(g, "player-0", ["AC"])
    pass_turn(g, "player-1")
    assert g["president"]["turn"] == "player-2"  # il n'avait pas de 6, mais il est encore dans le pli


def test_after_an_or_nothing_the_next_player_may_also_put_the_same_value():
    g = state_with({"player-0": ["6C", "4C"], "player-1": ["6H", "QC"], "player-2": ["KC", "8C"], "player-3": ["6D", "3D"]})
    play(g, "player-0", ["6C"])
    play(g, "player-1", ["6H"])
    pass_turn(g, "player-2")
    play(g, "player-3", ["6D"])  # un 6 : de nouveau « 6 ou rien » pour le suivant
    assert g["president"]["pile"]["locked"] and g["president"]["pile"]["family"] == 3


def test_a_real_pass_outside_or_nothing_is_still_final():
    g = state_with({"player-0": ["JC", "4C", "AC"], "player-1": ["JH", "QC", "5C"], "player-2": ["KC", "6C", "7C"]})
    play(g, "player-0", ["4C"])
    pass_turn(g, "player-1")
    play(g, "player-2", ["6C"])
    assert g["president"]["turn"] == "player-0"
    play(g, "player-0", ["JC"])
    assert g["president"]["turn"] == "player-2"  # player-1 a vraiment passé


# ── Interdit de finir sur un 2 ──
def roles(g):
    return {r["name"]: r["role"] for r in pr.view(g, "player-0")["ranking"]}


def test_finishing_on_a_two_makes_you_the_dunce():
    g = state_with({"player-0": ["5C", "9C"], "player-1": ["2C"], "player-2": ["KC", "4C"], "player-3": ["QC", "6C"]})
    play(g, "player-0", ["5C"])
    play(g, "player-1", ["2C"])  # sa dernière carte est un 2
    assert "Dernier" in g["president"]["notice"]
    play(g, "player-2", ["4C"])
    play(g, "player-3", ["6C"])
    play(g, "player-0", ["9C"])  # player-0 termine premier : le pli est ramassé, player-2 ouvre
    play(g, "player-2", ["KC"])  # player-2 termine
    assert g["phase"] == "end"
    assert [r["name"] for r in pr.view(g, "player-0")["ranking"]] == ["J0", "J2", "J3", "J1"]
    assert roles(g)["J1"] == "Dernier"


def test_a_second_two_finisher_pushes_the_first_one_up():
    g = state_with({"player-0": ["2C"], "player-1": ["5C", "2D"], "player-2": ["KC", "4C"], "player-3": ["QC", "6C", "7C"]})
    play(g, "player-0", ["2C"])  # premier à finir sur un 2
    play(g, "player-1", ["5C"])
    play(g, "player-2", ["KC"])
    pass_turn(g, "player-3")
    play(g, "player-1", ["2D"])  # deuxième à finir sur un 2 : c'est lui le Dernier, l'ancien remonte
    play(g, "player-2", ["4C"])  # player-2 termine ; seul player-3 reste
    assert g["phase"] == "end"
    assert [r["name"] for r in pr.view(g, "player-0")["ranking"]] == ["J2", "J3", "J0", "J1"]
    assert roles(g) == {"J2": "Président", "J3": "Vice-président", "J0": "Vice-dernier", "J1": "Dernier"}


def test_a_joker_alone_is_not_a_two():
    g = state_with({"player-0": ["JK1"], "player-1": ["5C", "9C"], "player-2": ["KC", "4C"]})
    play(g, "player-0", ["JK1"])
    assert g["president"]["finished"] == ["player-0"] and g["president"].get("dunce", []) == []


# ── On ne joue pas sur celui qui termine ──
def test_nobody_plays_on_the_last_cards_of_a_finisher():
    g = state_with({"player-0": ["9C", "9D"], "player-1": ["KC", "KD", "4C"], "player-2": ["AC", "AD", "5C"]})
    play(g, "player-0", ["9C", "9D"])  # ses dernières cartes : il est Président
    s = g["president"]
    assert s["finished"] == ["player-0"] and s["pile"] is None and s["turn"] == "player-1"
    assert "ouvre" in s["notice"]
    play(g, "player-1", ["4C"])  # le suivant commence par ce qu'il veut


def test_after_the_president_others_can_be_played_on():
    g = state_with({"player-0": ["9C"], "player-1": ["KC", "4C"], "player-2": ["AC", "AD", "5C"], "player-3": ["QC", "QD", "6C"]})
    play(g, "player-0", ["9C"])  # Président : le pli est ramassé
    play(g, "player-1", ["4C"])
    play(g, "player-2", ["5C"])
    play(g, "player-3", ["6C"])
    play(g, "player-1", ["KC"])  # player-1 termine (2e) : on peut encore jouer dessus
    s = g["president"]
    assert s["finished"] == ["player-0", "player-1"] and s["pile"]["rank"] == pr.RANKS.index("K")
    assert s["turn"] == "player-2"
    play(g, "player-2", ["AC"])


# ── Animations : qui a joué, et les échanges de la donne ──
def test_trail_tells_which_seat_played():
    g = state_with({"player-0": ["3C", "6C"], "player-1": ["4C", "7C"], "player-2": ["5C", "8C"]})
    play(g, "player-0", ["3C"])
    v = pr.view(g, "player-1")
    assert v["trail"][-1]["pid"] == next(p["pid"] for p in g["players"] if p["id"] == "player-0")


def test_exchange_summary_is_public_but_cards_stay_private():
    g = new_table()
    finish(g)
    games.restart(g)
    s = g["president"]
    for gid, job in list(s["exchange"].items()):
        if not job["best"]:
            pr.exchange_cards(g, gid, s["hands"][gid][:job["count"]], pr.view(g, gid)["exchange"]["token"])
    assert g["phase"] == "play"
    pids = {p["id"]: p["pid"] for p in g["players"]}
    for p in g["players"]:
        swap = pr.view(g, p["id"])["swap"]
        assert swap["key"] and len(swap["moves"]) == 4 and sum(m["count"] for m in swap["moves"]) == 6
        mine_out = [m for m in swap["moves"] if m["from"] == pids[p["id"]]]
        mine_in = [m for m in swap["moves"] if m["to"] == pids[p["id"]]]
        assert len(swap["gave"]) == sum(m["count"] for m in mine_out)
        assert len(swap["got"]) == sum(m["count"] for m in mine_in)
        assert all(c["id"] in s["hands"][p["id"]] for c in swap["got"])  # ce qu'on a reçu est dans sa main
    watcher = "watcher-x"
    games.join(g, watcher, "Spectateur")
    assert pr.view(g, watcher)["swap"]["got"] == [] and pr.view(g, watcher)["swap"]["gave"] == []


def test_no_exchange_summary_after_the_first_trick():
    g = state_with({"player-0": ["3C", "6C"], "player-1": ["4C", "7C"], "player-2": ["5C", "8C"]})
    g["president"]["swap"] = {"moves": [], "cards": {}}
    g["president"]["trick"] = 2
    assert pr.view(g, "player-0")["swap"] is None


def test_out_of_turn_completion_only_with_a_pair():
    """En simple, on ne complète la famille qu'à son tour ; hors tour, seulement en double (paire sur paire)."""
    g = state_with({"player-0": ["7C", "7S", "QC"], "player-1": ["7H", "9C"], "player-2": ["7D", "KD"], "player-3": ["5C", "AC"]})
    play(g, "player-0", ["7C"])
    play(g, "player-1", ["7H"])
    play(g, "player-2", ["7D"])  # 3 sept posés ; c'est à player-3
    with pytest.raises(pr.PresidentError, match="pas ton tour"):
        play(g, "player-0", ["7S"])  # compléterait, mais en simple : interdit hors tour


# ── Coup qui ferme le pli : montré (et animé) même si le pli est déjà ramassé ──
@pytest.mark.parametrize("hands,moves,reason", [
    ({"player-0": ["5C", "9C"], "player-1": ["2C", "4C"], "player-2": ["KC", "KD"]}, [("player-0", ["5C"]), ("player-1", ["2C"])], "two"),
    ({"player-0": ["JC", "JH", "3C"], "player-1": ["4C", "5C"], "player-2": ["JD", "JS", "6C"]},
     [("player-0", ["JC", "JH"]), ("player-2", ["JD", "JS"])], "family"),
    ({"player-0": ["9C"], "player-1": ["KC", "4C"], "player-2": ["AC", "5C"]}, [("player-0", ["9C"])], "president"),
])
def test_the_closing_play_is_shown_after_the_trick_is_collected(hands, moves, reason):
    g = state_with(hands)
    for gid, cards in moves:
        play(g, gid, cards)
    closer, cards = moves[-1]
    v = pr.view(g, "player-1")
    assert v["pile"] is None
    closed = v["closed"]
    assert closed["reason"] == reason and [c["id"] for c in closed["cards"]] == cards
    assert closed["pid"] == next(p["pid"] for p in g["players"] if p["id"] == closer) and closed["key"]


def test_a_trick_collected_because_everyone_passed_has_no_closing_cards():
    g = state_with({"player-0": ["3C", "9C"], "player-1": ["4C", "KC"], "player-2": ["5C", "AC"]})
    play(g, "player-0", ["3C"])
    pass_turn(g, "player-1")
    pass_turn(g, "player-2")
    closed = pr.view(g, "player-0")["closed"]
    assert closed["reason"] == "passed" and closed["cards"] == []


# ── L'animateur saute le tour d'un joueur trop long (demande du 28.12) ──
def skip(g):
    pr.skip_turn(g, pr.view(g, "player-0")["token"])


def test_skip_on_an_open_trick_passes_for_the_slow_player():
    g = state_with({"player-0": ["5C", "9C"], "player-1": ["7H", "KC"], "player-2": ["8D", "QD"]})
    play(g, "player-0", ["5C"])
    skip(g)  # player-1 traîne
    s = g["president"]
    assert s["passed"] == ["player-1"] and s["turn"] == "player-2" and s["notice"] == "L'animateur saute le tour de J1, qui attend le prochain pli."
    skip(g)  # player-2 aussi : le pli revient à player-0, la table lit toujours qui a sauté
    assert s["pile"] is None and s["turn"] == "player-0" and s["notice"].startswith("L'animateur saute le tour de J2. Pli remporté")


def test_skip_on_that_value_or_nothing_keeps_the_player_in_the_trick():
    g = family_table()
    play(g, "player-0", ["7C"])
    play(g, "player-1", ["7H"])  # « 7 ou rien » pour player-2
    skip(g)
    s = g["president"]
    assert s["passed"] == [] and s["turn"] == "player-0" and not s["pile"]["locked"]


def test_skip_of_the_opener_hands_the_lead_to_the_next_player():
    g = state_with({"player-0": ["5C"], "player-1": ["7H", "KC"], "player-2": ["8D"]}, turn="player-1")
    skip(g)
    s = g["president"]
    assert s["turn"] == "player-2" and s["pile"] is None and s["hands"]["player-1"] == ["7H", "KC"]


def test_skip_needs_the_current_table_and_a_running_hand():
    g = state_with({"player-0": ["5C", "9C"], "player-1": ["7H", "KC"], "player-2": ["8D", "QD"]})
    old = pr.view(g, "player-0")["token"]
    play(g, "player-0", ["5C"])
    with pytest.raises(pr.PresidentError, match="déjà passé"):
        pr.skip_turn(g, old)  # double appui : un seul tour sauté
    g["phase"] = "end"
    with pytest.raises(pr.PresidentError):
        skip(g)


def test_only_the_lead_can_skip_a_turn_through_the_api(monkeypatch, tmp_path):
    from app.party import PartyStore
    monkeypatch.setattr(main, "store", PartyStore(tmp_path / "session.json"))
    monkeypatch.setattr(main, "_game_creations", {})
    c = TestClient(main.app)
    host = "president-host-01"
    code = c.post("/api/games", json={"type": "room", "guest_id": host, "name": "Ludo"}).json()["code"]
    for i in range(2):
        c.post(f"/api/games/{code}", json={"action": "join", "guest_id": f"president-other-{i}", "name": f"J{i}"})
    child = c.post(f"/api/games/{code}", json={"action": "launch", "guest_id": host,
                                                "settings": {"type": "president"}}).json()["room_info"]["current"]["code"]
    url = f"/api/games/{child}"
    c.post(url, json={"action": "start", "guest_id": host})
    g = main.store.session.games[child]
    token, turn = pr.view(g, host)["token"], g["president"]["turn"]
    assert c.post(url, json={"action": "prskip", "guest_id": "president-other-0", "guess": token}).status_code == 403
    assert c.post(url, json={"action": "prskip", "guest_id": host, "guess": token}).status_code == 200
    assert g["president"]["turn"] != turn


# ── Coup conseillé, encadré chez le joueur dont c'est le tour ──
def hint_after(hands, opener_cards, turn="player-1"):
    g = state_with(hands)
    play(g, "player-0", opener_cards)
    assert g["president"]["turn"] == turn
    return g, pr.view(g, turn)["hint"]


def test_hint_frames_pass_when_nothing_can_be_played():
    g = state_with({"player-0": ["JC", "3C"], "player-1": ["JH", "4C"], "player-2": ["9D", "KD"]})
    play(g, "player-0", ["JC"])
    play(g, "player-1", ["JH"])  # « Valet ou rien » pour player-2, qui n'en a pas
    assert pr.view(g, "player-2")["hint"] == {"pass": True}


def test_hint_is_the_lowest_card_that_beats_the_pile_twos_last():
    _, hint = hint_after({"player-0": ["7C", "3C"], "player-1": ["5H", "9C", "KC", "2S"], "player-2": ["8D"]}, ["7C"])
    assert hint == {"cards": ["9C"]}
    _, hint = hint_after({"player-0": ["KD", "3C"], "player-1": ["5H", "2S"], "player-2": ["8D"]}, ["KD"])
    assert hint == {"cards": ["2S"]}


def test_hint_keeps_jokers_when_a_real_pair_beats_the_pile():
    _, hint = hint_after({"player-0": ["5C", "5D", "3C"], "player-1": ["9C", "JK1", "KC", "KH"], "player-2": ["8D"]}, ["5C", "5D"])
    assert hint == {"cards": ["KC", "KH"]}
    _, hint = hint_after({"player-0": ["5C", "5D", "3C"], "player-1": ["9C", "JK1", "4H"], "player-2": ["8D"]}, ["5C", "5D"])
    assert hint == {"cards": ["9C", "JK1"]}


def test_hint_never_finishes_on_a_two_and_prefers_completing_the_family():
    _, hint = hint_after({"player-0": ["KD", "3C"], "player-1": ["2S"], "player-2": ["8D"]}, ["KD"])
    assert hint == {"pass": True, "last_two": True}
    g = state_with({"player-0": ["7C", "3C"], "player-1": ["7H", "4C"], "player-2": ["7D", "8D"], "player-3": ["7S", "AS", "9S"]})
    play(g, "player-0", ["7C"]); play(g, "player-1", ["7H"]); play(g, "player-2", ["7D"])
    assert pr.view(g, "player-3")["hint"] == {"cards": ["7S"]}


def test_hint_only_for_the_player_whose_turn_it_is():
    g, hint = hint_after({"player-0": ["7C", "3C"], "player-1": ["9C"], "player-2": ["8D"]}, ["7C"])
    assert hint and pr.view(g, "player-0")["hint"] is None and pr.view(g, "player-2")["hint"] is None


def test_opening_hint_plays_the_smallest_value_or_the_twos_first():
    """Retour du débutant (29.12) : ouvrir avec sa dernière carte ordinaire laissait une main de 2, puis dix tours à
    passer et la place de Dernier sans comprendre. À l'ouverture, le conseil joue les 2 d'abord dans ce cas."""
    g = state_with({"player-0": ["9C", "5C", "5D"], "player-1": ["9H"], "player-2": ["8D"]})
    assert pr.view(g, "player-0")["hint"] == {"cards": ["5C", "5D"], "open": True}
    g = state_with({"player-0": ["AS", "2C", "2D"], "player-1": ["9H"], "player-2": ["8D"]})
    assert pr.view(g, "player-0")["hint"] == {"cards": ["2C", "2D"], "open": True, "twos": True}
    play(g, "player-0", ["2C", "2D"])  # le 2 ferme le pli : il rouvre et finit sur son As
    assert g["president"]["turn"] == "player-0" and pr.view(g, "player-0")["hint"] == {"cards": ["AS"], "open": True}
    play(g, "player-0", ["AS"])
    assert "player-0" not in g["president"].get("dunce", [])


def test_exchange_hint_gives_the_smallest_cards_never_a_joker_or_a_two():
    assert pr.exchange_hint(["3C", "3D", "4H", "JK1", "2S", "AS"], 2) == ["3C", "3D"]
    assert pr.exchange_hint(["JK1", "2S", "AS"], 2) == ["AS", "2S"]


# ── Contrôle du 28.12 : ce qui était illogique à la table ──
def test_after_no_value_the_turn_never_comes_back_to_the_author_of_the_pile():
    """Alice 7, Bruno passe, Chloé 7 (« 7 ou rien »), Alice « Pas de 7 » : personne n'a battu Chloé, elle ramasse."""
    g = state_with({"player-0": ["7C", "9C", "QC"], "player-1": ["4C", "KC", "AC"], "player-2": ["7D", "8D", "JD"]})
    play(g, "player-0", ["7C"]); pass_turn(g, "player-1"); play(g, "player-2", ["7D"]); pass_turn(g, "player-0")
    s = g["president"]
    assert s["pile"] is None and s["turn"] == "player-2" and "dit « Pas de 7 »" in s["notice"] and "Pli remporté par J2" in s["notice"]


def test_no_value_when_only_a_finished_author_remains_clears_the_trick():
    g = state_with({"player-0": ["5C", "9C"], "player-1": ["KC", "AC"], "player-2": ["5D"], "player-3": []})
    g["president"]["finished"] = ["player-3"]
    play(g, "player-0", ["5C"]); pass_turn(g, "player-1"); play(g, "player-2", ["5D"])  # Chloé finit 2e
    pass_turn(g, "player-0")
    s = g["president"]
    assert s["pile"] is None and s["turn"] == "player-0" and "J0 pose" not in s["notice"]


def test_a_skip_under_that_value_or_nothing_always_moves_the_turn():
    g = state_with({"player-0": ["7C", "9C", "QC"], "player-1": ["4C", "KC", "AC"], "player-2": ["7D", "8D", "JD"]})
    play(g, "player-0", ["7C"]); pass_turn(g, "player-1"); play(g, "player-2", ["7D"])
    skip(g)  # Alice traîne sur « 7 ou rien » : Chloé, l'auteur, ramasse
    s = g["president"]
    assert s["pile"] is None and s["turn"] == "player-2" and s["notice"].startswith("L'animateur saute le tour de J0")


def test_leaving_under_that_value_or_nothing_does_not_pass_the_lock_on():
    g = state_with({"player-0": ["JC", "3C"], "player-1": ["JH", "4C"], "player-2": ["5D", "6D"], "player-3": ["QD", "KD"]})
    play(g, "player-0", ["JC"]); play(g, "player-1", ["JH"])  # « Valet ou rien » pour player-2
    pr.leave(g, "player-2")
    s = g["president"]
    assert s["turn"] == "player-3" and not s["pile"]["locked"] and s["notice"].startswith("J2 quitte la manche")
    play(g, "player-3", ["QD"])  # plus fort : permis, la contrainte ne visait que player-2


def test_leaving_on_the_last_open_seat_gives_the_trick_to_its_author_and_says_so():
    g = state_with({"player-0": ["5C", "9C"], "player-1": ["KC", "AC"], "player-2": ["5D", "6D"]})
    play(g, "player-0", ["9C"]); pass_turn(g, "player-1")
    pr.leave(g, "player-2")
    s = g["president"]
    assert s["pile"] is None and s["turn"] == "player-0" and s["notice"].startswith("J2 quitte la manche") and "Pli remporté" in s["notice"]


def test_a_finishing_place_stays_in_the_notice_when_the_trick_closes():
    g = state_with({"player-0": ["9C", "9D", "3C"], "player-1": ["9H", "9S"], "player-2": ["4C", "KC", "AC"], "player-3": []})
    g["president"]["finished"] = ["player-3"]
    play(g, "player-0", ["9C", "9D"]); play(g, "player-1", ["9H", "9S"])  # famille complétée avec ses dernières cartes
    assert "termine à la place 2" in g["president"]["notice"]


def test_notices_name_faces_in_french():
    g = state_with({"player-0": ["AC", "3C"], "player-1": ["AH", "4C"], "player-2": ["5D", "6D"]})
    play(g, "player-0", ["AC"])
    assert "As" in g["president"]["notice"] and "carte(s)" not in g["president"]["notice"]
    play(g, "player-1", ["AH"])
    assert "As ou rien" in g["president"]["notice"]
    pass_turn(g, "player-2")
    assert "dit « Pas d'As »" in g["president"]["notice"]
    assert pr.view(g, "player-0")["pile"] is None or pr.view(g, "player-0")["pile"]["label"]


def test_hint_never_leaves_a_hand_of_only_twos():
    _, hint = hint_after({"player-0": ["4S", "3C"], "player-1": ["JC", "2D"], "player-2": ["6D", "8D", "9D"]}, ["4S"])
    assert hint == {"cards": ["2D"]}  # le 2 ferme le pli, puis le Valet sort proprement
    _, hint = hint_after({"player-0": ["KD", "KS", "3C"], "player-1": ["AC", "JK1", "2S", "2H"], "player-2": ["8D"]}, ["KD", "KS"])
    assert hint == {"cards": ["2S", "2H"]}
    # « As ou rien » : compléter avec l'As obligerait à rouvrir avec son dernier 2 (Dernier) : mieux vaut « Pas d'As ».
    g = state_with({"player-0": ["AC", "AD", "3C"], "player-1": ["AH", "4C"], "player-2": ["AS", "2H"]})
    play(g, "player-0", ["AC"]); play(g, "player-1", ["AH"])
    g["president"]["pile"]["family"] = 3
    assert pr.view(g, "player-2")["hint"] == {"pass": True, "last_two": True}  # « Pas d'As », le 2 servira plus tard


def test_hint_keeps_pairs_and_triples_when_a_single_card_passes():
    _, hint = hint_after({"player-0": ["3S", "3C"], "player-1": ["4C", "4D", "4H", "6S", "8S"], "player-2": ["6D", "8D", "9D"]}, ["3S"])
    assert hint == {"cards": ["6S"]}
    _, hint = hint_after({"player-0": ["6S", "6C", "3C"], "player-1": ["7C", "7D", "7H", "QC", "QH"], "player-2": ["8D"]}, ["6S", "6C"])
    assert hint == {"cards": ["QC", "QH"]}


def test_hint_does_not_waste_a_lone_joker_and_says_why_it_passes_on_a_last_two():
    g = state_with({"player-0": ["3C", "9C"], "player-1": ["3H", "4C"], "player-2": ["JK1", "8D", "9D"]})
    play(g, "player-0", ["3C"]); play(g, "player-1", ["3H"])  # « 3 ou rien », player-2 n'a qu'un joker
    assert pr.view(g, "player-2")["hint"] == {"pass": True, "joker": True}
    _, hint = hint_after({"player-0": ["KD", "3C"], "player-1": ["2S"], "player-2": ["8D"]}, ["KD"])
    assert hint == {"pass": True, "last_two": True}


def test_out_of_turn_the_missing_pair_is_framed_and_the_end_screen_explains_the_places():
    g = family_table()
    play(g, "player-0", ["JC", "JH"])  # au tour de player-1 ; player-2 a la paire qui manque
    assert pr.view(g, "player-2")["hint"] == {"cards": ["JD", "JS"], "out": True}
    assert pr.view(g, "player-0")["hint"] is None  # l'auteur ne complète pas sa propre paire
    play(g, "player-2", ["JD", "JS"])
    assert "hors tour" in g["president"]["notice"]
    g = state_with({"player-0": ["2C", "5D"], "player-1": ["4C"], "player-2": ["9D", "KD"]})
    play(g, "player-0", ["5D"]); pass_turn(g, "player-1"); pass_turn(g, "player-2")  # J0 rouvre avec son dernier 2
    play(g, "player-0", ["2C"])  # finit sur un 2 : en bas
    play(g, "player-1", ["4C"])  # Président
    assert g["phase"] == "end"
    rows = {r["name"]: r for r in pr.view(g, "player-1")["ranking"]}
    assert rows["J0"]["dunce"] and rows["J0"]["place"] == 3 and rows["J0"]["gain"] == 0
    assert rows["J1"]["gain"] == 2 and rows["J2"]["gain"] == 1 and not rows["J1"]["dunce"]


# ── Décision du 28.12 : un carré posé d'un coup ferme le pli, personne ne joue dessus ──
def test_a_square_played_at_once_closes_the_trick_and_its_author_reopens():
    g = state_with({"player-0": ["7C", "7D", "7H", "7S", "4C"], "player-1": ["QC", "QD", "QH", "QS", "5C"], "player-2": ["9D", "KD"]})
    play(g, "player-0", ["7C", "7D", "7H", "7S"])
    s = g["president"]
    assert s["pile"] is None and s["turn"] == "player-0" and s["closed"]["reason"] == "square"
    assert s["notice"] == "J0 ferme le pli avec un carré de 7 ! J0 ouvre le pli suivant."


def test_a_square_with_jokers_also_closes_and_on_the_last_cards_the_next_player_opens():
    g = state_with({"player-0": ["KC", "KD", "JK1", "JK2"], "player-1": ["QC", "5C"], "player-2": ["9D", "AD"]})
    play(g, "player-0", ["KC", "KD", "JK1", "JK2"])  # carré de Rois avec deux jokers, ses dernières cartes
    s = g["president"]
    assert s["pile"] is None and s["finished"] == ["player-0"] and s["turn"] == "player-1"


def test_out_of_turn_stays_only_for_the_pair_that_completes_a_family():
    g = state_with({"player-0": ["5C", "3C"], "player-1": ["8C", "4C"], "player-2": ["9C", "9D", "9H", "9S", "4D"]})
    play(g, "player-0", ["5C"])
    with pytest.raises(pr.PresidentError, match="pas ton tour"):
        play(g, "player-2", ["9C", "9D", "9H", "9S"])


# ── « Je me lève » (demande du 29.12) : un absent garde ses cartes et ne bloque jamais la table ──
def away(g, gid, on=True):
    games.set_away(g, gid, gid, on)
    games.settle_away(g)


def test_an_away_player_passes_by_himself_and_comes_back_with_his_cards():
    g = state_with({"player-0": ["5C", "9C"], "player-1": ["7H", "KC"], "player-2": ["8D", "QD"]})
    away(g, "player-1")
    play(g, "player-0", ["5C"]); games.settle_away(g)
    s = g["president"]
    assert s["turn"] == "player-2" and "player-1" in s["passed"] and s["notice"] == "J1 est absent·e : le jeu passe pour ce pli."
    assert s["hands"]["player-1"] == ["7H", "KC"]
    away(g, "player-1", False)
    play(g, "player-2", ["8D"])  # player-1 a passé ce pli : retour au prochain
    assert s["turn"] == "player-0"


def test_an_away_opener_hands_the_lead_and_an_away_player_under_that_value_or_nothing_stays_in():
    g = state_with({"player-0": ["5C"], "player-1": ["7H", "KC"], "player-2": ["8D"]}, turn="player-1")
    away(g, "player-1")
    assert g["president"]["turn"] == "player-2" and g["president"]["pile"] is None
    g = family_table()
    play(g, "player-0", ["7C"]); play(g, "player-1", ["7H"])
    away(g, "player-2")  # « 7 ou rien » : il ne le dit pas lui-même, la table continue
    s = g["president"]
    assert s["turn"] == "player-0" and not s["pile"]["locked"] and "player-2" not in s["passed"]


def test_everyone_away_waits_and_the_lead_can_seat_someone_down_but_not_a_player():
    g = state_with({"player-0": ["5C", "9C"], "player-1": ["7H", "KC"], "player-2": ["8D", "QD"]})
    for gid in ("player-0", "player-1", "player-2"):
        games.set_away(g, gid, gid, True)
    games.settle_away(g)  # personne pour jouer : rien ne tourne en boucle
    assert g["president"]["turn"] == "player-0"
    games.set_away(g, "player-0", "player-1", False)  # l'animateur
    with pytest.raises(games.GameError):
        games.set_away(g, "player-2", "player-1", True)  # un joueur ne lève pas un autre


def test_an_away_player_gives_his_lowest_cards_at_the_exchange():
    g = new_table(4)
    finish(g)
    games.start(g, random.Random(3))
    s = g["president"]
    assert g["phase"] == "exchange"
    high = next(gid for gid, job in s["exchange"].items() if not job["best"] and gid not in s["offered"])
    s["hands"][high] = ["JK1"] + [c for c in s["hands"][high] if c != "JK1"]  # main triée : le joker (= 3) en tête
    lowest = pr.exchange_hint(s["hands"][high], s["exchange"][high]["count"])
    assert "JK1" not in lowest  # relecture du 30.12 : un absent ne donne jamais son joker
    away(g, high)
    assert s["offered"].get(high) == lowest or g["phase"] == "play"


# ── Demande du 29.12 : passer en avance, comme au poker ; ce que chacun a fait ; temps de réflexion ──

def test_pass_ahead_fires_once_at_my_turn_and_stays_private():
    g = state_with({"player-0": ["7C", "3C"], "player-1": ["5C", "9H"], "player-2": ["4D", "8D"]})
    play(g, "player-0", ["7C"])
    pr.pass_ahead(g, "player-2", True)  # pas son tour : coché d'avance
    assert pr.view(g, "player-2")["ahead"] is True and pr.view(g, "player-1")["ahead"] is False
    assert pr.view(g, "player-1")["seats"][2].get("ahead") is None  # rien de visible chez les autres
    play(g, "player-1", ["9H"])  # le tour arrive à player-2 : il passe tout seul, une seule fois
    s = g["president"]
    assert "player-2" in s["passed"] and s["ahead"] == [] and "choisi d'avance" in s["notice"]
    assert s["turn"] == "player-0"
    did = {p["name"]: p["did"] for p in pr.view(g, "player-0")["seats"]}
    assert did["J2"]["kind"] == "pass" and did["J1"]["kind"] == "play" and did["J1"]["cards"][0]["id"] == "9H"


def test_pass_ahead_says_pas_de_under_ou_rien_and_dies_with_the_trick():
    g = state_with({"player-0": ["7C", "3C"], "player-1": ["7H", "9H"], "player-2": ["4D", "8D"]})
    play(g, "player-0", ["7C"])
    pr.pass_ahead(g, "player-2", True)
    play(g, "player-1", ["7H"])  # « 7 ou rien » : à player-2, son passe d'avance devient « Pas de 7 », il reste dans le pli
    s = g["president"]
    assert "player-2" not in s["passed"] and s["acts"]["player-2"]["kind"] == "lack" and s["turn"] == "player-0"
    g = state_with({"player-0": ["2C", "3C"], "player-1": ["5C", "9H"], "player-2": ["4D", "8D"]})
    play(g, "player-0", ["3C"])
    pr.pass_ahead(g, "player-2", True)
    play(g, "player-1", ["9H"])
    pass_turn(g, "player-2") if g["president"]["turn"] == "player-2" else None
    assert g["president"]["ahead"] == []


def test_pass_ahead_is_refused_on_my_turn_or_on_an_empty_table_and_can_be_undone():
    g = state_with({"player-0": ["7C", "3C"], "player-1": ["5C", "9H"], "player-2": ["4D", "8D"]})
    with pytest.raises(pr.PresidentError):
        pr.pass_ahead(g, "player-1", True)  # table vide : on ne passe pas pour ouvrir
    play(g, "player-0", ["3C"])
    with pytest.raises(pr.PresidentError):
        pr.pass_ahead(g, "player-1", True)  # c'est son tour
    pr.pass_ahead(g, "player-2", True)
    pr.pass_ahead(g, "player-2", False)
    play(g, "player-1", ["5C"])
    assert "player-2" not in g["president"]["passed"] and g["president"]["turn"] == "player-2"
    assert pr.view(g, "player-0")["turn_secs"] >= 0


def test_the_notice_speaks_to_the_reader_and_the_clock_restarts_on_a_new_trick():
    # relecture du 30.12 : « Tu poses un 3 » chez moi, « Léa pose un 3 » chez les autres ; un prénom proche n'est pas touché
    assert pr._mine("Léa pose un 3. 3 ou rien.", "Léa") == "Tu poses un 3. 3 ou rien."
    assert pr._mine("Alice n'a pas de 3 : Léa pose un 3 ou plus fort.", "Léa") == "Alice n'a pas de 3 : à toi, pose un 3 ou plus fort."
    assert pr._mine("Pli remporté par Léa. Léa ouvre le suivant.", "Léa") == "Pli remporté par toi. Tu ouvres le suivant."
    assert pr._mine("Léa passe (choisi d'avance) et attend le prochain pli.", "Léa") == "Tu passes (choisi d'avance) et attends le prochain pli."
    assert pr._mine("Léane pose un 3.", "Léa") == "Léane pose un 3."
    assert pr._mine("Léa ferme le pli avec un 2 ! Léa ouvre le pli suivant.", "Léa") == "Tu fermes le pli avec un 2 ! Tu ouvres le pli suivant."
    g = state_with({"player-0": ["7C", "3C"], "player-1": ["5C", "9H"], "player-2": ["4D", "8D"]})
    play(g, "player-0", ["3C"])
    me = next(p["name"] for p in g["players"] if p["id"] == "player-0")
    assert pr.view(g, "player-0")["notice"].startswith("Tu poses")
    assert pr.view(g, "player-1")["notice"].startswith(me)
    s = g["president"]
    s["turn_at"] -= 30
    s["trick"] += 1  # même joueur, nouveau pli (fermé par un 2) : le compteur repart de zéro
    pr._touch(s)
    assert pr.view(g, "player-0")["turn_secs"] < 2


def test_pass_ahead_through_the_api(monkeypatch, tmp_path):
    from app.party import PartyStore
    monkeypatch.setattr(main, "store", PartyStore(tmp_path / "session.json"))
    monkeypatch.setattr(main, "_game_creations", {})
    c = TestClient(main.app)
    host = "ahead-host-01"
    code = c.post("/api/games", json={"type": "room", "guest_id": host, "name": "Ludo"}).json()["code"]
    for i in range(2):
        c.post(f"/api/games/{code}", json={"action": "join", "guest_id": f"ahead-other-{i}", "name": f"J{i}"}).raise_for_status()
    child = c.post(f"/api/games/{code}", json={"action": "launch", "guest_id": host, "settings": {"type": "president"}}).json()["room_info"]["current"]["code"]
    url = f"/api/games/{child}"
    assert c.post(url, json={"action": "start", "guest_id": host}).status_code == 200
    g = main.store.session.games[child]
    s = g["president"]
    turn, others = s["turn"], [i for i in s["seats"] if i != s["turn"]]
    assert c.post(url, json={"action": "prahead", "guest_id": others[0], "guess": "on"}).status_code == 409  # table vide : refusé
    for _ in range(6):  # un 2 ou un joker ferme le pli (table vide, même joueur) : il rejoue jusqu'à laisser des cartes
        turn = s["turn"]
        view = c.get(url, params={"guest_id": turn}).json()["president"]
        c.post(url, json={"action": "prplay", "guest_id": turn, "values": view["hint"]["cards"], "guess": view["token"]})
        if s["pile"]:
            break
    waiting = next(i for i in s["seats"] if i not in (turn, s["turn"]))
    assert c.post(url, json={"action": "prahead", "guest_id": waiting, "guess": "on"}).status_code == 200
    assert c.get(url, params={"guest_id": waiting}).json()["president"]["ahead"] is True
    assert c.post(url, json={"action": "prahead", "guest_id": waiting, "guess": "off"}).status_code == 200
    assert c.get(url, params={"guest_id": waiting}).json()["president"]["ahead"] is False


# ── Relecture du 30.12 (version finale Cascade) ──

def test_pass_ahead_under_ou_rien_says_pas_de_then_really_passes_this_trick():
    """« Je passerai ce pli » : sous « 7 ou rien », « Pas de 7 » est dit pour lui et la case reste cochée ; au passage
    suivant du même pli, c'est un vrai passe."""
    g = state_with({"player-0": ["7C", "3C", "KC"], "player-1": ["7H", "9H", "AH"], "player-2": ["4D", "8D", "QD"]})
    play(g, "player-0", ["7C"])
    pr.pass_ahead(g, "player-2", True)
    play(g, "player-1", ["7H"])  # « 7 ou rien » pour player-2
    s = g["president"]
    assert s["acts"]["player-2"]["kind"] == "lack" and "player-2" not in s["passed"] and s["ahead"] == ["player-2"]
    assert pr.view(g, "player-2")["notice"].startswith("Tu dis « Pas de 7 »")
    play(g, "player-0", ["KC"]); play(g, "player-1", ["AH"])  # le tour revient à player-2 : vrai passe
    assert "player-2" in s["passed"] and s["ahead"] == []


def test_a_new_chance_to_complete_the_family_cancels_pass_ahead():
    g = state_with({"player-0": ["5C", "5D", "3C"], "player-1": ["7C", "7D", "9H"], "player-2": ["6C", "AD", "QD"],
                    "player-3": ["7H", "7S", "4D"]}, turn="player-0")
    play(g, "player-0", ["5C", "5D"])
    pr.pass_ahead(g, "player-3", True)
    play(g, "player-1", ["7C", "7D"])  # player-3 a les deux autres 7 : son « Passer » d'avance tombe
    s = g["president"]
    assert s["ahead"] == [] and pr.view(g, "player-3")["hint"] == {"cards": ["7H", "7S"], "out": True}
    pass_turn(g, "player-2")
    assert "player-3" not in s["passed"]  # il n'a pas passé tout seul sans l'avoir vue


def test_one_never_completes_his_own_pair_out_of_turn():
    g = state_with({"player-0": ["7C", "7D", "7H", "7S", "3C"], "player-1": ["8C", "9H"], "player-2": ["4D", "8D"]})
    play(g, "player-0", ["7C", "7D"])
    with pytest.raises(pr.PresidentError):
        play(g, "player-0", ["7H", "7S"])  # hors tour, sur son propre coup


def test_homonyms_never_read_you_for_the_other_one():
    g = state_with({"player-0": ["7C", "3C"], "player-1": ["5C", "9H"], "player-2": ["4D", "8D"]})
    for p in g["players"][:2]:
        p["name"] = "Léa"
    play(g, "player-0", ["3C"])
    assert not pr.view(g, "player-1")["notice"].startswith("Tu")
    g["players"][1]["name"] = "Léa Paul"
    assert not pr.view(g, "player-0")["notice"].startswith("Tu")  # « Léa » et « Léa Paul » : 3e personne


def test_the_thinking_clock_stops_during_a_pause():
    import time
    g = state_with({"player-0": ["7C", "3C"], "player-1": ["5C", "9H"], "player-2": ["4D", "8D"]})
    play(g, "player-0", ["3C"])
    g["president"]["turn_at"] = time.time() - 30
    g["paused"] = {"at": time.time() - 20, "by": "J0"}
    assert pr.view(g, "player-0")["turn_secs"] == 10


def test_pass_ahead_of_another_player_never_refuses_my_play_nor_the_skip():
    """Relecture n°2 du 30.12 : « Passer en avance » (réglage privé) changeait le jeton de la table : le coup d'un autre
    joueur (« La table a changé ») et le saut de l'animateur (« ce tour est déjà passé ») étaient refusés à tort."""
    g = state_with({"player-0": ["5C", "3C"], "player-1": ["7C", "9H"], "player-2": ["4D", "8D"], "player-3": ["6D", "KD"]})
    play(g, "player-0", ["5C"])
    token = pr.view(g, "player-1")["token"]  # J1 lit la table et choisit son 7
    pr.pass_ahead(g, "player-3", True)
    pr.pass_ahead(g, "player-3", False)
    pr.pass_ahead(g, "player-3", True)
    pr.play(g, "player-1", ["7C"], token)  # accepté
    token = pr.view(g, "player-0")["token"]  # l'animateur ouvre la confirmation du saut de J2
    pr.pass_ahead(g, "player-0", True)
    pr.skip_turn(g, token)  # accepté : le tour n'a pas changé
    s = g["president"]
    # J2 sauté, J3 puis J0 passent d'avance : personne n'a battu le 7, J1 ramasse et rouvre.
    assert s["pile"] is None and s["turn"] == "player-1" and s["closed"]["by"] == "player-1"


def test_pass_ahead_waits_during_a_pause_and_leaves_at_the_resume():
    """Pendant une pause, un départ ne fait partir aucun « Passer en avance » et le compteur ne devient pas négatif ;
    à la reprise (sans aucun absent), le passe choisi d'avance part."""
    import time
    g = state_with({"player-0": ["5C", "3C"], "player-1": ["7C", "9H"], "player-2": ["4D", "8D"], "player-3": ["6D", "KD"]})
    play(g, "player-0", ["5C"])
    pr.pass_ahead(g, "player-2", True)
    games.pause_game(g, "player-0")
    g["paused"]["at"] -= 30
    games.leave(g, "player-1")  # J1 (dont c'est le tour) quitte pendant la pause
    s = g["president"]
    assert s["turn"] == "player-2" and "player-2" not in s["passed"] and "player-2" in s["ahead"]
    assert pr.view(g, "player-0")["turn_secs"] == 0
    games.resume_game(g)
    assert "player-2" in s["passed"] and s["turn"] == "player-3"
    assert 0 <= pr.view(g, "player-0")["turn_secs"] <= 1 and s["turn_at"] <= time.time() + 1


def test_the_thinking_clock_runs_from_the_first_turn_of_the_first_deal():
    g = new_table(4)
    s = g["president"]
    assert g["phase"] == "play" and s["turn_of"] == [s["turn"], s["trick"]] and s["turn_at"]
    s["turn_at"] -= 14
    assert pr.view(g, "player-0")["turn_secs"] >= 14


def test_opening_with_only_twos_tells_the_truth():
    g = state_with({"player-0": ["2C", "2D"], "player-1": ["9H"], "player-2": ["8D"]})
    assert pr.view(g, "player-0")["hint"] == {"cards": ["2C", "2D"], "open": True, "stuck": True}
    g = state_with({"player-0": ["2C", "JK1"], "player-1": ["9H"], "player-2": ["8D"]})  # 2 puis joker seul : permis
    assert pr.view(g, "player-0")["hint"] == {"cards": ["2C"], "open": True, "twos": True}

"""Poker : moteur (mises, pots, bouton, départs, temps, actions d'avance) et branchement serveur (actions, erreurs,
porte de l'app, salle de jeux, reprise par prénom fermée, verrou). SPEC poker § 6, § 10, § 16, § 18.2 et § 18.5."""
import random
import threading
import time

import pytest
from fastapi.testclient import TestClient

from app import games, main, poker
from tests.poker_kit import Clock, gid, invariants, make, play, private_ok


@pytest.fixture
def clock(monkeypatch):
    return Clock(monkeypatch)


def heads_up_dealer_first(g):
    poker.RNG.choice = lambda seq: seq[0]  # 1re donne : D sur la 1re place servie


def positions(g):
    s = g["poker"]
    return [poker._gid_at(s, s[k]) for k in ("button", "sb_seat", "bb_seat")]


# ───────── mises ─────────
def test_presets_after_the_flop_follow_the_pot(clock):
    g = make(3, size=3, start=False)
    heads_up_dealer_first(g)
    games.start(g)
    s = g["poker"]
    d, sb, bb = positions(g)
    play(g, d, "bet", 30)
    play(g, sb, "call")
    play(g, bb, "call")
    clock(2)
    poker.tick(g)
    assert s["street"] == "flop" and poker._gid_at(s, poker._seat_of(s, s["to_act"])) == sb
    play(g, sb, "bet", 60)
    me = poker.view(g, bb)["me"]
    assert me["to_call"] == 60 and me["min_to"] == 120 and me["max_to"] == 970
    assert [p["to"] for p in me["presets"]] == [120, 165, 220, 270, 970]
    assert me["presets"][-1] == {"label": "Tapis", "to": 970, "allin": True}
    assert me["advice"]["short"] == "Pot : 1 fois sur 3 suffit"  # 60 / 210 : vers le bas
    with pytest.raises(poker.PokerError, match="Relance au moins à 120"):
        play(g, bb, "bet", 100)
    with pytest.raises(poker.PokerError, match="Mise par 5"):
        play(g, bb, "bet", 123)
    with pytest.raises(poker.PokerError, match="Tu n'as que 970"):
        play(g, bb, "bet", 2000)
    with pytest.raises(poker.PokerError, match="Il y a 60 à suivre"):
        play(g, bb, "check")
    invariants(g)


def test_side_pots_uncalled_bet_and_odd_unit():
    s = {"hand_commit": {"A": 50, "B": 150, "C": 300, "D": 100}, "folded": ["D"], "dealt": ["A", "B", "C", "D"],
         "people": {x: {"stack": 0} for x in "ABCD"}, "allin": ["A", "B"], "seats": [{"gid": x} for x in "ABCD"],
         "log": [], "seq": 0}
    poker._uncalled(s)
    assert s["people"]["C"]["stack"] == 150  # mise non suivie rendue
    pots = poker._collect_pots(s)
    assert [(p["amount"], p["eligible"]) for p in pots] == [(200, ["A", "B", "C"]), (250, ["B", "C"])]


def test_short_big_blind_all_in_asks_nothing_of_the_small_blind(clock):
    g = make(2, size=2, start=False, blinds="25/50")
    heads_up_dealer_first(g)
    s = g["poker"]
    s["people"][gid(1)].update(stack=15, given=15)
    games.start(g)
    assert positions(g) == [gid(0), gid(0), gid(1)]
    assert s["to_act"] is None and s["due"]["kind"] == "runout"  # rien demandé à la PB
    assert s["people"][gid(0)]["stack"] == s["start_stack"] - 15  # 10 rendus : mise non suivie
    for _ in range(4):
        clock(3)  # chaque carte du déroulé à tapis prend son temps (SPEC-v3 § 5.2)
        poker.tick(g)
    assert s["street"] == "between" and len(s["board"]) == 5
    invariants(g)


def test_incomplete_all_in_does_not_reopen_the_betting(clock):
    g = make(3, size=3, start=False, blinds="25/50")
    heads_up_dealer_first(g)
    s = g["poker"]
    games.start(g)
    d, sb, bb = positions(g)
    cut = s["people"][sb]["stack"] - 115
    s["people"][sb].update(stack=115, given=s["people"][sb]["given"] - cut)  # PB : 25 posés + 115
    play(g, d, "bet", 100)          # relance complète (+50)
    play(g, sb, "bet", 140)         # tapis court : +40 < 50
    play(g, bb, "call")
    me = poker.view(g, d)["me"]
    assert me["my_turn"] and not me["can_raise"] and me["raise_why"] == "incomplete"
    invariants(g)


# ───────── bouton ─────────
def test_heads_up_dealer_is_small_blind_and_blinds_alternate(clock):
    g = make(2, size=2)
    s = g["poker"]
    seen = []
    for _ in range(10):
        d, sb, bb = positions(g)
        assert d == sb != bb
        seen.append(bb)
        play(g, s["to_act"], "fold")
        clock(10)  # pause de fin de main : 7 s au moins avec les aides
        poker.tick(g)
    assert all(a != b for a, b in zip(seen, seen[1:]))


def test_dead_small_blind_when_the_big_blind_leaves(clock):
    g = make(5, size=5)
    s = g["poker"]
    d, sb, bb = positions(g)
    while s["street"] != "between":
        play(g, s["to_act"], "fold")
    games.leave(g, bb)
    clock(10)
    poker.tick(g)
    assert s["dead_sb"] and s["sb_seat"] is not None and poker._gid_at(s, s["sb_seat"]) is None
    invariants(g)


def test_newcomer_on_the_dead_button_waits_for_the_button(clock):
    g = make(5, size=6)
    s = g["poker"]
    while s["street"] != "between":
        play(g, s["to_act"], "fold")
    old_sb = s["sb_seat"]
    games.leave(g, poker._gid_at(s, old_sb))
    clock(0.1)
    games.join(g, gid(9), "Neuf")
    poker.sit(g, gid(9), old_sb if poker._gid_at(s, old_sb) is None else next(
        i for i, x in enumerate(s["seats"]) if not x["gid"]), "post")
    clock(5)
    poker.tick(g)
    seat = poker._seat_of(s, gid(9))
    assert seat not in (s["button"], s["sb_seat"]) or gid(9) not in s["dealt"]  # jamais servi au D ni à la PB


# ───────── départs, absents ─────────
def test_leaving_all_in_plays_the_hand_out_and_keeps_the_stack(clock):
    g = make(3, size=3)
    s = g["poker"]
    first = s["to_act"]
    play(g, first, "bet", s["people"][first]["stack"] + poker._sc(s, first))
    games.leave(g, first)
    assert s["people"][first]["leaving"] and first in s["dealt"]
    while s["street"] not in ("between",):
        if s["to_act"]:
            play(g, s["to_act"], "call" if poker.to_call(s, s["to_act"]) else "check")
        else:
            clock(2)
            poker.tick(g)
    invariants(g)
    kept = s["people"][first]["stack"]
    clock(10)
    poker.tick(g)
    assert poker._seat_of(s, first) is None and s["people"][first]["status"] == "out"
    games.join(g, first, "P1")
    assert poker.view(g, first)["me"]["can_sit"]
    poker.sit(g, first, poker._seat_of(s, None) if False else next(i for i, x in enumerate(s["seats"]) if not x["gid"]))
    assert s["people"][first]["stack"] == kept  # jamais un tapis neuf


def test_leaving_not_all_in_folds_only_when_the_turn_comes(clock):
    g = make(4, size=4)
    s = g["poker"]
    order = [x for x in s["dealt"]]
    later = next(x for x in order if x != s["to_act"] and x != poker._gid_at(s, s["bb_seat"]))
    games.leave(g, later)
    assert later not in s["folded"]  # rien de visible hors tour
    while s["to_act"] and s["to_act"] != later and later not in s["folded"]:
        play(g, s["to_act"], "call" if poker.to_call(s, s["to_act"]) else "check")
    assert later in s["folded"]
    assert any(e["k"] == "fold" and e.get("by") == "leave" for e in s["log"])


def test_poker_leave_never_raises():
    g = make(3, size=3)
    poker.leave(g, "unknown-000000000000")
    g2 = {"type": "poker", "players": []}
    poker.leave(g2, gid(1))


def test_away_player_who_acts_first_is_played_by_the_reading_alone(clock):
    g = make(3, size=3)
    s = g["poker"]
    first = s["to_act"]
    games.player(g, first)["away"] = True
    assert poker.tick(g)
    assert s["to_act"] != first and first in s["folded"] + list(s["acted"])


def test_offline_player_is_played_after_30s_then_stood_up(clock):
    g = make(3, size=3)
    s = g["poker"]
    first = s["to_act"]
    online = lambda x: x != first
    clock(20)
    assert not poker.tick(g, online)
    clock(11)
    assert poker.tick(g, online)
    assert first in s["folded"] and games.is_away(g, first) and first in s["stood"]


def test_clock_by_a_player_after_60s_then_fold(clock):
    g = make(3, size=3)
    s = g["poker"]
    first = s["to_act"]
    other = next(x for x in s["dealt"] if x != first)
    with pytest.raises(poker.PokerError):
        poker.clock(g, other)
    clock(61)
    poker.clock(g, other)
    assert poker.view(g, other)["turn"]["clock"] == {"secs_left": 30.0}
    clock(31)
    poker.tick(g)
    assert first in s["folded"]


def test_skip_needs_30s_and_only_starts_the_clock(clock):
    g = make(3, size=3)
    s = g["poker"]
    host, first = gid(0), s["to_act"]
    if first == host:
        play(g, first, "call")
        first = s["to_act"]
    with pytest.raises(poker.PokerError):
        poker.skip(g, host, "", poker._token(s))
    clock(31)
    poker.skip(g, host, "away", poker._token(s))
    assert first not in s["folded"] and s["clock"]
    clock(31)
    poker.tick(g)
    assert first in s["folded"] and games.is_away(g, first)


# ───────── actions d'avance, jeton ─────────
def test_ahead_check_fold_fires_and_call_drops_on_a_raise(clock):
    g = make(4, size=4)
    s = g["poker"]
    first = s["to_act"]
    later = [x for x in s["dealt"] if x != first]
    a, b = later[0], later[-1]  # la PB (5 à suivre) et un autre
    poker.ahead(g, a, "call", poker.to_call(s, a), poker._token(s))
    blob = poker.view(g, b)
    poker.ahead(g, a, "off", 0, poker._token(s))
    assert poker.view(g, b)["seats"] == blob["seats"]  # les autres ne voient aucune case
    poker.ahead(g, a, "call", poker.to_call(s, a), poker._token(s))
    play(g, first, "bet", 40)
    assert a not in s["ahead"] and poker.view(g, a)["me"]["ahead_dropped"]


def test_a_spectator_sitting_down_does_not_stale_my_token(clock):
    g = make(3, size=4)
    s = g["poker"]
    tok = poker._token(s)
    games.join(g, gid(7), "Spect")
    poker.sit(g, gid(7), next(i for i, x in enumerate(s["seats"]) if not x["gid"]))
    assert poker._token(s) == tok
    poker.act(g, s["to_act"], "call", tok)
    with pytest.raises(poker.Stale):
        poker.act(g, s["to_act"], "call", tok)


def test_rebuy_during_a_hand_waits_for_the_next_deal(clock):
    g = make(2, size=2)
    s = g["poker"]
    p = s["dealt"][0]
    s["people"][p]["stack"] -= 600
    s["people"][p]["given"] -= 600
    poker.rebuy(g, p)
    assert s["people"][p]["rebuy_pending"]
    while s["street"] != "between":
        play(g, s["to_act"], "fold")
    clock(10)
    poker.tick(g)
    assert s["people"][p]["rebuys"] == 1 and s["people"][p]["stack"] + poker._sc(s, p) == s["start_stack"]
    invariants(g)


def test_pause_shifts_every_deadline(clock):
    g = make(3, size=3)
    s = g["poker"]
    while s["to_act"]:
        play(g, s["to_act"], "call" if poker.to_call(s, s["to_act"]) else "check")
    at = s["due"]["at"]
    games.pause_game(g, gid(0))
    clock(100)
    games.resume_game(g)
    assert s["due"]["at"] == at + 100


def test_restart_keeps_the_log_sequence(clock):
    g = make(3, size=3)
    seq = g["poker"]["seq"]
    poker.finish(g)
    games.restart(g)
    assert g["phase"] == "lobby" and g["poker"]["seq"] == seq and g["poker"]["hand_no"] == 0


def test_finish_in_the_middle_returns_the_bets_and_ranks(clock):
    g = make(3, size=3)
    s = g["poker"]
    play(g, s["to_act"], "bet", 100)
    poker.finish(g)
    assert g["phase"] == "end" and all(p["stack"] == s["start_stack"] for p in s["people"].values())
    v = poker.view(g, gid(1))
    assert {r["place"] for r in v["ranking"]} == {1}


def test_no_sips_and_no_money_settings():
    g = make(2, start=False)
    assert g["options"]["sips"] == 0
    for bad in ({"sips": 2}, {"price": 5}, {"buy_in": 10}):
        with pytest.raises(poker.PokerError):
            poker.configure(g, bad)


def test_tournament_quit_is_an_abandon_chips_leave_the_game(clock):
    g = make(4, size=4, start=False, format="tournoi")
    games.start(g)
    s = g["poker"]
    while s["street"] != "between":
        play(g, s["to_act"], "fold")
    q = s["dealt"][0]
    stack = s["people"][q]["stack"]
    games.leave(g, q)
    assert s["removed"] == stack and s["people"][q]["quit"]
    invariants(g)


def test_view_is_fast(clock):
    g = make(9, size=9)
    for i in range(9, 30):
        games.join(g, gid(i), f"S{i}")
    t = time.perf_counter()
    for _ in range(200):
        poker.view(g, gid(3))
    per = (time.perf_counter() - t) / 200
    assert per < 0.005, per  # budget 1 ms ; marge pour une machine partagée


def test_private_view_for_every_kind_of_reader(clock):
    g = make(5, size=6)
    games.join(g, gid(8), "Spect")
    s = g["poker"]
    for _ in range(40):
        for r in [p["id"] for p in g["players"]] + [""]:
            private_ok(g, r)
        if s["to_act"]:
            play(g, s["to_act"], random.choice(["call", "fold"]) if poker.to_call(s, s["to_act"]) else "check")
        else:
            clock(3)
            poker.tick(g)
    assert poker.view(g, "")["me"] is None


# ───────── serveur ─────────
@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "_game_creations", {})
    monkeypatch.setattr(main.store.session, "games", {})
    with TestClient(main.app) as c:
        yield c


def new_table(c, n=3):
    code = c.post("/api/games", json={"type": "poker", "guest_id": gid(0), "name": "P0"}).json()["code"]
    for i in range(1, n):
        c.post(f"/api/games/{code}", json={"guest_id": gid(i), "action": "join", "name": f"P{i}"})
    for i in range(n):
        r = c.post(f"/api/games/{code}", json={"guest_id": gid(i), "action": "pksit", "amount": i})
        assert r.status_code == 200, r.text
    return code


def test_api_actions_errors_and_no_store(client):
    code = new_table(client)
    r = client.post(f"/api/games/{code}", json={"guest_id": gid(0), "action": "start"})
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    v = r.json()
    assert v["mode"] == "Texas Hold'em · Partie libre" and v["round"] == 1
    g = main.store.session.games[code]
    s = g["poker"]
    me = s["to_act"]
    bad = client.post(f"/api/games/{code}", json={"guest_id": me, "action": "pkcall", "guess": "00:0"})
    assert bad.status_code == 409 and bad.json()["detail"] == {"message": "La table a changé", "code": "stale"}
    r = client.post(f"/api/games/{code}", json={"guest_id": me, "action": "pkbet", "amount": 15, "guess": poker._token(s)})
    assert r.status_code == 409 and "Relance au moins" in r.json()["detail"]
    for a in ("next", "addguest", "bet", "prplay"):
        assert client.post(f"/api/games/{code}", json={"guest_id": gid(0), "action": a}).status_code == 400
    assert client.post(f"/api/games/{code}", json={"guest_id": gid(1), "action": "pkset",
                                                    "settings": {"size": 9}}).status_code == 403
    got = client.get(f"/api/games/{code}?guest_id={gid(1)}")
    assert got.headers["cache-control"] == "no-store" and "poker" in got.json()


def test_sit_needs_an_explicit_seat(client):
    code = client.post("/api/games", json={"type": "poker", "guest_id": gid(0), "name": "P0"}).json()["code"]
    r = client.post(f"/api/games/{code}", json={"guest_id": gid(0), "action": "pksit"})
    assert r.status_code == 409 and r.json()["detail"] == "Choisis une place"
    r = client.post(f"/api/games/{code}", json={"guest_id": gid(0), "action": "pksit", "amount": 0})
    assert r.json()["poker"]["me"]["seat"] == 0


def test_poker_actions_are_refused_in_other_games(client):
    code = client.post("/api/games", json={"type": "likely", "guest_id": gid(0), "name": "P0"}).json()["code"]
    assert client.post(f"/api/games/{code}", json={"guest_id": gid(0), "action": "pksit", "amount": 0}).status_code == 400


def test_the_store_app_cannot_create_a_poker_table(client):
    ua = "Mozilla/5.0 (iPhone) AppleWebKit/605.1.15 PartyApp-iOS/1.0.0 PartyStore"
    r = TestClient(main.app, headers={"User-Agent": ua}).post(
        "/api/games", json={"type": "poker", "guest_id": gid(0), "name": "Léa", "terms": True})
    assert r.status_code in (403, 404)


def test_a_namesake_never_takes_a_poker_seat(client, monkeypatch):
    code = new_table(client)
    client.post(f"/api/games/{code}", json={"guest_id": gid(0), "action": "start"})
    monkeypatch.setattr(main, "is_online", lambda g, x: False)
    twin = "guest-twin00000000001"
    client.post(f"/api/games/{code}", json={"guest_id": twin, "action": "join", "name": "P1"})
    g = main.store.session.games[code]
    assert twin not in (g.get("aliases") or {}) and games.player(g, twin)
    v = client.get(f"/api/games/{code}?guest_id={twin}&name=P1").json()
    assert v["poker"]["me"]["seat"] is None and "hole" not in v["poker"]["me"]


def test_room_launch_seats_everyone_and_end_returns_bets_and_points(client):
    room = client.post("/api/games", json={"type": "room", "guest_id": gid(0), "name": "P0"}).json()["code"]
    for i in range(1, 4):
        client.post(f"/api/games/{room}", json={"guest_id": gid(i), "action": "join", "name": f"P{i}"})
    r = client.post(f"/api/games/{room}", json={"guest_id": gid(0), "action": "launch", "settings": {"type": "poker"}})
    assert r.status_code == 200, r.text
    code = main.store.session.games[room]["current"]
    g = main.store.session.games[code]
    s = g["poker"]
    assert s["size"] == 5 and len([x for x in s["seats"] if x["gid"]]) == 4 and g["phase"] == "lobby"
    client.post(f"/api/games/{code}", json={"guest_id": gid(0), "action": "start"})
    p = s["to_act"]
    client.post(f"/api/games/{code}", json={"guest_id": p, "action": "pkbet", "amount": 50, "guess": poker._token(s)})
    for x in range(1, 4):
        assert client.post(f"/api/games/{room}", json={"guest_id": gid(x), "action": "away"}).status_code == 200
    client.post(f"/api/games/{code}", json={"guest_id": gid(3), "action": "leave"})
    assert client.post(f"/api/games/{code}", json={"guest_id": gid(0), "action": "end"}).status_code == 200
    assert code not in main.store.session.games
    assert main.store.session.games[room]["rhistory"][-1]["type"] == "poker"


def test_twenty_simultaneous_reads_deal_the_flop_once(client, monkeypatch):
    code = new_table(client)
    client.post(f"/api/games/{code}", json={"guest_id": gid(0), "action": "start"})
    g = main.store.session.games[code]
    s = g["poker"]
    while s["to_act"]:
        p = s["to_act"]
        client.post(f"/api/games/{code}", json={"guest_id": p, "action": "pkcall" if poker.to_call(s, p) else "pkcheck",
                                                "guess": poker._token(s)})
    s["due"]["at"] = time.time() - 1
    errors = []

    def read(i):
        try:
            client.get(f"/api/games/{code}?guest_id={gid(i % 3)}")
        except Exception as e:  # pragma: no cover
            errors.append(e)
    threads = [threading.Thread(target=read, args=(i,)) for i in range(20)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors and len(s["board"]) == 3
    assert sum(1 for e in s["log"] if e["k"] == "board") == 1


# ───────── contrat de la vue (clés relevées dans vue-v2/mine.json du 30.12) ─────────
TOP = {'bb_seat', 'bets', 'board', 'button', 'current_bet', 'dead_button', 'dead_sb', 'due_in', 'hand_no', 'lobby', 'log', 'me',
       'next_in', 'next_ok', 'notice', 'pot_total', 'pots', 'ranking', 'registration_open', 'results', 'sb_seat', 'seats', 'seq', 'spectators', 'street',
       'table', 'to_act', 'token', 'turn', 'waitlist'}
ME = {'advice', 'ahead', 'ahead_done', 'ahead_dropped', 'ahead_options', 'attachable', 'call', 'can_check', 'can_clock',
      'can_raise', 'can_rebuy', 'can_show', 'can_sit', 'can_skip', 'can_wait', 'discard', 'hole', 'made', 'max_to', 'min_to',
      'my_turn', 'net', 'offer', 'presets', 'raise_why', 'rebuy_pending', 'rebuys_left', 'return_choice', 'seat',
      'stand_after', 'status', 'to_call', 'waitlist_rank'}
SPECT = {'seat', 'status', 'waitlist_rank', 'offer', 'can_sit', 'can_wait'}
TABLE = {'bank', 'blinds', 'burn', 'confirm_allin', 'discard_at', 'entry', 'format', 'help', 'help_next', 'last_round',
         'late_levels', 'level', 'limit', 'next', 'open_showdown', 'random_seats', 'rebuy_below', 'rebuy_max',
         'room_size', 'size', 'speed', 'start_stack', 'structure', 'think', 'unit', 'variant', 'variant_label'}
SEAT = {'allin', 'away', 'bet', 'blind', 'button', 'cards', 'did', 'folded', 'leaving', 'me', 'name', 'online', 'pid',
        'rebuys', 'seat', 'shown', 'stack', 'status', 'turn'}


def test_view_matches_the_contract_keys(clock):
    g = make(3, size=4)
    games.join(g, gid(5), "Spect")
    s = g["poker"]
    v = poker.view(g, s["to_act"])
    assert v["registration_open"] is True
    assert set(v) == TOP and set(v["me"]) == ME and set(v["table"]) == TABLE
    assert set(v["turn"]) == {'bank_left', 'clock', 'limit', 'seat', 'secs'}
    assert all(set(x) == SEAT for x in v["seats"] if "pid" in x)
    assert all(set(x) == {"seat", "empty", "joins", "offered"} and set(x["joins"]) == {"post", "wait"} for x in v["seats"] if "pid" not in x)
    assert set(poker.view(g, gid(5))["me"]) == SPECT and poker.view(g, "")["me"] is None
    tok = v["token"].split(":")
    assert len(tok[0]) == 8 and tok[1].isdigit()


def test_a_mucked_hand_never_shows_in_the_why_of_the_results(clock):
    g = make(3, size=3, start=False)
    heads_up_dealer_first(g)
    games.start(g)
    s = g["poker"]
    order = poker._order_from(s, s["button"], list(s["dealt"]))
    hands = {order[0]: ["AS", "AD"], order[1]: ["2C", "7D"], order[2]: ["KS", "KD"]}
    for x, h in hands.items():
        s["hole"][x] = h
    s["deck"] = [c for c in s["deck"] if c not in sum(hands.values(), [])][:20] + ["4C", "8H", "9S", "JD", "QC", "3H", "5D", "6C"]
    while s["street"] not in ("between",):
        if s["to_act"]:
            play(g, s["to_act"], "call" if poker.to_call(s, s["to_act"]) else "check")
        else:
            clock(2)
            poker.tick(g)
    res = s["results"]
    shown_seats = {x["seat"] for x in res["shown"]}
    assert poker._seat_of(s, order[1]) in res["mucked"] or poker._seat_of(s, order[1]) in shown_seats
    for pot in res["pots"]:
        if pot["why"]:
            assert pot["why"]["lose"] != "7"  # la carte haute du 2-7 jeté ne sort jamais


def test_a_namesake_through_the_room_never_sees_a_poker_hand(client, monkeypatch):
    room = client.post("/api/games", json={"type": "room", "guest_id": gid(0), "name": "P0"}).json()["code"]
    for i in range(1, 3):
        client.post(f"/api/games/{room}", json={"guest_id": gid(i), "action": "join", "name": f"P{i}"})
    client.post(f"/api/games/{room}", json={"guest_id": gid(0), "action": "launch", "settings": {"type": "poker"}})
    code = main.store.session.games[room]["current"]
    client.post(f"/api/games/{code}", json={"guest_id": gid(0), "action": "start"})
    monkeypatch.setattr(main, "is_online", lambda g, x: False)
    twin = "guest-twin00000000002"
    client.post(f"/api/games/{room}", json={"guest_id": twin, "action": "join", "name": "P1"})
    child = main.store.session.games[code]
    assert twin not in (child.get("aliases") or {})
    for path in (f"/api/games/{room}?guest_id={twin}&name=P1", f"/api/games/{code}?guest_id={twin}&name=P1"):
        v = client.get(path).json()
        blob = str(v)
        assert not any(c in blob for c in child["poker"]["hole"].get(gid(1), [])) or "hole" not in blob
        if "poker" in v:
            assert v["poker"]["me"]["seat"] is None

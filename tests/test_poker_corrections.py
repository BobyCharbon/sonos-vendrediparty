"""Poker : corrections des relectures du 30.12 (règles, moteur, sécurité, conformité) côté serveur.

Tournoi jamais figé, changement de place sans échapper à la PB, « start » / « Rejouer » jamais en pleine partie, pas de
rattachement d'une personne présente, levé / exclu / banni par l'animateur à la fin de la main seulement, homonyme de
la salle sans effet sur le poker, « absent » marqué par l'animateur seulement quand c'est lui, pas de faux 🏆."""
import pytest
from fastapi.testclient import TestClient

from app import games, main, poker
from tests.poker_kit import Clock, gid, invariants, make, play


@pytest.fixture
def clock(monkeypatch):
    return Clock(monkeypatch)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "_game_creations", {})
    monkeypatch.setattr(main.store.session, "games", {})
    with TestClient(main.app) as c:
        yield c


def shove(g):
    """Joue la main : la parole va à tapis, les autres suivent (quelqu'un finit à zéro)."""
    s = g["poker"]
    while s["street"] not in ("between", "idle") and g["phase"] == "play":
        p = s["to_act"]
        if not p:
            poker.tick(g)
            s["due"] and s["due"].update(at=0)
            continue
        me = poker.view(g, p)["me"]
        if me["can_raise"]:
            play(g, p, "bet", me["max_to"])
        else:
            play(g, p, "call" if poker.to_call(s, p) else "check")


def busted_hand(g):
    for _ in range(30):
        shove(g)
        s = g["poker"]
        zero = [x for x in s["dealt"] if s["people"][x]["stack"] == 0]
        if zero:
            return zero[0]
        s["next_at"] = 0
        poker.tick(g)
    raise AssertionError("personne à zéro")


# ───────── tournoi jamais figé ─────────
def test_tournament_without_reentry_ends_once_the_offer_is_over(clock):
    g = make(2, format="tournoi")
    loser = busted_hand(g)
    assert g["phase"] == "play" and g["poker"]["people"][loser]["status"] == "broke"
    clock(10)
    poker.tick(g)
    assert g["phase"] == "play"  # la re-entrée est encore possible
    clock(25)
    poker.tick(g)
    assert g["phase"] == "end" and g["poker"]["people"][loser]["status"] == "busted"
    assert g["winner"] and g["poker"]["ranking"][0]["place"] == 1


def test_tournament_reentry_in_time_keeps_playing(clock):
    g = make(2, format="tournoi")
    loser = busted_hand(g)
    clock(5)
    poker.rebuy(g, loser)
    clock(10)
    poker.tick(g)
    assert g["phase"] == "play" and g["poker"]["street"] not in ("between", "idle")
    invariants(g)


def test_tournament_ends_at_once_when_the_last_opponent_leaves(clock):
    g = make(3, format="tournoi")
    s = g["poker"]
    while s["street"] != "between":
        play(g, s["to_act"], "fold" if poker.to_call(s, s["to_act"]) else "check")
    for x in [p["id"] for p in g["players"]][1:]:
        games.leave(g, x)
    clock(1)
    poker.tick(g)
    assert g["phase"] == "end"


def test_reentry_deadline_is_shifted_by_a_pause(clock):
    g = make(2, format="tournoi")
    busted_hand(g)
    games.pause_game(g, gid(0))
    clock(3600)
    games.resume_game(g)
    clock(10)
    poker.tick(g)
    assert g["phase"] == "play"
    clock(30)
    poker.tick(g)
    assert g["phase"] == "end"


def test_standing_up_in_the_lobby_leaves_no_chips_alive(clock):
    g = make(3, format="tournoi", start=False, rebuy_max=0)
    poker.stand(g, gid(2))
    assert gid(2) not in g["poker"]["people"]


# ───────── places ─────────
def test_moving_right_after_the_big_blind_never_skips_the_small_blind(clock):
    g = make(4, size=9)
    s = g["poker"]
    dan = None
    for _ in range(12):
        while s["street"] != "between":
            play(g, s["to_act"], "fold" if poker.to_call(s, s["to_act"]) else "check")
        bb = poker._gid_at(s, s["bb_seat"])
        nxt = (s["bb_seat"] + 1) % 9
        if poker._gid_at(s, nxt) is None:
            dan = bb
            poker.move(g, dan, nxt)
            break
        clock(10)
        poker.tick(g)
    assert dan, "aucune place libre après la GB"
    assert s["people"][dan]["status"] == "new"  # il attend : jamais servi sans payer sa PB
    clock(10)
    poker.tick(g)
    assert dan not in s["dealt"]


# ───────── sécurité ─────────
def test_start_twice_and_restart_in_play_are_refused_chips_kept(clock):
    g = make(3)
    s = g["poker"]
    total = sum(p["stack"] for p in s["people"].values()) + sum(s["hand_commit"].values())
    with pytest.raises(games.GameError):
        games.start(g)
    with pytest.raises(poker.PokerError):
        games.restart(g)
    with pytest.raises(poker.PokerError):
        poker._new_hand(g)
    assert sum(p["stack"] for p in s["people"].values()) + sum(s["hand_commit"].values()) == total
    invariants(g)


def test_attach_never_takes_the_seat_of_someone_present(clock):
    g = make(3)
    s = g["poker"]
    while s["street"] != "between":
        play(g, s["to_act"], "fold" if poker.to_call(s, s["to_act"]) else "check")
    games.join(g, "guest-newdevice0001", "Neuf")
    old_pid, new_pid = games.player(g, gid(1))["pid"], games.player(g, "guest-newdevice0001")["pid"]
    with pytest.raises(poker.PokerError):
        poker.attach(g, old_pid, new_pid, lambda x: True)
    with pytest.raises(poker.PokerError):
        poker.attach(g, old_pid, new_pid)  # sans savoir s'il est en ligne : jamais
    poker.attach(g, old_pid, new_pid, lambda x: x != gid(1))  # hors ligne : rattaché
    assert gid(1) not in (g.get("aliases") or {})
    assert poker._seat_of(s, "guest-newdevice0001") is not None
    if "guest-newdevice0001" not in s["shown"]:
        assert "guest-newdevice0001" not in s["hole"]


def test_lead_away_remove_and_ban_wait_for_the_end_of_the_hand(client):
    code = client.post("/api/games", json={"type": "poker", "guest_id": gid(0), "name": "P0"}).json()["code"]
    for i in range(1, 4):
        client.post(f"/api/games/{code}", json={"guest_id": gid(i), "action": "join", "name": f"P{i}"})
    for i in range(4):
        client.post(f"/api/games/{code}", json={"guest_id": gid(i), "action": "pksit", "amount": i})
    client.post(f"/api/games/{code}", json={"guest_id": gid(0), "action": "start"})
    g = main.store.session.games[code]
    s = g["poker"]
    others = [x for x in s["dealt"] if x != gid(0)]
    a, r = others[0], others[1]
    pid = lambda x: games.player(g, x)["pid"]
    post = lambda **kw: client.post(f"/api/games/{code}", json={"guest_id": gid(0), **kw})
    assert post(action="away", target=pid(a)).status_code == 200
    assert post(action="remove", target=pid(r)).status_code == 200
    assert a not in s["folded"] and r not in s["folded"] and not games.player(g, a).get("away")
    assert games.player(g, r) and s["people"][a]["stand_after"]
    while s["street"] not in ("between", "idle"):
        p = s["to_act"]
        assert client.post(f"/api/games/{code}", json={"guest_id": p, "action": "pkcall" if poker.to_call(s, p)
                                                       else "pkcheck", "guess": poker._token(s)}).status_code == 200
        if not s["to_act"] and s["street"] not in ("between", "idle"):
            s["due"]["at"] = 0
            client.get(f"/api/games/{code}?guest_id={gid(0)}")
    assert games.player(g, a)["away"] and games.player(g, a)["away_by_lead"]
    assert games.player(g, r) is None and r in g.get("removed", [])


def test_stand_after_this_hand_is_not_marked_as_the_lead(clock):
    g = make(3)
    s = g["poker"]
    me = s["dealt"][0]
    poker.stand_after(g, me, "on")
    while s["street"] != "between":
        play(g, s["to_act"], "fold" if poker.to_call(s, s["to_act"]) else "check")
    p = games.player(g, me)
    assert p["away"] and not p["away_by_lead"]


def test_a_namesake_of_the_room_cannot_stand_up_or_remove_a_poker_player(client, monkeypatch):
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
    assert client.post(f"/api/games/{room}", json={"guest_id": twin, "action": "away"}).status_code == 200
    assert not games.player(child, gid(1)).get("away")
    assert gid(1) not in child["poker"]["folded"]
    client.post(f"/api/games/{room}", json={"guest_id": twin, "action": "leave"})
    assert games.player(child, gid(1)) and poker._seat_of(child["poker"], gid(1)) is not None


# ───────── conformité ─────────
def test_players_without_a_phone_are_told_they_do_not_play(client):
    room = client.post("/api/games", json={"type": "room", "guest_id": gid(0), "name": "P0"}).json()["code"]
    client.post(f"/api/games/{room}", json={"guest_id": gid(1), "action": "join", "name": "P1"})
    assert client.post(f"/api/games/{room}", json={"guest_id": gid(0), "action": "addguest",
                                                   "guess": "Tom"}).status_code == 200
    client.post(f"/api/games/{room}", json={"guest_id": gid(0), "action": "launch", "settings": {"type": "poker"}})
    child = main.store.session.games[main.store.session.games[room]["current"]]
    assert child["poker"]["notice"] == "Les joueurs sans téléphone ne jouent pas au poker"


def test_no_trophy_without_a_real_winner(clock):
    g = make(3, start=False)
    poker.finish(g)
    assert g["phase"] == "end" and g["winner"] is None


def test_the_result_stays_long_enough_to_be_read(clock):
    g = make(3)
    s = g["poker"]
    while s["street"] != "between":
        play(g, s["to_act"], "fold" if poker.to_call(s, s["to_act"]) else "check")
    assert s["next_at"] - s["hand_end_at"] >= 7.0


def test_my_own_last_fold_keeps_my_stand_after_this_hand(client):
    code = client.post("/api/games", json={"type": "poker", "guest_id": gid(0), "name": "P0"}).json()["code"]
    for i in range(1, 3):
        client.post(f"/api/games/{code}", json={"guest_id": gid(i), "action": "join", "name": f"P{i}"})
    for i in range(3):
        client.post(f"/api/games/{code}", json={"guest_id": gid(i), "action": "pksit", "amount": i})
    client.post(f"/api/games/{code}", json={"guest_id": gid(0), "action": "start"})
    g = main.store.session.games[code]
    s = g["poker"]
    while s["street"] not in ("between", "idle"):
        p = s["to_act"]
        if len(poker._live(s)) == 2:  # le dernier couché finit la main : c'est lui qui se lève après
            client.post(f"/api/games/{code}", json={"guest_id": p, "action": "pkstandafter", "target": "on"})
            me = p
        client.post(f"/api/games/{code}", json={"guest_id": p, "action": "pkfold", "guess": poker._token(s)})
    assert games.player(g, me)["away"] and not games.player(g, me)["away_by_lead"]


def test_coming_back_cancels_the_lead_stand_up_of_the_hand(clock):
    g = make(3)
    s = g["poker"]
    x = s["dealt"][1]
    assert poker.defer_exit(g, x, "away") and s["people"][x]["stand_after"]
    assert "se lèvera à la fin de la main" in s["log"][-1]["text"]
    poker.cancel_lead_away(g, x)
    while s["street"] != "between":
        play(g, s["to_act"], "fold" if poker.to_call(s, s["to_act"]) else "check")
    assert not games.player(g, x).get("away")


def test_every_ahead_choice_falls_with_the_street(clock):
    g = make(4, size=4)
    s = g["poker"]
    first = s["to_act"]
    play(g, first, "call")  # parle en premier, a suivi : plus rien à suivre pour lui
    with pytest.raises(poker.PokerError):  # « Parole » ne servirait plus dans cette rue : refusée
        poker.ahead(g, first, "check", 0, poker._token(s))
    poker.ahead(g, first, "checkfold", 0, poker._token(s))
    assert s["ahead"].get(first, {}).get("kind") == "checkfold"
    while s["street"] == "preflop" and s["to_act"]:
        p = s["to_act"]
        play(g, p, "call" if poker.to_call(s, p) else "check")
    assert s["ahead"] == {}  # « Parole » d'avance valable pour la rue seulement (SPEC-v3, décision prise)


def test_attach_after_a_showdown_never_reveals_a_mucked_hand(clock):
    for seed in range(1, 60):  # une donne où une main est jetée à l'abattage
        g = make(3, seed=seed, open_showdown=False)  # abattage ouvert éteint : le perdant peut jeter sa main
        s = g["poker"]
        while s["street"] not in ("between", "idle"):  # tout le monde suit jusqu'à l'abattage
            if s["to_act"]:
                play(g, s["to_act"], "call" if poker.to_call(s, s["to_act"]) else "check")
            else:
                clock(3)
                poker.tick(g)
        old = next((x for x in s["dealt"] if x not in s["shown"]), None)
        if old and not s["results"]["uncontested"] and s["made"].get(old):
            break
    else:
        raise AssertionError("aucune main jetée")
    games.join(g, "guest-newdevice0002", "Neuf")
    poker.attach(g, games.player(g, old)["pid"], games.player(g, "guest-newdevice0002")["pid"], lambda x: x != old)
    new = "guest-newdevice0002"
    assert new not in s["hole"] and new not in s["made"] and new not in s["outs"]
    me = poker.view(g, new)["me"]
    assert not me["hole"] and me["made"] is None


# ───────── relecture finale (chasseur de bugs, 30.12) ─────────
def _hand(g, policy, clock):
    s = g["poker"]
    while s["street"] not in ("between", "idle") and g["phase"] == "play":
        p = s["to_act"]
        if not p:
            clock(3)
            poker.tick(g)
            continue
        policy(p)


@pytest.mark.parametrize("fmt,how", [("eclair", "stand"), ("eclair", "leave"), ("tournoi", "stand")])
def test_an_eliminated_player_leaving_never_ends_the_tournament_during_an_all_in(clock, fmt, how):
    g = make(3, size=3, format=fmt, random_seats=False, start=False)
    s = g["poker"]
    A, B, C = gid(0), gid(1), gid(2)
    s["people"][C].update(stack=40, given=40)
    s["people"][A].update(stack=1480, given=1480)
    s["rebuy_max"] = 0
    poker.start(g)

    def c_shoves(p):
        me = poker.view(g, p)["me"]
        if p == C and me["can_raise"]:
            play(g, p, "bet", me["max_to"])
        else:
            play(g, p, "call" if poker.to_call(s, p) else "check")
    _hand(g, c_shoves, clock)
    assert s["people"][C]["status"] == "busted"
    clock(18)  # pause de fin de main : 18 s au plus
    poker.tick(g)
    p = s["to_act"]
    play(g, p, "bet", poker.view(g, p)["me"]["max_to"])  # A ou B à tapis, l'autre réfléchit
    poker.stand(g, C) if how == "stand" else games.leave(g, C)
    assert g["phase"] == "play" and s["street"] not in ("between", "idle")


def test_the_seat_of_a_busted_player_goes_to_a_waitlist_formed_later(clock):
    g = make(3, size=3, rebuy_max=0, random_seats=False, start=False)
    s = g["poker"]
    C = gid(2)
    s["people"][C].update(stack=20, given=20)
    poker.start(g)
    for _ in range(10):
        _hand(g, lambda p: play(g, p, "bet", poker.view(g, p)["me"]["max_to"]) if p == C and poker.view(g, p)["me"]["can_raise"]
              else play(g, p, "call" if poker.to_call(s, p) else "check"), clock)
        if s["people"][C]["status"] == "busted":
            break
        clock(10)
        poker.tick(g)
    assert s["people"][C]["status"] == "busted" and poker._seat_of(s, C) is not None
    games.join(g, gid(5), "E")
    poker.waitlist(g, gid(5), "on")
    assert poker._seat_of(s, C) is None and s["offer"] and s["offer"]["gid"] == gid(5)


def test_a_new_time_bank_applies_to_everyone(clock):
    g = make(3, size=3, think=30, bank=0)
    s = g["poker"]
    _hand(g, lambda p: play(g, p, "fold" if poker.to_call(s, p) else "check"), clock)
    poker.configure(g, {"bank": 120})  # la main est encore à l'écran : compte à la donne suivante (SPEC-v3 § 4.4)
    assert s["next_settings"] == {"bank": 120} and all(st["bank_left"] == 0 for st in s["people"].values())
    clock(18)
    poker.tick(g)
    assert all(st["bank_left"] == 120 for st in s["people"].values())
    poker.configure(g, {"bank": 0})
    _hand(g, lambda p: play(g, p, "fold" if poker.to_call(s, p) else "check"), clock)
    clock(18)
    poker.tick(g)
    assert all(st["bank_left"] == 0 for st in s["people"].values())


def test_settings_with_a_list_or_an_object_are_refused_without_a_notice(clock):
    g = make(3, size=3)
    s = g["poker"]
    _hand(g, lambda p: play(g, p, "fold" if poker.to_call(s, p) else "check"), clock)
    for bad in ({"format": {}}, {"speed": ["x"]}, {"blinds": []}):
        with pytest.raises(poker.PokerError):
            poker.configure(g, bad)
    n = s["seq"]
    with pytest.raises(poker.PokerError):
        poker.configure(g, {"help": "name", "think": 7})
    assert s["help_next"] is None and s["seq"] == n


def test_standing_up_during_a_pause_gives_the_next_player_all_his_time(clock):
    g = make(3, size=3, think=30)
    s = g["poker"]
    games.pause_game(g, gid(0))
    clock(115)
    poker.stand(g, s["to_act"])
    clock(5)
    games.resume_game(g)
    assert s["to_act"] and abs(s["turn_at"] - games.time.time()) < 1

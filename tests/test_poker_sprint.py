"""Poker, « Sprint à 3 » (demande de l'admin du 01.01.2027) : petit tournoi à 3, 500 jetons, blindes 10/20 qui
montent toutes les 2 minutes de jeu (au temps, pas aux mains), 15 s + 15 s pour jouer, ni arrivée ni recharge."""
import pytest

from app import games, poker
from tests.poker_kit import Clock, gid, invariants, make, play


@pytest.fixture
def clock(monkeypatch):
    return Clock(monkeypatch)


def sprint(n):
    g = make(n, start=False)
    poker.configure(g, {"preset": "sprint"})
    return g


def hand_to_end(g, clock):
    s = g["poker"]
    while s["street"] not in ("between", "idle") and g["phase"] == "play":
        p = s["to_act"]
        if not p:
            clock(1)
            poker.tick(g)
            continue
        play(g, p, "call" if poker.to_call(s, p) else "check")
        invariants(g)


def next_hand(g, clock):
    s = g["poker"]
    clock(s["next_at"] - clock.t + 0.01)
    poker.tick(g)
    assert s["street"] not in ("between", "idle")


def test_the_preset_sets_a_three_seat_sprint(clock):
    g = sprint(3)
    s = g["poker"]
    assert (s["format"], s["size"], s["start_stack"], s["sb"], s["bb"]) == ("sprint", 3, 500, 10, 20)
    assert (s["think"], s["bank"], s["rebuy_max"], s["help"], s["open_showdown"], s["random_seats"]) == \
           (15, 15, 0, "name", False, True)
    assert poker.mode_label(g) == "Texas Hold'em · Sprint à 3"
    games.start(g)
    v = poker.view(g, gid(0))
    assert v["table"]["level"]["n"] == 1 and v["table"]["level"]["secs_left"] == poker.LEVEL_SECS


@pytest.mark.parametrize("settings", [{"preset": "sprint"}, {"format": "sprint"}])
def test_three_seats_required_even_from_a_two_seat_room(clock, settings):
    g = make(2, size=2, start=False)
    g["poker"]["room_size"] = 2
    poker.configure(g, settings)
    assert g["poker"]["size"] == 3
    with pytest.raises(poker.PokerError, match="3 places"):
        poker.configure(g, {"size": 2})
    games.join(g, gid(2), "Spectateur")
    lobby = poker.view(g, gid(0))["lobby"]
    assert not lobby["can_start"] and "2/3" in lobby["why"]
    with pytest.raises(games.GameError, match="3 joueurs"):
        games.start(g)
    assert g["phase"] == "lobby" and not g["poker"]["dealt"]
    poker.sit(g, gid(2), 2)
    assert poker.view(g, gid(0))["lobby"]["can_start"]
    games.start(g)
    assert len(g["poker"]["dealt"]) == 3
    with pytest.raises(poker.PokerError):
        poker.configure(g, {"size": 2})


def test_a_fourth_is_refused(clock):
    g = make(4, start=False)
    for settings in ({"preset": "sprint"}, {"format": "sprint"}):
        with pytest.raises(poker.PokerError, match="3 joueurs au plus à cette table"):
            poker.configure(g, settings)
    g = sprint(3)
    with pytest.raises(poker.PokerError, match="3 joueurs au plus à cette table"):
        poker.configure(g, {"size": 4})


def test_the_level_goes_up_after_two_minutes_of_play_only_between_two_hands(clock):
    g = sprint(3)
    s = g["poker"]
    games.start(g)
    hand_to_end(g, clock)
    clock(s["level_at"] - 3 - clock.t)
    poker.tick(g)  # donne à 3 s de la fin du niveau : encore 10/20
    assert s["street"] == "preflop" and s["level"] == 0
    clock(5)
    hand_to_end(g, clock)  # 2 min passées pendant la main : elle finit aux mêmes blindes
    assert (s["sb"], s["bb"], s["level"]) == (10, 20, 0)
    next_hand(g, clock)
    assert (s["sb"], s["bb"], s["level"]) == poker.LADDER[1] + (1,)
    assert any(e["k"] == "level" and e["level"] == 2 for e in s["log"])
    assert poker.view(g, gid(0))["table"]["level"]["secs_left"] == poker.LEVEL_SECS
    hand_to_end(g, clock)
    next_hand(g, clock)  # quelques secondes plus tard : le niveau reste
    assert s["level"] == 1


def test_the_pause_stops_the_level_clock(clock):
    g = sprint(3)
    s = g["poker"]
    games.start(g)
    t0 = clock.t
    clock(60)
    games.pause_game(g, gid(0))
    clock(600)
    assert poker.view(g, gid(0))["table"]["level"]["secs_left"] == 60  # figé pendant la pause
    games.resume_game(g)
    hand_to_end(g, clock)
    next_hand(g, clock)
    assert s["level"] == 0  # 10 min de pause ne comptent pas
    left = poker.view(g, gid(0))["table"]["level"]["secs_left"]
    assert 0 < left < 60
    while s["level"] == 0:
        hand_to_end(g, clock)
        next_hand(g, clock)
    up = next(e["t"] for e in s["log"] if e["k"] == "level")
    assert up >= t0 + 600 + poker.LEVEL_SECS


def test_no_late_arrival_no_rebuy_and_the_last_with_chips_wins(clock):
    g = sprint(3)
    s = g["poker"]
    games.start(g)
    games.join(g, gid(5), "Tard")
    poker.stand(g, gid(2))
    hand_to_end(g, clock)
    next_hand(g, clock)
    assert len(s["dealt"]) == 2  # un duel reste possible après le départ
    free = next(i for i, x in enumerate(s["seats"]) if not x["gid"])
    with pytest.raises(poker.PokerError, match="inscriptions sont fermées"):
        poker.sit(g, gid(5), free)
    poker.finish(g)
    poker.reset(g)
    assert not poker.view(g, gid(0))["lobby"]["can_start"]
    g = sprint(3)
    s = g["poker"]
    games.start(g)
    with pytest.raises(poker.PokerError, match="Recharge impossible"):
        poker.rebuy(g, gid(1))
    assert poker.view(g, gid(1))["me"]["can_rebuy"] is False
    for _ in range(400):  # tout le monde à tapis à chaque main, les blindes montent : ça finit
        if g["phase"] != "play":
            break
        p = s["to_act"]
        if not p:
            clock(1)
            poker.tick(g)
            continue
        me = poker.view(g, p)["me"]
        if me["can_raise"]:
            play(g, p, "bet", me["max_to"])
        else:
            play(g, p, "call" if poker.to_call(s, p) else "check")
    assert g["phase"] == "end"
    places = sorted(r["place"] for r in s["ranking"])
    assert len(places) == 3 and places[0] == 1 and places.count(1) == 1
    assert sum(p["stack"] for p in s["people"].values()) == 1500
    assert all(p["rebuys"] == 0 for p in s["people"].values())

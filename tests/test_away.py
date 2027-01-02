"""« Je me lève » (demande du 29.12) : un joueur absent garde sa place et le jeu ne l'attend jamais.
Chaque jeu qui attend un joueur (tour, vote, réponse) a son test ici ; le Président a les siens dans test_president.py."""
import pytest
from fastapi.testclient import TestClient

from app import games, main, president as pr

pytestmark = pytest.mark.usefixtures("store_doors_open")


@pytest.fixture
def client(monkeypatch, tmp_path):
    from app.party import PartyStore
    monkeypatch.setattr(main, "store", PartyStore(tmp_path / "session.json"))
    monkeypatch.setattr(main, "_game_creations", {})
    return TestClient(main.app)


def room_with(client, kind, n=3):
    host = "away-host-01"
    code = client.post("/api/games", json={"type": "room", "guest_id": host, "name": "Ludo"}).json()["code"]
    for i in range(n - 1):
        assert client.post(f"/api/games/{code}", json={"action": "join", "guest_id": f"away-other-{i}", "name": f"J{i}"}).status_code == 200
    r = client.post(f"/api/games/{code}", json={"action": "launch", "guest_id": host, "settings": {"type": kind}})
    assert r.status_code == 200, r.text
    return host, code, r.json()["room_info"]["current"]["code"]


def test_only_the_lead_lifts_another_player_and_the_room_follows(client):
    host, room, child = room_with(client, "president")
    url = f"/api/games/{child}"
    g, salle = main.store.session.games[child], main.store.session.games[room]
    other = games.player(g, "away-other-0")
    r = client.post(url, json={"action": "away", "guest_id": "away-other-1", "target": other["pid"]})
    assert r.status_code == 409 and not other.get("away")
    assert client.post(url, json={"action": "away", "guest_id": host, "target": other["pid"]}).status_code == 200
    assert other["away"] and games.player(salle, "away-other-0")["away"]
    me = client.post(url, json={"action": "back", "guest_id": "away-other-0"}).json()
    assert not other["away"] and me["me"]["away"] is False


def test_an_away_president_player_never_holds_the_table_through_the_api(client):
    host, room, child = room_with(client, "president")
    url = f"/api/games/{child}"
    assert client.post(url, json={"action": "start", "guest_id": host}).status_code == 200
    g = main.store.session.games[child]
    s = g["president"]
    turn = s["turn"]
    assert client.post(url, json={"action": "away", "guest_id": turn}).status_code == 200
    assert s["turn"] != turn and s["turn"] is not None  # son ouverture passe au suivant aussitôt
    view = client.get(url, params={"guest_id": host}).json()
    assert next(p for p in view["players"] if p["pid"] == games.player(g, turn)["pid"])["away"]


# ── Jeux où tout le monde répond : le dernier présent qui répond fait avancer, l'absent n'est pas attendu ──
import random

from app import likely, debate, masque, quiz


def table(kind, n=3, **kw):
    g = games.new_game(kind, host="p0", name="J0", **kw)
    for i in range(1, n):
        games.join(g, f"p{i}", f"J{i}")
    return g


def away(g, gid, on=True):
    games.set_away(g, gid, gid, on)
    games.settle_away(g)


def test_never_and_whoof_close_without_the_absent_vote():
    g = table("never")
    games.start(g)
    away(g, "p2")
    games.vote(g, "p0", "yes")
    assert g["phase"] == "question"
    games.vote(g, "p1", "no")
    assert g["phase"] == "results"
    g = table("whoof")
    games.start(g)
    games.vote(g, "p0", "p2"); games.vote(g, "p1", "p2")  # on peut toujours désigner l'absent
    away(g, "p2")
    assert g["phase"] == "results" and g["results"][0][0] == "p2"


def test_everyone_away_waits_instead_of_closing_an_empty_vote():
    g = table("never")
    games.start(g)
    for gid in ("p0", "p1", "p2"):
        games.set_away(g, gid, gid, True)
    games.settle_away(g)
    assert g["phase"] == "question"


def test_undercover_vote_closes_without_the_absent_who_can_still_be_voted_out():
    g = table("undercover", n=4)
    games.start(g, random.Random(1))
    games.start_vote(g)
    away(g, "p3")
    for v in ("p0", "p1", "p2"):
        games.vote(g, v, "p3" if v != "p3" else "p0")
    assert not games.player(g, "p3")["alive"]


def test_likely_and_debate_reveal_when_the_present_have_voted():
    g = table("likely")
    games.start(g)
    away(g, "p2")
    games.lk_vote(g, "p0", "p1"); games.lk_vote(g, "p1", "p2")
    assert g["phase"] == "reveal"
    g = table("debate")
    games.start(g)
    games.db_vote(g, "p0", 1, "p0"); games.db_vote(g, "p1", 2, "p1")
    assert g["phase"] == "ask"
    away(g, "p2")  # il ne manquait que lui
    assert g["phase"] == "reveal"


def test_masque_shows_and_reveals_without_the_absent():
    g = table("masque", n=4)
    games.start(g, random.Random(3))
    for gid in ("p0", "p1", "p2"):
        masque.write(g, gid, f"La réponse de {gid} ici")
    assert g["phase"] == "write"
    away(g, "p3")
    assert g["phase"] == "guess"


def test_casino_and_blackjack_bets_do_not_wait_for_the_absent():
    g = table("blackjack", n=2)
    games.start(g)
    games.bj_bet(g, "p0", 10)
    away(g, "p1")
    assert g["phase"] != "bet"  # distribuée sans sa mise (blackjack d'entrée : résultats aussitôt)
    g = table("casino", n=2)
    games.start(g)
    games.casino_bet(g, "p0", "color:red", 10)
    games.casino_ready(g, "p0")
    away(g, "p1")
    assert g["phase"] != "bet"


def test_quiz_reveals_when_present_players_answered_and_freezes_an_absent_in_paliers():
    g = table("quiz")
    games.start(g, random.Random(2))
    away(g, "p2")
    quiz.answer(g, "p0", 0, random.Random(1), "")
    assert g["phase"] == "q"
    quiz.answer(g, "p1", 0, random.Random(1), "")
    quiz.tick(g)
    assert g["phase"] == "rev"  # sans attendre la fin du temps ni l'absent, qui ne perd rien


def test_a_player_who_plays_while_away_comes_back(client):
    host, room, child = room_with(client, "never")
    url = f"/api/games/{child}"
    client.post(url, json={"action": "start", "guest_id": host})
    g = main.store.session.games[child]
    client.post(url, json={"action": "away", "guest_id": "away-other-0"})
    assert games.is_away(g, "away-other-0")
    client.post(url, json={"action": "vote", "guest_id": "away-other-0", "target": "yes"})
    assert not games.is_away(g, "away-other-0") and not games.is_away(main.store.session.games[room], "away-other-0")


def test_the_away_button_only_exists_where_the_game_handles_it():
    g = table("roulette", n=2)
    with pytest.raises(games.GameError):
        games.set_away(g, "p1", "p1", True)
    assert games.view(g, "p1")["away_ok"] is False and games.view(table("never"), "p1")["away_ok"] is True


# ── Jeux à tour d'un joueur : le tour d'un absent passe au suivant présent ──
from app import reflet


def test_divan_skips_the_absent_on_the_couch_and_later_turns():
    g = table("divan", n=3)
    games.start(g)
    cur = games._divan_current(g)["id"]
    away(g, cur)
    assert games._divan_current(g)["id"] != cur
    for _ in range(4):
        games.divan_next(g, "p0")
        assert games._divan_current(g)["id"] != cur  # jamais sur le divan tant qu'il est levé


def test_tmc_new_duo_without_the_absent_and_waits_under_two_present():
    g = table("tmc", n=3)
    games.start(g)
    d = g["tmc"]["duo"]
    gone = d["subject"]
    away(g, gone)
    assert gone not in (g["tmc"]["duo"]["guesser"], g["tmc"]["duo"]["subject"])
    other = next(i for i in ("p0", "p1", "p2") if i != gone and i in (g["tmc"]["duo"]["guesser"], g["tmc"]["duo"]["subject"]))
    away(g, other)  # plus que 1 présent : on attend, sans finir la partie
    assert g["phase"] != "end"


def test_blackjack_an_absent_whose_turn_it_is_stands():
    g = table("blackjack", n=2)
    games.start(g)
    g["bj"]["shoe"] = []
    games.bj_bet(g, "p0", 10); games.bj_bet(g, "p1", 10)
    bj = g["bj"]
    if g["phase"] == "play" and bj["turn"] is not None:
        cur = bj["seats"][bj["turn"]]
        away(g, cur)
        assert g["phase"] != "play" or bj["seats"][bj["turn"]] != cur


def test_reflet_the_absent_mirror_passes_and_the_vote_settles_without_absent_voters():
    g = table("reflet", n=4)
    games.start(g, random.Random(1))
    m = reflet.mirror(g)["id"]
    away(g, m)
    assert reflet.mirror(g)["id"] != m and g["phase"] == "pick"
    away(g, m, False)
    m2 = reflet.mirror(g)["id"]
    reflet.pick(g, m2, 0, 1)
    voters = [p["id"] for p in reflet._voters(g)]
    reflet.vote(g, voters[0], True)
    for v in voters[1:]:
        away(g, v)
    assert g["phase"] == "result"


# ── Biskit et Pyramide ──
def test_biskit_skips_the_absent_drawer_rolls_for_him_and_never_makes_him_lose_a_reflex():
    g = table("biskit", n=3)
    games.start(g, random.Random(4))
    B = g["bk"]
    cur = B["order"][B["turn"] % len(B["order"])]
    away(g, cur)
    assert B["order"][B["turn"] % len(B["order"])] != cur
    B["await"] = {"kind": "dice", "gid": cur, "for": cur, "red": True}
    games.settle_away(g)
    assert B["await"] is None
    others = [x for x in B["order"] if x != cur]
    B["reflex"] = {"kind": "nose", "taps": {}, "done": False, "id": "x"}
    games.bk_tap(g, others[0]); games.bk_tap(g, others[1])
    assert B["reflex"]["done"] and cur not in B["reflex"]["losers"]


def test_pyramid_deals_to_the_absent_without_sips_and_the_memory_test_does_not_wait():
    g = table("pyramid", n=3)
    g["options"]["floors"] = 5
    games.start(g, random.Random(7))
    P = g["pyr"]
    cur = P["order"][P["turn"] % len(P["order"])]
    away(g, cur)
    assert P["order"][P["turn"] % len(P["order"])] != cur and len(P["hands"][cur]) == 1
    assert not g.get("tally", {}).get(cur, {}).get("drink")
    g["phase"] = "memory"
    present = [x for x in P["order"] if x != cur]
    for x in present:
        games.pyr_memory(g, x, ["A", "A", "A", "A"])
    assert g["phase"] in ("memres", "end") and cur not in P["candidates"]


@pytest.mark.parametrize("kind", sorted(games.AWAY_GAMES - {"room"}))
def test_random_away_and_back_never_breaks_a_game(client, kind):
    """Joueurs qui se lèvent et reviennent au hasard pendant que l'animateur avance : jamais d'erreur serveur."""
    rng = random.Random(hash(kind) % 1000)
    host, room, child = room_with(client, kind, n=4)
    url = f"/api/games/{child}"
    client.post(url, json={"action": "start", "guest_id": host})
    ids = [host, "away-other-0", "away-other-1", "away-other-2"]
    for _ in range(40):
        who = rng.choice(ids)
        action = rng.choice(["away", "back", "next", "away", "back"])
        r = client.post(url, json={"action": action, "guest_id": host if action == "next" else who})
        assert r.status_code < 500, (kind, action, r.text)
        assert client.get(url, params={"guest_id": who}).status_code < 500



def test_reflet_waits_for_absents_instead_of_ending_without_their_turns():
    g = table("reflet", n=4)
    games.start(g, random.Random(1))
    for gid in ("p0", "p1", "p2", "p3"):
        games.set_away(g, gid, gid, True)
        games.settle_away(g)
    assert g["phase"] == "pick"  # tout le monde levé : on attend
    m = reflet.mirror(g)["id"]
    away(g, m, False)
    assert reflet.mirror(g)["id"] == m and g["phase"] == "pick"  # il joue son passage à son retour


def test_quiz_with_everyone_away_waits_and_an_absent_never_survives_alone():
    import time as _t
    g = table("quiz")
    games.start(g, random.Random(2))
    for gid in ("p0", "p1", "p2"):
        games.set_away(g, gid, gid, True)
    g["quiz"]["cur"]["end"] = _t.time() - 1  # le temps est écoulé…
    quiz.tick(g)
    assert g["phase"] == "q"  # …mais personne n'est là : la question attend


def test_a_refused_move_does_not_bring_an_absent_back(client):
    host, room, child = room_with(client, "president")
    url = f"/api/games/{child}"
    client.post(url, json={"action": "start", "guest_id": host})
    g = main.store.session.games[child]
    gid = next(p["id"] for p in g["players"] if p["id"] != g["president"]["turn"] and p["id"] != host)
    client.post(url, json={"action": "away", "guest_id": gid})
    r = client.post(url, json={"action": "prpass", "guest_id": gid, "guess": "faux"})
    assert r.status_code == 409 and games.is_away(g, gid)

"""Président, sécurité (30.12, trouvée par l'agent sécurité du poker) : un homonyme sur le même Wi-Fi reprenait la place
d'un joueur en ligne et lisait sa main ; le mélange utilisait le module random (prévisible)."""
import random
import secrets

from fastapi.testclient import TestClient

from app import games, main, president as pr


def test_a_namesake_on_the_same_wifi_never_takes_a_seat_during_the_round(monkeypatch, tmp_path):
    from app.party import PartyStore
    monkeypatch.setattr(main, "store", PartyStore(tmp_path / "session.json"))
    monkeypatch.setattr(main, "_game_creations", {})
    c = TestClient(main.app)
    host = "secu-host-0001"
    code = c.post("/api/games", json={"type": "room", "guest_id": host, "name": "Ludo"}).json()["code"]
    for i, name in enumerate(["Bob", "Chloe"]):
        c.post(f"/api/games/{code}", json={"action": "join", "guest_id": f"secu-player-{i}", "name": name}).raise_for_status()
    child = c.post(f"/api/games/{code}", json={"action": "launch", "guest_id": host, "settings": {"type": "president"}}).json()["room_info"]["current"]["code"]
    url = f"/api/games/{child}"
    assert c.post(url, json={"action": "start", "guest_id": host}).status_code == 200
    g = main.store.session.games[child]
    bob_hand = list(g["president"]["hands"]["secu-player-0"])
    # Un inconnu, même réseau (TestClient : même adresse), même prénom que Bob, autre identifiant.
    c.post(url, json={"action": "join", "guest_id": "secu-intrus-01", "name": "Bob"})
    view = c.get(url, params={"guest_id": "secu-intrus-01"}).json()
    assert (view.get("president") or {}).get("hand", []) == [] or [x["id"] for x in view["president"]["hand"]] != bob_hand
    assert games.player(g, "secu-player-0") is not None  # Bob garde sa place
    assert "secu-intrus-01" not in g["president"]["hands"]


def test_the_shuffle_uses_the_system_randomness_unless_a_seeded_test_asks_otherwise(monkeypatch):
    used = []
    real = secrets.SystemRandom.shuffle
    monkeypatch.setattr(secrets.SystemRandom, "shuffle", lambda self, x: (used.append(1), real(self, x)))
    g = games.new_game("president", "p0", "J0")
    for i in range(1, 3):
        games.join(g, f"p{i}", f"J{i}")
    games.start(g)  # sans graine : vrai hasard
    assert used
    a, b = games.new_game("president", "p0", "J0"), games.new_game("president", "p0", "J0")
    for x in (a, b):
        for i in range(1, 3):
            games.join(x, f"p{i}", f"J{i}")
        games.start(x, random.Random(7))
    assert a["president"]["hands"] == b["president"]["hands"]  # une graine de test reste reproductible

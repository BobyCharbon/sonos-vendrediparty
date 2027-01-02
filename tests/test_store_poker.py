"""Poker : porte fermée à l'app App Store et à l'Apple TV dès le 1er commit (SPEC poker § 17.4). Le web l'a."""
from pathlib import Path

from fastapi.testclient import TestClient

from app import main, store_app

ROOT = Path(__file__).resolve().parent.parent
STORE_UA = "Mozilla/5.0 (iPhone) AppleWebKit/605.1.15 PartyApp-iOS/1.0.0 PartyStore"
WEB_UA = "Mozilla/5.0 (iPhone) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1"


def test_poker_is_hidden_from_the_app_and_the_tv():
    assert "poker" in store_app.HIDDEN_GAMES and "poker" in main.STORE_HIDDEN_GAMES
    # Sur main, le catalogue est filtré par games.js et les accès par le serveur.
    js = (ROOT / "app/static/games.js").read_text(encoding="utf-8")
    assert '"poker"' in js.split("const STORE_HIDDEN =")[1].splitlines()[0]
    swift = (ROOT / "ios" / "PartyTV" / "GameViews.swift").read_text(encoding="utf-8")
    assert '"poker"]' in swift.split("static let hidden")[1].split("\n")[0]


def test_the_app_cannot_create_join_or_launch_poker(monkeypatch):
    monkeypatch.setattr(main, "_game_creations", {})
    store, web = TestClient(main.app, headers={"User-Agent": STORE_UA}), TestClient(main.app, headers={"User-Agent": WEB_UA})
    assert store.post("/api/games", json={"type": "poker", "guest_id": "store-pk-000000000001", "name": "Léa",
                                          "terms": True}).status_code in (403, 404)
    code = web.post("/api/games", json={"type": "poker", "guest_id": "web-pk-0000000000001", "name": "Tom"}).json()["code"]
    assert store.get(f"/api/games/{code}?guest_id=store-pk-000000000001").status_code in (403, 404)
    assert store.post(f"/api/games/{code}", json={"guest_id": "store-pk-000000000001", "action": "join",
                                                  "name": "Léa", "terms": True}).status_code in (403, 404)
    room = web.post("/api/games", json={"type": "room", "guest_id": "web-pk-0000000000001", "name": "Tom"}).json()["code"]
    main.store.session.games[room]["store"] = True  # l'app est entrée dans la salle
    r = web.post(f"/api/games/{room}", json={"guest_id": "web-pk-0000000000001", "action": "launch",
                                            "settings": {"type": "poker"}})
    assert r.status_code == 403


def test_only_poker_and_blackjack_offer_bots():
    from app import bots
    assert bots.BOT_GAMES == {"poker", "blackjack"}
    assert all(bots.brain(k) for k in bots.BOT_GAMES)
    assert all(bots.brain(k) is None for k in ("president", "quiz", "casino"))

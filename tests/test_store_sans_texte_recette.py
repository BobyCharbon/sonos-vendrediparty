"""Recette simulateur du 28.11 (décision Q1 choix b) : L'Intrus, les 6 mots proposés au Fantôme ne sont envoyés qu'à lui.
(Prénoms de la liste, Musique et « + Ajouter » : abandonnés le 30.11, voir tests/test_store_sans_texte.py.)"""
from app import games, main
from tests.test_store_sans_texte import STORE_UA, Reader, body, isolated  # noqa: F401 (fixture)

import pytest
# Version 1.0 de l'app App Store (16.12) : ni Jeux ni Musique dans l'app ; leur code « en mode App Store » reste,
# dormant : porte rouverte ici pour le vérifier (tests/conftest.py, store_doors_open).
pytestmark = pytest.mark.usefixtures("store_doors_open")


def test_only_the_ghost_receives_the_six_words():
    app = Reader(STORE_UA)
    code = app.post("/api/games", {"guest_id": "mc-host-0001", "name": "Léa", "type": "undercover", "terms": True,
                                   "white": True}).json()["code"]
    for i, n in enumerate(("Tom", "Zoé", "Hugo", "Lina")):
        assert app.post(f"/api/games/{code}", {**body(f"mc-p{i}-00001", "join", "undercover"), "name": n}).status_code == 200
    g = main.store.session.games[code]
    games.start(g)
    white = next(p for p in g["players"] if p["role"] == "white")
    g["phase"] = "vote"
    games.eliminate(g, white["id"])
    assert app.get(f"/api/games/{code}", guest_id=white["id"]).json()["last"]["choices"] == g["last"]["choices"]
    for p in g["players"]:
        if p["id"] != white["id"]:
            assert "choices" not in app.get(f"/api/games/{code}", guest_id=p["id"]).json()["last"], p["name"]
    assert "choices" not in games.view(g, "")["last"]  # télé, animateur qui ne joue pas

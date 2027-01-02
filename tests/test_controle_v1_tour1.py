"""Version 1.0 de l'app App Store « PartyStore » (et de sa BETA), tour 1 de contrôle : correctifs du serveur, le binaire
ne change pas (manifeste docs/app-store/manifeste-v1.md). Le site garde tout :
- l'étiquette « jeux » (active en prod) et toute étiquette ou catégorie de jeu n'arrivent jamais à l'app (abonnements
  natifs, lecture ET réponse d'un toucher ; « Créer avec l'IA ») ;
- un événement supprimé libère sa couverture même couvertures éteintes (prod, app App Store) : c'est du ménage ;
- la connexion de l'app ne note pas l'origine de l'inscription (mesure absente d'App Privacy) ;
- double verrou : « Modifier avec l'IA » et /api/notify refusés à l'app ; Agenda, Pronos, Souvenirs, couverture et Zicou
  répondent à l'app le refus neutre « Introuvable », jamais « Bientôt »."""
import io
import re
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import account_auth, main, store_app
from app.covers import Covers
from tests.test_account_auth_native import fake as fake_accounts
from tests.test_ai_events import READY, Resp, make

ROOT = Path(__file__).resolve().parents[1]
STORE_UA = "Mozilla/5.0 (iPhone) AppleWebKit/605.1.15 PartyApp-iOS/1.0.0 PartyStore"
WEB_UA = "Mozilla/5.0 (iPhone) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1"
NATIVE = {"X-Party-Native": "ios", "User-Agent": "Party/1 CFNetwork"}
EV = "e1e1e1e1-0000-4000-8000-000000000001"
ME = "aaaaaaaa-0000-4000-8000-000000000001"


def clients():
    return (TestClient(main.app, headers={"User-Agent": STORE_UA}), TestClient(main.app, headers=NATIVE),
            TestClient(main.app, headers={"User-Agent": WEB_UA}))


# ── 1. Étiquettes et catégories de jeu ──

def test_game_labels_are_hidden_from_the_app_but_never_an_ordinary_one():
    for name in ("jeux", "Jeux", "jeu", "Jeux vidéo", "jeux-de-société", "games", "Gaming", "quiz", "Quizz", "loto",
                 "🎮 soirée", "bar", "Apéro"):
        assert store_app.hidden_label(name), name
    # Étiquettes et catégories de la prod (23.12) qui restent, et des mots qui contiennent « jeu » sans en être.
    for name in ("cinéma", "karting", "montagne", "paintball", "soirée", "Activité", "Resto", "Sport", "Voyage",
                 "Culture", "jeudi", "Enjeux", "Soirée du jeudi", None, ""):
        assert not store_app.hidden_label(name), name
    assert not store_app.drinky("Soirée jeux de société")  # le filtre des événements, lui, ne bouge pas


def test_the_module_has_exactly_the_same_game_words_as_the_server():
    ts = (ROOT / "web/events/src/lib/storeEvents.ts").read_text(encoding="utf-8")
    block = re.search(r"export const GAME_LABEL_RE = new RegExp\(\s*\[(.*?)\]", ts, re.S).group(1)
    words = [w.replace("\\\\", "\\") for w in re.findall(r"'([^']*)'", block)]
    assert words == store_app.GAME_LABEL_RE.pattern.split("|")
    assert re.search(r"tags: \(must\(tags\) as Tag\[\]\)\.filter\(\(t\) => !storeHiddenLabel\(t\.name\)\)",
                     (ROOT / "web/events/src/lib/data.ts").read_text(encoding="utf-8"))
    page = (ROOT / "web/events/src/app/event/[id]/index.tsx").read_text(encoding="utf-8")
    assert "!storeHiddenLabel(t.name)" in page and "DRINK_RE" not in page


def test_native_subscriptions_never_show_a_game_label_to_the_app_even_after_a_touch(monkeypatch):
    rows = {"categories": [{"id": "c1", "name": "Soirée"}, {"id": "c2", "name": "Jeux vidéo"}],
            "tags": [{"id": "t1", "name": "jeux"}, {"id": "t2", "name": "bar"}, {"id": "t3", "name": "karting"}],
            "category_ids": ["c2"], "tag_ids": ["t1", "t3"]}
    fresh = lambda *a: {k: list(v) for k, v in rows.items()}  # noqa: E731
    monkeypatch.setattr(main.accounts, "subscriptions", fresh)
    monkeypatch.setattr(main.accounts, "set_subscription", fresh)
    store, native, web = clients()
    body = {"token": "t", "kind": "tag", "id": "33333333-0000-4000-8000-000000000003", "on": True}
    for client in (store, native):
        for out in (client.post("/api/account/subscriptions", json={"token": "t"}).json(),
                    client.post("/api/account/subscriptions/set", json=body).json()):  # le toucher ne les ramène pas
            assert [c["name"] for c in out["categories"]] == ["Soirée"] and [t["name"] for t in out["tags"]] == ["karting"]
            assert out["category_ids"] == [] and out["tag_ids"] == ["t3"]  # « 1 suivi » : ce qui se voit
    for out in (web.post("/api/account/subscriptions", json={"token": "t"}).json(),
                web.post("/api/account/subscriptions/set", json=body).json()):
        assert len(out["tags"]) == 3 and len(out["categories"]) == 2 and out["tag_ids"] == ["t1", "t3"]


def test_create_with_ai_in_the_app_never_offers_a_game_tag_nor_category(tmp_path):
    a, accounts, _ = make(tmp_path, {**READY, "tags": ["jeux", "fondue"]})
    original = accounts._get

    def _get(method, path, token, json=None, headers=None):
        if path.startswith("/rest/v1/tags"):
            return Resp(200, [{"id": "t-fondue", "name": "fondue"}, {"id": "t-jeux", "name": "jeux"}])
        if path.startswith("/rest/v1/categories"):
            return Resp(200, [{"id": "c-soiree", "name": "Soirée"}, {"id": "c-jeux", "name": "Jeux"}])
        return original(method, path, token, json, headers)
    accounts._get = _get
    store = a._options("ok", store=True)
    assert set(store.tags) == {"fondue"} and set(store.categories) == {"Soirée"}
    d = a.draft("ok", ["Soirée samedi à 19h"], None, store=True)
    assert "jeux" not in d["tags"]
    # Brouillon renvoyé par l'app avec la catégorie et l'étiquette cachées : écartées à l'enregistrement, sans erreur.
    a.save_draft("ok", {**READY, "category": "Jeux", "tags": ["jeux", "fondue"]}, None, store=True)
    row = next(j for m, p, j in accounts.calls if m == "POST" and p.startswith("/rest/v1/events"))
    assert row["category_id"] is None
    assert next(j for m, p, j in accounts.calls if p == "/rest/v1/event_tags") == [{"event_id": "e1", "tag_id": "t-fondue"}]
    web = a._options("ok")  # le site garde tout
    assert set(web.tags) == {"fondue", "jeux"} and set(web.categories) == {"Soirée", "Jeux"}


# ── 3. Couverture d'un événement supprimé ──

def test_a_deleted_event_frees_its_cover_even_with_covers_off_and_in_the_app(tmp_path, monkeypatch):
    monkeypatch.setenv("COVERS_ENABLED", "0")  # comme la prod ; l'app App Store : toujours éteintes
    c = Covers(tmp_path, main.PUBLIC_URL)
    out = io.BytesIO()
    Image.new("RGB", (400, 300), "red").save(out, "PNG")
    url = c.keep(out.getvalue())  # couverture de « Créer avec l'IA » (capture, image de la page)
    c.attach(url, EV, ME)
    monkeypatch.setattr(main, "covers", c)
    monkeypatch.setattr(main.accounts, "_uid", lambda token: ME)
    rows = {"value": [{"id": EV}]}
    monkeypatch.setattr(main.accounts, "_get", lambda method, path, token, **kw: httpx.Response(200, json=rows["value"]))
    store, native, web = clients()
    body = {"token": "t", "event_id": EV}
    assert store.post("/api/account/event-cover/deleted", json=body).json() == {"removed": 0}  # encore là : rien
    rows["value"] = []
    assert native.post("/api/account/event-cover/deleted", json=body).json() == {"removed": 1}
    assert not (c.dir / url.rsplit("/", 1)[1]).exists()
    assert web.post("/api/account/event-cover/deleted", json=body).json() == {"removed": 0}  # le site aussi, couvertures éteintes
    # L'éditeur, lui, reste fermé : « Introuvable » pour l'app, « Bientôt » pour le site ; seul le chemin exact passe.
    for name in ("suggest", "official", "poster", "remove", "deleted/x"):
        for client in (store, native):
            r = client.post(f"/api/account/event-cover/{name}", json=body)
            assert (r.status_code, r.json()) == (404, {"detail": store_app.CLOSED}), name
        r = web.post(f"/api/account/event-cover/{name}", json=body)
        assert (r.status_code, r.json()) == (404, {"detail": main.APPS_OFF}), name


def test_a_cover_copied_to_the_next_date_of_a_series_is_kept(tmp_path, monkeypatch):
    """spawn_series recopie cover_url sur la date suivante, hors du registre : supprimer l'ancienne date ne l'efface pas ;
    une lecture impossible n'efface rien ; la dernière date supprimée, le fichier part."""
    EV2 = "e2e2e2e2-0000-4000-8000-000000000002"
    c = Covers(tmp_path, main.PUBLIC_URL)
    out = io.BytesIO()
    Image.new("RGB", (400, 300), "blue").save(out, "PNG")
    url = c.keep(out.getvalue())
    c.attach(url, EV, ME)
    monkeypatch.setattr(main, "covers", c)
    monkeypatch.setattr(main.accounts, "_uid", lambda token: ME)
    copies = {"status": 500, "rows": [{"id": EV2, "created_by": ME}]}

    def _get(method, path, token, **kw):
        if "cover_url=like.*/covers/" in path:
            assert path.endswith(f"/covers/{url.rsplit('/', 1)[1]}&select=id,created_by"), path
            return httpx.Response(copies["status"], json=copies["rows"])
        return httpx.Response(200, json=[])  # l'événement demandé n'existe plus
    monkeypatch.setattr(main.accounts, "_get", _get)
    store = TestClient(main.app, headers={"User-Agent": STORE_UA})
    file = c.dir / url.rsplit("/", 1)[1]
    assert store.post("/api/account/event-cover/deleted", json={"token": "t", "event_id": EV}).json() == {"removed": 0}
    assert file.exists()  # base illisible : rien n'est effacé
    copies["status"] = 200
    assert store.post("/api/account/event-cover/deleted", json={"token": "t", "event_id": EV}).json() == {"removed": 0}
    assert file.exists() and c._index()[file.name]["events"] == {EV2: ME}  # noté pour la date suivante
    copies["rows"] = []
    assert store.post("/api/account/event-cover/deleted", json={"token": "t", "event_id": EV2}).json() == {"removed": 1}
    assert not file.exists()


def test_the_event_page_always_tells_the_server_after_a_deletion():
    page = (ROOT / "web/events/src/app/event/[id]/index.tsx").read_text(encoding="utf-8")
    assert page.count("void coverDeleted(ev.id);") == 2 and "if (coversOn) void coverDeleted" not in page


# ── 4. Origine des inscriptions ──

def test_the_app_sign_in_never_notes_the_signup_source(monkeypatch):
    acc, seen = fake_accounts()
    assert account_auth.AccountAuth(acc).verify("+41790000003", "123456", note=False)["session"]["access_token"]
    assert not [s for s in seen if s[1].endswith("note_signup")]
    calls = []
    monkeypatch.setattr(main.account_auth, "verify", lambda phone, code, note=True: calls.append(note) or {"ok": 1})
    store, native, web = clients()
    for client in (store, native, web):
        assert client.post("/api/account/verify", json={"phone": "+41790000003", "code": "123456"}).status_code == 200
    assert calls == [False, False, True]
    module = (ROOT / "web/events/src/lib/signupOrigin.ts").read_text(encoding="utf-8")
    assert re.search(r"export async function noteSignup\(\): Promise<void> \{\s*if \(storeApp\) return;", module)


# ── 5. Double verrou ──

def test_ai_edit_and_party_notifications_are_closed_to_the_app_and_open_to_the_web():
    for path in ("/api/account/ai/event/edit/load", "/api/account/ai/event/edit/draft", "/api/account/ai/event/edit/save",
                 "/api/notify"):
        assert store_app.closed(path), path
    for path in ("/api/account/ai/event/draft", "/api/account/ai/event/create", "/api/account/ai/event/draft/save",
                 "/api/account/ai/status", "/api/admin/notify", "/api/notifyx", "/api/account/subscriptions"):
        assert not store_app.closed(path), path
    store, native, web = clients()
    # Corps vides : le site répond 422 / 401 avant tout appel à la base (aucune requête ne part).
    calls = (("post", "/api/account/ai/event/edit/load"), ("post", "/api/account/ai/event/edit/draft"),
             ("post", "/api/account/ai/event/edit/save"), ("get", "/api/notify?guest_id=g1"), ("post", "/api/notify"))
    for method, path in calls:
        for client in (store, native):
            r = client.request(method, path, json={})
            assert (r.status_code, r.json()) == (404, {"detail": store_app.CLOSED}), path
        r = web.request(method, path, json={})
        assert r.status_code in (401, 422), (path, r.status_code)


def test_party_notifications_come_back_with_the_music_or_the_feedback(monkeypatch):
    """Porte dormante, comme la Musique et « Ton avis » : leurs réglages de notification rouvrent avec eux."""
    assert store_app.closed("/api/notify")
    monkeypatch.setattr(store_app, "MUSIC_IN_APP", True)
    assert not store_app.closed("/api/notify") and store_app.closed("/api/account/ai/event/edit/load")
    monkeypatch.setattr(store_app, "MUSIC_IN_APP", False)
    monkeypatch.setattr(store_app, "FEEDBACK_IN_APP", True)
    assert not store_app.closed("/api/notify")


@pytest.fixture
def off(monkeypatch):
    for name in ("AGENDA_ENABLED", "PRONOS_ENABLED", "SOUVENIRS_ENABLED", "COVERS_ENABLED", "COMPAGNON_ENABLED"):
        monkeypatch.setenv(name, "0")


def test_switched_off_features_answer_the_app_a_neutral_refusal_never_coming_soon(off):
    store, native, web = clients()
    soon = {"/api/account/agenda/rpc": main.APPS_OFF, "/api/account/pronos/rpc": main.APPS_OFF,
            "/api/account/souvenirs/rpc": main.APPS_OFF, "/api/account/event-cover/suggest": main.APPS_OFF,
            "/api/pet/status": main.COMPAGNON_SOON}
    for path, text in soon.items():
        for client in (store, native):
            r = client.post(path, json={})
            assert (r.status_code, r.json()) == (404, {"detail": store_app.CLOSED}), path
        r = web.post(path, json={})
        assert (r.status_code, r.json()) == (404, {"detail": text}), path
    for path in ("/d/" + "a" * 24, "/prono/" + "a" * 24, "/zicou/", "/static/pet/zicou-home.js", "/api/tv/zicou"):
        r = store.get(path)
        assert (r.status_code, r.json()) == (404, {"detail": store_app.CLOSED}), path

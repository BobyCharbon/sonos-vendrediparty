"""Version 1.0 de l'app App Store et de sa BETA (décision de l'admin du 16.12.2026, « le strict minimum, aucun risque ») :
ni Jeux ni Musique dans l'app. La page servie à l'app n'a ni leurs onglets, ni leurs écrans, ni leurs scripts ; le serveur
refuse leurs routes et leurs fichiers à l'app (404 neutre, jamais de renvoi au site) ; leurs notifications ne partent jamais
vers l'app. Le site et Android gardent tout. Le code des jeux « en mode App Store » reste en place, dormant : il se teste
par ses fonctions et, porte rouverte (store_app.GAMES_IN_APP / MUSIC_IN_APP), par les tests des tours de contrôle."""
import re

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app import main, store_app, store_static

STORE_UA = "Mozilla/5.0 (iPhone) AppleWebKit/605.1.15 PartyApp-iOS/1.0.0 PartyStore"
WEB_UA = "Mozilla/5.0 (iPhone) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1"
NATIVE = {"X-Party-Native": "ios", "User-Agent": "Party/1 CFNetwork"}
# Restent à l'app : annonce et maintenance (flux /api/events), fonctions, événements, compte, notifications. « Ton avis »
# (/api/feedback, /api/admin/feedback) est sorti de l'app le 16.12 : tests/test_store_sans_partage_amis_avis.py.
KEPT = ("/", "/api/events", "/api/features", "/api/notice", "/api/account/link", "/api/notify",
        "/api/push/subscribe", "/api/push/key", "/api/admin/notice", "/api/admin/notify",
        "/api/admin/push/subscribe", "/api/admin/login", "/api/account/admin", "/events", "/support")
# Routes de l'invité de la soirée Musique (session du code) gardées : préférences de notification et abonnement de
# l'appareil. Leur raison d'être dans l'app (réponses aux avis) a disparu le 16.12 (« Ton avis » sorti) ; à refermer
# avec la décision de l'admin (tests/test_store_sans_partage_amis_avis.py).
GUEST_KEPT = {"/api/notify", "/api/push/subscribe"}


def routes():
    return [r for r in main.app.routes if isinstance(r, APIRoute)]


def concrete(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "1234", path).replace(":path", "")


def test_every_game_and_music_route_is_closed_to_the_app_and_open_to_the_web():
    closed = [r for r in routes() if store_app.closed(r.path)]
    paths = {r.path for r in closed}
    # Jeux : création, partie, actions, salles (« room »), codes, QR, jeux temps réel, Méninges, Purify, prénom des jeux.
    for path in ("/api/games", "/api/games/names", "/api/games/{code}", "/api/games/{code}/neon", "/api/games/{code}/island",
                 "/api/games/{code}/heist", "/qr/game/{code}.svg", "/api/brain/catalog", "/api/brain/result",
                 "/api/purity/me", "/api/presence", "/api/tv/game/{code}", "/api/admin/games/close",
                 # Musique de l'invité et de l'hôte : code, soirée liée à un événement, file, recherche, messages, Live Activity.
                 "/api/join", "/api/join/account", "/api/leave", "/api/state", "/api/search", "/api/hello", "/api/message",
                 "/api/queue", "/api/queue/remove", "/api/activity", "/api/activity/start", "/api/tv", "/art", "/qr.svg",
                 "/api/admin/start", "/api/admin/state", "/api/admin/playlists", "/api/admin/messages", "/api/admin/event"):
        assert path in paths, path
    # Une route de l'invité de la soirée (session du code) est fermée, sauf ses notifications (réponses aux avis).
    for r in routes():
        guarded = any(d.call is main.require_guest for d in r.dependant.dependencies)
        if guarded and r.path not in GUEST_KEPT:
            assert store_app.closed(r.path), r.path
    for path in KEPT:
        assert not store_app.closed(path), path
    store, native, web = TestClient(main.app, headers={"User-Agent": STORE_UA}), TestClient(main.app, headers=NATIVE), \
        TestClient(main.app, headers={"User-Agent": WEB_UA})
    for r in closed:
        method = sorted(r.methods - {"HEAD"})[0]
        for client in (store, native):
            res = client.request(method, concrete(r.path), json={})
            assert (res.status_code, res.json()) == (404, {"detail": "Introuvable"}), (method, r.path)
        # Le web garde tout : jamais le refus de l'app (401, 409, 422… selon la route).
        res = web.request(method, concrete(r.path), json={})
        assert not (res.status_code == 404 and res.headers.get("content-type", "").startswith("application/json")
                    and res.json() == {"detail": "Introuvable"}), (method, r.path)


@pytest.mark.parametrize("path", ["/api/games/", "/api/state/", "/API/games", "/api/games%2Fnames", "/api/join/account"])
def test_variants_of_a_closed_route_are_refused_to_the_app(path):
    res = TestClient(main.app, headers={"User-Agent": STORE_UA}).post(path, json={})
    assert res.status_code == 404


def test_features_tell_the_app_there_are_neither_games_nor_music():
    for client in (TestClient(main.app, headers={"User-Agent": STORE_UA}), TestClient(main.app, headers=NATIVE)):
        data = client.get("/api/features").json()
        assert data["games"] is False and data["music"] is False
    data = TestClient(main.app, headers={"User-Agent": WEB_UA}).get("/api/features").json()
    assert data["games"] is True and data["music"] is True


def store_page() -> str:
    return TestClient(main.app, headers={"User-Agent": STORE_UA}).get("/").text


def test_the_app_page_has_no_games_nor_music_tab_screen_script_or_word():
    page = store_page()
    for marker in ('data-tab="music"', 'data-tab="games"', 'data-view="music"', 'data-view="games"', 'data-view="stats"',
                   'data-view="host"', 'id="gamesRoot"', 'id="pinForm"', 'id="nameChip"', "joinByCode", "Musique", "Jeux",
                   "code de la soirée", "Quiz", "Divan", "/api/join", "/api/state", "/api/games", "/api/presence"):
        assert marker not in page, marker
    scripts = re.findall(r'src="(/static[^"?]+)', page) + re.findall(r'href="(/static[^"?]+\.css)', page)
    assert scripts and not [s for s in scripts if store_static.blocked(s.split("/", 2)[2])], scripts
    for name in ("games", "quiz", "music-admin", "people-admin", "games-admin", "now-progress", "president", "brain/core"):
        assert f"/{name}.js" not in page, name
    # Ouverture : toujours Événements ; un onglet coupé (lien, notification, QR, ancien état gardé) mène à Événements.
    assert '<h1 id="appTitle" class="app-title">Événements</h1>' in page
    # (« Ton avis » aussi depuis le 16.12 : tests/test_store_sans_partage_amis_avis.py)
    assert 'if (["music", "games", "stats", "host", "feedback"].includes(tab)) tab = "events";' in page
    assert 'function startTab() {\n  return "events";\n}' in page
    # Les builds en circulation appellent encore ces ponts : définis, muets.
    assert "window.joinMusicByCode = () => {};" in page and "window.PartyMusic = { check() {}, leave() {} };" in page
    # Annonces, maintenance et nouvelle version du site : le flux reste.
    assert 'new EventSource("/api/events")' in page


def test_the_web_page_keeps_games_and_music():
    page = TestClient(main.app, headers={"User-Agent": WEB_UA}).get("/").text
    for marker in ('data-tab="music"', 'data-tab="games"', 'data-view="music"', 'data-view="games"', 'data-view="stats"',
                   'data-view="host"', "/static/games.js", "/static/music-admin.js", "window.joinMusicByCode = (pin) => join(pin);"):
        assert marker in page, marker


@pytest.mark.parametrize("name", ["games.js", "games.css", "quiz.js", "music.css", "music-admin.js", "people-admin.js",
                                  "now-progress.js", "president.js", "neon.js", "island-scene.js", "heist.js", "brain/core.js",
                                  "brain/mots/abc.txt", "profile-card.js", "guest-gate.js", "tv.js"])
def test_game_and_music_files_are_never_served_to_the_app(name):
    store = TestClient(main.app, headers={"User-Agent": STORE_UA})
    assert store.get(f"/static-store/{name}").status_code == 404
    assert store.get(f"/static/{name}").status_code == 404
    assert TestClient(main.app, headers=NATIVE).get(f"/static/{name}").status_code == 404


def test_the_web_still_gets_the_game_and_music_files():
    web = TestClient(main.app, headers={"User-Agent": WEB_UA})
    for name in ("games.js", "music.css", "music-admin.js", "brain/core.js"):
        assert web.get(f"/static/{name}").status_code == 200, name


def test_the_native_tab_bar_never_describes_games_nor_music_to_the_app():
    store = TestClient(main.app, headers={"User-Agent": STORE_UA})
    js = store.get("/static-store/native-tabs.js").text
    assert 'const NATIVE_SCREENS = ["chats", "account"];' in js and '"music", "feedback"' not in js
    assert "!OUT_OF_APP.includes(button.dataset.tab)" in js
    web = TestClient(main.app, headers={"User-Agent": WEB_UA}).get("/static/native-tabs.js").text
    assert 'const NATIVE_SCREENS = ["music", "feedback", "chats", "account"];' in web


class FakePush:
    def __init__(self):
        self.sent, self.live = [], []
        self.apns = object()

    def send(self, subs, payload, on_gone=None):
        self.sent.append(([s["endpoint"] for s in subs], payload["title"]))

    def send_live_activity(self, *args, **kwargs):
        self.live.append(args)


APP = {"endpoint": "apns:" + "a" * 64, "apns": {"token": "a" * 64, "environment": "production", "topic": "ch.bobycharbon.party"}}
WEB = {"endpoint": "https://fcm.googleapis.com/x", "keys": {"p256dh": "k", "auth": "a"}}


@pytest.fixture
def pushes(monkeypatch):
    fake = FakePush()
    monkeypatch.setattr(main, "push", fake)
    monkeypatch.setattr(main.store.session, "push", {"g1": [APP, WEB]})
    monkeypatch.setattr(main.store.session, "admin_push", [APP, WEB])
    monkeypatch.setattr(main.store.session, "guest_notify", {"g1": {"track": True, "feedback": True}})
    monkeypatch.setattr(main.store.session, "admin_notify", {"messages": True, "games": True, "feedback": True})
    return fake


def test_music_and_game_notifications_never_go_to_the_app_and_the_web_keeps_them(pushes):
    main.notify_guest("g1", {"title": "🎶 Ton titre passe !"}, kind="track")
    main.notify_admin({"title": "💬 Léa"})  # message d'un invité de la soirée Musique
    main.notify_admin({"title": "🎮 Quiz"}, kind="games")
    main.notify_admin({"title": "🚩 Signalement · Quiz", "tag": "report-1234"}, kind="feedback")  # log_game_report
    assert pushes.sent == [([WEB["endpoint"]], "🎶 Ton titre passe !"), ([WEB["endpoint"]], "💬 Léa"),
                           ([WEB["endpoint"]], "🎮 Quiz"), ([WEB["endpoint"]], "🚩 Signalement · Quiz")]
    # « Ton avis » est sorti de l'app aussi (16.12) : réponse à un avis, nouvel avis pour l'hôte, sur le web seulement
    # (tests/test_store_sans_partage_amis_avis.py).
    pushes.sent.clear()
    main.notify_guest("g1", {"title": "✅ Ton avis"}, kind="feedback")
    main.notify_admin({"title": "💡 Idée de Léa"}, kind="feedback")
    assert pushes.sent == [([WEB["endpoint"]], "✅ Ton avis"), ([WEB["endpoint"]], "💡 Idée de Léa")]


def test_no_live_activity_is_pushed_to_the_app(pushes, monkeypatch):
    monkeypatch.setattr(main.store.session, "activities", {"r1": {"token": "b" * 64, "environment": "production",
                                                                  "topic": "ch.bobycharbon.party", "track_id": "t1"}})
    monkeypatch.setattr(main, "live_slots", lambda data: pytest.fail("aucune Live Activity calculée"))
    main.refresh_live_activities({"upcoming": [], "state": "PLAYING", "current": None})
    assert pushes.live == []


def test_the_store_notification_lists_have_no_game_nor_music_kind_to_add():
    """Les notifications de la base (send-push, cloche) n'ont aucun type de jeu ni de musique, hors Zicou (pet_*, déjà
    coupé) : celles des jeux et de la Musique partent du serveur Party (ci-dessus). Si un type de jeu ou de musique
    apparaît un jour dans la base, il doit rejoindre ces deux listes."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    apns = (root / "supabase/functions/send-push/apns.ts").read_text(encoding="utf-8")
    badge = (root / "web/events/src/lib/activityBadge.ts").read_text(encoding="utf-8")
    assert "pet_" in apns and "'pet_%'" in badge
    kinds = set()
    for sql in (root / "supabase/migrations").glob("*.sql"):
        kinds |= set(re.findall(r"'((?:game|games|music|track|room|quiz|brain)_[a-z_]+)'", sql.read_text(encoding="utf-8")))
    assert kinds == set(), kinds


def test_the_feedback_ai_of_the_app_never_proposes_games_music_nor_the_party_screen():
    """« Ton avis » avec l'IA dans l'app : ni zone Jeux / Musique / écran de la soirée, ni nom de jeu ; le site les garde."""
    from app import ai_feedback as aif
    games = {"quiz": "Quiz"}
    assert not {"games", "music", "tv"} & set(aif.areas_for(store=True)) and {"games", "music", "tv"} <= set(aif.areas_for())
    raw = {"kind": "idea", "area": "music", "game": "quiz", "title": "Un titre", "description": "Une description."}
    app_draft, web_draft = aif.clean_draft(raw, games, store=True), aif.clean_draft(raw, games)
    assert (app_draft["area"], app_draft["game"]) == ("general", "")
    assert (web_draft["area"], web_draft["game"]) == ("music", "quiz")
    assert aif.schema(games, store=True)["properties"]["game"]["enum"] == [""]
    # « Ton avis » sorti de l'app (16.12) : son script n'est plus servi à l'app ; le site le garde, avec ses zones.
    store = TestClient(main.app, headers={"User-Agent": STORE_UA})
    assert store.get("/static-store/feedback-ai.js").status_code == 404
    assert "🎵 Musique" in TestClient(main.app, headers={"User-Agent": WEB_UA}).get("/static/feedback-ai.js").text


def test_the_event_stream_of_the_app_carries_neither_music_nor_game_codes():
    """Flux /api/events de l'app : seulement la version du site (et le message pour tout le monde), jamais la version de
    la Musique ni les codes des parties en cours."""
    import inspect
    src = inspect.getsource(main.events)
    assert 'version = "-" if app_store else events_version()' in src and "app_store = store_app.is_store(request)" in src

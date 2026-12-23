"""Version 1.0 de l'app App Store et de sa BETA (décision de l'admin du 16.12.2026, manifeste docs/app-store/manifeste-v1.md) :
l'extension « Partager › Party », « Mes amis dans Party » (contacts du téléphone) et « Ton avis » (retours des membres,
boîte de l'hôte comprise) sont sortis de l'app. Double verrou côté serveur : leurs routes et fichiers sont refusés à l'app
(404 neutre), la page servie à l'app n'en a plus rien, leurs notifications ne partent jamais vers l'app. Le site, l'admin
du site (navigateur) et Android gardent tout. L'accord IA de l'app a son propre texte (« Créer avec l'IA », tickets) : la
portée « app » ne vaut jamais pour ce que seul le texte du site décrit (avis, GitHub, « Modifier avec l'IA »)."""
import re
from pathlib import Path

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app import ai_feedback as aif, assistant as ai, main, store_app, store_static

ROOT = Path(__file__).resolve().parents[1]
STORE_UA = "Mozilla/5.0 (iPhone) AppleWebKit/605.1.15 PartyApp-iOS/1.0.0 PartyStore"
WEB_UA = "Mozilla/5.0 (iPhone) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1"
NATIVE = {"X-Party-Native": "ios", "User-Agent": "Party/1 CFNetwork"}
CLOSED = ("/api/feedback", "/api/feedback/ai/status", "/api/feedback/ai/consent", "/api/feedback/ai/rewrite",
          "/api/feedback/edit", "/api/feedback/seen", "/api/feedback-sync", "/api/admin/feedback",
          "/api/admin/feedback/new", "/api/admin/feedback/ai", "/api/admin/feedback/{fid}/prompt",
          "/api/admin/feedback/{fid}/claude", "/api/account/contacts/key", "/api/account/contacts/match",
          "/api/account/contacts/friends")
# Gardés à l'app : l'accord IA (« Créer avec l'IA », tickets du Pot commun), un lien d'invitation personnel reçu
# (« X t'invite sur Party », sans répertoire), « Invité par » des admins, les Discussions.
KEPT = ("/api/account/ai/status", "/api/account/ai/consent", "/api/account/ai/receipt", "/api/account/invite/preview",
        "/api/account/invite/claim", "/api/account/card/invited-by", "/api/account/chats/rpc", "/api/notice")


def concrete(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "1234", path)


def test_feedback_and_contacts_routes_are_closed_to_the_app_and_open_to_the_web():
    paths = {r.path for r in main.app.routes if isinstance(r, APIRoute)}
    for path in CLOSED:
        assert path in paths and store_app.closed(path), path
    for path in KEPT:
        assert not store_app.closed(path), path
    store, native, web = (TestClient(main.app, headers={"User-Agent": STORE_UA}), TestClient(main.app, headers=NATIVE),
                          TestClient(main.app, headers={"User-Agent": WEB_UA}))
    for r in main.app.routes:
        if not (isinstance(r, APIRoute) and r.path in CLOSED):
            continue
        method = sorted(r.methods - {"HEAD"})[0]
        for client in (store, native):
            res = client.request(method, concrete(r.path), json={})
            assert (res.status_code, res.json()) == (404, {"detail": "Introuvable"}), (method, r.path)
        res = web.request(method, concrete(r.path), json={})  # le web garde tout (401, 422… selon la route)
        assert not (res.status_code == 404 and res.headers.get("content-type", "").startswith("application/json")
                    and res.json() == {"detail": "Introuvable"}), (method, r.path)


def test_the_feedback_scripts_are_never_served_to_the_app():
    store, web = TestClient(main.app, headers={"User-Agent": STORE_UA}), TestClient(main.app, headers={"User-Agent": WEB_UA})
    for name in ("feedback-ai.js", "feedback-admin.js"):
        assert store.get(f"/static/{name}").status_code == 404, name
        assert store.get(f"/static-store/{name}").status_code == 404, name
        assert web.get(f"/static/{name}").status_code == 200, name


def test_the_app_page_has_no_feedback_screen_sheet_script_nor_call():
    page = store_static.html((ROOT / "app/static/index.html").read_text(encoding="utf-8"))
    for word in ('data-view="feedback"', "fbAiConsent", "feedback-ai.js", "feedback-admin.js", "/api/feedback",
                 "Ton avis", "Retours", "loadFeedback", "FeedbackAI", "FeedbackAdmin", "GitHub", 'id="fbText"'):
        assert word not in page, word
    # Aucun accès à un élément de l'écran coupé (il ferait planter le script de la page), et « Ton avis » jamais permis.
    scripts = "\n".join(re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", page, re.S))
    assert not re.search(r'\$\("fb[A-Z]', scripts)
    assert re.search(r"function fbAllowed\(\) \{\s*return false;", scripts)
    # Lien, notification (« Réponse à ton avis »), onglet natif ou message du module vers « Ton avis » : Événements.
    assert 'if (["music", "games", "stats", "host", "feedback"].includes(tab)) tab = "events";' in scripts
    assert "return { allowed: false" in scripts and "adminToolsReady = () => !!window.NoticeAdmin" in scripts
    web = (ROOT / "app/static/index.html").read_text(encoding="utf-8")  # le site garde tout
    for word in ('data-view="feedback"', "fbAiConsent", "feedback-ai.js", "feedback-admin.js", "loadFeedback(false)"):
        assert word in web, word


def test_the_native_tab_bar_never_offers_the_feedback_screen_to_the_app():
    js = TestClient(main.app, headers={"User-Agent": STORE_UA}).get("/static-store/native-tabs.js").text
    assert 'const NATIVE_SCREENS = ["chats", "account"];' in js
    assert 'const OUT_OF_APP = ["music", "games", "stats", "host", "feedback"];' in js and "feedback: null," in js
    web = TestClient(main.app, headers={"User-Agent": WEB_UA}).get("/static/native-tabs.js").text
    assert 'const NATIVE_SCREENS = ["music", "feedback", "chats", "account"];' in web and "window.fbInfo()" in web


APP = {"endpoint": "apns:" + "a" * 64, "apns": {"token": "a" * 64, "environment": "production", "topic": "ch.bobycharbon.party"}}
WEB = {"endpoint": "https://fcm.googleapis.com/x", "keys": {"p256dh": "k", "auth": "a"}}


class FakePush:
    apns = object()

    def __init__(self):
        self.sent = []

    def send(self, subs, payload, on_gone=None):
        self.sent.append(([s["endpoint"] for s in subs], payload["title"]))


def test_feedback_notifications_never_go_to_the_app(monkeypatch):
    fake = FakePush()
    monkeypatch.setattr(main, "push", fake)
    monkeypatch.setattr(main.store.session, "push", {"g1": [APP, WEB]})
    monkeypatch.setattr(main.store.session, "admin_push", [APP, WEB])
    monkeypatch.setattr(main.store.session, "guest_notify", {"g1": {"feedback": True}})
    monkeypatch.setattr(main.store.session, "admin_notify", {"feedback": True, "messages": True})
    main.notify_feedback_finished({"id": "f1", "guest_id": "g1", "status": "done", "reply": "Corrigé", "text": "x"})
    main.notify_admin({"title": "💡 Idée de Léa"}, kind="feedback")
    assert fake.sent == [([WEB["endpoint"]], "✅ Ton retour est terminé"), ([WEB["endpoint"]], "💡 Idée de Léa")]
    # Les notifications qui restent (ex. annonce de l'admin, kind « messages » hors Musique) ne sont pas touchées ici.
    assert main.push_targets([APP, WEB], "feedback") == [WEB]


def test_no_store_notification_kind_comes_from_the_three_features():
    """La base n'a aucun type de notification de l'extension ni des contacts (« Ton contact est sur Party » était une
    notification locale de l'app, ContactJoins.swift, BETA seulement) ; ceux de « Ton avis » partent du serveur Party
    (ci-dessus). referral_join (« X a rejoint Party grâce à toi ») suit le lien personnel, gardé sur le site ; l'app App
    Store n'en reçoit ni push ni ligne dans la cloche (STORE_HIDDEN_KIND / STORE_HIDDEN_KINDS, contrôle de la 1.0, tour 2)."""
    kinds = set()
    for sql in (ROOT / "supabase/migrations").glob("*.sql"):
        text = sql.read_text(encoding="utf-8")  # (« contact_email », « share_party » : des clés JSON, pas des types)
        kinds |= set(re.findall(r"'((?:feedback|friends?)_[a-z_]+|contacts?_(?:join|joined|found|new)[a-z_]*)'", text))
    assert kinds == set(), kinds


# ── Accord IA : texte de l'app plus court, portée « app » ──

def test_an_app_consent_covers_the_app_uses_only(tmp_path):
    box = aif.ConsentBox(tmp_path / "consent.json")
    box.set("acct:u1", True, scope=aif.APP_SCOPE)
    assert box.state("acct:u1") == aif.ACCEPTED  # « Créer avec l'IA », tickets
    assert box.state("acct:u1", full=True) == ""  # avis, GitHub, « Modifier avec l'IA » : le site redemande
    assert box.accepted_at("acct:u1") and box.accepted_at("acct:u1", full=True) is None
    box.set("acct:u1", True)  # accepté ensuite sur le site, avec son texte : vaut partout
    assert box.state("acct:u1", full=True) == aif.ACCEPTED
    box.set("acct:u1", True, scope=aif.APP_SCOPE)  # redonné dans l'app : l'accord du site n'est jamais réduit
    assert aif.ConsentBox(tmp_path / "consent.json").state("acct:u1", full=True) == aif.ACCEPTED
    box.set("acct:u1", False, scope=aif.APP_SCOPE)  # un retrait dans l'app vaut partout
    assert box.state("acct:u1") == box.state("acct:u1", full=True) == aif.DECLINED


def test_the_consent_text_changed_so_version_five_asks_again(tmp_path):
    assert aif.CONSENT_VERSION == 5
    swift = (ROOT / "ios/Party/Assistant/AIConsentSheet.swift").read_text(encoding="utf-8")
    assert "static let version = 5" in swift


class FakeAccounts:
    def _uid(self, token):
        return "u1"

    def _perms(self, token):
        return {"ai.use"}


def test_the_app_and_the_site_each_see_their_own_consent(tmp_path):
    box = aif.ConsentBox(tmp_path / "consent.json")
    a = ai.Assistant(FakeAccounts(), ai.UsageLog(tmp_path / "ai.json"), lambda: None, 3.0, ("CHF",), consents=box)
    app_view = a.set_consent("t", True, app=True)
    assert app_view["consent"] == aif.ACCEPTED and box.items["acct:u1"]["scope"] == aif.APP_SCOPE
    assert a.status("t", full=True)["consent"] == ""  # vu du site : à demander, avec le texte du site
    assert a.allowed("t") == "u1"  # création, ticket : l'accord de l'app suffit
    with pytest.raises(ai.ConsentRequired):
        a.allowed("t", full=True)  # « Modifier avec l'IA » (site seulement)
    site_view = a.set_consent("t", True)
    assert site_view["consent"] == aif.ACCEPTED and "scope" not in box.items["acct:u1"]
    assert a.allowed("t", full=True) == "u1"


def test_the_consent_routes_record_the_scope_from_the_request():
    import inspect
    status, consent = inspect.getsource(main.account_ai_status), inspect.getsource(main.account_ai_consent)
    assert "full=not store_app.is_store(request)" in status
    assert "app=store_app.is_store(request)" in consent
    # Avis : « IA des avis », ai_ok et envoi à Claude (GitHub) exigent l'accord du site ; « Modifier avec l'IA » aussi.
    assert "ai_consents.state(who, full=True)" in inspect.getsource(main.send_feedback)
    assert "ai_consents.state(subject, full=True)" in inspect.getsource(main.may_send_to_claude)
    assert "self.consents.state(subject, full=True)" in inspect.getsource(aif.FeedbackWriter.status)
    assert "allowed(token, full=True)" in (ROOT / "app/ai_event_edit.py").read_text(encoding="utf-8")


def test_the_site_text_keeps_feedback_and_github_the_app_text_does_not():
    ts = (ROOT / "web/events/src/lib/aiConsent.ts").read_text(encoding="utf-8")
    site = re.search(r"const SITE_TEXT = '([^']*)';", ts).group(1)
    app = re.search(r"const APP_TEXT = '([^']*)';", ts).group(1)
    assert "ton avis" in site and "GitHub" in site
    for word in ("avis", "GitHub", "modifier", "Modifier"):
        assert word not in app, word
    assert "export const AI_CONSENT_TEXT = storeApp ? APP_TEXT : SITE_TEXT;" in ts
    assert "« Créer avec l’IA »" in app and "ticket du Pot commun" in app


def test_web_only_ai_uses_need_the_site_consent():
    """Éditeur de couverture (site seulement) : décrit par le texte du site, jamais couvert par l'accord de l'app."""
    assert "self.ai._check(token, full=True)" in (ROOT / "app/event_covers.py").read_text(encoding="utf-8")


def test_the_chats_relay_refuses_the_phone_contacts_to_the_app():
    """Relais des Discussions de l'app (POST /api/account/chats/rpc) : ni empreintes des numéros (contacts_match), ni
    mini-profil « contact » (member_mini_contact), ni preuve de contact pour écrire (contact_hash) depuis l'app ; sans
    l'en-tête de l'app, le relais reste celui du contrat."""
    from tests.test_chat_rpc import relay, rpcs
    client, seen = relay(answer=[])
    native = {"X-Party-Native": "ios"}
    for fn in ("contacts_match", "member_mini_contact"):
        res = client.post("/api/account/chats/rpc", json={"token": "t", "fn": fn, "args": {}}, headers=native)
        assert res.status_code == 404, fn
    assert seen == []
    res = client.post("/api/account/chats/rpc", headers=native,
                      json={"token": "t", "fn": "open_direct_chat", "args": {"target": "u2", "contact_hash": "h" * 64}})
    assert res.status_code == 200 and rpcs(seen)[-1] == ("open_direct_chat", {"target": "u2"})
    res = client.post("/api/account/chats/rpc", json={"token": "t", "fn": "contacts_match", "args": {}})
    assert res.status_code == 200  # sans l'en-tête de l'app : inchangé

"""Version 1.0 de l'app App Store « PartyStore », tour 3 de contrôle (23.12) : correctifs du serveur et de la page, le
binaire de la BETA 240 ne change pas. Le site garde tout :
- la bibliothèque 3D (vendor/three) et le budget de rendu (render-budget.js), chargés par les seuls jeux, ne sont jamais
  servis à l'app ;
- la création du lien personnel « X t'invite sur Party » (« Mes amis dans Party », absent de l'app) est fermée à l'app,
  mais recevoir un lien (preview, claim : InvitedBy.swift, compilé dans l'app) reste ouvert ;
- dans l'app, rien ne propose d'installer Party (bandeau de la page Party, écran « Annonce et maintenance » compris)."""
from pathlib import Path

from fastapi.testclient import TestClient

from app import main, store_app

ROOT = Path(__file__).resolve().parents[1]
STORE_UA = "Mozilla/5.0 (iPhone) AppleWebKit/605.1.15 PartyApp-iOS/1.0.0 PartyStore"
WEB_UA = "Mozilla/5.0 (iPhone) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1"


def test_the_3d_library_of_the_games_is_never_served_to_the_app_but_the_site_keeps_it():
    three = next((ROOT / "app/static/vendor/three").rglob("*.js")).relative_to(ROOT / "app/static").as_posix()
    assert store_app.closed_file("render-budget.js") and store_app.closed_file(three)
    assert not store_app.closed_file("style.css") and not store_app.closed_file("ios-app.js")
    app, web = TestClient(main.app, headers={"User-Agent": STORE_UA}), TestClient(main.app, headers={"User-Agent": WEB_UA})
    for path in ("/static/render-budget.js", "/static-store/render-budget.js", f"/static/{three}", f"/static-store/{three}"):
        r = app.get(path)
        assert r.status_code == 404 and r.json() == {"detail": "Introuvable"}, path
    assert web.get("/static/render-budget.js").status_code == 200
    assert web.get(f"/static/{three}").status_code == 200


def test_the_personal_invite_link_is_closed_to_the_app_but_receiving_a_link_stays_open():
    assert store_app.closed("/api/account/invite")
    assert not store_app.closed("/api/account/invite/preview") and not store_app.closed("/api/account/invite/claim")
    app = TestClient(main.app, headers={"User-Agent": STORE_UA})
    r = app.post("/api/account/invite", json={})
    assert r.status_code == 404 and r.json() == {"detail": "Introuvable"}
    assert app.post("/api/account/invite/preview", json={}).status_code != 404  # la route existe toujours pour l'app
    web = TestClient(main.app, headers={"User-Agent": WEB_UA})
    assert web.post("/api/account/invite", json={}).status_code != 404


def test_the_app_never_offers_to_install_party():
    page = (ROOT / "app/static/index.html").read_text(encoding="utf-8")
    body = page.split("function offerInstall() {", 1)[1].split("\n}\n", 1)[0]
    guard = "if (window.PartyNative || /PartyApp-iOS\\//.test(navigator.userAgent)) return;"
    assert body.lstrip().split("\n")[2].strip() == guard  # avant toute autre condition (après le commentaire)
    served = TestClient(main.app, headers={"User-Agent": STORE_UA}).get("/").text
    assert guard in served


def test_the_personal_invite_card_never_shows_in_the_app():
    """Recette de la BETA 240 : la carte « Inviter dans Party » (lien personnel, « Mes amis dans Party ») restait dans la page
    Réglages du module, derrière les Réglages natifs ; dans l'app App Store, jamais."""
    settings = (ROOT / "web/events/src/components/Settings.tsx").read_text(encoding="utf-8")
    assert "{complete && can('members.invite') && !storeApp ? <AppInviteCard /> : null}" in settings

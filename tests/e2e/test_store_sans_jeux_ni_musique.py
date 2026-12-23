"""Version 1.0 de l'app App Store et de sa BETA (décision de l'admin du 16.12.2026) : ni Jeux ni Musique. Dans un vrai
navigateur, avec l'User-Agent de l'app et le pont natif simulé : toute entrée (lien universel, QR de la soirée ?pin=, code
de jeu ?game=, notification ?tab=music / ?tab=games, onglet natif, message du module, ancien état gardé par un build
précédent) ouvre Événements, sans erreur, sans message, sans jamais appeler une route fermée ; la barre native ne décrit
que les onglets de l'app. Le web garde ses onglets Jeux et Musique."""
from urllib.parse import urlparse

import pytest
pytest.importorskip("playwright.sync_api")

from app import store_app
from tests.e2e.helpers import Server

UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 "
      "PartyApp-iOS/1.0.0")
IPHONE = {"viewport": {"width": 390, "height": 760}, "is_mobile": True, "has_touch": True, "locale": "fr-CH"}
# Pont natif simulé (NativeBridge.swift) et état laissé par un build qui avait encore Jeux et Musique.
BRIDGE = """
window.__tabStates = [];
window.PartyNative = { platform: "ios", tabs: { update: (s) => window.__tabStates.push(JSON.parse(JSON.stringify(s))) } };
localStorage.setItem("vp_install_dismissed", "1"); localStorage.setItem("vp_name", "Léa");
localStorage.setItem("vp_tab", "games"); localStorage.setItem("vp_game", "1234"); localStorage.setItem("vp_music_joined", "1");
"""
APP_TABS = {"events", "chats", "account"}


@pytest.fixture(scope="module")
def server():
    s = Server()
    yield s
    errors = s.errors()
    s.stop()
    assert not errors, errors[-3000:]


def open_app(browser, server, path: str, store: bool = True):
    ctx = browser.new_context(base_url=server.url, user_agent=UA + (" PartyStore" if store else ""), **IPHONE)
    ctx.add_init_script(BRIDGE)
    page = ctx.new_page()
    errors, calls = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: calls.append(urlparse(r.url).path) if store_app.closed(urlparse(r.url).path) else None)
    page.goto(path)
    page.wait_for_function("window.__tabStates.length > 0")
    page.wait_for_timeout(600)
    return ctx, page, errors, calls


def described(page) -> dict:
    page.wait_for_timeout(150)  # les changements sont regroupés à l'image suivante
    return page.evaluate("window.__tabStates.at(-1)")


@pytest.mark.parametrize("path", ["/", "/?pin=123456", "/?game=1234", "/?tab=music", "/?tab=games", "/?tab=games&pet=1",
                                  "/?tab=stats", "/?tab=feedback"])
def test_every_entry_of_the_app_opens_events_without_error_nor_closed_route(browser, server, path):
    ctx, page, errors, calls = open_app(browser, server, path)
    assert page.evaluate("document.body.dataset.tab") == "events"
    assert page.locator("#appTitle").text_content() == "Événements"
    state = described(page)
    assert {t["id"] for t in state["tabs"]} <= APP_TABS and "events" in {t["id"] for t in state["tabs"]}
    assert "music" not in state["native"]
    assert page.locator("#toast").is_hidden() or not (page.locator("#toast").text_content() or "").strip()
    # Ni onglet, ni écran, ni script des jeux et de la Musique dans la page de l'app.
    assert page.locator('[data-tab="music"], [data-tab="games"], [data-view="music"], [data-view="games"]').count() == 0
    assert page.evaluate("typeof refreshGame === 'undefined' && typeof MusicAdmin === 'undefined' && typeof join === 'undefined'")
    # Onglet natif touché (build précédent), page demandée par le module, ponts de la Musique : Événements, sans bruit.
    for tab in ("music", "games", "stats", "host", "feedback"):  # « Ton avis » sorti de l'app aussi (16.12)
        page.evaluate(f"PartyTabs.select('{tab}')")
        assert page.evaluate("document.body.dataset.tab") == "events", tab
        page.evaluate(f"window.postMessage({{ type: 'party-events:open-tab', tab: '{tab}' }}, location.origin)")
        page.wait_for_timeout(100)
        assert page.evaluate("document.body.dataset.tab") == "events", tab
    page.evaluate("joinMusicByCode('123456'); PartyMusic.check(); PartyMusic.leave();")
    page.wait_for_timeout(300)
    assert {t["id"] for t in described(page)["tabs"]} <= APP_TABS
    assert page.evaluate("document.body.dataset.tab") == "events"
    assert errors == [] and calls == []
    ctx.close()


def test_the_host_keeps_announcements_in_the_app_without_music_tools_nor_feedback(browser, server):
    """L'hôte garde « Annonce et maintenance » dans l'app ; la Musique et, depuis le 16.12, « Ton avis » / « Retours »
    (boîte de réception) se gèrent sur le site : ni écran, ni ligne, ni appel à /api/feedback ou /api/admin/feedback."""
    ctx, page, errors, calls = open_app(browser, server, "/")
    # Hôte : compte admin et session admin ouverte (sans nouvelle demande au serveur de test).
    page.evaluate("() => { account = { name: 'Hôte', admin: true }; adminSession = true; adminFailedAt = Date.now(); fbSyncRole(); }")
    state = described(page)
    assert state["host"] is True and "music" not in state["native"]
    assert {t["id"] for t in state["tabs"]} <= APP_TABS
    page.evaluate("showTab('notice')")
    assert page.evaluate("document.body.dataset.tab") == "notice" and page.locator("#noticeAdmin").is_visible()
    for tab in ("host", "music", "games", "feedback"):
        page.evaluate(f"showTab('{tab}')")
        assert page.evaluate("document.body.dataset.tab") == "events", tab
    assert described(page)["feedback"] is None and page.locator('[data-view="feedback"], #fbAiConsent').count() == 0
    assert errors == [] and calls == []
    ctx.close()


def test_the_web_keeps_its_games_and_music_tabs(browser, server):
    ctx = browser.new_context(base_url=server.url, user_agent=UA, **IPHONE)  # BETA d'avant / navigateur : sans « PartyStore »
    page = ctx.new_page()
    page.goto("/?tab=games")
    page.wait_for_function("document.body.dataset.tab === 'games'")
    assert page.locator('#tabs [data-tab="games"]').is_visible()
    assert page.locator('#tabs [data-tab="music"]').count() == 1
    page.evaluate("showTab('music')")
    assert page.evaluate("document.body.dataset.tab") == "music"
    ctx.close()

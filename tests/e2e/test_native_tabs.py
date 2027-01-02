"""App iOS native (ios/) : la barre d'onglets est une vraie UITabBar. La page reste la référence de son contenu :
elle masque sa propre barre et décrit ses onglets (libellés, onglet actif, badges, plein écran) à l'app, qui lui
renvoie les touchers via PartyTabs.select().

On simule le pont natif (window.PartyNative.tabs, injecté par NativeBridge.swift avant les scripts de la page)."""
import pytest
pytest.importorskip("playwright.sync_api")

from tests.e2e.helpers import Server

IPHONE = {"viewport": {"width": 390, "height": 760}, "screen": {"width": 390, "height": 844},
          "user_agent": ("Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X) AppleWebKit/605.1.15 "
                         "(KHTML, like Gecko) Mobile/15E148 PartyApp-iOS/1.0.0"),
          "is_mobile": True, "has_touch": True, "device_scale_factor": 3, "locale": "fr-CH"}
NATIVE_BRIDGE = """
Object.defineProperty(navigator, "standalone", { get: () => true, configurable: true });
window.__tabStates = [];
window.PartyNative = { platform: "ios", tabs: { update: (s) => window.__tabStates.push(JSON.parse(JSON.stringify(s))) } };
localStorage.setItem("vp_install_dismissed", "1"); localStorage.setItem("vp_name", "Léa"); localStorage.setItem("vp_games_terms", "1");
"""


@pytest.fixture(scope="module")
def server():
    s = Server()
    yield s
    errors = s.errors()
    s.stop()
    assert not errors, errors[-3000:]


@pytest.fixture
def app(browser, server):
    ctx = browser.new_context(base_url=server.url, **IPHONE)
    ctx.add_init_script(NATIVE_BRIDGE)
    page = ctx.new_page()
    page.goto("/")
    page.wait_for_function("window.__tabStates.length > 0")
    yield page
    ctx.close()


def last_state(page):
    page.wait_for_timeout(150)  # les changements sont regroupés à l'image suivante
    return page.evaluate("window.__tabStates[window.__tabStates.length - 1]")


def active(state):
    return [t["id"] for t in state["tabs"] if t["active"]]


def as_guest_plus(page):
    """Compte Guest+ (droit « Écrire un avis ») : l'onglet « Ton avis » s'affiche (le droit lui-même est vérifié
    par le serveur, voir test_feedback_tab.py)."""
    page.evaluate("account = { name: 'Léa', feedback: true }; fbSyncAccess(); chatsSyncAccess();")


def test_page_hides_its_own_tab_bar_and_describes_the_tabs(app):
    state = last_state(app)
    # Onglet Zicou (4.11) entre Jeux et Événements ; « Ton avis » n'est plus dans la barre (ligne des Réglages).
    assert [t["id"] for t in state["tabs"]] == ["music", "games", "pet", "events", "account"]
    assert state["feedback"]["allowed"] is False
    as_guest_plus(app)
    state = last_state(app)
    assert [t["id"] for t in state["tabs"]] == ["music", "games", "pet", "events", "chats", "account"]
    assert [t["label"] for t in state["tabs"]][4] == "Discussions"
    assert [t["label"] for t in state["tabs"]][:3] == ["Musique", "Jeux", "Zicou"]
    assert state["feedback"] == {"allowed": True, "label": "Ton avis", "badge": None}
    assert active(state) == ["events"] and state["hidden"] is False  # l'app s'ouvre sur Événements (avis fb95d317cb64)
    assert app.evaluate("document.documentElement.classList.contains('native-tabs')")
    assert app.evaluate("document.getElementById('tabs').getBoundingClientRect().height") == 0
    # Le bas de page n'est plus réservé à la barre web : la barre native est sous la vue web, pas par-dessus.
    assert app.evaluate("parseFloat(getComputedStyle(document.body).paddingBottom)") <= 32


def test_native_selection_switches_the_tab_like_a_touch(app):
    app.evaluate("PartyTabs.select('games')")
    app.wait_for_function("document.body.dataset.tab === 'games'")
    assert active(last_state(app)) == ["games"]
    as_guest_plus(app)
    # Réglages › Ton avis (sans bouton dans la barre) : la page l'ouvre, l'app le dessine en natif sous Réglages.
    # (session admin simulée : pas de nouvelle demande au serveur de test, qui ne la confirmerait pas)
    app.evaluate("() => { adminFailedAt = Date.now(); PartyTabs.select('feedback'); }")
    app.wait_for_function("document.body.dataset.tab === 'feedback'")
    state = last_state(app)
    assert active(state) == ["account"] and state["screen"] == "feedback"
    app.evaluate("PartyTabs.select('pet')")
    app.wait_for_function("document.body.dataset.tab === 'pet'")
    assert active(last_state(app)) == ["pet"]


def test_badges_follow_the_page(app):
    as_guest_plus(app)
    app.evaluate("document.getElementById('gameDot').classList.remove('hidden')")
    games = next(t for t in last_state(app)["tabs"] if t["id"] == "games")
    assert games["badge"] == ""  # un point (« ● ») : badge sans texte
    # Réponses reçues à « Ton avis » : pastille sur Réglages et sur la ligne « Ton avis » des Réglages natifs.
    app.evaluate("fbUnseen = 3; fbBadge()")
    state = last_state(app)
    assert next(t for t in state["tabs"] if t["id"] == "account")["badge"] == "3"
    assert state["feedback"]["badge"] == "3"
    # Le Zicou a besoin de toi (coffre, faim, cadeau d'ami) : un point sur son onglet, jamais un chiffre.
    app.evaluate("ZicouHome.petChanged({ stage: 'baby', emotion: 'happy', name: 'Zicou', gen: 1, daily: { chest: { state: 'ready' } } }, [])")
    assert next(t for t in last_state(app)["tabs"] if t["id"] == "pet")["badge"] == ""
    app.evaluate("document.getElementById('gameDot').classList.add('hidden')")
    games = next(t for t in last_state(app)["tabs"] if t["id"] == "games")
    assert games["badge"] is None


def test_full_screen_game_hides_the_native_tab_bar(app):
    app.evaluate("document.body.classList.add('pyr-full')")
    assert last_state(app)["hidden"] is True
    app.evaluate("document.body.classList.remove('pyr-full')")
    assert last_state(app)["hidden"] is False


def test_events_coming_soon_is_reported(app):
    app.evaluate("document.documentElement.classList.add('events-soon')")
    events = next(t for t in last_state(app)["tabs"] if t["id"] == "events")
    assert events["soon"] is True


def test_native_shell_skips_the_home_screen_height_fix(app):
    # Le correctif « app installée » (ios-app.js) agrandit la page à la hauteur de l'écran physique ; dans l'app
    # native la vue web s'arrête au-dessus de la barre d'onglets : la page ne doit pas défiler pour rien.
    assert not app.evaluate("document.documentElement.classList.contains('ios-app')")


def test_without_the_native_bridge_nothing_changes(browser, server):
    ctx = browser.new_context(base_url=server.url, **IPHONE)
    page = ctx.new_page()
    page.goto("/")
    assert page.locator("#tabs").is_visible()
    assert not page.evaluate("document.documentElement.classList.contains('native-tabs')")
    assert page.evaluate("typeof window.PartyTabs") == "undefined"
    ctx.close()


def test_music_is_native_for_everyone_and_the_host_keeps_his_tools(app):
    # L'onglet Musique est natif pour tous ; l'app propose à l'hôte « Gérer la soirée » (page web et ses réglages).
    assert last_state(app)["native"] == ["music", "feedback", "chats", "account"] and last_state(app)["host"] is False
    # L'hôte : compte admin et session admin ouverte (fbIsAdmin) ; le libellé « Retours » relance la description.
    app.evaluate("() => { account = { ...(account || {}), admin: true }; adminSession = true; fbShare(); }")
    state = last_state(app)
    # Admin : « Retours » reste la Boîte de réception de la page (02.12), jamais l'ancien écran natif.
    assert state["native"] == ["music", "chats", "account"] and state["host"] is True
    assert state["feedback"]["label"] == "Retours" and state["feedback"]["allowed"] is True
    # Ouverte depuis les Réglages natifs : rien d'allumé dessous, sinon l'app la couvrirait de ses Réglages natifs.
    # (session admin simulée : pas de nouvelle demande au serveur de test, qui ne la confirmerait pas)
    app.evaluate("() => { adminFailedAt = Date.now(); PartyTabs.select('feedback'); }")
    state = last_state(app)
    assert state["screen"] == "feedback" and active(state) == []


@pytest.mark.parametrize("store", [True, False])
def test_store_app_hides_simulated_gambling_games(browser, server, store):
    """App de l'App Store (« PartyStore » dans l'User-Agent) : version 1.0 (16.12), ni Jeux ni Musique, ni dans la page ni
    dans la barre native ; l'onglet Jeux touché (build précédent) ouvre Événements. Sans « PartyStore » : tous les jeux et
    l'onglet Musique."""
    ua = IPHONE["user_agent"] + (" PartyStore" if store else "")
    ctx = browser.new_context(base_url=server.url, **{**IPHONE, "user_agent": ua})
    ctx.add_init_script(NATIVE_BRIDGE)
    page = ctx.new_page()
    page.goto("/")
    page.wait_for_function("window.__tabStates.length > 0")
    page.evaluate("PartyTabs.select('games')")
    if store:
        page.wait_for_timeout(150)
        tabs = [t["id"] for t in page.evaluate("window.__tabStates.at(-1)")["tabs"]]
        assert page.evaluate("document.body.dataset.tab") == "events"
        assert "games" not in tabs and "music" not in tabs and page.locator("#gHome").count() == 0
        ctx.close()
        return
    # Les jeux à plusieurs se lancent dans la salle de jeux (accueil du 15.11.2026).
    page.locator('#gHome [data-create="room"]').click()
    page.wait_for_selector('[data-room-pick="quiz"]', state="visible")
    for kind in ("casino", "blackjack", "pyramid", "never", "whoof", "roulette"):
        assert page.locator(f'[data-room-pick="{kind}"]').count() == (0 if store else 1)
    tabs = [t["id"] for t in page.evaluate("window.__tabStates.at(-1)")["tabs"]]
    assert ("music" in tabs) is (not store)
    ctx.close()


def test_discussions_tab_opens_the_group_chats_of_the_events_module(app):
    # Avis n°10 : 6e onglet « Discussions », réservé aux comptes connectés ; il ouvre /chats dans le même module.
    assert "chats" not in [t["id"] for t in last_state(app)["tabs"]]
    as_guest_plus(app)
    app.evaluate("PartyTabs.select('chats')")
    app.wait_for_function("document.body.dataset.tab === 'chats'")
    assert active(last_state(app)) == ["chats"]
    assert app.evaluate("document.getElementById('appTitle').textContent") == "Discussions"
    # Module déjà chargé (l'app s'ouvre sur Événements) : il change de page sans recharger le cadre.
    app.wait_for_function("frameAt === '/chats'")
    assert app.evaluate("!document.querySelector('.events-panel').classList.contains('hidden')")
    # Retour aux Événements : la liste des événements, pas la discussion.
    app.evaluate("PartyTabs.select('events')")
    app.wait_for_function("document.body.dataset.tab === 'events'")
    assert app.evaluate("frameAt") == "/"
    # Déconnexion : l'onglet disparaît.
    app.evaluate("account = null; chatsSyncAccess();")
    assert "chats" not in [t["id"] for t in last_state(app)["tabs"]]


def test_discussions_badge_counts_unread_messages_of_all_groups(app):
    # La page lit /api/account/chats (relais de my_chats) et additionne les non-lus ; la barre native la reprend.
    app.route("**/api/account/chats", lambda route: route.fulfill(json={"chats": [{"id": "a", "unread": 2}, {"id": "b", "unread": 3}]}))
    app.evaluate("""account = { name: 'Léa' }; supabaseToken = () => 'jeton'; freshToken = async () => 'jeton';
                    chatsSyncAccess(); refreshChatsBadge();""")
    app.wait_for_function("!document.getElementById('chatsBadge').classList.contains('hidden')")
    chats = next(t for t in last_state(app)["tabs"] if t["id"] == "chats")
    assert chats["badge"] == "5"


def test_wide_screen_in_the_app_keeps_no_room_for_the_hidden_web_rail(browser, server):
    """iPhone Duo déplié (retour du 19.11) : au-delà de 900 px, la page gardait 112 px à gauche pour sa barre web
    verticale, cachée dans l'app ; l'écran avait une bande vide à gauche. Les Événements partaient aussi à 96 px."""
    ctx = browser.new_context(base_url=server.url, **{**IPHONE, "viewport": {"width": 1000, "height": 760},
                                                     "screen": {"width": 1000, "height": 844}})
    ctx.add_init_script(NATIVE_BRIDGE)
    page = ctx.new_page()
    page.goto("/")
    page.wait_for_function("window.__tabStates.length > 0")
    assert page.evaluate("parseFloat(getComputedStyle(document.body).paddingLeft)") <= 32
    page.evaluate("PartyTabs.select('events')")
    page.wait_for_function("document.body.dataset.tab === 'events'")
    assert page.evaluate("document.querySelector('.events-panel').getBoundingClientRect().left") == 0
    ctx.close()


def test_back_of_the_duo_vertical_bar_follows_the_page_stack(app):
    """iPhone Duo (retour du 19.11) : « Retour » en haut de la barre verticale. La page dit à l'app s'il y a un écran
    derrière (state.back) et PartyTabs.back() referme la couche du dessus."""
    assert last_state(app)["back"] is False
    app.evaluate("document.getElementById('installSheet').classList.remove('hidden')")
    app.wait_for_function("window.__tabStates[window.__tabStates.length - 1].back === true")
    app.evaluate("PartyTabs.back()")
    app.wait_for_function("document.getElementById('installSheet').classList.contains('hidden')")
    app.wait_for_function("window.__tabStates[window.__tabStates.length - 1].back === false")


# Module Événements simulé : iframe de même origine, html / body en overflow: hidden (postbuild.mjs), formulaire dans un
# conteneur à défilement (ScrollView de react-native-web), un champ en haut et un champ sous le futur clavier.
FRAME_FORM = """() => new Promise((done) => {
  const f = document.createElement('iframe');
  f.id = 'kbFrame';
  f.style.cssText = 'position:fixed;inset:0;width:100%;height:100%;border:0;z-index:99';
  f.srcdoc = '<style>html,body{height:100%;margin:0;overflow:hidden}</style>'
    + '<div id="scroller" style="height:100%;overflow-y:auto"><input id="top" style="display:block;margin:20px">'
    + '<div style="height:560px"></div><input id="low" style="display:block;margin:0 20px">'
    + '<div style="height:900px"></div></div>';
  f.onload = () => done();
  document.body.appendChild(f);
})"""


def test_keyboard_brings_back_the_field_hidden_by_the_shrinking_web_view(app):
    """Clavier (lot C2, 23.12) : l'app raccourcit la vue web jusqu'au clavier APRÈS le toucher du champ ; WebKit ne
    remontait plus le champ qui était sous le futur clavier (« Chercher un lieu » du formulaire, caché). ios-app.js le
    remet au milieu de la partie visible, par son conteneur à défilement seulement (jamais html / body du module, qui
    resteraient décalés clavier fermé) ; un champ resté visible (Titre) ne bouge pas. Essai réel : ClavierBandeUITests."""
    app.evaluate(FRAME_FORM)
    frame = app.frame_locator("#kbFrame")
    child = next(f for f in app.frames if f.parent_frame is not None and f.url == "about:srcdoc")
    box = lambda sel: child.evaluate(f"document.querySelector('{sel}').getBoundingClientRect().toJSON()")
    # Champ du haut : reste à sa place quand la vue web rétrécit.
    frame.locator("#top").focus()
    top = box("#top")
    app.set_viewport_size({"width": 390, "height": 470})
    app.wait_for_timeout(300)
    assert box("#top")["top"] == top["top"]
    app.set_viewport_size({"width": 390, "height": 760})
    app.wait_for_timeout(300)
    # Champ du bas, visible avant le clavier (≈ 600 px), sous le haut du clavier une fois la vue web rétrécie.
    frame.locator("#low").focus()
    assert box("#low")["bottom"] < 760
    app.set_viewport_size({"width": 390, "height": 470})
    app.wait_for_timeout(300)
    low, height = box("#low"), child.evaluate("innerHeight")
    assert height == 470
    assert 0 <= low["top"] and low["bottom"] <= height, (low, height)
    assert abs((low["top"] + low["bottom"]) / 2 - height / 2) <= 2  # au milieu, comme WebKit
    # Seul le conteneur a défilé : html / body du module (overflow: hidden) jamais.
    assert child.evaluate("[document.documentElement.scrollTop, document.body.scrollTop]") == [0, 0]
    assert child.evaluate("document.getElementById('scroller').scrollTop") > 0

"""Salle de jeux, « Coups de cœur » (demande de l'admin, 01.01.2027) : tout en haut, en grand, Divan, Pyramide, Président et
Poker, dans cet ordre, chacun une seule fois ; même geste que les tuiles (l'animateur lance, un participant vote, « ? » à
côté) ; « Nouveau » sur le poker. App App Store (classe party-store) : seulement les jeux qu'elle a, Divan et Président."""
import pytest
pytest.importorskip('playwright.sync_api')
from playwright.sync_api import expect
from tests.e2e.helpers import Phone, Server, wait_state

FAVS = ['divan', 'pyramid', 'president', 'poker']
# Page de l'app App Store simulée dans le navigateur (seul le script le voit : le serveur reçoit le navigateur) (la vraie page de l'app ne charge plus les jeux depuis la 1.0) ; case
# des conditions des jeux déjà cochée.
STORE_PAGE = ("const ua = navigator.userAgent + ' PartyStore'; Object.defineProperty(navigator, 'userAgent', { get: () => ua });"
              "localStorage.setItem('vp_games_terms', '1');")  # ios-app.js pose alors la classe party-store


@pytest.fixture
def phones(browser):
    server = Server()
    made = []

    def make(name, device='iphone'):
        p = Phone(browser, server, name, device)
        made.append(p)
        return p
    yield make
    errors = [e for p in made for e in p.errors]
    for p in made:
        p.close()
    server_errors = server.errors()
    server.stop()
    assert not server_errors, server_errors[-3000:]
    assert not errors, '\n'.join(errors)


def fav_types(page, attr):
    return page.eval_on_selector_all(f'#gamePlay .g-room-favs [{attr}]', f"(els) => els.map((e) => e.getAttribute('{attr}'))")


def test_favourites_come_first_the_host_launches_and_a_participant_votes(phones):
    boby = phones('Boby')
    code = boby.create('room')
    lea = phones('Lea')
    lea.join(code)
    lea.act('join')
    for p, attr in ((boby, 'data-room-pick'), (lea, 'data-room-vote')):
        expect(p.page.locator('#gamePlay .g-room-cat').first).to_have_attribute('data-cat', 'coeur')
        expect(p.page.locator('#gamePlay .g-room-favs .g-room-cat-h')).to_have_text('❤️ Coups de cœur')
        assert fav_types(p.page, attr) == FAVS
        for t in FAVS:  # une seule fois : pas répété dans sa catégorie
            assert p.page.locator(f'#gamePlay [{attr}="{t}"]').count() == 1, t
        assert p.page.locator('#gamePlay button button').count() == 0
        expect(p.page.locator(f'#gamePlay .g-fav[{attr}="poker"] .g-new')).to_have_text('Nouveau')
        expect(p.page.locator(f'#gamePlay .g-fav[{attr}="divan"] .g-new')).to_have_count(0)
        expect(p.page.locator(f'#gamePlay .g-fav[{attr}="president"] .g-fav-hook')).to_be_visible()
    # Deux colonnes au téléphone : Divan et Pyramide sur la même ligne, Président dessous.
    # Chaque couverture du catalogue doit se charger, y compris celles hors écran.
    images = lea.page.locator('#gamePlay .g-cover-art')
    assert images.count() == lea.page.locator('#gamePlay [data-room-vote]').count()
    images.evaluate_all("imgs => Promise.all(imgs.map(img => { img.loading = 'eager'; return img.decode(); }))")
    box = {t: boby.page.locator(f'#gamePlay .g-fav[data-room-pick="{t}"]').bounding_box() for t in FAVS}
    assert abs(box['divan']['y'] - box['pyramid']['y']) < 2 and box['president']['y'] > box['divan']['y'] + box['divan']['height'] - 1
    assert all(b['height'] >= 44 and b['width'] >= 140 for b in box.values())
    # Le « ? » ouvre les règles sans voter.
    lea.page.locator('#gamePlay .g-fav-cell:has([data-room-vote="divan"]) .g-room-help').click()
    expect(lea.page.locator('#rulesModal')).to_be_visible()
    lea.page.locator('#rulesModal [data-rules-close]').last.click()
    expect(lea.page.locator('#gamePlay [data-room-vote="divan"]')).to_have_attribute('aria-pressed', 'false')
    # Vote d'un participant, vu de l'animateur ; la tuile n'est pas recréée (son entrée animée ne rejoue pas).
    boby.page.evaluate("document.querySelector('#gamePlay .g-fav[data-room-pick=\"president\"]').__kept = 1")
    lea.tap('#gamePlay [data-room-vote="president"]')
    expect(lea.page.locator('#gamePlay [data-room-vote="president"]')).to_have_attribute('aria-pressed', 'true')
    expect(boby.page.locator('#gamePlay .g-fav[data-room-pick="president"] .g-room-votes')).to_have_text('1')
    assert boby.page.evaluate("document.querySelector('#gamePlay .g-fav[data-room-pick=\"president\"]').__kept") == 1
    # La feuille du poker garde l'étiquette « Nouveau » (carte recopiée).
    boby.page.evaluate("openRoomSheet('poker')")
    expect(boby.page.locator('.g-room-sheet .g-new')).to_have_text('Nouveau')
    boby.page.evaluate('closeRoomSheet(true)')
    # L'animateur lance depuis une grande tuile.
    boby.tap('#gamePlay .g-fav[data-room-pick="divan"]')
    boby.tap('.g-room-sheet [data-create="divan"]')
    wait_state(lea, lambda g: g.get('type') == 'divan', timeout=10)


def test_the_store_app_keeps_only_its_favourites(phones):
    boby = phones('Boby')
    boby.ctx.add_init_script(STORE_PAGE)
    code = boby.create('room')
    lea = phones('Lea')
    lea.ctx.add_init_script(STORE_PAGE)
    lea.join(code)
    lea.act('join')
    assert fav_types(boby.page, 'data-room-pick') == ['divan', 'president']
    expect(lea.page.locator('#gamePlay .g-room-favs [data-room-vote]')).to_have_count(2)
    assert fav_types(lea.page, 'data-room-vote') == ['divan', 'president']
    for t in ('pyramid', 'poker'):
        assert boby.page.locator(f'#gamePlay [data-room-pick="{t}"]').count() == 0

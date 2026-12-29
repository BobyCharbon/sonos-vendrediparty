"""Président, demande du 28.12 (vrai navigateur) : « À toi de jouer » bien visible (bandeau + annonce plein écran),
coup conseillé encadré, « Passer » grisé dès qu'une carte est choisie (« Effacer » reste), et l'animateur saute le
tour d'un joueur trop long (avec confirmation)."""
import httpx
import pytest
pytest.importorskip('playwright.sync_api')
from playwright.sync_api import expect
from tests.e2e.helpers import Phone, Server, wait_state


@pytest.fixture
def table(browser):
    server = Server()
    phones = [Phone(browser, server, name) for name in ('Alice', 'Bob', 'Chloe')]
    yield server, phones
    errors = [e for p in phones for e in p.errors]
    for p in phones:
        p.close()
    server_errors = server.errors()
    server.stop()
    assert not server_errors, server_errors[-3000:]
    assert not errors, '\n'.join(errors)


def move(server, phone, action, cards=()):
    pres = phone.state()['president']
    r = httpx.post(f'{server.url}/api/games/{phone.code}', json={
        'guest_id': phone.gid, 'name': phone.name, 'action': action, 'values': list(cards), 'guess': pres['token']}, timeout=10)
    assert r.status_code == 200, r.text


def test_turn_hint_pass_guard_and_host_skip(table):
    server, (alice, bob, chloe) = table
    code = alice.create('president')
    for p in (bob, chloe):
        p.join(code)
    wait_state(alice, lambda g: len(g['players']) == 3)
    for p in (alice, bob, chloe):  # compte les annonces « À toi de jouer » (elles s'effacent en 1,3 s)
        p.page.evaluate("""() => { window.__splash = 0; new MutationObserver(m => m.forEach(r => r.addedNodes.forEach(n => {
            if (n.classList?.contains('pr-splash')) window.__splash++; }))).observe(document.body, {childList: true}); }""")
    alice.tap('[data-gact="start"]')
    wait_state(alice, lambda g: g['phase'] == 'play')
    phones = {p.pid(): p for p in (alice, bob, chloe)}
    move(server, phones[alice.state()['president']['turn']], 'prplay', ['3C'])

    nxt = phones[alice.state()['president']['turn']]
    page = nxt.page
    # retour du 29.12 : bandeau doré en haut de la table, chez ce joueur seulement
    expect(page.locator('.pr-game > .pr-yourturn')).to_contain_text('À toi de jouer')
    for other in phones.values():
        if other is not nxt:
            expect(other.page.locator('.pr-yourturn')).to_have_count(0)
    page.wait_for_timeout(1500)  # après l'annonce plein écran
    nxt.shot('president-a-toi')
    page.evaluate("document.querySelector('#gamePlay').scrollTop = 500")
    nxt.shot('president-a-toi-defile')
    top = page.evaluate("[document.querySelector('#gTop').getBoundingClientRect().bottom, document.querySelector('.pr-yourturn').getBoundingClientRect().top]")
    assert top[1] >= top[0] - 14, top  # le bandeau reste visible sous la barre du jeu
    page.evaluate("document.querySelector('#gamePlay').scrollTop = 0")
    page.wait_for_function('window.__splash > 0', timeout=5000)
    hint = nxt.state()['president']['hint']
    if hint.get('pass'):
        expect(page.locator('[data-pr="pass"].pr-hint')).to_be_visible()
    else:
        expect(page.locator('.pr-card.pr-hint')).to_have_count(len(hint['cards']))
        expect(page.locator('.pr-selection-note')).to_contain_text('Conseil')
    nxt.shot('president-conseil')
    expect(page.locator('[data-pr="pass"]')).to_be_enabled()
    page.locator('[data-pr-card]').first.click()
    expect(page.locator('[data-pr="pass"]')).to_be_disabled()  # une carte choisie : « Passer » grisé
    expect(page.locator('[data-pr="clear"]')).to_be_visible()
    page.locator('[data-pr="clear"]').click()
    expect(page.locator('[data-pr="pass"]')).to_be_enabled()

    if nxt is alice:  # l'animateur ne saute pas son propre tour : il passe, au suivant d'attendre
        move(server, alice, 'prpass')
    slow = phones[alice.state()['president']['turn']]
    assert slow is not alice
    others = [p for p in (bob, chloe) if p is not slow]
    expect(others[0].page.locator('[data-pr="skip"]')).to_have_count(0)  # seul l'animateur le voit
    skip = alice.page.locator('[data-pr="skip"]')
    expect(skip).to_have_attribute('aria-label', f'Sauter le tour de {slow.name}')
    # retour du 29.12 : une pastille sur l'avatar du joueur qui a la main, plus de grand bouton sous la table
    expect(alice.page.locator('.pr-seat.pr-turn [data-pr="skip"]')).to_have_count(1)
    box = skip.bounding_box()
    assert box['width'] <= 34 and box['height'] <= 34, box
    alice.shot('president-sauter')
    alice.page.once('dialog', lambda d: d.accept())
    skip.click()
    wait_state(alice, lambda g: phones.get(g['president']['turn']) is not slow)
    expect(alice.page.locator('.pr-notice')).to_contain_text(f"L'animateur saute le tour de {slow.name}")


def test_a_full_hand_ends_on_a_ranking_with_round_points(table):
    server, (alice, bob, chloe) = table
    code = alice.create('president')
    for p in (bob, chloe):
        p.join(code)
    wait_state(alice, lambda g: len(g['players']) == 3)
    alice.tap('[data-gact="start"]')
    wait_state(alice, lambda g: g['phase'] == 'play')
    phones = {p.pid(): p for p in (alice, bob, chloe)}
    for _ in range(300):  # chacun suit le conseil ; à l'ouverture, sa plus petite carte (le 2 en dernier)
        g = alice.state()
        if g['phase'] == 'end':
            break
        who = phones[g['president']['turn']]
        pres = who.state()['president']
        hint = pres['hint'] or {}
        if hint.get('cards'):
            move(server, who, 'prplay', hint['cards'])
        elif pres['pile']:
            move(server, who, 'prpass')
        else:
            hand = sorted(pres['hand'], key=lambda c: (c['value'] == 12, c['joker'], c['value']))
            move(server, who, 'prplay', [hand[0]['id']])
    wait_state(alice, lambda g: g['phase'] == 'end')
    page = alice.page
    rows = page.locator('.pr-ranking li')
    expect(rows).to_have_count(3)
    expect(rows.first.locator('.pr-gain')).to_have_text('+2 cette manche')
    expect(page.locator('.pr-finish .pr-note').first).to_contain_text('Points cumulés')
    page.wait_for_timeout(4500)  # la couronne du Président s'efface
    alice.shot('president-classement')


def test_the_turn_announcement_shows_even_with_reduced_motion(table, browser):
    server, (alice, bob, chloe) = table
    code = alice.create('president')
    for p in (bob, chloe):
        p.join(code)
    wait_state(alice, lambda g: len(g['players']) == 3)
    for p in (alice, bob, chloe):
        p.page.emulate_media(reduced_motion='reduce')
        p.page.evaluate("""() => { window.__splashMs = 0; new MutationObserver(m => m.forEach(r => r.addedNodes.forEach(n => {
            if (n.classList?.contains('pr-splash')) { const t0 = performance.now();
              new MutationObserver((_, o) => { if (!n.isConnected) { window.__splashMs = performance.now() - t0; o.disconnect(); } })
                .observe(document.body, {childList: true}); } }))).observe(document.body, {childList: true}); }""")
    alice.tap('[data-gact="start"]')
    wait_state(alice, lambda g: g['phase'] == 'play')
    phones = {p.pid(): p for p in (alice, bob, chloe)}
    move(server, phones[alice.state()['president']['turn']], 'prplay', ['3C'])
    nxt = phones[alice.state()['president']['turn']]
    nxt.page.wait_for_function('window.__splashMs > 0', timeout=6000)
    assert nxt.page.evaluate('window.__splashMs') > 800  # lisible, pas effacée aussitôt


def test_a_player_gets_up_and_comes_back_from_the_menu(table):
    server, (alice, bob, chloe) = table
    code = alice.create('president')
    for p in (bob, chloe):
        p.join(code)
    wait_state(alice, lambda g: len(g['players']) == 3)
    alice.tap('[data-gact="start"]')
    wait_state(alice, lambda g: g['phase'] == 'play')
    page = bob.page
    page.locator('.g-burger').click()
    page.get_by_role('button', name='☕ Je me lève').click()
    expect(page.locator('.g-away-banner')).to_contain_text("Tu es absent·e : le jeu passe pour toi")
    wait_state(alice, lambda g: any(p['away'] for p in g['players']))
    expect(alice.page.locator('.pr-seat', has_text='Bob').locator('small')).to_have_text('Absent ☕')
    assert alice.state()['president']['turn'] != bob.pid()  # la table ne l'attend jamais
    bob.shot('president-absent')
    page.locator('.g-away-banner [data-gact="back"]').click()
    expect(page.locator('.g-away-banner')).to_have_count(0)
    wait_state(alice, lambda g: not any(p['away'] for p in g['players']))

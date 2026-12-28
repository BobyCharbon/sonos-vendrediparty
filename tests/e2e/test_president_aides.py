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
    expect(page.locator('.pr-controls-turn .pr-turn-banner')).to_have_text('🔔 À toi de jouer !')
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
    expect(skip).to_contain_text(f'Sauter le tour de {slow.name}')
    alice.shot('president-sauter')
    alice.page.once('dialog', lambda d: d.accept())
    skip.click()
    wait_state(alice, lambda g: phones.get(g['president']['turn']) is not slow)
    expect(alice.page.locator('.pr-notice')).to_contain_text(f"L'animateur saute le tour de {slow.name}")

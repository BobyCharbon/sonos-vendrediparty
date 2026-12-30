"""Président à la table (vrai navigateur) : le dernier coup est en surbrillance et ce que chacun a posé dans le pli en
cours reste visible sous sa place ; un nouveau pli repart de zéro."""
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


def lowest_single(phone, above):
    """Plus petite carte seule (sans joker ni 2, qui fermerait le pli) au-dessus de la valeur, ou None."""
    hand = phone.state()['president']['hand']
    return next((c['id'] for c in hand if not c['joker'] and above < c['value'] < 12), None)


def test_last_play_is_highlighted_and_previous_plays_of_the_trick_stay_visible(table):
    server, (alice, bob, chloe) = table
    code = alice.create('president')
    for p in (bob, chloe):
        p.join(code)
    wait_state(alice, lambda g: len(g['players']) == 3)
    alice.tap('[data-gact="start"]')
    wait_state(alice, lambda g: g['phase'] == 'play')
    phones = {p.pid(): p for p in (alice, bob, chloe)}

    played = []  # coups du pli en cours : (prénom, carte)
    for _ in range(15):
        if len(played) == 3:
            break
        pres = alice.state()['president']
        who = phones[pres['turn']]
        pile = pres['pile']
        card = lowest_single(who, pile['value'] if pile else -1)
        if card and (not pile or len(pile['cards']) == 1):
            move(server, who, 'prplay', [card])
            played.append((who.name, card))
        else:
            move(server, who, 'prpass')
        if alice.state()['president']['pile'] is None:
            played = []  # pli ramassé : on repart de zéro, comme la table
    assert len(played) == 3

    page = alice.page
    expect(page.locator('.pr-pile.pr-latest')).to_be_visible()
    expect(page.locator('.pr-last-tag')).to_have_text('Dernier coup')
    expect(page.locator('.pr-table-caption')).to_contain_text('Tu as posé' if played[-1][0] == alice.name else played[-1][0])
    # Maquette Cascade (30.12) : ce que chacun a fait est sous sa place (ou à côté de « Ta main » pour moi), le dernier
    # coup en or ; jamais le contenu d'une main.
    # (ma place, invisible sur le tapis, n'est pas comptée : mon coup est à côté de « Ta main » ; celui qui réfléchit garde le sien)
    expect(page.locator('#game .pr-seat:not(.pr-is-me) .pr-did-play, #game .pr-my-did .pr-did-play')).to_have_count(3)
    expect(page.locator('#game .pr-seat:not(.pr-is-me) .pr-did-last, #game .pr-my-did .pr-did-last')).to_have_count(1)
    alice.shot('president-trail')


def test_a_played_card_flies_to_the_table(table):
    server, (alice, bob, chloe) = table
    code = alice.create('president')
    for p in (bob, chloe):
        p.join(code)
    wait_state(alice, lambda g: len(g['players']) == 3)
    alice.tap('[data-gact="start"]')
    wait_state(alice, lambda g: g['phase'] == 'play')
    alice.page.evaluate("""() => {
        window.__flights = 0;
        const animate = Element.prototype.animate;
        Element.prototype.animate = function (...args) {
            if (this.classList?.contains('pr-card')) window.__flights++;
            return animate.apply(this, args);
        };
    }""")
    phones = {p.pid(): p for p in (alice, bob, chloe)}
    starter = phones[alice.state()['president']['turn']]
    move(server, starter, 'prplay', ['3C'])
    alice.page.wait_for_function("window.__flights > 0", timeout=5000)
    expect(alice.page.locator('.pr-pile.pr-latest .pr-card')).to_have_count(1)


def test_a_two_closing_the_trick_is_announced_and_swept(table):
    server, (alice, bob, chloe) = table
    code = alice.create('president')
    for p in (bob, chloe):
        p.join(code)
    wait_state(alice, lambda g: len(g['players']) == 3)
    alice.tap('[data-gact="start"]')
    wait_state(alice, lambda g: g['phase'] == 'play')
    phones = {p.pid(): p for p in (alice, bob, chloe)}
    for _ in range(20):  # on joue jusqu'à ce que quelqu'un puisse poser un 2 (pas sa dernière carte)
        pres = alice.state()['president']
        who = phones[pres['turn']]
        hand = who.state()['president']['hand']
        two = next((c['id'] for c in hand if c['value'] == 12 and not c['joker']), None)
        pile = pres['pile']
        if two and len(hand) > 1 and (not pile or len(pile['cards']) == 1):
            move(server, who, 'prplay', [two])
            break
        card = lowest_single(who, pile['value'] if pile else -1)
        if card and (not pile or len(pile['cards']) == 1):
            move(server, who, 'prplay', [card])
        else:
            move(server, who, 'prpass')
    else:
        pytest.skip("personne n'a pu poser de 2 dans ce tirage")
    expect(alice.page.locator('.pr-burst')).to_have_text('2 ! Pli fermé', timeout=5000)
    expect(alice.page.locator('.pr-ghost').first).to_be_attached()

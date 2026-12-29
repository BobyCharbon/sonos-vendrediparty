"""Président, retour de l'admin du 29.12 (« voir mes cartes et en même temps le jeu, au lieu de la barre qui me cache
tout ») : maquette « Cascade » choisie par 3 juges sur 7 avis. Vrai navigateur, trois écrans (petit iPhone 375x667,
iPhone 390x844, grand téléphone déplié de l'admin ~670x950), 3 et 6 joueurs, mains de 1 à 18 cartes : à mon tour,
rien ne défile, toute la main est à l'écran au-dessus des boutons, « Jouer » fait au moins 44 px ; hors de mon tour,
pas de barre grisée et toute la main visible."""
import httpx
import pytest
pytest.importorskip('playwright.sync_api')
from tests.e2e.helpers import Phone, Server, wait_state

SIZES = {'se': (375, 667), 'iphone': (390, 844), 'deplie': (670, 950)}

MEASURE = """() => {
  const gp = document.querySelector('#gamePlay'), r = (el) => el && el.getBoundingClientRect();
  const cards = [...document.querySelectorAll('#game .pr-hand .pr-card')].map(r);
  const ctr = r(document.querySelector('#game .pr-controls')), play = r(document.querySelector('#game [data-pr="play"]'));
  return {sh: gp.scrollHeight, ch: gp.clientHeight, w: innerWidth, h: innerHeight, n: cards.length,
          top: Math.min(...cards.map(c => c.top)), bottom: Math.max(...cards.map(c => c.bottom)),
          right: Math.max(...cards.map(c => c.right)), left: Math.min(...cards.map(c => c.left)),
          ctrTop: ctr ? ctr.top : null, play: play ? [play.top, play.bottom, play.height] : null,
          felt: r(document.querySelector('#game .pr-felt')).top,
          parts: [...document.querySelectorAll('#game .pr-game > *, #game .pr-hand-section > *, #game .pr-controls > *')]
            .map(e => (e.className || e.tagName).toString().slice(0, 24) + ':' + Math.round(e.getBoundingClientRect().height))};
}"""


@pytest.fixture
def server():
    s = Server()
    yield s
    errors = s.errors()
    s.stop()
    assert not errors, errors[-3000:]


def api(server, code, gid, name, action, **extra):
    r = httpx.post(f'{server.url}/api/games/{code}', json={'guest_id': gid, 'name': name, 'action': action, **extra}, timeout=10)
    assert r.status_code == 200, r.text
    return r.json()


def view(server, code, gid):
    return httpx.get(f'{server.url}/api/games/{code}', params={'guest_id': gid}, timeout=10).json()


def table(browser, server, players):
    host = Phone(browser, server, 'Alice')
    code = host.create('president')
    others = [(f'e2e-bot{i}-{code}', name) for i, name in enumerate(['Rababababat', 'Sussomax', 'Djibrile', 'Al', 'Bob'][:players - 1])]
    for gid, name in others:
        api(server, code, gid, name, 'join')
    wait_state(host, lambda g: len(g['players']) == players)
    host.tap('[data-gact="start"]')
    wait_state(host, lambda g: g['phase'] == 'play')
    return host, code, others


def until_my_turn(server, host, code, others):
    """Les autres jouent le coup conseillé (ou leur plus petite carte) jusqu'à ce que la main revienne à l'animateur."""
    names = dict(others)
    for _ in range(40):
        me = view(server, code, host.gid)
        if me['president']['my_turn']:
            return
        turn = next(gid for gid in names if view(server, code, gid)['president']['my_turn'])
        v = view(server, code, turn)['president']
        h = v['hint'] or {'cards': [v['hand'][0]['id']]}
        body = {'values': h['cards']} if h.get('cards') else {}
        api(server, code, turn, names[turn], 'prplay' if h.get('cards') else 'prpass', guess=v['token'], **body)
    raise AssertionError('la main ne revient pas à Alice')


def trim_hand(page, code, n):
    """Garde n cartes de ma main dans la réponse du serveur (la carte conseillée d'abord) : mains de 1 à 8 cartes."""
    def handle(route):
        if route.request.method != 'GET':
            return route.continue_()
        resp = route.fetch()
        data = resp.json()
        pres = data.get('president') or {}
        if pres.get('hand'):
            keep = set((pres.get('hint') or {}).get('cards') or [])
            hand = [c for c in pres['hand'] if c['id'] in keep] + [c for c in pres['hand'] if c['id'] not in keep]
            pres['hand'] = sorted(hand[:n], key=lambda c: pres['hand'].index(c))
        route.fulfill(response=resp, json=data)
    page.route(f'**/api/games/{code}?*', handle)


def check(page, label, my_turn=True):
    page.wait_for_timeout(2400)  # annonce plein écran passée, cartes posées
    m = page.evaluate(MEASURE)
    assert m['sh'] <= m['ch'] + 1, f'{label} : la page défile ({m["sh"]} > {m["ch"]}) {m["parts"]}'
    assert m['n'] and m['top'] >= 0 and m['left'] >= 0 and m['right'] <= m['w'] + 1, f'{label} : main hors de l\'écran {m}'
    if my_turn:
        assert m['play'], f'{label} : pas de bouton Jouer à mon tour'
        assert m['bottom'] <= m['ctrTop'] + 1, f'{label} : la barre recouvre la main {m}'
        assert m['play'][1] <= m['h'] + 1 and m['play'][2] >= 44, f'{label} : Jouer hors écran ou trop petit {m}'
    else:
        assert m['play'] is None, f'{label} : barre grisée affichée hors de mon tour'
        assert m['bottom'] <= m['h'] + 1, f'{label} : main sous l\'écran {m}'


@pytest.mark.parametrize('size', list(SIZES))
def test_my_whole_hand_and_the_table_fit_without_scrolling(browser, server, size):
    host, code, others = table(browser, server, 3)  # 3 joueurs : 18 cartes, le pire cas
    try:
        host.page.set_viewport_size(dict(zip(('width', 'height'), SIZES[size])))
        until_my_turn(server, host, code, others)
        check(host.page, f'{size} 18 cartes')
        host.shot(f'president-ecran-{size}-18')
        host.page.locator('#game .pr-hand .pr-hint').first.click()  # la carte conseillée choisie : toujours rien de caché
        check(host.page, f'{size} carte choisie')
        host.shot(f'president-ecran-{size}-choisie')
        for n in (8, 1):
            trim_hand(host.page, code, n)
            host.page.wait_for_timeout(1500)
            check(host.page, f'{size} {n} cartes')
            host.page.unroute(f'**/api/games/{code}?*')
        host.page.locator('#game [data-pr="clear"]').click()
        # Hors de mon tour : pas de « Jouer / Passer » grisés, la main entière à l'écran.
        v = view(server, code, host.gid)['president']
        h = v['hint']
        api(server, code, host.gid, 'Alice', 'prplay' if h and h.get('cards') else 'prpass', guess=v['token'], values=(h or {}).get('cards', []))
        # Un 2 ou une famille ferme le pli et je rouvre : la main reste chez moi, rien à vérifier hors tour alors.
        host.page.wait_for_timeout(1500)
        if view(server, code, host.gid)['phase'] == 'play' and not view(server, code, host.gid)['president']['my_turn']:
            check(host.page, f'{size} pas mon tour', my_turn=False)
            host.shot(f'president-ecran-{size}-attente')
    finally:
        host.close()


@pytest.mark.parametrize('size', ['se', 'deplie'])
def test_six_players_on_the_arc_and_nine_cards_fit(browser, server, size):
    host, code, others = table(browser, server, 6)
    try:
        host.page.set_viewport_size(dict(zip(('width', 'height'), SIZES[size])))
        until_my_turn(server, host, code, others)
        check(host.page, f'{size} 6 joueurs')
        # Les 5 adversaires restent sur le tapis, sans se chevaucher.
        boxes = host.page.evaluate("""() => { const f = document.querySelector('#game .pr-felt').getBoundingClientRect();
          return {f: [f.left, f.top, f.right, f.bottom], s: [...document.querySelectorAll('#game .pr-seat:not(.pr-is-me) .pr-avatar')]
            .map(e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; })}; }""")
        assert len(boxes['s']) == 5
        for i, a in enumerate(boxes['s']):
            assert a[0] >= boxes['f'][0] - 8 and a[2] <= boxes['f'][2] + 8 and a[1] >= boxes['f'][1] - 30, (i, a, boxes['f'])
            for b in boxes['s'][i + 1:]:
                assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1], ('avatars qui se chevauchent', a, b)
        host.shot(f'president-ecran-{size}-6joueurs')
    finally:
        host.close()

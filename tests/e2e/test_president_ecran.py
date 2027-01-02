"""Président, retour de l'admin du 29.12 (« voir mes cartes et en même temps le jeu, au lieu de la barre qui me cache
tout ») : maquette « Cascade », version finale du 30.12. Vrai navigateur, trois écrans (petit iPhone 375x667, iPhone
390x844, grand téléphone déplié de l'admin ~670x950), 3 et 6 joueurs, mains de 1 à 18 cartes : à mon tour, rien ne
défile, toute la main est à l'écran au-dessus des boutons, « Jouer » fait au moins 44 px ; hors de mon tour, pas de
barre grisée et toute la main visible ; la carte choisie d'une rangée du haut est entière, au premier plan, et le coin
de la carte du dessous reste lisible ; la main ne bouge pas quand le message de la table change.
Tables FIXES (tests/e2e/president_fake.py) : mêmes cartes à chaque essai (avant, la donne au hasard le rendait instable)."""
import pytest
pytest.importorskip('playwright.sync_api')
from tests.e2e.helpers import Server
from tests.e2e.president_fake import HAND18, Fixed, start, table

SIZES = {'se': (375, 667), 'iphone': (390, 844), 'deplie': (670, 950)}

MEASURE = """() => {
  const gp = document.querySelector('#gamePlay'), r = (el) => el && el.getBoundingClientRect();
  const cards = [...document.querySelectorAll('#game .pr-hand .pr-card')].map(r);
  const ctr = r(document.querySelector('#game .pr-controls')), play = r(document.querySelector('#game [data-pr="play"], #game [data-pr="exchange"]'));
  return {sh: gp.scrollHeight, ch: gp.clientHeight, w: innerWidth, h: innerHeight, n: cards.length,
          top: Math.min(...cards.map(c => c.top)), bottom: Math.max(...cards.map(c => c.bottom)),
          right: Math.max(...cards.map(c => c.right)), left: Math.min(...cards.map(c => c.left)),
          ctrTop: ctr ? ctr.top : null, play: play ? [play.top, play.bottom, play.height] : null,
          parts: [...document.querySelectorAll('#game .pr-game > *, #game .pr-hand-section > *, #game .pr-controls > *')]
            .map(e => (e.className || e.tagName).toString().slice(0, 24) + ':' + Math.round(e.getBoundingClientRect().height))};
}"""

# La carte est-elle visible à cet endroit (rien posé dessus) ? Coin haut gauche = la valeur de la carte.
ON_TOP = """([id, fx, fy]) => { const el = document.querySelector(`#game [data-pr-card="${id}"]`), r = el.getBoundingClientRect();
  const hit = document.elementFromPoint(r.left + r.width * fx, r.top + r.height * fy);
  return !!hit && (hit === el || el.contains(hit)); }"""


# Le coin (valeur + couleur) de la carte du dessus reste entier au-dessus de la carte levée.
CORNER_CLEAR = """([picked, above]) => { const p = document.querySelector(`#game [data-pr-card="${picked}"]`).getBoundingClientRect();
  const c = document.querySelector(`#game [data-pr-card="${above}"] .pr-card-corner`).getBoundingClientRect();
  return c.bottom <= p.top + 1; }"""


@pytest.fixture
def server():
    s = Server()
    yield s
    errors = s.errors()
    s.stop()
    assert not errors, errors[-3000:]


def check(page, label, my_turn=True):
    page.wait_for_timeout(500)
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
    return m


def others(n, count):
    return [(name, count) for name in ['Rababababat', 'Sussomax', 'Djibrile', 'Al', 'Bob'][:n - 1]]


@pytest.mark.parametrize('size', list(SIZES))
def test_my_whole_hand_and_the_table_fit_without_scrolling(browser, server, size):
    host, code, _ = start(browser, server, 3, SIZES[size])  # 3 joueurs : 18 cartes, le pire cas
    try:
        fixed = Fixed(host, code, offline=True)
        page = host.page
        fixed.show(table(HAND18, others(3, 17), turn='me', pile=['8H'], by='p1', hint={'cards': ['9H']}, notice='Rababababat pose un 8.'))
        before = check(page, f'{size} 18 cartes')
        host.shot(f'president-ecran-{size}-18')
        # 9♥ est dans la rangée du milieu : choisie, elle passe devant, entière ; le Roi juste dessous reste lisible.
        page.locator('#game [data-pr-card="9H"]').click()
        check(page, f'{size} carte choisie')
        cols = page.evaluate("getComputedStyle(document.querySelector('#game .pr-hand')).getPropertyValue('--cols')").strip()
        below = HAND18[HAND18.index('9H') + int(cols)]
        for fx, fy in ((.2, .1), (.8, .1), (.5, .5), (.2, .9), (.8, .9)):
            assert page.evaluate(ON_TOP, ['9H', fx, fy]), f'{size} : la carte choisie est cachée en ({fx}, {fy})'
        assert page.evaluate(ON_TOP, [below, .25, .2]), f'{size} : le coin de {below} est caché par la carte choisie'
        above = HAND18[HAND18.index('9H') - int(cols)]
        assert page.evaluate(CORNER_CLEAR, ['9H', above]), f'{size} : le coin de {above} (au-dessus) est rogné par la carte choisie'
        assert page.locator('#game [data-pr="play"]').inner_text() == 'Poser un 9'
        assert page.locator('#game [data-pr="pass"]').is_disabled()
        assert page.locator('#game .pr-controls [data-pr="clear"]').is_visible()
        host.shot(f'president-ecran-{size}-choisie')
        page.locator('#game .pr-controls [data-pr="clear"]').click()
        # Le message de la table change (vide, une ligne, deux lignes) : la main ne bouge pas d'un pixel.
        for notice in ('', 'Rababababat pose un 8, Sussomax passe et attend le prochain pli : au tour d\'Alice, qui doit poser au moins un 8.'):
            fixed.show(table(HAND18, others(3, 17), turn='me', pile=['8H'], by='p1', hint={'cards': ['9H']}, notice=notice), wait=800)
            assert abs(page.evaluate(MEASURE)['top'] - before['top']) < 1, f'{size} : la main a bougé avec le message « {notice[:20]} »'
        for n in (8, 1):
            hand = ['9H'] + [c for c in HAND18 if c != '9H'][:n - 1]
            fixed.show(table(sorted(hand, key=HAND18.index), others(3, 17), turn='me', pile=['8H'], by='p1', hint={'cards': ['9H']}))
            check(page, f'{size} {n} cartes')
        # Hors de mon tour : pas de « Jouer / Passer » grisés, la main entière à l'écran.
        fixed.show(table(HAND18[:17], others(3, 17), turn='p2', pile=['9H'], by='me', notice='Tu poses un 9.'))
        check(page, f'{size} pas mon tour', my_turn=False)
        host.shot(f'president-ecran-{size}-attente')
    finally:
        host.close()


@pytest.mark.parametrize('size', list(SIZES))
def test_five_players_eleven_cards_on_two_rows_with_a_card_chosen(browser, server, size):
    """Le cas le plus serré en 390x844 : 5 joueurs (tapis haut), 11 cartes sur 2 rangées (cartes agrandies), carte choisie."""
    host, code, _ = start(browser, server, 5, SIZES[size])
    try:
        fixed = Fixed(host, code, offline=True)
        hand = HAND18[:11]
        fixed.show(table(hand, others(5, 11), turn='me', pile=['8H'], by='p1', hint={'cards': ['9H']}, notice='Rababababat pose un 8, et c\'est au tour d\'Alice.'))
        check(host.page, f'{size} 5 joueurs')
        host.page.locator('#game [data-pr-card="4C"]').click(position={'x': 12, 'y': 10})  # rangée du haut, touchée sur sa bande visible : levée au premier plan
        check(host.page, f'{size} 5 joueurs carte choisie')
        assert host.page.evaluate(ON_TOP, ['4C', .5, .85]), f'{size} : la carte choisie est cachée'
        host.shot(f'president-ecran-{size}-5joueurs-choisie')
    finally:
        host.close()


@pytest.mark.parametrize('size', list(SIZES))
def test_six_players_on_the_arc_and_nine_cards_fit(browser, server, size):
    host, code, _ = start(browser, server, 6, SIZES[size])
    try:
        fixed = Fixed(host, code, offline=True)
        fixed.show(table(HAND18[:9], others(6, 9), turn='me', pile=['8H'], by='p3', hint={'cards': ['9H']}, notice='Djibrile pose un 8.'))
        check(host.page, f'{size} 6 joueurs')
        # Les 5 adversaires restent sur le tapis, sans se chevaucher ; les prénoms ne se touchent pas.
        boxes = host.page.evaluate("""() => { const f = document.querySelector('#game .pr-felt').getBoundingClientRect();
          const box = (sel) => [...document.querySelectorAll(sel)].map(e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; });
          return {f: [f.left, f.top, f.right, f.bottom], s: box('#game .pr-seat:not(.pr-is-me) .pr-avatar'), n: box('#game .pr-seat:not(.pr-is-me) .pr-seat-name')}; }""")
        assert len(boxes['s']) == 5
        for kind in ('s', 'n'):
            for i, a in enumerate(boxes[kind]):
                assert a[0] >= boxes['f'][0] - 8 and a[2] <= boxes['f'][2] + 8 and a[1] >= boxes['f'][1] - 30, (kind, i, a, boxes['f'])
                for b in boxes[kind][i + 1:]:
                    assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1], ('chevauchement', kind, a, b)
        host.shot(f'president-ecran-{size}-6joueurs')
    finally:
        host.close()


@pytest.mark.parametrize('size', list(SIZES))
def test_the_exchange_screen_fits_with_the_give_button_on_screen(browser, server, size):
    """Relecture du 30.12 : à l'échange, la page défilait et « Donner 2 cartes » était coupé (Président, 18 cartes à 3 ;
    11 cartes à 5). Le tapis vide se fait petit : la main entière et le bouton restent à l'écran."""
    for players, hand in ((3, HAND18), (5, HAND18[:11])):
        host, code, _ = start(browser, server, players, SIZES[size])
        try:
            fixed = Fixed(host, code, offline=True)
            view = table(hand, others(players, len(hand)), turn='me')
            view['exchange'] = {'count': 2, 'to': 'Sussomax', 'automatic': False, 'sent': False, 'token': 'fixe', 'hint': ['3H', '4C'],
                                'cards': [], 'pending': ['toi', 'Sussomax']}
            fixed.show(view, phase='exchange')
            m = check(host.page, f'{size} échange {players} joueurs')
            assert host.page.locator('#game [data-pr="exchange"]').inner_text() == 'Donner 2 cartes'
            note = host.page.locator('#game .pr-selection-note').evaluate('e => e.scrollHeight - e.clientHeight')
            assert note <= 1, f'{size} : la note de l\'échange est coupée ({note} px)'
            host.shot(f'president-ecran-{size}-echange-{players}j')
        finally:
            host.close()


# Ce qu'un adversaire pose sur le pli (nom, dos, « Réfléchit », avatar) : rien ne doit toucher les cartes du pli.
OVER_PILE = """() => { const cs = [...document.querySelectorAll('#game .pr-pile .pr-card')].map(c => c.getBoundingClientRect());
  const pile = {top: Math.min(...cs.map(c => c.top)), bottom: Math.max(...cs.map(c => c.bottom)), left: Math.min(...cs.map(c => c.left)), right: Math.max(...cs.map(c => c.right))};
  const out = [];
  for (const s of document.querySelectorAll('#game .pr-seat:not(.pr-is-me)')) for (const el of s.querySelectorAll('.pr-seat-name, .pr-backs, small, .pr-did, .pr-avatar')) {
    const r = el.getBoundingClientRect(); if (!r.width) continue;
    const oy = Math.min(r.bottom, pile.bottom) - Math.max(r.top, pile.top), ox = Math.min(r.right, pile.right) - Math.max(r.left, pile.left);
    if (oy > 1 && ox > 1) out.push(s.querySelector('.pr-seat-name').innerText + ' ' + el.className.split(' ')[0] + ' ' + Math.round(oy)); }
  return out; }"""


@pytest.mark.parametrize('size', list(SIZES))
def test_the_pair_out_of_turn_never_makes_the_page_scroll(browser, server, size):
    """Relecture n°2 du 30.12 : quand ma paire qui complète la famille arrivait hors tour, la page défilait (8 cas sur 9)
    et « Passer en avance » sortait de l'écran. La bande verte suffit ; la case tient sur une ligne."""
    for players in (3, 6):
        host, code, _ = start(browser, server, players, SIZES[size])
        try:
            fixed = Fixed(host, code, offline=True)
            hand = sorted(set(HAND18 if players == 3 else HAND18[:9]) | {'9H', '9S'}, key=HAND18.index)
            fixed.show(table(hand, others(players, 12), turn='p2', pile=['9C', '9D'], by='p1', family=2,
                             hint={'cards': ['9H', '9S'], 'out': True}, notice='Rababababat pose une paire de 9.'))
            m = host.page.evaluate(MEASURE)
            assert m['sh'] <= m['ch'] + 1, f'{size} {players} joueurs : la page défile ({m["sh"]} > {m["ch"]}) {m["parts"]}'
            slot = host.page.locator('#game .pr-ahead-slot').bounding_box()
            assert slot and slot['y'] + slot['height'] <= m['h'] + 1, f'{size} {players} joueurs : « Passer en avance » coupé {slot}'
            assert host.page.locator('#game [data-pr="play"]').inner_text() == 'Poser une paire de 9'
            assert host.page.locator('#game .pr-out').is_visible()
            host.shot(f'president-ecran-{size}-paire-hors-tour-{players}j')
        finally:
            host.close()


def test_small_screen_four_players_the_top_player_never_sits_on_the_trick(browser, server):
    """Relecture n°2 du 30.12 : en 375x667 à 4 joueurs, le nom, les dos et « Réfléchit · 16 s » du joueur du haut
    recouvraient le pli."""
    host, code, _ = start(browser, server, 4, SIZES['se'])
    try:
        fixed = Fixed(host, code, offline=True)
        for pile in (['8H'], ['QC', 'QD']):
            for turn in ('p1', 'p2', 'p3'):
                fixed.show(table(HAND18[:14], others(4, 12), turn=turn, pile=pile, by='p1', family=len(pile), turn_secs=16, notice='x'), wait=700)
                assert host.page.evaluate(OVER_PILE) == [], (pile, turn, host.page.evaluate(OVER_PILE))
        check(host.page, '4 joueurs pas mon tour', my_turn=False)
        fixed.show(table(HAND18[:14], others(4, 12), turn='me', pile=['8C', '8D'], by='p1', family=2, hint={'cards': ['9H', '9S']}))
        host.page.locator('#game [data-pr-card="9H"]').click()
        m = check(host.page, '4 joueurs mon tour, paire choisie')
        assert m['play'][2] <= 50, f'« Poser une paire de 9 » plus haut que Passer : {m["play"]}'
    finally:
        host.close()


def test_a_card_prepared_for_my_turn_says_when_it_no_longer_beats_the_table(browser, server):
    """Relecture n°2 du 30.12 : un 7 préparé sur un 6, puis la table devient une paire de Rois : la bande disait encore
    « Prêt pour ton tour : un 7 » et « Jouer » était grisé à l'arrivée du tour, sans prévenir."""
    host, code, _ = start(browser, server, 4, SIZES['iphone'])
    try:
        fixed = Fixed(host, code, offline=True)
        fixed.show(table(HAND18[:14], others(4, 12), turn='p2', pile=['6C'], by='p1', notice='Rababababat pose un 6.'))
        host.page.locator('#game [data-pr-card="7C"]').click()
        slot = host.page.locator('#game .pr-prepick')
        assert 'Prêt pour ton tour : un 7' in slot.inner_text() and 'pr-prepick-bad' not in slot.get_attribute('class')
        fixed.show(table(HAND18[:14], others(4, 12), turn='p2', pile=['KC', 'KD'], by='p1', family=2, notice='Rababababat pose une paire de Rois.'))
        assert 'Ne passe pas sur deux Rois' in slot.inner_text() and 'pr-prepick-bad' in slot.get_attribute('class')
        slot.locator('[data-pr="clear"]').click()
        assert host.page.locator('#game .pr-prepick').count() == 0
    finally:
        host.close()


def test_pass_ahead_touched_three_times_on_a_slow_network_ends_as_shown(browser, server):
    """Relecture n°2 du 30.12 : cocher, décocher, recocher en 600 ms sur un réseau lent laissait la case cochée alors que
    le serveur ne passerait pas (le 2e envoi identique était ignoré). Une seule demande en route ; la case et le serveur
    finissent d'accord."""
    host, code, _ = start(browser, server, 4, SIZES['iphone'])
    try:
        fixed = Fixed(host, code, offline=True)
        fixed.show(table(HAND18[:14], others(4, 12), turn='p2', pile=['9H'], by='p1', notice='Rababababat pose un 9.'))
        host.page.evaluate("""() => { window.prSent = []; const orig = gapi;
          gapi = async (url, body) => { if (body.action === 'prahead') { prSent.push(body.guess); await new Promise(r => setTimeout(r, 800)); } return orig(url, body); }; }""")
        box = host.page.locator('#game [data-pr="ahead"]')
        for _ in range(3):
            box.click()
            host.page.wait_for_timeout(300)
        host.page.wait_for_timeout(3500)
        assert box.get_attribute('aria-pressed') == 'true' and fixed.view['ahead'] is True, (box.get_attribute('aria-pressed'), fixed.view['ahead'], host.page.evaluate('prSent'))
        # Et retour : décoché pour de bon.
        box.click()
        host.page.wait_for_timeout(2000)
        assert box.get_attribute('aria-pressed') == 'false' and fixed.view['ahead'] is False
    finally:
        host.close()


def test_a_second_pair_in_the_same_trick_picks_the_right_cards(browser, server):
    """Relecture n°2 du 30.12 : paire de 7 (mes 7 choisis tout seuls), puis paire de 9 dans le même pli : la page gardait
    les 7, « Jouer » grisé sous « Ta paire complète ! »."""
    host, code, _ = start(browser, server, 4, SIZES['iphone'])
    try:
        fixed = Fixed(host, code, offline=True)
        hand = ['3H', '7C', '7D', '9C', '9D', 'KS']
        fixed.show(table(hand, others(4, 12), turn='p2', pile=['7H', '7S'], by='p1', family=2, hint={'cards': ['7C', '7D'], 'out': True}))
        assert host.page.locator('#game [data-pr="play"]').inner_text() == 'Poser une paire de 7'
        fixed.show(table(hand, others(4, 12), turn='p3', pile=['9H', '9S'], by='p2', family=2, hint={'cards': ['9C', '9D'], 'out': True}))
        play = host.page.locator('#game [data-pr="play"]')
        assert play.inner_text() == 'Poser une paire de 9' and play.is_enabled()
        assert host.page.locator('#game .pr-hand [aria-pressed="true"]').evaluate_all('els => els.map(e => e.dataset.prCard)') == ['9C', '9D']
    finally:
        host.close()


def test_president_table_readable_card_index_and_family_on_the_rail(browser, server):
    """Le 10 garde son index à gauche, même à six sur un petit écran.
    La famille remplace le médaillon sous le pli et laisse les cartes dégagées."""
    host, code, _ = start(browser, server, 6, SIZES['se'])
    try:
        fixed = Fixed(host, code, offline=True)
        page = host.page
        for n in (3, 4, 6):
            fixed.show(table(HAND18[:9], others(n, 9), turn='p2', pile=['10H', '10D'],
                             family=2, by='p1', turn_secs=16), wait=850)
            assert page.evaluate(OVER_PILE) == []
            result = page.evaluate("""() => {
              const box = s => document.querySelector('#game .pr-felt ' + s).getBoundingClientRect();
              const cards = [...document.querySelectorAll('#game .pr-felt .pr-pile .pr-card')];
              return {
                pips: cards.map(c => c.querySelectorAll('.pr-pips path').length),
                margin: Math.min(...cards.map(c => c.querySelector('.pr-pips').getBoundingClientRect().left -
                  c.querySelector('.pr-card-corner').getBoundingClientRect().right)),
                gap: box('.pr-family').top - box('.pr-note').bottom,
                badge: getComputedStyle(document.querySelector('#game .pr-felt'), '::after').display,
              };
            }""")
            assert result['pips'] == [10, 10] and result['margin'] > 0, (n, result)
            assert result['gap'] >= 0 and result['badge'] == 'none', (n, result)
        assert not host.errors
    finally:
        host.close()

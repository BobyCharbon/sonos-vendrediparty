"""Président, version finale « Cascade » (30.12, demandes de l'admin) en vrai navigateur :
« Passer en avance » (vert, annulable, part tout seul), cartes préparées avant son tour, paire hors tour, temps de
réflexion, classement en direct quand on a fini, libellé du coup en toutes lettres, règles à jour.
Les écrans sont vérifiés sur des tables FIXES (president_fake) ; « Passer en avance » aussi avec le vrai serveur."""
import httpx
import pytest
pytest.importorskip('playwright.sync_api')
from tests.e2e.helpers import Server, wait_state
from tests.e2e.president_fake import Fixed, start, table


@pytest.fixture
def server():
    s = Server()
    yield s
    errors = s.errors()
    s.stop()
    assert not errors, errors[-3000:]


def view(server, code, gid):
    return httpx.get(f'{server.url}/api/games/{code}', params={'guest_id': gid}, timeout=10).json()


def bot_move(server, code, gid, name):
    v = view(server, code, gid)['president']
    h = v['hint'] or {}
    if h.get('cards'):
        body = {'action': 'prplay', 'values': h['cards']}
    elif v['pile']:
        body = {'action': 'prpass'}
    else:
        body = {'action': 'prplay', 'values': [v['hand'][0]['id']]}
    r = httpx.post(f'{server.url}/api/games/{code}', json={'guest_id': gid, 'name': name, 'guess': v['token'], **body}, timeout=10)
    assert r.status_code == 200, r.text


def drive(server, host, code, bots, until, limit=80):
    """Les robots jouent le coup conseillé (Alice, elle, ne joue que si `until` le demande) jusqu'à la condition."""
    for _ in range(limit):
        g = view(server, code, host.gid)
        if until(g):
            return g
        assert g['phase'] == 'play', g['phase']
        turn = next((b for b in bots if view(server, code, b[0])['president']['my_turn']), None)
        if turn is None:  # à Alice : elle pose son coup conseillé
            v = g['president']
            h = v['hint'] or {}
            body = {'action': 'prplay', 'values': h['cards']} if h.get('cards') else {'action': 'prpass'}
            httpx.post(f'{server.url}/api/games/{code}', json={'guest_id': host.gid, 'name': 'Alice', 'guess': v['token'], **body}, timeout=10)
        else:
            bot_move(server, code, *turn)
    raise AssertionError('la table n\'arrive jamais à la situation voulue')


def green(page, sel):
    rgb = page.evaluate(f"""() => {{ const s = getComputedStyle(document.querySelector('{sel}')).backgroundImage;
      const m = s.match(/rgba?\\(([^)]+)\\)/); return m ? m[1].split(',').map(Number) : null; }}""")
    return rgb and rgb[1] > rgb[0] + 40 and rgb[1] > rgb[2]


def test_passing_ahead_turns_green_can_be_cancelled_and_fires_by_itself(browser, server):
    """Vrai serveur : je coche hors de mon tour (vert, ✓, « Je passe dès que c'est à moi · Annuler »), j'annule, je
    recoche ; quand la main m'arrive, le serveur passe pour moi et « ✓ Passé pour toi » s'affiche. Toucher une carte décoche."""
    host, code, bots = start(browser, server, 3, (390, 844))
    page = host.page
    page.evaluate("localStorage.setItem('vp-away-tip', '1')")
    ready = lambda g: (g['phase'] == 'play' and g['president']['pile'] and not g['president']['my_turn']
                       and not (g['president']['hint'] or {}).get('out')  # paire hors tour : la barre, pas la case
                       and (lambda me: not me['passed'] and me['count'] > 0 and not me['place'] and not me['dunce'])(
                           next(s for s in g['president']['seats'] if s['me'])))
    for attempt in range(6):
        drive(server, host, code, bots, ready)
        page.evaluate('refreshGame()')
        box = page.locator('#game [data-pr="ahead"]')
        box.wait_for(timeout=5000)
        assert box.get_attribute('aria-pressed') == 'false'
        box.click()
        page.wait_for_function("document.querySelector('#game .pr-ahead-on')")
        assert box.get_attribute('aria-pressed') == 'true'
        assert "Je passe dès que c'est à moi" in box.inner_text() and 'Annuler' in box.inner_text()
        assert green(page, '#game .pr-ahead-on'), 'coché doit être vert'
        wait_state(host, lambda g: g['president']['ahead'] is True)
        host.shot('president-avance-coche')
        box.click()  # « Annuler »
        page.wait_for_function("!document.querySelector('#game .pr-ahead-on')")
        wait_state(host, lambda g: g['president']['ahead'] is False)
        # Toucher une carte décoche (on prépare un coup : on ne passe plus d'avance).
        box.click()
        page.wait_for_function("document.querySelector('#game .pr-ahead-on')")
        page.locator('#game .pr-hand .pr-card').first.click()
        page.wait_for_function("document.querySelector('#game .pr-prepick')")
        wait_state(host, lambda g: g['president']['ahead'] is False)
        page.locator('#game .pr-prepick [data-pr="clear"]').click()
        box.click()
        page.wait_for_function("document.querySelector('#game .pr-ahead-on')")
        wait_state(host, lambda g: g['president']['ahead'] is True)
        # Les autres jouent jusqu'à moi : le serveur passe pour moi, une seule fois.
        g = view(server, code, host.gid)
        for _ in range(6):
            turn = next((b for b in bots if view(server, code, b[0])['president']['my_turn']), None)
            if not turn:
                break
            bot_move(server, code, *turn)
            g = view(server, code, host.gid)
            me = next(s for s in g['president']['seats'] if s['me'])
            if not g['president']['ahead']:
                break
        me = next(s for s in g['president']['seats'] if s['me'])
        if (me['did'] or {}).get('kind') in ('pass', 'lack'):
            page.evaluate('refreshGame()')
            page.wait_for_selector('.pr-ahead-pop', state='attached', timeout=4000)
            assert 'pour toi' in page.locator('.pr-ahead-pop').last.inner_text()  # « Pas de … » puis le vrai passe : deux bulles possibles
            host.shot('president-avance-parti')
            host.close()
            return
        # Le pli a été ramassé avant moi (un 2, une famille) : « Passer en avance » est tombé, on recommence.
    host.close()
    raise AssertionError('« Passer en avance » n\'est jamais parti tout seul')


def test_cards_chosen_before_my_turn_stay_ready_and_the_label_says_the_move(browser, server):
    host, code, _ = start(browser, server, 3, (390, 844))
    try:
        fixed, page = Fixed(host, code, offline=True), host.page
        hand = ['JK1', 'JK2', '5C', '9H', '9S', 'KH', '2D', '2S']
        others = [('Rababababat', 12), ('Sussomax', 11)]
        fixed.show(table(hand, others, turn='p1', pile=['5D', '5S'], by='p2', notice='Sussomax pose une paire de 5.'))
        assert page.locator('#game [data-pr="ahead"]').is_visible()
        page.locator('#game [data-pr-card="9H"]').click()
        page.locator('#game [data-pr-card="9S"]').click()
        slot = page.locator('#game .pr-prepick')
        assert 'Prêt pour ton tour : une paire de 9' in slot.inner_text() and slot.locator('[data-pr="clear"]').is_visible()
        assert page.locator('#game [data-pr="ahead"]').count() == 0 and page.locator('#game .pr-controls').count() == 0
        host.shot('president-pret-pour-ton-tour')
        # La main m'arrive (le pli est maintenant une paire de 5) : mes deux 9 sont toujours choisis, il reste à poser.
        fixed.show(table(hand, others, turn='me', pile=['5D', '5H'], by='p1', hint={'cards': ['9H', '9S']}, notice='Rababababat pose une paire de 5.'))
        assert page.locator('#game .pr-hand .pr-selected').count() == 2
        assert page.locator('#game [data-pr="play"]').inner_text() == 'Poser une paire de 9'
        assert page.locator('#game [data-pr="pass"]').is_disabled()
        # Libellés en toutes lettres, jamais « Poser 2 2 » ni « Poser 2 jokers ».
        fixed.show(table(hand, others, turn='me', notice='Tu ouvres le pli.', hint={'cards': ['5C'], 'open': True}), wait=800)
        page.locator('#game .pr-controls [data-pr="clear"]').click()
        for picks, label in ((['2D', '2S'], 'Poser une paire de 2'), (['JK1', 'JK2'], 'Poser deux jokers'), (['JK1'], 'Poser un joker'),
                             (['KH', 'JK1'], 'Poser une paire de Rois'), (['2D'], 'Poser un 2')):
            for c in picks:
                page.locator(f'#game [data-pr-card="{c}"]').click()
            assert page.locator('#game [data-pr="play"]').inner_text().replace('\n', ' ') == label
            page.locator('#game .pr-controls [data-pr="clear"]').click()
    finally:
        host.close()


def test_the_pair_that_completes_the_family_is_framed_and_playable_out_of_turn(browser, server):
    host, code, _ = start(browser, server, 3, (375, 667))
    try:
        fixed, page = Fixed(host, code, offline=True), host.page
        fixed.show(table(['JK1', '4C', 'JH', 'JS', 'KS', 'AC'], [('Rababababat', 12), ('Sussomax', 11)], turn='p2', pile=['JC', 'JD'],
                         by='p1', family=2, hint={'cards': ['JH', 'JS'], 'out': True}, notice='Rababababat pose une paire de Valets.'))
        assert page.locator('#game .pr-hand .pr-hint').count() == 2
        # Relecture du 30.12 : bandeau vert, paire déjà choisie (un seul toucher), « Passer en avance » toujours là
        assert 'Ta paire complète !' in page.locator('#game .pr-yourturn.pr-out').inner_text()
        assert page.locator('#game .pr-hand .pr-selected').count() == 2
        # Relecture n°2 : le bandeau vert et « Poser une paire de Valets » le disent ; pas de phrase en plus (la page défilait).
        assert page.locator('#game [data-pr="play"]').inner_text().replace('\n', ' ') == 'Poser une paire de Valets'
        assert page.locator('#game [data-pr="ahead"]').count() == 1
        host.shot('president-paire-hors-tour-bandeau')
        page.locator('#game .pr-controls [data-pr="clear"]').click()  # « Effacer » : elle reste effacée
        page.wait_for_timeout(1300)
        assert page.locator('#game .pr-hand .pr-selected').count() == 0
        assert page.locator('#game .pr-yourturn.pr-out').is_visible() and page.locator('#game .pr-hand .pr-hint').count() == 2  # toujours proposée
        page.locator('#game [data-pr-card="JH"]').click()  # la carte encadrée prend toute la paire
        play = page.locator('#game [data-pr="play"]')
        assert page.locator('#game .pr-hand .pr-selected').count() == 2 and play.is_enabled()
        assert play.inner_text().replace('\n', ' ') == 'Poser une paire de Valets'
        assert page.locator('#game [data-pr="pass"]').count() == 0  # hors de mon tour : pas de « Passer »
        assert page.evaluate("document.querySelector('#gamePlay').scrollHeight <= document.querySelector('#gamePlay').clientHeight + 1")
        host.shot('president-paire-hors-tour')
        # Occasion passée sans l'avoir touchée : la paire choisie par la page est relâchée (« Passer en avance » revient).
        out = table(['JK1', '4C', 'JH', 'JS', 'KS', 'AC'], [('Rababababat', 12), ('Sussomax', 11)], turn='p2', pile=['JC', 'JD'],
                    by='p1', family=2, hint={'cards': ['JH', 'JS'], 'out': True}, trick=6)
        page.locator('#game .pr-controls [data-pr="clear"]').click()
        fixed.show(out)
        assert page.locator('#game .pr-hand .pr-selected').count() == 2
        fixed.show({**out, 'hint': None, 'pile': {**out['pile'], 'family': 3}})
        assert page.locator('#game .pr-hand .pr-selected').count() == 0 and page.locator('#game .pr-prepick').count() == 0
        assert page.locator('#game [data-pr="ahead"]').is_visible()
    finally:
        host.close()


def test_thinking_time_is_shown_softly_on_the_seat(browser, server):
    host, code, _ = start(browser, server, 4, (390, 844))
    try:
        fixed, page = Fixed(host, code, offline=True), host.page
        others = [('Rababababat', 12), ('Sussomax', 13), ('Djibrile', 13)]
        fixed.show(table(['3H', '9S', 'KH'], others, turn='p2', pile=['8H'], by='p1', turn_secs=4), wait=1200)
        assert page.locator('#game .pr-turn-title').inner_text() == 'Au tour de Sussomax'
        assert page.locator('#game .pr-avatar[data-think]').count() == 0
        fixed.show(table(['3H', '9S', 'KH'], others, turn='p2', pile=['8H'], by='p1', turn_secs=18), wait=2200)
        # Relecture du 30.12 : doux, le titre ne compte pas ; les secondes dans la petite ligne du siège, l'anneau autour.
        assert page.locator('#game .pr-turn-title').inner_text() == 'Au tour de Sussomax'
        seat = page.locator('#game .pr-seat[data-key="seat-p2"]')
        line = seat.locator('.pr-thinking').inner_text()
        assert line.startswith('Réfléchit · ') and line.endswith(' s'), line
        secs = int(line.split('· ')[1][:-2])
        assert 18 <= secs <= 25
        assert seat.locator('.pr-avatar[data-think]').count() == 1 and seat.locator('.pr-think-secs').count() == 0
        ring = float(seat.locator('.pr-avatar').evaluate("e => getComputedStyle(e).getPropertyValue('--think')") or 0)
        assert 0 < ring <= 100
        color = seat.locator('.pr-thinking').evaluate('e => getComputedStyle(e).color')
        assert color.startswith('rgb(255, 2'), color  # or pâle, jamais rouge
        page.wait_for_timeout(1100)
        assert seat.locator('.pr-thinking').inner_text() != line  # l'horloge avance d'elle-même
        host.shot('president-reflechit')
    finally:
        host.close()


@pytest.mark.parametrize('size', [(375, 667), (390, 844)])
def test_when_i_have_finished_the_live_ranking_shows_places_and_card_counts(browser, server, size):
    host, code, _ = start(browser, server, 6, size)
    try:
        fixed, page = Fixed(host, code, offline=True), host.page
        others = [('Rababababat', 0, {'place': 1}), ('Sussomax', 6), ('Djibrile', 2), ('Al', 4, {'passed': True}), ('Bob', 0, {'dunce': True})]
        fixed.show(table([], others, turn='p2', pile=['QH'], by='p3', me={'place': 2}, notice='Tu poses un As et tu termines à la place 2.'))
        live = page.locator('#game .pr-live')
        assert live.locator('h3').inner_text() == 'Tu as fini 2e'
        rows = [r.inner_text().replace('\n', ' ') for r in live.locator('li').all()]
        assert [r.split()[0] for r in rows[:2]] == ['1er', '2e'] and 'Rababababat' in rows[0] and 'Alice (toi)' in rows[1]
        assert 'Djibrile' in rows[2] and '2 cartes' in rows[2]
        assert 'Al' in rows[3] and '4 cartes' in rows[3] and 'a passé' in rows[3]
        assert 'Sussomax' in rows[4] and '6 cartes' in rows[4] and 'joue' in rows[4]
        assert 'Bob' in rows[5] and 'fini sur un 2' in rows[5]
        assert live.locator('.pr-card').count() == 0  # jamais les cartes d'un adversaire
        assert page.evaluate("document.querySelector('#gamePlay').scrollHeight <= document.querySelector('#gamePlay').clientHeight + 1")
        host.shot(f'president-classement-direct-{size[0]}')
    finally:
        host.close()


def test_rules_explain_passing_ahead_and_preparing_cards(browser, server):
    host, code, _ = start(browser, server, 3)
    try:
        rules = host.page.evaluate('window.President.rules')
        assert 'Passer en avance' in rules and 'Je passe dès que c\'est à moi' in rules and 'Annuler' in rules
        assert 'Prêt pour ton tour' in rules and 'Effacer' in rules
    finally:
        host.close()

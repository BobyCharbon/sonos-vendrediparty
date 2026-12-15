"""Recette RÉELLE avant le renvoi à Apple (15.12.2026, refus 1.4.3) : serveur Party de develop déjà lancé, réglé comme la
prod pour l'app App Store (drapeaux de /api/features de la prod), branché sur la base de TEST ; vrai navigateur avec
l'User-Agent de l'app App Store (« PartyStore »), un contexte par téléphone.
- Point 2 (jeux, invités sans compte) : case « 18 ans et conditions » exigée, « Plus tard » = Méninges seul, prénom tapé
  accepté, prénom insultant refusé avec un message clair, aucun jeu bloqué dans la salle (ni Tu me connais ? ni Le Masque),
  Fantôme de L'Intrus = 6 mots proposés à lui seul, « 🚩 Signaler ce prénom » → « Joueur N » pour toute la table.
- Point 6 (Boîte de réception des avis, /admin) : un avis SANS accord IA ne propose ni « Envoyer à Claude », ni « Copier le
  prompt », ni « Demande d'étude » ; témoin : un avis AVEC accord les propose.
Lancement (serveur lancé à part, données dans RECETTE_1412_DATA) :
  RECETTE_1412_ORIGIN=http://127.0.0.1:<port> RECETTE_1412_DATA=<DATA_DIR du serveur> RECETTE_1412_ADMIN_PIN=<pin du serveur>
  [RECETTE_1412_SHOTS=<dossier des captures>] python -m pytest tests/supabase_live/test_recette_apple_1412_browser_live.py -q"""
import json
import re
import os
import time
import uuid
from pathlib import Path

import httpx
import pytest

pw = pytest.importorskip('playwright.sync_api')
ORIGIN = os.environ.get('RECETTE_1412_ORIGIN', '').rstrip('/')
DATA = Path(os.environ.get('RECETTE_1412_DATA') or '/nonexistent')
PIN = os.environ.get('RECETTE_1412_ADMIN_PIN', '')
SHOTS = Path(os.environ['RECETTE_1412_SHOTS']) if os.environ.get('RECETTE_1412_SHOTS') else None
pytestmark = pytest.mark.skipif(not (ORIGIN and PIN and (DATA / 'session.json').exists()),
                                reason='RECETTE_1412_ORIGIN, RECETTE_1412_DATA et RECETTE_1412_ADMIN_PIN : serveur de recette lancé')
STORE_UA = ('Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 '
            'PartyApp-iOS/1.0.0 PartyStore')
IPHONE = {'viewport': {'width': 390, 'height': 844}, 'device_scale_factor': 2, 'is_mobile': True, 'has_touch': True,
          'locale': 'fr-CH', 'color_scheme': 'dark'}
HIDDEN = {'casino', 'blackjack', 'beerpong', 'biskit', 'purity', 'pyramid', 'never', 'whoof', 'roulette', 'tmc', 'masque'}


def shot(page, name: str, full: bool = False):
    if SHOTS:
        page.wait_for_timeout(700)
        SHOTS.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(SHOTS / f'{name}.png'), full_page=full)


@pytest.fixture(scope='module')
def browser():
    with pw.sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        yield b
        b.close()


def phone(browser, init: str = ''):
    ctx = browser.new_context(base_url=ORIGIN, user_agent=STORE_UA, **IPHONE)
    ctx.add_init_script('localStorage.setItem("vp_install_dismissed", "1");' + init)
    page = ctx.new_page()
    page.errors = []
    page.on('pageerror', lambda e: page.errors.append(str(e)))
    page.on('dialog', lambda d: d.accept())
    page.goto('/')
    page.evaluate("showTab('games')")
    return ctx, page


def player(browser, name: str, gid: str, room: str = '', game: str = ''):
    """Un téléphone déjà passé par la case et le prénom (même identité d'invité que ses appels au serveur)."""
    init = (f'localStorage.setItem("vp_guest", "{gid}"); localStorage.setItem("vp_name", "{name}");'
            'localStorage.setItem("vp_games_terms", "1");')
    if room:
        init += f'localStorage.setItem("vp_room", "{room}");'
    if game:
        init += f'localStorage.setItem("vp_game", "{game}");'
    return phone(browser, init)


def api(code: str, gid: str, name: str, action: str, **extra) -> httpx.Response:
    return httpx.post(f'{ORIGIN}/api/games/{code}', headers={'User-Agent': STORE_UA}, timeout=20,
                      json={'guest_id': gid, 'name': name, 'action': action, 'terms': True, **extra})


def view(code: str, gid: str) -> dict:
    return httpx.get(f'{ORIGIN}/api/games/{code}?guest_id={gid}', headers={'User-Agent': STORE_UA}, timeout=20).json()


def server_game(code: str) -> dict:
    """État enregistré par le serveur (DATA_DIR/session.json) : seul moyen de savoir qui est le Fantôme sans être lui."""
    for _ in range(20):
        games = json.loads((DATA / 'session.json').read_text()).get('games', {})
        if code in games and all(p.get('role') for p in games[code]['players']):
            return games[code]
        time.sleep(.3)
    raise AssertionError(f'partie {code} introuvable dans session.json')


def test_point2_guest_terms_names_room_fantome_and_name_report(browser):
    run = uuid.uuid4().hex[:6]
    lea_ctx, lea = phone(browser)
    others = []
    try:
        # 1. Invité sans compte : la case « 18 ans ou plus et conditions » est là, et exigée avant de jouer avec les autres.
        lea.wait_for_selector('#gName:not(.hidden) #gTermsCheck')
        box = lea.locator('#gTermsBox').inner_text()
        assert '18 ans ou plus' in box, box
        shot(lea, '2-01-case-18-ans-et-conditions')
        lea.fill('#gNameInput', 'Léa')
        lea.click('#gNameForm button')
        lea.wait_for_function("document.getElementById('gTermsNote').textContent.includes('coche d')")
        assert lea.locator('#gHome').is_hidden()
        shot(lea, '2-02-sans-la-case-on-ne-joue-pas')
        # 2. « Plus tard » : Méninges seul (ni salle, ni code).
        lea.click('#gTermsLater')
        lea.wait_for_selector('#gHome.g-solo:not(.hidden)')
        assert lea.locator('#gHome [data-brain-open="brain"]').is_visible()
        assert lea.locator('#gHome [data-create="room"]').is_hidden() and lea.locator('#gCode').is_hidden()
        shot(lea, '2-03-plus-tard-meninges-seul')
        lea.click('[data-gsolo-back]')
        lea.wait_for_selector('#gName:not(.hidden) #gTermsCheck')
        # 3. Prénom insultant : refusé, avec la raison, rien n'est gardé.
        lea.fill('#gNameInput', 'Connard')
        lea.check('#gTermsCheck')
        lea.click('#gNameForm button')
        lea.wait_for_function("document.getElementById('gTermsNote').textContent.includes('pas accepté')")
        note = lea.inner_text('#gTermsNote')
        assert "n'est pas accepté" in note and 'choisis-en un autre' in note, note  # message de l'app App Store
        assert lea.locator('#gHome').is_hidden() and lea.evaluate("localStorage.getItem('vp_name')") is None
        shot(lea, '2-04-prenom-insultant-refuse')
        # 4. Prénom tapé : accepté, accueil des jeux.
        lea.fill('#gNameInput', 'Léa')
        lea.click('#gNameForm button')
        lea.wait_for_selector('#gHome:not(.hidden):not(.g-solo)')
        assert lea.evaluate('guestName') == 'Léa'
        shot(lea, '2-05-prenom-tape-accepte')
        # 5. Salle de jeux : aucun jeu bloqué (à boire, Tu me connais ?, Le Masque).
        lea.click('#gHome [data-create="room"]')
        lea.wait_for_selector('[data-room-pick="quiz"]', state='visible')
        picks = set(lea.eval_on_selector_all('[data-room-pick]', 'els => els.map((e) => e.dataset.roomPick)'))
        assert picks and not picks & HIDDEN, picks & HIDDEN
        text = lea.inner_text('body')
        for word in ('Tu me connais', 'Le Masque', 'Pyramide', 'Beer pong', 'Casino', 'Blackjack', 'Roulette', 'Purify'):
            assert word not in text, word
        shot(lea, '2-06-salle-sans-jeu-bloque', full=True)
        room = lea.evaluate('myRoom')
        lea_gid = lea.evaluate("localStorage.getItem('vp_guest')")
        assert room and lea_gid
        # 6. Cinq autres joueurs : Tom et Zoé (téléphones), Max, Noé, Inès (appels du serveur, comme leur app).
        gids = {n: f'recette1512-{n.lower()}-{run}' for n in ('Tom', 'Zoe', 'Max', 'Noe', 'Ines')}
        names = {'Tom': 'Tom', 'Zoe': 'Zoé', 'Max': 'Max', 'Noe': 'Noé', 'Ines': 'Inès'}
        for key, gid in gids.items():
            r = api(room, gid, names[key], 'join')
            assert r.status_code == 200, r.text
        lea.evaluate("gameAction('launch', { settings: { type: 'undercover', white: true, impostors: 1, reveal: false, hint: false, white_hint: false } })")
        lea.wait_for_function("game && game.type === 'undercover'")
        code = lea.evaluate('game.code')
        for key, gid in gids.items():
            api(code, gid, names[key], 'join')
        lea.evaluate("gameAction('start')")
        g = server_game(code)
        roles = {p['id']: p['role'] for p in g['players']}
        assert list(roles.values()).count('white') == 1, roles
        white = next(i for i, r in roles.items() if r == 'white')
        # Les téléphones de Tom et Zoé (et celui du Fantôme s'il n'est ni Léa, ni Tom, ni Zoé).
        tom_ctx, tom = player(browser, 'Tom', gids['Tom'], room, code)
        zoe_ctx, zoe = player(browser, 'Zoé', gids['Zoe'], room, code)
        others += [tom_ctx, zoe_ctx]
        for p in (tom, zoe):
            p.wait_for_function("game && game.type === 'undercover'")
        # 7. Le Fantôme éliminé : 6 mots proposés, à lui seul.
        white_name = next(p['name'] for p in g['players'] if p['id'] == white)
        white_pid = lea.evaluate(f"game.players.find((p) => p.name === '{white_name}').pid")  # le serveur attend le pid
        lea.evaluate(f"gameAction('eliminate', {{ target: '{white_pid}' }})")
        lea.wait_for_function("game.phase === 'white_guess'")
        name_of = {gid: n for n, gid in gids.items()} | {lea_gid: 'Léa'}
        for gid in [lea_gid, *gids.values()]:
            last = view(code, gid).get('last') or {}
            if gid == white:
                assert len(last.get('choices') or []) == 6, last
            else:
                assert 'choices' not in last, (name_of[gid], last)
        if white == lea_gid:
            fantome = lea
        elif white in (gids['Tom'], gids['Zoe']):
            fantome = tom if white == gids['Tom'] else zoe
        else:
            key = name_of[white]
            f_ctx, fantome = player(browser, names[key], white, room, code)
            others.append(f_ctx)
        fantome.wait_for_function("game && game.phase === 'white_guess' && game.last && (game.last.choices || []).length === 6")
        shot(fantome, '2-07-fantome-six-mots-proposes')
        assert not fantome.locator('#gArea input[type=text]:visible, .g-white-guess input[type=text]:visible').count()
        # 8. Tom signale le prénom de Zoé (☰ › Participants) : « Joueur N » pour toute la table, Zoé comprise.
        tom.evaluate('openDrawer()')
        flag = tom.locator('#gDrawerPlayers [data-gact="nreport"][aria-label="Signaler le prénom Zoé"]')
        flag.wait_for(state='visible')
        shot(tom, '2-08-menu-participants-signaler')
        flag.click()
        tom.wait_for_function("game.players.some((p) => p.name.startsWith('Joueur ')) && !game.players.some((p) => p.name === 'Zoé')")
        shot(tom, '2-09-prenom-signale-joueur-n')
        for p in (lea, zoe):
            p.evaluate('refreshGame()')
            p.wait_for_function("game.players.some((p) => p.name.startsWith('Joueur ')) && !game.players.some((p) => p.name === 'Zoé')")
        zoe.evaluate('openDrawer()')
        zoe.wait_for_timeout(500)
        assert 'Zoé' not in zoe.inner_text('#gDrawerPlayers')
        shot(zoe, '2-10-table-voit-joueur-n')
        for gid in [lea_gid, *gids.values()]:
            assert 'Zoé' not in [p['name'] for p in view(code, gid)['players']], gid
        errors = [e for p in (lea, tom, zoe) for e in p.errors]
        assert not errors, errors
    finally:
        for ctx in others:
            ctx.close()
        lea_ctx.close()


def test_point6_no_claude_without_the_authors_ai_consent(browser):
    run = uuid.uuid4().hex[:6]
    ctx = browser.new_context(base_url=ORIGIN, viewport={'width': 1280, 'height': 900}, locale='fr-CH')
    page = ctx.new_page()
    try:
        assert page.request.post(f'{ORIGIN}/api/admin/login', data={'pin': PIN}).status in (200, 204)
        without, consenting = f'recette1512-sansia-{run}', f'recette1512-avecia-{run}'
        # Le témoin a donné son accord IA ; l'autre jamais (aucune ligne d'accord).
        r = page.request.post(f'{ORIGIN}/api/feedback/ai/consent', data={'guest_id': consenting, 'accept': True})
        assert r.status in (200, 204), r.text()
        for gid, text in ((without, f'Avis sans accord IA {run} : le chrono du quiz est trop court'),
                          (consenting, f'Avis avec accord IA {run} : ajouter un mode équipe au quiz')):
            r = page.request.post(f'{ORIGIN}/api/feedback', data={'guest_id': gid, 'name': 'Invité recette', 'kind': 'idea', 'text': text})
            assert r.status == 200, r.text()
        page.goto('/admin')  # session admin déjà ouverte par /api/admin/login : pas de code à taper
        page.wait_for_timeout(1500)
        if page.locator('#pin').is_visible():
            page.locator('#pin').fill(PIN)
            page.locator('#pin').press('Enter')
        page.locator('button[data-tab="feedback"]').click()
        items = page.locator('.fbx-items')
        pw.expect(items).to_contain_text(f'Avis sans accord IA {run}', timeout=20000)

        def open_item(text):
            page.locator('.fbx-items .fbx-row', has_text=text).first.click()
            det = page.locator('.fbx-detail .fbx-det')
            pw.expect(det).to_contain_text(text)
            det.locator('.fbx-seg4 [data-fbstage="study"]').click()  # « À étudier » : là où « Demande d'étude » apparaîtrait
            page.wait_for_timeout(600)
            return det

        det = open_item(f'Avis sans accord IA {run}')
        pw.expect(det).to_contain_text("n'a pas accepté l'IA")
        assert det.locator('[data-fbclaude], [data-fbprompt], [data-fbstudy]').count() == 0
        body = det.inner_text()
        for word in ('Envoyer à Claude', 'Copier le prompt', "Demande d'étude"):
            assert word not in body, word
        shot(page, '6-01-avis-sans-accord-ia', full=True)
        det = open_item(f'Avis avec accord IA {run}')
        assert det.locator('[data-fbclaude], [data-fbprompt], [data-fbstudy]').count() >= 1  # témoin : la règle ne cache pas tout
        assert "n'a pas accepté l'IA" not in det.inner_text()
        shot(page, '6-02-temoin-avis-avec-accord-ia', full=True)
    finally:
        ctx.close()


# ── Point 4 : blocage, de vrais comptes de test (bots membre1 / membre2, jamais ceux des simulateurs) ──────────────────

X_PHONE, Y_PHONE = '41790000109', '41790000110'
X_LOCAL = '079 000 01 09'


@pytest.fixture
def blocking_world():
    from tests.supabase_live.test_member_admin_live import TEST_URL, Session
    from tests.supabase_live.test_rsvp_digest_live import sql
    ids = {r['phone']: r['id'] for r in sql(f"select phone, id::text id from public.profiles where phone in ('{X_PHONE}', '{Y_PHONE}')")}
    x, y = ids[X_PHONE], ids[Y_PHONE]
    sql("insert into public.terms_acceptances (user_id, version) select p.id, (select terms_version from private.moderation_settings "
        f"where id = 1) from public.profiles p where p.phone in ('{X_PHONE}', '{Y_PHONE}') on conflict do nothing")
    sql(f"delete from public.direct_blocks where (user_id = '{x}' and blocked_id = '{y}') or (user_id = '{y}' and blocked_id = '{x}')")
    event = sql("insert into public.events (title, created_by, status, visibility, starts_at, notify_on_publish) values "
                f"('Soirée recette blocage 1512', '{x}', 'published', 'invited', now() + interval '2 days', false) returning id::text id")[0]['id']
    try:  # préparation comprise : un échec en route ne laisse ni soirée ni conversation sur la base de TEST
        yield from _blocking_world(x, y, event, sql, TEST_URL, Session)
    finally:
        sql(f"delete from public.direct_blocks where user_id = '{x}' and blocked_id = '{y}'")
        sql(f"delete from public.content_reports where reporter_id = '{x}' and target_id = '{y}' and comment like 'Bloqué par un membre%'")
        sql(f"delete from public.direct_chats where (user_a = '{x}' and user_b = '{y}') or (user_a = '{y}' and user_b = '{x}')")
        sql(f"delete from public.events where id = '{event}'")


def _blocking_world(x, y, event, sql, TEST_URL, Session):
    sql(f"insert into public.event_invites (event_id, user_id) values ('{event}', '{y}') on conflict do nothing")
    sql(f"insert into public.rsvps (event_id, user_id, status) values ('{event}', '{x}', 'yes'), ('{event}', '{y}', 'yes') "
        "on conflict (event_id, user_id) do update set status = 'yes'")
    mia = Session(Y_PHONE)  # Mia écrit pour de vrai (règles de la base), dans la soirée et à deux
    r = httpx.post(f'{TEST_URL}/rest/v1/messages', headers=mia.headers, timeout=30,
                   json={'event_id': event, 'user_id': y, 'body': 'Mia dans la soirée 1512'})
    assert r.status_code == 201, r.text
    chat = mia.rpc('open_direct_chat', target=x)
    assert chat.status_code == 200, chat.text
    chat_id = chat.json() if isinstance(chat.json(), str) else chat.json().get('id') or chat.json().get('chat')
    r = httpx.post(f'{TEST_URL}/rest/v1/direct_messages', headers=mia.headers, timeout=30,
                   json={'chat_id': chat_id, 'body': 'Mia à deux 1512'})
    assert r.status_code == 201, r.text
    yield x, y, event


def test_point4_blocking_hides_messages_at_once_and_offers_unblock(browser, blocking_world):
    from tests.supabase_live.party_shell import ALONE_INIT
    x, y, event = blocking_world
    errors: list = []
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, color_scheme='dark', locale='fr-CH', user_agent=STORE_UA)
    ctx.add_init_script(ALONE_INIT)
    page = ctx.new_page()
    page.on('pageerror', lambda e: errors.append(str(e)))
    try:
        page.goto(f'{ORIGIN}/events/sign-in')
        pw.expect(page.get_by_text('Ton compte Party', exact=True)).to_be_visible(timeout=20000)
        page.get_by_label('Ton numéro de téléphone', exact=True).fill(X_LOCAL)
        page.get_by_role('button', name='Recevoir un code par SMS').click()
        page.get_by_placeholder('123456', exact=True).fill('123456')
        page.get_by_role('button', name='Se connecter', exact=True).click()
        page.wait_for_timeout(3000)
        # Avant : le message de Mia dans la discussion de la soirée et à deux.
        page.goto(f'{ORIGIN}/events/event/{event}/chat')
        pw.expect(page.get_by_text('Mia dans la soirée 1512')).to_be_visible(timeout=30000)
        shot(page, '4-01-discussion-soiree-avant')
        page.goto(f'{ORIGIN}/events/chats')
        page.get_by_text('Mia à deux 1512').first.click(timeout=30000)
        pw.expect(page.get_by_text('Mia à deux 1512').last).to_be_visible(timeout=20000)
        shot(page, '4-02-message-a-deux-avant')
        # Bloquer depuis le mini-profil (fiche de la soirée, liste des participants).
        page.goto(f'{ORIGIN}/events/event/{event}')
        profile = page.get_by_role('button', name=re.compile(r'^Profil de .*Mia'))
        profile.first.click(timeout=30000)
        sheet = page.get_by_test_id('mini-profile')
        pw.expect(sheet).to_be_visible(timeout=15000)
        sheet.get_by_role('button', name=re.compile(r'^Bloquer ')).click()
        sheet.get_by_role('button', name=re.compile(r'^Confirmer le blocage de ')).click()
        pw.expect(sheet.get_by_role('button', name='Débloquer')).to_be_visible(timeout=10000)
        shot(page, '4-03-mini-profil-debloquer')
        # Aussitôt : plus rien de Mia, ni dans la soirée, ni à deux.
        page.goto(f'{ORIGIN}/events/event/{event}/chat')
        page.wait_for_timeout(4000)
        assert page.get_by_text('Mia dans la soirée 1512').count() == 0
        shot(page, '4-04-discussion-soiree-apres')
        page.goto(f'{ORIGIN}/events/chats')
        page.wait_for_timeout(4000)
        shot(page, '4-05-discussions-apres')
        assert page.get_by_text('Mia à deux 1512').count() == 0
        assert not errors, errors
    finally:
        ctx.close()


# ── Version finale (15.12, 027e387f) : classement général du Quiz et prénoms refusés de l'app ──────────────────────────

def test_final_quiz_general_board_shows_the_others_as_joueur_n_and_new_names_are_refused(browser):
    run = uuid.uuid4().hex[:6]
    gids = {n: f'recette1512-quiz-{n.lower()}-{run}' for n in ('Lea', 'Tom', 'Zoe')}
    names = {'Lea': 'Léa', 'Tom': 'Tom', 'Zoe': 'Zoé'}
    # 1. Une partie de Quiz de l'app (Paliers : une question chacun, puis « s'arrêter »), menée jusqu'au bout.
    r = httpx.post(f'{ORIGIN}/api/games', headers={'User-Agent': STORE_UA}, timeout=20,
                   json={'type': 'quiz', 'guest_id': gids['Lea'], 'name': 'Léa', 'terms': True})
    assert r.status_code == 200, r.text
    code = r.json()['code']
    for key in ('Tom', 'Zoe'):
        assert api(code, gids[key], names[key], 'join').status_code == 200
    assert api(code, gids['Lea'], 'Léa', 'qset', settings={'mode': 'ladder'}).status_code == 200
    assert api(code, gids['Lea'], 'Léa', 'start').status_code == 200
    for key, gid in gids.items():
        r = api(code, gid, names[key], 'qans', amount=0)
        assert r.status_code == 200, r.text
        api(code, gid, names[key], 'qstop')  # déjà fini (mauvaise réponse) : « Rien à arrêter », sans effet
    for _ in range(20):
        if view(code, gids['Lea'])['phase'] == 'end':
            break
        time.sleep(.5)
    # 2. Chacun voit son prénom ; les autres sont « Joueur N » (la vue du serveur, puis l'écran de Léa).
    for key, gid in gids.items():
        board = view(code, gid)['quiz']['leaderboard']
        shown = json.dumps(board, ensure_ascii=False)
        others = [names[k] for k in gids if k != key]
        assert names[key] in shown and not any(o in shown for o in others), (key, board)
        assert 'Joueur ' in shown, board
    ctx, lea = player(browser, 'Léa', gids['Lea'], '', code)
    try:
        lea.wait_for_function("game && game.type === 'quiz' && game.phase === 'end'")
        lea.wait_for_timeout(1500)
        # Le podium de CETTE partie garde les prénoms de la table (☰ › Signaler) ; le classement général (.qz-lb), non.
        board_text = lea.locator('.qz-lb').first.inner_text()
        assert 'Classement général' in board_text and 'Joueur ' in board_text, board_text
        assert 'Tom' not in board_text and 'Zoé' not in board_text and 'Léa' in board_text, board_text
        lea.locator('.qz-lb').first.scroll_into_view_if_needed()
        shot(lea, 'f-01-quiz-classement-general-joueur-n', full=True)
    finally:
        ctx.close()
    # 3. « Con » et « Mongolien » : refusés comme prénoms dans l'app.
    ctx, page = phone(browser)
    try:
        page.wait_for_selector('#gName:not(.hidden) #gTermsCheck')
        page.check('#gTermsCheck')
        for i, bad in enumerate(('Con', 'Mongolien')):
            page.fill('#gNameInput', bad)
            page.click('#gNameForm button')
            page.wait_for_function("document.getElementById('gTermsNote').textContent.includes('pas accepté')")
            assert page.locator('#gHome').is_hidden() and page.evaluate("localStorage.getItem('vp_name')") is None
            shot(page, f'f-0{i + 2}-prenom-{bad.lower()}-refuse')
            page.evaluate("document.getElementById('gTermsNote').textContent = ''")
        assert not page.errors, page.errors
    finally:
        ctx.close()

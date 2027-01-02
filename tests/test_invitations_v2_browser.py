"""Invitations v2 (05.11.2026, bêta), module web dans un vrai navigateur (Supabase simulé, aucun SMS réel) :
- organisateur : carte « Invités » (compteurs, filtres, qui a invité qui, liens envoyés), relance, feuille « Inviter »
  (lien pour une personne / pour plusieurs, places, QR), ajouter quelqu'un de Party hors du groupe ;
- invité sans app : carte lisible sans compte (noms échappés) → « Je viens » → page de connexion NORMALE de l'app (pays,
  numéro, code ; 10.11 : plus de formulaire à part) → retour sur le lien, la réponse part d'elle-même → confirmation avec
  calendrier, itinéraire, la fiche de l'événement et Party proposé sans obligation ;
- Android : le doigt posé sur une ligne d'invité (qui glisse à gauche) fait toujours défiler la page.
Captures (390 px, thème sombre) dans $INVITES_SHOTS si la variable est définie."""
import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

from tests.test_events_browser import ANDROID_PHONE, DIST, EVENT, ROOT, USER, browser, login, mock_services, pw  # noqa: F401

pytestmark = pytest.mark.skipif(not (DIST / 'index.html').exists(), reason='Construire web/events avant les tests navigateur')
TOKEN = '6b1f6f0e-4a8e-4c55-9d43-2f0b7c1d9e21'
SHOTS = Path(os.environ['INVITES_SHOTS']) if os.environ.get('INVITES_SHOTS') else None
SNEAKY = '<img src=x onerror="window.__xss=1">Ludo'
CORS = {'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': 'authorization, apikey, content-type, x-client-info, prefer, accept-profile, content-profile',
        'Access-Control-Allow-Methods': 'GET, POST, PATCH, DELETE, OPTIONS'}
IDS = [f'aaaaaaaa-0000-4000-8000-00000000000{i}' for i in range(10)]


def guest(i, name, status, source, **more):
    return {'id': IDS[i], 'name': name, 'avatar_url': None, 'status': status, 'waitlisted': False, 'plus_ones': 0, 'source': source,
            'group': 'Vendredi Party' if source == 'vip' else None, 'invited_by': None, 'invited_by_id': None, 'link_label': None,
            'link_token': None, 'has_app': True, 'light': False, 'nudged_today': False, 'removable': source in ('person', 'link'), **more}


GUEST_LIST = {
    'vip': True, 'public': False, 'vip_name': 'Vendredi Party', 'groups': [],
    'people': [
        guest(0, 'Mariana', 'yes', 'vip'), guest(1, 'Julien', 'yes', 'vip'), guest(2, 'Sofia', 'maybe', 'vip'), guest(3, 'Kevin', None, 'vip'),
        guest(4, 'Marco Costa', 'yes', 'person', invited_by='Compte de démonstration', invited_by_id=USER),
        guest(5, 'Léa', 'maybe', 'link', link_label='Léa', has_app=False, light=True, invited_by='Compte de démonstration', invited_by_id=USER,
              link_token=TOKEN),
        guest(6, 'Anaïs', None, 'person', invited_by='Julien', invited_by_id=IDS[1], has_app=False),
        guest(7, 'Tom', 'no', 'link', has_app=False, light=True),
    ],
    'links': [
        {'token': TOKEN, 'label': 'Tom', 'max_uses': 1, 'uses': 0, 'created_at': '2030-11-01T10:00:00Z', 'expires_at': '2030-11-15T10:00:00Z',
         'opened_at': None, 'state': 'pending', 'version': 2, 'created_by': 'Compte de démonstration', 'created_by_id': USER,
         'nudged_today': False, 'arrivals': []},
        {'token': IDS[9], 'label': None, 'max_uses': 4, 'uses': 2, 'created_at': '2030-11-01T10:00:00Z', 'expires_at': '2030-11-15T10:00:00Z',
         'opened_at': '2030-11-01T12:00:00Z', 'state': 'opened', 'version': 2, 'created_by': 'Compte de démonstration', 'created_by_id': USER,
         'nudged_today': False, 'arrivals': [{'id': IDS[7], 'name': 'Tom', 'status': 'no'}, {'id': IDS[5], 'name': 'Léa', 'status': 'maybe'}]},
    ],
}
CARD = {'state': 'pending', 'version': 2, 'label': 'Léa', 'places_left': None, 'inviter': SNEAKY, 'title': 'Halloween chez Ludo',
        'status': 'published', 'date_mode': 'fixed', 'starts_at': '2030-11-13T19:00:00Z', 'ends_at': None, 'all_day': False,
        'location_name': 'Chez Ludo, Sion', 'cover_url': None, 'description': 'Déguisement bienvenu. Amène un truc à grignoter.',
        'allow_maybe': True, 'closed': False, 'going': 11, 'going_names': ['Mariana', 'Marco', 'Sofia'], 'mine': None, 'event_id': None,
        'location_address': None, 'location_url': None, 'me_named': False}
ACCEPTED = {'event_id': EVENT, 'status': 'yes', 'title': 'Halloween chez Ludo', 'starts_at': '2030-11-13T19:00:00Z', 'ends_at': None,
            'all_day': False, 'date_mode': 'fixed', 'location_name': 'Chez Ludo', 'location_address': 'Rue du Marché 4, Sion',
            'location_url': None, 'description': None, 'waitlisted': False}


@pytest.fixture(scope='module')
def v2_origin(tmp_path_factory):
    """Party avec les Invitations v2 allumées (comme le site de test)."""
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env = {**os.environ, 'DATA_DIR': str(tmp_path_factory.mktemp('party-invites-data')), 'EVENTS_WEB_DIR': str(DIST), 'ADMIN_PIN': '8462',
           'SPOTIFY_CLIENT_ID': '', 'SPOTIFY_CLIENT_SECRET': '', 'PYTHONDONTWRITEBYTECODE': '1', 'INVITES_V2_ENABLED': '1'}
    process = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', str(port), '--lifespan', 'off'],
                               cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    origin = f'http://127.0.0.1:{port}'
    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            try:
                if httpx.get(origin, timeout=1).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(.05)
        else:
            raise AssertionError('Le serveur Party de test ne démarre pas')
        yield origin
    finally:
        process.terminate()
        process.wait(timeout=5)


def mock_invites(page, guest_list=None, card=None) -> list:
    """Fonctions des Invitations v2, comme la base (après mock_services : ces routes passent devant)."""
    calls = []
    replies = {'event_guest_list': guest_list or GUEST_LIST, 'invite_preview': card or CARD, 'accept_invite': ACCEPTED,
               'create_event_invite': {'token': TOKEN, 'expires_at': '2030-11-15T10:00:00Z', 'max_uses': 1, 'label': None},
               'invite_people': {'people': 1, 'groups': 0}, 'nudge_invitees': {'notified': 0, 'skipped': 0, 'share': [IDS[3]]},
               'nudge_invite_link': None, 'remove_invitee': None, 'revoke_invite_link': None}

    def handle(route):
        request = route.request
        if request.method == 'OPTIONS':
            return route.fulfill(status=204, headers=CORS)
        name = request.url.split('?')[0].rsplit('/', 1)[-1]
        calls.append((name, json.loads(request.post_data or '{}')))
        route.fulfill(status=200, content_type='application/json', headers=CORS, body=json.dumps(replies[name]))
    for name in replies:
        page.route(f'https://gsuetixzobooggeaubvb.supabase.co/rest/v1/rpc/{name}', handle)
    return calls


def shot(page, name: str, full: bool = False):
    if SHOTS:
        page.wait_for_timeout(900)  # fin des apparitions (fondu, montée)
        SHOTS.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(SHOTS / f'{name}.png'), full_page=full)


def open_event(page, origin, expand: bool = True):
    page.goto(f'{origin}/events/', wait_until='domcontentloaded')
    login(page)
    page.get_by_text('Sortie de démonstration (test local)', exact=True).click()
    card = page.get_by_label('Invités', exact=True)
    pw.expect(card.get_by_text('Invités · 9', exact=True)).to_be_visible(timeout=15000)
    if expand:
        expand_guests(card)
    return card


def expand_guests(card):
    """La carte Invités est repliée par défaut (12.11) : « Voir le détail » montre filtres, listes et liens."""
    card.get_by_role('button', name='Voir le détail des invités').click()
    pw.expect(card.get_by_role('button', name='Réduire la liste des invités')).to_be_visible()


def test_organizer_sees_who_comes_filters_nudges_and_invites(browser, v2_origin):  # noqa: F811
    context = browser.new_context(viewport={'width': 390, 'height': 844}, color_scheme='dark')
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    try:
        mock_services(page, people=[{'id': IDS[8], 'display_name': 'Marcel'}])
        calls = mock_invites(page)
        card = open_event(page, v2_origin)
        # Vue d'ensemble : la règle, les compteurs, qui a invité qui, les liens envoyés.
        pw.expect(card.get_by_text('Vendredi Party + 4 invités', exact=True)).to_be_visible()
        for label in ('3 Présents', '2 Peut-être', '1 Absents', '2 Pas répondu', '1 Lien pas ouvert'):
            pw.expect(card.get_by_role('tab', name=label)).to_be_visible()
        pw.expect(card.get_by_text('Ajouté par toi', exact=True)).to_be_visible()
        pw.expect(card.get_by_text('Par le lien « Léa » · de toi', exact=True)).to_be_visible()
        pw.expect(card.get_by_text('Ajouté par Julien', exact=True)).to_be_visible()
        pw.expect(card.get_by_text('Lien pour Tom', exact=True)).to_be_visible()
        pw.expect(card.get_by_text('2 sur 4 places', exact=False)).to_be_visible()
        card.scroll_into_view_if_needed()
        shot(page, '01-organisateur-carte-invites', full=True)
        page.mouse.move(195, 600)
        page.mouse.wheel(0, 700)
        shot(page, '01b-organisateur-en-plus-et-liens')

        # Filtre « Pas répondu » : seulement Kevin (dans le groupe) et Anaïs.
        card.get_by_role('tab', name='2 Pas répondu').click()
        pw.expect(card.get_by_text('Anaïs', exact=True)).to_be_visible()
        pw.expect(card.get_by_text('Mariana', exact=True)).to_have_count(0)
        shot(page, '02-organisateur-filtre-pas-repondu', full=True)
        # Relancer Anaïs (sans l'app) : la fenêtre de relance propose le partage de son lien (19.11 : partage au toucher,
        # Safari refusait navigator.share après l'attente du réseau) ; copié → la base note la relance.
        context.grant_permissions(['clipboard-read', 'clipboard-write'])
        card.get_by_role('button', name='Relancer Anaïs').click()
        relance = page.get_by_label('Relance', exact=True)
        pw.expect(relance.get_by_text('Anaïs n’a pas l’app : envoie-lui le lien', exact=True)).to_be_visible(timeout=5000)
        relance.get_by_role('button', name='Copier le message').click()
        pw.expect(page.get_by_text('Message copié', exact=False)).to_be_visible(timeout=5000)
        relance.get_by_role('button', name='Fermer', exact=True).last.click()
        assert ('nudge_invitees', {'e': EVENT, 'people': [IDS[6]]}) in calls
        card.get_by_role('tab', name='2 Pas répondu').click()  # retour à tout

        # « + » : la feuille Inviter. Lien pour une personne, prénom noté, copié.
        card.get_by_role('button', name='Inviter', exact=True).click()
        sheet = page.get_by_label('Inviter à Sortie de démonstration (test local)')
        pw.expect(sheet.get_by_text('🔗 Envoyer le lien', exact=True)).to_be_visible(timeout=5000)
        page.wait_for_timeout(600)  # la feuille finit de monter
        shot(page, '03-organisateur-feuille-inviter')
        sheet.get_by_role('tab', name='Une personne').click()
        sheet.get_by_label('Pour qui ? (facultatif)').fill('Léa')
        pw.expect(sheet.get_by_text('Salut Léa !', exact=False)).to_be_visible()
        sheet.get_by_role('button', name='Copier').click()
        pw.expect(sheet.get_by_text('✓ Lien prêt', exact=False)).to_be_visible(timeout=5000)
        # Le lien « Plusieurs » se prépare à l'ouverture (partage dans le toucher, 16.12) ; celui de Léa au toucher.
        created = [c for c in calls if c[0] == 'create_event_invite']
        assert created[-1] == ('create_event_invite', {'e': EVENT, 'places': 1, 'until': None, 'label': 'Léa'})
        shot(page, '04-organisateur-lien-une-personne')
        # Pour plusieurs (retour de l'admin du 11.11) : sans limite par défaut, jusqu'à la fin de l'événement, sans durée
        # à choisir ; − / + pour un nombre de places, + au-delà de 50 revient à ∞. QR code.
        sheet.get_by_role('tab', name='Plusieurs').click()
        pw.expect(sheet.get_by_label('Sans limite', exact=True).first).to_be_visible()
        pw.expect(sheet.get_by_text('Sans limite : tous ceux qui ont le lien peuvent répondre.', exact=True)).to_be_visible()
        pw.expect(sheet.get_by_text('Valable jusqu’au lendemain de l’événement', exact=False)).to_be_visible()
        shot(page, '04b-organisateur-lien-plusieurs-sans-limite')
        assert sheet.get_by_role('radio', name='7 jours').count() == 0 and sheet.get_by_role('radio', name='3 jours').count() == 0
        sheet.get_by_role('button', name='Une place de moins').click()
        pw.expect(sheet.get_by_text('Les 50 premiers qui répondent', exact=False)).to_be_visible()
        sheet.get_by_role('button', name='Sans limite').click()
        sheet.get_by_role('button', name='QR code').click()
        pw.expect(page.get_by_text('Montre ce code', exact=True)).to_be_visible(timeout=5000)
        pw.expect(page.get_by_text('👥 Pour plusieurs · sans limite', exact=True)).to_be_visible()
        args = [c for c in calls if c[0] == 'create_event_invite'][-1][1]
        assert args == {'e': EVENT, 'places': 0, 'until': None, 'label': None}
        shot(page, '05-organisateur-qr-plusieurs')
        page.get_by_role('button', name='Fermer', exact=True).last.click()

        # Ajouter quelqu'un de Party, hors du groupe : puce, puis « Inviter Marcel ».
        sheet.get_by_label('Chercher une personne ou un groupe').fill('marc')
        sheet.get_by_role('button', name='Ajouter Marcel').click()
        pw.expect(sheet.get_by_text('Vendredi Party + 5 invités', exact=True)).to_be_visible()
        shot(page, '06-organisateur-ajouter-quelqu-un-de-party')
        sheet.get_by_role('button', name='Inviter Marcel').click()
        pw.expect(page.get_by_text('Marcel : invités, prévenus dans Party', exact=True)).to_be_visible(timeout=5000)
        assert ('invite_people', {'e': EVENT, 'people': [IDS[8]], 'groups': []}) in calls
        assert page.locator('html').evaluate('e => e.scrollWidth <= innerWidth')
        assert not errors, errors
    finally:
        context.close()


def test_guest_without_app_signs_in_by_the_normal_page_then_the_answer_is_sent(browser, v2_origin):  # noqa: F811
    context = browser.new_context(viewport={'width': 390, 'height': 844}, color_scheme='dark')
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    try:
        mock_services(page)
        calls = mock_invites(page, card={**CARD, 'inviter': 'Ludo'})
        page.goto(f'{v2_origin}/events/invite/{TOKEN}', wait_until='domcontentloaded')
        # Sans compte : qui invite, quoi, quand, où, qui vient.
        pw.expect(page.get_by_text('Ludo t’invite, Léa', exact=True)).to_be_visible(timeout=15000)
        pw.expect(page.get_by_text('Halloween chez Ludo', exact=True)).to_be_visible()
        pw.expect(page.get_by_text('L’adresse exacte après ta réponse', exact=True)).to_be_visible()
        pw.expect(page.get_by_text('Mariana, Marco, Sofia et 8 autres viennent', exact=True)).to_be_visible()
        assert ('invite_preview', {'token': TOKEN, 'opened': True}) in calls  # « A ouvert » chez l'organisateur
        # Apple 1.2 (27.11) : signalable sans compte, par e-mail, avec le délai et l'adresse.
        report = page.get_by_test_id('invite-report')
        pw.expect(report).to_have_text('🚩 Signaler cette invitation')
        assert report.get_attribute('href').startswith('mailto:support@vendrediparty.ch?subject=')
        pw.expect(page.get_by_text('Traité sous 24 h · support@vendrediparty.ch', exact=False)).to_be_visible()
        shot(page, '07-invite-carte-sans-compte', full=True)

        page.get_by_role('button', name='Je viens !').click()
        # Inscription par le parcours normal de l'app (10.11) : la page de connexion, avec le choix du pays.
        pw.expect(page.get_by_text('Ton compte Party', exact=True)).to_be_visible(timeout=10000)
        # Recette UX du 14.11 : la page dit pourquoi elle demande un numéro.
        pw.expect(page.get_by_text('Pour envoyer ta réponse, entre ton numéro', exact=False)).to_be_visible()
        pw.expect(page.get_by_role('radio', name='France +33')).to_be_visible()
        pw.expect(page.get_by_label('Numéro de portable')).to_have_count(0)  # plus de formulaire à part (+41 imposé)
        shot(page, '08-invite-connexion-normale')
        login(page)
        # Retour sur le lien : la réponse choisie avant part d'elle-même (profil complet), sans retoucher « Je viens ».
        pw.expect(page.get_by_text('C’est noté, Camille !', exact=True)).to_be_visible(timeout=15000)
        pw.expect(page.get_by_text('Ludo est prévenu.', exact=True)).to_be_visible()
        assert ('accept_invite', {'token': TOKEN, 'answer': 'yes', 'first_name': None}) in calls
        assert [c[0] for c in calls].count('accept_invite') == 1
        pw.expect(page.get_by_role('button', name='Voir l’événement', exact=True)).to_be_visible()
        pw.expect(page.get_by_text('Rue du Marché 4, Sion', exact=True)).to_be_visible()
        pw.expect(page.get_by_role('button', name='Ajouter à mon agenda')).to_be_visible()
        pw.expect(page.get_by_role('button', name='📍 Itinéraire')).to_be_visible()
        pw.expect(page.get_by_role('button', name='Installer Party')).to_be_visible()
        shot(page, '10-invite-confirmation', full=True)
        page.get_by_role('button', name='Plus tard').click()
        pw.expect(page.get_by_role('button', name='Installer Party')).to_have_count(0)
        assert page.locator('html').evaluate('e => e.scrollWidth <= innerWidth')
        assert not errors, errors
    finally:
        context.close()


def test_a_used_link_says_why_and_offers_no_answer(browser, v2_origin):  # noqa: F811
    context = browser.new_context(viewport={'width': 390, 'height': 844})
    page = context.new_page()
    try:
        mock_services(page)
        mock_invites(page, card={**CARD, 'state': 'full'})
        page.goto(f'{v2_origin}/events/invite/{TOKEN}', wait_until='domcontentloaded')
        pw.expect(page.get_by_text('Ce lien a déjà servi', exact=False)).to_be_visible(timeout=15000)
        # Le prénom de qui invite est du texte, jamais du HTML.
        pw.expect(page.get_by_text(f'{SNEAKY} t’invite, Léa', exact=True)).to_be_visible()
        assert page.evaluate('window.__xss') is None and page.locator('img[src="x"]').count() == 0
        pw.expect(page.get_by_role('button', name='Je viens !')).to_have_count(0)
    finally:
        context.close()


def test_android_finger_on_a_guest_row_scrolls_the_page(browser, v2_origin):  # noqa: F811
    """Lignes qui glissent vers la gauche (Relancer, Retirer) : un geste vertical qui part d'une ligne fait défiler la
    fiche (retour #10 : jamais de doigt « bloqué » sur une carte)."""
    many = {**GUEST_LIST, 'people': [guest(i % 8, f'Invité {i}', None, 'person') | {'id': f'bbbbbbbb-0000-4000-8000-{i:012d}'} for i in range(30)]}
    context = browser.new_context(**ANDROID_PHONE)
    page = context.new_page()
    try:
        mock_services(page)
        mock_invites(page, guest_list=many)
        page.goto(f'{v2_origin}/events/', wait_until='domcontentloaded')
        login(page)
        page.get_by_text('Sortie de démonstration (test local)', exact=True).click()
        expand_guests(page.get_by_label('Invités', exact=True))
        row = page.get_by_text('Invité 3', exact=True)
        pw.expect(row).to_be_visible(timeout=15000)
        row.scroll_into_view_if_needed()
        scroller = """() => { let el = [...document.querySelectorAll('*')].find(e => e.textContent === 'Invité 3' && !e.children.length);
                       while (el && !(el.scrollHeight > el.clientHeight + 50 && /(auto|scroll)/.test(getComputedStyle(el).overflowY))) el = el.parentElement;
                       return el ? el.scrollTop : null; }"""
        before = page.evaluate(scroller)
        assert before is not None
        box = row.bounding_box()
        cdp = context.new_cdp_session(page)
        cdp.send('Input.synthesizeScrollGesture', {'x': box['x'] + 20, 'y': box['y'] + box['height'] / 2,
                                                    'yDistance': -350, 'gestureSourceType': 'touch', 'speed': 1200})
        page.wait_for_timeout(500)
        assert page.evaluate(scroller) > before + 100, 'le doigt sur une ligne d’invité n’a pas fait défiler la page'
    finally:
        context.close()


def test_an_account_without_the_terms_sees_the_terms_sheet_before_its_answer(browser, v2_origin):  # noqa: F811
    """Bug de la campagne des bots (06.11) : CGU exigées (prod), l'invité restait bloqué sur 403 terms_required. Depuis le
    10.11, les CGU s'acceptent dans « Faisons connaissance » ; un ancien compte qui ne les a pas acceptées voit la feuille
    des CGU (jamais d'acceptation silencieuse), puis sa réponse part une seule fois de plus."""
    context = browser.new_context(viewport={'width': 390, 'height': 844}, color_scheme='dark')
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    try:
        mock_services(page)
        calls = mock_invites(page, card={**CARD, 'inviter': 'Ludo'})
        terms = {'accepted': False}

        def my_terms(route):
            if route.request.method == 'OPTIONS':
                return route.fulfill(status=204, headers=CORS)
            calls.append(('my_terms', {}))
            route.fulfill(status=200, content_type='application/json', headers=CORS, body=json.dumps(
                {'version': '2026-11-04', 'accepted': terms['accepted'], 'accepted_at': None, 'contact_email': None, 'enforced': True}))

        def accept_terms(route):
            if route.request.method == 'OPTIONS':
                return route.fulfill(status=204, headers=CORS)
            calls.append(('accept_terms', json.loads(route.request.post_data or '{}')))
            terms['accepted'] = True
            route.fulfill(status=200, content_type='application/json', headers=CORS, body=json.dumps(
                {'version': '2026-11-04', 'accepted': True, 'accepted_at': '2026-11-06T10:00:00Z', 'contact_email': None, 'enforced': True}))

        def accept_invite(route):  # comme la base quand les CGU sont exigées et pas encore acceptées
            if route.request.method == 'OPTIONS':
                return route.fulfill(status=204, headers=CORS)
            calls.append(('accept_invite', json.loads(route.request.post_data or '{}')))
            if not terms['accepted']:
                return route.fulfill(status=403, content_type='application/json', headers=CORS, body=json.dumps(
                    {'code': '42501', 'message': 'terms_required: accepte les conditions d\'utilisation de Party pour publier (Réglages › Confidentialité).'}))
            route.fulfill(status=200, content_type='application/json', headers=CORS, body=json.dumps(ACCEPTED))
        page.route('https://gsuetixzobooggeaubvb.supabase.co/rest/v1/rpc/my_terms', my_terms)
        page.route('https://gsuetixzobooggeaubvb.supabase.co/rest/v1/rpc/accept_terms', accept_terms)
        page.route('https://gsuetixzobooggeaubvb.supabase.co/rest/v1/rpc/accept_invite', accept_invite)

        page.goto(f'{v2_origin}/events/invite/{TOKEN}', wait_until='domcontentloaded')
        page.get_by_role('button', name='Je viens !').click()
        login(page)
        # La feuille des CGU, avec le geste explicite (Apple 1.2), puis la réponse.
        pw.expect(page.get_by_text('Avant de répondre', exact=True)).to_be_visible(timeout=15000)
        shot(page, '11-invite-cgu-feuille')
        page.get_by_role('button', name='J’accepte').click()
        pw.expect(page.get_by_text('C’est noté, Camille !', exact=True)).to_be_visible(timeout=10000)
        names = [c[0] for c in calls]
        assert ('accept_terms', {'p_version': '2026-11-04'}) in calls
        assert names.index('accept_terms') < len(names) - 1 - names[::-1].index('accept_invite'), names
        assert names.count('accept_invite') == 2, names  # refusée (CGU), puis acceptée une seule fois de plus
        assert ('accept_invite', {'token': TOKEN, 'answer': 'yes', 'first_name': None}) in calls
        pw.expect(page.get_by_text('terms_required', exact=False)).to_have_count(0)
        assert not errors, errors
    finally:
        context.close()


def test_later_on_the_terms_of_an_invitation_says_why_and_retry_opens_them(browser, v2_origin):  # noqa: F811
    """Nouvel arrivant (26.11) : « Plus tard » sur les conditions ne laisse ni phrase brute de la base (« Réglages ›
    Confidentialité ») ni écran muet : la page dit pourquoi, « Réessayer » rouvre les conditions, puis la réponse part."""
    context = browser.new_context(viewport={'width': 390, 'height': 844}, color_scheme='dark')
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    try:
        mock_services(page)
        calls = mock_invites(page, card={**CARD, 'inviter': 'Ludo'})
        terms = {'accepted': False}

        def answer(route):
            if route.request.method == 'OPTIONS':
                return route.fulfill(status=204, headers=CORS)
            name = route.request.url.split('?')[0].rsplit('/', 1)[-1]
            calls.append((name, json.loads(route.request.post_data or '{}')))
            if name == 'accept_terms':
                terms['accepted'] = True
            if name == 'accept_invite':
                if not terms['accepted']:
                    return route.fulfill(status=403, content_type='application/json', headers=CORS, body=json.dumps(
                        {'code': '42501', 'message': 'terms_required: accepte les conditions d\'utilisation de Party pour publier (Réglages › Confidentialité).'}))
                return route.fulfill(status=200, content_type='application/json', headers=CORS, body=json.dumps(ACCEPTED))
            route.fulfill(status=200, content_type='application/json', headers=CORS, body=json.dumps(
                {'version': '2026-11-25', 'accepted': terms['accepted'], 'accepted_at': None, 'contact_email': None, 'enforced': True}))
        for name in ('my_terms', 'accept_terms', 'accept_invite'):
            page.route(f'https://gsuetixzobooggeaubvb.supabase.co/rest/v1/rpc/{name}', answer)

        page.goto(f'{v2_origin}/events/invite/{TOKEN}', wait_until='domcontentloaded')
        page.get_by_role('button', name='Je viens !').click()
        login(page)
        sheet = page.get_by_label('Conditions d’utilisation')
        pw.expect(sheet.get_by_text('Avant de répondre', exact=True)).to_be_visible(timeout=15000)
        sheet.get_by_role('button', name='Plus tard', exact=True).click()
        pw.expect(page.get_by_text('Pour répondre, accepte d’abord les conditions d’utilisation de Party : touche « Réessayer » pour les relire.',
                                   exact=True)).to_be_visible(timeout=10000)
        pw.expect(page.get_by_text('Réglages › Confidentialité', exact=False)).to_have_count(0)
        shot(page, '12-invite-cgu-plus-tard')
        page.get_by_role('button', name='Réessayer', exact=True).click()
        pw.expect(page.get_by_label('Conditions d’utilisation').get_by_text('Avant de répondre', exact=True)).to_be_visible(timeout=10000)
        page.get_by_role('button', name='J’accepte les conditions', exact=True).click()
        pw.expect(page.get_by_text('C’est noté, Camille !', exact=True)).to_be_visible(timeout=10000)
        assert [c[0] for c in calls].count('accept_terms') == 1
        assert not errors, errors
    finally:
        context.close()


POLL_OPTIONS = [{'id': IDS[8], 'starts_at': '2030-11-20T19:00:00Z'}, {'id': IDS[9], 'starts_at': '2030-11-27T19:00:00Z'}]


def test_a_link_guest_answers_a_date_poll_by_voting_the_dates(browser, v2_origin):  # noqa: F811
    """Retour de l'admin (08.11) : par un lien, un sondage de dates ne proposait que « Je viens / Je ne peux pas » et
    l'invité était compté comme venant. Il vote maintenant les dates, comme dans l'app ; aucun « je viens » envoyé."""
    context = browser.new_context(viewport={'width': 390, 'height': 844}, color_scheme='dark')
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    votes = []
    try:
        mock_services(page)
        calls = mock_invites(page, card={**CARD, 'inviter': 'Ludo', 'date_mode': 'poll', 'starts_at': None, 'going': 0, 'going_names': []})
        accepted = {**ACCEPTED, 'status': None, 'date_mode': 'poll', 'starts_at': None}

        def accept(route):
            if route.request.method == 'OPTIONS':
                return route.fulfill(status=204, headers=CORS)
            calls.append(('accept_invite', json.loads(route.request.post_data or '{}')))
            route.fulfill(status=200, content_type='application/json', headers=CORS, body=json.dumps(accepted))

        def table(route):
            request = route.request
            if request.method == 'OPTIONS':
                return route.fulfill(status=204, headers=CORS)
            if '/date_options' in request.url:
                return route.fulfill(status=200, content_type='application/json', headers=CORS, body=json.dumps(POLL_OPTIONS))
            if request.method == 'POST':
                votes.append(json.loads(request.post_data or '{}'))
                return route.fulfill(status=201, content_type='application/json', headers=CORS, body='[]')
            route.fulfill(status=200, content_type='application/json', headers=CORS, body='[]')
        page.route('https://gsuetixzobooggeaubvb.supabase.co/rest/v1/rpc/accept_invite', accept)
        page.route('https://gsuetixzobooggeaubvb.supabase.co/rest/v1/date_options*', table)
        page.route('https://gsuetixzobooggeaubvb.supabase.co/rest/v1/date_votes*', table)

        page.goto(f'{v2_origin}/events/invite/{TOKEN}', wait_until='domcontentloaded')
        pw.expect(page.get_by_text('Date à définir', exact=True)).to_be_visible(timeout=15000)
        pw.expect(page.get_by_role('button', name='Je viens !')).to_have_count(0)
        shot(page, '20-sondage-carte', full=True)
        page.get_by_role('button', name='📅 Choisir mes dates').click()
        login(page)  # page de connexion normale, puis retour sur le lien
        pw.expect(page.get_by_text('Tes dates, Camille', exact=True)).to_be_visible(timeout=15000)
        assert ('accept_invite', {'token': TOKEN, 'answer': 'poll', 'first_name': None}) in calls
        yes = page.get_by_role('button', name=re.compile('^Oui : '))
        pw.expect(yes).to_have_count(2)
        yes.first.click()
        page.get_by_role('button', name=re.compile('^Non : ')).nth(1).click()
        pw.expect(page.get_by_text('C’est noté, Camille !', exact=True)).to_be_visible()
        assert [(v['option_id'], v['vote']) for v in votes] == [(IDS[8], 'yes'), (IDS[9], 'no')]
        pw.expect(page.get_by_role('button', name='Voir l’événement et les votes')).to_be_visible()
        pw.expect(page.get_by_role('button', name='Ajouter à mon agenda')).to_have_count(0)  # pas de date avant qu'elle soit fixée
        shot(page, '21-sondage-votes', full=True)
        assert page.locator('html').evaluate('e => e.scrollWidth <= innerWidth')
        assert not errors, errors
    finally:
        context.close()


def test_the_guest_card_of_a_date_poll_counts_who_voted(browser, v2_origin):  # noqa: F811
    """Retour de l'admin (08.11) : « 2 viennent » alors que 3 avaient voté. Pour un sondage, la carte compte les votants ;
    une ancienne réponse « je viens » donnée par un lien ne compte pas, et pas de « Peut-être » ni « Absents »."""
    voted = {IDS[0], IDS[2], IDS[5]}
    people = [{**p, 'voted': p['id'] in voted} for p in GUEST_LIST['people']]
    context = browser.new_context(viewport={'width': 390, 'height': 844}, color_scheme='dark')
    page = context.new_page()
    try:
        mock_services(page)
        mock_invites(page, guest_list={**GUEST_LIST, 'poll': True, 'people': people})
        card = open_event(page, v2_origin)
        pw.expect(card.get_by_text('3 ont voté les dates · ', exact=False)).to_be_visible()
        pw.expect(card.get_by_role('tab', name=re.compile('Ont voté'))).to_be_visible()
        pw.expect(card.get_by_role('tab', name=re.compile('Peut-être|Absents'))).to_have_count(0)
        pw.expect(card.get_by_text('A voté', exact=True).first).to_be_visible()
        shot(page, '22-sondage-invites', full=True)
    finally:
        context.close()


def test_the_invite_card_of_a_date_poll_shows_who_voted_not_who_comes(browser, v2_origin):  # noqa: F811
    """Avis bfe0c5d502fc / 39f148377a8f (10.11) : la carte d'un sondage disait « 2 viennent » alors que 3 avaient voté. Elle
    compte maintenant les votants, comme le sondage de la fiche."""
    context = browser.new_context(viewport={'width': 390, 'height': 844}, color_scheme='dark')
    page = context.new_page()
    try:
        mock_services(page)
        mock_invites(page, card={**CARD, 'inviter': 'Ludo', 'date_mode': 'poll', 'starts_at': None, 'going': 2,
                                 'going_names': ['Mariana', 'Marco'], 'voters': 3, 'voter_names': ['Anaïs', 'Mariana', 'Marco']})
        page.goto(f'{v2_origin}/events/invite/{TOKEN}', wait_until='domcontentloaded')
        pw.expect(page.get_by_text('Anaïs, Mariana, Marco ont voté', exact=True)).to_be_visible(timeout=15000)
        pw.expect(page.get_by_text('viennent', exact=False)).to_have_count(0)
    finally:
        context.close()


def test_a_closed_date_poll_says_so_before_asking_who_you_are(browser, v2_origin):  # noqa: F811
    """Agent « Bugs et affichage » (08.11) : sondage dont la date limite des votes est passée → la carte le dit tout de
    suite (avant on demandait prénom, numéro et code, puis le vote était refusé avec « Réessaie »)."""
    context = browser.new_context(viewport={'width': 390, 'height': 844}, color_scheme='dark')
    page = context.new_page()
    try:
        mock_services(page)
        mock_invites(page, card={**CARD, 'date_mode': 'poll', 'starts_at': None, 'closed': True})
        page.goto(f'{v2_origin}/events/invite/{TOKEN}', wait_until='domcontentloaded')
        pw.expect(page.get_by_text('Les votes sont fermés pour ce sondage : l’organisateur va fixer la date.', exact=True)).to_be_visible(timeout=15000)
        pw.expect(page.get_by_role('button', name='📅 Choisir mes dates')).to_have_count(0)
    finally:
        context.close()


ROW_OFFSET = """(name) => [...document.querySelectorAll('*')].find(e => e.textContent === name && !e.children.length)
    .closest('[data-testid="swipe-row"]')"""


def test_a_swiped_guest_row_closes_by_itself_and_only_one_stays_open(browser, v2_origin):  # noqa: F811
    """Retour de l'admin (08.11) : des lignes montraient « Retirer » toutes seules (un défilement un peu en biais les
    ouvrait et rien ne les refermait). Comme Mail : une seule ligne ouverte, et le défilement de la page la referme."""
    many = {**GUEST_LIST, 'people': [guest(i % 8, f'Invité {i}', None, 'person') | {'id': f'bbbbbbbb-0000-4000-8000-{i:012d}'} for i in range(20)]}
    context = browser.new_context(**ANDROID_PHONE)
    page = context.new_page()
    try:
        mock_services(page)
        mock_invites(page, guest_list=many)
        page.goto(f'{v2_origin}/events/', wait_until='domcontentloaded')
        login(page)
        page.get_by_text('Sortie de démonstration (test local)', exact=True).click()
        expand_guests(page.get_by_label('Invités', exact=True))
        pw.expect(page.get_by_text('Invité 3', exact=True)).to_be_visible(timeout=15000)
        page.wait_for_timeout(1500)  # fin de la mise en page de la carte (les lignes prennent leur largeur)
        offset = lambda name: page.evaluate(f"(n) => ({ROW_OFFSET})(n).scrollLeft", name)  # noqa: E731
        page.evaluate(f"(n) => {{ ({ROW_OFFSET})(n).scrollLeft = 9999 }}", 'Invité 3')
        page.wait_for_timeout(400)
        assert offset("Invité 3") > 50  # ouverte : « Retirer » visible
        page.evaluate(f"(n) => {{ ({ROW_OFFSET})(n).scrollLeft = 9999 }}", 'Invité 4')
        page.wait_for_timeout(700)
        assert offset('Invité 4') > 50 and offset('Invité 3') < 5  # une seule ouverte à la fois
        page.mouse.move(195, 500)
        page.mouse.wheel(0, 300)  # la page défile : la ligne ouverte se referme
        page.wait_for_timeout(700)
        assert offset('Invité 4') < 5
    finally:
        context.close()


def test_the_guest_card_is_folded_under_the_answer_and_unfolds(browser, v2_origin):  # noqa: F811
    """Demande de l'admin (12.11) : la fiche montre la description, puis la réponse, puis la carte Invités REPLIÉE (les
    chiffres en une ligne) ; « Voir le détail » montre filtres, listes et liens, « Réduire » les cache."""
    context = browser.new_context(viewport={'width': 390, 'height': 844}, color_scheme='dark')
    page = context.new_page()
    try:
        mock_services(page)
        mock_invites(page)
        card = open_event(page, v2_origin, expand=False)
        pw.expect(card.get_by_role('tablist', name='Filtrer les invités')).to_have_count(0)
        pw.expect(card.get_by_text('＋ Inviter d’autres personnes', exact=True)).to_have_count(0)
        pw.expect(card.get_by_role('button', name='Inviter', exact=True)).to_be_visible()
        folded = card.bounding_box()['height']
        answer = page.get_by_role('button', name='Présent', exact=False).first
        assert answer.bounding_box()['y'] < card.bounding_box()['y']
        shot(page, '40-invites-replie')
        expand_guests(card)
        pw.expect(card.get_by_role('tablist', name='Filtrer les invités')).to_be_visible()
        assert card.bounding_box()['height'] > folded * 2
        card.get_by_role('button', name='Réduire la liste des invités').click()
        pw.expect(card.get_by_role('tablist', name='Filtrer les invités')).to_have_count(0)
    finally:
        context.close()

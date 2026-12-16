"""Partie Événements « nickel » dans l'app App Store (contrôle du 16.12.2026), module construit, vrai navigateur, Supabase
simulé (aucune requête ne part) :
- après « Bloquer », la carte « Discussion » de la fiche ne montre plus le dernier message de la personne bloquée, même
  quand le blocage a été fait dans la discussion native (la fiche se relit à sa fermeture) ;
- Modifier › Enregistrer revient à la fiche ouverte : « ‹ » ramène à la liste (avant : la même fiche, en double) ;
- « Partager le lien… » marche au PREMIER toucher : le lien « Plusieurs » est prêt avant (Safari et l'app iPhone refusent le
  partage après une attente du réseau ; geste simulé ici, pas sur iPhone) ; lien pas encore prêt : jamais muet ;
- app App Store : les pages Agenda et Pronos ne se montent jamais (aucun appel agenda_* / prono_*) ;
- cloche de l'app : ni Zicou, ni Pronos, ni Agenda, ni Souvenirs (send-push : tests/test_store_app.py) ;
- fiche : annulé sans « À payer… », pas d'« Itinéraire » sans adresse, pas de « Scanner » sans Billets QR, 📨 pour
  « Envoyer à un ami », sondage d'un organisateur bloqué toujours lisible, « ✓ Ton vote est enregistré. »."""
import json
import time
from urllib.parse import parse_qs, urlparse

from tests.test_c2_acces_browser import CORS, GUS, SUPA, VICTOR, chat_routes, fulfill, message, mock_terms, new_page
from tests.test_events_browser import EVENT, USER, browser, events_origin, login, mock_services, pw  # noqa: F401
from tests.test_event_organizer_browser import field, launch, published
from tests.test_event_organizer_browser import open_event as open_org_event
from tests.test_invitations_v2_browser import TOKEN, mock_invites, v2_origin  # noqa: F401

STORE_UA = ('Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 '
            'PartyApp-iOS/1.0.0 PartyStore')
TITLE = 'Sortie de démonstration (test local)'
OTHER = '11111111-2222-4333-8444-555555555555'
YES = {'event_id': EVENT, 'user_id': USER, 'status': 'yes', 'plus_ones': 0, 'note': None, 'waitlisted': False}


def open_fiche(page, origin):
    page.goto(f'{origin}/events/', wait_until='domcontentloaded')
    login(page)
    pw.expect(page.get_by_text(TITLE, exact=True).first).to_be_visible(timeout=15000)
    page.get_by_text(TITLE, exact=True).first.click()
    pw.expect(page.get_by_role('heading', name=TITLE).first).to_be_visible(timeout=15000)


def test_the_discussion_card_never_shows_the_last_message_of_a_blocked_person(browser, v2_origin):  # noqa: F811
    ctx, page = new_page(browser)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    try:
        mock_services(page, people=[{'id': VICTOR, 'display_name': 'Bot Victor'}, {'id': GUS, 'display_name': 'Bot Gus'}])
        mock_terms(page, [], accepted=True)
        blocked = []
        page.route(f'{SUPA}/rest/v1/messages*', lambda r: fulfill(r, [message(2, VICTOR, 'Message de Victor'), message(1, GUS, 'Salut de Gus')]))
        page.route(f'{SUPA}/rest/v1/direct_blocks*', lambda r: fulfill(r, [{'blocked_id': b} for b in blocked]))
        open_fiche(page, v2_origin)
        card = page.get_by_role('link', name='Ouvrir la discussion', exact=False)
        pw.expect(card.get_by_text('Bot Victor : Message de Victor', exact=True)).to_be_visible(timeout=15000)
        # Victor bloqué dans la discussion NATIVE de l'app : elle prévient la page en se fermant ; la fiche se relit.
        blocked.append(VICTOR)
        page.evaluate("window.dispatchEvent(new Event('party-native-chat:closed'))")
        pw.expect(card.get_by_text('Bot Gus : Salut de Gus', exact=True)).to_be_visible(timeout=10000)
        pw.expect(page.get_by_text('Message de Victor', exact=False)).to_have_count(0)
        # Rechargée : toujours sans lui.
        page.reload(wait_until='domcontentloaded')
        pw.expect(page.get_by_role('link', name='Ouvrir la discussion', exact=False).get_by_text('Bot Gus : Salut de Gus', exact=True)).to_be_visible(timeout=15000)
        assert not errors, errors
    finally:
        ctx.close()


def test_saving_an_edit_goes_back_to_the_open_event_never_a_second_copy(browser, events_origin):  # noqa: F811
    context, page, frame, base, errors = launch(browser, events_origin, event=published())
    try:
        open_org_event(frame)
        pw.expect(frame.get_by_role('button', name='Retour : Événements')).to_be_visible(timeout=10000)
        frame.get_by_role('button', name='Modifier', exact=True).click()
        pw.expect(field(frame, 'Titre')).to_have_value('Soirée publiée', timeout=10000)
        field(frame, 'Titre').fill('Soirée publiée (modifiée)')
        frame.get_by_role('button', name='Enregistrer', exact=True).click()
        # La fiche ouverte, relue aussitôt (sans temps réel ici) ; un seul retour mène à la liste (avant : « Retour : Soirée
        # publiée », la même fiche une seconde fois).
        pw.expect(frame.get_by_text('Soirée publiée (modifiée)', exact=True).first).to_be_visible(timeout=10000)
        pw.expect(frame.get_by_role('button', name='Retour : Événements')).to_be_visible()
        assert frame.get_by_role('button', name='Retour : Soirée publiée', exact=False).count() == 0
        frame.get_by_role('button', name='Retour : Événements').click()
        pw.expect(frame.get_by_role('button', name='Proposer un événement', exact=True)).to_be_visible(timeout=10000)
        assert not errors, errors
    finally:
        context.close()


# Partage au toucher seulement, comme WebKit : le geste vaut pendant l'événement (et ses microtâches), jamais après une
# réponse du réseau. navigator.share et la copie refusent hors du geste (NotAllowedError).
GESTURE = """
window.__shared = []; window.__copied = []; window.__gesture = false;
for (const type of ['pointerdown', 'pointerup', 'mousedown', 'mouseup', 'click', 'touchend']) {
  window.addEventListener(type, () => { window.__gesture = true; setTimeout(() => { window.__gesture = false; }, 0); }, true);
}
navigator.share = (data) => window.__gesture ? (window.__shared.push(data), Promise.resolve())
  : Promise.reject(new DOMException('Pas de geste', 'NotAllowedError'));
try { Object.defineProperty(navigator, 'clipboard', { value: { writeText: (t) => window.__gesture
  ? (window.__copied.push(t), Promise.resolve()) : Promise.reject(new DOMException('Pas de geste', 'NotAllowedError')) } }); } catch (e) {}
"""


def slow_invite(page, calls):
    """create_event_invite lent (300 ms) : sa réponse arrive toujours après le geste."""
    def handle(route):
        if route.request.method == 'OPTIONS':
            return route.fulfill(status=204, headers=CORS)
        args = json.loads(route.request.post_data or '{}')
        calls.append(args)
        time.sleep(0.3)
        tok = TOKEN[:-2] + f'{len(calls):02d}'
        fulfill(route, {'token': tok, 'expires_at': '2030-11-15T23:00:00Z', 'max_uses': 10000 if args.get('places') == 0 else 1,
                        'label': args.get('label')})
    page.route(f'{SUPA}/rest/v1/rpc/create_event_invite', handle)


def test_share_the_link_works_on_the_first_tap_and_is_never_silent(browser, v2_origin):  # noqa: F811
    ctx, page = new_page(browser)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.add_init_script(GESTURE)
    try:
        mock_services(page)
        mock_invites(page)
        created = []
        slow_invite(page, created)
        open_fiche(page, v2_origin)
        page.get_by_label('Invités', exact=True).get_by_role('button', name='Inviter', exact=True).click()
        sheet = page.get_by_label(f'Inviter à {TITLE}')
        # Le lien « Plusieurs » (réglage par défaut) se prépare dès l'ouverture : prêt avant le toucher.
        pw.expect(sheet.get_by_text('✓ Lien prêt', exact=False)).to_be_visible(timeout=10000)
        assert created == [{'e': EVENT, 'places': 0, 'until': None, 'label': None}]
        sheet.get_by_role('button', name='Partager le lien…', exact=True).click()
        page.wait_for_function('window.__shared.length === 1', timeout=5000)
        assert page.evaluate('window.__shared[0].url').endswith(f'/events/invite/{TOKEN[:-2]}01')
        assert len(created) == 1  # aucun lien de plus
        # « Une personne » : le lien se crée au toucher ; refusé hors du geste, la feuille le DIT (jamais muette).
        sheet.get_by_role('tab', name='Une personne').click()
        sheet.get_by_label('Pour qui ? (facultatif)').fill('Léa')
        sheet.get_by_role('button', name='Partager le lien…', exact=True).click()
        pw.expect(page.get_by_text('Lien prêt : touche encore « Partager le lien… »', exact=True)).to_be_visible(timeout=10000)
        assert page.evaluate('window.__shared.length') == 1
        # Le second toucher partage le même lien, prêt, sans en créer un autre.
        sheet.get_by_role('button', name='Partager le lien…', exact=True).click()
        page.wait_for_function('window.__shared.length === 2', timeout=5000)
        assert created[-1] == {'e': EVENT, 'places': 1, 'until': None, 'label': 'Léa'} and len(created) == 2
        assert 'Salut Léa !' in page.evaluate('window.__shared[1].text') or 'Salut Léa !' in sheet.inner_text()
        assert not errors, errors
    finally:
        ctx.close()


def test_a_named_several_link_is_never_created_while_typing(browser, v2_origin):  # noqa: F811
    """Tests réels du 16.12 : un nom tapé pour un lien « Plusieurs » créait un lien à chaque pause de la saisie, jamais
    envoyé mais gardé dans « Mes liens » et compté dans les limites. Seul le lien par défaut se prépare d'avance."""
    ctx, page = new_page(browser)
    page.add_init_script(GESTURE)
    try:
        mock_services(page)
        mock_invites(page)
        created = []
        slow_invite(page, created)
        revoked = []

        def stop(route):
            if route.request.method != 'OPTIONS':
                revoked.append(json.loads(route.request.post_data or '{}'))
            fulfill(route, None)
        page.route(f'{SUPA}/rest/v1/rpc/revoke_invite_link', stop)
        open_fiche(page, v2_origin)
        page.get_by_label('Invités', exact=True).get_by_role('button', name='Inviter', exact=True).click()
        sheet = page.get_by_label(f'Inviter à {TITLE}')
        pw.expect(sheet.get_by_text('✓ Lien prêt', exact=False)).to_be_visible(timeout=10000)
        assert len(created) == 1  # le lien par défaut, sans nom
        sheet.get_by_label('Nom du lien (facultatif)').press_sequentially('Collègues', delay=250)
        page.wait_for_timeout(2500)  # bien plus que l'ancienne pause de 700 ms
        assert len(created) == 1, created  # aucun lien pendant la saisie
        sheet.get_by_role('button', name='Partager le lien…', exact=True).click()
        pw.expect(page.get_by_text('Lien prêt : touche encore « Partager le lien… »', exact=True)).to_be_visible(timeout=10000)
        assert created[-1] == {'e': EVENT, 'places': 0, 'until': None, 'label': 'Collègues'} and len(created) == 2
        # Feuille fermée : le lien par défaut, préparé d'avance et jamais envoyé, est arrêté (il ne traîne pas dans
        # « Mes liens ») ; le lien nommé, lui, reste.
        assert revoked == []
        sheet.get_by_role('button', name='Fermer').first.click()
        page.wait_for_function('true', timeout=100)
        deadline = time.monotonic() + 10
        while not revoked and time.monotonic() < deadline:
            page.wait_for_timeout(200)
        assert revoked == [{'tok': f'{TOKEN[:-2]}01'}], revoked
    finally:
        ctx.close()


def test_the_app_store_app_never_mounts_the_agenda_nor_the_pronos_pages(browser, events_origin):  # noqa: F811
    ctx, page = new_page(browser, user_agent=STORE_UA)
    try:
        calls = mock_services(page)
        open_fiche(page, events_origin)
        for path in ('/events/agenda', '/events/agenda/free', '/events/pronos', f'/events/group/{OTHER}/pronos'):
            page.goto(f'{events_origin}{path}', wait_until='domcontentloaded')
            pw.expect(page.get_by_text(TITLE, exact=True).first).to_be_visible(timeout=15000)
            page.wait_for_timeout(800)
            assert urlparse(page.url).path.rstrip('/') == '/events', (path, page.url)
        hit = [p for _, p, _ in calls if '/rpc/agenda_' in p or '/rpc/prono_' in p or '/agenda_' in p]
        assert not hit, hit
    finally:
        ctx.close()


HIDDEN = [('n-pet', 'pet_daily', 'Zicou a faim'), ('n-prono', 'prono_new', 'Nouveau prono'), ('n-book', 'booking_request', 'Demande de rendez-vous'),
          ('n-souv', 'souvenirs_revealed', 'Les souvenirs sont arrivés'), ('n-bar', 'bar_served', 'Barman')]


def bell(page):
    """Notifications simulées ; la base applique les filtres « not.like » de la requête (comme PostgREST)."""
    rows = [{'id': i, 'kind': k, 'title': t, 'body': 'x', 'event_id': None, 'created_at': '2026-12-16T10:00:00Z', 'read_at': None}
            for i, k, t in HIDDEN] + [{'id': 'n-ok', 'kind': 'reminder', 'title': 'Lieu changé', 'body': 'Salle B',
                                       'event_id': None, 'created_at': '2026-12-16T09:00:00Z', 'read_at': None}]
    asked = []

    def handle(route):
        req = route.request
        if req.method == 'OPTIONS':
            return route.fulfill(status=204, headers=CORS)
        if req.method != 'GET':
            return route.fulfill(status=204, headers=CORS)
        kinds = parse_qs(urlparse(req.url).query).get('kind', [])
        asked.append(kinds)
        out = [r for r in rows if not any(k.startswith('not.like.') and r['kind'].startswith(k[len('not.like.'):].rstrip('%'))
                                          for k in kinds)]
        route.fulfill(status=200, content_type='application/json', headers={**CORS, 'Content-Range': f'0-{len(out)}/{len(out)}'},
                      body=json.dumps(out))
    page.route(f'{SUPA}/rest/v1/notifications**', handle)
    return asked


def test_the_bell_of_the_app_store_app_hides_the_missing_features(browser, events_origin):  # noqa: F811
    for ua, shown in ((STORE_UA, False), (None, True)):
        ctx, page = new_page(browser, **({'user_agent': ua} if ua else {}))
        try:
            mock_services(page)
            asked = bell(page)
            page.goto(f'{events_origin}/events/', wait_until='domcontentloaded')
            login(page)
            page.get_by_test_id('home-bell').click()  # aucune importante non lue : « Tout » d'office
            pw.expect(page.get_by_text('Lieu changé', exact=True)).to_be_visible(timeout=10000)
            for _, kind, title in HIDDEN:
                if shown and kind == 'bar_served':
                    continue  # le site garde le bar (BAR_ENABLED du serveur de test : éteint)
                pw.expect(page.get_by_text(title, exact=True)).to_have_count(1 if shown else 0)
            listed = [k for k in asked if any(x.startswith('neq.') for x in k)]
            hidden = {'not.like.bar_%', 'not.like.pet_%', 'not.like.prono_%', 'not.like.booking_%', 'not.like.souvenir%'}
            assert hidden <= set(listed[-1]) if not shown else not [x for x in listed[-1] if x.startswith('not.like.')]
        finally:
            ctx.close()


def test_event_page_finishings(browser, events_origin):  # noqa: F811
    # Annulé, payant, sans adresse, sans Billets QR : ni « À payer… », ni « Itinéraire », ni « Scanner ».
    ctx, page = new_page(browser)
    try:
        mock_services(page, event_extra={'status': 'cancelled', 'price_chf': 15, 'payment_mode': 'organizer', 'payment_info': 'Twint',
                                         'location_name': 'Chez Boby', 'location_address': None, 'tickets_enabled': False})
        open_fiche(page, events_origin)
        pw.expect(page.get_by_text('Cet événement a été annulé.', exact=True)).to_be_visible()
        pw.expect(page.get_by_text('15 CHF / personne', exact=True)).to_be_visible()
        pw.expect(page.get_by_text('À payer à l’organisateur', exact=False)).to_have_count(0)
        pw.expect(page.get_by_text('Itinéraire ›', exact=True)).to_have_count(0)
    finally:
        ctx.close()
    ctx, page = new_page(browser)
    try:
        mock_services(page, event_extra={'location_address': 'Rue du Test 1, Genève', 'tickets_enabled': False, 'price_chf': None})
        open_fiche(page, events_origin)
        pw.expect(page.get_by_text('Itinéraire ›', exact=True)).to_be_visible()
        pw.expect(page.get_by_role('button', name='📷 Scanner les billets')).to_have_count(0)
        pw.expect(page.get_by_text('📨 Envoyer à un ami', exact=True)).to_be_visible()
    finally:
        ctx.close()
    ctx, page = new_page(browser)
    try:
        mock_services(page, event_extra={'tickets_enabled': True})
        open_fiche(page, events_origin)
        pw.expect(page.get_by_role('button', name='📷 Scanner les billets')).to_be_visible()
    finally:
        ctx.close()


POLL = {'id': 'bbbbbbbb-0000-4000-8000-000000000001', 'event_id': EVENT, 'question': 'On mange quoi ?', 'multiple_choice': False,
        'anonymous': False, 'members_can_add_options': False, 'results_after_vote': True, 'closes_at': None, 'created_by': OTHER, 'sort': 0,
        'poll_options': [{'id': 'bbbbbbbb-0000-4000-8000-000000000011', 'poll_id': 'bbbbbbbb-0000-4000-8000-000000000001', 'label': 'Raclette',
                          'sort': 0, 'created_by': OTHER},
                         {'id': 'bbbbbbbb-0000-4000-8000-000000000012', 'poll_id': 'bbbbbbbb-0000-4000-8000-000000000001', 'label': 'Pizza',
                          'sort': 1, 'created_by': OTHER}]}


def test_a_poll_of_a_blocked_organizer_stays_readable_and_a_vote_is_acknowledged(browser, events_origin):  # noqa: F811
    ctx, page = new_page(browser)
    try:
        mock_services(page, event_extra={'created_by': OTHER, 'polls': [POLL], 'rsvps': [YES], 'author': {'id': OTHER, 'display_name': 'Orga'}})
        page.route(f'{SUPA}/rest/v1/direct_blocks*', lambda r: fulfill(r, [{'blocked_id': OTHER}]))
        page.route(f'{SUPA}/rest/v1/rpc/blocked_with', lambda r: fulfill(r, True))
        page.route(f'{SUPA}/rest/v1/poll_results*', lambda r: fulfill(r, []))  # Guest : la base ne rend pas les résultats
        page.route(f'{SUPA}/rest/v1/poll_votes*', lambda r: fulfill(r, [] if r.request.method == 'GET' else None, 201))
        open_fiche(page, events_origin)
        pw.expect(page.get_by_text('Raclette', exact=True)).to_be_visible(timeout=10000)
        pw.expect(page.get_by_text('Pizza', exact=True)).to_be_visible()
        pw.expect(page.get_by_text('Les résultats s’affichent après ton vote.', exact=True)).to_be_visible()
        page.get_by_role('button', name='Raclette', exact=True).click()
        pw.expect(page.get_by_text('✓ Ton vote est enregistré.', exact=True)).to_be_visible(timeout=10000)
        pw.expect(page.get_by_text('Les résultats s’affichent après ton vote.', exact=True)).to_have_count(0)
    finally:
        ctx.close()

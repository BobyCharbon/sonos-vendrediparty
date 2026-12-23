"""Version 1.0 de l'app App Store « PartyStore », tour 1 de contrôle : le module Événements servi à l'app (data-store="1"),
module construit, vrai navigateur, Supabase simulé (aucune requête ne part). Le site garde tout :
- ni « #jeux » (étiquette active en prod) dans les filtres, sur la carte et sur la fiche de l'app ;
- « Choisir mes abonnements » n'ouvre jamais la page web des notifications dans l'app (aucun pont natif dans la 1.0) ;
  cette page, dans l'app, n'a ni « Sur cet appareil » (texte de navigateur) ni l'interrupteur des contacts ;
- un événement supprimé prévient toujours le serveur (sa couverture part avec lui), couvertures éteintes comprises ;
- la connexion de l'app ne note pas l'origine de l'inscription ; « Supprimer mon compte » ne parle pas de stats de jeux."""
import json

import pytest

from tests.test_events_browser import DIST, EVENT, browser, events_origin, login, mock_services, pw  # noqa: F401 (fixtures)
from tests.test_notification_pause_browser import CORS, PREFS

pytestmark = pytest.mark.skipif(not (DIST / 'index.html').exists(), reason='Construire web/events avant les tests navigateur')
SUPA = 'https://gsuetixzobooggeaubvb.supabase.co'
STORE_UA = ('Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 '
            'PartyApp-iOS/1.0.0 PartyStore')
TITLE = 'Sortie de démonstration (test local)'
JEUX = {'id': '7a000000-0000-4000-8000-000000000001', 'name': 'jeux', 'color': '#7AA7FF', 'archived': False}
KART = {'id': '7a000000-0000-4000-8000-000000000002', 'name': 'karting', 'color': '#D4F24A', 'archived': False}
# La liste lit event_tags(tag_id), la fiche event_tags(tags(*)) : la même ligne sert aux deux.
TAGGED = {'event_tags': [{'tag_id': t['id'], 'tags': t} for t in (JEUX, KART)]}


def fulfill(route, body):
    if route.request.method == 'OPTIONS':
        return route.fulfill(status=204, headers=CORS)
    route.fulfill(status=200, content_type='application/json', headers=CORS, body=json.dumps(body))


def open_module(browser, origin, store, extra=None):  # noqa: F811
    context = browser.new_context(viewport={'width': 390, 'height': 844}, **({'user_agent': STORE_UA} if store else {}))
    page = context.new_page()
    calls = mock_services(page, event_extra={**TAGGED, **(extra or {})})
    page.route(f'{SUPA}/rest/v1/tags*', lambda r: fulfill(r, [JEUX, KART]))
    prefs = {**PREFS, 'referral_joins': True, 'contact_joins': True}
    page.route(f'{SUPA}/rest/v1/notification_prefs*', lambda r: fulfill(
        r, prefs if 'vnd.pgrst.object' in (r.request.headers.get('accept') or '') else [prefs]))
    page.goto(f'{origin}/events/', wait_until='domcontentloaded')
    login(page)
    pw.expect(page.get_by_text('À venir', exact=True).first).to_be_visible(timeout=15000)
    return context, page, calls


def test_the_app_never_shows_a_game_tag_nor_opens_the_web_subscriptions_page(browser, events_origin):  # noqa: F811
    for store in (True, False):
        ctx, page, _ = open_module(browser, events_origin, store)
        try:
            pw.expect(page.get_by_text('#karting', exact=True).first).to_be_visible(timeout=15000)  # la carte
            pw.expect(page.get_by_text('#jeux', exact=True)).to_have_count(0 if store else 1)
            page.get_by_text('Filtres', exact=True).click()
            pw.expect(page.get_by_text('#karting', exact=True)).to_have_count(2)  # carte + filtre
            pw.expect(page.get_by_text('#jeux', exact=True)).to_have_count(0 if store else 2)
            page.get_by_text('Mes abonnements', exact=True).click()
            pw.expect(page.get_by_text('Aucun événement pour tes abonnements pour le moment.')).to_be_visible(timeout=10000)
            choose = page.get_by_role('button', name='Choisir mes abonnements')
            if store:  # aucun pont vers l'écran natif dans la 1.0 : jamais la page web
                pw.expect(choose).to_have_count(0)
            else:
                choose.click()
                pw.expect(page.get_by_text('Sur cet appareil', exact=True)).to_be_visible(timeout=10000)
            # Fiche : l'étiquette de jeu non plus.
            page.goto(f'{events_origin}/events/event/{EVENT}', wait_until='domcontentloaded')
            pw.expect(page.get_by_role('heading', name=TITLE).first).to_be_visible(timeout=15000)
            pw.expect(page.get_by_text('#karting', exact=True)).to_be_visible()
            pw.expect(page.get_by_text('#jeux', exact=True)).to_have_count(0 if store else 1)
        finally:
            ctx.close()


def test_the_app_notification_settings_have_no_browser_device_section_nor_contacts_switch(browser, events_origin):  # noqa: F811
    for store in (True, False):
        ctx, page, calls = open_module(browser, events_origin, store)
        try:
            page.goto(f'{events_origin}/events/settings/notifications', wait_until='domcontentloaded')
            pw.expect(page.get_by_text('Pause et heures de silence', exact=True)).to_be_visible(timeout=15000)
            # Tour 2 : toute la section « Amis » (lien personnel compris) est absente de l'app, comme ses Réglages natifs.
            for text in ('Sur cet appareil', 'Un contact arrive sur Party', 'Vérifier l’activation', 'Amis',
                         'Quelqu’un rejoint Party grâce à moi'):
                pw.expect(page.get_by_text(text, exact=True)).to_have_count(0 if store else 1)
            if store:
                assert not [p for _, p, _ in calls if p.endswith('/rpc/web_push_device_status')]
        finally:
            ctx.close()


def test_deleting_an_event_always_tells_the_server_to_free_its_cover(browser, events_origin):  # noqa: F811
    for store in (True, False):
        ctx, page, _ = open_module(browser, events_origin, store, {'status': 'cancelled'})
        freed = []

        def cover(route):
            freed.append(json.loads(route.request.post_data)['event_id'])
            route.fulfill(status=200, content_type='application/json', body='{"removed": 1}')
        page.route('**/api/account/event-cover/deleted', cover)
        try:
            page.goto(f'{events_origin}/events/event/{EVENT}', wait_until='domcontentloaded')
            page.get_by_role('button', name='Supprimer l’événement', exact=True).click(timeout=15000)
            page.get_by_role('button', name='Oui, supprimer', exact=True).click()
            page.wait_for_timeout(1500)
            assert freed == [EVENT], (store, freed)  # couvertures éteintes ici (app, ou prod) : le ménage se fait quand même
        finally:
            ctx.close()


def test_the_app_sign_in_never_notes_the_signup_source_and_its_account_page_has_no_game_stats(browser, events_origin):  # noqa: F811
    for store in (True, False):
        ctx, page, calls = open_module(browser, events_origin, store)
        try:
            page.wait_for_timeout(1000)
            noted = [p for _, p, _ in calls if p.endswith('/rpc/note_signup')]
            assert len(noted) == (0 if store else 1), (store, noted)
            page.goto(f'{events_origin}/events/settings/account', wait_until='domcontentloaded')
            line = page.get_by_text('Cette action est définitive.', exact=False)
            pw.expect(line).to_be_visible(timeout=15000)
            text = line.inner_text()
            assert ('stats de jeux' in text) is not store, text
            assert 'tes préférences et tes accords pour l’IA' in text if store else 'tes préférences, tes stats de jeux et tes accords' in text
        finally:
            ctx.close()

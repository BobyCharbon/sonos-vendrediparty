"""Contrôle de clôture de la 1.0 (23.12), vrai navigateur, Supabase simulé : la page du bar ouverte par une adresse dans
l'app App Store ramène à la fiche de l'événement (jamais d'impasse « Cette page n'est pas disponible ») ; le site garde
son adresse du bar."""
import pytest

from tests.test_events_browser import DIST, EVENT, browser, events_origin, login, mock_services, pw  # noqa: F401 (fixtures)

pytestmark = pytest.mark.skipif(not (DIST / 'index.html').exists(), reason='Construire web/events avant les tests navigateur')
STORE_UA = ('Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 '
            'PartyApp-iOS/1.0.0 PartyStore')


@pytest.mark.parametrize('user_agent, redirected', [(STORE_UA, True), (None, False)])
def test_the_bar_address_leads_back_to_the_event_in_the_app(browser, events_origin, user_agent, redirected):  # noqa: F811
    context = browser.new_context(viewport={'width': 390, 'height': 844}, user_agent=user_agent)
    page = context.new_page()
    try:
        mock_services(page)
        # Connecté d'abord (le module envoie une adresse protégée vers la connexion), puis l'adresse du bar.
        page.goto(f'{events_origin}/events/sign-in', wait_until='domcontentloaded')
        login(page)
        page.wait_for_url(lambda url: '/sign-in' not in url, timeout=15000)
        page.goto(f'{events_origin}/events/event/{EVENT}/bar', wait_until='domcontentloaded')
        if redirected:
            page.wait_for_url(f'**/event/{EVENT}', timeout=15000)
            assert page.get_by_text('Cette page n’est pas disponible dans l’app.', exact=True).count() == 0
        else:
            page.wait_for_timeout(1500)
            assert page.url.rstrip('/').endswith(f'/event/{EVENT}/bar')
    finally:
        context.close()

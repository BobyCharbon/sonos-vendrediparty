"""App iPhone sur iPad (mode compatible, iPadOS 26 et plus) : la pastille des boutons de fenêtre (● ● ●) couvre le coin
haut gauche ; toucher le début de « ‹ Événements » ouvrait ces boutons (recette de la BETA 240, 23.12). La page Party
donne au module une marge du haut plus grande, sur iPad seulement (User-Agent « iPad » + « PartyApp-iOS/ », relevé sur
le simulateur : « Mozilla/5.0 (iPad; CPU OS 18_7 like Mac OS X) … PartyApp-iOS/1.0.0 PartyStore »). Vrai navigateur."""
import pytest

from tests.test_event_tickets_browser import origin  # noqa: F401 (fixture)
from tests.test_events_browser import browser, pw  # noqa: F401 (fixtures)

IPAD_APP = ('Mozilla/5.0 (iPad; CPU OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) '
            'PartyApp-iOS/1.0.0 PartyStore')
IPHONE_APP = ('Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) '
              'Mobile/15E148 PartyApp-iOS/1.0.0 PartyStore')
IPAD_SAFARI = ('Mozilla/5.0 (iPad; CPU OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.7 '
               'Mobile/15E148 Safari/604.1')


@pytest.mark.parametrize('user_agent, top', [(IPAD_APP, 72), (IPHONE_APP, 0), (IPAD_SAFARI, 0), (None, 0)])
def test_the_module_moves_below_the_ipad_window_buttons_only_in_the_app_on_ipad(browser, origin, user_agent, top):
    context = browser.new_context(viewport={'width': 410, 'height': 1180}, user_agent=user_agent)
    page = context.new_page()
    try:
        page.goto(origin, wait_until='domcontentloaded')
        page.wait_for_function('window.PartyEvents && typeof window.PartyEvents.frameInsets === "function"')
        assert page.evaluate('window.PartyEvents.frameInsets().top') == top
    finally:
        context.close()

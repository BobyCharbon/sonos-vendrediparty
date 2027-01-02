"""Version 1.0 de l'app App Store « PartyStore », tour 2 de contrôle (23.12), module construit, vrai navigateur, Supabase
simulé (aucune requête ne part) :
- l'en-tête de la liste montre « + Proposer » en toutes lettres (mot des notes de revue, TRY IT 2) jusqu'à 320 pt, l'iPad
  en mode compatible étant un écran étroit : rien ne déborde, rien n'est coupé ni recouvert, avec ou sans « ✨ Avec l'IA »
  et la pastille de la cloche ; le site garde « + » sous 385 px ; TRY IT 2 se fait à 375 pt ;
- sans JavaScript, les adresses de la fiche (CGU, confidentialité, ?app=ios) donnent un titre et le contact d'assistance,
  lisibles sur le fond sombre du module.
Captures : PARTY_SHOTS=<dossier> (sinon le dossier temporaire)."""
import json
import os
import tempfile
from pathlib import Path

import pytest

from tests.test_events_browser import DIST, USER, browser, events_origin, login, mock_services, pw  # noqa: F401 (fixtures)
from tests.test_events_home_browser import CORS

SHOTS = Path(os.environ.get('PARTY_SHOTS') or tempfile.gettempdir())
pytestmark = pytest.mark.skipif(not (DIST / 'index.html').exists(), reason='Construire web/events avant les tests navigateur')
STORE_UA = ('Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 '
            'PartyApp-iOS/1.0 PartyStore')

# Boîtes de l'en-tête : texte réel du titre et des boutons (lignes = hauts distincts), boutons, rangées.
HEADER = """() => {
  const box = (b) => ({l: b.left, r: b.right, t: b.top, b: b.bottom});
  const text = (el) => {
    const rects = [], walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
      const range = document.createRange(); range.selectNodeContents(n);
      rects.push(...[...range.getClientRects()].filter((r) => r.width > 0));
    }
    return {lines: new Set(rects.map((r) => Math.round(r.top))).size, l: Math.min(...rects.map((r) => r.left)),
            r: Math.max(...rects.map((r) => r.right)), t: Math.min(...rects.map((r) => r.top)), b: Math.max(...rects.map((r) => r.bottom))};
  };
  const title = document.querySelector('[role=heading][aria-level="1"]');
  const get = (id) => document.querySelector(`[data-testid=${id}]`);
  const propose = get('home-propose');
  const rows = [title.parentElement, propose.parentElement];
  return {vw: window.innerWidth, page: document.documentElement.scrollWidth, label: propose.innerText,
          title: text(title), titleBox: box(title.getBoundingClientRect()), proposeText: text(propose),
          boxes: {propose: box(propose.getBoundingClientRect()), search: box(get('home-search').getBoundingClientRect()),
                  bell: box(get('home-bell').getBoundingClientRect()),
                  ...(get('home-ai') ? {ai: box(get('home-ai').getBoundingClientRect())} : {})},
          rows: rows.map((r) => [r.scrollWidth, r.clientWidth]), stacked: rows[0] !== rows[1]};
}"""


def open_home(browser, origin, width, store, ai=False):  # noqa: F811
    context = browser.new_context(viewport={'width': width, 'height': 800},
                                  **({'user_agent': STORE_UA, 'extra_http_headers': {'X-Party-Native': 'ios'}} if store else {}))
    page = context.new_page()
    mock_services(page)
    if ai:  # l'app donne « Créer avec l'IA » (pont natif) à un membre qui a le droit : « ✨ Avec l'IA » sous l'en-tête
        page.add_init_script("window.PartyNative = { ai: { createEvent() {} } };")
        page.route('https://gsuetixzobooggeaubvb.supabase.co/rest/v1/rpc/my_permissions', lambda r: r.fulfill(
            status=204 if r.request.method == 'OPTIONS' else 200, headers=CORS, content_type='application/json',
            body='["events.view", "events.rsvp", "events.create", "polls.create", "chat.write", "ai.use"]'))

    def bell(route):  # 12 nouveautés importantes : pastille sur la cloche, comme chez un vrai compte
        if route.request.method == 'OPTIONS':
            return route.fulfill(status=204, headers=CORS)
        route.fulfill(status=200, content_type='application/json', body='[]', headers={**CORS, 'Content-Range': '*/12'})
    page.route('https://gsuetixzobooggeaubvb.supabase.co/rest/v1/notifications**', bell)
    page.goto(f'{origin}/events/', wait_until='domcontentloaded')
    login(page)
    pw.expect(page.get_by_text('À venir', exact=True).first).to_be_visible(timeout=15000)
    pw.expect(page.get_by_test_id('home-bell-badge')).to_have_text('12', timeout=10000)
    # Droits lus après la liste. Site avec « 📅 Agenda » (allumé dans les tests) sous 360 px : le bouton flottant.
    pw.expect(page.get_by_role('button', name='Proposer un événement').first).to_be_visible(timeout=10000)
    if ai:
        pw.expect(page.get_by_test_id('home-ai')).to_be_visible()
    return context, page


def overlap(a, b):
    return min(a['r'], b['r']) - max(a['l'], b['l']) > 0 and min(a['b'], b['b']) - max(a['t'], b['t']) > 0


def test_the_app_header_shows_plus_proposer_in_full_down_to_320_points(browser, events_origin):  # noqa: F811
    for ai in (False, True):
        for width in (320, 375, 393):
            ctx, page = open_home(browser, events_origin, width, store=True, ai=ai)
            try:
                h = page.evaluate(HEADER)
                where = (width, ai)
                assert h['label'] == '+ Proposer' and h['proposeText']['lines'] == 1, (where, h)
                assert h['title']['lines'] == 1 and h['title']['r'] <= h['titleBox']['r'] + 0.5, (where, h)  # jamais « Événem… »
                parts = {'title': h['title'], **h['boxes']}
                for name, b in parts.items():
                    assert 0 <= b['l'] and b['r'] <= h['vw'], (where, name, b)
                names = list(parts)
                for i, a in enumerate(names):
                    for b in names[i + 1:]:
                        assert not overlap(parts[a], parts[b]), (where, a, b, parts[a], parts[b])
                assert h['page'] <= h['vw'] and all(sw <= cw for sw, cw in h['rows']), (where, h)
                assert h['stacked'] is (width < 375), (where, h)  # deuxième ligne seulement sous 375 pt
                page.screenshot(path=SHOTS / f'entete-app-{width}{"-ia" if ai else ""}.png',
                                clip={'x': 0, 'y': 0, 'width': width, 'height': 220})
            finally:
                ctx.close()


def test_try_it_two_works_at_375_points_in_the_app(browser, events_origin):  # noqa: F811
    """TRY IT 2 des notes, à 375 pt dans l'app, compte membre : « Présent » sur la carte, puis « + Proposer » › « Sur
    invitation » › groupe « Démo Apple » › « Publier » (sans groupe : « Envoyer pour validation », validation du site)."""
    ctx, page = open_home(browser, events_origin, 375, store=True, ai=True)
    other = '11111111-2222-4333-8444-555555555555'
    group = {'id': 'de000000-0000-4000-8000-0000000000a1', 'name': 'Démo Apple', 'created_by': other, 'system_key': None,
             'events_need_approval': False, 'member_group_members': [{'user_id': USER}, {'user_id': other}]}
    page.route('https://gsuetixzobooggeaubvb.supabase.co/rest/v1/member_groups*', lambda r: r.fulfill(
        status=204 if r.request.method == 'OPTIONS' else 200, headers=CORS, content_type='application/json',
        body=json.dumps([group])))
    try:
        pw.expect(page.get_by_role('button', name='Présent à Sortie de démonstration (test local)')).to_be_visible()
        page.get_by_test_id('home-propose').click()
        page.get_by_role('button', name='Sur invitation', exact=True).click()
        pw.expect(page.get_by_role('button', name='Envoyer pour validation', exact=True)).to_be_visible(timeout=10000)
        page.get_by_role('button', name='Démo Apple · 2', exact=True).click()
        pw.expect(page.get_by_role('button', name='Publier', exact=True)).to_be_visible()
    finally:
        ctx.close()


def test_the_site_keeps_its_narrow_header(browser, events_origin):  # noqa: F811
    for width in (320, 375):
        ctx, page = open_home(browser, events_origin, width, store=False)
        try:  # « + » dans l'en-tête, ou le bouton flottant « + Proposer » (avec « 📅 Agenda ») : comme avant
            assert page.get_by_test_id('home-propose').all_inner_texts() in ([], ['+']), width
        finally:
            ctx.close()


@pytest.mark.parametrize('path, title', [('privacy?app=ios', 'Politique de confidentialité'),
                                         ('terms?app=ios', "Conditions d'utilisation")])
def test_terms_and_privacy_without_javascript_give_a_readable_title_and_the_support_contact(browser, events_origin, path, title):  # noqa: F811
    context = browser.new_context(viewport={'width': 320, 'height': 640}, java_script_enabled=False)
    page = context.new_page()
    try:
        page.goto(f'{events_origin}/events/{path}', wait_until='load')
        heading = page.get_by_role('heading', name=f'Vendredi Party · {title}', exact=True)
        pw.expect(heading).to_be_visible()
        mail = page.get_by_role('link', name='support@vendrediparty.ch', exact=True)
        pw.expect(mail).to_have_attribute('href', 'mailto:support@vendrediparty.ch')
        pw.expect(page.get_by_role('link', name='/support', exact=False)).to_be_visible()
        # En clair sur le fond sombre du module (#0B0817) : jamais le noir par défaut.
        pw.expect(heading).to_have_css('color', 'rgb(244, 241, 255)')
        page.screenshot(path=SHOTS / f'sans-js-{path.split("?")[0]}.png')
    finally:
        context.close()

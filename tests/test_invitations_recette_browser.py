"""Invitations : corrections d'écran de la recette réelle du 10.11.2026 (agents « groupes » et « app iPhone »), dans un
vrai navigateur, Supabase simulé :
- un membre quitte lui-même un groupe (jamais celui qu'il a créé, jamais Vendredi Party) ;
- créer un groupe sans les CGU : la feuille CGU d'abord (avant : un texte d'erreur et rien d'autre) ;
- dans Party installée (app iPhone), l'invitation ne propose jamais d'installer Party."""
import json
from urllib.parse import parse_qs, urlparse

from tests.test_c2_acces_browser import mock_terms
from tests.test_events_browser import EVENT, USER, browser, events_origin, mock_services, pw  # noqa: F401 (fixtures)
from tests.test_groups_browser import DISCO, FOOT, MALIK, TOM, group_row, group_services, phone, signed_in  # noqa: F401 (fixture phone)
from tests.test_invitations_v2_browser import CARD, TOKEN, mock_invites, v2_origin  # noqa: F401 (fixture)
from tests.test_events_browser import login


def test_a_member_leaves_a_group_he_did_not_create(phone, events_origin):  # noqa: F811
    """Nouveau graphisme (17.11) : « Quitter le groupe » est dans les réglages de la page du groupe."""
    page, errors = phone
    state = group_services(page, row_for=lambda gid: group_row(gid, created_by=TOM if gid == DISCO else USER), rank=1)
    # Mon groupe (Les potes du foot, créé par moi) : jamais « Quitter ».
    signed_in(page, events_origin, f'/group/{FOOT}/settings')
    pw.expect(page.get_by_role('button', name='Supprimer le groupe')).to_be_visible(timeout=15000)
    pw.expect(page.get_by_role('button', name='Quitter le groupe', exact=True)).to_have_count(0)
    # Celui de Tom, dont je fais partie : « Quitter ».
    page.goto(f'{events_origin}/events/group/{DISCO}/settings', wait_until='domcontentloaded')
    page.get_by_role('button', name='Quitter le groupe', exact=True).click(timeout=15000)
    page.get_by_role('button', name='Confirmer : quitter le groupe', exact=True).click()
    page.wait_for_url('**/events/groups')
    assert state['deleted'][0]['group_id'] == [f'eq.{DISCO}'] and state['deleted'][0]['user_id'] == [f'eq.{USER}'], state['deleted']
    assert not errors, errors


def test_creating_a_group_without_the_terms_shows_the_terms_sheet_first(phone, events_origin):  # noqa: F811
    page, errors = phone
    calls = []
    state = group_services(page)
    mock_terms(page, calls, accepted=False)  # posée après : c'est elle qui répond
    signed_in(page, events_origin, '/group/new')
    page.get_by_label('Nom du groupe').fill('Les footeux', timeout=15000)
    page.get_by_role('button', name='Continuer').click()
    pw.expect(page.get_by_role('button', name='J’accepte')).to_be_visible(timeout=10000)
    assert not state['inserted'], 'rien n’est créé avant les CGU'
    page.get_by_role('button', name='J’accepte').click()
    pw.expect(page.get_by_test_id('group-invite-panel')).to_be_visible(timeout=10000)
    assert [i['name'] for i in state['inserted']] == ['Les footeux'] and any(c[0] == 'accept_terms' for c in calls)
    assert not errors, errors


def test_inside_the_installed_app_the_invitation_never_offers_to_install_party(browser, v2_origin):  # noqa: F811
    context = browser.new_context(viewport={'width': 402, 'height': 874})
    context.add_init_script('window.PartyNative = { tabs: { update() {} } };')  # pont de l'app iPhone (WKWebView)
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    try:
        mock_services(page)
        mock_invites(page, card={**CARD, 'inviter': 'Ludo'})
        page.goto(f'{v2_origin}/events/invite/{TOKEN}', wait_until='domcontentloaded')
        pw.expect(page.get_by_text('Halloween chez Ludo', exact=True)).to_be_visible(timeout=15000)
        pw.expect(page.get_by_text('Pas besoin d’installer l’app.', exact=True)).to_have_count(0)
        page.get_by_role('button', name='Je viens !').click()
        login(page)
        pw.expect(page.get_by_text('C’est noté, Camille !', exact=True)).to_be_visible(timeout=15000)
        pw.expect(page.get_by_role('button', name='Installer Party')).to_have_count(0)
        pw.expect(page.get_by_text('Reçois les nouvelles de la soirée', exact=True)).to_have_count(0)
        assert not errors, errors
    finally:
        context.close()


def test_a_new_invite_only_event_from_the_form_opens_the_invite_sheet_right_away(browser, v2_origin):  # noqa: F811
    """Invitations v2 (prod) : « Sur invitation » sans groupe se publie, puis la feuille « Inviter » s'ouvre, lien prêt
    (avant : refus « Choisis qui inviter… » alors que le choix des personnes est caché)."""
    from tests.test_event_organizer_browser import field, fill_date, launch, open_form
    context, page, frame, base, errors = launch(browser, v2_origin)
    mock_invites(page)  # liste des invités et liens de la feuille « Inviter »
    try:
        open_form(frame, 'Simple')
        field(frame, 'Titre').fill('Anniversaire surprise')
        fill_date(frame, 'Début', '2030-12-12', '20:00')
        frame.get_by_role('button', name='Sur invitation', exact=True).click()
        frame.get_by_role('button', name='Publier', exact=True).click()
        pw.expect(frame.get_by_text('choisis qui inviter : le groupe Vendredi Party, un groupe ou des personnes', exact=False)).to_have_count(0)
        pw.expect(frame.get_by_text('C’est en ligne : envoie le lien à tes invités').first).to_be_visible(timeout=10000)
        (_, row), = base.wrote('POST', 'events')
        assert (row['visibility'], row['public_link']) == ('invited', False)
        assert not errors, errors
    finally:
        context.close()


def test_a_link_already_answered_says_the_answer_with_clean_punctuation(browser, v2_origin):  # noqa: F811
    """Recette du 10.11 : « Ta réponse : Je viens !. » puis « Je viens . » ; attendu « Ta réponse : Je viens. »."""
    context = browser.new_context(viewport={'width': 390, 'height': 844})
    page = context.new_page()
    try:
        mock_services(page)
        mock_invites(page, card={**CARD, 'mine': 'yes'})
        page.goto(f'{v2_origin}/events/invite/{TOKEN}', wait_until='domcontentloaded')
        pw.expect(page.get_by_text('Ta réponse : Je viens. Tu peux la changer.', exact=True)).to_be_visible(timeout=15000)
    finally:
        context.close()


def _card(browser, v2_origin, card):  # noqa: F811
    context = browser.new_context(viewport={'width': 390, 'height': 844})
    page = context.new_page()
    mock_services(page)
    mock_invites(page, card={**CARD, **card})
    page.goto(f'{v2_origin}/events/invite/{TOKEN}', wait_until='domcontentloaded')
    return context, page


def test_a_removed_guest_is_told_at_once_and_cannot_answer(browser, v2_origin):  # noqa: F811
    context, page = _card(browser, v2_origin, {'state': 'removed', 'event_id': None, 'mine': None})
    try:
        pw.expect(page.get_by_text('L’organisateur t’a retiré de la liste des invités : ce lien ne te permet plus de répondre.', exact=True)).to_be_visible(timeout=15000)
        pw.expect(page.get_by_role('button', name='Je viens !')).to_have_count(0)
    finally:
        context.close()


def test_someone_already_invited_on_a_used_link_is_led_to_the_event(browser, v2_origin):  # noqa: F811
    context, page = _card(browser, v2_origin, {'state': 'full', 'already': True, 'event_id': EVENT, 'mine': 'yes',
                                              'places_left': None, 'multi': False})
    try:
        pw.expect(page.get_by_text('Tu es déjà invité à cet événement (ta réponse : Je viens).', exact=True)).to_be_visible(timeout=15000)
        pw.expect(page.get_by_role('button', name='Voir l’événement', exact=True)).to_be_visible()
        pw.expect(page.get_by_text('Ce lien a déjà servi', exact=False)).to_have_count(0)
    finally:
        context.close()


def test_an_expired_link_for_several_people_no_longer_counts_places(browser, v2_origin):  # noqa: F811
    context, page = _card(browser, v2_origin, {'state': 'expired', 'places_left': None, 'multi': True})
    try:
        pw.expect(page.get_by_text('Lien pour plusieurs', exact=True)).to_be_visible(timeout=15000)
        pw.expect(page.get_by_text('reste', exact=False)).to_have_count(0)
    finally:
        context.close()


def test_touching_someone_in_my_group_sends_an_invitation_instead_of_adding_him(phone, events_origin):  # noqa: F811
    """« Inviter » (page du groupe) : une invitation (invite_to_group) qu'il accepte, jamais un ajout d'office."""
    page, errors = phone
    inserts = []
    state = group_services(page)
    page.route('https://gsuetixzobooggeaubvb.supabase.co/rest/v1/member_group_members*',
               lambda route: (inserts.append(1) if route.request.method == 'POST' else None, route.fallback()))
    signed_in(page, events_origin, f'/group/{FOOT}/invite')
    page.get_by_label('Chercher une personne').fill('mal', timeout=15000)  # 22.11 : recherche, jamais de liste
    page.get_by_role('checkbox', name='Ajouter Malik').click(timeout=15000)
    page.get_by_role('button', name='Inviter Malik').click()
    pw.expect(page.get_by_text('Invitation envoyée à Malik', exact=False)).to_be_visible(timeout=10000)
    assert [i['member'] for i in state['invites']] == [MALIK] and not inserts, (state['invites'], inserts)
    assert not errors, errors

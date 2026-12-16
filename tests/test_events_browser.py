"""Parcours du module local. Supabase/Twilio sont simulés : aucun SMS réel."""
import base64
import json
import os
import re
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

pw = pytest.importorskip('playwright.sync_api')
ROOT = Path(__file__).resolve().parents[1]
# Module construit ailleurs (agents en parallèle, build à part) : EVENTS_TEST_DIST=<dossier> ; sinon web/events/dist.
DIST = Path(os.environ.get('EVENTS_TEST_DIST') or ROOT / 'web/events/dist')
pytestmark = pytest.mark.skipif(not (DIST / 'index.html').exists(), reason='Construire web/events avant les tests navigateur')
USER = 'dd6a80f1-cc84-4fc2-8764-770b45786c04'
EVENT = '32f18a3b-827f-4123-8cf4-33de06c9a51c'


@pytest.fixture(scope='module')
def events_origin(tmp_path_factory):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env = {**os.environ, 'DATA_DIR': str(tmp_path_factory.mktemp('party-events-data')),
           'EVENTS_WEB_DIR': str(DIST), 'ADMIN_PIN': '8462',
           'SPOTIFY_CLIENT_ID': '', 'SPOTIFY_CLIENT_SECRET': '', 'PYTHONDONTWRITEBYTECODE': '1'}
    process = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', str(port), '--lifespan', 'off'], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    origin = f'http://127.0.0.1:{port}'
    try:
        deadline = time.monotonic()+60  # machine chargée : démarrage parfois lent
        while time.monotonic() < deadline:
            try:
                if httpx.get(origin, timeout=1).status_code == 200: break
            except httpx.HTTPError: pass
            time.sleep(.05)
        else: raise AssertionError('Le serveur Party de test ne démarre pas')
        yield origin
    finally:
        process.terminate()
        try: process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


@pytest.fixture(scope='module')
def browser(request):
    # Les jeux peuvent déjà avoir ouvert la boucle Playwright via pytest-playwright.
    # Réutiliser cette instance permet aussi de lancer la suite complète.
    owned = False
    try:
        p = request.getfixturevalue('playwright')
    except pytest.FixtureLookupError:
        p = pw.sync_playwright().start()
        owned = True
    b = p.chromium.launch(headless=True)
    try:
        yield b
    finally:
        b.close()
        if owned:
            p.stop()


def mock_services(page, pending=False, events=1, people=(), roles=None, unread=(), rsvps=(), event_extra=None, profile_extra=None):
    # Tests du module ouvert seul : pas de renvoi vers la page Party (lib/partyShell.ts, leaveIfAlone).
    page.add_init_script("try { if (window.top === window) localStorage.setItem('party_module_alone', '1'); } catch (e) {}")
    calls = []
    profile = {'id': USER, 'display_name': 'Compte de démonstration', 'phone': '41791234567', 'role': 'guest' if pending else 'admin', 'status': 'active', 'avatar_url': f'{USER}/photo.jpg', 'first_name': 'Camille', 'last_name': 'Demo', 'created_at': '2026-10-19T08:00:00Z'}
    profile.update(profile_extra or {})  # profil incomplet, autre rôle… pour un test
    category = {'id': 'ed69d11e-34dd-43fe-b211-10d0dd158ba9', 'name': 'Soirée', 'color': '#FFB347', 'sort': 0, 'archived': False, 'icon': None}
    event = {'id': EVENT, 'title': 'Sortie de démonstration (test local)', 'description': 'Données fictives réservées aux tests.', 'created_by': USER,
             'status': 'published', 'date_mode': 'fixed', 'starts_at': '2030-11-14T18:00:00Z', 'ends_at': None,
             'created_at': '2026-10-19T08:00:00Z', 'updated_at': '2026-10-19T08:00:00Z', 'location_name': 'Lieu de démonstration',
             'category_id': category['id'], 'category': category, 'event_tags': [], 'date_options': [], 'rsvps': [],
             'event_organizers': [], 'polls': [], 'bring_items': [], 'author': {'display_name': profile['display_name']},
             'show_participants': True, 'allow_maybe': True, 'allow_plus_ones': False, 'max_plus_ones': 0, 'max_participants': None,
             'rsvp_deadline': None, 'forum_enabled': True, 'all_day': False, 'price_chf': None, 'visibility': 'all'}
    event['rsvps'] = rsvps if isinstance(rsvps, list) else [dict(r) for r in rsvps]  # liste : le test peut l'allonger
    event.update(event_extra or {})  # champs de plus pour un test (groupe des invités, autre organisateur…)
    # Droits du compte (catalogue réel : migration 20261020160100) ; un invité ne voit pas les sorties.
    perms = ['games.create', 'music.add'] if pending else ['events.view', 'events.rsvp', 'events.plus_ones', 'events.create', 'events.publish_direct',
             'events.edit_own_published', 'events.manage_all', 'events.approve', 'events.see_participants', 'events.recurring', 'polls.create', 'chat.write', 'chat.moderate',
             'taxonomy.manage', 'announcements.publish', 'group.settings', 'members.approve', 'members.view_identity', 'members.roles', 'members.ban',
             'roles.manage', 'games.create', 'music.add']
    join = {}
    def token():
        encode=lambda v:base64.urlsafe_b64encode(json.dumps(v).encode()).decode().rstrip('=')
        return '.'.join([encode({'alg':'HS256','typ':'JWT'}),encode({'sub':USER,'aud':'authenticated','role':'authenticated','exp':int(time.time())+3600}), 'test-signature'])
    def handle(route):
        request=route.request
        path=urlparse(request.url).path
        calls.append((request.method,path,request.post_data))
        headers={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'authorization, apikey, content-type, x-client-info, prefer, accept-profile, content-profile','Access-Control-Allow-Methods':'GET, POST, PATCH, DELETE, OPTIONS'}
        if request.method=='OPTIONS': return route.fulfill(status=204,headers=headers)
        result=[]
        if path.endswith('/auth/v1/otp'): result={}
        elif path.endswith('/auth/v1/verify') or path.endswith('/auth/v1/token'):
            result={'access_token':token(),'refresh_token':'local-test-refresh-token','expires_in':3600,'token_type':'bearer','user':{'id':USER,'aud':'authenticated','phone':profile['phone'],'app_metadata':{'provider':'phone'},'user_metadata':{},'created_at':profile['created_at']}}
        elif path.endswith('/auth/v1/user'): result={'id':USER,'phone':profile['phone'],'app_metadata':{},'user_metadata':{}}
        elif path.endswith('/auth/v1/logout'): result={}
        elif path.endswith('/rpc/get_member_directory'): result=profile
        elif path.endswith('/rpc/my_permissions'): result=perms
        elif path.endswith('/rpc/my_rank'): result=0 if pending else 99
        elif path.endswith('/rpc/request_join'): join.update(message=json.loads(request.post_data)['note'] or None, status='pending', created_at='2026-10-20T08:00:00Z'); result=None
        elif path.endswith('/permissions'): result=[{'key':'events.view','grp':'Événements','label':'Voir les événements','hint':None,'sort':10},{'key':'events.publish_direct','grp':'Événements','label':'Publier sans validation','hint':None,'sort':14}]
        elif path.endswith('/role_permissions'): result=[{'role':'member','perm':'events.view'}]
        elif path.endswith('/rpc/set_role_permission'): result=None
        elif roles is not None and path.endswith('/rest/v1/roles'): result=roles
        elif roles is not None and path.endswith('/rpc/roles_overview'): result=[{**r,'members':2 if r['key'].startswith('r_') else 0} for r in roles]
        elif path.endswith('/rpc/create_role'): result='r_nouveau'
        elif path.endswith('/join_requests'):
            if 'vnd.pgrst.object' in (request.headers.get('accept') or ''):
                if not join: return route.fulfill(status=406,content_type='application/json',body=json.dumps({'code':'PGRST116','message':'0 rows'}),headers=headers)
                result=join
            else: result=[join] if join else []
        elif path.endswith('/categories'): result=[category]
        elif path.endswith('/events'):
            result=event if 'id' in parse_qs(urlparse(request.url).query) else [event]+[
                {**event,'id':f'{EVENT[:-2]}{i:02d}','title':f'Sortie de démonstration {i}'} for i in range(1,events)]
        elif path.endswith('/rsvps') and request.method=='POST':
            row=json.loads(request.post_data); event['rsvps']=[{**row,'waitlisted':False}];result=None
        elif path.endswith('/rpc/set_rsvp_for'):
            args=json.loads(request.post_data)
            event['rsvps']=[r for r in event['rsvps'] if r['user_id']!=args['member']]+([] if args['answer'] is None else [
                {'event_id':EVENT,'user_id':args['member'],'status':args['answer'],'plus_ones':0,'note':None,'waitlisted':False,'set_by':USER}])
            result=None
        elif path.endswith('/group_settings'): result={'organizers_can_edit_published':True,'name':'Groupe de démonstration','timezone':'Europe/Zurich','require_approval':True,'coadmins_skip_approval':True,'members_can_create_tags':False}
        elif path.endswith('/profiles'): result=[{'id':USER,'display_name':profile['display_name']},*people]
        elif path.endswith('/notifications') and request.method=='GET': result=[{'event_id':e} for e in unread]
        route.fulfill(status=200,content_type='application/json',body=json.dumps(result),headers=headers)
    page.route('https://gsuetixzobooggeaubvb.supabase.co/**', handle)
    page.route_web_socket('wss://gsuetixzobooggeaubvb.supabase.co/**', lambda ws:ws.on_message(lambda _message: None))
    page.route('https://fonts.googleapis.com/**', lambda route:route.fulfill(status=200,body=''))
    return calls


def login(frame, country='CH'):
    if country=='FR': frame.get_by_role('radio',name='France +33').click()
    frame.get_by_label('Ton numéro de téléphone',exact=True).fill('06 12 34 56 78' if country=='FR' else '079 123 45 67')
    frame.get_by_role('button',name='Recevoir un code par SMS').click()
    frame.get_by_placeholder('123456',exact=True).fill('123456')
    frame.get_by_role('button',name='Se connecter',exact=True).click()


def test_events_require_sms_and_games_remain_available(browser, events_origin):
    context=browser.new_context(viewport={'width':390,'height':844})
    page=context.new_page();calls=mock_services(page)
    try:
        page.goto(events_origin, wait_until='domcontentloaded')
        page.get_by_role('button',name='Événements',exact=True).click()
        pw.expect(page.get_by_role('button',name='Événements',exact=True)).to_have_attribute('aria-current','page')
        frame=page.frame_locator('#eventsFrame')
        pw.expect(frame.get_by_role('button',name='Recevoir un code par SMS')).to_be_visible(timeout=15000)
        assert not any('/rest/v1/' in path for _,path,_ in calls)
        page.get_by_role('button',name='Jeux',exact=True).click()
        pw.expect(page.locator('[data-view="games"]')).to_be_visible()
        page.get_by_role('button',name='Événements',exact=True).click()
        pw.expect(frame.get_by_role('button',name='Recevoir un code par SMS')).to_be_visible()
        assert page.locator('#eventsFrame').get_attribute('src')=='/events/'
    finally: context.close()


@pytest.mark.parametrize('country,width',[('CH',390),('FR',1280),('CH',320),('CH',1051)])
def test_sms_login_events_details_and_rsvp(browser,events_origin,country,width):
    context=browser.new_context(viewport={'width':width,'height':1154 if width==1051 else 900 if width>400 else 568 if width==320 else 844})
    page=context.new_page();calls=mock_services(page)
    errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    try:
        page.goto(events_origin,wait_until='domcontentloaded')
        page.get_by_role('button',name='Événements',exact=True).click()
        frame=page.frame_locator('#eventsFrame')
        login(frame,country)
        pw.expect(frame.get_by_text('Sortie de démonstration (test local)',exact=True)).to_be_visible(timeout=15000)
        expected='+33612345678' if country=='FR' else '+41791234567'
        otp=next(json.loads(body) for method,path,body in calls if method=='POST' and path.endswith('/auth/v1/otp'))
        assert otp['phone']==expected
        event_frame=page.frame(url=events_origin+'/events/')
        assert event_frame.evaluate('document.documentElement.scrollWidth <= innerWidth')
        # Accueil compact (maquette A, 08.11) : pastilles sur une ligne, « En attente » rangé dans « Brouillons ».
        labels=('upcoming','polls','drafts','past','filters')
        tabs=[frame.get_by_test_id(f'pill-{key}').bounding_box() for key in labels]
        assert all(tab and tab['height']>=40 for tab in tabs)
        # Aucun libellé coupé (« … ») : le texte tient dans sa pastille.
        for key in labels:
            text=frame.get_by_test_id(f'pill-{key}').locator('div[dir="auto"]').first
            assert text.evaluate('e => e.scrollWidth <= e.clientWidth + 1'), key
        for left,right in zip(tabs,tabs[1:]):
            assert left['y']==right['y'] and left['x']+left['width']<=right['x']
        # Plein écran : le module commence en haut de l’écran, sans le titre de Party.
        box=page.locator('#eventsFrame').bounding_box()
        assert box['y']<=1 and not page.locator('.top-head').is_visible()
        # Verrou façon app : la page Party ne défile plus derrière le module.
        # Même modèle que le reste de Party : barre d’onglets fixée en bas, page jamais figée.
        assert page.evaluate("getComputedStyle(document.body).position") == 'static'
        # Le module descend jusqu’à la barre d’onglets, sans bande vide entre les deux.
        tabs=page.locator('#tabs').bounding_box()
        if width<900: assert abs(box['y']+box['height']-tabs['y'])<=1 and abs(tabs['y']+tabs['height']-page.viewport_size['height'])<=1
        # Une sortie sans réponse : pastille sur l’onglet Événements.
        pw.expect(page.locator('[data-tab="events"] [data-events-badge]')).to_have_text('1',timeout=10000)
        folder=ROOT/'.impeccable/review';folder.mkdir(parents=True,exist_ok=True)
        page.screenshot(path=str(folder/({1280:'desktop.png',390:'mobile.png',320:'mobile-320.png',1051:'user-1051.png'}[width])),full_page=True)
        frame.get_by_text('Sortie de démonstration (test local)',exact=True).click()
        pw.expect(frame.get_by_text('Ta présence',exact=True)).to_be_visible(timeout=15000)
        frame.get_by_role('button',name='Présent',exact=True).click()
        pw.expect(frame.get_by_text('C’est noté, tu viens !',exact=True)).to_be_visible(timeout=10000)
        pw.expect(frame.get_by_text('PRÉSENTS · 1',exact=True)).to_be_visible()
        pw.expect(frame.get_by_text('Toi',exact=True).first).to_be_visible()  # chip « Qui vient ? » (et ligne de Présences)
        # Les accompagnants ne sont pas autorisés sur cette sortie : un message remplace le compteur, sans parler d'un
        # groupe (recette des nouveaux comptes, 14.11 : « réservé aux membres du groupe » sur un événement sans groupe).
        pw.expect(frame.get_by_text('Pas d’accompagnant pour cet événement.',exact=True)).to_be_visible()
        # Plus de réponse attendue : la pastille de l’onglet Événements disparaît.
        pw.expect(page.locator('[data-tab="events"] [data-events-badge]')).to_be_hidden(timeout=10000)
        assert any(method=='POST' and path.endswith('/rsvps') for method,path,_ in calls)
        assert not errors
    finally: context.close()


def test_new_account_is_told_it_is_signed_in_without_join_request(browser,events_origin):
    """Première connexion SMS : plus de demande d'adhésion ; le Guest voit la confirmation et ses sorties."""
    context=browser.new_context(viewport={'width':390,'height':844})
    page=context.new_page();calls=mock_services(page,pending=True)
    # Aucune sortie pour lui : la confirmation ne s'affiche que sur une liste vide (16.12 : plus en tête de chaque liste).
    page.route('https://gsuetixzobooggeaubvb.supabase.co/rest/v1/events?**',lambda route:route.fulfill(status=204 if route.request.method=='OPTIONS' else 200,
               content_type='application/json',body='' if route.request.method=='OPTIONS' else '[]',
               headers={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'*','Access-Control-Allow-Methods':'GET, POST, PATCH, DELETE, OPTIONS'}))
    try:
        page.goto(events_origin,wait_until='domcontentloaded')
        page.get_by_role('button',name='Événements',exact=True).click()
        frame=page.frame_locator('#eventsFrame');login(frame)
        # Guest au profil complet : il arrive sur les sorties qu'il voit (publiques, invitations), avec la confirmation.
        pw.expect(frame.get_by_text('Tu es connecté à ton compte ✓',exact=True)).to_be_visible(timeout=15000)
        pw.expect(frame.get_by_text('événements publics et ceux où on t’invite',exact=False)).to_be_visible()
        pw.expect(frame.get_by_text('Rejoindre le groupe',exact=True)).to_have_count(0)
        pw.expect(frame.get_by_role('button',name='Demander à rejoindre')).to_have_count(0)
        assert not any(path.endswith('/rpc/request_join') or path.endswith('/join_requests') for _,path,_ in calls)
    finally: context.close()



def test_the_events_tab_never_keeps_the_settings_page_of_an_account_not_yet_active(browser, events_origin):
    """iPhone Duo, 28.11 : connexion par l'onglet Réglages, profil incomplet, puis onglet Événements : le cadre gardait la
    page Réglages du module (la page « / » demandée par Party n'était servie qu'aux comptes actifs). Il montre l'accueil
    du compte (« Faisons connaissance »), au premier toucher comme au second, et même pendant un rechargement du module."""
    context=browser.new_context(viewport={'width':390,'height':844})
    page=context.new_page();mock_services(page,profile_extra={'first_name':None,'last_name':None})
    try:
        page.goto(events_origin+'/?tab=account',wait_until='domcontentloaded')
        frame=page.frame_locator('#eventsFrame');login(frame)
        settings=frame.get_by_text('Complète ton profil',exact=True)
        pw.expect(settings).to_be_visible(timeout=15000)
        welcome=frame.get_by_text('Faisons connaissance',exact=True)
        # Comme l'app après la connexion : le module se recharge (accountChanged) pendant qu'on touche Événements.
        page.evaluate("document.getElementById('eventsFrame').contentWindow.location.reload()")
        page.evaluate("document.querySelector('#tabs [data-tab=events]').click()")
        pw.expect(welcome).to_be_visible(timeout=15000)
        pw.expect(settings).to_have_count(0)
        page.evaluate("document.querySelector('#tabs [data-tab=events]').click()")  # second toucher : rechargé, même page
        pw.expect(welcome).to_be_visible(timeout=15000)
        pw.expect(settings).to_have_count(0)
    finally: context.close()


def test_the_events_tab_brings_back_the_list_when_the_module_shows_settings_party_did_not_ask_for(browser, events_origin):
    """Captures App Store du 28.11 (compte ACTIF, connexion par Réglages, Jeux, puis Événements) : l'onglet Événements
    gardait la page Réglages du module. Party ne renvoyait le cadre sur « / » que si SA dernière demande était /account ;
    une page que le module a ouverte de lui-même (intention gardée, rechargement) lui échappait. Il lit la page affichée."""
    context=browser.new_context(viewport={'width':390,'height':844})
    page=context.new_page();mock_services(page)
    try:
        page.goto(events_origin,wait_until='domcontentloaded')
        page.get_by_role('button',name='Événements',exact=True).click()
        frame=page.frame_locator('#eventsFrame');login(frame)
        card=frame.get_by_text('Sortie de démonstration (test local)',exact=True)
        pw.expect(card).to_be_visible(timeout=15000)
        # Le module part sur ses Réglages sans que Party l'ait demandé (frameAt reste « / »).
        page.evaluate("document.getElementById('eventsFrame').contentWindow.postMessage({type:'party-shell:navigate',path:'/account'},location.origin)")
        logout=frame.get_by_role('button',name='Se déconnecter')
        pw.expect(logout).to_be_visible(timeout=15000)
        page.evaluate("document.querySelector('#tabs [data-tab=games]').click()")
        page.evaluate("document.querySelector('#tabs [data-tab=events]').click()")
        pw.expect(card).to_be_visible(timeout=15000)
        pw.expect(logout).to_have_count(0)
    finally: context.close()

IPHONE='Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1'
ANDROID='Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Mobile Safari/537.36'


@pytest.mark.parametrize('agent',['iphone','android'])
def test_add_to_calendar_opens_native_calendar_flow(browser,events_origin,agent):
    context=browser.new_context(viewport={'width':390,'height':844},user_agent=IPHONE if agent=='iphone' else ANDROID,accept_downloads=True)
    page=context.new_page();mock_services(page)
    google=[]
    context.route('https://calendar.google.com/**',lambda route:(google.append(route.request.url),route.fulfill(status=200,body='ok')))
    try:
        page.goto(events_origin,wait_until='domcontentloaded')
        page.get_by_role('button',name='Événements',exact=True).click()
        frame=page.frame_locator('#eventsFrame');login(frame)
        frame.get_by_text('Sortie de démonstration (test local)',exact=True).click()
        button=frame.get_by_role('button',name='Ajouter à mon agenda',exact=True)
        pw.expect(button).to_be_visible(timeout=15000)
        if agent=='iphone':
            # Safari iOS reçoit un vrai text/calendar au niveau de la page et affiche « Ajouter ».
            with page.expect_download() as info: button.click()
            download=info.value
            assert download.suggested_filename=='sortie-de-demonstration-test-local.ics'
            body=open(download.path(),encoding='utf-8').read()
            assert 'DTSTART:20301114T180000Z' in body and 'SUMMARY:Sortie de démonstration (test local)' in body
            assert 'LOCATION:Lieu de démonstration' in body
            pw.expect(frame.get_by_text('Autre agenda : Google, Outlook…',exact=True)).to_be_visible()
        else:
            button.click()  # Android : on choisit son agenda, jamais Google d'office (19.11)
            with context.expect_page() as info: frame.get_by_role('button',name='Google Agenda',exact=True).click()
            info.value.wait_for_load_state()
            query=parse_qs(urlparse(google[0]).query)
            assert query['action']==['TEMPLATE'] and query['text']==['Sortie de démonstration (test local)']
            assert query['dates']==['20301114T180000Z/20301114T210000Z']
        assert page.frame(url=events_origin+'/events/event/'+EVENT) or page.locator('#eventsFrame').is_visible()
    finally: context.close()


def test_account_tab_signs_in_shows_settings_and_crops_a_photo(browser, events_origin, tmp_path):
    """Onglet « Se connecter » : même connexion SMS, puis les Réglages ; une photo choisie s'ouvre dans le recadrage."""
    from PIL import Image
    Image.new('RGB', (1600, 900), (200, 80, 120)).save(tmp_path / 'paysage.png')
    context=browser.new_context(viewport={'width':390,'height':844})
    page=context.new_page();mock_services(page)
    errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    try:
        page.goto(events_origin, wait_until='domcontentloaded')
        page.locator('#accountTab').click()
        pw.expect(page.locator('#appTitle')).to_have_text('Se connecter')
        frame=page.frame_locator('#eventsFrame')
        login(frame)
        # Comme sur iPhone : la carte du compte en tête des Réglages ouvre « Mon profil ».
        card=frame.get_by_role('button',name='Mon profil : Compte de démonstration')
        pw.expect(card).to_be_visible(timeout=15000)
        card.click()
        pw.expect(frame.get_by_label('Surnom',exact=True)).to_have_value('Compte de démonstration')
        frame.locator('input[type=file]:not([capture])').set_input_files(str(tmp_path / 'paysage.png'))
        dialog=frame.get_by_role('dialog',name='Recadrer ta photo de profil')
        pw.expect(dialog).to_be_visible()
        dialog.get_by_role('button',name='Zoomer',exact=True).click()
        dialog.get_by_role('button',name='Pivoter d’un quart de tour').click()
        dialog.get_by_role('button',name='Valider la photo').click()
        pw.expect(dialog).to_have_count(0)
        pw.expect(frame.get_by_label('Aperçu de ta photo de profil')).to_be_visible()
        pw.expect(frame.get_by_role('button',name='Enregistrer',exact=True)).to_be_enabled()
        frame.get_by_role('button',name='Retour : Réglages').click()
        # Notifications et abonnements sont regroupés dans une seule entrée « Notifications » des Réglages.
        pw.expect(frame.get_by_text('Notifications',exact=True)).to_be_visible()
        pw.expect(frame.get_by_text('Ce que tu reçois, quand ; catégories et tags suivis',exact=True)).to_be_visible()
        pw.expect(frame.get_by_text('Mes abonnements',exact=True)).to_have_count(0)
        # Les Événements reprennent la liste des sorties, sans recharger le module (la pastille reste affichée sur Réglages).
        page.locator('#tabs [data-tab="events"]').click()
        pw.expect(frame.get_by_text('Sortie de démonstration (test local)',exact=True)).to_be_visible(timeout=15000)
        assert not errors, errors
    finally: context.close()


def test_roles_screen_toggles_a_permission_for_the_chosen_role(browser,events_origin):
    context=browser.new_context(viewport={'width':390,'height':844})
    page=context.new_page();calls=mock_services(page)
    try:
        page.goto(events_origin+'/events/admin/roles',wait_until='domcontentloaded')
        login(page)
        pw.expect(page.get_by_text('Publier sans validation',exact=True)).to_be_visible(timeout=15000)
        page.get_by_text('Organisateur',exact=True).click()
        page.get_by_role('switch',name='Publier sans validation').click()
        for _ in range(50):
            if any(path.endswith('/rpc/set_role_permission') for _,path,_ in calls): break
            page.wait_for_timeout(100)
        sent=[json.loads(b) for _,path,b in calls if path.endswith('/rpc/set_role_permission')]
        assert sent and sent[-1]=={'target':'organizer','perm':'events.publish_direct','granted':True}, sent
    finally: context.close()


def test_times_go_by_five_minutes_and_end_starts_from_start(browser,events_origin):
    """Heures : un jour + une heure choisie dans une liste de 5 en 5 min (la roue native d'iPhone et d'Android
    ignore le « step » d'un champ date-heure). La fin s'ouvre sur le début, rien avant lui, et s'efface."""
    context=browser.new_context(viewport={'width':390,'height':844})
    page=context.new_page();mock_services(page)
    try:
        page.goto(events_origin+'/events/',wait_until='domcontentloaded')
        login(page)
        page.get_by_role('button',name='Proposer un événement').click()
        start_day=page.get_by_label('Début : jour',exact=True);start_time=page.get_by_label('Début : heure',exact=True)
        end_day=page.get_by_label('Fin (facultatif) : jour',exact=True);end_time=page.get_by_label('Fin (facultatif) : heure',exact=True)
        pw.expect(end_day).to_be_visible(timeout=15000)
        times=start_time.locator('option:not([disabled])').evaluate_all('els => els.map((o) => o.value)')
        assert len(times)==288 and times[:3]==['00:00','00:05','00:10'] and times[-1]=='23:55'
        assert all(int(t[-2:])%5==0 for t in times)
        # Choisir d'abord le jour : l'heure se met d'office sur 19:00 (une soirée commence le soir).
        start_day.fill('2030-11-14')
        pw.expect(start_time).to_have_value('19:00')
        start_time.select_option('20:35')
        pw.expect(end_day).to_have_attribute('min','2030-11-14')
        pw.expect(page.get_by_role('button',name='Effacer : Fin (facultatif)')).to_have_count(0)
        end_day.focus()
        pw.expect(end_day).to_have_value('2030-11-14')
        pw.expect(end_time).to_have_value('20:35')
        page.get_by_role('button',name='Effacer : Fin (facultatif)').click()
        pw.expect(end_day).to_have_value('')
        pw.expect(page.get_by_role('button',name='Effacer : Fin (facultatif)')).to_have_count(0)
    finally: context.close()


def test_event_form_simple_mode_shows_the_essentials_and_tells_about_hidden_settings(browser,events_origin):
    """Simple : l'essentiel seulement ; « Plus d'options » ouvre le mode avancé, qui reste choisi la fois suivante.
    Un réglage avancé modifié reste appliqué en simple, et il est signalé (rien n'est caché sans le dire)."""
    context=browser.new_context(viewport={'width':390,'height':844})
    page=context.new_page();mock_services(page)
    try:
        page.goto(events_origin+'/events/',wait_until='domcontentloaded')
        login(page)
        page.get_by_role('button',name='Proposer un événement').click()
        pw.expect(page.get_by_label('Titre',exact=True)).to_be_visible(timeout=15000)
        pw.expect(page.get_by_role('tab',name='Simple')).to_have_attribute('aria-selected','true')
        for hidden in ('Adresse','Nombre de places','Nouvelle étiquette'):
            pw.expect(page.get_by_label(hidden,exact=True)).to_have_count(0)
        pw.expect(page.get_by_text('Mini-sondages',exact=True)).to_have_count(0)
        page.get_by_role('button',name='Plus d’options : passer en mode avancé').click()
        # Nouvel événement : accompagnants (+1) autorisés d'office, sans limite.
        pw.expect(page.get_by_role('switch',name='Accompagnants (+1)')).to_be_checked()
        pw.expect(page.get_by_label('Accompagnants max par personne',exact=True)).to_have_value('')
        # Rappels : plus choisis par l'organisateur, chacun les règle dans ses Réglages › Notifications.
        for chip in ('J-7','J-1','H-2','Au début','✓ H-2','✓ Au début'):
            pw.expect(page.get_by_role('button',name=chip,exact=True)).to_have_count(0)
        pw.expect(page.get_by_text('Les rappels avant l’événement, chacun les choisit dans ses Réglages › Notifications.',exact=True)).to_be_visible()
        places=page.get_by_label('Nombre de places',exact=True)
        places.fill('12')
        pw.expect(page.get_by_text('Mini-sondages',exact=True)).to_be_visible()
        page.get_by_role('tab',name='Simple').click()
        pw.expect(places).to_have_count(0)
        pw.expect(page.get_by_text('Actifs : places limitées',exact=True)).to_be_visible()
        # Le mode avancé choisi est retenu pour le prochain événement.
        page.get_by_role('tab',name='Avancé').click()
        page.reload()
        pw.expect(page.get_by_role('tab',name='Avancé')).to_have_attribute('aria-selected','true',timeout=15000)
    finally: context.close()


def test_phone_invite_requires_the_country_code(browser,events_origin):
    """Inviter par numéro : indicatif obligatoire. Sans lui, un portable espagnol (612 345 678) passait pour un
    fixe de Bâle (+41 61 234 56 78) et l'invitation n'arrivait jamais. La puce montre le pays reconnu."""
    context=browser.new_context(viewport={'width':390,'height':844})
    page=context.new_page();mock_services(page)
    try:
        page.goto(events_origin+'/events/',wait_until='domcontentloaded')
        login(page)
        page.get_by_role('button',name='Proposer un événement').click()
        page.get_by_role('button',name='Sur invitation',exact=True).click()  # public par défaut (06.11)
        field=page.get_by_label('Inviter par numéro de téléphone',exact=True)
        pw.expect(field).to_be_visible(timeout=15000)
        invite=page.get_by_role('button',name='Inviter',exact=True)
        field.fill('0765576900');invite.click()
        pw.expect(page.get_by_text('Ajoute l’indicatif du pays. Numéro suisse ? Écris +41 76 557 69 00. Étranger : +33, +34…',exact=True)).to_be_visible()
        field.fill('612345678');invite.click()
        pw.expect(page.get_by_text('Numéro suisse ? Écris +41 61 234 56 78',exact=False)).to_be_visible()
        pw.expect(page.get_by_role('button',name='✕ 🇨🇭 +41 61 234 56 78')).to_have_count(0)
        field.fill('+34 612 345 678');invite.click()
        pw.expect(page.get_by_role('button',name='✕ 🇪🇸 +34 612 34 56 78')).to_be_visible()
        field.fill('0041 76 557 69 00');invite.click()
        pw.expect(page.get_by_role('button',name='✕ 🇨🇭 +41 76 557 69 00')).to_be_visible()
        field.fill('+34 12');invite.click()
        pw.expect(page.get_by_text('Numéro invalide pour cet indicatif',exact=False)).to_be_visible()
    finally: context.close()


def test_place_search_fills_name_address_and_google_maps_link(browser,events_origin):
    """Lieu : la recherche Google Maps remplit nom, adresse et lien (dist construit avec EXPO_PUBLIC_GOOGLE_MAPS_KEY)."""
    if b'places.googleapis.com' not in b''.join(p.read_bytes() for p in (DIST/'_expo').rglob('*.js')): pytest.skip('dist construit sans clé Google')
    context=browser.new_context(viewport={'width':390,'height':844})
    page=context.new_page();mock_services(page)
    cors={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'*','Access-Control-Allow-Methods':'GET, POST, OPTIONS'}
    def google(route):
        if route.request.method=='OPTIONS': return route.fulfill(status=204,headers=cors)
        if route.request.url.endswith(':autocomplete'):
            body={'suggestions':[{'placePrediction':{'placeId':'ChIJdemo','structuredFormat':{'mainText':{'text':'Lieu de démonstration'},'secondaryText':{'text':'Rue fictive 1, Lausanne'}}}}]}
        else: body={'displayName':{'text':'Lieu de démonstration'},'formattedAddress':'Rue fictive 1, 1003 Lausanne, Suisse','googleMapsUri':'https://maps.google.com/?cid=1'}
        route.fulfill(status=200,content_type='application/json',body=json.dumps(body),headers=cors)
    page.route('https://places.googleapis.com/**',google)
    try:
        page.goto(events_origin+'/events/',wait_until='domcontentloaded')
        login(page)
        page.get_by_role('button',name='Proposer un événement').click()
        search=page.get_by_label('Chercher un lieu sur Google Maps',exact=True)
        pw.expect(search).to_be_visible(timeout=15000)
        search.fill('demo')
        page.get_by_role('button',name='Lieu de démonstration, Rue fictive 1, Lausanne').click()
        pw.expect(page.get_by_label('Lieu',exact=True)).to_have_value('Lieu de démonstration')
        page.get_by_role('tab',name='Avancé').click()  # adresse et lien : réglages avancés, remplis quand même
        pw.expect(page.get_by_label('Adresse',exact=True)).to_have_value('Rue fictive 1, 1003 Lausanne, Suisse')
        pw.expect(page.get_by_label('Lien (site, carte…)',exact=True)).to_have_value('https://maps.google.com/?cid=1')
    finally: context.close()


def test_pending_badge_stays_on_when_leaving_the_events_screen(browser, events_origin):
    """Bug du 2026-10-21 : la pastille « 1 » disparaissait en ouvrant Réglages (le compteur vivait dans l'écran des sorties)."""
    context=browser.new_context(viewport={'width':390,'height':844})
    page=context.new_page();mock_services(page)
    badge=page.locator('#tabs [data-events-badge]')
    try:
        page.goto(events_origin, wait_until='domcontentloaded')
        page.get_by_role('button',name='Événements',exact=True).click()
        login(page.frame_locator('#eventsFrame'))
        pw.expect(badge).to_have_text('1'); pw.expect(badge).to_be_visible()
        page.locator('#accountTab').click()
        pw.expect(page.frame_locator('#eventsFrame').get_by_text('Réglages', exact=True).first).to_be_visible()
        page.wait_for_timeout(500)
        pw.expect(badge).to_have_text('1'); pw.expect(badge).to_be_visible()
        page.locator('#tabs [data-tab="games"]').click()
        page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        page.wait_for_timeout(500)
        pw.expect(badge).to_have_text('1'); pw.expect(badge).to_be_visible()
        page.locator('#tabs [data-tab="events"]').click()
        pw.expect(badge).to_have_text('1')
    finally:
        context.close()


def test_each_answer_shows_when_it_was_given(browser, events_origin):
    """Avis 2f5abe63e8ff : sous chaque réponse, en petit, le jour et l'heure où la personne a répondu (heure de Zurich)."""
    context=browser.new_context(viewport={'width':390,'height':844})
    page=context.new_page()
    lea='7a1b2c3d-4e5f-4061-8172-839405162738'
    mock_services(page, people=[{'id':lea,'display_name':'Léa'}],
                  rsvps=[{'event_id':EVENT,'user_id':lea,'status':'yes','plus_ones':0,'note':None,'waitlisted':False,'updated_at':'2026-11-13T20:17:00Z'}])
    try:
        page.goto(events_origin, wait_until='domcontentloaded')
        page.get_by_role('button',name='Événements',exact=True).click()
        frame=page.frame_locator('#eventsFrame'); login(frame)
        frame.get_by_text('Sortie de démonstration (test local)',exact=True).click()
        chip=frame.get_by_role('button',name='Profil de Léa').first  # puce de « Qui vient ? » (la carte Présences a aussi sa photo)
        pw.expect(chip).to_contain_text('13.11 · 21:17', timeout=15000)
    finally:
        context.close()


def test_my_own_chip_shows_my_initial_not_the_t_of_toi(browser, events_origin):
    """Ma pastille dans « Qui vient ? » s'appelle « Toi », mais sa bulle porte MES initiales (CD : Compte de démonstration),
    jamais le T de « Toi » (retour de l'admin, 14.11)."""
    context=browser.new_context(viewport={'width':390,'height':844})
    page=context.new_page()
    mock_services(page, rsvps=[{'event_id':EVENT,'user_id':USER,'status':'yes','plus_ones':0,'note':None,'waitlisted':False,'updated_at':'2026-11-13T20:17:00Z'}])
    try:
        page.goto(events_origin, wait_until='domcontentloaded')
        page.get_by_role('button',name='Événements',exact=True).click()
        frame=page.frame_locator('#eventsFrame'); login(frame)
        frame.get_by_text('Sortie de démonstration (test local)',exact=True).click()
        chip=frame.get_by_role('button',name='Ton profil')
        pw.expect(chip).to_contain_text('Toi', timeout=15000)
        assert chip.inner_text().split()[0] == 'CD', chip.inner_text()
    finally:
        context.close()


def test_the_event_page_catches_up_when_the_app_comes_back(browser, events_origin):
    """Avis ead4902642da : iPhone sorti de veille (le temps réel a pu manquer un changement), la fiche se relit toute seule :
    la personne qui a répondu entre-temps apparaît, sans recharger la page."""
    context=browser.new_context(viewport={'width':390,'height':844})
    page=context.new_page()
    lea='7a1b2c3d-4e5f-4061-8172-839405162738'
    answers=[]
    mock_services(page, people=[{'id':lea,'display_name':'Léa'}], rsvps=answers)
    try:
        page.goto(events_origin, wait_until='domcontentloaded')
        page.get_by_role('button',name='Événements',exact=True).click()
        frame=page.frame_locator('#eventsFrame'); login(frame)
        frame.get_by_text('Sortie de démonstration (test local)',exact=True).click()
        pw.expect(frame.get_by_text('Personne n’a encore répondu. Sois le premier !',exact=True)).to_be_visible(timeout=15000)
        answers.append({'event_id':EVENT,'user_id':lea,'status':'yes','plus_ones':0,'note':None,'waitlisted':False,'updated_at':'2026-11-14T18:00:00Z'})
        page.frame_locator('#eventsFrame').locator('body').evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")
        pw.expect(frame.get_by_role('button',name='Profil de Léa').first).to_be_visible(timeout=10000)
    finally:
        context.close()


def test_an_absent_name_opens_the_profile(browser, events_origin):
    """Avis 36c47b3d1f82 : « Absents : Tom (13.11 · 21:17) » — le nom se touche et ouvre la fiche de Tom."""
    context=browser.new_context(viewport={'width':390,'height':844})
    page=context.new_page()
    tom='8b2c3d4e-5f60-4172-8394-a5b6c7d8e9f0'
    mock_services(page, people=[{'id':tom,'display_name':'Tom'}],
                  rsvps=[{'event_id':EVENT,'user_id':tom,'status':'no','plus_ones':0,'note':None,'waitlisted':False,'updated_at':'2026-11-13T20:17:00Z'}])
    try:
        page.goto(events_origin, wait_until='domcontentloaded')
        page.get_by_role('button',name='Événements',exact=True).click()
        frame=page.frame_locator('#eventsFrame'); login(frame)
        frame.get_by_text('Sortie de démonstration (test local)',exact=True).click()
        link=frame.get_by_role('link',name='Profil de Tom')
        pw.expect(link).to_be_visible(timeout=15000)
        pw.expect(frame.get_by_text('Absents :',exact=False)).to_contain_text('(13.11 · 21:17)')
        link.click()
        page.wait_for_function(f"document.getElementById('eventsFrame').contentWindow.location.pathname.endsWith('/member/{tom}')", timeout=10000)
    finally:
        context.close()


def test_events_tab_badge_also_counts_unopened_important_news(browser, events_origin):
    """Avis a1d340ff00dd : une nouveauté importante pas encore ouverte (date fixée, changement…) se voit sur l'onglet
    Événements, en plus des réponses attendues ; un même événement ne compte qu'une fois."""
    context=browser.new_context(viewport={'width':390,'height':844})
    page=context.new_page()
    other='5b0c7d2e-1111-4222-8333-944455556666'
    # 1 réponse attendue (EVENT) + nouveautés : la même (EVENT, invitation), une autre fiche (date fixée, 2 fois), un groupe.
    mock_services(page, unread=(EVENT, other, other, None))
    badge=page.locator('#tabs [data-events-badge]')
    try:
        page.goto(events_origin, wait_until='domcontentloaded')
        page.get_by_role('button',name='Événements',exact=True).click()
        login(page.frame_locator('#eventsFrame'))
        pw.expect(badge).to_have_text('3', timeout=10000)
        pw.expect(page.locator('#tabs [data-tab="events"]')).to_have_attribute('aria-label', 'Événements, 3 à voir')
    finally:
        context.close()


def test_root_account_opens_admin_page_from_settings_without_pin(browser, events_origin):
    """Compte root/admin : Réglages → « Admin de la soirée » → /admin ouvert sans code PIN ; sans compte, le code reste demandé."""
    context=browser.new_context(viewport={'width':390,'height':844})
    page=context.new_page();mock_services(page)
    root_perms=['events.view','events.manage_all','members.roles','party.admin','party.settings','games.lead_all','music.control']
    cors={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'authorization, apikey, content-type, x-client-info, prefer, accept-profile, content-profile'}
    page.route('https://gsuetixzobooggeaubvb.supabase.co/rest/v1/rpc/my_permissions', lambda route: route.fulfill(
        status=204 if route.request.method=='OPTIONS' else 200, headers=cors, content_type='application/json', body=json.dumps(root_perms)))
    # Le serveur vérifierait le jeton auprès de Supabase : ici, la session admin s'ouvre comme avec le bon code.
    page.route('**/api/account/admin', lambda route: route.fulfill(response=route.fetch(url=f'{events_origin}/api/admin/login', post_data=json.dumps({'pin':'8462'}))))
    try:
        page.goto(events_origin + '/admin', wait_until='domcontentloaded')
        pw.expect(page.locator('#login')).to_be_visible()  # pas de compte sur ce téléphone : code PIN
        page.goto(events_origin, wait_until='domcontentloaded')
        page.locator('#accountTab').click()
        login(page.frame_locator('#eventsFrame'))
        link=page.frame_locator('#eventsFrame').get_by_text('Admin de la soirée',exact=True)
        pw.expect(link).to_be_visible()
        link.click()
        page.wait_for_url('**/admin')
        pw.expect(page.locator('#panel')).to_be_visible(timeout=10000)
        pw.expect(page.locator('#login')).to_be_hidden()
    finally:
        context.close()


ANDROID_PHONE = {'viewport': {'width': 412, 'height': 915}, 'device_scale_factor': 2.6, 'is_mobile': True, 'has_touch': True,
           'user_agent': 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Mobile Safari/537.36'}


def test_android_finger_on_an_event_card_scrolls_the_list(browser, events_origin):
    """Retour #10 : sous Android, le doigt posé SUR une carte ne faisait pas défiler la liste des sorties
    (seule une fine bande sans carte, au bord droit, défilait). Geste tactile réel de Chrome (scroll chaining,
    overscroll-behavior, touch-action compris), départ au milieu d'une carte."""
    context = browser.new_context(**ANDROID_PHONE)
    page = context.new_page()
    mock_services(page, events=12)
    try:
        page.goto(events_origin, wait_until='domcontentloaded')
        page.get_by_role('button', name='Événements', exact=True).click()
        frame = page.frame_locator('#eventsFrame')
        login(frame)
        card = frame.get_by_text('Sortie de démonstration 1', exact=True)
        pw.expect(card).to_be_visible(timeout=15000)
        event_frame = page.frame(url=events_origin + '/events/')
        # Conteneur qui défile réellement (ScrollView) : premier ancêtre de la carte plus haut que sa zone visible.
        scroller = """() => { let el = [...document.querySelectorAll('*')].find(e => e.textContent === 'Sortie de démonstration 1' && !e.children.length);
                       while (el && !(el.scrollHeight > el.clientHeight + 50 && /(auto|scroll)/.test(getComputedStyle(el).overflowY))) el = el.parentElement;
                       return el ? el.scrollTop : null; }"""
        before = event_frame.evaluate(scroller)
        assert before is not None, "la liste des sorties devrait pouvoir défiler"
        box = card.bounding_box()
        cdp = context.new_cdp_session(page)
        cdp.send('Input.synthesizeScrollGesture', {'x': box['x'] + box['width'] / 2, 'y': box['y'] + box['height'] / 2,
                                                    'yDistance': -350, 'gestureSourceType': 'touch', 'speed': 1200})
        page.wait_for_timeout(500)
        after = event_frame.evaluate(scroller)
        assert after > before + 100, f"le doigt sur une carte n'a pas fait défiler la liste ({before} → {after})"
    finally:
        context.close()


def test_country_choice_tells_screen_readers_which_one_is_selected(browser, events_origin):
    """Accessibilité (axe aria-required-attr) : chaque choix de pays est un radio avec aria-checked."""
    context = browser.new_context(viewport={'width': 375, 'height': 812})
    page = context.new_page(); mock_services(page)
    try:
        page.goto(events_origin + '/events/', wait_until='domcontentloaded')
        radios = page.get_by_role('radio')
        pw.expect(radios).to_have_count(3, timeout=15000)
        assert [r.get_attribute('aria-checked') for r in radios.all()] == ['true', 'false', 'false']
        page.get_by_role('radio', name='France +33').click()
        assert [r.get_attribute('aria-checked') for r in radios.all()] == ['false', 'true', 'false']
    finally:
        context.close()


def test_event_detail_has_an_ios_back_button_and_an_edge_swipe_goes_back(browser, events_origin):
    """Refonte Apple : ‹ Événements dans l’en-tête du détail, et glisser depuis le bord gauche revient à la liste."""
    context=browser.new_context(viewport={'width':390,'height':844},has_touch=True)
    page=context.new_page();mock_services(page)
    try:
        page.goto(events_origin,wait_until='domcontentloaded')
        page.get_by_role('button',name='Événements',exact=True).click()
        frame=page.frame_locator('#eventsFrame')
        login(frame)
        card=frame.get_by_text('Sortie de démonstration (test local)',exact=True)
        pw.expect(card).to_be_visible(timeout=15000)
        card.click()
        back=frame.get_by_role('button',name='Retour : Événements')
        pw.expect(back).to_be_visible()
        back.click()
        pw.expect(card).to_be_visible()
        card.click()
        pw.expect(back).to_be_visible()
        # Le module est dans un cadre plein écran : ses coordonnées sont celles de la page.
        page.mouse.move(4,420);page.mouse.down();page.mouse.move(320,425,steps=6);page.mouse.up()
        pw.expect(back).to_be_hidden()
        pw.expect(card).to_have_count(1)
        pw.expect(card).to_be_visible()
        # Sur la liste (écran racine), le même geste ne dépile rien : la page reste en place.
        page.mouse.move(4,420);page.mouse.down();page.mouse.move(320,425,steps=6);page.mouse.up()
        page.wait_for_timeout(500)
        pw.expect(card).to_be_visible()
        assert page.frame_locator('#eventsFrame').locator('#root').evaluate('el => el.style.transform') == ''
    finally:
        context.close()


def test_touching_the_events_tab_again_reloads_the_events_page(browser, events_origin):
    """Retour de l'admin (07.11) : dans l'app iPhone, la page Événements restait vide après un retour, il fallait quitter
    l'app. Retoucher l'onglet Événements déjà ouvert recharge le module sur la liste (comme un onglet iOS)."""
    context=browser.new_context(viewport={'width':390,'height':844},has_touch=True)
    page=context.new_page();mock_services(page)
    try:
        page.goto(events_origin,wait_until='domcontentloaded')
        tab=page.get_by_role('button',name='Événements',exact=True)
        tab.click()
        frame=page.frame_locator('#eventsFrame')
        login(frame)
        card=frame.get_by_text('Sortie de démonstration (test local)',exact=True)
        pw.expect(card).to_be_visible(timeout=15000)
        card.click()
        pw.expect(frame.get_by_role('button',name='Retour : Événements')).to_be_visible()
        page.evaluate("document.getElementById('eventsFrame').contentWindow.__avant = 1")
        # App iPhone : la barre native reste visible sur la fiche et transmet le toucher (PartyTabs.select → clic du bouton).
        page.evaluate("document.querySelector('#tabs [data-tab=events]').click()")
        # Vraiment rechargé : la marque posée dans l'ancienne page a disparu (attendre avant de lire la liste).
        page.wait_for_function("() => document.getElementById('eventsFrame').contentWindow.__avant === undefined", timeout=15000)
        pw.expect(frame.get_by_role('button',name='Retour : Événements')).to_have_count(0,timeout=15000)
        pw.expect(card).to_be_visible(timeout=15000)
        # Premier toucher depuis un autre onglet : pas de rechargement (la page garde sa place).
        page.get_by_role('button',name='Musique',exact=True).click()
        page.evaluate("document.getElementById('eventsFrame').contentWindow.__avant = 2")
        page.evaluate("document.querySelector('#tabs [data-tab=events]').click()")
        pw.expect(card).to_be_visible()
        assert page.evaluate("document.getElementById('eventsFrame').contentWindow.__avant") == 2
    finally:
        context.close()


def test_organizer_marks_a_guest_present_then_absent_then_removes_the_answer(browser, events_origin):
    lea = '5b0c7e1e-1d3a-4c8e-9a51-6f2f4b9d0a11'
    context=browser.new_context(viewport={'width':390,'height':844})
    page=context.new_page();calls=mock_services(page,people=[{'id':lea,'display_name':'Léa'}])
    # Léa est invitée : c'est ainsi qu'elle figure dans « Ajouter quelqu'un » (noms des invités lus après la fiche, 27.11).
    page.route('https://gsuetixzobooggeaubvb.supabase.co/rest/v1/event_invites*',lambda r:r.fulfill(status=204 if r.request.method=='OPTIONS' else 200,content_type='application/json',headers={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'*','Access-Control-Allow-Methods':'GET, OPTIONS'},body=json.dumps([{'user_id':lea,'via_link':False}])))
    errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    sent=lambda:[json.loads(b) for _,path,b in calls if path.endswith('/rpc/set_rsvp_for')]
    try:
        page.goto(events_origin,wait_until='domcontentloaded')
        page.get_by_role('button',name='Événements',exact=True).click()
        frame=page.frame_locator('#eventsFrame')
        login(frame)
        frame.get_by_text('Sortie de démonstration (test local)',exact=True).click()
        frame.get_by_label('Ajouter quelqu’un',exact=True).fill('lea')  # sans accent ni majuscule
        frame.get_by_role('button',name='Noter présent',exact=True).click()
        pw.expect(frame.get_by_text('A un compte · prévenu',exact=True)).to_be_visible(timeout=10000)
        pw.expect(frame.get_by_text('PRÉSENTS · 1',exact=True)).to_be_visible()
        frame.get_by_role('button',name='Léa : Absent',exact=True).click()
        pw.expect(frame.get_by_text('Absents : Léa',exact=True)).to_be_visible(timeout=10000)
        frame.get_by_role('button',name='Retirer Léa',exact=True).click()
        # ✕ : la question d'abord (retour de l'admin du 27.11), rien ne part avant « Retirer ».
        pw.expect(frame.get_by_text('Retirer Léa des présences ?',exact=True)).to_be_visible(timeout=5000)
        assert len(sent())==2
        frame.get_by_role('button',name='Retirer',exact=True).click()
        pw.expect(frame.get_by_text('Personne n’a encore répondu : écris un nom pour l’ajouter.',exact=True)).to_be_visible(timeout=10000)
        assert sent()==[{'event':EVENT,'member':lea,'answer':'yes'},{'event':EVENT,'member':lea,'answer':'no'},{'event':EVENT,'member':lea,'answer':None}]
        assert not errors
    finally: context.close()


CUSTOM_ROLES=[{'key':k,'label':l,'color':'#34C759','icon':i,'rank':n,'builtin':not k.startswith('r_')} for n,(k,l,i) in enumerate([
    ('guest','Guest',None),('r_videurs','Videurs','🚪'),('member','Membre VIP',None),('organizer','Organisateur',None),('coadmin','Co-admin',None),('admin','Admin',None)])]


def test_roles_screen_lists_custom_roles_reorders_and_creates(browser,events_origin):
    """Rôles personnalisés (table public.roles) : liste du plus haut au plus bas avec le nombre de comptes, monter un
    rôle envoie l'ordre complet (du plus bas au plus haut), créer un rôle appelle create_role."""
    context=browser.new_context(viewport={'width':390,'height':844})
    page=context.new_page();calls=mock_services(page,roles=CUSTOM_ROLES)
    def sent(name):
        for _ in range(50):
            got=[json.loads(b) for _,path,b in calls if path.endswith(f'/rpc/{name}')]
            if got: return got
            page.wait_for_timeout(100)
        return []
    try:
        page.goto(events_origin+'/events/admin/roles',wait_until='domcontentloaded')
        login(page)
        pw.expect(page.get_by_role('button',name='Videurs, 2 compte(s)')).to_be_visible(timeout=15000)
        pw.expect(page.get_by_role('button',name='Monter Admin')).to_be_disabled()
        pw.expect(page.get_by_role('button',name='Descendre Guest')).to_be_disabled()
        page.get_by_role('button',name='Monter Videurs').click()
        assert sent('reorder_roles')[-1]=={'role_keys':['guest','member','r_videurs','organizer','coadmin','admin']}
        page.get_by_role('button',name='+ Nouveau rôle').click()
        page.get_by_label('Nom du nouveau rôle',exact=True).fill('Barmans')
        page.get_by_role('button',name='Créer le rôle').click()
        assert sent('create_role')[-1]=={'role_label':'Barmans','role_color':'#007AFF','role_icon':None,'copy_from':None}
        page.get_by_role('button',name='Videurs, 2 compte(s)').click()
        pw.expect(page.get_by_text('Modifier « Videurs »',exact=True)).to_be_visible()
        # Root (tous les droits, dont roles.delete) : 2 comptes à réaffecter avant de pouvoir supprimer.
        pw.expect(page.get_by_text('2 compte(s) ont ce rôle. Ils passeront à :',exact=True)).to_be_visible()
        pw.expect(page.get_by_role('button',name='Supprimer ce rôle')).to_have_count(0)
        page.get_by_role('button',name='Guest',exact=True).click()
        pw.expect(page.get_by_role('button',name='Supprimer ce rôle')).to_be_visible()
        page.get_by_role('switch',name='Publier sans validation').click()
        assert sent('set_role_permission')[-1]=={'target':'r_videurs','perm':'events.publish_direct','granted':True}
    finally: context.close()


def test_settings_row_ton_avis_shows_the_party_badge_and_opens_the_page(browser, events_origin):
    """Onglet Zicou (4.11) : « Ton avis » / « Retours » sort de la barre et devient une ligne des Réglages du module,
    avec la pastille décrite par la page (avis à traiter, réponses reçues) ; la toucher ouvre la page de Party."""
    context = browser.new_context(viewport={'width': 390, 'height': 844})
    page = context.new_page(); mock_services(page)
    errors = []; page.on('pageerror', lambda e: errors.append(str(e)))
    try:
        page.goto(events_origin, wait_until='domcontentloaded')
        page.locator('#accountTab').click()
        frame = page.frame_locator('#eventsFrame')
        login(frame)
        pw.expect(frame.get_by_role('button', name='Mon profil : Compte de démonstration')).to_be_visible(timeout=15000)
        # L'hôte : « Retours », 2 avis à traiter (la page décrit la ligne : fbInfo / party-shell:feedback).
        page.evaluate("""() => { account = { ...(account || {}), feedback: true };
            window.fbInfo = () => ({ allowed: true, label: 'Retours', badge: '2' }); fbShare(); }""")
        row = frame.get_by_role('button', name='Retours, 2 à voir')
        pw.expect(row).to_be_visible()
        row.click()
        page.wait_for_function("document.body.dataset.tab === 'feedback'")
        pw.expect(page.locator('[data-view="feedback"] .nav-back')).to_be_visible()
        assert not errors, errors
    finally:
        context.close()


def test_about_comes_right_after_the_place(browser, events_origin):
    """Demande de l'admin (08.11) : « À propos » juste après le lieu, avant l'agenda, la réponse et le reste de la fiche."""
    context=browser.new_context(viewport={'width':390,'height':844})
    page=context.new_page();mock_services(page)
    try:
        page.goto(events_origin,wait_until='domcontentloaded')
        page.get_by_role('button',name='Événements',exact=True).click()
        frame=page.frame_locator('#eventsFrame')
        login(frame)
        frame.get_by_text('Sortie de démonstration (test local)',exact=True).click()
        place=frame.get_by_text('Lieu de démonstration',exact=True).first
        about=frame.get_by_text('Données fictives réservées aux tests.',exact=True)
        answer=frame.get_by_role('button',name='Ajouter à mon agenda').first
        pw.expect(about).to_be_visible(timeout=15000)
        pw.expect(answer).to_be_visible()
        y=lambda loc: loc.bounding_box()['y']  # noqa: E731
        assert y(place) < y(about) < y(answer)
    finally: context.close()


def test_duo_side_inset_is_kept_once_and_the_events_home_uses_the_whole_width(browser, events_origin):
    """iPhone Duo plié (retour de l'admin du 19.11) : la colonne de la barre d'état, à droite, arrive au module par
    PartyEvents.frameInsets. Comptée deux fois (mise en page des onglets + écran), l'accueil n'occupait que ~64 % de la
    largeur et « Événements » se coupait en trois lignes. Une seule fois : titre sur une ligne, contenu jusqu'à la marge."""
    width, side = 466, 76
    context=browser.new_context(viewport={'width':width,'height':678})
    page=context.new_page()
    mock_services(page)
    try:
        page.goto(events_origin, wait_until='domcontentloaded')
        page.evaluate(f"PartyEvents.frameInsets = () => ({{ top: 0, right: {side}, bottom: 0, left: 0 }})")
        page.get_by_role('button',name='Événements',exact=True).click()
        page.evaluate("document.getElementById('eventsFrame').contentWindow.location.reload()")
        frame=page.frame_locator('#eventsFrame')
        login(frame)
        title=frame.get_by_role('heading',name='Événements',exact=True)
        pw.expect(title).to_be_visible(timeout=15000)
        box=title.bounding_box()
        assert box['height'] < 60, f'« Événements » sur plusieurs lignes : {box}'
        bell=frame.get_by_role('button',name=re.compile(r'^Activité')).bounding_box()
        assert bell['x'] + bell['width'] > width - side - 16 - 12, f'en-tête arrêté trop tôt (marge comptée deux fois) : {bell}'
        assert bell['x'] + bell['width'] <= width - side + 1, f'en-tête sous la colonne de droite : {bell}'
        propose=frame.get_by_role('button',name='Proposer un événement')
        if propose.count():
            fab=propose.bounding_box()
            assert fab['x'] + fab['width'] <= width - side + 1, f'« + Proposer » sous la colonne de droite : {fab}'
    finally:
        context.close()

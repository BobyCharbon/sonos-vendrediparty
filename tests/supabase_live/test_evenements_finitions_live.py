"""Finitions des Événements (contrôle Apple du 16.12.2026, migration 20261216100000), sur la VRAIE base de TEST, dans des
transactions ANNULÉES (rien ne reste, aucune notification ne part), avec les seuls comptes de test 41790000006
(organisateur le temps de la transaction) et 41790000009 (Guest, puis Guest+) :
1. mini-sondage de la fiche : quiconque voit l'événement en voit les résultats, Guest et Guest+ compris (comptes de démo
   d'Apple), selon « résultats après le vote » ; une personne non invitée ou sans session ne lit rien ;
2. carte « Rejoindre aussi le groupe », fiche et bandeau « Tu es dans le groupe » : le surnom de l'organisateur, son
   prénom seulement s'il a choisi de montrer son nom (private.shows_name) ; jamais le prénom à qui a seulement le lien ;
3. filtre commun sur l'adresse du lieu et la précision du prix, seulement quand la colonne change : un ancien événement
   à l'adresse sale reste modifiable, la notification de changement d'adresse part filtrée ;
4. retour arrière de la prod : définitions d'origine retrouvées à l'octet (md5 de la prod au 16.12), migration rejouée.
Lancement : SUPABASE_LIVE_TESTS=1 python -m pytest tests/supabase_live/test_evenements_finitions_live.py -q"""
import json
import pathlib
import re

from tests.supabase_live.test_annonces_groupe_live import as_bot as as_user, as_postgres
from tests.supabase_live.test_groups_members_only_live import sql_test
from tests.supabase_live.test_member_admin_live import pytestmark  # noqa: F401

ROOT = pathlib.Path(__file__).parents[2]
ORGA, GUEST = '41790000006', '41790000009'

DECLARE = "o uuid; v uuid; e uuid; a uuid; b uuid; x uuid; g uuid; t uuid; n int; r jsonb; s text; out jsonb := '{}';"
SETUP = f"""
  select id into o from public.profiles where phone = '{ORGA}';
  select id into v from public.profiles where phone = '{GUEST}';
  if o is null or v is null then raise exception 'comptes de test introuvables'; end if;
  -- Le temps de la transaction (annulée) : organisateur et Guest au profil complet, noms reconnaissables, nom non montré,
  -- CGU acceptées (exigées comme en prod), notifications de changement allumées.
  update public.profiles set role = 'organizer', first_name = 'Prenomcache', last_name = 'Qa', display_name = 'QA Fin Orga' where id = o;
  update public.profiles set role = 'guest', first_name = 'Invitee', last_name = 'Qa', display_name = 'QA Fin Inv' where id = v;
  delete from private.member_privacy where user_id in (o, v);
  insert into public.terms_acceptances (user_id, version)
    select u, (select terms_version from private.moderation_settings where id = 1) from unnest(array[o, v]) u on conflict do nothing;
  insert into public.notification_prefs (user_id) values (o), (v) on conflict do nothing;
  update public.notification_prefs set event_changed = true where user_id = v;"""


def as_anon() -> str:
    """Visiteur sans compte (lien ouvert sans session) : rôle anon, aucun identifiant."""
    return ("execute 'reset role'; perform set_config('request.jwt.claims', json_build_object('role', 'anon')::text, true); "
            "execute 'set local role anon';")


def run(body: str) -> dict:
    """Bloc PL/pgSQL dans une transaction annulée ; rend l'objet `out` rempli par le bloc."""
    rows = sql_test(f"""
begin;
do $$ declare {DECLARE} begin
  {SETUP}
  {body}
  {as_postgres()}
  raise exception 'résultat: %', out::text;
end $$;
rollback;""")
    text = rows[0].get('error', '') if rows and isinstance(rows[0], dict) else json.dumps(rows)
    try:
        text = json.loads(text.split(':', 1)[1])['message']
    except (ValueError, KeyError, IndexError):
        pass
    found = re.search(r'résultat: (\{.*\})', text)
    assert found, text
    return json.loads(found.group(1))


def event(title: str, extra_cols: str = '', extra_vals: str = '') -> str:
    """Événement publié « sur invitation » de l'organisateur, sans annonce (posé sans session : aucune validation)."""
    return f"""
      insert into public.events (title, status, visibility, public_link, notify_on_publish, created_by, starts_at{extra_cols})
        values ('[QA] {title}', 'published', 'invited', false, false, o, now() + interval '30 days'{extra_vals}) returning id into e;"""


def invite_present() -> str:
    return """
      insert into public.event_invites (event_id, user_id, invited_by) values (e, v, o);
      insert into public.rsvps (event_id, user_id, status) values (e, v, 'yes');"""


POLL = """
      insert into public.polls (event_id, question, created_by, results_after_vote) values (e, '[QA] On mange quoi ?', o, true)
        returning id into a;
      insert into public.poll_options (poll_id, label, created_by, sort) values (a, 'Pizza', o, 0), (a, 'Raclette', o, 1), (a, 'Fondue', o, 2);
      select id into x from public.poll_options where poll_id = a and label = 'Raclette';"""
# Sondage sans « résultats après le vote » : visible dès qu'on voit l'événement (le seul vrai témoin d'un refus).
POLL_FREE = """
      insert into public.polls (event_id, question, created_by, results_after_vote) values (e, '[QA] Quelle heure ?', o, false)
        returning id into b;
      insert into public.poll_options (poll_id, label, created_by, sort) values (b, '19 h', o, 0), (b, '20 h', o, 1);"""


def results(poll: str = 'a') -> str:
    return f"(select count(*) from public.poll_results where poll_id = {poll})"


# ── 1. Résultats des mini-sondages ──
def test_an_invited_guest_sees_the_results_after_voting_and_a_stranger_never():
    got = run(event('Finitions sondage') + POLL + POLL_FREE + as_user('v') + f"""
      out := out || jsonb_build_object('pas_invitee', {results()} + {results('b')},
                                       'pas_invitee_sondage', (select count(*) from public.polls where id in (a, b)));"""
              + as_postgres() + """
      update public.profiles set role = 'guestplus' where id = v;""" + as_user('v') + f"""
      out := out || jsonb_build_object('pas_invitee_plus', {results()} + {results('b')});""" + as_postgres() + """
      update public.profiles set role = 'guest' where id = v;""" + invite_present() + as_user('v') + f"""
      out := out || jsonb_build_object('avant_vote', {results()});
      insert into public.poll_votes (poll_id, option_id, user_id) values (a, x, auth.uid());
      out := out || jsonb_build_object('apres_vote', {results()}, 'raclette', (select votes from public.poll_results where option_id = x),
        'a_zero', (select count(*) from public.poll_results where poll_id = a and votes = 0));""" + as_postgres() + """
      update public.profiles set role = 'guestplus' where id = v;""" + as_user('v') + f"""
      out := out || jsonb_build_object('guest_plus', {results()});""")
    # Pas invitée : ni les sondages ni leurs résultats (même sans « résultats après le vote »), Guest comme Guest+.
    assert (got['pas_invitee'], got['pas_invitee_sondage'], got['pas_invitee_plus']) == (0, 0, 0), got
    # « Résultats après le vote » tient : rien avant ; après, une ligne par choix (zéros compris : l'écran n'affiche plus
    # « Les résultats s'affichent après ton vote. »).
    assert got['avant_vote'] == 0, got
    assert (got['apres_vote'], got['raclette'], got['a_zero']) == (3, 1, 2), got
    assert got['guest_plus'] == 3, got


def test_without_results_after_vote_the_invited_guest_sees_them_at_once_and_nobody_else_does():
    got = run(event('Finitions sondage libre') + POLL + POLL_FREE + as_user('v') + f"""
      out := out || jsonb_build_object('pas_invitee', {results('b')});""" + as_postgres() + invite_present() + as_user('v') + f"""
      out := out || jsonb_build_object('invitee_libre', {results('b')}, 'invitee_apres_vote', {results('a')});""" + as_user('o') + f"""
      out := out || jsonb_build_object('organisateur', {results('a')});""" + as_anon() + f"""
      begin n := {results('b')}; s := n::text; exception when others then s := 'refusé'; end;
      out := out || jsonb_build_object('sans_session', s);""" + as_postgres() + """
      update public.profiles set status = 'banned' where id = v;""" + as_user('v') + f"""
      out := out || jsonb_build_object('compte_suspendu', {results('b')});""")
    assert got['pas_invitee'] == 0, got
    # Sans « résultats après le vote » : visibles tout de suite ; l'autre sondage attend toujours le vote.
    assert (got['invitee_libre'], got['invitee_apres_vote']) == (2, 0), got
    assert got['organisateur'] == 3, got  # l'auteur du sondage voit ses résultats sans voter (inchangé)
    assert got['sans_session'] in ('refusé', '0'), got
    assert got['compte_suspendu'] == 0, got


# ── 2. Nom de l'organisateur sur la carte du groupe ──
def test_the_group_card_shows_the_nickname_never_the_first_name_unless_shown():
    got = run(event('Finitions groupe') + as_user('o') + """
      r := public.set_event_guest_group(e, null, 'QA Fin Bande');
      g := (r->'group'->>'id')::uuid;
      r := public.create_event_invite(e, 0, null, 'QA Fin Tous');
      t := (r->>'token')::uuid;""" + as_anon() + """
      r := public.invite_preview(t);
      out := out || jsonb_build_object('anonyme', r->'guest_group'->>'owner', 'anonyme_prenom', position('Prenomcache' in r::text) > 0);"""
              + as_user('v') + """
      r := public.invite_preview(t);
      out := out || jsonb_build_object('connectee', r->'guest_group'->>'owner', 'connectee_prenom', position('Prenomcache' in r::text) > 0);
      r := public.accept_invite_group(t, 'yes', true);
      out := out || jsonb_build_object('entree', r->'guest_group'->>'status');
      r := public.event_guest_group(e);
      out := out || jsonb_build_object('fiche', r->'group'->>'owner', 'fiche_prenom', position('Prenomcache' in r::text) > 0);
      r := public.take_group_join_note(g);
      out := out || jsonb_build_object('bandeau', r->>'owner', 'bandeau_prenom', position('Prenomcache' in r::text) > 0);"""
              + as_postgres() + """
      insert into private.member_privacy (user_id, show_name) values (o, true);""" + as_anon() + """
      out := out || jsonb_build_object('nom_montre', public.invite_preview(t)->'guest_group'->>'owner');""")
    assert got['entree'] == 'joined', got
    for where in ('anonyme', 'connectee', 'fiche', 'bandeau'):
        assert got[where] == 'QA Fin Orga' and got[f'{where}_prenom'] is False, (where, got)
    # Nom montré par choix (Réglages › Confidentialité) : le prénom, comme partout ailleurs.
    assert got['nom_montre'] == 'Prenomcache', got


# ── 3. Filtre : adresse du lieu et précision du prix ──
ADDRESS = "E'Rue du Rhône 12\\n1204 Genève, case postale 1234567'"
PAYMENT = "'Twint au 079 123 45 67 ou https://revolut.me/qa'"


def refused(statement: str, key: str) -> str:
    return f"""
      begin {statement}; s := 'accepté'; exception when others then s := sqlerrm; end;
      out := out || jsonb_build_object('{key}', s);"""


def test_address_and_price_note_go_through_the_common_filter():
    got = run(as_user('o') + f"""
      insert into public.events (title, status, visibility, public_link, notify_on_publish, starts_at, location_name,
                                 location_address, price_chf, payment_info)
        values ('[QA] Finitions filtre', 'draft', 'invited', false, false, now() + interval '30 days', 'Salle QA',
                {ADDRESS}, 10, {PAYMENT}) returning id into e;
      out := out || jsonb_build_object('propre', (select location_address = {ADDRESS} and payment_info = {PAYMENT}
                                                  from public.events where id = e));
      update public.events set location_address = 'Rue des connards 3', payment_info = 'Payez bande de connards' where id = e;
      out := out || jsonb_build_object('masque', (select location_address || ' | ' || payment_info from public.events where id = e));"""
              + refused("update public.events set location_address = 'sale nègre' where id = e", 'adresse')
              + refused("update public.events set payment_info = 'sale nègre' where id = e", 'precision')
              + refused("""insert into public.events (title, status, visibility, public_link, notify_on_publish, starts_at, location_address)
                     values ('[QA] Finitions filtre 2', 'draft', 'invited', false, false, now() + interval '30 days', 'sale nègre')""",
                        'creation'))
    # Texte normal (retour à la ligne, numéros, lien de paiement) : gardé tel quel.
    assert got['propre'] is True, got
    # Insulte d'un mot : masquée, comme dans le titre et la description.
    assert got['masque'] == 'Rue des •••••••• 3 | Payez bande de ••••••••', got
    assert got['adresse'].startswith('content_refused:') and "l'adresse contient des propos haineux" in got['adresse'], got
    assert got['precision'].startswith('content_refused:') and 'la précision du prix contient des propos haineux' in got['precision'], got
    assert "l'adresse contient des propos haineux" in got['creation'], got


def test_an_old_event_with_a_dirty_address_stays_editable():
    got = run(as_user('o') + """
      insert into public.events (title, status, visibility, public_link, notify_on_publish, starts_at, location_name)
        values ('[QA] Finitions ancien', 'draft', 'invited', false, false, now() + interval '30 days', 'Salle QA')
        returning id into e;""" + as_postgres() + """
      -- Texte d'avant le filtre (posé sans session : le système n'y passe pas).
      update public.events set location_address = 'sale nègre', payment_info = 'sale nègre', price_chf = 5 where id = e;"""
              + as_user('o') + """
      update public.events set description = 'Programme' where id = e;
      -- Le formulaire renvoie toutes les colonnes : titre changé, adresse et précision renvoyées telles quelles.
      update public.events set title = '[QA] Finitions ancien 2', location_name = 'Salle QA',
                               location_address = location_address, payment_info = payment_info where id = e;
      out := out || jsonb_build_object('modifie', (select title || ' / ' || description from public.events where id = e));"""
              + refused("update public.events set location_address = 'sale nègre, 1000 Lausanne' where id = e", 'nouvelle_adresse'))
    assert got['modifie'] == '[QA] Finitions ancien 2 / Programme', got
    assert "l'adresse contient des propos haineux" in got['nouvelle_adresse'], got


def test_the_address_change_notification_carries_the_filtered_address():
    got = run(event('Finitions notif', ', location_name, location_address', ", 'Salle QA', 'Rue A 1, 1000 Lausanne'")
              + invite_present() + as_user('o') + """
      update public.events set location_address = 'Rue des connards 3, 1000 Lausanne' where id = e;"""
              + refused("update public.events set location_address = 'sale nègre' where id = e", 'haine') + as_postgres() + """
      out := out || jsonb_build_object('notif', (select string_agg(body, ' / ') from public.notifications
                                                 where event_id = e and user_id = v and kind = 'event_changed'));""")
    assert got['notif'] == "La nouvelle adresse de l'événement est Rue des •••••••• 3, 1000 Lausanne.", got
    assert got['haine'].startswith('content_refused:'), got


# ── 4. Retour arrière de la prod ──
DEFS = ("md5(pg_get_functiondef('private.poll_result_rows()'::regprocedure)) || ' ' || "
        "md5(pg_get_functiondef('private.guest_group_card(uuid)'::regprocedure)) || ' ' || "
        "md5(pg_get_functiondef('public.take_group_join_note(uuid)'::regprocedure)) || ' ' || "
        "md5(pg_get_functiondef('private.moderate_event_place()'::regprocedure)) || ' ' || "
        "(select md5(pg_get_triggerdef(t.oid)) from pg_trigger t where t.tgrelid = 'public.events'::regclass "
        "and t.tgname = 'events_place_moderation')")
# Définitions de la PRODUCTION le 16.12.2026 (lues en lecture seule ; identiques sur la base de TEST avant la migration).
PROD_BEFORE = ('9f44f674cc93c9df9c727d59a0511783 fc9d718aefa938a5d341f40757fe0ba8 7644880eeefc9f6536b9571407c71ae4 '
               '33a7e5af0b317eea7585dd9a39418210 c48066ebb7d8537d505fb890ce561ae2')


def test_the_prod_rollback_restores_the_original_definitions_and_the_migration_replays():
    migration = (ROOT / 'supabase/migrations/20261216100000_evenements_finitions.sql').read_text()
    rollback = (ROOT / 'supabase/prod/2026-12-16-evenements-finitions-rollback.sql').read_text()
    rollback = re.sub(r'(?m)^(begin|commit);$', '', rollback)
    rows = sql_test(f"""
begin;
create temp table _r (k text, v text) on commit drop;
insert into _r select 'migree', {DEFS};
{rollback}
insert into _r select 'retour', {DEFS};
{migration}
{migration}
insert into _r select 'rejouee', {DEFS};
select * from _r;
rollback;""")
    got = {r['k']: r['v'] for r in rows if isinstance(r, dict) and 'k' in r}
    assert got.get('retour') == PROD_BEFORE, rows
    assert got['migree'] != PROD_BEFORE and got['rejouee'] == got['migree'], got

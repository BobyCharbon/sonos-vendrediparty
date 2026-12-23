"""« Inviter par numéro » d'un ÉVÉNEMENT (migration 20261223100000, contrôle Apple du 16.12, 5.1.1(i) ; même règle que les
groupes, 20261216120000) sur la VRAIE base de TEST (jamais la prod), dans UNE transaction annulée (rien ne reste, aucune
notification ne part), avec les seuls numéros de test 41790000006 (son compte organise), 41790000007 et 41790000009 (leurs
comptes de test sont détachés de leur numéro le temps de la transaction : numéros sans compte), et deux comptes fictifs
SANS numéro (un organisateur, un co-organisateur qui supprime son compte) :
- compte de qui a invité supprimé, lendemain de l'événement, 90 jours, événement annulé, inviteur inconnu : numéro effacé ;
  89 jours, sondage de dates, événement refusé, date annulée d'une série qui continue, aujourd'hui : gardé ;
- date d'invitation jamais dans le futur ; recopiée sur la date suivante d'une série : celle de la première invitation ;
- inscription avec le numéro : l'invitation passe sur le compte (« invité par » gardé), numéro effacé, une seule
  invitation notifiée par événement à venir ; passage en panne : l'inscription passe, la purge de l'heure le refait ;
  numéro de compte changé, en blocage avec qui a invité : rien pour lui ;
- un numéro qui avait DÉJÀ un compte : jamais passé sur ce compte de façon visible (event_invites), effacé comme les autres
  en fin de garde, le compte garde l'événement sans numéro ; un co-organisateur ne lit plus le numéro saisi par un autre ;
- retour arrière du fichier prod 22 (fusionné) : définitions d'origine retrouvées à l'octet (md5 de la prod du 23.12),
  puis fichier prod rejoué (garde-fou passé) et migrations rejouées deux fois.
Lancement : SUPABASE_LIVE_TESTS=1 python -m pytest tests/supabase_live/test_evenements_numero_purge_live.py -q"""
import json
import pathlib
import re

from tests.supabase_live.test_member_admin_live import pytestmark as LIVE
from tests.supabase_live.test_rsvp_digest_live import sql

ROOT = pathlib.Path(__file__).parents[2]
MIG_E = (ROOT / 'supabase/migrations/20261223100000_evenements_numero_purge.sql').read_text()
MIG_G = (ROOT / 'supabase/migrations/20261216120000_invitations_numero_purge.sql').read_text()
PROD = ROOT / 'supabase/prod/2026-12-16-invitations-numero-purge'
APPLY = (PROD.parent / f'{PROD.name}-apply.sql').read_text()
ROLLBACK = (PROD.parent / f'{PROD.name}-rollback.sql').read_text()
CHECKLIST = (ROOT / 'docs/app-store/checklist-envoi.md').read_text()
BARE = lambda text: re.sub(r'(?m)^(begin|commit);$', '', text)  # noqa: E731 (dans la transaction du test)
MD5_PROD = ('09fde0bba48ecd27dd5e344a7ba929a5', '10cc29502999840c6601ba28c85f48a1')  # prod du 23.12, lecture seule

N6, N7, N9 = '41790000006', '41790000007', '41790000009'
F, D, NEW, NEW2 = (f'00000000-0000-4000-8000-0000000023{n}' for n in ('11', '12', '13', '14'))
S, S2 = '00000000-0000-4000-8000-000000002321', '00000000-0000-4000-8000-000000002322'
E = {f'e{n:02d}': f'00000000-0000-4000-8000-0000000023{0x30 + n:02x}' for n in range(1, 13)}
FUTURE, YESTERDAY = "now() + interval '10 days', null", "(select t0 from _t) - interval '4 hours', (select t0 from _t) - interval '1 hour'"
# Événement : créateur, statut, mode de date, début, fin, prévenir à la publication, série.
EVENTS = {
    'e01': ('o', 'published', 'fixed', FUTURE, 'true', None),
    'e02': ('o', 'published', 'fixed', YESTERDAY, 'true', None),
    'e03': ('o', 'published', 'fixed', "(select t0 from _t) + interval '1 minute', (select t0 from _t) + interval '2 minutes'", 'false', None),
    'e04': ('o', 'cancelled', 'fixed', FUTURE, 'true', None),
    'e05': ('o', 'cancelled', 'fixed', "now() + interval '3 days', null", 'true', S),
    'e06': ('o', 'published', 'poll', 'null, null', 'true', None),
    'e07': ('o', 'rejected', 'fixed', FUTURE, 'true', None),
    'e08': ('o', 'published', 'fixed', FUTURE, 'true', S),
    'e09': ('o', 'draft', 'fixed', FUTURE, 'true', None),
    'e10': ('f', 'published', 'fixed', YESTERDAY, 'true', None),
    'e11': ('f', 'published', 'fixed', FUTURE, 'true', None),
    'e12': ('o', 'cancelled', 'fixed', FUTURE, 'true', S2),
}
WHO = {'o': '(select o from _a)', 'f': f"'{F}'", 'd': f"'{D}'", 'x': 'null'}
# Numéros invités : événement, numéro, qui a invité, date de l'invitation (n° 7 et 9 sans compte, n° 6 = compte existant).
PHONES = [('e01', N7, 'o', 'now()'), ('e01', N9, 'd', 'now()'), ('e02', N7, 'o', "now() - interval '2 days'"),
          ('e02', N9, 'o', "now() - interval '2 days'"), ('e03', N7, 'o', 'now()'), ('e04', N7, 'o', 'now()'),
          ('e05', N7, 'o', "now() - interval '80 days'"), ('e06', N7, 'o', "now() - interval '30 days'"),
          ('e06', N9, 'o', "now() - interval '91 days'"), ('e07', N7, 'o', 'now()'), ('e07', N9, 'x', 'now()'),
          ('e09', N7, 'o', "now() + interval '30 days'"), ('e10', N6, 'f', "now() - interval '2 days'"),
          ('e11', N6, 'f', 'now()'), ('e12', N7, 'o', 'now()')]
ROWS = """(select coalesce(jsonb_agg(_e.k || ':' || right(pi.phone, 1) order by _e.k, pi.phone), '[]')
           from public.event_phone_invites pi join _e on _e.id = pi.event_id)"""
MINE = """(select count(*) from pg_trigger where tgname in ('event_phone_invites_claim', 'event_phone_invites_of_account',
            'event_phone_invites_date'))
  || '/' || (select count(*) from pg_proc where proname in ('event_phone_invites_take', 'event_phone_invites_claim',
             'event_phone_invites_of_account', 'event_phone_invite_date', 'event_phone_invite_over', 'event_phone_invites_purge'))
  || '/' || (select count(*) from cron.job where jobname = 'event-invites-phone-purge')
  || '/' || (to_regclass('private.event_phone_guests') is not null)::int
  || '/' || (select pg_get_expr(polqual, polrelid) like '%invited_by%' from pg_policy
             where polrelid = 'public.event_phone_invites'::regclass and polname = 'voir les numéros invités')
  || '/' || (select count(*) from pg_trigger where tgname in ('group_invites_phone_claim', 'group_invites_of_account'))
  || '/' || (select count(*) from cron.job where jobname = 'group-invites-phone-purge')"""
MD5 = """md5(pg_get_functiondef('private.invited_by_phone(uuid,uuid)'::regprocedure)) || '/'
  || md5(pg_get_functiondef('private.invited_in_person(uuid,uuid)'::regprocedure)) || '/'
  || (select replace(pg_get_expr(polqual, polrelid), 'public.', '') from pg_policy
      where polrelid = 'public.event_phone_invites'::regclass and polname = 'voir les numéros invités')"""


def user(uid: str, phone: str | None) -> str:
    number = f"'{phone}'" if phone else 'null'
    return f"('{uid}', '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', {number}, now(), now())"


def as_user(who: str) -> str:
    return (f"execute 'reset role'; perform set_config('request.jwt.claims', json_build_object('sub', {who}, "
            f"'role', 'authenticated')::text, true); execute 'set local role authenticated';")


def scenario() -> dict:
    events = ',\n  '.join(f"('{E[k]}', 'QA numéro {k}', {WHO[c]}, '{st}', '{dm}', {when}, 'invited', {notify}, "
                          f"{f'{chr(39)}{s}{chr(39)}' if s else 'null'})"
                          for k, (c, st, dm, when, notify, s) in EVENTS.items())
    phones = ',\n  '.join(f"('{E[k]}', '{n}', {WHO[w]}, {at})" for k, n, w, at in PHONES)
    rows = sql(f"""
begin;
{MIG_E}
create temp table _r (k text, v text) on commit drop;
create temp table _e (k text, id uuid) on commit drop;
insert into _e values {', '.join(f"('{k}', '{v}')" for k, v in E.items())};
create temp table _t on commit drop as select (date_trunc('day', now() at time zone 'Europe/Zurich') at time zone 'Europe/Zurich') t0;
create temp table _a on commit drop as select (select id from public.profiles where phone = '{N6}') o,
  (select id from public.profiles where phone = '{N7}') a7, (select id from public.profiles where phone = '{N9}') a9;
do $$ begin
  if exists (select 1 from _a where o is null or a7 is null or a9 is null) then raise exception 'comptes de test introuvables'; end if;
end $$;
set local session_replication_role = replica;
update auth.users set phone = null where id in (select a7 from _a union select a9 from _a);
update public.profiles set phone = null where id in (select a7 from _a union select a9 from _a);
insert into auth.users (id, instance_id, aud, role, phone, created_at, updated_at) values {user(F, None)}, {user(D, None)};
insert into public.profiles (id, display_name, role, status) values ('{F}', 'QA Num Orga', 'organizer', 'active'),
  ('{D}', 'QA Num Co', 'organizer', 'active');
insert into public.event_series (id, frequency, anchor, created_by, stopped_at) values
  ('{S}', 'weekly', now()::timestamp, '{F}', null), ('{S2}', 'weekly', now()::timestamp, '{F}', now());
insert into public.events (id, title, created_by, status, date_mode, starts_at, ends_at, visibility, notify_on_publish, series_id) values
  {events};
insert into public.event_organizers (event_id, user_id) values ('{E['e01']}', '{D}'), ('{E['e11']}', (select o from _a));
insert into public.direct_blocks (user_id, blocked_id) values ((select a9 from _a), (select o from _a));
set local session_replication_role = origin;
insert into public.event_phone_invites (event_id, phone, invited_by, created_at) values
  {phones};
insert into public.event_phone_invites (event_id, phone, invited_by) values ('{E['e08']}', '{N7}', (select o from _a));
insert into _r select 'start', {ROWS};
insert into _r select 'dates', jsonb_build_object(
  'series', (select created_at from public.event_phone_invites where event_id = '{E['e08']}')
            = (select created_at from public.event_phone_invites where event_id = '{E['e05']}'),
  'not_future', (select created_at from public.event_phone_invites where event_id = '{E['e09']}') = now())::text;
delete from auth.users where id = '{D}';
insert into _r select 'inviter_gone', {ROWS};
insert into _r select 'purged', private.event_phone_invites_purge()::text;
insert into _r select 'after', {ROWS};
insert into _r select 'guests', (select coalesce(jsonb_agg(_e.k || ':' || (g.user_id = (select o from _a))::text), '[]')
  from private.event_phone_guests g join _e on _e.id = g.event_id);
insert into _r select 'access', jsonb_build_object(
  'e10_phone', private.invited_by_phone('{E['e10']}', (select o from _a)),
  'e10_person', private.invited_in_person('{E['e10']}', (select o from _a)),
  'e11_phone', private.invited_by_phone('{E['e11']}', (select o from _a)),
  'visible_invites', (select count(*) from public.event_invites
                      where user_id = (select o from _a) and event_id in ('{E['e10']}', '{E['e11']}')))::text;
insert into _r select 'purged_again', private.event_phone_invites_purge()::text;
do $rls$ declare vo uuid := (select _a.o from _a); n_o int; n_f int; begin
  {as_user('vo')}
  select count(*) into n_o from public.event_phone_invites where event_id = '{E['e11']}';
  {as_user(f"'{F}'::uuid")}
  select count(*) into n_f from public.event_phone_invites where event_id = '{E['e11']}';
  execute 'reset role'; perform set_config('request.jwt.claims', '', true);
  insert into _r values ('rls', n_o || '/' || n_f);
end $rls$;
insert into auth.users (id, instance_id, aud, role, phone, created_at, updated_at) values {user(NEW, N7)};
insert into _r select 'signed_up', {ROWS};
insert into _r select 'new_invites', (select coalesce(jsonb_agg(_e.k || ':' || (i.invited_by = (select o from _a))::text
  order by _e.k), '[]') from public.event_invites i join _e on _e.id = i.event_id where i.user_id = '{NEW}');
insert into _r select 'new_notes', (select coalesce(jsonb_agg(_e.k || ':' || n.c order by _e.k), '[]') from
  (select event_id, count(*) c from public.notifications where user_id = '{NEW}' and kind = 'private_invite' group by event_id) n
  join _e on _e.id = n.event_id);
delete from auth.users where id = '{NEW}';
insert into public.event_phone_invites (event_id, phone, invited_by, created_at) values
  ('{E['e01']}', '{N7}', (select o from _a), now() - interval '1 minute');
create or replace function private.event_phone_invites_take(uid uuid, number text, before timestamptz default 'infinity')
returns void language plpgsql security definer set search_path = '' as $$ begin raise exception 'panne simulée'; end $$;
insert into auth.users (id, instance_id, aud, role, phone, created_at, updated_at) values {user(NEW2, N7)};
insert into _r select 'failed_claim_profile', (select count(*) from public.profiles where id = '{NEW2}')::text;
insert into _r select 'failed_claim_rows', {ROWS};
{MIG_E}
insert into _r select 'resumed_rows', {ROWS};
insert into _r select 'resumed_invites', (select coalesce(jsonb_agg(_e.k order by _e.k), '[]') from public.event_invites i
  join _e on _e.id = i.event_id where i.user_id = '{NEW2}');
insert into public.event_phone_invites (event_id, phone, invited_by) values
  ('{E['e01']}', '{N9}', (select o from _a)), ('{E['e11']}', '{N9}', '{F}');
update public.profiles set phone = '{N9}' where id = (select a9 from _a);
insert into _r select 'changed', {ROWS};
insert into _r select 'a9_invites', (select coalesce(jsonb_agg(_e.k order by _e.k), '[]') from public.event_invites i
  join _e on _e.id = i.event_id where i.user_id = (select a9 from _a));
insert into _r select 'present', {MINE};
{BARE(ROLLBACK)}
insert into _r select 'rolled_back', {MINE};
insert into _r select 'md5', {MD5};
insert into _r select 'kept_by_rollback', (select count(*) from public.event_invites
  where event_id = '{E['e10']}' and user_id = (select o from _a))::text;
{BARE(APPLY)}
insert into _r select 'applied', {MINE};
{MIG_G}
{MIG_E}
{MIG_G}
{MIG_E}
insert into _r select 'replayed', {MINE};
select * from _r;
rollback;
""")
    return {r['k']: r['v'] for r in rows}


@LIVE
def test_event_phone_numbers_are_claimed_at_sign_up_purged_and_never_reveal_an_account():
    got = scenario()
    rows = lambda k: json.loads(got[k])  # noqa: E731
    assert len(rows('start')) == 16 and json.loads(got['dates']) == {'series': True, 'not_future': True}, got
    assert 'e01:9' not in rows('inviter_gone') and len(rows('inviter_gone')) == 15, got  # parti avec le compte de D
    # Lendemain (e02, e10), 90 jours (e06:9), annulé (e04, e12 série arrêtée), inviteur inconnu (e07:9) : effacés.
    assert got['purged'] == '7' and got['purged_again'] == '0', got
    assert rows('after') == ['e01:7', 'e03:7', 'e05:7', 'e06:7', 'e07:7', 'e08:7', 'e09:7', 'e11:6'], got
    # Le compte qui avait déjà le numéro 6 garde e10 sans numéro, jamais visible dans event_invites.
    assert rows('guests') == ['e10:true'], got
    assert json.loads(got['access']) == {'e10_phone': True, 'e10_person': True, 'e11_phone': True, 'visible_invites': 0}, got
    assert got['rls'] == '0/1', got  # co-organisateur : rien ; qui l'a saisi : son numéro
    # Inscription avec le numéro 7 : toutes ses invitations passent sur le compte, une notification par événement à venir.
    assert rows('signed_up') == ['e11:6'], got
    assert rows('new_invites') == [f'{k}:true' for k in ('e01', 'e03', 'e05', 'e06', 'e07', 'e08', 'e09')], got
    assert rows('new_notes') == ['e01:1', 'e06:1', 'e08:1'], got
    # Passage sur le compte en panne : l'inscription passe quand même, la purge de l'heure le refait.
    assert got['failed_claim_profile'] == '1' and rows('failed_claim_rows') == ['e01:7', 'e11:6'], got
    assert rows('resumed_rows') == ['e11:6'] and rows('resumed_invites') == ['e01'], got
    # Numéro changé vers le 9 : rien de e01 (en blocage avec l'organisateur), e11 sur le compte ; numéros effacés.
    assert rows('changed') == ['e11:6'] and rows('a9_invites') == ['e11'], got
    assert got['present'] == '3/6/1/1/true/2/1' and got['rolled_back'] == '0/0/0/0/false/0/0', got
    assert got['md5'] == f'{MD5_PROD[0]}/{MD5_PROD[1]}/(is_admin() OR is_organizer(event_id))', got
    assert got['kept_by_rollback'] == '1', got  # le retour arrière garde l'événement au compte (event_invites)
    assert got['applied'] == got['replayed'] == '3/6/1/1/true/2/1', got


def test_prod_file_22_carries_both_migrations_with_their_guard_and_rollback():
    """Fichier prod 22 fusionné (groupes + événements) : corps des deux migrations à l'identique, garde-fou avant, retour
    arrière qui remet les définitions d'origine ; la checklist garde 22 fichiers, le 22e avant la démo."""
    assert MIG_G.strip() in APPLY and MIG_E.strip() in APPLY
    assert APPLY.index('$guard$') < APPLY.index(MIG_G.strip()) < APPLY.index(MIG_E.strip())
    assert all(m in APPLY for m in MD5_PROD)
    for version, name in (('20261216120000', 'invitations_numero_purge'), ('20261223100000', 'evenements_numero_purge')):
        assert f"values ('{version}', '{name}') on conflict do nothing;" in APPLY
        assert f"delete from supabase_migrations.schema_migrations where version = '{version}';" in ROLLBACK
    origin = (ROOT / 'supabase/migrations/20261025160000_vip_group_and_audiences.sql').read_text()
    announce = (ROOT / 'supabase/migrations/20261106220000_annonces_groupe.sql').read_text()
    for source, fn in ((origin, 'invited_by_phone'), (announce, 'invited_in_person')):
        block = re.search(rf'create or replace function private\.{fn}\(.*?\n\$\$;', source, re.S).group(0)
        assert block in ROLLBACK, fn
    assert 'using (public.is_admin() or public.is_organizer(event_id));' in ROLLBACK
    step = CHECKLIST.split('2. Maintenance ON', 1)[1].split('3. Fusion', 1)[0]
    assert '**22 fichiers**' in step and step.index(PROD.name) < step.index('2026-12-15-demo-redate-apply.sql')
    assert '22. `2026-12-16-invitations-numero-purge` (20261216120000)' in CHECKLIST
    entry = CHECKLIST.split('22. `2026-12-16-invitations-numero-purge`', 1)[1].split('- [ ]', 1)[0]
    assert '20261223100000' in entry and 'event-invites-phone-purge' in entry and 'test_evenements_numero_purge_live.py' in entry

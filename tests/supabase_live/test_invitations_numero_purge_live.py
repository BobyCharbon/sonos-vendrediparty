"""« Inviter le numéro » (migration 20261216120000, contrôle Apple du 16.12, 5.1.1(i)) sur la VRAIE base de TEST (jamais
la prod) : le numéro d'une personne sans compte n'est plus gardé sans limite. Inscription avec ce numéro → l'invitation
passe sur le compte, numéro effacé ; numéro de compte changé → idem (ou ligne effacée si déjà invité / déjà membre) ;
groupe supprimé → effacée ; auteur qui supprime son compte → ses invitations par numéro effacées ; purge de l'heure :
invitation close, plus de 90 jours, numéro inscrit avant le déclencheur ; une invitation récente reste. Retour arrière
essayé (déclencheurs, fonctions et tâche pg_cron retirés), puis migration rejouée deux fois. Comptes et numéros FICTIFS,
créés dans une transaction annulée (aucune connexion, aucun SMS, aucun compte réel touché).
Lancement : SUPABASE_LIVE_TESTS=1 python -m pytest tests/supabase_live/test_invitations_numero_purge_live.py -q"""
import json
import pathlib
import re

from tests.supabase_live.test_member_admin_live import pytestmark  # noqa: F401
from tests.supabase_live.test_rsvp_digest_live import sql

ROOT = pathlib.Path(__file__).parents[2]
MIGRATION = (ROOT / 'supabase/migrations/20261216120000_invitations_numero_purge.sql').read_text()
ROLLBACK = re.sub(r'(?m)^(begin|commit);$', '',
                  (ROOT / 'supabase/prod/2026-12-16-invitations-numero-purge-rollback.sql').read_text())
O, D, X, Y, Z = (f"00000000-0000-4000-8000-00000000162{n}" for n in range(1, 6))
NEW = "00000000-0000-4000-8000-000000001629"
G, H = "00000000-0000-4000-8000-000000001631", "00000000-0000-4000-8000-000000001632"
P = {n: f"417999916{n:02d}" for n in range(1, 10)}  # numéros fictifs, jamais connectés
PRESENT = """(select count(*) from pg_trigger where tgname in ('group_invites_phone_claim', 'group_invites_of_account'))
  || '/' || (select count(*) from pg_proc where proname in ('group_invites_phone_take', 'group_invites_phone_claim',
             'group_invites_of_account', 'group_invites_phone_purge'))
  || '/' || (select count(*) from cron.job where jobname = 'group-invites-phone-purge')"""
ROWS = """(select coalesce(jsonb_agg(jsonb_build_object('g', group_id, 'u', user_id, 'p', phone, 's', status)
          order by group_id, phone, user_id), '[]') from private.group_invitations where group_id in ('{G}', '{H}'))"""


def user(uid: str, phone: str) -> str:
    return (f"('{uid}', '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', '{phone}', now(), now())")


def test_phone_invitations_are_claimed_at_sign_up_and_purged_then_rollback_and_replay():
    rows_sql = ROWS.format(G=G, H=H)
    rows = sql(f"""
begin;
create temp table _r (k text, v text) on commit drop;
insert into auth.users (id, instance_id, aud, role, phone, created_at, updated_at) values
  {user(O, '41799991611')}, {user(D, '41799991612')}, {user(X, '41799991613')}, {user(Y, '41799991614')};
set local session_replication_role = replica;
insert into auth.users (id, instance_id, aud, role, phone, created_at, updated_at) values {user(Z, P[9])};
insert into public.profiles (id, phone, display_name, status) values ('{Z}', '{P[9]}', 'Inscrit avant', 'active');
insert into public.member_groups (id, name, created_by) values ('{G}', 'Groupe numéros', '{O}'), ('{H}', 'Groupe supprimé', '{O}');
insert into public.member_group_members (group_id, user_id) values ('{G}', '{O}'), ('{G}', '{Y}');
insert into private.group_invitations (group_id, user_id, phone, invited_by, status, created_at) values
  ('{G}', null, '{P[1]}', '{O}', 'pending', now()),
  ('{G}', null, '{P[2]}', '{O}', 'pending', now() - interval '91 days'),
  ('{G}', null, '{P[3]}', '{O}', 'declined', now()),
  ('{H}', null, '{P[4]}', '{O}', 'pending', now()),
  ('{G}', null, '{P[5]}', '{D}', 'pending', now()),
  ('{G}', null, '{P[6]}', '{O}', 'pending', now() - interval '89 days'),
  ('{G}', null, '{P[7]}', '{O}', 'pending', now()),
  ('{G}', '{X}', null, '{O}', 'pending', now()),
  ('{G}', null, '{P[8]}', '{O}', 'pending', now()),
  ('{G}', null, '{P[9]}', '{O}', 'pending', now());
set local session_replication_role = origin;
insert into _r select 'start', {rows_sql};
insert into auth.users (id, instance_id, aud, role, phone, created_at, updated_at) values {user(NEW, P[1])};
insert into _r select 'signed_up', {rows_sql};
update public.profiles set phone = '{P[7]}' where id = '{X}';
update public.profiles set phone = '{P[8]}' where id = '{Y}';
delete from public.member_groups where id = '{H}';
delete from auth.users where id = '{D}';
insert into _r select 'before_purge', {rows_sql};
insert into _r select 'purged', private.group_invites_phone_purge()::text;
insert into _r select 'after', {rows_sql};
insert into _r select 'purged_again', private.group_invites_phone_purge()::text;
insert into _r select 'present', {PRESENT};
{ROLLBACK}
insert into _r select 'after_rollback', {PRESENT};
{MIGRATION}
{MIGRATION}
insert into _r select 'replayed', {PRESENT};
insert into _r select 'replayed_rows', {rows_sql};
select * from _r;
rollback;
""")
    got = {r["k"]: r["v"] for r in rows}
    phones = lambda k: sorted(r["p"] for r in json.loads(got[k]) if r["p"])  # noqa: E731
    signed = json.loads(got["signed_up"])
    # Inscription : la ligne de P1 passe sur le nouveau compte, son numéro n'est plus nulle part.
    assert {"g": G, "u": NEW, "p": None, "s": "pending"} in signed and P[1] not in phones("signed_up"), got
    before = phones("before_purge")
    # Numéro changé : déjà invité (X) ou déjà membre (Y) → ligne au numéro effacée ; groupe supprimé ; auteur parti.
    assert not {P[7], P[8], P[4], P[5]} & set(before), got
    assert [r for r in json.loads(got["before_purge"]) if r["u"] == X] == [{"g": G, "u": X, "p": None, "s": "pending"}], got
    # Purge : 91 jours et « declined » effacés ; P9 (inscrit avant le déclencheur) passe sur son compte ; P6 (89 jours) reste.
    assert phones("after") == [P[6]] and got["purged"] == "2" and got["purged_again"] == "0", got
    assert {"g": G, "u": Z, "p": None, "s": "pending"} in json.loads(got["after"]), got
    assert got["present"] == "2/4/1" and got["after_rollback"] == "0/0/0" and got["replayed"] == "2/4/1", got
    assert phones("replayed_rows") == [P[6]], got

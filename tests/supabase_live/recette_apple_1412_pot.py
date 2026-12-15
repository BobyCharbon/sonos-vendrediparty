"""Données de la recette RÉELLE du 15.12.2026 (point 3, Pot commun dans l'app App Store), base de TEST seulement :
`prepare` crée le pot « Pot recette 1512 » (créé par Vera, bot vip2 ; Victor, bot vip1 = l'iPhone, ajouté par la base comme
un « Présent » : ses moyens de paiement cachés), une dépense de Vera et une de Victor (créée par lui), puis retire
l'acceptation des CGU de Victor (la feuille doit s'ouvrir avant sa première dépense dans l'app) ; `check` lit ce que Vera
voit des moyens de paiement de Victor ; `cleanup` efface le pot et remet CGU et moyens de paiement d'avant.
Lancement : SUPABASE_LIVE_TESTS=1 python -m tests.supabase_live.recette_apple_1412_pot prepare|check|cleanup <fichier d'état>
Puis RecetteApple1412UITests (ios/PartyUITests) avec TEST_RUNNER_RECETTE_PHONE=0790000105."""
import json
import sys
from pathlib import Path

import httpx

from app import accounts as accounts_mod, group_admin as ga, tricount as tcmod
from tests.supabase_live.test_member_admin_live import KEY_FILE, TEST_URL, Session
from tests.supabase_live.test_rsvp_digest_live import sql

X_PHONE, Y_PHONE = '41790000105', '41790000106'  # bots vip1 (l'iPhone) et vip2 : jamais les comptes des autres recettes
POT, OTHER, MINE = 'Pot recette 1512', 'Courses de Vera', 'Essence de Victor'


def q(v):
    return 'null' if v is None else "'" + str(v).replace("'", "''") + "'"


def relay():
    for mod in (accounts_mod, ga, tcmod):
        setattr(mod, 'SUPABASE_URL', TEST_URL)
    accounts_mod.SUPABASE_ANON_KEY = KEY_FILE.read_text().strip()
    return tcmod.Tricount(ga.GroupAdmin(accounts_mod.Accounts(b'secret', httpx.Client(timeout=30))), lambda: 'https://x')


def token(s: Session) -> str:
    return s.headers['Authorization'].removeprefix('Bearer ')


def uid_of(phone: str) -> str:
    return sql(f"select id::text from auth.users where phone = '{phone}'")[0]['id']


def prepare(state: Path):
    x = uid_of(X_PHONE)
    y = Session(Y_PHONE)
    saved = json.loads(state.read_text()) if state.exists() else {  # relance : l'état d'avant la 1re préparation reste
        'x': x, 'y': y.uid,
        'pay': {u: sql(f"select iban, holder, links, note from public.tc_payment where user_id = '{u}'") for u in (x, y.uid)},
        'terms': sql(f"select version, accepted_at from public.terms_acceptances where user_id = '{x}'")}
    state.write_text(json.dumps(saved))
    terms = y.rpc('my_terms').json()
    if not terms.get('accepted'):
        y.rpc('accept_terms', p_version=terms['version'])
    r = relay()
    r.set_payment(token(y), 'CH56 0483 5012 3456 7800 9', 'Vera Test', {}, '')
    sql(f"delete from public.tc_payment where user_id = '{x}'")
    sql(f"insert into public.tc_payment (user_id, iban, holder, links, note) values ('{x}', 'CH9300762011623852957', 'Victor Test', '{{}}'::jsonb, '')")
    g = r.create(token(y), POT, '🧾', 'CHF', 'Vera')
    saved['pot'] = g['id']
    state.write_text(json.dumps(saved))
    sql(f"insert into public.tc_members (group_id, user_id, name) values ('{g['id']}', '{x}', 'Victor')")  # comme tc_event_sync
    members = {m['name']: m['id'] for m in r.state(token(y), g['id'])['members']}
    both = [{'member_id': members['Vera']}, {'member_id': members['Victor']}]
    r.save_expense(token(y), g['id'], {'title': OTHER, 'amount_cents': 6000, 'paid_by': members['Vera'], 'shares': both})
    # La dépense de Victor, créée par lui (created_by) : enregistrée avec son identité, dans la base, avant le retrait des CGU.
    exp = json.dumps({'kind': 'expense', 'title': MINE, 'amount_cents': 2000, 'currency': 'CHF', 'rate': 1, 'paid_by': members['Victor'],
                      'category': 'transport', 'note': '', 'split_mode': 'equal',
                      'shares': [{'member_id': s['member_id'], 'weight': 1} for s in both]}).replace("'", "''")
    sql(f"""begin; select set_config('request.jwt.claims', '{{"sub": "{x}", "role": "authenticated"}}', true);
            select public.tc_save_expense('{g['id']}'::uuid, '{exp}'::jsonb); commit;""")
    seen = {m['name']: m for m in r.state(token(y), g['id'])['members']}
    print(json.dumps({'pot': g['id'], 'victor_visible_par_vera': seen['Victor']['payment'] is not None,
                      'depenses': [e['title'] for e in r.state(token(y), g['id'])['expenses']]}))
    sql(f"delete from public.terms_acceptances where user_id = '{x}'")


def check(state: Path):
    saved = json.loads(state.read_text())
    y = Session(Y_PHONE)
    seen = {m['name']: m for m in relay().state(token(y), saved['pot'])['members']}
    accepted = sql(f"select count(*)::int n from public.terms_acceptances where user_id = '{saved['x']}'")[0]['n']
    print(json.dumps({'victor_show_payment': seen['Victor']['show_payment'], 'victor_visible_par_vera': seen['Victor']['payment'] is not None,
                      'cgu_victor_acceptees': accepted,
                      'depenses': [e['title'] for e in relay().state(token(y), saved['pot'])['expenses']]}))


def cleanup(state: Path):
    saved = json.loads(state.read_text())
    if g := saved.get('pot'):  # parts, dépenses, membres puis pot (tc_shares → tc_members n'est pas en cascade)
        sql(f"delete from public.tc_shares where expense_id in (select id from public.tc_expenses where group_id = '{g}')")
        sql(f"delete from public.tc_expenses where group_id = '{g}'")
        sql(f"delete from public.tc_members where group_id = '{g}'")
        sql(f"delete from public.tc_groups where id = '{g}'")
    for uid, rows in saved['pay'].items():
        sql(f"delete from public.tc_payment where user_id = '{uid}'")
        for p in rows:
            sql("insert into public.tc_payment (user_id, iban, holder, links, note) values "
                f"('{uid}', {q(p['iban'])}, {q(p['holder'])}, '{json.dumps(p['links'] or {})}'::jsonb, {q(p['note'])})")
    for row in saved['terms']:
        sql(f"insert into public.terms_acceptances (user_id, version, accepted_at) values "
            f"('{saved['x']}', '{row['version']}', '{row['accepted_at']}') on conflict do nothing")
    print('nettoyé')


if __name__ == '__main__':
    {'prepare': prepare, 'check': check, 'cleanup': cleanup}[sys.argv[1]](Path(sys.argv[2]))

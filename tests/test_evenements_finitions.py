"""Finitions des Événements (contrôle Apple du 16.12.2026, migration 20261216100000) : migration rejouable, fichiers de
prod (apply = garde + corps de la migration, retour arrière = définitions de la prod du 16.12, sans texte de message ni
de notification), 20e fichier de la checklist avant la démo, une seule demande de message dans la cloche de la démo.
Test réel : supabase_live/test_evenements_finitions_live.py."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
MIG = (ROOT / 'supabase/migrations/20261216100000_evenements_finitions.sql').read_text()
APPLY = (ROOT / 'supabase/prod/2026-12-16-evenements-finitions-apply.sql').read_text()
ROLLBACK = (ROOT / 'supabase/prod/2026-12-16-evenements-finitions-rollback.sql').read_text()
REDATE = (ROOT / 'supabase/prod/2026-12-15-demo-redate-apply.sql').read_text()
REDATE_BACK = (ROOT / 'supabase/prod/2026-12-15-demo-redate-rollback.sql').read_text()
CHECKLIST = (ROOT / 'docs/app-store/checklist-envoi.md').read_text()


def test_the_migration_fixes_the_three_findings_and_is_replayable():
    assert 'can_see_event(p.event_id)' in MIG and 'not p.results_after_vote' in MIG  # « résultats après le vote » gardé
    assert MIG.count('when private.shows_name(p.id)') == 2  # carte du groupe et bandeau
    assert 'before insert or update of location_name, location_address, payment_info on public.events' in MIG
    assert "private.event_text_verdict(new.location_address, 'l''adresse')" in MIG
    assert "private.event_text_verdict(new.payment_info, 'la précision du prix')" in MIG
    assert MIG.count('is distinct from old.') == 3  # seulement une colonne qui change : un ancien événement reste modifiable
    assert 'drop trigger if exists events_place_moderation' in MIG
    assert not re.search(r'\bdrop (table|column|function)\b|\bupdate public\.|\bdelete from\b', MIG, re.IGNORECASE)


def test_prod_files_wrap_the_migration_and_restore_the_prod_definitions():
    assert MIG.strip() in APPLY and APPLY.count('begin;') == 1 and APPLY.rstrip().endswith('commit;')
    assert "values ('20261216100000', 'evenements_finitions')" in APPLY
    assert APPLY.index('$guard$') < APPLY.index(MIG.strip())  # md5 de la prod du 16.12 contrôlés avant tout changement
    assert "delete from supabase_migrations.schema_migrations where version = '20261216100000'" in ROLLBACK
    assert 'before insert or update of location_name on public.events' in ROLLBACK
    assert 'and is_active() and exists' in ROLLBACK and '(20261216100000)' not in ROLLBACK.split('begin;', 1)[1]
    for text in (APPLY, ROLLBACK):
        assert 'public.notifications' not in text and 'group_messages' not in text


def test_the_checklist_puts_the_20th_file_before_the_demo_and_checks_apples_cdn():
    assert '20. `2026-12-16-evenements-finitions` (20261216100000)' in CHECKLIST
    step = CHECKLIST.split('2. Maintenance ON', 1)[1].split('3. Fusion', 1)[0]
    assert '**22 fichiers**' in step  # 21 et 22 : filtre des menaces, purge des numéros invités (16.12)
    assert step.index('2026-12-16-evenements-finitions') < step.index('2026-12-15-demo-redate-apply.sql')
    assert 'https://app-site-association.cdn-apple.com/a/v1/party.bobycharbon.ch' in CHECKLIST
    for path in ('/events/terms*', '/events/privacy*', '/support*'):
        assert f'`{path}`' in CHECKLIST


def test_the_demo_leaves_a_single_message_request_in_apple_tests_bell():
    # Même règle que chat_requests_tick (type et conversation, jamais le texte), vérifiée à la fin du fichier.
    assert "n.kind = 'message_request'" in REDATE and "d.id::text = n.data ->> 'chat_id'" in REDATE
    assert "kind = 'message_request') <> 1" in REDATE and "data ->> 'chat_id' = c::text" in REDATE
    assert 'insert into public.notifications' not in REDATE_BACK


def test_the_three_demo_group_messages_follow_each_other_a_second_apart():
    # Contrôle du 23.12 : même heure (group_messages_guard pose now()), ordre d'affichage non garanti. Ancré sur l'heure de
    # « Salut » (rejouable : jamais created_at = created_at + …) ; « Appui long » retrouvé sans son texte.
    assert "t0 := (select created_at from public.group_messages where id = salut and group_id = g);" in REDATE
    assert "set created_at = t0 + case when id = reponds then interval '1 second' else interval '2 seconds' end" in REDATE
    assert 'created_at = created_at' not in REDATE and 'Appui long sur' not in REDATE
    # Vérifié à la fin, sinon rien n'est fait ; le retour arrière leur rend l'heure de « Salut », sans texte de message.
    assert REDATE.index('t0 :=') < REDATE.index("is distinct from 'Salut > Réponds > Appui long'") < REDATE.index('end $$;')
    assert 'set created_at = s.created_at' in REDATE_BACK and 'Appui long sur' not in REDATE_BACK

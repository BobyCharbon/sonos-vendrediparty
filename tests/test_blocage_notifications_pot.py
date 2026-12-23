"""Fichiers du lot 14 (migration 20261127150000) : le fichier prod reprend la migration à l'identique, le retour arrière la
retire sans recopier aucun texte de message ni de notification, la checklist l'ordonne ; le serveur et l'iPhone
connaissent les deux nouveaux types de signalement."""
import pathlib

from app.moderation_api import KINDS

ROOT = pathlib.Path(__file__).parents[1]
MIG = (ROOT / 'supabase/migrations/20261127150000_blocage_notifications_pot.sql').read_text()
APPLY = (ROOT / 'supabase/prod/2026-11-27-blocage-notifications-pot-apply.sql').read_text()
ROLLBACK = (ROOT / 'supabase/prod/2026-11-27-blocage-notifications-pot-rollback.sql').read_text()


def test_the_prod_file_is_the_migration_and_records_it():
    assert MIG in APPLY
    assert APPLY.lstrip().startswith('--') and 'begin;' in APPLY and APPLY.rstrip().endswith('commit;')
    assert "values ('20261127150000', 'blocage_notifications_pot')" in APPLY


def test_every_anchor_is_checked_before_any_change_and_cron_is_covered():
    assert MIG.index('defs := defs || def;') < MIG.index('execute defs[i];')
    assert MIG.index("ancre pet_word introuvable") < MIG.index('execute defs[i];')
    assert 'ev.created_by' in MIG and 'new.user_id' in MIG  # jamais auth.uid() pour l'événement


def test_the_rollback_removes_it_without_any_notification_text():
    assert "delete from supabase_migrations.schema_migrations where version = '20261127150000'" in ROLLBACK
    assert 'queue_notification' not in ROLLBACK and 'insert into public.notifications' not in ROLLBACK


def test_the_pot_rollbacks_of_the_26th_refuse_existing_reports_like_this_one():
    """Contrôle du 23.12 : comme ce retour arrière, ceux du 26.11 refusent, avant tout changement, s'il existe déjà des
    signalements du type qu'ils retirent de la contrainte ; jamais effacés en silence."""
    for name, kind in (('2026-11-26-pot-cgu-signaler', 'tc_expense'), ('2026-11-26-pot-paiement-geste', 'group')):
        text = (ROOT / f'supabase/prod/{name}-rollback.sql').read_text()
        body = text.split('begin;', 1)[1]
        guard = f"if exists (select 1 from public.content_reports where target_kind = '{kind}') then"
        assert f"{guard}\n    raise exception 'signalements {kind} présents : rien n''est modifié';" in body, name
        assert body.index(guard) < body.index('execute') < body.index('drop constraint content_reports_target_kind_check'), name
        assert 'delete from public.content_reports' not in text, name


def test_the_checklist_lists_it_fourteenth():
    text = (ROOT / 'docs/app-store/checklist-envoi.md').read_text()
    assert text.index('13. `2026-11-27-blocage-pot-commun`') < text.index('14. `2026-11-27-blocage-notifications-pot`')


def test_server_and_iphone_know_the_new_report_kinds():
    assert {'tc_group', 'tc_member'} <= set(KINDS)
    swift = (ROOT / 'ios/Party/Settings/Moderation/ModerationModels.swift').read_text()
    assert 'tcGroup = "tc_group"' in swift and 'tcMember = "tc_member"' in swift
    pot = (ROOT / 'ios/Party/Tricount/TricountGroupView.swift').read_text()
    assert 'Signaler le nom du pot' in pot and 'Signaler ce prénom' in pot

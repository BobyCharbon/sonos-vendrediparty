-- Retour arrière de 2026-12-16-invitations-numero-purge-apply.sql (20261216120000) : retire les deux déclencheurs
-- (public.profiles, auth.users), les quatre fonctions et la tâche pg_cron « group-invites-phone-purge ». Aucune fonction
-- existante n'avait été touchée : rien d'autre à remettre. Ne remet AUCUN numéro effacé ni aucune invitation passée sur un
-- compte (définitif, voulu). Rejouable.
begin;
drop trigger if exists group_invites_phone_claim on public.profiles;
drop trigger if exists group_invites_of_account on auth.users;
select cron.unschedule('group-invites-phone-purge') where exists (select 1 from cron.job where jobname = 'group-invites-phone-purge');
drop function if exists private.group_invites_phone_purge();
drop function if exists private.group_invites_phone_claim();
drop function if exists private.group_invites_of_account();
drop function if exists private.group_invites_phone_take(uuid, text);
delete from supabase_migrations.schema_migrations where version = '20261216120000';
commit;

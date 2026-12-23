-- Retour arrière de 2026-12-16-invitations-numero-purge-apply.sql (20261216120000 groupes, 20261223100000 événements).
-- Événements : private.invited_by_phone, private.invited_in_person et la règle « voir les numéros invités » d'origine (md5
-- de la prod du 23.12 retrouvés à l'octet) ; les comptes gardés sans numéro (private.event_phone_guests) passent dans
-- event_invites pour garder l'événement (l'organisateur les voit alors parmi les invités) ; trois déclencheurs, six
-- fonctions, la table et la tâche pg_cron « event-invites-phone-purge » retirés. Groupes : les deux déclencheurs
-- (public.profiles, auth.users), les quatre fonctions et la tâche pg_cron « group-invites-phone-purge » retirés ; aucune
-- fonction existante n'y avait été touchée. Ne remet AUCUN numéro effacé ni aucune invitation passée sur un compte
-- (définitif, voulu). Rejouable.
begin;
do $back$
begin
  if to_regclass('private.event_phone_guests') is not null then
    insert into public.event_invites (event_id, user_id)
      select event_id, user_id from private.event_phone_guests on conflict do nothing;
  end if;
end $back$;
create or replace function private.invited_by_phone(e uuid, uid uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.event_phone_invites pi join public.profiles p on p.phone = pi.phone
                 where pi.event_id = e and p.id = uid);
$$;
create or replace function private.invited_in_person(e uuid, u uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.event_invites i where i.event_id = e and i.user_id = u and not i.via_group)
      or exists (select 1 from public.event_phone_invites pi join public.profiles p on p.phone = pi.phone
                 where pi.event_id = e and p.id = u);
$$;
drop policy if exists "voir les numéros invités" on public.event_phone_invites;
create policy "voir les numéros invités" on public.event_phone_invites for select to authenticated
  using (public.is_admin() or public.is_organizer(event_id));
drop trigger if exists event_phone_invites_claim on public.profiles;
drop trigger if exists event_phone_invites_of_account on auth.users;
drop trigger if exists event_phone_invites_date on public.event_phone_invites;
select cron.unschedule('event-invites-phone-purge') where exists (select 1 from cron.job where jobname = 'event-invites-phone-purge');
drop function if exists private.event_phone_invites_purge();
drop function if exists private.event_phone_invite_over(public.event_phone_invites, public.events);
drop function if exists private.event_phone_invite_date();
drop function if exists private.event_phone_invites_of_account();
drop function if exists private.event_phone_invites_claim();
drop function if exists private.event_phone_invites_take(uuid, text, timestamptz);
drop table if exists private.event_phone_guests;
delete from supabase_migrations.schema_migrations where version = '20261223100000';
drop trigger if exists group_invites_phone_claim on public.profiles;
drop trigger if exists group_invites_of_account on auth.users;
select cron.unschedule('group-invites-phone-purge') where exists (select 1 from cron.job where jobname = 'group-invites-phone-purge');
drop function if exists private.group_invites_phone_purge();
drop function if exists private.group_invites_phone_claim();
drop function if exists private.group_invites_of_account();
drop function if exists private.group_invites_phone_take(uuid, text);
delete from supabase_migrations.schema_migrations where version = '20261216120000';
commit;

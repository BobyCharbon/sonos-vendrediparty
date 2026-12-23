-- PROD, numéros des personnes SANS compte invitées par leur numéro (contrôle Apple du 16.12.2026, 5.1.1(i) ; RGPD art.
-- 5-1-e et 14) : GROUPES, « Inviter le numéro » (20261216120000, 16.12) et ÉVÉNEMENTS, « Inviter par numéro »
-- (20261223100000, 23.12), même règle : le numéro passe sur le compte à l'inscription (effacé), part avec le groupe ou
-- l'événement, avec le compte de qui a invité, dès que l'invitation n'est plus en attente (événement annulé) et au plus
-- tard 90 jours après l'invitation (événement daté : dès son lendemain s'il vient avant). Testé sur TEST, comptes et
-- numéros de test dans des transactions annulées : groupes le 16.12 (tests/supabase_live/test_invitations_numero_purge_live.py),
-- événements le 23.12 (tests/supabase_live/test_evenements_numero_purge_live.py : inscription → invitation sur le compte,
-- numéro effacé ; numéro changé, en blocage avec qui a invité : rien ; lendemain, 90 jours, annulé, inviteur supprimé ou
-- inconnu effacés ; 89 jours, sondage, refusé, date annulée d'une série qui continue gardés ; date d'une série recopiée
-- = date de la première invitation ; compte qui avait déjà le numéro : jamais passé sur un compte visible, garde
-- l'événement sans numéro ; retour arrière essayé (md5 de la prod du 23.12 retrouvés) puis ce fichier rejoué et les
-- migrations rejouées deux fois). Groupes : nouvelles fonctions et déclencheurs seulement. Événements : réécrit EN ENTIER
-- private.invited_by_phone, private.invited_in_person (une ligne de plus chacune) et la règle « voir les numéros
-- invités » (le numéro n'est plus lu que par qui l'a saisi) ; aucun des fichiers 1 à 21 n'y touche ; le garde-fou compare
-- les md5 de la prod à ceux du 23.12 (lecture seule), sinon rien n'est fait. N'importe quel ordre après les fichiers 1 à
-- 21, AVANT 2026-12-15-demo-redate. Prod lue le 23.12 en lecture seule : public.event_phone_invites et les numéros de
-- private.group_invitations sont vides (le rattrapage n'efface rien). IRRÉVERSIBLE pour les numéros effacés (voulu).
-- Seulement après le « Ok prod » de l'admin, AVEC la phrase de la politique de confidentialité (web et iPhone). Retour
-- arrière : 2026-12-16-invitations-numero-purge-rollback.sql. Personne n'est prévenu.
begin;
do $guard$
begin
  if to_regprocedure('private.digits(text)') is null
     or (select count(*) from information_schema.columns where table_schema = 'private' and table_name = 'group_invitations'
         and column_name in ('group_id', 'user_id', 'phone', 'invited_by', 'status', 'created_at')) <> 6 then
    raise exception 'Prod : private.group_invitations ou private.digits inattendus, rien n''est fait.';
  end if;
  if md5(pg_get_functiondef('private.invited_by_phone(uuid,uuid)'::regprocedure)) <> '09fde0bba48ecd27dd5e344a7ba929a5'
     or md5(pg_get_functiondef('private.invited_in_person(uuid,uuid)'::regprocedure)) <> '10cc29502999840c6601ba28c85f48a1'
     or (select replace(pg_get_expr(polqual, polrelid), 'public.', '') from pg_policy
         where polrelid = 'public.event_phone_invites'::regclass and polname = 'voir les numéros invités')
        is distinct from '(is_admin() OR is_organizer(event_id))'
     or to_regprocedure('private.blocked_either(uuid,uuid)') is null
     or (select count(*) from information_schema.columns where table_schema = 'public' and table_name = 'event_phone_invites'
         and column_name in ('event_id', 'phone', 'invited_by', 'created_at')) <> 4 then
    raise exception 'Prod : invited_by_phone, invited_in_person ou la règle « voir les numéros invités » ont changé depuis le 23.12, rien n''est fait.';
  end if;
end $guard$;
-- « Inviter le numéro » d'un groupe (contrôle Apple du 16.12.2026, 5.1.1(i) ; RGPD art. 5-1-e et 14) : le numéro d'une
-- personne SANS compte restait sans limite dans private.group_invitations (même après la suppression du compte de qui
-- l'avait invitée). Désormais :
-- - inscription (ou numéro de compte changé) avec ce numéro : l'invitation passe sur le compte (user_id), le numéro est
--   effacé aussitôt ; elle s'accepte ou se refuse comme toute invitation (déclencheur group_invites_phone_claim, qui ne
--   bloque JAMAIS une inscription : en cas d'erreur, la purge de l'heure reprend) ;
-- - auteur de l'invitation qui supprime son compte : ses invitations par numéro partent avec lui (avant la suppression) ;
-- - groupe supprimé : déjà effacées (on delete cascade) ;
-- - au plus tard 90 jours après l'invitation, ou dès qu'une invitation par numéro n'est plus en attente : effacée
--   (private.group_invites_phone_purge, pg_cron « group-invites-phone-purge », chaque heure ; rattrapage à la fin).
-- Purement additif et rejouable : aucune fonction existante redéfinie (invite_to_group, join_group,
-- answer_group_invitation et my_group_invitations inchangées), deux déclencheurs et quatre fonctions nouvelles.

-- Le numéro devient un compte : l'invitation en attente passe sur ce compte, le numéro est effacé.
create or replace function private.group_invites_phone_take(uid uuid, number text) returns void
language plpgsql security definer set search_path = '' as $$
begin
  if uid is null or number is null then return; end if;
  -- Plus en attente, déjà membre, ou déjà invité sur son compte : la ligne au numéro n'a plus d'objet.
  delete from private.group_invitations i
  where i.user_id is null and i.phone = number
    and (i.status <> 'pending'
         or exists (select 1 from public.member_group_members m where m.group_id = i.group_id and m.user_id = uid)
         or exists (select 1 from private.group_invitations o
                    where o.group_id = i.group_id and o.user_id = uid and o.status = 'pending'));
  update private.group_invitations set user_id = uid, phone = null
  where user_id is null and phone = number and status = 'pending';
end $$;
revoke all on function private.group_invites_phone_take(uuid, text) from public, anon, authenticated;

create or replace function private.group_invites_phone_claim() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if new.phone is not null and (tg_op = 'INSERT' or new.phone is distinct from old.phone) then
    begin
      perform private.group_invites_phone_take(new.id, private.digits(new.phone));
    exception when others then
      raise warning 'group_invites_phone_claim : %', sqlerrm;  -- jamais d'inscription bloquée ; la purge de l'heure reprend
    end;
  end if;
  return null;
end $$;
revoke all on function private.group_invites_phone_claim() from public, anon, authenticated;
drop trigger if exists group_invites_phone_claim on public.profiles;
create trigger group_invites_phone_claim after insert or update of phone on public.profiles
  for each row execute function private.group_invites_phone_claim();

-- Suppression du compte de qui a invité : ses invitations par numéro partent avec lui (invited_by passerait à null).
create or replace function private.group_invites_of_account() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  delete from private.group_invitations where invited_by = old.id and user_id is null;
  return old;
end $$;
revoke all on function private.group_invites_of_account() from public, anon, authenticated;
drop trigger if exists group_invites_of_account on auth.users;
create trigger group_invites_of_account before delete on auth.users
  for each row execute function private.group_invites_of_account();

-- Chaque heure (et en rattrapage) : numéros devenus un compte, puis tout numéro qui n'a plus à être gardé.
create or replace function private.group_invites_phone_purge() returns integer
language plpgsql security definer set search_path = '' as $$
declare r record; n integer;
begin
  for r in select distinct p.id, i.phone from private.group_invitations i
           join public.profiles p on private.digits(p.phone) = i.phone
           where i.user_id is null and i.phone is not null loop
    perform private.group_invites_phone_take(r.id, r.phone);
  end loop;
  delete from private.group_invitations
  where user_id is null and phone is not null
    and (status <> 'pending' or invited_by is null or created_at < now() - interval '90 days');
  get diagnostics n = row_count;
  update private.group_invitations set phone = null where user_id is not null and phone is not null;
  return n;
end $$;
revoke all on function private.group_invites_phone_purge() from public, anon, authenticated;
select cron.unschedule('group-invites-phone-purge') where exists (select 1 from cron.job where jobname = 'group-invites-phone-purge');
select cron.schedule('group-invites-phone-purge', '29 * * * *', 'select private.group_invites_phone_purge();');

-- Rattrapage : numéros déjà gardés (inscrits depuis, invitations closes, auteurs partis, plus de 90 jours).
select private.group_invites_phone_purge();

-- « Inviter par numéro » d'un ÉVÉNEMENT (contrôle Apple du 16.12.2026, 5.1.1(i) ; RGPD art. 5-1-e et 14 ; même règle que
-- les groupes, 20261216120000) : le numéro d'une personne SANS compte restait sans limite dans public.event_phone_invites
-- (événement passé, compte de qui l'avait invitée supprimé). Désormais :
-- - inscription (ou numéro de compte changé) avec ce numéro : l'invitation passe sur le compte (event_invites, « invité par »
--   gardé ; rien si la personne est en blocage avec qui l'a invitée ou avec le créateur), le numéro est effacé aussitôt
--   (déclencheur event_phone_invites_claim, qui ne bloque JAMAIS une inscription : la purge de l'heure reprend) ;
-- - événement supprimé : déjà effacé (on delete cascade) ; compte de qui a invité supprimé : effacé avec lui ;
-- - événement annulé (l'invitation n'est plus en attente) : effacé, sauf la date annulée d'une série qui continue
--   (private.spawn_series recopie ses invités sur la date suivante, à sa fin : la règle du lendemain la rattrape) ;
-- - au plus tard 90 jours après l'invitation, et dès le lendemain de l'événement s'il a lieu avant (date fixée : 0 h, heure
--   de Suisse, du jour qui suit sa fin) : private.event_phone_invites_purge, pg_cron « event-invites-phone-purge », chaque
--   heure ; rattrapage à la fin. Recopiée sur la date suivante d'une série, une invitation garde la date de la première
--   (jamais plus de 90 jours en tout) ; une date d'invitation n'est jamais dans le futur.
-- Sans rien révéler (« sans révéler s'il en a déjà un », 20261025160000) : un numéro qui a DÉJÀ un compte quand on l'invite
-- n'est jamais passé sur ce compte de façon visible (l'organisateur saurait qui a un compte) ; à la fin de garde, il part
-- comme les autres et le compte garde l'événement SANS numéro (private.event_phone_guests, que personne ne lit ; seules
-- redéfinitions : invited_by_phone et invited_in_person, une ligne de plus chacune) : souvenirs, discussion, paiements
-- restent ouverts. Le numéro n'est plus montré qu'à qui l'a saisi (règle « voir les numéros invités » ; avant : tous les
-- organisateurs et les admins). Rejouable ; retour arrière : supabase/prod/2026-12-16-invitations-numero-purge-rollback.sql.

-- Compte invité par son numéro dont le numéro est effacé : l'invitation reste, sans numéro.
create table if not exists private.event_phone_guests (
  event_id uuid not null references public.events (id) on delete cascade,
  user_id uuid not null references public.profiles (id) on delete cascade,
  primary key (event_id, user_id)
);
create index if not exists event_phone_guests_user on private.event_phone_guests (user_id);
revoke all on private.event_phone_guests from public, anon, authenticated;

create or replace function private.invited_by_phone(e uuid, uid uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.event_phone_invites pi join public.profiles p on p.phone = pi.phone
                 where pi.event_id = e and p.id = uid)
      or exists (select 1 from private.event_phone_guests g where g.event_id = e and g.user_id = uid);
$$;
create or replace function private.invited_in_person(e uuid, u uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.event_invites i where i.event_id = e and i.user_id = u and not i.via_group)
      or exists (select 1 from public.event_phone_invites pi join public.profiles p on p.phone = pi.phone
                 where pi.event_id = e and p.id = u)
      or exists (select 1 from private.event_phone_guests g where g.event_id = e and g.user_id = u);
$$;

-- Le numéro devient un compte : ses invitations (faites avant `before`) passent sur ce compte, le numéro est effacé.
create or replace function private.event_phone_invites_take(uid uuid, number text, before timestamptz default 'infinity')
returns void language plpgsql security definer set search_path = '' as $$
begin
  if uid is null or number is null then return; end if;
  insert into public.event_invites (event_id, user_id, invited_by)
    select pi.event_id, uid, pi.invited_by from public.event_phone_invites pi join public.events e on e.id = pi.event_id
    where pi.phone = number and pi.created_at < before
      and not private.blocked_either(uid, pi.invited_by) and not private.blocked_either(uid, e.created_by)
    on conflict (event_id, user_id) do nothing;
  delete from public.event_phone_invites where phone = number and created_at < before;
end $$;
revoke all on function private.event_phone_invites_take(uuid, text, timestamptz) from public, anon, authenticated;

create or replace function private.event_phone_invites_claim() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if new.phone is not null and (tg_op = 'INSERT' or new.phone is distinct from old.phone) then
    begin
      perform private.event_phone_invites_take(new.id, private.digits(new.phone));
    exception when others then
      raise warning 'event_phone_invites_claim : %', sqlerrm;  -- jamais d'inscription bloquée ; la purge de l'heure reprend
    end;
  end if;
  return null;
end $$;
revoke all on function private.event_phone_invites_claim() from public, anon, authenticated;
drop trigger if exists event_phone_invites_claim on public.profiles;
create trigger event_phone_invites_claim after insert or update of phone on public.profiles
  for each row execute function private.event_phone_invites_claim();

-- Suppression du compte de qui a invité : ses numéros partent avec lui (un compte qui avait déjà ce numéro garde l'événement).
create or replace function private.event_phone_invites_of_account() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  begin
    insert into private.event_phone_guests (event_id, user_id)
      select pi.event_id, p.id from public.event_phone_invites pi join public.profiles p on p.phone = pi.phone
      where pi.invited_by = old.id
      on conflict do nothing;
    delete from public.event_phone_invites where invited_by = old.id;
  exception when others then
    raise warning 'event_phone_invites_of_account : %', sqlerrm;  -- la suppression passe ; la purge de l'heure reprend
  end;
  return old;
end $$;
revoke all on function private.event_phone_invites_of_account() from public, anon, authenticated;
drop trigger if exists event_phone_invites_of_account on auth.users;
create trigger event_phone_invites_of_account before delete on auth.users
  for each row execute function private.event_phone_invites_of_account();

-- Date d'invitation : jamais dans le futur ; recopiée d'une date à la suivante d'une série, celle de la première invitation.
create or replace function private.event_phone_invite_date() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  new.created_at := least(coalesce(new.created_at, now()), now(),
    (select min(o.created_at) from public.events me
       join public.events x on x.series_id = me.series_id
       join public.event_phone_invites o on o.event_id = x.id and o.phone = new.phone
     where me.id = new.event_id));
  return new;
end $$;
revoke all on function private.event_phone_invite_date() from public, anon, authenticated;
drop trigger if exists event_phone_invites_date on public.event_phone_invites;
create trigger event_phone_invites_date before insert on public.event_phone_invites
  for each row execute function private.event_phone_invite_date();

-- Fin de garde : inviteur parti, 90 jours, événement annulé (hors série qui continue), lendemain d'un événement daté.
create or replace function private.event_phone_invite_over(inv public.event_phone_invites, ev public.events) returns boolean
language sql stable security definer set search_path = '' as $$
  select inv.invited_by is null
      or inv.created_at < now() - interval '90 days'
      or (ev.status = 'cancelled'
          and not exists (select 1 from public.event_series s where s.id = ev.series_id and s.stopped_at is null))
      or (ev.date_mode = 'fixed' and ev.starts_at is not null
          and now() >= (((coalesce(ev.ends_at, ev.starts_at) at time zone 'Europe/Zurich')::date + 1)::timestamp
                        at time zone 'Europe/Zurich'));
$$;
revoke all on function private.event_phone_invite_over(public.event_phone_invites, public.events) from public, anon, authenticated;

-- Chaque heure (et en rattrapage) : numéros inscrits après l'invitation, puis tout numéro en fin de garde.
create or replace function private.event_phone_invites_purge() returns integer
language plpgsql security definer set search_path = '' as $$
declare r record; n integer;
begin
  for r in select distinct p.id, pi.phone, p.created_at from public.event_phone_invites pi
           join public.profiles p on p.phone = pi.phone and p.created_at > pi.created_at loop
    perform private.event_phone_invites_take(r.id, r.phone, r.created_at);
  end loop;
  insert into private.event_phone_guests (event_id, user_id)
    select pi.event_id, p.id from public.event_phone_invites pi
    join public.events e on e.id = pi.event_id
    join public.profiles p on p.phone = pi.phone
    where private.event_phone_invite_over(pi, e)
    on conflict do nothing;
  delete from public.event_phone_invites pi using public.events e
  where e.id = pi.event_id and private.event_phone_invite_over(pi, e);
  get diagnostics n = row_count;
  return n;
end $$;
revoke all on function private.event_phone_invites_purge() from public, anon, authenticated;
select cron.unschedule('event-invites-phone-purge') where exists (select 1 from cron.job where jobname = 'event-invites-phone-purge');
select cron.schedule('event-invites-phone-purge', '31 * * * *', 'select private.event_phone_invites_purge();');

-- Le numéro n'est plus montré qu'à qui l'a saisi (s'il organise toujours l'événement, ou admin).
drop policy if exists "voir les numéros invités" on public.event_phone_invites;
create policy "voir les numéros invités" on public.event_phone_invites for select to authenticated
  using (invited_by = (select auth.uid()) and (public.is_admin() or public.is_organizer(event_id)));

-- Rattrapage : numéros déjà gardés (inscrits depuis, événements passés ou annulés, auteurs partis, plus de 90 jours).
select private.event_phone_invites_purge();
insert into supabase_migrations.schema_migrations (version, name) values ('20261216120000', 'invitations_numero_purge') on conflict do nothing;
insert into supabase_migrations.schema_migrations (version, name) values ('20261223100000', 'evenements_numero_purge') on conflict do nothing;
commit;

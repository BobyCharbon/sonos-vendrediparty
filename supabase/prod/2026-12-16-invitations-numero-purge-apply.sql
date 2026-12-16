-- PROD, « Inviter le numéro » : le numéro d'une personne sans compte n'est plus gardé sans limite (20261216120000, contrôle
-- Apple du 16.12.2026, 5.1.1(i) ; RGPD art. 5-1-e et 14). Testé sur TEST le 16.12
-- (tests/supabase_live/test_invitations_numero_purge_live.py, comptes et numéros fictifs dans une transaction annulée :
-- inscription avec le numéro → invitation sur le compte, numéro effacé ; numéro de compte changé ; groupe supprimé ; auteur
-- qui supprime son compte ; purge : 91 jours et invitation close effacées, 89 jours gardée, rattrapage d'un inscrit
-- d'avant ; retour arrière essayé (déclencheurs, fonctions, tâche pg_cron retirés) puis migration rejouée deux fois).
-- Nouvelles fonctions et déclencheurs seulement : aucune ancre, aucune fonction existante modifiée (invite_to_group,
-- join_group, answer_group_invitation, my_group_invitations des fichiers 2 et 19 inchangées) ; n'importe quel ordre après
-- les fichiers 1 à 20, AVANT 2026-12-15-demo-redate. Prod lue le 16.12 en lecture seule : private.group_invitations est vide
-- (le rattrapage n'efface rien). IRRÉVERSIBLE pour les numéros effacés (voulu). Seulement après le « Ok prod » de l'admin,
-- AVEC la phrase de la politique de confidentialité (web et iPhone). Retour arrière :
-- 2026-12-16-invitations-numero-purge-rollback.sql. Personne n'est prévenu.
begin;
do $guard$
begin
  if to_regprocedure('private.digits(text)') is null
     or (select count(*) from information_schema.columns where table_schema = 'private' and table_name = 'group_invitations'
         and column_name in ('group_id', 'user_id', 'phone', 'invited_by', 'status', 'created_at')) <> 6 then
    raise exception 'Prod : private.group_invitations ou private.digits inattendus, rien n''est fait.';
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
insert into supabase_migrations.schema_migrations (version, name) values ('20261216120000', 'invitations_numero_purge') on conflict do nothing;
commit;

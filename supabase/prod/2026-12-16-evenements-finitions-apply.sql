-- PROD, finitions des Événements (20261216100000, contrôle Apple du 16.12.2026) : résultats des mini-sondages pour
-- quiconque voit l'événement (Guest et Guest+ : comptes de démo d'Apple), surnom de l'organisateur sur la carte « Rejoindre
-- aussi le groupe » (plus son prénom à quiconque a le lien), filtre commun sur l'adresse du lieu et la précision du prix.
-- Testé sur TEST le 16.12 (tests/supabase_live/test_evenements_finitions_live.py : cas permis et refusés, ancien
-- événement à l'adresse sale toujours modifiable, notification filtrée ; retour arrière essayé, md5 d'origine retrouvés,
-- puis migration rejouée). Réécrit en entier 4 fonctions, identiques en prod et sur TEST le 16.12 (md5 contrôlés
-- ci-dessous : sinon rien n'est fait) ; aucun des 19 fichiers de checklist-envoi.md § 1 ne les touche. À appliquer après
-- eux et AVANT 2026-12-15-demo-redate, seulement après le « Ok prod » de l'admin. Retour arrière :
-- 2026-12-16-evenements-finitions-rollback.sql. Aucune donnée réécrite, personne n'est prévenu.
begin;
do $guard$
declare f record; def text;
begin
  for f in select * from (values
      ('private.poll_result_rows()', '9f44f674cc93c9df9c727d59a0511783'),
      ('private.guest_group_card(uuid)', 'fc9d718aefa938a5d341f40757fe0ba8'),
      ('public.take_group_join_note(uuid)', '7644880eeefc9f6536b9571407c71ae4'),
      ('private.moderate_event_place()', '33a7e5af0b317eea7585dd9a39418210')) v(sig, md) loop
    def := pg_get_functiondef(f.sig::regprocedure);
    if md5(def) <> f.md and position('(20261216100000)' in def) = 0 then
      raise exception 'Prod : % a changé depuis le 16.12, rien n''est fait (relire la migration contre la prod).', f.sig;
    end if;
  end loop;
end $guard$;

-- Finitions des Événements (contrôle Apple du 16.12.2026, balayage « invité » et contrôle 1.2) :
-- 1. Mini-sondage de la fiche : quiconque voit l'événement (can_see_event) en voit les résultats, Guest et Guest+ compris
--    (toute personne venue par un lien, comptes de démo d'Apple). private.poll_result_rows() exigeait is_active() (droit
--    events.view, Membre et plus) : un Guest ne voyait jamais rien, même après son vote. La règle « résultats après le
--    vote » ne change pas ; un sondage hors événement reste aux membres (is_active).
-- 2. Carte « Rejoindre aussi le groupe » (invite_preview, lue aussi sans compte), fiche (event_guest_group) et bandeau
--    « Tu es dans le groupe » (take_group_join_note) : le nom de l'organisateur suit la règle de partout, son prénom
--    seulement s'il a choisi de montrer son nom (private.shows_name), sinon son surnom. Avant, le PRÉNOM partait à
--    quiconque avait le lien, contre la promesse du profil (« visibles que par toi et les admins »).
-- 3. Filtre commun (private.event_text_verdict, comme le titre, la description et le nom du lieu) sur l'adresse du lieu
--    (events.location_address, envoyée aussi dans la notification « La nouvelle adresse… ») et la précision du prix
--    (events.payment_info, champ « Précision » du formulaire) : insulte d'un mot masquée, le reste refusé. Seul un texte
--    nouveau ou modifié est contrôlé : un ancien événement reste modifiable. Le système (sans session) n'y passe pas.
-- Purement additive et rejouable (create or replace, drop trigger if exists). Marque « (20261216100000) » dans chaque
-- fonction : le fichier de prod reconnaît ainsi une migration déjà passée.

create or replace function private.poll_result_rows()
returns table (poll_id uuid, option_id uuid, votes integer)
language sql stable security definer set search_path = public as $$
  -- (20261216100000) Résultats pour quiconque voit l'événement (can_see_event), « résultats après le vote » inchangé.
  select o.poll_id, o.id, count(v.user_id)::int
  from poll_options o left join poll_votes v on v.option_id = o.id
  where auth.uid() is not null and private.is_account_active(auth.uid()) and exists (
    select 1 from polls p where p.id = o.poll_id
    and ((p.event_id is null and is_active()) or (p.event_id is not null and can_see_event(p.event_id)))
    and (not p.results_after_vote or is_admin() or p.created_by = auth.uid()
      or exists (select 1 from poll_votes mv where mv.poll_id = p.id and mv.user_id = auth.uid()))
  ) group by o.poll_id, o.id;
$$;
revoke all on function private.poll_result_rows() from public, anon;
grant execute on function private.poll_result_rows() to authenticated;

-- Le groupe tel que l'invité le voit (nom, émoji s'il existe, nombre de membres, nom de l'organisateur).
create or replace function private.guest_group_card(e uuid) returns jsonb
language sql stable security definer set search_path = '' as $$
  -- (20261216100000) Organisateur : son surnom ; son prénom seulement s'il montre son nom (private.shows_name).
  select jsonb_build_object('id', g.id, 'name', g.name, 'emoji', to_jsonb(g)->>'emoji',
    'members', (select count(*) from public.member_group_members m where m.group_id = g.id),
    'owner', (select case when private.shows_name(p.id)
                          then coalesce(nullif(btrim(p.first_name), ''), nullif(btrim(p.display_name), ''))
                          else nullif(btrim(p.display_name), '') end
              from public.profiles p where p.id = ev.created_by))
  from public.events ev join public.member_groups g on g.id = ev.guest_group and g.system_key is null
  where ev.id = e;
$$;
revoke all on function private.guest_group_card(uuid) from public, anon, authenticated;

-- Bandeau « Tu es dans le groupe X · ajouté avec ta réponse à « … » · Quitter » : rendu une fois (première ouverture).
create or replace function public.take_group_join_note(grp uuid) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare c private.guest_group_choices; out jsonb;
begin
  -- (20261216100000) Organisateur : même règle que la carte (private.guest_group_card).
  select * into c from private.guest_group_choices where user_id = auth.uid() and group_id = grp and joined_at is not null
    and seen_at is null order by joined_at desc limit 1;
  if c.event_id is null or not private.in_group_now(grp, auth.uid()) then return null; end if;
  update private.guest_group_choices set seen_at = now() where event_id = c.event_id and user_id = c.user_id;
  select jsonb_build_object('event_id', ev.id, 'event_title', ev.title,
      'group_name', coalesce((to_jsonb(g)->>'emoji') || ' ', '') || g.name,
      'owner', (select case when private.shows_name(p.id)
                            then coalesce(nullif(btrim(p.first_name), ''), nullif(btrim(p.display_name), ''))
                            else nullif(btrim(p.display_name), '') end
                from public.profiles p where p.id = ev.created_by),
      'creator', g.created_by = auth.uid())
    into out from public.events ev join public.member_groups g on g.id = grp where ev.id = c.event_id;
  return out;
end $$;
revoke all on function public.take_group_join_note(uuid) from public, anon;
grant execute on function public.take_group_join_note(uuid) to authenticated;

create or replace function private.moderate_event_place() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  -- (20261216100000) Nom du lieu, adresse et précision du prix : seulement un texte nouveau ou modifié.
  if auth.uid() is null then return new; end if;
  if btrim(coalesce(new.location_name, '')) <> ''
     and (tg_op = 'INSERT' or new.location_name is distinct from old.location_name) then
    new.location_name := private.event_text_verdict(new.location_name, 'le nom du lieu');
  end if;
  if btrim(coalesce(new.location_address, '')) <> ''
     and (tg_op = 'INSERT' or new.location_address is distinct from old.location_address) then
    new.location_address := private.event_text_verdict(new.location_address, 'l''adresse');
  end if;
  if btrim(coalesce(new.payment_info, '')) <> ''
     and (tg_op = 'INSERT' or new.payment_info is distinct from old.payment_info) then
    new.payment_info := private.event_text_verdict(new.payment_info, 'la précision du prix');
  end if;
  return new;
end $$;
revoke all on function private.moderate_event_place() from public, anon, authenticated;
drop trigger if exists events_place_moderation on public.events;
create trigger events_place_moderation before insert or update of location_name, location_address, payment_info on public.events
  for each row execute function private.moderate_event_place();

insert into supabase_migrations.schema_migrations (version, name) values ('20261216100000', 'evenements_finitions')
  on conflict do nothing;
commit;

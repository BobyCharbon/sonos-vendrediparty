-- Retour arrière de 2026-12-16-evenements-finitions-apply.sql (20261216100000) : remet les quatre fonctions et le
-- déclencheur du lieu tels qu'ils étaient en prod le 16.12.2026 (définitions lues en lecture seule par pg_get_functiondef ;
-- md5 d'origine : poll_result_rows 9f44f674…, guest_group_card fc9d718a…, take_group_join_note 7644880e…,
-- moderate_event_place 33a7e5af…, déclencheur c48066eb… ; retrouvés à l'octet sur la base de TEST par
-- tests/supabase_live/test_evenements_finitions_live.py). Rien n'est effacé ni réécrit : une adresse ou une précision
-- masquée entre-temps le reste. Rejouable. Ne prévient personne.
begin;
CREATE OR REPLACE FUNCTION private.poll_result_rows()
 RETURNS TABLE(poll_id uuid, option_id uuid, votes integer)
 LANGUAGE sql
 STABLE SECURITY DEFINER
 SET search_path TO 'public'
AS $function$
  select o.poll_id, o.id, count(v.user_id)::int
  from poll_options o left join poll_votes v on v.option_id = o.id
  where auth.uid() is not null and is_active() and exists (
    select 1 from polls p where p.id = o.poll_id
    and (p.event_id is null or can_see_event(p.event_id))
    and (not p.results_after_vote or is_admin() or p.created_by = auth.uid()
      or exists (select 1 from poll_votes mv where mv.poll_id = p.id and mv.user_id = auth.uid()))
  ) group by o.poll_id, o.id;
$function$;

CREATE OR REPLACE FUNCTION private.guest_group_card(e uuid)
 RETURNS jsonb
 LANGUAGE sql
 STABLE SECURITY DEFINER
 SET search_path TO ''
AS $function$
  select jsonb_build_object('id', g.id, 'name', g.name, 'emoji', to_jsonb(g)->>'emoji',
    'members', (select count(*) from public.member_group_members m where m.group_id = g.id),
    'owner', (select coalesce(nullif(btrim(p.first_name), ''), nullif(btrim(p.display_name), '')) from public.profiles p
              where p.id = ev.created_by))
  from public.events ev join public.member_groups g on g.id = ev.guest_group and g.system_key is null
  where ev.id = e;
$function$;

CREATE OR REPLACE FUNCTION public.take_group_join_note(grp uuid)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare c private.guest_group_choices; out jsonb;
begin
  select * into c from private.guest_group_choices where user_id = auth.uid() and group_id = grp and joined_at is not null
    and seen_at is null order by joined_at desc limit 1;
  if c.event_id is null or not private.in_group_now(grp, auth.uid()) then return null; end if;
  update private.guest_group_choices set seen_at = now() where event_id = c.event_id and user_id = c.user_id;
  select jsonb_build_object('event_id', ev.id, 'event_title', ev.title,
      'group_name', coalesce((to_jsonb(g)->>'emoji') || ' ', '') || g.name,
      'owner', (select coalesce(nullif(btrim(p.first_name), ''), nullif(btrim(p.display_name), '')) from public.profiles p where p.id = ev.created_by),
      'creator', g.created_by = auth.uid())
    into out from public.events ev join public.member_groups g on g.id = grp where ev.id = c.event_id;
  return out;
end $function$;

CREATE OR REPLACE FUNCTION private.moderate_event_place()
 RETURNS trigger
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
begin
  if auth.uid() is null then return new; end if;
  if btrim(coalesce(new.location_name, '')) <> ''
     and (tg_op = 'INSERT' or new.location_name is distinct from old.location_name) then
    new.location_name := private.event_text_verdict(new.location_name, 'le nom du lieu');
  end if;
  return new;
end $function$;

drop trigger if exists events_place_moderation on public.events;
create trigger events_place_moderation before insert or update of location_name on public.events
  for each row execute function private.moderate_event_place();
delete from supabase_migrations.schema_migrations where version = '20261216100000';
commit;

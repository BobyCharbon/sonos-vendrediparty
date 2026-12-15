-- Retour arrière de 2026-12-15-demo-redate-apply.sql : la soirée de démo reprend ses dates du 16.11 (12.12, 19 h – 1 h),
-- la demande d'Apple-test 2 sa date du 20.11 (si elle existe encore et reste une demande) et le message du groupe
-- « Démo Apple » sa date du 12 décembre. Ne prévient personne.
begin;
update public.events set starts_at = '2026-12-12 19:00:00+01', ends_at = '2026-12-13 01:00:00+01'
 where id = '82ea0ad6-ac8b-43c2-b4ee-548afd21b243';
delete from public.notifications where event_id = '82ea0ad6-ac8b-43c2-b4ee-548afd21b243' and created_at = now() and sent_at is null;
update public.direct_chats set requested_at = '2026-11-20 04:44:35.896315+00'
 where id = 'c5862fe5-7ff1-4a10-b9c1-e9955814b818' and status = 'request';
update public.group_messages set body = 'Salut ! Ici on prépare la Soirée démo du 12 décembre 🎉'
 where id = '260f1866-0a88-41bf-800a-a7a24884b2a9' and body = 'Salut ! Ici on prépare la Soirée démo 🎉';
delete from supabase_migrations.schema_migrations where version = '20261215090000';
commit;

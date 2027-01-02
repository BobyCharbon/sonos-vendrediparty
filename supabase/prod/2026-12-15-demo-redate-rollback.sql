-- Retour arrière de 2026-12-15-demo-redate-apply.sql : la soirée de démo reprend ses dates du 16.11 (12.12, 19 h – 1 h),
-- le message du groupe « Démo Apple » sa date du 12 décembre, et les deux messages qui le suivent (« Réponds… »,
-- « Appui long… ») son heure, la même pour les trois depuis le 16.11. Ne prévient personne. Rejouable.
begin;
update public.events set starts_at = '2026-12-12 19:00:00+01', ends_at = '2026-12-13 01:00:00+01'
 where id = '82ea0ad6-ac8b-43c2-b4ee-548afd21b243';
delete from public.notifications where event_id = '82ea0ad6-ac8b-43c2-b4ee-548afd21b243' and created_at = now() and sent_at is null;
-- La demande d'Apple-test 2, refaite par le fichier, reste telle quelle (même texte qu'au 20.11, seule sa date change) ;
-- aucune réponse ni billet d'Apple-test n'existait en prod le 15.12 : rien à remettre. La notification « veut t'écrire »
-- de l'ancienne demande, effacée par le fichier, n'est pas remise : elle menait à une conversation effacée, et le texte
-- d'une notification n'entre jamais dans ce dépôt public.
update public.group_messages set body = 'Salut ! Ici on prépare la Soirée démo du 12 décembre 🎉'
 where id = '260f1866-0a88-41bf-800a-a7a24884b2a9' and body = 'Salut ! Ici on prépare la Soirée démo 🎉';
-- Même fenêtre que le fichier (de l'heure de « Salut » à 2 s après), jamais par leur texte.
update public.group_messages m set created_at = s.created_at
  from public.group_messages s
 where s.id = '260f1866-0a88-41bf-800a-a7a24884b2a9' and m.group_id = s.group_id
   and m.created_at > s.created_at and m.created_at <= s.created_at + interval '2 seconds';
delete from supabase_migrations.schema_migrations where version = '20261215090000';
commit;

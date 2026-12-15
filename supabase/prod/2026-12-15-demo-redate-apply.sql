-- PROD, données de démonstration pour la revue Apple (contrôle Apple du 14.12.2026) :
-- 1. « Soirée démo Vendredi Party » (datée du 12.12, donc passée) est redatée À 28 JOURS de la date où ce fichier est
--    appliqué, de 19 h à 1 h (heure de Suisse) : la revue la trouve dans Événements › À venir et peut répondre
--    « Présent ». La date est calculée au moment de l'application : rejouable (apply_prod.py --force) le jour de l'envoi
--    si la soirée est à moins de 14 jours. Rien d'autre ne change (titre, lieu, invités, billets).
--    Changer la date prévient d'habitude les invités (« La date a été modifiée… ») : ces notifications, créées par cette
--    même transaction pour cette soirée et jamais envoyées (l'envoi passe après la validation), sont effacées.
-- 2. La demande de message d'« Apple-test 2 » vers « Apple-test » (Discussions › Demandes (1)) serait effacée 30 jours
--    après sa date (purge chat-requests-tick, vers le 20.12) : sa date de demande repart d'aujourd'hui. Si elle a déjà
--    été purgée, elle est recréée comme le 20.11 (un seul texte, écrit au nom d'Apple-test 2, CGU de la version en vigueur).
-- 3. Le message du groupe « Démo Apple » « …la Soirée démo du 12 décembre 🎉 » perd sa date (« …la Soirée démo 🎉 ») :
--    elle ne serait plus juste (contrôle Apple du 15.12, tour 2).
-- Retour arrière : 2026-12-15-demo-redate-rollback.sql (dates et texte d'avant).
begin;
do $$
declare
  e uuid := '82ea0ad6-ac8b-43c2-b4ee-548afd21b243';
  apple uuid := '49d9777e-82a5-49d2-b9c3-6f07f0d91fdd';
  apple2 uuid := '6cb2b529-cd4b-4121-9f30-c29d70facfc5';
  s timestamptz := (((now() at time zone 'Europe/Zurich')::date + 28) + time '19:00') at time zone 'Europe/Zurich';
  c uuid;
  v text := (select terms_version from private.moderation_settings where id = 1);
begin
  if not exists (select 1 from public.events where id = e and title = 'Soirée démo Vendredi Party' and status = 'published') then
    raise exception 'Démo : « Soirée démo Vendredi Party » introuvable ou pas publiée, rien n''est fait.';
  end if;
  update public.events set starts_at = s, ends_at = s + interval '6 hours' where id = e;
  update public.group_messages set body = 'Salut ! Ici on prépare la Soirée démo 🎉'
   where id = '260f1866-0a88-41bf-800a-a7a24884b2a9' and body = 'Salut ! Ici on prépare la Soirée démo du 12 décembre 🎉';
  delete from public.notifications where event_id = e and created_at = now() and sent_at is null;

  select id into c from public.direct_chats
   where user_a = least(apple, apple2) and user_b = greatest(apple, apple2);
  if c is null then
    insert into public.direct_chats (user_a, user_b, created_by, status, requested_by, requested_at)
    values (least(apple, apple2), greatest(apple, apple2), apple2, 'request', apple2, now()) returning id into c;
    perform set_config('request.jwt.claims', json_build_object('sub', apple2, 'role', 'authenticated')::text, true);
    execute 'set local role authenticated';
    perform public.accept_terms(v);
    insert into public.direct_messages (chat_id, user_id, body) values (c, apple2, 'Salut, on s''est croisés à la soirée démo ?');
    execute 'reset role';
    perform set_config('request.jwt.claims', '', true);
  elsif (select status from public.direct_chats where id = c) = 'request' then
    update public.direct_chats set requested_at = now() where id = c;
  else
    raise exception 'Démo : la conversation Apple-test / Apple-test 2 n''est plus une demande (acceptée ?), rien n''est fait.';
  end if;
end $$;
insert into supabase_migrations.schema_migrations (version, name) values ('20261215090000', 'demo_redate')
  on conflict do nothing;
commit;

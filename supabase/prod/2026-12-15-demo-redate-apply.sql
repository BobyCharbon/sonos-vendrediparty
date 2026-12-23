-- PROD, données de démonstration pour la revue Apple (contrôle Apple du 14.12.2026, complété au tour 2 du 15.12).
-- À appliquer APRÈS 2026-11-26-demo-nettoyage (billets de la démo allumés : vérifié à la fin), et à REJOUER
-- (apply_prod.py --force) juste avant l'envoi, après la recette faite en prod : il remet la démo à neuf.
-- 1. « Soirée démo Vendredi Party » (datée du 12.12, donc passée) est redatée À 28 JOURS de la date où ce fichier est
--    appliqué, de 19 h à 1 h (heure de Suisse) : la revue la trouve dans Événements › À venir et peut répondre
--    « Présent ». Rien d'autre ne change (titre, lieu, invités, billets). Changer la date prévient d'habitude les invités
--    (« La date a été modifiée… ») : ces notifications, créées par cette même transaction pour cette soirée et jamais
--    envoyées (l'envoi passe après la validation), sont effacées.
-- 2. Apple-test n'a ni réponse ni billet sur cette soirée (la recette en prod a pu en laisser) : la revue part de zéro
--    (« Présent », puis « Remettre à tous les présents » en co-organisateur).
-- 3. Discussions › Demandes (1) chez Apple-test : la conversation entre Apple-test et Apple-test 2 est refaite comme le
--    20.11 (un seul texte, écrit au nom d'Apple-test 2, CGU de la version en vigueur acceptées), quel que soit son état
--    (en attente, refusée, acceptée, purgée après 30 jours) ; tout blocage entre les deux comptes de démo est retiré ;
--    la notification « veut t'écrire » de l'ancienne demande part (16.12 : sinon la cloche en montrait deux).
-- 3 bis. Apple-test n'a pas accepté les CGU en vigueur (la revue voit la feuille au premier contenu, B4.3).
-- 4. Le message du groupe « Démo Apple » « …la Soirée démo du 12 décembre 🎉 » perd sa date (« …la Soirée démo 🎉 »).
-- 5. Les trois messages de ce groupe (« Salut… », « Réponds… », « Appui long… »), écrits le 16.11 dans la même
--    transaction, ont la même heure (group_messages_guard pose now()) : leur ordre d'affichage n'était pas garanti (tri
--    par created_at). Ils se suivent à une seconde d'écart, dans cet ordre, depuis l'heure de « Salut » (rejouable) ;
--    « Appui long », dont l'identifiant n'est pas dans ce dépôt, est l'autre message du groupe à ces heures-là.
-- La fin vérifie ce que verra la revue (soirée à venir, billets allumés, pas de réponse d'Apple-test, une demande en
-- attente avec son message, une seule « veut t'écrire » dans sa cloche, les trois messages du groupe dans l'ordre) :
-- sinon tout est annulé. Retour arrière : 2026-12-15-demo-redate-rollback.sql.
begin;
do $$
declare
  e uuid := '82ea0ad6-ac8b-43c2-b4ee-548afd21b243';
  apple uuid := '49d9777e-82a5-49d2-b9c3-6f07f0d91fdd';
  apple2 uuid := '6cb2b529-cd4b-4121-9f30-c29d70facfc5';
  s timestamptz := (((now() at time zone 'Europe/Zurich')::date + 28) + time '19:00') at time zone 'Europe/Zurich';
  c uuid;
  v text := (select terms_version from private.moderation_settings where id = 1);
  g uuid := 'ab637a9d-1b7f-4110-bbc3-f24d591a4e79';  -- groupe « Démo Apple »
  salut uuid := '260f1866-0a88-41bf-800a-a7a24884b2a9';
  reponds uuid := 'ddf88011-452f-4cba-a604-8307b9b0d398';
  t0 timestamptz;
begin
  if not exists (select 1 from public.events where id = e and title = 'Soirée démo Vendredi Party' and status = 'published') then
    raise exception 'Démo : « Soirée démo Vendredi Party » introuvable ou pas publiée, rien n''est fait.';
  end if;
  update public.events set starts_at = s, ends_at = s + interval '6 hours' where id = e;
  update public.group_messages set body = 'Salut ! Ici on prépare la Soirée démo 🎉'
   where id = '260f1866-0a88-41bf-800a-a7a24884b2a9' and body = 'Salut ! Ici on prépare la Soirée démo du 12 décembre 🎉';
  -- Salut à t0, Réponds à t0 + 1 s, Appui long à t0 + 2 s (jamais created_at + intervalle : un nouvel essai dériverait).
  t0 := (select created_at from public.group_messages where id = salut and group_id = g);
  update public.group_messages set created_at = t0 + case when id = reponds then interval '1 second' else interval '2 seconds' end
   where group_id = g and id <> salut and created_at between t0 and t0 + interval '2 seconds';
  delete from public.event_tickets where event_id = e and user_id = apple;
  -- La revue doit voir la feuille des CGU au premier contenu (B4.3, B4.4, B4.12) : l'acceptation de la version en
  -- vigueur par Apple-test (faite pendant la recette en prod) est retirée.
  delete from public.terms_acceptances where user_id = apple and version = v;
  delete from public.rsvps where event_id = e and user_id = apple;
  delete from public.notifications where event_id = e and created_at = now() and sent_at is null;

  delete from public.direct_blocks where (user_id = apple and blocked_id = apple2) or (user_id = apple2 and blocked_id = apple);
  delete from public.direct_chats where user_a = least(apple, apple2) and user_b = greatest(apple, apple2);
  insert into public.direct_chats (user_a, user_b, created_by, status, requested_by, requested_at)
  values (least(apple, apple2), greatest(apple, apple2), apple2, 'request', apple2, now()) returning id into c;
  perform set_config('request.jwt.claims', json_build_object('sub', apple2, 'role', 'authenticated')::text, true);
  execute 'set local role authenticated';
  perform public.accept_terms(v);
  insert into public.direct_messages (chat_id, user_id, body) values (c, apple2, 'Salut, on s''est croisés à la soirée démo ?');
  execute 'reset role';
  perform set_config('request.jwt.claims', '', true);
  -- Une seule « Apple-test 2 veut t'écrire » dans la cloche (contrôle du 16.12) : la notification de l'ancienne demande
  -- (conversation effacée plus haut) part tout de suite, par la règle de chat_requests_tick (type et data->>'chat_id',
  -- jamais le texte), qui ne passe qu'une fois par heure.
  delete from public.notifications n where n.user_id = apple and n.kind = 'message_request'
     and not exists (select 1 from public.direct_chats d where d.id::text = n.data ->> 'chat_id' and d.status = 'request'
                     and d.declined_at is null);

  -- Ce que la revue verra, sinon rien n'est fait.
  if (select starts_at from public.events where id = e) < now() + interval '14 days' then
    raise exception 'Démo : la soirée n''est pas à au moins 14 jours, rien n''est fait.';
  end if;
  if (select tickets_enabled from public.events where id = e) is distinct from true then
    raise exception 'Démo : billets de la soirée éteints : appliquer d''abord 2026-11-26-demo-nettoyage, rien n''est fait.';
  end if;
  if exists (select 1 from public.rsvps where event_id = e and user_id = apple)
     or exists (select 1 from public.event_tickets where event_id = e and user_id = apple) then
    raise exception 'Démo : Apple-test a encore une réponse ou un billet, rien n''est fait.';
  end if;
  if (select count(*) from public.direct_chats where id = c and status = 'request' and requested_by = apple2 and declined_at is null) <> 1
     or (select count(*) from public.direct_messages where chat_id = c and user_id = apple2) <> 1 then
    raise exception 'Démo : la demande d''Apple-test 2 n''est pas prête (Demandes (1)), rien n''est fait.';
  end if;
  if (select count(*) from public.notifications where user_id = apple and kind = 'message_request') <> 1
     or not exists (select 1 from public.notifications where user_id = apple and kind = 'message_request'
                    and data ->> 'chat_id' = c::text) then
    raise exception 'Démo : la cloche d''Apple-test doit avoir une seule demande de message, celle d''Apple-test 2 (une autre personne lui en a envoyé une ? la refuser d''abord), rien n''est fait.';
  end if;
  if (select string_agg(case when deleted_at is not null then '?'
                             when id = salut and created_at = t0 then 'Salut'
                             when id = reponds and created_at = t0 + interval '1 second' then 'Réponds'
                             when id not in (salut, reponds) and created_at = t0 + interval '2 seconds' then 'Appui long'
                             else '?' end, ' > ' order by created_at, id)
        from public.group_messages where group_id = g and created_at between t0 and t0 + interval '2 seconds')
     is distinct from 'Salut > Réponds > Appui long' then
    raise exception 'Démo : les trois messages du groupe « Démo Apple » ne se suivent pas (Salut, Réponds, Appui long), rien n''est fait.';
  end if;
end $$;
insert into supabase_migrations.schema_migrations (version, name) values ('20261215090000', 'demo_redate')
  on conflict do nothing;
commit;

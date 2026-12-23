# Checklist d'envoi à Apple — Vendredi Party 1.0.0

À cocher dans l'ordre, dans App Store Connect (appstoreconnect.apple.com › Apps › Vendredi Party, id 6827221948,
`ch.bobycharbon.party`). Textes prêts : `fiche-app-store.md` (fiche), `notes-for-review.md` (notes + guide joint),
`tutoriel-reviewer-fr.md` (relecture en français).

## 0. Envoi de la version 1.0 (23.12, lot E) — CE BLOC FAIT FOI sur tout ce qui suit

Version 1.0 = manifeste `docs/app-store/manifeste-v1.md` (décision de l'admin du 16.12) : l'app ne garde que les
événements ; ni jeux, ni musique, ni extension Partager, ni contacts, ni « Ton avis ». Chaque étape avec l'accord de
l'admin (« Ok prod » / « Ok TestFlight ») ; l'envoi à Apple reste un accord à part. Les blocs datés plus bas (§ 1, contrôles
du 20.11…) sont l'HISTORIQUE ; ils ne valent que s'ils ne contredisent pas ce bloc.

0. Sur develop, AVANT tout « Ok prod » : lots du 16.12 au 23.12 fusionnés (A1, A2, B, B2, C, C2, D, E), CI « Image
   Docker » verte au commit final, suite navigateur (`tests/e2e` + `tests/*browser*.py`) verte sur le Mac au même commit,
   recette réelle faite (simulateur en Release + serveur local + base de TEST).
1. Le jour même, en LECTURE SEULE (`python3 supabase/tools/sbq.py prod`) : ancres et md5 attendus par les fichiers, et
   conditions du nettoyage de la démo (bar : 3 articles, 5 lignes de journal hors « closed » automatique, aucune commande ;
   Paintball ; billets éteints) — vraies le 23.12.
2. Maintenance ON (emplacement « admin »), puis les **22 fichiers** du § 1, DANS L'ORDRE, chacun par
   `python3 supabase/tools/apply_prod.py supabase/prod/<fichier>-apply.sql` (1 à 19, puis
   `2026-12-16-evenements-finitions`, `2026-12-16-filtre-menaces`, `2026-12-16-invitations-numero-purge`, qui porte aussi
   les numéros invités aux événements du 23.12),
3. PUIS `2026-12-15-demo-redate-apply.sql` (après le nettoyage de la démo, 8e fichier : il vérifie les billets allumés ;
   il refuse si un point n'est pas prêt). État attendu ensuite : encadré « À FAIRE » de `notes-for-review.md`.
4. PUIS send-push et send-web-push redéployées (`SUPABASE_ACCESS_TOKEN=… npx supabase@latest functions deploy <nom>
   --project-ref gsuetixzobooggeaubvb --use-api --no-verify-jwt --yes`), puis une notification de contrôle reçue.
5. **Étape de l'admin, lui seul** : poser la clé `storage_secret_key` dans le coffre Supabase de la prod (Vault ; absente
   au 25.11 ; sans elle, `chat_files_gc` et la purge des tickets du Pot commun n'effacent rien : photos et vocaux des
   comptes supprimés, photos de tickets sans dépense resteraient, contrairement à la politique). Contrôles en lecture
   seule (`sbq.py prod`), après le redémarrage du serveur du point 6 :
   - une ligne dans `private.chat_files_gc_runs` dont `last_at` est POSTÉRIEUR au redémarrage (sans la clé, la fonction
     répond `skipped` et n'écrit rien) ;
   - la purge des tickets (`tc-receipts-purge` → `private.tc_purge_receipts`, chaque heure à xx:23, 200 photos au plus par
     passage ; sans la clé, elle rend 0 sans rien dire) : après le passage suivant, plus aucune photo de `tc-receipts`
     vieille de plus d'un jour et sans dépense (dans `storage.objects` : `bucket_id = 'tc-receipts'`, `created_at` de plus
     d'un jour, aucun `public.tc_expenses.receipt_path` égal à `name`, comme la fonction) ; au-delà de 200 photos, ce
     compte baisse chaque heure.
6. Fusion develop → main (avance rapide, depuis origin/main), push sur main ; CI de main : tests puis image `latest` ;
   Dockhand la tire seul (~2 min) ; `deploy/update.sh prod` en repli seulement 5 min après l'image. Vérifier CHAQUE
   MINUTE que la prod sert le nouveau code : `/api/features` avec l'User-Agent « PartyStore » porte les clés `games` et
   `music` (absentes de l'ancien main) à `false` ; puis **Maintenance OFF** aussitôt.
7. Contrôles, User-Agent « PartyStore » : `/support`, `/events/terms?app=ios` et `/events/privacy?app=ios` (texte de
   l'app : politique « Mise à jour du 23 décembre 2026 », CGU « Version du 25 novembre 2026 », mêmes dates que les textes
   natifs du build ; ni jeux, ni musique, ni contacts, ni « Ton avis ») et
   `/.well-known/apple-app-site-association` de la prod (identifiant `GS2B6GA9JA.ch.bobycharbon.party`, exclusions /zicou,
   /events/terms, /events/privacy, /support…). Ne jamais poser SOUVENIRS_ENABLED / COVERS_ENABLED / AGENDA_ENABLED /
   PRONOS_ENABLED / COMPAGNON_ENABLED en prod.
8. **CDN des liens universels** : https://app-site-association.cdn-apple.com/a/v1/party.bobycharbon.ch (la copie que lit
   l'iPhone) doit servir le NOUVEAU fichier, avec les exclusions `/events/terms*`, `/events/privacy*` et `/support*`. Le CDN
   d'Apple peut garder l'ancien plusieurs heures : revérifier jusqu'à le voir, ne pas envoyer avant.
9. Le push sur main lance la CI TestFlight : build iPhone de l'app App Store (sans extension embarquée : l'archive échoue
   si une extension revient). **AUCUNE version tvOS** jointe à la 1.0.0 ; annuler l'exécution « Android → Play ». BETA depuis
   **main** (même `headSha`) : même binaire, seuls le nom, l'icône, le site et la base de TEST changent.
10. Recette Release (simulateur + vrai iPhone) avec Apple-test et Apple-test 2 sur la prod : TRY IT 1 à 3 des notes. Puis
    supprimer ce qu'elle a créé (événement de TRY IT 2, messages, signalements, billets des autres présents) et RETIRER
    l'accord IA d'Apple-test s'il a été donné.
    - **Étape de l'admin, lui seul** (Claude ne tape jamais ce code), AVANT le dernier `demo-redate --force` : se connecter
      une fois avec **Apple-test 2** (`+41 79 000 00 01`) sur la prod (app TestFlight ou app de prod), avec le code fixe
      d'Apple-test : c'est la preuve du « same code » des notes. Si la connexion échoue : ajouter ce numéro aux numéros de
      test de Supabase de la prod (Authentication › Providers › Phone › Test OTP, même code), puis réessayer.
    - **La veille de l'envoi, l'admin** ouvre avec Apple-test, sur la prod, les vrais événements PUBLICS à venir (liste,
      recherche, chaque fiche : texte ET couverture) : aucune boisson, drogue ni image suggestive ; il retire ou masque ce
      qu'il faut (le filtre de l'app ne lit que les mots, jamais les images).
    - JUSTE AVANT L'ENVOI, rejouer `2026-12-15-demo-redate-apply.sql --force` (soirée à 28 jours, aucune réponse ni billet
      d'Apple-test, CGU retirées, « Demandes (1) » refaite).
11. App Store Connect, version 1.0.0 :
    - build du point 9, attaché par le mode `submit` : le 216 (jeux) y est encore attaché, donc JAMAIS « Ajouter pour
      vérification » depuis l'écran avant que `check` affiche le build de main ;
    - captures : Media Manager › « View All Sizes » : la ligne iPhone 6,3 pouces doit montrer les captures 6,9 pouces
      réduites ; sinon, faire les mêmes captures en 1206 × 2622 et les ajouter à l'outil (le mode `screens` vide ce jeu) ;
    - **jamais de build tvOS** joint à la soumission de la 1.0 (ni version tvOS, ni build Apple TV) ; le workflow ne doit
      plus envoyer de tvOS sur main (correctif d'un autre lot du 23.12) : à l'exécution du point 9, vérifier qu'aucun job
      tvOS ne tourne ni n'envoie, sinon l'annuler ; un build tvOS déjà arrivé reste hors de la soumission ;
    - **captures** de la 1.0 (liste de `fiche-app-store.md` : 3 onglets, aucun écran de jeu ni de musique) et **vidéo
      d'aperçu supprimée** (6,9" et Duo) : workflow « App iOS → revue App Store », mode `screens` ;
    - **visuels créatifs** (en-tête 3840 × 1646 et image des résultats de recherche) : les RETIRER, dans la version 1.0.0
      ET dans l'Asset Library (ceux du 20.11 montrent jeux et musique, 2.3.14) : mode `check` (les lister), puis mode
      `visuals` (placements de la version, puis visuels non placés de l'Asset Library), puis `check` encore. FAIT le
      23.12 : les deux placements sont retirés ; Apple garde les deux fichiers dans l'Asset Library (déjà soumis une fois,
      409 ASSET_PREVIOUSLY_SUBMITTED_FOR_REVIEW), sans placement : ils ne s'affichent nulle part et ne partent pas en revue. Leurs fichiers (`docs/app-store/visuels/app-store-connect/`) sont retirés du dépôt (23.12) ;
    - fiche : `metadata-fr.json` (sous-titre « Événements, groupes et billets », description sans jeux, **texte
      promotionnel**, catégories **Style de vie** / **Réseaux sociaux**, classification par âge complète), envoyée par le
      mode `fill` (qui sort en erreur si Apple refuse un envoi) ; puis `check`, et relire toute la fiche à l'écran (nom,
      sous-titre, texte promotionnel, description, mots-clés, URL, catégories, âge) ;
    - **App Privacy** : les **14 types** du § 6, Contacts compris (numéros invités, graphe social) ; DÉCOCHER Other
      Diagnostic Data, Customer Support et Gameplay Content ; finalité App Functionality, plus **Analytics pour Product
      Interaction** (origine d'une inscription par un lien d'invitation, notée par la base : `app-store-connect.md` § 5) ;
    - **âge** : réponses du § 5 (`app-store-connect.md` § 4), 18+ ;
    - **notes** : `ios/appstore/review-notes.txt` envoyée par le mode `fill` (3915 octets + 23 retours à la ligne = 3938, au plus 3 950 ; App Store Connect compte 4 000
      octets ; `check` doit dire « = dépôt ») ; **guide PDF** `guide-revue-apple.pdf` du 23.12 joint par le mode `attach` (Attachment) ;
    - **compte de démo** inchangé (Sign-in information : `+41 79 000 09 99` + code fixe ; Apple-test 2 cité dans les notes) ;
    - **publication manuelle** (Version Release : « Manually release this version », `releaseType` MANUAL envoyé par `fill`) ;
    - puis l'envoi (accord à part de l'admin).
12. **Réponse dans le Resolution Center** (au message du refus 1.4.3, en anglais), à envoyer avec la soumission :

    > Hello, and thank you for your review. To resolve guideline 1.4.3, version 1.0 no longer contains any game, music
    > party or party bar: games and the music party are removed from the binary, and our server offers none of the three
    > to this app. The app now only covers real-world events: invitations, answers, QR tickets, chats, groups and shared
    > expenses. The demo accounts and an updated guide (PDF attachment) are in App Review Information. Best regards,
    > Ludovic Trombert — support@vendrediparty.ch

13. Pendant la revue : rien en prod, et develop GELÉ (un push sur develop change ce que sert la BETA ; pas de « Envoyer à
    Claude » non plus : claude-fix pousse sur develop).
14. Pendant ET après la revue : aucune promotion dans les annonces de l'admin (bandeau « Annonce et maintenance »,
    « Annonces admin » et leurs notifications) : Apple 4.5.4.

## Pour la 1.0.1 (relevé au tour 3 du 23.12, sans effet sur la revue)

- Politique (web `privacy.tsx` ET iPhone `PrivacyView.appSections`, mot pour mot) : le paragraphe « Invitation par lien »
  cite l'interrupteur « Invitations » ; son nom réel est « Invitation à un événement privé ». Texte compilé dans le
  binaire : corrigé avec le prochain build, jamais sur le web seul (écart entre les deux).
- iPad en mode compatible : FAIT le 23.12 côté serveur, sans nouveau build. La pastille des boutons de fenêtre (● ● ●)
  recouvrait « ‹ Événements » (toucher son début ouvrait ces boutons) ; `frameInsets` (app/static/events-shell.js) donne
  40 pt de plus en haut au module quand le User-Agent dit « iPad » et « PartyApp-iOS/ ». Vérifié dans le simulateur iPad
  (iOS 27.2) : retour à la liste aux 4 endroits, iPhone inchangé au pixel près. Reste à voir sur un vrai iPad ; en
  natif (1.0.1), adopter les guides de mise en page qui évitent ces boutons.

## 1. Avant tout : la production

### Plan de mise en prod du 27.11 (lot `develop` 03357b5c ; topo : `topo-version-apple-27-11.md`)

- [x] `20261127090000` (présences : suppression du compte d'un organisateur) : **DÉJÀ EN PROD le 27.11**
      (`2026-11-27-presences-suppression-compte-apply.sql`).
- [x] `20261126150000` (présences sans compte) : **DÉJÀ EN PROD le 27.11**
      (`2026-11-26-presences-sans-compte-apply.sql`). Il a réécrit `event_changed`, `event_guest_list`, `apply_waitlist`,
      `event_attendance`, `public_event`, `chat_event_cards` et étendu `invite_preview`.
- [ ] Fichiers restants, **dans cet ordre**, par `python3 supabase/tools/apply_prod.py supabase/prod/<fichier>-apply.sql` :
      1. `2026-11-23-recherche-numero` (20261123090000)
      2. `2026-11-23-reglages-groupe-admin` (20261123110000)
      3. `2026-11-26-recherche-personnes-1h` (20261126100000)
      4. `2026-11-26-invitation-pot-commun` (20261126120000)
      5. `2026-11-26-pot-cgu-signaler` (20261126130000)
      6. `2026-11-26-pot-paiement-geste` (20261126140000)
      7. `2026-11-26-pot-filtre-paiement-purge` (20261126160000)
      8. puis `2026-11-26-demo-nettoyage` (20261126110000, données de la démo)
      9. puis `2026-11-27-coorganisateurs-apercu-groupe` (20261127100000 : `co_organizer_suggestions` et
         `group_invite_preview` réécrites EN ENTIER, aucune ancre ; d'après le contrôle du 27.11). Ancres de la prod
         PAS revérifiées pour ce fichier (aucune `position(…)` à vérifier) ; dans le dépôt, aucun des fichiers 1 à 8 ne
         touche ces deux fonctions (vérifié le 27.11).
      10. `2026-11-27-suppression-blocage` (20261127110000) : **PRÊT** (fichiers apply + rollback dans `supabase/prod/`,
         testés sur TEST le 27.11 ; aucune fonction commune avec les fichiers 1 à 9 : n'importe quel ordre). Blocage qui
         empêche d'être noté présent ou ajouté en co-organisateur ; suppression du compte d'un membre de l'équipe qui a
         validé l'événement d'un autre ; plus de trace du compte supprimé (qui amène quoi, groupes d'un événement, photo de groupe). Sans lui en prod : retirer de B4.5 / B7 du guide (et du tutoriel 3.5) la phrase
         sur « noté présent » par une personne bloquée, puis régénérer le PDF.
      11. `2026-11-27-blocage-suite` (20261127120000) : **PRÊT**, à appliquer EN DERNIER (après 2, 5 et 10 : ils redéfinissent
         `join_group_by_link` / créent `guard_coorganizer_block`). Blocage avec le créateur d'un événement ou d'un groupe,
         co-organisateurs retirés par un blocage, lien de groupe et ancien lien d'événement refusés en blocage, plus « et photo ».
      12. `2026-11-27-filtre-sosies` (20261127130000) : **PRÊT** (apply + rollback, testés sur TEST le 27.11 ; redéfinit
         seulement `private.mod_normalize` et `private.mod_hit`, aucune fonction commune avec 1 à 11 : n'importe quel ordre).
         Filtre commun : lettres cyrilliques / grecques sosies et formes NFKC (« Cоnnard », pleine chasse) refusées.
      13. `2026-11-27-blocage-pot-commun` (20261127140000) : **PRÊT** (apply + rollback, testés sur TEST le 27.11 :
         `tests/supabase_live/test_blocage_pot_commun_live.py`, retour arrière essayé puis réapplication). À appliquer
         APRÈS les fichiers 4 à 7 (ancres prises sur leur état : sans `show_payment`, il refuse et rien n'est modifié) et
         après 11 ; son retour arrière passe AVANT celui de 6. Redéfinit par ancre `tc_group_json`, `tc_join_info`,
         `tc_save_expense`, `tc_event_sync`, `flush_rsvp_digests` et la règle de lecture de `tc_payment`. Pot commun en
         blocage : « Personne bloquée », titre / note / ticket des dépenses de l'autre cachés, pas de moyens de paiement,
         montants gardés, dépense de l'autre non modifiable, pas d'ajout d'office d'un « Présent » en blocage avec le
         créateur du pot ; résumé des réponses sans la personne en blocage avec l'organisateur. Ancres vérifiées le 27.11
         en lecture seule contre la prod (état prod + fichier 6 = état de TEST, à l'octet ; `tc_join_info`,
         `flush_rsvp_digests` identiques ; `tc_save_expense` ne diffère que par `require_terms` du fichier 5).
      14. `2026-11-27-blocage-notifications-pot` (20261127150000) : **PRÊT** (apply + rollback, testés sur TEST le 27.11 :
         `tests/supabase_live/test_blocage_notifications_pot_live.py`, retour arrière essayé puis réapplication, état
         identique à l'octet). À appliquer APRÈS les fichiers 5, 6 et 10 (mêmes fonctions, ancres indépendantes : chacun
         garde celle de l'autre) ; son retour arrière passe AVANT les leurs et refuse s'il existe déjà des signalements
         `tc_group` / `tc_member`. Redéfinit par ancre `drop_blocked_notification` (plus aucune notification qui vient
         du créateur d'un événement ou l'annonce — new_event, event_changed, poll_new, poll_nudge, reminder, date_fixed,
         private_invite, rsvp_set, coorganizer_added, bar_changed — quand il est en blocage avec le destinataire, envois de
         pg_cron compris, d'après `events.created_by` ; chat, bar, paiements, billets, souvenirs, modération gardés), `report_snapshot`, `moderation_hide`, `notify_new_report`,
         `notify_content_hidden` et la contrainte `content_reports_target_kind_check` (+ `tc_group`, `tc_member`, ancre
         'pet_word', tous les types en place gardés). « Signaler » le nom d'un Pot commun et le prénom d'un membre (iPhone,
         nouveau build). Ancres vérifiées le 27.11 en lecture seule contre la prod (`  return new;\nend`, `elsif p_kind in
         ('profile', 'profile_photo') then`, `elsif r.target_kind = 'profile' then`, `else 'Zicou' end)`, `else 'Un contenu
         que tu as publié a été retiré' end`, 'pet_word' : toutes présentes) ; serveur : `app/moderation_api.py` (KINDS)
         déployé avec.
      15. `2026-11-27-haine-suicide-phrases` (20261127160000, version du lot 15b) : **PRÊT** (apply + rollback, testés
         sur TEST le 27.11 : `tests/supabase_live/test_haine_suicide_live.py` et `test_moderation_live.py`, verdicts de la
         base = verdicts Python ligne à ligne, surnom et message refusés, phrases ordinaires acceptées ; retour arrière
         essayé (121 motifs, empreinte md5 de la prod à l'identique) puis réapplication). À appliquer APRÈS 12
         (`filtre-sosies`, qui redéfinit `mod_hit`) ; ne redéfinit aucune fonction, réécrit seulement la table
         `private.moderation_patterns` (121 → 131 motifs). Ancre vérifiée le 27.11 en lecture seule : la prod a toujours les
         121 motifs de 20261104200000. Filtre COMMUN (surnoms, groupes, messages, événements, jeux) : sale(s) / mort(s) aux /
         à mort les / gazer, exterminer les + groupe, groupe + « à la chambre à gaz », « Négresse », hitler*, nazi,
         gestapo, kkk, ku klux klan, daech, swastika, croix gammée refusés. Lot 15b : « dehors », « au four », « je déteste
         les », « tuer les » et l'incitation au suicide refusaient des phrases ordinaires (« Va te tuer à la tâche ») : ils
         ne valent que pour les joueurs de l'app (STORE_ONLY, serveur). Serveur (`app/moderation_terms.py`) déployé avec.
      16. `2026-11-27-audit-compte-supprime` (20261127170000) : **PRÊT** (apply + rollback, testés sur TEST le 27.11 :
         `tests/supabase_live/test_audit_compte_supprime_live.py`, `test_suppression_compte_cascade_live.py`,
         `test_member_admin_live.py` ; retour arrière essayé (définitions d'origine retrouvées, md5) puis réappliqué).
         N'importe quel ordre après 1 à 15 : aucun autre fichier ne touche `member_audit`, `private.audit` ni
         `private.audit_account_deleted`. Apple 5.1.1(v) : à la suppression d'un compte, ses lignes du journal des membres
         perdent identifiant, surnom (« Compte supprimé »), `phone_end` et appareil (déclencheur AFTER
         `zz_audit_account_forget` + `private.audit` pour les lignes écrites par les cascades) ; ses notifications
         `data.member` chez les autres partent ; rattrapage des comptes déjà supprimés (IRRÉVERSIBLE, voulu) ; purge à
         12 mois (pg_cron `member-audit-tick`, 4 h 41). Ancre vérifiée le 27.11 en lecture seule : `private.audit` et
         `private.audit_account_deleted` identiques sur prod et TEST (md5 contrôlé par le fichier, refus sinon). Politique
         (web et iPhone, nouveau build) : notifications déjà reçues par d'autres gardées 90 jours. Prod : rattrapage = 14 lignes
         (3 account.deleted, 3 account.created, 2 account.login, 2 group.add, 2 group.remove, 1 rsvp, 1 role ; compté le 27.11).
      17. `2026-11-28-mini-profil-contact` (20261128090000) : **PRÊT** (apply + rollback ; appliqué et essayé sur TEST le
         28.11 dans une transaction annulée : deux comptes Guest, `member_mini` « none », empreinte juste « request »,
         empreinte fausse « none » + 1 échec noté, sans empreinte « none » ; retour arrière essayé (fonction retirée) puis
         apply rejoué, même résultat). Nouvelle fonction seulement
         (`member_mini_contact`), aucune ancre : n'importe quel ordre. Contact du répertoire inscrit sur Party : le
         mini-profil propose la demande de message au lieu de « Tu ne peux pas lui écrire pour l'instant », et la personne
         apparaît dans « Tes contacts sur Party » (recette de nuit du 28.11, notes de revue). Même plafond d'empreintes
         qu'`open_direct_chat` (20 fausses / 24 h). Serveur (`app/chat_rpc.py`, RELAY) et nouveau build iPhone avec.
      18. `2026-11-28-depense-mienne` (20261128100000) : **PRÊT** (apply + rollback, testés sur TEST le 28.11 :
         `tests/supabase_live/test_depense_mienne_live.py` et `test_blocage_pot_commun_live.py` ; retour arrière essayé
         (définition d'origine retrouvée, md5) puis réapplication, rejoué sans effet). À appliquer APRÈS le 13
         (`blocage-pot-commun`). Redéfinit par UNE ancre `private.tc_group_json` (`'split_mode', e.split_mode,
         'created_at', e.created_at,`, partie « expenses » : vérifiée le 28.11 en lecture seule : `regexp_count` = 1 en prod,
         non touchée par les fichiers 6, 13 et 14) : chaque dépense porte `mine` (created_by = moi). Serveur (`app/tricount.py`
         la transmet) et nouveau build iPhone : « Signaler la dépense / le ticket » caché sur sa propre dépense (menu et
         éditeur ; la base refusait « self »), proposé sur celle saisie par un autre et payée par moi. Sans ce fichier,
         l'app garde la règle du payeur.
      19. `2026-11-28-invitations-groupe-signaler` (20261128110000) : **PRÊT** (apply + rollback, testés sur TEST le 28.11 :
         `tests/supabase_live/test_invitations_groupe_signaler_live.py` dans une transaction annulée ; retour arrière
         essayé pour de vrai (md5 d'origine de `my_group_invitations` retrouvé) puis réappliqué, rejoué sans effet). À
         appliquer APRÈS le 6 (`pot-paiement-geste`, seul à créer `private.group_report_snapshot` ; sans lui, refus et rien
         n'est modifié) ; en dernier. Son retour arrière passe AVANT celui du 6. Par ancre (une fois chacune) :
         `public.my_group_invitations` (`    and not exists (select 1 from public.member_group_members m where m.group_id =
         g.id and m.user_id = auth.uid());` : vérifiée le 28.11 en lecture seule, prod = TEST avant le fichier, md5
         e5dae488… ; aucun des fichiers 1 à 18 ne la redéfinit) ne montre plus une invitation si je suis en blocage avec
         qui invite ou le créateur du groupe ; `private.group_report_snapshot` (` or private.manages_group(mg.id));`, texte
         du fichier 6) permet « Signaler » le groupe à qui a une invitation en attente. Apple 1.2 : sous chaque invitation
         reçue (web `/groups`, iPhone Réglages › Groupes, nouveau build), « 🚩 Signaler · Traité sous 24 h · support@… » ;
         sans ce fichier, la base refuse et l'écran propose le signalement par e-mail.
      20. `2026-12-16-evenements-finitions` (20261216100000) : **PRÊT** (apply + rollback, testés sur TEST le 16.12 :
         `tests/supabase_live/test_evenements_finitions_live.py`, cas permis et refusés ; retour arrière essayé (md5 de la
         prod du 16.12 retrouvés à l'octet) puis migration rejouée). Réécrit EN ENTIER `private.poll_result_rows`,
         `private.guest_group_card`, `public.take_group_join_note`, `private.moderate_event_place` et le déclencheur
         `events_place_moderation` ; aucun des fichiers 1 à 19 n'y touche (n'importe quel ordre parmi eux), mais AVANT
         `2026-12-15-demo-redate`. Le fichier compare les md5 de la prod à ceux du 16.12 (lecture seule) : s'ils ont changé,
         rien n'est fait. Mini-sondages : un Guest / Guest+ (comptes de démo) invité voit enfin les résultats, selon
         « résultats après le vote » (« Les résultats s'affichent après ton vote. » disparaît après le vote, sans changement
         web) ; carte « Rejoindre aussi le groupe » : le surnom de l'organisateur, plus son prénom (sauf s'il montre son
         nom) ; adresse du lieu et précision du prix passent le filtre commun (seulement un texte nouveau ou modifié).
      21. `2026-12-16-filtre-menaces` (20261216110000) : **PRÊT** (apply + rollback, testés sur TEST le 16.12 :
         `tests/supabase_live/test_filtre_menaces_live.py`, verdicts de la base = verdicts Python ligne à ligne, nom et
         message ; retour arrière essayé (131 motifs, même empreinte) puis migration rejouée deux fois). À appliquer APRÈS
         le 15 (`haine-suicide-phrases`) : le fichier attend ses 131 motifs (empreinte `131:30cbd2f5…`, contrôlée), sinon rien
         n'est fait ; AVANT `2026-12-15-demo-redate`. Ne redéfinit aucune fonction : réécrit seulement
         `private.moderation_patterns` (131 → 153 motifs). Filtre COMMUN (surnoms, groupes, messages et demandes de message,
         événements, Pot commun, jeux) : menaces (« je vais te tuer / te violer », « on va la violer »), incitation au
         suicide (« kys », « kill yourself », « suicide-toi », « Tue-toi » / « Va te pendre » quand ils font tout le texte),
         propositions sexuelles (« plan cul », « photo nue », « montre tes seins ») et vente de drogue (« je vends de la
         coke », « ecsta dispo ») refusées ; les faux refus du lot 15b restent acceptés. Serveur (`app/moderation_terms.py`)
         déployé avec. Le refus dit « propos haineux » pour une menace ou une vente de drogue (la base ne connaît que haine /
         sexuel / insulte).
      22. `2026-12-16-invitations-numero-purge` (20261216120000) + événements (20261223100000, même fichier depuis le
         23.12) : **PRÊT** (apply + rollback, testés sur TEST : groupes le 16.12,
         `tests/supabase_live/test_invitations_numero_purge_live.py` ; événements le 23.12,
         `tests/supabase_live/test_evenements_numero_purge_live.py` ; comptes et numéros de test dans des transactions
         annulées ; retour arrière essayé (md5 de la prod du 23.12 retrouvés) puis fichier et migrations rejoués).
         Groupes : nouvelles fonctions et déclencheurs seulement. Événements : réécrit EN ENTIER `private.invited_by_phone`,
         `private.invited_in_person` (une ligne de plus : `private.event_phone_guests`) et la règle « voir les numéros
         invités » ; aucun des fichiers 1 à 21 n'y touche ; le fichier compare les md5 de la prod à ceux du 23.12, sinon rien
         n'est fait. N'importe quel ordre après 1 à 21, AVANT `2026-12-15-demo-redate`. « Inviter le numéro » d'un groupe
         et « Inviter par numéro » d'un événement : à l'inscription avec ce numéro, l'invitation passe sur le compte et le
         numéro est effacé ; effacé aussi avec le groupe ou l'événement, avec le compte de qui a invité, dès que
         l'invitation n'est plus en attente (événement annulé) et au plus tard 90 jours après (événement daté : dès son
         lendemain) ; pg_cron `group-invites-phone-purge` et `event-invites-phone-purge`, chaque heure. Un numéro qui a
         déjà un compte n'est jamais révélé (le compte garde l'événement sans numéro) ; seul qui l'a saisi relit le numéro.
         Prod lue le 23.12 : `public.event_phone_invites` et les numéros de `private.group_invitations` vides.
         AVEC la phrase de la politique de confidentialité (web et iPhone, nouveau build).
- [ ] **Revérifier les ancres contre la prod avant d'appliquer** (150000 a réécrit event_changed, event_guest_list,
      apply_waitlist, event_attendance, public_event, chat_event_cards, invite_preview).
      **Fait le 27.11 en LECTURE SEULE** (`sbq.py prod`, `pg_get_functiondef` de la prod ; photo du 27.11, à refaire si
      quoi que ce soit est appliqué entre-temps) :
      - les **32 ancres** des fichiers 1 à 7 (`position(…)` / `replace(…)` : my_groups_overview, invite_preview, les 7
        `tc_*` de pot-cgu, report_snapshot, moderation_hide, notify_new_report, notify_content_hidden, report_content,
        moderation_copy_evidence, tc_group_json, tc_event_sync, tc_create, tc_join, moderate_tc_text, event_pay_info,
        expire_chat_photos, contrainte `content_reports_target_kind_check` ('pet_word')) sont **toutes présentes, une fois
        chacune**, et **aucune n'est déjà appliquée** (aucune marque « déjà fait » en prod) ;
      - parmi les 7 fonctions de 150000, **seule `invite_preview` est touchée**, par ancre (`'allow_maybe', ev.allow_maybe,`),
        et cette ancre est **toujours là** après 150000 ; **aucun fichier ne réécrit en entier** une des 7 ;
      - les fonctions réécrites EN ENTIER par 1 à 3 (search_phone, 24 fonctions des groupes, group_people_search) ne sont
        touchées ni par 150000 ni par les migrations du 25.11 en prod ;
      - quand deux fichiers touchent la même chose (report_snapshot, moderation_hide, notify_new_report, contrainte
        'pet_word', tc_create, tc_join), le 1er garde l'ancre dont le 2e a besoin : l'ordre 5 puis 6 tient ;
      - `join_group_by_link` / `join_event_by_link` : le texte « prénom, surnom et photo) » est là (remplacement facultatif) ;
      - `demo-nettoyage` : ses conditions de départ sont **toujours vraies** (bar de la démo : 3 articles, 5 lignes de
        journal, aucune commande ; Apple-test « Absent » au Paintball du 19.11 ; billets de la démo encore éteints).
      **Résultat : aucun souci d'ancre, rien à corriger.**
- [ ] Puis redéployer les fonctions **send-push** et **send-web-push** (dernière version de `develop` / `main`).

- [ ] **Refus 1.4.3 (25.11)** : branche `fix-143` en prod ; avec l'User-Agent « PartyStore », l'écran Jeux n'a ni « 🍻 Alcool »,
      ni gorgée ni « ⭐ Mode points », ni Pyramide / Je n'ai jamais / Qui de nous ? / Roulette / Beer pong / Biskit /
      Purify Test / Casino / Blackjack, ni mode Hot / Mix, ni thème WTF ; un code de Pyramide créée sur le web répond 403 ;
      la barre d'onglets n'a pas « Musique » ; Jeux › Code à 6 chiffres ouvre la soirée Musique ; `/api/features` répond `bar: false` à l'app
      App Store (et à tout appel natif `X-Party-Native: ios` en prod) ; `supabase/prod/2026-11-25-demo-sans-alcool-apply.sql`
      appliqué ; fonction `send-push` redéployée (aucune notification du bar vers l'app App Store). Tour 2 : avec « PartyStore »,
      `/api/features` répond aussi `pronos: false`, `agenda: false`, `patates: false` (même si le site les allume) ;
      `https://party.bobycharbon.ch/support` répond 200 ; `/events/terms?app=ios` et `/events/privacy?app=ios`, ouvertes dans
      Safari, n'ont ni bar, ni alcool, ni Pronos.
- [ ] Code de la soirée Musique à **6 chiffres** : l'actuel code de prod a encore 4 chiffres (gardé sur le web) ; l'hôte
      tire un nouveau code (Admin de la soirée › Nouveau code) avant l'envoi, sinon l'app ne peut pas rejoindre la soirée
      par le champ Code (4 chiffres = un jeu ; le QR marche toujours). Si une soirée Musique reste ouverte pendant toute la
      revue, ajouter « Music demo code: XXXXXX » aux notes (moins de 4 000 caractères) ; sinon les notes disent qu'elle exige
      un hôte avec Sonos.
- [ ] Profil de l'admin (auteur du message privé de démo) : son surnom contient U+F8FF (logo Apple sur un iPhone) et 🇨🇭 ;
      le renommer (« Boby ») dans l'app avant l'envoi, ou appliquer `supabase/prod/2026-11-25-surnom-sans-logo-apply.sql`
      (accord de l'admin ; il refuse de finir s'il reste un U+F8FF).
- [ ] Tour 3 (25.11) : `supabase/prod/2026-11-25-cgu-apply.sql` appliqué AVEC le déploiement (CGU du 25 novembre 2026,
      celles qu'affichent la web et le nouveau build ; remplace le fichier du 18.11) ; un billet ajouté à Cartes montre
      « Contact » au dos ; avec « PartyStore », `/api/purity/leaderboard` répond 404 et « Mes stats de jeu » n'a que
      Méninges ; « Partager › Party » (nouveau build) ne propose que « Créer l'événement ».
- [ ] NOUVEAU build Release compilé depuis `main` après la fusion de `fix-143` (jamais le 216 : ses CGU, sa confidentialité,
      ses stats Purify, son action rapide Musique, ses emojis 🍻 🍷 et son extension de partage Musique sont dans le binaire).
- [ ] Captures 6,9" et Duo : **fait le 23.12 (lot F, version 1.0)** : 3 onglets (Événements, Discussions, Réglages), les 10 écrans de `fiche-app-store.md`, ni jeu ni musique. RESTE : les envoyer (`tools/appstore_submit.py screens`, qui retire aussi les anciennes) et supprimer l'ancienne vidéo d'aperçu (6,9" et Duo) dans App Store Connect.
- [ ] Tour 4 (25.11) : `2026-11-25-surnom-sans-logo-apply.sql` retire aussi U+F8FF des 27 notifications déjà envoyées
      et (tour 7) des 3 noms du Pot commun (`tc_members`, dont « Cobalt Project Paintball ») ; contrôle : 0 ligne
      `notifications` / `tc_members` avec chr(63743). Son retour arrière ne remet PAS les notifications (leur texte n'entre
      jamais dans le dépôt public) ; ~~vidéo Musique jointe~~ : abandonnée le 26.11 (les notes ne promettent plus de
      vidéo, « see attached video » retiré) ; le jour de l'envoi, valider dans l'heure toute proposition d'Apple-test (les événements publics passent par la
      modération) ; PDF du guide régénéré (partie B).
- [ ] Tour 5 (25.11) : AUCUNE version tvOS (app Apple TV « Party », même identifiant) jointe à l'envoi de la 1.0.0 iOS :
      elle affiche encore « 🍻 Boit », « 🍺 gorgées » et « Un shot » (ios/PartyTV, binaire). Avant toute version tvOS : nouveau
      build qui cache ces lignes. Retirer Apple-test du « Cobalt Project Paintball » (vrai événement, vraies personnes) :
      il ne garde que la démo et « Démo Apple ». Vérifier où est hébergé le serveur (IP chez Orange France) : la confidentialité
      dit désormais « chez l'éditeur, en France » ; si c'est faux, corriger privacy.tsx et SignInView.swift avant l'envoi.
      Vidéo Musique : abandonnée, « see attached video » retiré des notes le 26.11 (test `test_round_four_review_notes_*`
      adapté). Nouveau build : Pronos, Agenda, Zicou et bar éteints dans l'app quoi que dise le
      serveur ; Pot commun « Rembourser » ; Apple TV sans ligne « Boit » / gorgées (pour une future version tvOS).
- [ ] Tour 6 (25.11) : filtre des événements publics de l'app élargi (happy hour, afterwork, pinte, Oktoberfest, ti-punch,
      binouze, pub crawl, margarita, shooters, Ricard, Heineken, chicha, narguilé, vapoter, puff, Jäger, pils, IPA ;
      `DRINK_RE` + `storeEvents.ts`) : pendant la revue, ne valider AUCUN nouvel événement public qui parle de boisson.
      « Anniversaire de P-A, Maxou et Boby » (sondages sur l'alcool fort) : le passer « Sur invitation » ou retirer ses deux
      sondages ; « S'Beer » et « Soirée Halloween » (passés) : les archiver ou annuler ; jamais Apple-test invité à ces
      événements. Clé `storage_secret_key` à AJOUTER par l'admin dans le coffre Supabase de prod (absente au 25.11 : sans
      elle, `chat_files_gc` n'efface rien et les photos / vocaux des comptes supprimés restent, contrairement à la
      politique) ; contrôle : une ligne dans `private.chat_files_gc_runs` après le démarrage du serveur. Avis confiés à
      l'IA : le dépôt `BobyCharbon/sonos-vendrediparty` est PUBLIC ; passer le dépôt en privé, ou mettre `GITHUB_REPO` sur
      un dépôt privé à part (la politique dit seulement « copié sur GitHub »). Guide PDF régénéré au tour 6 (B2, B4.3,
      B4.4 : publication directe dans « Démo Apple », validation pour public / sur invitation ; index des jeux 4.7.4).
- [ ] Tour 7 (25.11) : `supabase/prod/2026-11-25-pot-commun-filtre-apply.sql` appliqué AVEC le déploiement (Pot commun
      filtré : noms, titres, notes ; testé sur la base de TEST). Accord IA version 4 (« Modifier avec l'IA » cité, contrôle tour 7 ; avant : version 3, « publié sur GitHub, où tout le monde
      peut le lire ») : chacun le redonne avant le prochain envoi à l'IA ; si le dépôt passe en privé, le texte reste vrai
      par excès (on peut le rendre plus court plus tard, version 4). Fiche : section « ET AUSSI » de `metadata-fr.json`
      recopiée dans App Store Connect (extension Partager › Party, 4.4 ; 26.11 : plus de puce Musique / Activité en direct). Historique de
      `fix-143` réécrit le 25.11 (les 27 notifications sorties du retour arrière) : vérifier avant tout push que
      `git log -p origin/main..fix-143 -- supabase/prod/2026-11-25-surnom-sans-logo-rollback.sql | grep -c "update public.notifications"`
      vaut 0.
- [ ] Tour 8 (26.11, contrôle de la prod, textes corrigés sur develop) : notes, guide PDF, fiche, tutoriel et politique
      de confidentialité corrigés (plus de « see attached video », plus de « ✨ IA » sur la fiche, « photos and voice
      messages can be sent », plus de « mini-sondages » ni de puce Musique / Activité en direct dans la description,
      « Paying unlocks nothing » remplacé par le billet QR remis une fois le paiement confirmé, plus de « quick action »,
      « signalements lus et traités par l'éditeur sous 24 heures », « Ton avis » écrit à l'équipe de Party). Pot commun
      (décision de l'admin) : l'entrée automatique est GARDÉE (Présent à un événement avec pot = membre ; on le quitte dans Réglages › Pot commun ; « Pas présent » ne retire PAS du pot) ;
      B4.17 et la politique le disent. Politique du 26 novembre 2026 : Supabase (société américaine, données à Zurich) dans
      les transferts, empreinte des contacts plus dite « irréversible », surnoms envoyés à l'assistant IA, journal de
      connexion gardé 12 mois et recherches de personnes 1 heure. RESTE À FAIRE avant l'envoi :
      - [ ] la purge à 12 mois d'`audit.jsonl` et à 1 h de `group_search_log` est EN PLACE en prod (agent « serveur » du
            26.11) ; sinon retirer ces deux durées de la politique (web et iPhone) avant l'envoi ;
      - [ ] captures 6,9" et Duo : **fait le 23.12 (lot F, version 1.0)** : 3 onglets (Événements, Discussions, Réglages), les 10 écrans de `fiche-app-store.md`, ni jeu ni musique ; ancienne vidéo d'aperçu SUPPRIMÉE dans App Store Connect
            (aucune nouvelle vidéo) ; vérifier qu'aucune ancienne image ne reste en ligne ;
      - [ ] guide PDF joint = celui du **16.12** (14 pages, régénéré depuis la partie B) ; notes recopiées (3977 caractères ; 3991 depuis le tour 7 du 27.11 ; 3969 depuis le contrôle du 28.11 ; 3951 depuis le 15.12, prénoms tapés ; 3964 depuis le 16.12 ; **3953 depuis le 16.12 au soir : sous 4 000 même si chaque retour à la ligne compte double (3 979)**) ;
      - [ ] clé `storage_secret_key` AJOUTÉE par l'admin dans le coffre de prod (contrôle : `private.chat_files_gc_runs`) ;
      - [ ] dépôt GitHub `BobyCharbon/sonos-vendrediparty` passé en PRIVÉ (ou `GITHUB_REPO` sur un dépôt privé à part) ;
      - [ ] nouveau build iPhone : la politique native (`SignInView.swift`) est celle du 26.11, mot pour mot la page web.
- [ ] Contrôle Apple, tour 1 (26.11, textes de soumission) : notes (3994 caractères à l'époque), guide PDF (B4.3 : « Sur invitation »
      puis « Démo Apple · 2 » ; B4.14 : case « J'ai 18 ans ou plus… » vérifiée par le serveur, prénoms filtrés même changés
      en cours de partie ; B4.16 : Pot commun aussi pour qui est noté Présent par l'organisateur, dépenses et photos de
      tickets avec CGU et « Signaler » ; numérotation B4.12 corrigée) ; plus aucune Activité en direct promise (musique
      impossible à essayer sans l'hôte, 2.1) ; la Musique reste décrite, sans démo, pour ne rien cacher (2.3.1) ; aucune
      mention de Souvenirs (éteints dans l'app App Store). Couverture d'événement : la fiche AFFICHE la couverture posée
      par l'assistant IA (gardée sur notre serveur) ; seul l'ÉDITEUR de couverture est absent de l'app App Store. RESTE À
      FAIRE avant l'envoi :
      - [ ] captures 6,9" et Duo : **fait le 23.12 (lot F, version 1.0)** : 3 onglets (Événements, Discussions, Réglages), les 10 écrans de `fiche-app-store.md`, ni jeu ni musique ; aucune boisson, données fictives ;
      - [ ] vidéo d'aperçu SUPPRIMÉE dans App Store Connect (6,9" ET iPhone Duo) ;
      - [ ] clé `storage_secret_key` ajoutée dans le coffre Supabase de prod (contrôle : `private.chat_files_gc_runs`) ;
      - [ ] dépôt GitHub passé en PRIVÉ ;
      - [ ] connexion d'« Apple-test 2 » ET d'« Apple-test » testée LE JOUR de l'envoi ;
      - [ ] `supabase/prod/2026-11-26-demo-nettoyage-apply.sql` appliqué (contrôle : migration `20261126110000` en prod) ;
      - [ ] couverture de l'événement « Verknipt » vérifiée / remplacée (aucune boisson visible) ;
      - [ ] lien Shotgun de « Hard Boat » nettoyé : sans paramètre `uhandle` ni `utm_*` ;
      - [ ] App Privacy : **Payment Info** cochée (IBAN) ; manifeste : `NSPrivacyCollectedDataTypePaymentInfo` y est
            (27.11 : 17 types en tout avec Search History, voir § 6).
- [ ] **Contrôle du 27.11 (textes, lot 6) — LE JOUR DE L'ENVOI** :
      - [ ] sur la base de TEST, avec un compte jetable : faire TRY IT 1 à 3 de la partie A (Présent à un événement +
            billet remis, événement « Sur invitation » d'un groupe publié, message + « Signaler » dans un groupe) ET créer
            un pot (Réglages › Pot commun › Nouveau pot commun, une dépense), puis **supprimer ce compte pour de vrai**
            (Réglages › Gérer mon compte › SUPPRIMER › Supprimer définitivement mon compte) : la suppression doit passer, sans message de connexion ;
      - [ ] code fixe d'« Apple-test 2 » vérifié en s'y connectant (B2 dit « same fixed code as the first demo account ») ;
      - [ ] manifeste du build choisi : **14 types** (23.12), `NSPrivacyCollectedDataTypeSearchHistory` et
            `NSPrivacyCollectedDataTypeContacts` compris, Analytics pour Product Interaction (§ 6) ; sinon refaire l'archive,
            jamais un App Store Connect différent du manifeste ;
      - [ ] `20261127110000` (suppression-blocage) en prod : sinon retirer du guide (B4.5, B7) et du tutoriel (3.5) la phrase
            « noté présent / ajouté en co-organisateur » par une personne bloquée, et régénérer le PDF ;
      - [ ] `20261127100000` en prod (co-organisateurs liés, aperçu d'un lien de groupe : B4.5, B7) ;
      - [ ] feuille « Signaler » : contact support@vendrediparty.ch et « 24 h » visibles (web : contact après l'envoi ;
            iPhone : « Traité sous 24 h · support@ », lot 6 iPhone d7d4fddf) ; sinon corriger B7 et régénérer le PDF ;
      - [ ] politique de confidentialité du **28 novembre 2026** (web et nouveau build, mot pour mot) ; guide PDF du 27.11 joint ;
      - [ ] `docs/app-store/topo-version-apple-27-11.md` relu (commits depuis 03357b5c).
- [ ] **Contrôle Apple, tour 7 (27.11, textes, lot 13C)** :
      - [ ] Musique : la partie A et B4.15 PROPOSENT à Apple de lancer une soirée sur demande (« we run one on request »,
            code envoyé seulement dans la réponse App Review, jamais dans les notes) : pendant toute la revue, l'admin doit
            pouvoir lancer une soirée Musique (Sonos) et répondre dans l'heure ; sinon retirer cette phrase et régénérer le PDF ;
      - [ ] 2.5.19 : B5 dit que Pronos, Agenda, Souvenirs, Zicou (companion), le panneau des cartes secrètes de la
            Pyramide et l'écran du Purify Test ne sont pas compilés dans ce build (15.12 : Zicou sous `#if BETA`, cartes
            sous `#if BETA || E2E_HOOKS`, plus de `zicouBuild`) ; la partie A dit Pronos, Agenda, companion, Souvenirs « Not in
            this version ». Si le build
            choisi change cela, corriger ce texte ;
      - [ ] 4.7.4 : un seul lien universel (`?tab=games`) gardé, aucun `?tab=games&open=<jeu>` dans le code ; le jour où il
            existe, mettre un lien par jeu dans B4.14 ;
      - [ ] notes : l'extension s'appelle « Party ! » dans le menu Partager (`PARTY_DISPLAY_NAME`), « Partager dans Party »
            en titre ; la fiche garde « Partager › Party » (test du tour 5) ;
      - [ ] garder 0 groupe 🍻 / 🍷 auquel Apple-test appartient et Apple-test / Apple-test 2 hors des Membres Vendredi
            Party (emoji brut des groupes natifs et filtre « à boisson » limité aux événements publics, angle argent) ;
      - [ ] politique (web = iPhone) : durée des avis et copie GitHub (« Combien de temps »), prénom ou surnom conseillé pour
            les présences notées à la main ; recopiée dans le nouveau build.
- [ ] **Contrôle Apple, tour 2 (26.11) — LE JOUR DE L'ENVOI**, dans cet ordre :
      - [ ] se connecter avec **Apple-test** ET **Apple-test 2** (app TestFlight du build choisi) ; « Demandes (1) » visible
            chez Apple-test ;
      - [ ] dates de la démo : la soirée du **12.12** est PASSÉE et la demande d'Apple-test 2 serait purgée vers le
            **20.12** : `2026-12-15-demo-redate-apply.sql` les remet à neuf (soirée à 28 jours, demande datée du jour) ;
            le jour de l'envoi, le rejouer avec `--force` si la soirée est à moins de 14 jours ;
      - [ ] dépôt GitHub passé en **PRIVÉ** (ou `GITHUB_REPO` sur un dépôt privé à part) ;
      - [ ] App Privacy : les **14 types** du manifeste cochés (Search History et Contacts compris), ni plus ni moins (§ 6 et `ios/appstore/app-store-connect.md` § 5) ;
      - [ ] clé `storage_secret_key` ajoutée dans le coffre Supabase de prod (contrôle : une ligne dans
            `private.chat_files_gc_runs`) ;
      - [ ] captures 6,9" et Duo refaites (23.12, lot F) : les **3 onglets** (Événements, Discussions, Réglages), **rien de vrai**
            (données fictives, aucune vraie personne), **rien d'alcool**, rien qui contredise la note (contenu
            présentable à tout public, comme pour une app 4+) ; ancienne **vidéo d'aperçu SUPPRIMÉE** (6,9" et Duo) ;
      - [ ] **nettoyage de la démo appliqué** (`supabase/prod/2026-11-26-demo-nettoyage-apply.sql`, migration `20261126110000`
            en prod) ; Billets QR allumés sur la Soirée démo (`tickets_enabled = true`), AUCUN billet remis d'avance : la partie A,
            B2 et B4.10 disent à Apple de répondre Présent puis « Remettre à tous les présents » (sinon corriger les
            trois et régénérer le PDF) ;
      - [ ] migrations **20261123090000**, **20261123110000**, **20261126100000**, **20261126110000**, **20261126120000**,
            **20261126130000**, **20261126140000**, **20261126150000** (déjà là le 27.11), **20261126160000**, **20261127090000**
            (déjà là le 27.11), **20261127100000** et, s'il est prêt, **20261127110000** en prod
            (`select version from supabase_migrations.schema_migrations where version like '2026112%'`) ; ordre : plan du 27.11 en haut ;
      - [ ] fonctions **send-push** ET **send-web-push** redéployées (dernière version de develop / main) ;
      - [ ] avant toute archive locale : `xcodegen` dans `ios/` (sinon le projet Xcode garde l'ancien manifeste et les
            anciens fichiers) ;
      - [ ] notes (3953 caractères depuis le 16.12, 3 979 si les retours à la ligne comptent double) recopiées dans App Store Connect = `ios/appstore/review-notes.txt` ; guide PDF du
            tour 2 joint (B4.4 sans sous-liste, « Mes amis dans Party », Activité en direct facultative, Pot commun aux
            moyens de paiement cachés par défaut, « Signaler le groupe », Souvenirs dans « Not in this version »).
- [ ] **Contrôle Apple, tour 3 (26.11, textes de soumission)** :
      - [ ] Soirée démo : se connecter avec Apple-test, répondre **Présent**, carte **Billets QR** › **Remettre à tous
            les présents** › carte **Ton billet** et badge « Ajouter à l'app Cartes Apple » visibles (partie A TRY IT 1,
            B2, B4.10) ; PUIS rejouer `2026-12-15-demo-redate-apply.sql --force` (§ 0, point 8) pour effacer cette
            réponse et ce billet avant l'envoi ;
      - [ ] « Apple-test 2 » : le guide dit « same fixed code as the first demo account » : le VÉRIFIER en se
            connectant avec ce numéro et le code d'Apple-test le jour de l'envoi (sinon corriger B2 et régénérer le PDF) ;
      - [ ] captures 6,9" et Duo faites avec le binaire App Store, SANS la condition BETA. Le workflow
            `.github/workflows/ios-screenshots.yml` compile en Debug avec `PARTY_SWIFT_CONDITIONS=BETA` (Souvenirs,
            Pronos, Agenda, Zicou compilés) : ne PAS prendre son artefact. Sur le Mac, depuis `ios/` :
            ```
            xcodegen
            xcodebuild build -project Party.xcodeproj -scheme Party -configuration Debug \
              -sdk iphonesimulator -destination 'generic/platform=iOS Simulator' -derivedDataPath /tmp/PartyStore \
              CODE_SIGNING_ALLOWED=NO PARTY_SWIFT_CONDITIONS= PARTY_BUNDLE_SUFFIX= \
              PARTY_HOST=party.bobycharbon.ch PARTY_DISPLAY_NAME=Party ASSETCATALOG_COMPILER_APPICON_NAME=AppIcon
            cd .. && BUNDLE_ID=ch.bobycharbon.party ios/scripts/screenshots.sh \
              /tmp/PartyStore/Build/Products/Debug-iphonesimulator/Party.app <dossier des captures>
            ```
            `PARTY_SWIFT_CONDITIONS=` retire BETA (reste seulement DEBUG, qui ne sert qu'à `PARTY_DEBUG_JS`, le choix
            de l'onglet par le script) ; `PARTY_BUNDLE_SUFFIX=` donne la variante **STORE** (`AppConfig.storeLocked`,
            textes d'autorisation de l'App Store). Pour des captures à la main : mêmes réglages avec
            `-configuration Release` (`Release-iphonesimulator/Party.app`), en touchant soi-même les écrans ;
      - [ ] ce qu'elles montrent : la barre à **3 onglets** (Événements, Discussions, Réglages), les **10 écrans**
            de `fiche-app-store.md` (ni jeu ni musique), comptes et données **fictifs** ; RIEN
            d'alcool, de Casino / Blackjack, de Zicou, de Souvenirs, de Pronos ni d'Agenda ; tout présentable comme pour
            une app **4+** (2.3.8) ;
      - [ ] **vidéo d'aperçu SUPPRIMÉE** dans App Store Connect (6,9" ET iPhone Duo), aucune nouvelle vidéo.
- [ ] Connexion testée avec « Apple-test 2 » (jamais connecté en prod au 25.11) et « Apple-test » le jour de l'envoi.
- [ ] App Store Connect › Business : adresse du compte développeur en France (Segny) et statut DSA (non-commerçant) à jour.

- [ ] `https://party.bobycharbon.ch/api/features` = `compagnon: false`, `discussions: true`, `invites_v2: true`, `bar: true` (web ; `false` avec « PartyStore »), `agenda: false`, `pronos: false`, `patates: false`
      (contrôlé le 16.11.2026). Rien ne doit changer pendant la revue.
- [ ] Corrections annoncées en place et visibles en prod (les notes les décrivent) : « Bloquer » masque aussitôt les
      messages (groupes, privés, événements) et prévient les modérateurs ; bar payant seulement sur un événement non public,
      bar offert partout ; articles tabac / drogues refusés ; classements des jeux sans gorgées ; CGU « 18 ans et plus » +
      section paiements (la section bar et celle de la confidentialité n'apparaissent que sur le web, jamais avec
      `?app=ios` ni dans le nouveau build).
- [ ] Données de démo prêtes en prod (encadré « À FAIRE AVANT ENVOI » de `notes-for-review.md`) : « Soirée démo »
      (Apple-test invité, aucun article alcoolisé ni texte « commander au bar »), groupe « Démo Apple » avec des messages, un message privé,
      si possible « Démo Apple · Sondage ».
- [ ] Le jour de l'envoi : se connecter avec le compte de démo sur un iPhone (app TestFlight du build choisi) et refaire
      le parcours « TRY IT » des notes : connexion, « Soirée démo » (réponse, qui vient, discussion), Discussions › « Démo Apple »,
      Jeux › Créer une salle › Quiz, Méninges.
- [ ] AUCUNE mise en prod, maintenance ou migration pendant la revue (24-48 h, plus si Apple pose une question).
- [ ] Plafond mensuel de l'IA loin d'être atteint (Réglages › Administration › Assistant IA).

## 2. Build et version

- [ ] **Nouveau build** de la 1.0 compilé depuis `main` (§ 0, point 9), configuration Release, sans BETA ; build « traité »
      (Processing terminé) dans TestFlight. Jamais un ancien build (233 et avant : jeux, musique, bar, extension ; le mode
      `submit` refuse tout numéro inférieur à 241, `FIRST_V1_BUILD`).
- [ ] Version **1.0.0** (`MARKETING_VERSION`), build choisi dans la section « Build » de la version.
- [ ] Export compliance : `ITSAppUsesNonExemptEncryption = false` dans Info.plist → aucune question.
- [ ] Notifications : entitlement `aps-environment` = `production` dans le build exporté ; une notification reçue sur
      l'app TestFlight.
- [ ] Appareils : iPhone seulement (sur iPad, mode compatible) ; iOS 16 minimum.

## 3. Fiche de la version (localisation Français)

- [ ] Nom : **Vendredi Party** · Sous-titre : **Événements, groupes et billets**.
- [ ] Texte promotionnel, description, mots-clés : `metadata-fr.json` (= `fiche-app-store.md`), sans jeux, musique,
      Partager, contacts ni « Ton avis » ; tout est envoyé par le mode `fill` (§ 0, point 11).
- [ ] Nouveautés : rien (1re version, Apple n'affiche pas ce champ).
- [ ] URL d'assistance : `https://party.bobycharbon.ch/support` · URL de confidentialité :
      `https://party.bobycharbon.ch/events/privacy?app=ios` (ouvertes une fois dans Safari) · URL marketing : **vide**.
- [ ] Droits d'auteur : `© 2026 Ludovic Trombert`.
- [ ] Catégories : Style de vie / Réseaux sociaux (« Divertissement » venait des jeux), envoyées par le mode `fill` (§ 0, point 11).
- [ ] Captures 6,9" et Duo **refaites avec le code de la 1.0** (23.12, lot F ; liste et légendes dans `fiche-app-store.md`) :
      barre à 3 onglets, aucun écran de jeu ni de musique ; `03-jeux.png` et `09-meninges.png` retirées du dépôt ; envoyées
      par `tools/appstore_submit.py screens` (qui retire les anciennes) ; aperçu vidéo SUPPRIMÉ.
- [ ] Icône 1024 inchangée.

## 4. App Review Information

- [ ] **Sign-in required** : coché.
- [ ] **User name** : `+41 79 000 09 99` (compte « Apple-test »).
- [ ] **Password** : le code fixe à 6 chiffres (Supabase prod › Authentication › Phone › Test OTP). **Jamais dans le dépôt.**
- [ ] **Notes** : la partie A de `notes-for-review.md` = `ios/appstore/review-notes.txt` (3915 octets + 23 retours à la ligne = 3938 ; App Store Connect
      compte 4 000 OCTETS, règle du dépôt : au plus 3 950). Puis
      `.venv/bin/python -m pytest -q tests/test_dossier_apple_v1.py tests/test_ios_app.py -p no:cacheprovider`.
- [ ] **Pronos, Agenda, compagnon, Souvenirs, éditeur de couverture : PAS dans cette version** : les notes le disent
      (« Not in this version »). Questionnaire : Simulated Gambling **None**. Aucun code de compte dans le dépôt.
- [ ] **Attachment** : `guide-revue-apple.pdf` (partie B de `notes-for-review.md`, régénérée par `tools/guide/`, 23.12),
      envoyé par `tools/appstore_submit.py attach`.
- [ ] **Contact** : prénom, nom, téléphone qui répond vraiment pendant la revue (+41…), e-mail `support@vendrediparty.ch`.
- [x] **Discussions v2 (18.11)** : **Deux comptes de démo**, « Apple-test » et « Apple-test 2 » (second numéro à code
      fixe ; son numéro dans les notes, son code seulement dans App Store Connect), sans groupe ni événement privé en
      commun, avec la demande de message d'« Apple-test 2 » refaite par demo-redate.
- [ ] Aucune phrase Contacts dans le build (plus de `NSContactsUsageDescription` depuis le 16.12).

## 5. Classification par âge (questionnaire) → **18+** (recalculée pour la 1.0 : `app-store-connect.md` § 4)

Envoyée en entier par `tools/appstore_submit.py fill` (`metadata-fr.json` › `ageRating` : 26 réponses + l'override),
relue attribut par attribut par `check`.

- [ ] Parental Controls : Non · Age Assurance : Non · Unrestricted Web Access : Non · Advertising : Non
- [ ] User-Generated Content : Oui · Messaging and Chat : Oui · Social Media : **Oui** · Social Media Disabled for Users
      Under 13 : **Non** (pas d'API Declared Age Range)
- [ ] Shared Location : **Non** · Dating and Relationships : **Non** (questions du 16.11.2026, exigées au plus tard le
      12.01.2027)
- [ ] Profanity or Crude Humor : Infrequent · Sexual Content or Nudity : Infrequent (contenus des membres, filtrés) ·
      Graphic Sexual Content and Nudity : None
- [ ] Alcohol, Tobacco, or Drug Use or References : **Infrequent** (événements et messages des membres ; rien de
      l'éditeur)
- [ ] Mature or Suggestive Themes : **Infrequent** (plus de jeux ni de dilemmes) · Horror/Fear Themes : None
- [ ] Medical or Treatment Information : None · Health or Wellness Topics : Non
- [ ] Cartoon or Fantasy Violence : **None** (plus de jeux 3D) · Realistic Violence : None · Prolonged Graphic or
      Sadistic Realistic Violence : None · Guns or Other Weapons : None
- [ ] Contests : **None** (plus de Quiz ni de classements)
- [ ] Simulated Gambling : **None** · Gambling : **Non** · Loot Boxes : Non
- [ ] **Override to Higher Age Rating : 18+** (`ageRatingOverrideV2: EIGHTEEN_PLUS`) ; relire chaque réponse à l'écran
      après `tools/appstore_submit.py fill` (`check` les liste toutes, avec « ≠ dépôt » pour un écart).

## 6. App Privacy (Confidentialité de l'app)

Pour chaque type : **lié à l'identité : oui · suivi : non · finalité : App Functionality**, et pour **Product
Interaction seulement, Analytics en plus** (origine d'une inscription par un lien d'invitation). Pas de suivi (aucun SDK
tiers, pas d'ATT). Détail et raison de chaque type : `app-store-connect.md` § 5.

- [ ] Exactement les **14 types** du manifeste `ios/Party/PrivacyInfo.xcprivacy` : Name, Phone Number, Contacts, Payment
      Info, Other Financial Info, Photos or Videos, Audio Data, Emails or Text Messages, Other User Content, Purchase
      History, Search History, User ID, Device ID, Product Interaction.
- [ ] **Contacts** reste coché (23.12) : numéros tapés pour inviter une personne sans compte et graphe social (groupes,
      blocages, personnes croisées) ; l'app ne lit jamais le carnet d'adresses.
- [ ] **DÉCOCHER** : Other Diagnostic Data, Customer Support, Gameplay Content (sortis avec leurs fonctions).
- [ ] Non collecté : e-mail, adresse, localisation, santé, navigation, données sensibles, crash / performance, publicité.

## 7. Prix, disponibilité, statut

- [ ] Gratuit ; 26 pays francophones (liste à contrôler dans Prix et disponibilité).
- [ ] Statut **DSA** (Business › Digital Services Act) : déclarer **non-commerçant**.
- [x] **Représentant légal dans l'UE** (décision de l'admin du 19.11) : l'éditeur est établi en France, donc dans l'UE :
      aucun représentant à désigner ; la politique le dit (CNIL ; PFPDT pour la Suisse).
- [ ] Droits sur le contenu : « contient du contenu de tiers » = Oui, avec les droits (lieux par Google ; image d'une page
      liée pour la couverture tirée d'un lien).
- [ ] Contrats « Apps gratuites » acceptés (Business) par le titulaire du compte.

## 7 bis. Pronos et confettis : plus tard, dans une version revue

- [ ] Pas dans cette version (19.11). Le jour où ils ouvrent : questionnaire Simulated Gambling **Frequent**, section
      PRONOS dans les notes, App Privacy (Gameplay Content avec les Pronos), CGU 2026-11-18 en prod, version **acceptée**,
      PUIS seulement PRONOS_ENABLED / PATATES_ENABLED en production (jamais avant).

## 8. Envoi

- [ ] « Ajouter pour vérification » › « Soumettre », publication **manuelle** ; réponse du Resolution Center (§ 0, point 12).
- [ ] Pendant la revue : surveiller l'e-mail et le Resolution Center ; valider vite les propositions d'Apple-test ;
      répondre en anglais, poliment, avec des captures si besoin.
- [ ] Après la revue : vérifier que les comptes de démo et la « Soirée démo » existent encore.

## Historique (avant la version 1.0 du 16.12 : jeux et musique encore dans l'app)

## 20.11.2026 : contrôle complet avant le nouvel envoi
- [x] En-tête (3840 × 1646) et Résultats de recherche (3840 × 2560) : `visuels/app-store-connect/` (zones sûres d'Apple).
      23.12 : ils montrent jeux et musique, fichiers retirés du dépôt ; à retirer d'App Store Connect (§ 0, point 11).
- [ ] Captures iPhone Duo (10) : à REFAIRE sur le nouveau build (barre sans Musique, 25.11) ; vidéo d'aperçu (grand écran) : à SUPPRIMER (26.11).
- [x] Classification par âge : nouvelles questions « Position partagée » = Non, « Rencontres et relations » = Non (18+).
- [x] Confidentialité (sans suivi ; 17 types depuis le 27.11, Search History compris : § 6), conformité (DSA déclaré ; Chine hors distribution), prix et 26 pays,
      pas de Mac ni de Vision Pro, comptes de démo et codes fixes valables jusqu'à fin 2027.
- [ ] Accessibilité de l'app : facultatif, laissé vide (ne rien déclarer sans l'avoir vérifié).

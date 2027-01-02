import { router } from 'expo-router';
import { Linking } from 'react-native';

import { Button, Screen, Section, T, Title } from '@/components/ui';
import { RESPONSIBLE, SUPPORT_EMAIL } from '@/lib/contact';
import { storeApp } from '@/lib/features';
import { insideInstalledApp } from '@/lib/installPrompt';
import { insidePartyFrame } from '@/lib/partyShell';

/** Politique de confidentialité (Apple 5.1.1(i), RGPD art. 13, nLPD art. 19 ; éditeur établi en France depuis le 25.11) : lisible par tous, sans compte. Chaque donnée, son but,
 * qui la reçoit (sous-traitants) et combien de temps elle est gardée. À tenir à jour avec App Privacy (App Store
 * Connect) et Data safety (Play Console) à chaque nouvelle donnée. */
const UPDATED = '23 décembre 2026';

type Block = { title: string; paragraphs: string[] };

/**
 * App App Store et sa BETA, version 1.0 (décision de l'admin du 16.12, docs/app-store/manifeste-v1.md) : la politique
 * montrée par l'app (storeApp, et /events/privacy?app=ios) ne parle que de ce qui est dans l'app : ni jeux, musique,
 * Spotify, Pronos, bar, contacts du téléphone, « Ton avis » / GitHub, ni l'app Apple TV. Le site garde tout (BLOCKS).
 * Même texte, mot pour mot, dans l'app iPhone (PrivacyView.appSections, SignInView.swift).
 */
const STORE_DROP_TITLES = ['Contacts de ton iPhone', 'Jeux, musique et stats', 'Tes avis sur l’app (« Ton avis »)'];
const STORE_DROP_PARAGRAPHS = ['Bar de la soirée', 'GitHub :', 'Spotify :'];
const STORE_CUTS: [string, string][] = [
  [', l’app Apple TV et le site', ''],
  ['présentent aux autres dans les jeux, les événements', 'présentent aux autres dans les événements'],
  ['Rôle, groupes, amis et invitations', 'Rôle, groupes et invitations'],
  [', le même événement public, ton numéro dans leurs contacts, ou trouvés par la recherche)', ', le même événement public ou trouvés par la recherche)'],
  ['(hors Membres Vendredi Party), les personnes croisées à un événement des 60 derniers jours et, sur iPhone si tu l’autorises, tes contacts déjà inscrits.', '(hors Membres Vendredi Party) et les personnes croisées à un événement des 60 derniers jours.'],
  ['(une feuille te le demande avant la première fois)', '(une feuille te le demande avant la première fois ; dans l’app, cet accord, version 5, ne vaut que pour « Créer avec l’IA » et les tickets du Pot commun)'],
  ['le texte de ton avis (et la transcription de ta voix) pour le mettre au propre ; avec l’assistant des événements, ta description,', 'avec « Créer avec l’IA », ta description (écrite ou dictée),'],
  [' ; pour modifier un événement (« Modifier » avec l’IA), aussi son contenu actuel (titre, description, date, lieu, sondages, qui amène quoi, prix et infos de paiement), les personnes toujours sous un alias', ''],
  ['(pour te reconnaître à la soirée sans compte)', '(pour reconnaître ton appareil auprès de Party)'],
  ['billets Apple Wallet, app Apple TV, la dictée vocale', 'billets Apple Wallet, la dictée vocale'],
  [', et la dictée vocale dans Chrome (transcription de ta voix, seulement quand tu dictes)', ''],
  ['Twilio, Anthropic, GitHub, Spotify, Apple et Google', 'Twilio, Anthropic, Apple et Google'],
  [' Compteur des invités : 6 mois sans visite.', ''],
  [' Activité de la soirée : le temps de la soirée et au plus 3 jours. Soirée Musique (titres demandés avec ton prénom et l’adresse IP de ton appareil, liste des invités, messages à l’hôte et ses réponses) : au plus 3 jours ; un blocage décidé par l’hôte garde le prénom et l’adresse IP jusqu’à ce qu’il soit levé.', ''],
  [' Bar de la soirée : 6 mois après sa fermeture.', ''],
  [' Pronos (réponses, confettis lancés, contestations, réactions) : jusqu’à la suppression du prono, de son groupe ou de son événement. Ton sac de confettis et son historique : jusqu’à la suppression de ton compte.', ''],
  [' Avis sur l’app : jusqu’à ce que l’administrateur les supprime (après la suppression de ton compte, sans ton nom) ; un avis publié sur GitHub y reste, sans ton prénom ni ton numéro.', ''],
  ['retirer un accord (IA, contacts, notifications)', 'retirer un accord (IA, notifications)'],
  [', pronos et confettis,', ','],
  [', tes stats de jeux, ta place à la soirée Musique (prénom, messages à l’hôte et notifications ; tes titres encore dans la file y restent sans ton prénom), tes accords', ', tes accords'],
  ['le journal de tes appels à l’IA ; tes avis sur l’app restent, sans ton nom.', 'le journal de tes appels à l’IA.'],
  ['(compte, événements, jeux, notifications que tu actives)', '(compte, événements, notifications que tu actives)'],
  ['(IA, contacts, calendrier de l’iPhone, photo)', '(IA, calendrier de l’iPhone, photo)'],
];

const BLOCKS: Block[] = [
  {
    title: 'Qui est responsable ?',
    paragraphs: [
      `Party (Vendredi Party : l’app iPhone, l’app Apple TV et le site) est édité par ${RESPONSIBLE}, établi en France (Union européenne), responsable du traitement de tes données au sens du règlement général sur la protection des données (RGPD).`,
      `Pour toute question ou demande sur tes données : ${SUPPORT_EMAIL}. Réponse en principe sous 30 jours.`,
      'Party est réservé aux personnes de 18 ans et plus. Party ne fait aucune publicité, ne revend aucune donnée et n’utilise aucun outil tiers de mesure d’audience ni de suivi (« tracking »).',
    ],
  },
  {
    title: 'Ton compte',
    paragraphs: [
      'Numéro de téléphone : il sert à te connecter avec un code reçu par SMS et à te reconnaître. Il est visible par toi, par les administrateurs qui gèrent les accès et, si tu le choisis dans tes réglages, par les membres de tes groupes.',
      'Surnom, prénom, nom et, si tu veux, photo de profil : ils te présentent aux autres dans les jeux, les événements et les groupes. Tu les modifies à tout moment dans Réglages › Mon profil.',
      'Rôle, groupes, amis et invitations : ils décident de ce que tu vois et de ce que tu peux faire.',
      'Origine de ton inscription : à la création de ton compte, Party note d’où tu viens (lien d’invitation d’un événement et la personne dont c’est le lien, lien d’un groupe et qui l’a créé, lien personnel d’un membre, lien « Partager » d’un événement, ou inscription directe) et si c’était dans l’app iPhone ou sur le site. Seuls les administrateurs qui ont le droit « Voir l’origine des inscriptions » le voient, sur ta fiche et dans un compte par source. Rien n’est noté pour les comptes créés avant le 22 novembre 2026 ; tout est effacé avec ton compte.',
      'Nouveau compte : quand tu as fini de créer ton compte (prénom, nom et surnom), les personnes qui valident les membres reçoivent une seule fois une notification avec ton surnom, ton prénom et ton nom. Elles peuvent couper cette notification dans leurs réglages.',
    ],
  },
  {
    title: 'Événements, groupes et messages',
    paragraphs: [
      'Tes événements, réponses (présent, absent…), votes, sondages, ce que tu amènes et tes messages servent à organiser les événements avec les personnes concernées. Ils sont visibles selon la visibilité de chaque événement ou groupe. Le jour et l’heure de chaque réponse et de chaque vote de date sont notés et se voient avec eux.',
      'Présences notées à la main : l’organisation d’un événement (organisateurs, co-organisateurs et administrateurs de Party) peut noter le nom (60 caractères au plus) et la réponse (Présent, Peut-être ou Absent) d’une personne qui n’a pas de compte, pour la compter. Seule l’organisation voit ce nom ; les autres ne voient que des nombres. La personne n’est jamais prévenue : mieux vaut n’y noter qu’un prénom ou un surnom. Elle peut demander à Party de retirer son nom (contact ci-dessous). Tout est effacé avec l’événement.',
      'Messages, photos et messages vocaux : envoyés seulement quand tu le décides. Le micro n’est utilisé que pendant que tu enregistres un vocal ou que tu dictes un texte ; ta voix dictée est transcrite en texte par le service vocal de ton système, pas par Party : Apple (Dictée) sur iPhone, Google ou Apple selon ton navigateur sur le web. Party et l’IA ne reçoivent que le texte. Les photos ne sont lues que celles que tu choisis.',
      'Discussion d’un événement : pour chaque discussion, Party garde ton niveau de notification (tout, mentions seulement, rien), ta sourdine et l’heure de ta dernière lecture, pour compter tes messages non lus ; personne d’autre ne les voit. La recherche dans une discussion n’est jamais gardée. Tout part avec l’événement ou avec ton compte.',
      'Organisateurs d’événements payants : les coordonnées de paiement que tu enregistres (IBAN, titulaire, liens de paiement comme Twint, note) sont montrées aux personnes qui ont répondu « Présent » à tes événements payants en « On me paie » (jamais en paiement en ligne ni sur place), pour qu’elles te paient. Party ne traite jamais l’argent lui-même.',
      'Billets : un billet QR personnel est créé pour tes événements à billets ; son passage à l’entrée est noté.',
      'Pot commun : les dépenses, les membres du pot (leur nom), les photos de tickets et ton profil de paiement, si tu choisis d’en indiquer un (IBAN, titulaire, liens de paiement comme Revolut, Twint ou PayPal) et s’il est montré dans ce pot (voir plus bas), sont vus par les membres du pot, pour se rembourser entre eux. On entre dans un pot par son lien, ou par un événement : quand l’organisateur d’un événement a choisi un pot commun, répondre « Présent » à cet événement, ou être noté « Présent » par l’organisateur, t’ajoute d’office à ce pot ; tu peux le quitter à tout moment dans Réglages › Pot commun › « Quitter ce pot commun » ; les autres membres voient ton nom tant que tu en fais partie. Tes moyens de paiement sont montrés aux autres membres si tu as créé le pot ou si tu l’as rejoint toi-même par son lien ; si tu y as été ajouté d’office (par un événement ou par un autre membre), ils restent cachés tant que tu ne choisis pas « Montrer mes moyens de paiement dans ce pot ». Tu changes ce choix à tout moment, pot par pot. Party ne touche jamais l’argent. Tout part avec le pot ; ton profil de paiement part aussi avec ton compte.',
      'Bar de la soirée, seulement si l’organisateur l’ouvre : tes commandes (articles, quantités, prix, heure), ce qui t’a été servi et par quel barman, ton engagement à rembourser, ton solde et tes remboursements sont vus par toi, les organisateurs et les barmans de l’événement. Les organisateurs peuvent en exporter un récapitulatif en PDF. Ta carte Apple Wallet du bar montre ton solde. Party ne vend rien et ne traite jamais l’argent : tu rembourses l’organisateur en dehors de l’app. Tout est effacé 6 mois après la fermeture du bar ; avec ton compte, ton nom en est retiré.',
      'Covoiturage, seulement si l’organisateur l’ouvre et si tu y prends part : les participants et les organisateurs de l’événement voient ton surnom, ta photo, si tu conduis ou cherches une place, tes places libres, la ville de départ que tu indiques (facultative) et qui monte avec qui. Tu le quittes quand tu veux ; répondre « Pas présent » t’en retire. Party ne gère ni argent ni partage de frais.',
      'Invitation par lien : la page de l’invitation se lit sans compte et ne montre que le titre, la date, le nom du lieu, le prénom de la personne qui invite et au plus trois prénoms de ceux qui viennent (aucun si l’organisateur cache la liste). Pour répondre, tu te connectes avec ton numéro (code par SMS) et tu complètes ton profil (prénom, nom et surnom ; photo facultative) : l’organisateur voit ton surnom, ta réponse, par quel lien tu es venu et quand le lien a été ouvert, jamais ton numéro. Les relances de l’organisateur passent par une notification (si tu as l’app, avec son interrupteur « Invitations ») ou par un message qu’il t’envoie lui-même.',
      'Liens nommés et accord de l’organisateur : chaque lien d’invitation porte le nom que lui donne celui qui le crée (organisateur ou invité) ; l’organisateur voit qui est venu par quel lien. Pour un événement sans lien public, si tu viens par le lien d’un invité, l’organisateur et ses co-organisateurs voient ta demande (ton surnom, ta photo, ta réponse et qui t’a invité) jusqu’à ce qu’ils l’acceptent ou la refusent.',
      'Photo de groupe : facultative, choisie par qui gère le groupe ; seuls ses membres la voient et peuvent la signaler. Elle appartient au groupe : elle reste tant que le groupe la garde (son créateur la change ou la retire, la modération peut la retirer) et part avec le groupe.',
      'Lien d’un groupe : sans compte, la page du lien ne montre que le nom, l’emoji et la couleur du groupe et le surnom de la personne qui invite, jamais ses membres (ni leur nombre, ni la photo du groupe).',
      'Ajouter quelqu’un à un groupe : la recherche se fait par numéro de téléphone exact ou par au moins 3 lettres d’un nom, et ne montre que le surnom, la photo et l’initiale du nom (5 personnes au plus, jamais le numéro). Une recherche par numéro exact révèle qu’une personne qui a ce numéro est sur Party : elle est limitée à 30 recherches par heure, ne montre ni les personnes bloquées ni celles qui refusent les demandes, et la personne trouvée reçoit une invitation qu’elle accepte ou non.',
      'Inviter par numéro (groupe ou événement) : si tu invites par son numéro quelqu’un qui n’a pas encore de compte, Party garde ce numéro seulement pour lui montrer ton invitation s’il s’inscrit avec ce numéro. Il n’est jamais envoyé (ni SMS ni message de Party) ni montré à quelqu’un d’autre que toi. Il est effacé aussitôt quand la personne s’inscrit (l’invitation passe alors sur son compte), avec le groupe ou l’événement et avec ton compte ; dans l’heure quand l’invitation n’est plus en attente (par exemple l’événement annulé) ; au plus tard 90 jours après l’invitation, ou dès le lendemain d’un événement daté s’il a lieu avant (un événement qui se répète garde ses invités d’une date à la suivante, sans dépasser ces 90 jours).',
      'Groupe d’un événement : si tu coches « Rejoindre aussi le groupe », tu entres dans le groupe choisi par l’organisateur ; ses membres voient ton surnom, ton nom et ta photo (jamais ton numéro, sauf si tu le montres), lisent et écrivent dans sa discussion et peuvent t’inviter à ses événements. Base : ta demande. Tu quittes le groupe à tout moment ; nous gardons seulement la date de ton départ pour ne jamais t’y remettre sans toi, jusqu’à la suppression du groupe ou de ton compte.',
    ],
  },
  {
    title: 'Discussions et messages directs',
    paragraphs: [
      'Qui peut t’écrire : une personne avec qui tu as un groupe en commun (hors Membres Vendredi Party), un événement non public en commun, ou l’organisateur d’un événement auquel tu as répondu t’écrit directement. Les autres membres (seulement Membres Vendredi Party en commun, le même événement public, ton numéro dans leurs contacts, ou trouvés par la recherche) ne peuvent t’envoyer qu’une demande de message : un seul message texte, sans photo, vocal, lien ni numéro. Tu l’acceptes, la supprimes, bloques ou signales la personne sans lui répondre ; elle n’est jamais prévenue d’un refus. Une personne bloquée, dans un sens ou dans l’autre, ne peut ni t’écrire ni t’envoyer de demande.',
      'Demandes de message : dans Réglages › Confidentialité, tu choisis d’en recevoir de tout membre (par défaut) ou de personne. Une demande te prévient par une notification « … veut t’écrire », sans son contenu, une seule fois par personne, avec son interrupteur « Demandes de message » dans Réglages › Notifications.',
      'Le filtre automatique des mots et les conditions d’utilisation s’appliquent à tous les messages : groupes, événements, messages directs et demandes compris.',
      'Ce que l’administration de Party lit : les messages directs, les demandes de message et les groupes privés créés depuis « Nouveau message » ne sont jamais lus par l’administration ni par l’administrateur principal (Root) ; un modérateur ne voit que ce qu’on lui signale. Les autres groupes (créés depuis Groupes, groupe d’un événement, Membres Vendredi Party), y compris ceux qui existaient déjà, peuvent être lus par l’administrateur principal (Root) pour la modération. Les discussions d’événement sont lues par les personnes de l’événement et son organisation (organisateurs, administrateurs de Party). Les administrateurs de Party voient la liste de tous les groupes, groupes privés compris (nom, emoji, couleur, créateur et membres), jamais les messages, photos ni vocaux d’un groupe privé.',
      'Nouveau message : pour te proposer à qui écrire, Party utilise seulement tes vrais liens : tes conversations, les membres de tes groupes (hors Membres Vendredi Party), les personnes croisées à un événement des 60 derniers jours et, sur iPhone si tu l’autorises, tes contacts déjà inscrits. Jamais de personnes prises au hasard sur tout le site. La recherche se fait par prénom, nom ou surnom, jamais par numéro.',
      '« Déjà vu N fois » : sur la fiche d’un membre et dans Nouveau message, Party compte les soirées passées où vous étiez tous les deux présents (réponse « Présent », organisation de l’événement ou billet scanné) et montre les trois dernières, seulement parmi les événements que tu peux voir. Ce nombre est calculé à chaque affichage à partir des réponses ; rien n’est gardé à part.',
      'Note privée : sur le profil d’une personne, tu peux écrire une note pour toi (500 caractères au plus, par exemple où vous vous êtes rencontrés). Elle n’est visible que par toi : jamais par la personne, ni par l’administration de Party à l’écran, et elle n’est jamais partagée. Tu la modifies ou l’effaces quand tu veux ; elle est effacée avec ton compte ou celui de la personne.',
      'Confirmations de lecture : dans un message direct, l’autre voit « Vu » quand tu as lu son dernier message, seulement si vous avez tous les deux laissé « Confirmations de lecture » allumé (Réglages › Confidentialité) ; si tu le coupes, tu ne vois plus celles des autres. « écrit… » passe en direct, seulement pendant que tu écris, et n’est jamais enregistré. Ni l’un ni l’autre dans une demande ni avec une personne bloquée.',
    ],
  },
  {
    title: 'Contacts de ton iPhone',
    paragraphs: [
      'Seulement si tu l’autorises : l’app transforme chaque numéro de tes contacts en une empreinte (un code calculé à partir du numéro : le numéro n’y est pas écrit en clair, mais quelqu’un qui connaît déjà un numéro peut reconnaître son empreinte), sur ton iPhone, et l’envoie pour reconnaître les personnes déjà inscrites. Les noms de tes contacts ne quittent jamais ton iPhone et le serveur ne garde pas ces empreintes. Ces personnes te sont aussi proposées quand tu écris un nouveau message. Les personnes qui ont ton numéro dans leurs contacts peuvent voir que tu es sur Party et t’envoyer une demande de message.',
    ],
  },
  {
    title: 'Ton agenda',
    paragraphs: [
      'Quand tu ajoutes un événement à ton agenda, ton agenda s’abonne à ton calendrier « Vendredi Party », un lien secret propre à toi : il n’y lit que les événements que tu y as ajoutés et, une fois l’agenda activé, ceux où tu réponds Présent ou Peut-être (ou votes Oui / Si besoin pour une date), jamais un événement que tu ne vois plus dans Party (titre, description, lieu, date, ou tes dates votées tant que la date n’est pas fixée) et suit leurs changements. Party note seulement quand ton agenda l’a relu pour la dernière fois, pour savoir qu’il est abonné. Tout disparaît avec ton compte.',
      'App iPhone, seulement si tu l’autorises, si l’agenda abonné n’est pas disponible : l’app met elle-même les dates d’un sondage dans ton calendrier, puis, une fois la date fixée, garde la bonne et retire les autres. Elle ne garde ni n’envoie rien d’autre ; rien de ton calendrier ne quitte ton iPhone.',
    ],
  },
  {
    title: 'Jeux, musique et stats',
    paragraphs: [
      'Pendant une soirée, ton prénom et tes réponses de jeu sont visibles par les joueurs de la partie (et sur l’écran de la soirée). Les titres que tu proposes sont envoyés à Spotify pour être recherchés et joués sur le compte de l’hôte, avec ton prénom visible dans la file.',
      'Un mot à l’hôte (Musique) : ton message, avec ton prénom, n’est lu que par l’hôte de la soirée, qui peut te répondre ; il passe par le filtre de Party comme tout texte.',
      'Stats de jeux (Quiz, Méninges, Purify Test) : gardées avec ton compte pour te montrer tes progrès et les classements.',
      'Prénoms d’invités du Quiz : le prénom d’un joueur sans compte (appareil d’invité, ou ajouté par l’animateur pour un joueur sans téléphone) apparaît avec ses points dans le classement général du Quiz, visible de tous les joueurs ; il est effacé après 6 mois sans jouer.',
      'Purify Test : tes réponses aux questions ne sont jamais enregistrées. Seul ton score global l’est ; ton profil par catégorie se voit à la fin du test, puis disparaît. Tu n’apparais dans le classement général que si tu l’actives (Réglages › Mes stats de jeu).',
      'Pronos : tes pronos, tes réponses, les confettis que tu lances et ceux que tu ramasses, l’historique de ton sac (toi seul le vois), tes contestations, tes avis sur un résultat contesté et tes réactions. Avant le dévoilement, les autres joueurs voient seulement que tu as joué ; après, ils voient ta réponse et ce que tu as ramassé. Le classement de la saison montre le rang et les confettis de chacun, jamais ce que l’un a pris à l’autre. Rien de tout cela n’est envoyé à un tiers.',
      'Invités sans compte : un compteur de parties jouées est gardé avec l’identifiant de ton appareil (jamais ton adresse IP), effacé après 6 mois sans visite.',
    ],
  },
  {
    title: 'L’IA (Anthropic, Claude)',
    paragraphs: [
      'Seulement après ton accord exprès (une feuille te le demande avant la première fois), Party envoie à Anthropic ce que tu confies à l’IA : le texte de ton avis (et la transcription de ta voix) pour le mettre au propre ; avec l’assistant des événements, ta description, tes captures d’écran, tes photos, les liens que tu donnes, ton surnom, les noms de tes groupes, des catégories et des étiquettes, et les personnes déjà choisies, sous un alias ; la liste des membres n’est jamais envoyée ; pour modifier un événement (« Modifier » avec l’IA), aussi son contenu actuel (titre, description, date, lieu, sondages, qui amène quoi, prix et infos de paiement), les personnes toujours sous un alias ; pour un ticket du pot commun, sa photo. La première capture peut devenir la couverture de l’événement ; elle est effacée avec lui.',
      'Ton numéro n’est jamais envoyé. Anthropic traite ces données pour répondre et ne les utilise pas pour entraîner ses modèles. Tu vois, retires ou redonnes ton accord à tout moment dans Réglages › Confidentialité ; sans accord, tout marche sans l’IA.',
      'Chaque appel est noté (date, coût, ce que tu as demandé) pour les plafonds mensuels et le contrôle des coûts ; chaque appel est effacé au bout de 12 mois, et tout part avec ton compte.',
    ],
  },
  {
    title: 'Tes avis sur l’app (« Ton avis »)',
    paragraphs: [
      'Quand tu écris un avis (idée, bug), l’administrateur reçoit ton texte, ton prénom, l’écran où tu étais et ton appareil (modèle, version du système et de l’app). Il peut te répondre dans l’app.',
      'Si tu modifies ton avis, les versions précédentes sont gardées avec leur date (au plus les 20 dernières) pour que l’administrateur voie ce qui a changé. Elles partent avec l’avis.',
      'Pour corriger l’app, l’administrateur peut confier un avis à une IA de développement : l’avis est alors publié sur GitHub (où le code de Party est gardé, visible par tous), puis lu par Claude (Anthropic). Cela n’arrive que si tu as donné ton accord pour l’IA, et toujours sans ton prénom ni ton numéro. Sans accord, ton avis reste chez l’administrateur.',
    ],
  },
  {
    title: 'Notifications, Apple Wallet et appareils',
    paragraphs: [
      'Notifications : l’adresse de notification de ton appareil (Apple Push Notification service pour l’iPhone, service push de ton navigateur sur le web) est enregistrée avec ton compte. Chaque type de notification a son interrupteur dans Réglages › Notifications. L’historique des notifications est effacé après 90 jours.',
      'Apple Wallet : si tu ajoutes un billet, le pass contient ton surnom, l’événement et ton QR ; ton iPhone s’inscrit auprès de Party pour recevoir ses mises à jour.',
      'Identifiant de l’appareil : Party enregistre un identifiant d’invité tiré au hasard (pour te reconnaître à la soirée sans compte), le jeton de notifications de ton appareil et, si tu ajoutes un billet à Wallet, l’identifiant d’inscription de ton iPhone. Ils servent seulement à faire marcher l’app, jamais à te suivre ni à faire de la publicité.',
      'Journaux techniques : le serveur garde les connexions et les actions d’administration (date, compte, adresse IP) pour la sécurité, pendant 12 mois, et des journaux d’erreurs sans contenu de message, effacés à chaque mise à jour du serveur. Quand tu cherches quelqu’un pour l’ajouter à un groupe, Party garde une trace de la recherche pendant 1 heure, pour limiter les abus.',
    ],
  },
  {
    title: 'Qui reçoit tes données (sous-traitants)',
    paragraphs: [
      'Supabase (société américaine) : base de données et connexion, hébergées en Suisse (Zurich).',
      'Twilio : envoi du code de connexion par SMS (ton numéro).',
      'Anthropic : l’IA, seulement avec ton accord (voir plus haut).',
      'GitHub : garde le code de Party ; y sont publiés, visibles par tous et sans ton prénom, les avis confiés à l’IA de développement, seulement avec ton accord pour l’IA.',
      'Spotify : recherche et lecture des titres de la soirée.',
      'Apple : notifications de l’iPhone (APNs), billets Apple Wallet, app Apple TV, la dictée vocale sur iPhone (transcription de ta voix, seulement quand tu dictes) et la recherche d’un lieu dans l’assistant quand Google ne trouve rien (Plans).',
      'Google : la recherche d’un lieu, dans l’assistant et dans le formulaire d’un événement (le texte tapé et l’adresse IP de ton appareil), et la dictée vocale dans Chrome (transcription de ta voix, seulement quand tu dictes).',
      'Infomaniak (Suisse) : messagerie de l’adresse de contact, quand tu nous écris.',
      'Le serveur de Party est hébergé en France, chez l’éditeur lui-même (hébergeur : l’éditeur) ; la base de données (Supabase) est à Zurich, en Suisse. Supabase, société américaine, ainsi que Twilio, Anthropic, GitHub, Spotify, Apple et Google peuvent traiter des données hors de l’Union européenne et de Suisse, notamment aux États-Unis, avec les garanties prévues par le RGPD et la nLPD (Data Privacy Framework ou clauses contractuelles types).',
      'Chacun de ces sous-traitants est tenu, par contrat, d’offrir à tes données une protection au moins égale à celle décrite dans cette politique.',
    ],
  },
  {
    title: 'Combien de temps',
    paragraphs: [
      'Ton compte et ce qui s’y rattache : jusqu’à ce que tu le supprimes. Notifications : 90 jours. Signalements traités : un an. Compteur des invités : 6 mois sans visite. Ancien compte d’invité au prénom seul (créé avant le 10.11.2026, profil jamais complété ; depuis, le profil complet est toujours demandé) : effacé avec ses réponses 7 jours après le dernier événement auquel il était invité. Activité de la soirée : le temps de la soirée et au plus 3 jours. Soirée Musique (titres demandés avec ton prénom et l’adresse IP de ton appareil, liste des invités, messages à l’hôte et ses réponses) : au plus 3 jours ; un blocage décidé par l’hôte garde le prénom et l’adresse IP jusqu’à ce qu’il soit levé. Covoiturage et demandes d’accord : jusqu’à la suppression de l’événement (ou de ton compte). Liens d’invitation : jusqu’à la suppression de l’événement. Numéros invités d’une personne sans compte (groupe ou événement) : jusqu’à son inscription ; dans l’heure quand l’invitation n’est plus en attente ; au plus tard 90 jours après l’invitation, ou dès le lendemain d’un événement daté. Bar de la soirée : 6 mois après sa fermeture. Pronos (réponses, confettis lancés, contestations, réactions) : jusqu’à la suppression du prono, de son groupe ou de son événement. Ton sac de confettis et son historique : jusqu’à la suppression de ton compte. Messages directs : jusqu’à la suppression du compte de l’un des deux. Photos et messages vocaux des discussions : 90 jours. Demandes de message refusées ou supprimées : effacées aussitôt ; ignorées : effacées au bout de 30 jours. Copies jointes à un signalement (message, photo, vocal, 10 messages précédents) : effacées avec le signalement, au plus tard un an après. Pot commun (dépenses, membres, photos de tickets) : jusqu’à la suppression de la dépense ou du pot ; ton profil de paiement : jusqu’à ce que tu le retires ou que tu supprimes ton compte. Journal des connexions et des actions d’administration : 12 mois. Journal des appels à l’IA : 12 mois. Recherches de personnes : 1 heure. Avis sur l’app : jusqu’à ce que l’administrateur les supprime (après la suppression de ton compte, sans ton nom) ; un avis publié sur GitHub y reste, sans ton prénom ni ton numéro.',
      'Les textes écrits par d’autres membres peuvent encore citer ton surnom après la suppression de ton compte.',
    ],
  },
  {
    title: 'Tes droits',
    paragraphs: [
      'Tu peux à tout moment : voir et corriger tes données dans l’app ; retirer un accord (IA, contacts, notifications) ; supprimer ton compte dans Réglages › Gérer mon compte. La suppression efface ton compte, tes photos de profil, tes contenus (réponses, votes, réactions, ce que tu amènes, billets, messages directs, de groupe et d’événement avec leurs photos et vocaux, demandes de message, réglages des discussions, pronos et confettis, covoiturage, demandes, ton calendrier abonné), les événements que tu as créés, tes stats de jeux, ta place à la soirée Musique (prénom, messages à l’hôte et notifications ; tes titres encore dans la file y restent sans ton prénom), tes accords pour l’IA et le journal de tes appels à l’IA ; tes avis sur l’app restent, sans ton nom.',
      'Restent pour les autres, sans lien avec toi, après la suppression de ton compte : les groupes que tu as créés (nom, emoji, couleur), les sondages, les choix proposés, les étiquettes, les lignes « qui amène quoi » et les liens d’invitation que tu as ajoutés aux événements des autres, et les dépenses d’un Pot commun (ton nom y reste, pour que les comptes des autres restent justes ; les photos de tickets des dépenses que tu as ajoutées sont effacées). Les notifications déjà reçues par d’autres (par exemple « … vient », ou le début d’un de tes messages) restent chez eux, avec ton surnom, jusqu’à leur effacement au bout de 90 jours.',
      `Pour obtenir une copie de tes données ou toute autre demande : ${SUPPORT_EMAIL}. Tu peux aussi te plaindre auprès de la CNIL (France), l’autorité de contrôle de l’éditeur ; si tu vis en Suisse, auprès du Préposé fédéral à la protection des données et à la transparence (PFPDT).`,
    ],
  },
  {
    title: 'Droit applicable (RGPD, nLPD, DSA)',
    paragraphs: [
      'Party est édité en France : le règlement général sur la protection des données (RGPD) s’applique à tous ses utilisateurs. Pour les personnes qui vivent en Suisse, la loi fédérale sur la protection des données (nLPD) s’applique aussi.',
      'Bases légales : le service que tu demandes (compte, événements, jeux, notifications que tu actives) ; ton consentement, que tu retires à tout moment (IA, contacts, calendrier de l’iPhone, photo) ; l’intérêt légitime de Party (sécurité, journaux techniques, modération et signalements) ; une obligation légale quand une autorité le demande. Aucune décision automatisée ni profilage ne produit d’effet juridique sur toi.',
      `Tes droits : accès, rectification, effacement, limitation, opposition et portabilité (une copie de tes données dans un format lisible), à demander à ${SUPPORT_EMAIL}. L’autorité de contrôle de l’éditeur est la CNIL (France) ; tu peux aussi te plaindre auprès de l’autorité de ton pays : l’Autorité de protection des données (Belgique), la CNPD (Luxembourg) ou le PFPDT (Suisse).`,
      'Transferts : le serveur de Party est en France, dans l’Union européenne ; l’Union européenne reconnaît que la Suisse, où est hébergée la base de données, protège les données de façon adéquate ; pour les sous-traitants hors de l’Union européenne et de Suisse, voir « Qui reçoit tes données ».',
      `Règlement sur les services numériques (DSA) : point de contact unique pour les utilisateurs et les autorités : ${SUPPORT_EMAIL}, en français. Un contenu illicite se signale dans l’app (« Signaler ») ou à cette adresse.`,
      `Éditeur : Ludovic Trombert, 420 route des Rosellets, 01170 Segny, France ; ${SUPPORT_EMAIL}. Établi dans l’Union européenne, il n’a pas de représentant à désigner (RGPD art. 27, DSA art. 13).`,
    ],
  },
  {
    title: 'Signalements et blocages',
    paragraphs: [
      'Quand tu signales un contenu, les modérateurs reçoivent ta raison, ton commentaire et une copie de ce contenu. Pour un message : ce seul message, avec sa photo ou son vocal copiés dans un espace réservé aux modérateurs, et les 10 messages précédents (texte, auteur, heure) seulement si tu coches « Joindre les 10 messages précédents ». La personne signalée ne sait pas qui l’a signalée. Si un modérateur masque ton contenu, une notification te dit pourquoi et où le contester. Les blocages restent jusqu’à ce que tu débloques.',
    ],
  },
];

export default function Privacy() {
  const shown: Block[] = storeApp
    ? BLOCKS.filter((b) => !STORE_DROP_TITLES.includes(b.title)).map((b) => ({
        ...b,
        paragraphs: b.paragraphs.filter((p) => !STORE_DROP_PARAGRAPHS.some((first) => p.startsWith(first)))
          .map((p) => STORE_CUTS.reduce((text, [from, to]) => text.replace(from, to), p)),
      }))
    : BLOCKS;
  return (
    <Screen edges={[]}>
      <Title>Confidentialité</Title>
      <T muted>Party · Mise à jour du {UPDATED}</T>
      {shown.map((block) => (
        <Section key={block.title} title={block.title}>
          {block.paragraphs.map((p) => <T key={p}>{p}</T>)}
        </Section>
      ))}
      <Button small variant="secondary" label={`Écrire à ${SUPPORT_EMAIL}`} onPress={() => void Linking.openURL(`mailto:${SUPPORT_EMAIL}`)} />
      <Button small variant="secondary" label="Conditions d’utilisation" onPress={() => router.push('/terms')} />
      {/* Page ouverte seule dans Safari (lien de l'App Store) : aucune application où revenir, l'assistance à la place. */}
      {insidePartyFrame() || insideInstalledApp()
        ? <Button label="Revenir à l’application" onPress={() => router.canGoBack() ? router.back() : router.replace('/')} />
        : <Button variant="secondary" label="Assistance" href="/support" />}
    </Screen>
  );
}

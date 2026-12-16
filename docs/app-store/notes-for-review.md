# Vendredi Party — Notes for App Review (iOS 1.0.0)

> ## ⚠️ À FAIRE AVANT ENVOI (pour l'admin — à retirer avant d'exporter ce fichier en PDF)
>
> Vérifié le 16.11.2026 en lecture seule : en prod, le numéro de démo à code fixe **+41 79 000 09 99** existe
> (Supabase › Auth › « Test OTP », valable jusqu'au 31.12.2027) ; son compte **« Apple-test »** (Apple Review) est actif,
> rôle **Guest+ (« User+ »)**, profil complet avec photo, **CGU pas encore acceptées** (la feuille des CGU s'affichera au
> premier contenu : c'est bien, Apple la verra). Le code fixe n'est écrit nulle part dans le dépôt : le retrouver dans Supabase
> (prod › Authentication › Providers › Phone › Test OTP) et le saisir seulement dans App Store Connect.
>
> Données à préparer en PRODUCTION (le coordinateur s'en charge ; les notes y renvoient sous CES noms exacts) :
> 1. Événement **« Soirée démo »** (organisé par un admin), **sur invitation** (le bar est caché dans l'app App Store, point 2),
>    redaté par un fichier SQL à environ 4 semaines après l'envoi (le guide ne donne aucune date : « upcoming », « À venir »), lieu fictif, Apple-test **invité**, SANS réponse ni billet (le
>    fichier de démo les retire : la revue répond **Présent** elle-même). Contrôle Apple, tour 2 (26.11) : **prix et covoiturage restent ÉTEINTS** sur la démo (B2 et B4.9 le
>    disent) ; les **Billets QR sont ALLUMÉS** sur la Soirée démo par le nettoyage de la démo (tour 2), SANS billet
>    remis (le nettoyage n'en remet aucun) : B2, B4.10 et la partie A disent à Apple de répondre **Présent** puis de se
>    remettre son billet par « Remettre à tous les présents » (carte **Billets QR**, côté organisateur de la fiche).
>    Contrôle après le nettoyage : `tickets_enabled = true` sur la Soirée démo ; sinon remettre « off » dans B2, B4.10 et
>    la partie A et régénérer le PDF. « Discussion de l'événement » (ex-« Forum de l'événement ») allumée. Aucun
>    mini-sondage sur la démo (un Guest / Guest+ ne peut pas en créer : droit polls.create) : B4.2 et B4.6 le disent.
> 2. Refus Apple 1.4.3 (25.11) : le bar est **caché dans l'app App Store** ; la démo n'a plus aucun article alcoolisé ni
>    texte « commander au bar » (`supabase/prod/2026-11-25-demo-sans-alcool-apply.sql`, à appliquer avant l'envoi).
> 3. Groupe **« Démo Apple »** : Apple-test + un admin, **quelques messages** (un vocal et une photo neutre si possible).
> 4. Un **message privé** d'un admin à Apple-test (ils partagent le groupe, donc « Envoyer un message » marche).
> 4 bis. Discussions v2 (18.11) : un **second compte de démo « Apple-test 2 »** (autre numéro à code fixe, Supabase › Test
>    OTP ; numéro dans ce guide exporté, code dans App Store Connect, jamais dans le dépôt), profil complet, CGU acceptées,
>    **aucun groupe ni événement privé en commun** avec Apple-test, et **une demande de message en attente** d'Apple-test 2
>    vers Apple-test (texte neutre : « Salut, on s'est croisés à la soirée démo ? »), refaite juste avant l'envoi par
>    `2026-12-15-demo-redate-apply.sql --force` (une demande sans réponse est effacée au bout de 30 jours). Apple voit ainsi « Demandes (1) ».
> 5. Recommandé : **« Démo Apple · Sondage »** (organisé par un admin, Apple-test invité, « Date à définir », 3 créneaux).
> 6. Pendant toute la revue : valider vite toute proposition d'Apple-test (bandeau « … attend ta validation »), garder l'IA
>    sous son plafond mensuel, AUCUNE mise en prod ni maintenance (24-48 h).
> 7. Corrections annoncées par le coordinateur et décrites ici **comme déjà en place** (à contrôler en prod avant l'envoi) :
>    « Bloquer » masque aussitôt les messages et prévient les modérateurs ; aucun jeu à boire, aucune gorgée, aucun mode Hot / Mix
>    ni bar dans l'app App Store (refus 1.4.3, 25.11, `app/store_app.py`) ; CGU « 18 ans et plus ». Si l'une manque en prod : corriger ce
>    texte avant l'envoi (Apple compare les notes et l'app).
> 8. Copier la **partie A** dans App Store Connect › App Review Information › **Notes** (3953 caractères, 3 979 si les retours à la ligne comptent double, limite 4 000 ; 16.12 : « cover editor » absent (la fiche montre la couverture posée par l'IA), Agenda précisé ; 15.12 : contrôle Apple du 14.12, prénoms des jeux du 30.11, marge gardée) ET
>    dans `ios/appstore/review-notes.txt` (même texte) (c'est ce fichier que `tools/appstore_submit.py` envoie ; la partie A garde tous
>    les mots exigés par `tests/test_ios_app.py::test_review_notes_describe_every_big_feature_delivered_by_the_web`).
> 9. Exporter la **partie B** en PDF (sans cet encadré) et la joindre dans App Review Information › **Attachment**.

---

## PART A — Text for the "Notes" field (3,953 characters, limit 4,000)

```text
ABOUT
"Vendredi Party": free app by Ludovic Trombert, individual developer in France, for anyone organising real-world events, chats and party games. French, 18+. No ads, tracking or IAP. PDF guide attached.
CHANGES SINCE THE 1.4.3 REJECTION (new build + server)
Removed: every drinking-related game (Pyramide, Je n'ai jamais, Qui de nous ?, Roulette, Beer pong, Biskit, Purify Test), every drink option, Hot/Mix questions, the bar, Casino and Blackjack. Not renamed; our server refuses them, even by code/QR.
SIGN-IN
Phone + 6-digit code. Demo "Apple-test": number and code in the sign-in fields, no SMS.
TRY IT
1. Events > "Soirée démo Vendredi Party" (co-organiser): answer "Présent", event chat, then "Remettre à tous les présents": your QR ticket.
2. Events > "+ Proposer" > "Sur invitation" > tick group "Démo Apple" > Publish: live at once. Public events: moderated first (1.2).
3. Discussions > "Démo Apple": long-press a message > "Signaler"; "Nouveau message"; "Demandes".
4. Games > "Créer une salle" > Quiz, or Méninges.
NATIVE (4.2)
Tab bar, SwiftUI Settings, Discussions, Groups, event chat, "Ton avis", AI assistant, "Pot commun", "Mes amis dans Party". Push, Wallet, QR scan, Calendar, Contacts (optional, hashed). Share extension: event from a link.
WEB CONTENT (2.5.2)
Events and Games: our site in a WKWebView. Other sites: Safari. Games > Code: 4 digits = a game; 6 digits = a host's music party (Music tab until you leave; needs the host's Sonos; we run one on request; optional Live Activity for your song). Not in this version (would need a new review): Pronos, Agenda (availability, booking links), companion, Souvenirs, cover editor. Other compiled code is never opened by this build (2.5.19, B5).
EVENTS
Links for one person or "Plusieurs"; guests make and stop own links. Not public: a guest's guest waits ("… attend ton accord"). Date poll. Calendar feed. Carpool (no money), QR ticket + Wallet: organiser options. Groups: "Inviter" > "Le lien du groupe". Events need sign-in (nickname ≤ 12 characters); games need none. Updates live; tap a name to open the profile; each answer shows its time. Admins: "Nouveau compte", announcement or maintenance.
PAYMENTS (3.1.3(e))
Party never sells, holds or moves money. Events: organiser's own Revolut/Twint/IBAN, ticketing link (Safari) or on site. If tickets are on, confirmed guests get a QR entry ticket; nothing digital is sold or unlocked. "Pot commun": "Présent" at an event with a pot adds you; leave it in Settings; auto-added members' payment details stay hidden until they pick "Montrer mes moyens de paiement dans ce pot"; "Rembourser" shows them; "Signaler" on expenses and receipts.
DISCUSSIONS (1.2)
Event chats: "Présent"/"Peut-être" guests and organisers only. DMs only with a real link (shared group or private event); others send a message request: one text, no photo/link/number: "Accepter/Supprimer/Bloquer/Signaler". "Demandes de message" in Settings. "Nouveau message": real links, search by name; 2+ people: private group, not read by admins. Terms first, word filter, "Signaler" on each message; "Bloquer": messages from a blocked person disappear at once, moderators alerted. Reports: ≤ 24 h. Demo "Apple-test 2" (+41 79 000 00 01, same code): sender side. Contact: support@vendrediparty.ch.
AI (5.1.2(i))
"Avec l'IA", "Ton avis" and receipts go to Anthropic (Claude) only after "J'accepte" (withdraw in Settings).
GAMES (18+)
No drinking games; points only; first-party; no gambling, purchase, prize. Players first tick "J'ai 18 ans ou plus et j'accepte les conditions" (server-checked; "Plus tard": Méninges only). Name: account nickname or a guest's typed first name, server-filtered; "Signaler ce prénom" makes it "Joueur N" for all at once; answers shown to others are picked. Played in person, no account needed; the host removes or bans a player at once.
DELETION
Settings > "Gérer mon compte" > type SUPPRIMER > "Supprimer définitivement mon compte".
```

---

## PART B — Full guide for the App Review team (attach as PDF)

### B1. What Party is

Party ("Vendredi Party" on the App Store, "Party !" under the icon) is a free, non-commercial app published by
**Ludovic Trombert, an individual developer based in France**. Party is for anyone who organises real-world events and game nights with friends. The
in-app terms and privacy policy are up to date (publisher based in France).

What you can do with it:

- **Events** — create an event (form or AI assistant), invite people with a link or a group, answer
  (Présent / Peut-être / Absent), vote on dates, share rides, get a QR ticket in Apple Wallet, pay the organiser
  **outside** the app for a real-world event.
- **Discussions** — group chats and direct messages between people who know each other.
- **Games** — party games played together on everyone's phone in a "game room", plus solo brain games. **No drinking
  games**: quizzes, card, word, party and 3D games with points only.
- **Music** (no tab by default: it appears after the host's 6-digit code, see B4.15) — at a party at the host's place, a guest types the host's 6-digit code in
  Jeux › **Code** and adds songs to the host's queue (the host's own speakers and music account).
- **Settings** — profile, notifications (one switch per type), groups, shared expenses ("Pot commun"), privacy, terms,
  account deletion.

The app is in **French only**, rated **18+**, distributed in French-speaking countries. **No ads, no tracking, no
third-party analytics SDK, no in-app purchase, nothing is sold.**

Button labels below are given in French exactly as on screen, with an English explanation.

### B2. Demo account and prepared data

Sign-in is by phone number + a 6-digit code received by SMS (no password). The demo number in "Sign-in information"
has a **fixed code** (also in "Sign-in information", Password field): no SMS is sent.

| Item | What it is |
|---|---|
| Demo account | Nickname "Apple-test" (Apple Review), complete profile. Ordinary member role: an event reserved to the group "Démo Apple" is published at once (**Publier**); a public event, or an invitation-only event with no group, is sent to our moderators first (**Envoyer pour validation**, see B4.3). |
| Event **"Soirée démo Vendredi Party"** (upcoming event, see Événements › **À venir**) | Organised by us, invitation only; the demo account is invited AND co-organiser: answer (**Présent**), see who comes, event discussion (**💬 Discussion**, under the title); organiser side: guests and their answers, ZONE ORGANISATEUR (**Modifier** only appears on the events the demo account creates itself). QR tickets are on: answer **Présent**, then in the organiser card **Billets QR** of the event page tap **Remettre à tous les présents** (you are co-organiser) to get your own ticket (card **Ton billet**, Apple Wallet, B4.10); payment and carpool are off on this event (options of the organiser, described below for completeness). |
| Group **"Démo Apple"** | The demo account + one of our admins, with a few messages. |
| Direct message | One message from our admin to the demo account. |
| "Pot commun" | No pot is prepared: create one in Réglages › Pot commun › Nouveau pot commun; "Rembourser" appears on a transfer you owe: in the pot, ⋯ (top right) › **Membres** › "Ajouter quelqu'un" › type a first name › **Ajouter**, then **Ajouter une dépense** with "Payé par" that member, then tap the **Soldes** tab (the pot opens on Dépenses, where there is no "Rembourser") › **Rembourser**. A member added by hand has no payment details, so the "Rembourser" sheet says they have not filled in their payment profile yet; an IBAN or Revolut/Twint link only shows for a member who joined with their own account (link of the pot) and filled in "Mon profil de paiement". |
| Second demo account **"Apple-test 2"** | Number **+41 79 000 00 01**, same fixed code as the first demo account (no SMS; checked by signing in on the day of submission). Shares no group or private event with "Apple-test" and has sent it a **message request** (Discussions › **Demandes**). Sign in with it to see the sender side ("Demande envoyée", input closed until accepted). |

If you test account deletion: please do it last. Signing in again with the same number then creates a new, empty
account (the prepared data stays linked to the deleted one).

### B3. Map of the app

When the app opens, it shows the **Événements** (Events) tab. The bottom bar is a native `UITabBar`:

| Tab (signed out) | Tab (signed in) | Built with |
|---|---|---|
| Jeux (Games) | Jeux | Web content (our site) |
| Événements (Events) | Événements | Web content (our site) |
| — | Discussions | Native SwiftUI |
| Se connecter (Sign in) | Réglages (Settings) | Native SwiftUI |

Native screens opened from the web tabs: "Créer avec l'IA" (AI event assistant), Apple QR scanner, "Add to Apple Wallet"
sheet, Calendar, Contacts card, share sheet, and the Music screen (a Music tab appears only after a guest joins a
host's party with its 6-digit code in Jeux › Code, and goes away once they leave the party).

### B4. Step-by-step tutorials

#### B4.1 Sign in

1. Tap the last tab, **Se connecter**.
2. Tap the row **Se connecter** ("With your number: events, games with an account, your stats").
3. Keep **Suisse +41** selected, type the demo number (with or without the leading 0).
4. Tap **Recevoir un code par SMS** (Get a code by SMS).
5. Type the fixed 6-digit code: the app signs in automatically at the 6th digit (or tap **Se connecter**).
6. The last tab is now **Réglages** (Settings) with the profile at the top, and the **Discussions** tab appears.

A new account (not the demo one) then completes its profile: the top row of Réglages reads "Profil à compléter"; tap it
to open "Mon profil" (on the web this step is titled "Faisons connaissance"): first name, last name, nickname
(12 characters max); the photo is optional. Why a last name: Party is for real-world events, often at someone's home;
a full name lets Party's admins know who an account belongs to when they approve new accounts or handle a report. The
first and last name are private: the form says "🔒 Ton prénom et ton nom ne sont visibles que par toi et les admins"
(the person and Party's admins only); other members see the nickname and photo, unless the person turns on
**Afficher mon nom et prénom** in Réglages › Mon profil (off by default).

#### B4.2 Browse events

Tab **Événements**:

- Pills: **À venir** (upcoming), **Sondages** (date polls), **Brouillons** (drafts and proposals waiting for approval),
  **Passés** (past), **Filtres** (categories, tags).
- Top right: **+ Proposer** (just "+" on small iPhones; it moves to the bottom right once you scroll), magnifier and bell.
  **✨ Avec l'IA**: a button under the header (it floats at the bottom right once you scroll).
- Tap a card to open the event page. Top to bottom: the banner "Ne rate rien de cet événement" while this iPhone's
  notifications are off (B4.18); the event's picture (its cover, if it has one: B4.4); the title,
  with **💬 Discussion** right under it for those in the event chat (organisers, **Présent** / **Peut-être**);
  **📨 Envoyer à un ami**; date; place (for a place with an address or a map link, **Itinéraire ›** opens that link,
  else Apple Maps on the address, outside the app; with neither, no **Itinéraire ›**); "À propos";
  **Ajouter à mon agenda**; your answer ("Tu viens ?"; "Ta présence" for organisers); your ticket (and the payment of a priced event);
  the event's mini-polls, if it has any (none on the demo event, B4.6); the **Discussion** card; the **Invités** card;
  carpool; details (price, places); participants ("Qui vient ?"); for organisers, **Présences** and **Billets QR**;
  "Qui amène quoi" (who brings what); **Signaler cet événement**; and for organisers the **ZONE ORGANISATEUR**. The page
  updates live (answers, arrivals, carpool).
- Tap any name to open that person's mini-profile (**Envoyer un message**, **Fiche**, **Bloquer** · **Signaler**);
  **Fiche** opens the full profile, with **Signaler le profil** and **Signaler la photo**.

#### B4.3 Create an event with the form

1. Événements › **+ Proposer**.
2. Choose **Simple** or **Avancé** (advanced: tags ("Étiquettes"), places, price, date poll, who brings what, event discussion…).
3. Fill in **Titre**, **Description**, **Quand** (date), **Où** (place search or text).
4. To publish at once: in **Qui** (**Participants** in Avancé) › "Qui est invité ?", tap **Sur invitation**, then tick **Démo Apple · 2**, then **Publier**.
   The form opens on "Public + lien": a public event, or an invitation-only event with no group, shows
   **Envoyer pour validation** instead (our moderators check it first, 1.2).
   **Enregistrer en brouillon** keeps it as a draft.
5. The first time you publish content, the **Terms of use** sheet appears: accept to continue.
6. An event sent for approval waits in **Brouillons** with the badge "En attente de validation". Once a moderator
   approves it, it is online. We approve demo-account proposals quickly during the review.

**Répéter** (repeat), under the date, only appears for accounts our team gives the right to create recurring events
(our organiser roles); the demo accounts do not have it. A recurring event has one date at a time: once a date is
over, the next one is created with the same settings and guests (not their answers), and the page shows "🔁 …".

#### B4.4 Create an event with the AI assistant ("Créer avec l'IA")

1. Événements › **✨ Avec l'IA**: a native screen opens ("Créer avec l'IA", steps 1 La soirée · 2 Qui est invité ·
   3 C'est en ligne).
2. **Décris ton événement**: type or dictate (microphone, Apple dictation) e.g. "Raclette chez moi vendredi 20 h",
   optionally attach a photo or screenshot of a poster.
3. **Envoyer**. The first time, a consent sheet explains what is sent to Anthropic (Claude): **J'accepte** or
   **Pas maintenant** (then the form remains available).
4. "L'IA prépare ton événement…" (20–40 s). If something is missing, "Il me manque quelques infos": answer below.
   A place must be confirmed on the map ("Touche le bon").
5. Summary "**C'est juste ?**" › **Oui, continuer** (or **Corriger**).
6. Step 2 "**Qui est invité**" (web page) offers three choices: **🌍 Public + lien public**, **👥 Des groupes** and
   **✉️ Sur invitation seulement**. Tap **👥 Des groupes**, tick "Démo Apple", then "Publier pour …": the event is
   published at once. For the demo account, a public event or an invitation-only event with no group is sent for
   approval (moderators check it first). The AI never chooses who is invited or who sees the event, never turns on
   tickets, carpool, a "Pot commun" or group announcements, and never chooses a payment method (a price it reads keeps
   the default mode, **On me paie**, which the organiser can change with **Modifier**). The AI receives your nickname,
   the names of your groups, categories and tags, and people already chosen under an alias (P1, P2…), never the list of
   members.
7. Step 3: the event page opens. To change it later, use **Modifier** (the form).

**Event picture (cover).** An event drafted from a link, a photo or a screenshot gets a picture, shown at the top of
the summary and of the event page: the linked page's picture or your photo / screenshot, otherwise a poster drawn by
our server (title, date, place). Downloaded pictures and photos are re-encoded (metadata removed) and, like the
posters, stored on our own server; the app loads them from there. An event described in words only has no picture.
In this app, a cover only comes this way: the website's cover editor (photo search, official image, upload) is not in
this app. A picture is reported with its event (**Signaler cet événement**).

#### B4.5 Invite people

On an online event you organise (e.g. one you create), card **Invités** › **+ Inviter**:

- **Une personne** (one person) or **Plusieurs** (several people: unlimited by default, − / + to set places), optional
  link name ("Nom du lien"), then **Partager le lien…** (iOS share sheet), **WhatsApp**, **Messages**, **QR code** or
  **Copier**. A **Plusieurs** link is ready as soon as the sheet opens; a **Une personne** link is created by the first
  tap, which may then ask to tap again ("Lien prêt : touche encore « Partager le lien… »").
- The person opens the link, signs in with their phone like everyone, and answers.
- Each guest has the same "Invités" card with **counts only** (never names) and can create, copy and stop **their own**
  links. On a non-public event, someone who comes through a *guest's* link waits for the organiser: the
  organiser's "Invités" card shows **"… attend ton accord"** ("N personnes attendent ton accord" for several), with
  **Accepter** / **Refuser**.
- **↻ Relancer** (organisers, in the folded "Invités" card): reminds the guests who have not answered, at most one
  notification a day; guests without the app or notifications get a link the organiser shares himself.
- Places: when an event with a seat limit is full and the organiser keeps a waiting list, new answers go to the
  **liste d'attente** ("Complet · liste d'attente ouverte"); when a seat frees up, the next person is in and is notified.
- Groups: Réglages › Groupes › a group › **Inviter** › **Le lien du groupe** (reusable group link: WhatsApp, Copier,
  Autre, QR code). Someone without an account who
  opens a group link only sees the group's name, emoji and colour and the nickname of who invites, never its members.
- Friends: Réglages › **Mes amis dans Party** (optional; Contacts access is asked only after an explanation, and limited
  access is respected). It lists your phone contacts already on Party (matched with a hash of each number made on the
  iPhone; names never leave it), and contacts not yet on Party: each has its own button that opens Apple's Messages
  composer with your personal link, which you read and send yourself, one contact at a time. No select-all; Party sends
  nothing.
- Attendance by hand: organisers can add people to the attendance by hand, members or people without an account
  (e.g. "Théo, Léa's cousin"), to count them; people without an account are never notified and their names are never
  shown to guests, who only see numbers; names pass the same filter. A blocked person can be neither noted present
  nor added as a co-organiser.

#### B4.6 Answer an event

On an event page: **Présent** (going), **Peut-être** (maybe), **Absent** (not going). Each answer shows its time.
Absent removes you from the carpool. An event may also have mini-polls (questions with choices), right after the answer
(and your ticket): they are created in the form by accounts whose role allows it, not by the demo accounts, and the
demo event has none. A guest votes in them (on an event with a fixed date, once they answered **Présent** or
**Peut-être**; until then "Réponds Présent ou Peut-être pour voter."). The results are visible at once, unless the
organiser chose "Résultats après vote": the poll then says "Les résultats s'affichent après ton vote.", and once the
guest has voted, "✓ Ton vote est enregistré." until the results appear.

#### B4.7 Vote on a date poll

On an event whose date is still a poll (none is prepared in the demo data) › for each date **Oui** / **Si besoin** / **Non** ›
**Valider mes dates**. The organiser later taps **Fixer cette date**: "Oui" and "Si besoin" become "Présent".

#### B4.8 Add to calendar

On an event: **Ajouter à mon agenda**. On iPhone, the first tap opens iOS's own prompt to subscribe to a personal
calendar "Vendredi Party" (a private feed for this account), with the event in it; afterwards the event follows any
change on its own, and each later **Présent** or **Peut-être** adds that event by itself. This asks for no Calendars
permission. After **Valider mes dates**, a date poll offers to add the voted dates the same way. The small link under
the button ("Autre agenda : Google, Outlook…", later "Pas dans ton agenda ? Le rajouter") offers other calendars
(Google Agenda and Outlook open in Safari), a link to copy, or **Juste cet événement**: a one-off copy of the event; in
a date poll ("Les dates vont directement dans ton calendrier"), this puts the voted dates straight into the iPhone
calendar (Calendars permission asked at that moment) and removes the unused ones once the date is fixed.

#### B4.9 Carpool

On an event where the organiser turned it on (option off by default; off on the demo event), card **Covoiturage**: **🚗 Je conduis** (offer seats, optional
departure town) or **🙋 Je cherche une place**, then **Monter** / **Prendre**. Only participants and organisers take
part. No money, no cost sharing.

#### B4.10 QR ticket and Apple Wallet

On an event with the option "Billets QR" (on for the demo event: answer **Présent**, then hand yourself the ticket with
**Remettre à tous les présents** in the organiser card **Billets QR** of the event page), once your ticket is handed to
you, card **Ton billet** › **Afficher ›**: the QR code to show at the door, and Apple's badge **Ajouter à l'app Cartes
Apple** (native PassKit sheet). Organisers hand a ticket with **Remettre le billet** (one guest) or **Remettre à tous les
présents** (card **Billets QR**, whose switch reads "Billets à scanner à l'entrée"; also on the entry screen), or it
arrives automatically when they confirm a payment; they check tickets at the door with **📷 Scanner les billets**
(ZONE ORGANISATEUR, shown only while tickets are on; Apple's native QR reader). A ticket never exists unless the
organiser turned tickets on. Without tickets, a priced event paid on site shows **Entrée : arrivées et paiements**
instead: an "Entrée" page, without camera, to note arrivals and on-site payments.

#### B4.11 Paying for a real-world event (outside the app)

An organiser may set a price per person for a **real-world** event (a dinner, a seat, an activity) and choose how
people pay:

- **On me paie** (pay me): the organiser's own payment link (e.g. Revolut), Twint number or IBAN, shown to participants;
- **Paiement en ligne**: a ticketing / payment page of a third party (https link);
- **Sur place**: cash or card on the day — nothing to do in the app.

Guest side, on a priced event after **Présent** (the demo event is free): **Payer [organiser] · 10 CHF** opens the organiser's details
(**Payer en ligne · 10 CHF ↗** opens the ticketing page); a payment link opens **outside the app (Safari or the provider's app)**. Back in Party, **J'ai payé** is only a note to the organiser.
With **On me paie**, the organiser confirms it: **Reçu ✓** / **Pas reçu** (which asks first: "Oui, pas reçu (la personne
est prévenue)"); in the **Paiements** card, the organiser can also note **A payé ✓** for someone who paid without
noting it, and undo it with **Annuler le paiement** › "Oui, pas payé". With **Paiement en ligne**, the organiser
simply sees who noted they paid (the third-party site is not theirs to check). While "Paiement ouvert" is off, guests only see "paiement bientôt possible".

Party never sells anything, never processes, holds or transfers money, and offers no digital goods: these are payments
between real people for real-world goods and services consumed outside the app (guideline 3.1.3(e)). No in-app purchase
is involved.

#### B4.12 Discussions (group chats, direct messages, message requests)

Tab **Discussions** (signed-in accounts):

1. Open **Démo Apple**: group conversation with a few text messages; text, photos and voice messages can be sent,
   with replies, reactions and mentions.
2. The first message you send in a group asks you to accept the **Terms of use**; for a direct message they are asked
   as soon as you tap **Écrire à …** (before writing).
3. **Long-press a message** › **Répondre**, **Copier**, **Signaler** (report: choose a reason, optional comment, optional
   box "Joindre les 10 messages précédents"; a reported photo or voice message is copied for our moderators).
4. **Who can write to whom** (decided by the database): people with a real link (a shared group other than "Membres
   Vendredi Party", a shared private event, or the organiser of an event you answered) write directly. Anyone else can
   only send a **message request**: one text message, no photo, voice, link or phone number, nothing more until accepted.
5. **Demandes** (top of the list): each request shows the sender's mini-profile and message with **Accepter**,
   **Supprimer**, **Bloquer**, **Signaler**. The sender is never told of a refusal. Settings › Confidentialité ›
   **Demandes de message**: "Tout membre" (default) or "Personne". Limits: 10 new requests a day, 30 pending.
6. **Nouveau message** (pink button): suggestions come only from real links (your groups, people met at an event in the
   last 60 days, your phone contacts already on Party if you allow Contacts); search by first name, last name or nickname,
   never by phone number. Choosing 2 or more people creates a **private group** (name, emoji, colour, invitations to
   accept), which our administrators never read; it is moderated through reports, like direct messages.
7. **Mini-profile**: tap any name or photo (chats, guest lists, groups…) › **Envoyer un message** (disabled with
   the reason when not allowed), "Déjà vu N fois" (past parties attended together), upcoming events in common,
   **Bloquer** · **Signaler**.
8. Blocking: messages from the blocked person disappear at once (groups, direct messages, event discussions), removes their requests,
   notifies our moderators, and stops them writing to you, mentioning, inviting you or seeing your profile; they are not
   told. Unblock: Réglages › Confidentialité › **Personnes bloquées**.
9. Read receipts ("Vu") in direct chats only if both people keep **Confirmations de lecture** on; "écrit…" is a live
   signal, never stored. Neither appears in a request or with a blocked person.

Each event can also have its own **Discussion** (organiser's option "Discussion de l'événement"), with the same rules: on the
event page, **💬 Discussion** under the title or the **Discussion** card opens it (native screen). Only
the organisers and guests who answered **Présent** or **Peut-être** are in it; on a date poll, it opens once the date
is fixed (the page says so). **@toutlemonde** and announcements (📣, pinned) are for the organisers only.

**Ma note privée** (mini-profile or profile of a member): a private note of up to 500 characters, seen only by its
author, never by the person, never shown to our admins, never shared.

#### B4.13 Groups

Réglages › **Groupes**: your groups, **Nouveau groupe**, members, **Inviter** › **Le lien du groupe** (WhatsApp, Copier, Autre, QR code),
"Montrer mon numéro dans ce groupe" (hidden by default), leave a group. On a group's page, **Signaler le groupe**
reports its name (and **Signaler la photo du groupe** its photo) to our moderators. Group admins can set roles
(co-admin, organiser) and who may invite, create events, write or pin; optional approval of new members.

**Event guests in a group (organiser option, off by default).** In step 2 "Qui est invité" or in the event's guest card
("Régler"), the organiser can pick one group they manage and belong to, or "Nouveau groupe" (name filtered, terms
required); "Membres Vendredi Party" can never be chosen. Each guest then sees, right under the answer buttons, a large
**unticked** box "Rejoindre aussi le groupe « … » de …" that explains what members will see (nickname, name, photo; the
phone number stays hidden), that they can write in the group chat and invite them to future events, and that they can
leave at any time. Only a guest who ticks the box joins (whatever the answer); the answer never depends on the box.
A guest who answered without ticking keeps a "Rejoindre le groupe" button on the event page (no reminder, no
notification). After joining, a personal notification "Tu es dans le groupe X" (own switch in Réglages › Notifications)
and a banner in the group chat with **Quitter**; group members are not notified. Someone who left is never put back
without their own action; blocked people are never added. From the end of the event and for 7 days, the organiser may see "🎉 Garder cette
bande ?": it only sends **invitations** to the group, once per event, which each person accepts or declines. No reward
of any kind is attached to joining.

#### B4.14 Games

Tab **Jeux**:

- **Salle de jeux** (game room): **Créer une salle** (or type a friend's 4-digit code in **Code** › **Rejoindre**). Others
  join with the QR or the code. In the room, everyone votes for the next game; the host taps a game to launch it, and
  **🎮 Changer de jeu** brings everyone back to the room. **Quiz** can be played alone; most other games need 2+ phones.
- **🧠 Jeux solo** › **Méninges** › **Faire chauffer**: daily brain warm-up (speed, memory, logic), 3 lives.
- Each game has a **?** with its rules.
- **No drinking games** (since the 1.4.3 rejection of 24 November). Removed from the App Store app, permanently for this version:
  every game linked to drinking by its origin, rules or texts (**Pyramide, Je n'ai jamais, Qui de nous ?, Roulette,
  Beer pong, Biskit, Purify Test**), every drink option of the other games, the "Hot" / "Mix" question modes and the
  "WTF" theme of Pour ou contre. They are not renamed or turned into points: they are simply absent. **Tu me connais ?**
  and **Le Masque** are also absent from the App Store app (28.11): they need answers typed by the players, while in this
  app answers are always picked among choices (see "Answers" below). The remaining games are Quiz, Qui est
  le plus… ?, L'Intrus, Président, Pour ou contre, Le Divan, Le Reflet, Qui es-tu vraiment ?, the 3D games and Méninges; their questions and words never mention alcohol, drunkenness or
  drugs. Our server refuses the removed games to the App Store app at creation, by code, by QR, in a game room and
  when reading a game.
- There is **no gambling**: no bets, no money, no prizes, no purchases. Casino and Blackjack are hidden and refused by
  our server in the App Store app.
- In the App Store app, games stay **unlimited without an account**; an account (phone number) is needed only for
  events, groups and chats.
- **Players**: before joining or creating a game, each player ticks "J'ai 18 ans ou plus et j'accepte les conditions
  d'utilisation" (the words "conditions d'utilisation" open the terms); our server checks it.
- **First names**: a player signed in with a Party account plays under the account's nickname (filtered like every
  nickname), with no question: only the box above is ticked. A guest without an account types a first name under
  "Comment tu t'appelles ?"; our server filters it and refuses it at once (insults, hate, drink or drug words, emoji or
  symbols): the player is asked for another one. The same filter applies to a first name changed during a game (a
  refused change is ignored) and to a player without a phone that the host adds with **＋ Ajouter**. In a game the app
  has entered, a first name from our website that this filter refuses is shown as "Joueur N" to the whole table.
- **Report a first name**: ☰ › **Participants** › 🚩 next to another player's name › "Signaler ce prénom": that name
  becomes "Joueur N" for the whole table at once (in the game and its game room, website players included, and it can
  no longer be changed), the report is logged and our moderator is notified at once (handled within 24 hours).
- **Rankings**: in the app, the Quiz's overall ranking and the Méninges ranking show every other player as
  "Joueur N"; only your own name is shown to you.
- **Answers**: no other text typed by a player is shown to anyone else. In L'Intrus, the eliminated "Fantôme" picks
  the civilians' word among 6 proposed words; Pour ou contre only uses Party's own dilemmas. The only other typing is
  in Méninges' solo word game ("Débuts de mots"): the words are checked against a French dictionary and seen by
  the player alone.
- **Why there is no "Bloquer" inside a game**: party games are meant to be played together in the same place and need
  no account; in the app, the game view shows no profile or photo of a player, so there is nothing to block there.
  Instead, a report acts at once for the whole table (above), any player can leave a game at any time, and the host can
  remove and ban a player. Blocking, common to the whole app, is for accounts: profiles, mini-profiles, Discussions and
  message requests (B4.12, B6).
- A player who taps **Plus tard · jouer seul à Méninges** only sees Méninges; a signed-in player's results are
  compared with other members shown as "Joueur N" in the Méninges ranking;
  **👥 Jouer avec les autres** brings the first-name screen back.
- **Index of games (4.7.4)**: all games are first-party, written and hosted by the developer; there are no third-party
  mini apps or games (the games page served to the app and the native bridge are ours too: see B5, 4.7). One universal link opens the games index, the **Jeux** tab of the app: https://party.bobycharbon.ch/?tab=games ;
  tap **Créer une salle** to see and vote among the 11 group games (Méninges, solo, is on the same tab). Games offered in the App Store app: Quiz, Qui est le plus… ?, L'Intrus, Président, Pour ou contre, Le Divan,
  Le Reflet, Qui es-tu vraiment ?, the 3D games Néon Knockout, L’île qui s’effondre and Braquage en miniature
  (11 games), and Méninges (solo).

#### B4.15 Music

The App Store app shows **no Music tab by default**. At a party at the host's place (the host's speakers and music
account), a guest opens **Jeux**, types the host's **6-digit** party code in **Code** (4 digits = a game; the screen says
so under the field) or scans the host's QR: a **Music** tab appears in the tab bar and the native Music screen opens. The
tab goes away (back to Jeux) as soon as the guest is no longer in the party: "Quitter la soirée" at the bottom of the
Music screen, the host ends the party or changes its code, the host removes the guest, or the app is relaunched after
the party ended. Music is only meant for the people at the host's place, so it stays out of everyone else's way. Search a song ("Titre, artiste ou lien") and add it to the shared queue.
**Un mot à l'hôte** ("Ton message"): an optional message to the host (word-filtered, like the host's reply); the host
is the developer's own team and can ban a guest; other guests never see it. Optional
Live Activity for your song: while one of your songs is queued, a countdown "Ton titre arrive" can show on the Lock
Screen and in the Dynamic Island; it ends by itself once the song has played, and it can be turned off in the
iPhone's Settings › Party (Live Activities). Without a running party there is nothing to join: Music needs a host
playing on Sonos at home, so it cannot be opened without a party running at the host's place. To try it during the
review, ask us through App Review (or support@vendrediparty.ch): we start a party at the time you choose and send its
code in that reply only (never in these notes). Search
results are credited to Spotify ("Résultats Spotify", each song opens in Spotify); song suggestions never require an
account. The share extension ("Party !" in the iOS share sheet; its screen is titled "Partager dans Party") does not touch Music in this app: it only offers "Créer
l'événement" from a shared link (the AI assistant drafts the event, you review it before publishing).

#### B4.16 Shared expenses ("Pot commun")

Réglages › **Pot commun**: shared expense lists for a group of people who spend together (who paid, who owes what);
names, titles and notes pass the app's word filter. A pot is joined with its link, or automatically through an event: when the organiser of
an event chose a pot for it, everyone who answers **Présent** is added to that pot, and so is anyone the organiser marks **Présent**; anyone can leave it at any time in Réglages › Pot commun ›
**Quitter ce pot commun**. Members of a pot see each member's name. A member's payment details (IBAN, Revolut, PayPal,
Twint) are shown to the other members if they created the pot or joined it themselves with its link; someone added
automatically (by an event or by another member) keeps them hidden in that pot until choosing
**Montrer mes moyens de paiement dans ce pot**; either can switch it at any time. This is stated in the privacy policy. Adding an expense or a receipt photo
requires accepting the **Terms of use**, and each expense and receipt photo has **Signaler** (report). Receipts can be scanned
(VisionKit; optional AI reading with consent). It only records amounts; repayments happen outside the app: "Rembourser"
only shows that member's own payment details (IBAN or a payment link such as Revolut, PayPal, Twint or Lydia) (opens Safari or copies it). No money goes through Party and
nothing digital is unlocked.

#### B4.17 Feedback ("Ton avis")

Réglages › **Ton avis** (shown to members whose role includes it; a brand-new account may not have it): send an idea or
a bug report to the Party team (the publisher); optional AI writing help (consent required).

#### B4.18 Notifications

Réglages › **Notifications**: one switch per type, grouped as Général, Jeux (party host only), Ton avis, Événements (new event,
reminders, event discussions…), Discussions des groupes, Amis, Comptes et modération, Quand j'organise. Music notification settings appear only for the host of a music party; a
guest's switches are on the Music screen. The moon icon
(top right of Réglages) pauses notifications for a while. Each event page has **🔔 Sourdine** (mute). The app works
without notifications. iOS permission is asked only when you turn them on (e.g. the banner "Ne rate rien de cet
événement" on an event page).

#### B4.19 Privacy, AI consent, blocked people, terms

Réglages › **Confidentialité**: "Noms de mes contacts" (optional), **Personnes bloquées**, **Conditions d'utilisation**
(terms, contact), the **IA de Party** consent (withdraw or give again), then the full privacy policy.

#### B4.20 Delete the account

Réglages › **Gérer mon compte** › type **SUPPRIMER** › **Supprimer définitivement mon compte**. It deletes the profile,
photos, answers, votes, messages, the events the person created, game stats, AI consents and AI usage log.
**Se déconnecter** (sign out) is just below.

### B5. Content that is loaded from our server

Honestly stated: the **Events** and **Games** tabs (and a few settings pages for admins) are our own website,
`https://party.bobycharbon.ch`, displayed in a `WKWebView`, maintained by us. Our server recognises the App Store app
(its User-Agent) and always gives **every user of this app** the same dedicated version: no drinking game or drink
option, no party bar, no Casino / Blackjack, no Hot / Mix questions; a Music tab only while in a host's party (B4.15). Our public website is separate;
the app never opens its games.

- What comes from the server: the whole Events module (lists, event pages, invitations, date polls, tickets, payments,
  carpool, event discussions, activity), all multiplayer games and Méninges, the admin "Annonce et
  maintenance" page.
- What is native in the binary: tab bar, Music screen (guest and host, opened from Jeux › Code), Settings and all its pages, Discussions, Groups,
  "Ton avis", the AI event assistant, "Pot commun", offline screen, announcement banner, QR scanner, Wallet, Calendar,
  Contacts, share extension, push notifications.
- The page can only call a fixed set of native features exposed by the app (`window.PartyNative`: tabs, push, Wallet,
  calendar, contacts names and "add to contacts", QR scan, AI screen, event chat, announcement, haptics, and the
  group chat, direct message and "Nouveau message" screens). Server content never adds or
  changes native features, and no executable code is downloaded into the binary (2.5.2).
- 4.7 (4.7.2, 4.7.4): the pages and scripts served to the app (the games page under `/static-store/`, the Events
  module) and the native bridge `window.PartyNative` are written by the publisher. No third-party mini app, mini game
  or plug-in runs in the app, and the bridge is only injected into our own pages, never into a third-party page or
  software. The only outside code is open-source libraries that we host on our own server with our pages (for
  example three.js for the 3D games).
- Only our domain, our authentication provider and the host's music sign-in open inside the app; **every other link
  opens in Safari** (no unrestricted web browsing).
- Because the Events and Games tabs are web content, they can be improved without a new binary; any **major new
  feature** delivered this way is described in these notes before it is turned on in production (2.3.1(a)). Pronos,
  Agenda (availability sharing, booking links), the companion, Souvenirs (event photos) and the event-cover editor are
  not available in this app, and the removed games stay removed for version 1.0.0. They
  would only come in a future app version submitted for review and approved, never for this version.
- Event covers: an event page shows its cover when it has one. In this app, an event only gets one when the AI
  assistant drafts it from a link, a photo or a screenshot (B4.4); the picture is stored on our own server and the app
  loads it from there.
- Documented here, not hidden (2.5.19): The screens of Pronos, Agenda and Souvenirs, the companion (screens, widgets,
  member-card section, icon shortcuts, settings), the private card panel of the removed Pyramide game and the Purify Test
  stats screen are not compiled into this build. Code that stays in the binary but is never opened by it (each switched
  off by the app itself, `AppConfig.isStoreApp` / `storeLocked`, never by the server):
  - the notification switches of features that are off in this build: bar, Agenda ("Demandes de rendez-vous") and
    Pronos, in Settings › Notifications;
  - Music for guests: the Share extension's "add a song to the queue" path, the "Ajouter un titre" icon shortcut,
    and the Music section of Settings › Notifications (shown only to the host of a music party; a guest's switches
    are on the Music screen);
  - the AI assistant's "Modifier avec l'IA" mode (changing an existing event by text): ignored by this build, and its
    only entry, "✨ IA" on the event page, is never shown in this app; events are changed with the
    Modifier form (B4.4);
  - the host's "Ouvrir l'admin du site (secours)" button (web admin, not part of this app).
  Apart from the host's Music section, no screen, setting, link or server answer can open them. Also compiled but never shown in this app: a few labels
  kept for server answers this app never receives (a companion reaction after adding a song, a companion feedback
  area, companion item names in moderation labels, the link of an Agenda booking notification), the Pronos and bar
  paragraphs of the full terms (removed from the screen by the app) and two drink emojis of the group emoji list
  (never offered). The event-cover editor of the website (photo search, official image, upload) is also served but
  switched off for this app (B9).

### B6. User-generated content and safety (1.2)

- **Who can post**: only signed-in people with a verified phone number (answers and votes also need a complete profile:
  first name, last name, nickname).
- **Terms of use** must be accepted before the first content (message, event, group, nickname…); they forbid harassment,
  hate, sexual or violent content, illegal content, spam; zero tolerance. Users must be **18 or older**.
- **Word filter** on messages, nicknames, names, group names and places. In the games of the App Store app the only
  typed text shown to other players is a first name (the account's nickname, or a guest's typed first name, refused
  by our server if the filter rejects it); answers are picked among choices (B4.14).
- **Signaler** (report) on every message, profile, profile photo, event (its picture included) and poll, on a player's first name in a game
  ("Joueur N" at once for everyone, logged for moderators), on group names and photos (**Signaler le groupe**), and on "Pot commun" expenses and receipt photos. In every game the host can remove or ban a player.
- **Games and blocking**: a game needs no account and its view in the app shows no profile, so there is no "Bloquer"
  inside a game; a reported first name changes at once for the whole table and the host removes or bans. "Bloquer"
  works for accounts everywhere else (next point).
- **Bloquer** (block) from a profile, a mini-profile, a direct chat or a message request; messages from a blocked
  person disappear at once and the block is reported to moderators.
- **Message requests**: people without a real link can only send one text message, which the recipient accepts or not;
  "Demandes de message: Personne" turns them off. Direct messages and private groups are never read by our admins;
  reported content (with its photo or voice message) is copied for moderators.
- **Moderation**: reports are read and handled by the publisher within 24 hours, with a copy of the content; the
  publisher hides content (the author is told why and how to appeal), warns, suspends or bans accounts.
- **Contact** published in the app (Settings › Confidentialité › Conditions d'utilisation) and on the support page:
  support@vendrediparty.ch.

### B7. Changes since the 1.4.3 rejection (24 November 2026)

New build, and our server, permanent for this version of the App Store app:

- Removed from the App Store app: every game linked to drinking — **Pyramide, Je n'ai jamais, Qui de nous ?, Roulette,
  Beer pong, Biskit, Purify Test** — and the former "Alcohol" games category; every drink option of the other games;
  the "Hot" and "Mix" question modes and the "WTF" theme of Pour ou contre; the party bar (menu, orders, notifications,
  settings); Casino and Blackjack. The Music tab is not shown by default: it appears only after joining a host's music
  party from Jeux › Code (6 digits) and goes away once the guest leaves it (B4.15).
- Nothing was renamed or converted: the removed games and options are simply absent from the app. (Separately,
  L'Intrus is the former "Undercover", renamed for trademark reasons; it never was a drinking game.)
- Remaining games use points only; their questions and words never mention alcohol, drunkenness or drugs; in the
  games of the app, answers are picked among choices and the only typed text shown to the table is a player's first
  name, filtered by our server and reportable ("Signaler ce prénom", B4.14).
- Our server recognises the App Store app and refuses the removed games to all its users: creation, code, QR, game
  room and reading. Our public website is separate.
- The demo event lists no alcohol and no longer asks you to order at a bar.
- Party is for adults (18+) and is rated 18+. Our App Store texts show no alcohol.
- In this build, the in-app terms and privacy policy show no bar, no drink and no Pronos; "Mes stats de jeu" shows
  Méninges only; the camera prompt no longer mentions the bar; no drink emoji in the group or "Pot commun"
  pickers; no "Ajouter un titre" shortcut on the icon; Music notification settings appear only for the host of a music
  party (a guest's switches are on the Music screen); the Music screen credits Spotify ("Résultats Spotify"; each song opens in Spotify).
- Pronos, Agenda (availability sharing and booking links; "Ajouter à mon agenda", the personal calendar feed of
  events, is in this version), the companion and Souvenirs are not available in this app (only a future version,
  submitted for review, could add them); the
  "bar" tag is not listed in Settings › Notifications; song suggestions at a music party never require an account.
- Le Masque and Tu me connais ? (answers typed by the players) are not in the App Store app.
- Support URL: a dedicated support page (contact, publisher, FAQ); privacy URL: the app version of the policy.
- Wallet tickets show the issuer's contact on the back (publisher, support e-mail, support page).
- The share extension ("Party !" in the share sheet) only offers "Créer l'événement" (an event drafted from a link by the AI
  assistant); it no longer adds songs to a music queue.
- A report made inside a game ("Signaler") also notifies our moderator at once, besides the moderation log.
- The demo organiser's nickname no longer contains a special character shown as a logo, nor a flag.
- Terms version of 25 November 2026: every account accepts the displayed text again before its next content.
- Notifications already received no longer show that special character either.
- Events created with the demo account and reserved to the group "Démo Apple" are published at once; public events
  are checked by our moderators first (anti-abuse, 1.2).
- The privacy policy confirms that each processor protects data at least as well as the policy, describes the data
  of "Pot commun" and says what stays for others, without any link to you, after an account is deleted.
- Quiz questions naming another phone platform are not drawn in the app.
- Pronos, Agenda, the companion and Souvenirs stay off in this build even if our server turns them on for the website; the
  "Pot commun" button that shows a member's payment details is now "Rembourser" (no card icon).
- The privacy policy states that Party's server is hosted in France by the publisher (database by Supabase, Zurich),
  and the AI consent sheet says that feedback given to the AI may be published on GitHub, where anyone can read it,
  without name or number, to fix the app; that consent is asked again (new version of the text).
- Only the iOS app is submitted: no tvOS version is attached to this submission.
- Public events whose title, description, place or polls mention a drink, a bar outing (happy hour, afterwork, pub crawl…),
  tobacco, shisha or vaping are not listed in the app (only their guests and organisers see them).
- An index of the games (all first-party, with a universal link) is in B4.14 (4.7.4).
- "Pot commun" names, expense titles and notes now pass the same word filter as the rest of the app (1.2).
- The App Store description lists the "Partager › Party !" extension (an event from a link); it no longer mentions the
  music party nor "mini-sondages", which the demo accounts cannot create.
- Small changes of this build: "Ajouter quelqu'un" to a group also finds a member by their exact Swiss phone number
  (never a list of members), and if nobody is found it offers "Inviter le numéro …": the person sees the
  invitation when signing up with that number; the invitation page says, like the event page, that answering
  Présent joins the event's "Pot commun"; refusing the terms ("Plus tard") always says what to do next and where to accept them later; a blocked
  person's mini-profile offers "Débloquer".
- Payments: once the organiser confirms a payment and tickets are on, the guest gets a QR entry ticket (Wallet) for the real-world event;
  nothing digital is sold or unlocked.
- "Pot commun": answering **Présent** to an event whose organiser chose a pot (or being marked Présent by the organiser) adds you to it (you can leave it at any time in Réglages › Pot commun);
  the privacy policy says so, and says that members see each name, while a member's payment details stay hidden in
  that pot until they choose "Montrer mes moyens de paiement dans ce pot" (B4.16); the creator of a pot and those who
  join it with its link show theirs. Expenses and receipt photos have
  **Signaler**.
- The privacy policy now names Supabase (a US company; the data is hosted in Zurich) among the transfers, says what
  the AI event assistant receives (your nickname, the names of your groups, categories and tags, and people already
  chosen, sent as aliases P1, P2…; never the list of members), and gives how long the sign-in log
  (12 months) and people searches (1 hour) are kept.
- Co-organisers are suggested only among people the organiser is linked to (shared groups other than "Membres Vendredi
  Party", shared events), never a blocked person nor the whole member list.
- A group link opened without an account shows the group's name, emoji and colour and who invites, never its members.
- The terms sheet always shows "Party est réservée aux 18 ans et plus" right above "J'accepte", without scrolling.
- The discussion of a date poll opens to guests once the date is fixed and they answer Présent or Peut-être (B4.12).
- After a report ("Signaler"), the sheet gives our contact (support@vendrediparty.ch) for urgent cases; reports are
  handled within 24 hours.
- Blocking someone also prevents being added by them as a co-organiser or noted present by them.
- The privacy policy (28 November 2026) adds attendance noted by hand (people without an account: name seen only by the
  organisers, others see numbers), the group link preview, when "Pot commun" payment details are shown, what the AI
  receives when it edits an event, the optional message to the Music host, and that a Music party is kept 3 days at most.

### B8. Permissions (asked only when needed)

| Permission | When it is asked |
|---|---|
| Notifications | When you turn notifications on (Settings or the event banner) |
| Camera | Scanning a QR code (party, game, ticket) or a "Pot commun" receipt, or taking a profile, group or chat photo |
| Photos | Choosing a photo; "Add to Photos" on a long-press of an image |
| Microphone + Speech recognition | Only while you dictate (AI assistant, feedback) or record a voice message |
| Calendars | Only in a date poll, if you choose **Juste cet événement** among the choices under **Ajouter à mon agenda**: the voted dates go into the iPhone calendar, and the unused ones are removed once the date is fixed. **Ajouter à mon agenda** itself asks for nothing: iOS offers to subscribe to the calendar "Vendredi Party" (B4.8) |
| Contacts | Optional "Noms de mes contacts", "Tes contacts sur Party" in Nouveau message, or Réglages › "Mes amis dans Party": numbers are hashed on the iPhone, names never leave it; an SMS invitation is only one you send yourself from Messages |

No location, no tracking, no App Tracking Transparency prompt (nothing to track).

### B9. What is not in this app

No in-app purchase, no subscription, no ads, no tracking or analytics SDK, no gambling or simulated gambling, no loot
box, no prize, sweepstake or lottery, no cryptocurrency, no virtual currency for sale, no rewards for ratings or reviews, no drinking game, no
party bar, no Music tab outside a host's party, no Pronos, no Agenda (availability sharing, booking links;
**Ajouter à mon agenda** only subscribes to the calendar "Vendredi Party", B4.8), no companion, no Souvenirs, no
event-cover editor (in this app, a cover only comes from the AI assistant, B4.4). Paying an organiser never unlocks anything in the app; the QR
ticket is for door entry only. No
third-party sign-in (phone + SMS code only, so Sign in with Apple is not required by 4.8). The Apple TV app shares this
record but is not part of this submission.

### B10. Contact

support@vendrediparty.ch — we answer during the review and can approve the demo account's proposals or prepare more
data on request.

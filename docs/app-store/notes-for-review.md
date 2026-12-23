# Vendredi Party — Notes for App Review (iOS 1.0.0)

> ## ⚠️ À FAIRE AVANT ENVOI (pour l'admin — encadré ignoré par le PDF, qui commence à la partie B)
>
> Version 1.0 (manifeste `docs/app-store/manifeste-v1.md`, décision de l'admin du 16.12) : l'app ne garde que les
> événements et ce qui sert à y aller. Ce dossier ne décrit QUE ce qui est dans l'app ; tout ce qui est DEHORS (jeux,
> musique, extension Partager, contacts du téléphone, « Ton avis », Apple TV…) n'y apparaît que pour dire qu'il n'y est pas.
>
> État de la démo en PRODUCTION après les 22 fichiers puis `2026-12-15-demo-redate-apply.sql` (lu en lecture seule le
> 23.12 ; checklist § 0) :
> 1. **« Apple-test »** (`+41 79 000 09 99`, code fixe : Supabase prod › Test OTP, jamais dans le dépôt) : Guest+, profil
>    complet avec photo ; CGU de la version en vigueur retirées par demo-redate (la revue verra la feuille des CGU) ;
>    accord IA redemandé (version 5 de l'accord dans l'app).
> 2. **« Soirée démo Vendredi Party »** : sur invitation (sans lien public ni groupe), à 28 jours, 19 h – 1 h, lieu
>    « Chez Boby » sans adresse ; Apple-test invité ET co-organisateur, sans réponse ni billet ; Billets QR ALLUMÉS sans
>    billet remis ; ni prix, ni covoiturage, ni Pot commun, ni mini-sondage ; discussion allumée (3 messages de Boby,
>    l'annonce de bienvenue épinglée). Un seul autre Présent : Boby.
> 3. Groupe **« Démo Apple »** : 2 membres (Boby + Apple-test, « Démo Apple · 2 »), 3 messages texte, ni photo ni vocal ;
>    inviter, créer un événement et écrire ouverts aux membres, « Événements à valider » éteint (TRY IT 2 publie aussitôt).
> 4. Un **message privé** de Boby à Apple-test (1 message).
> 5. **« Apple-test 2 »** (`+41 79 000 00 01`, même code) : Guest, profil complet, aucun groupe ni événement en commun ;
>    demo-redate refait sa demande de message (« Salut, on s'est croisés à la soirée démo ? ») et accepte les CGU pour lui.
> 6. **Pas de Pot commun** pour Apple-test (le nettoyage de la démo le sort du vrai pot où il était) : TRY IT n'en parle
>    pas ; B2 et B4.14 disent comment en créer un. Pas de « Démo Apple · Sondage » (aucun fichier ne le crée).
> 7. Cloche d'Apple-test après demo-redate : « … t'a ajouté comme co-organisateur », « Nouveau message de Boby » et
>    « 💬 Apple-test 2 veut t'écrire ».
> 8. Copier la **partie A** (bloc ci-dessous, sans les ```) dans App Store Connect › App Review Information › **Notes** :
>    c'est aussi `ios/appstore/review-notes.txt` (même texte, envoyé par `tools/appstore_submit.py`). App Store Connect
>    compte en OCTETS : octets UTF-8 + retours à la ligne ≤ 3 950 (`tests/test_dossier_apple_v1.py`).
> 9. Exporter la **partie B** en PDF (`tools/guide/README.md`) et la joindre (App Review Information › **Attachment**).
> 10. Pendant la revue : valider vite toute proposition d'Apple-test (« … attend ta validation »), garder l'IA sous son
>     plafond mensuel, AUCUNE mise en prod ni maintenance, develop gelé.

---

## PART A — Text for the "Notes" field (3,915 bytes + 23 line breaks = 3,938, limit 4,000)

```text
ABOUT
"Vendredi Party": free app by Ludovic Trombert, individual developer in France, for anyone organising real-world events. French, 18+. No ads, tracking or IAP. PDF guide attached.
CHANGES SINCE THE 1.4.3 REJECTION
This build has no games, no music and no party bar: none is in the binary, and our server offers none to this app; our website is separate. The app keeps only events and what helps people get there: invitations, answers, QR tickets, chats, groups, shared expenses. Also left out: the share extension, phone contacts and in-app feedback.
SIGN-IN
Sign-in first: every feature is personal (invitations, answers, tickets, chats); an invitation link can be read without an account. Last tab "Se connecter" > "Se connecter": phone + 6-digit code. Demo "Apple-test": number and code in the sign-in fields, no SMS.
TRY IT
1. Events > "Soirée démo Vendredi Party" (you are co-organiser): answer "Présent", open "Discussion", then in the "Billets QR" card tap "Remettre à tous les présents": your QR ticket appears ("Ton billet", Apple Wallet on iPhone).
2. Events > "+ Proposer" > "Sur invitation" > tick group "Démo Apple" > "Publier": live at once. A public event goes to our moderators first (1.2).
3. Discussions > "Demandes": a message request from "Apple-test 2" ("Accepter", "Supprimer", "Bloquer", "Signaler"). In group "Démo Apple", long-press a message > "Signaler".
NATIVE (4.2)
Tab bar, Settings, Discussions (event chats included), Groups, AI assistant "Créer avec l'IA", "Pot commun" with receipt scan, push, Apple Wallet, QR scanner, Calendar.
WEB CONTENT (2.5.2)
The Events tab is our own site in a WKWebView, the same for every app user; other sites open in Safari. It can only call a fixed set of native features; no native code is downloaded. Not in this version (only a future reviewed version would add them): Pronos, availability sharing, virtual pet, Souvenirs, cover editor.
EVENTS
Links for one person or "Plusieurs"; guests make and stop their own links. Not public: a guest's guest waits ("... attend ton accord"). Date poll, calendar feed, carpool (no money). Events need a complete profile (nickname max 12 characters). Updates live; tap a name to open the profile; each answer shows its time.
PAYMENTS (3.1.3(e))
Party never sells, holds or moves money. Events: the organiser's own Revolut/Twint/IBAN, a ticketing link (Safari) or on site; "J'ai payé" is only a note. QR tickets are for door entry; nothing digital is sold or unlocked. "Pot commun" only records who paid what: "Présent" at an event with a pot adds you; leave it in Settings; auto-added members' payment details stay hidden until they pick "Montrer mes moyens de paiement dans ce pot"; "Rembourser" shows them; "Signaler" on others' expenses and receipts.
DISCUSSIONS (1.2)
Event chats: "Présent"/"Peut-être" guests, organisers and our admins only. DMs only with a real link (e.g. shared group or private event); others send a message request: one text, no photo/link/number. "Demandes de message" in Settings. "Nouveau message": real links, search by name; 2+ people: private group, not read by admins. Terms first, word filter, "Signaler" on each message; "Bloquer": messages from a blocked person disappear at once, moderators alerted. Reports: within 24 h. Team accounts (not demo accounts) also see Settings > "Administration": reports queue (hide, warn, suspend, ban), approvals, members and roles, journal, announcement banner, AI usage. Demo "Apple-test 2" (+41 79 000 00 01, same code): sender side. Contact: support@vendrediparty.ch.
AI (5.1.2(i))
"Créer avec l'IA" and receipt reading send data to Anthropic (Claude) only after "J'accepte" (consent version 5, this app's own text); withdraw in Settings > "Confidentialité". The AI never chooses guests, visibility, tickets or payments.
DELETION
Settings > "Gérer mon compte" > type SUPPRIMER > "Supprimer définitivement mon compte".
```

---

## PART B — Guide for the App Review team

### B1. What Party is

Party ("Vendredi Party" on the App Store, "Party !" under the icon) is a free, non-commercial app published by
**Ludovic Trombert, an individual developer based in France**, for anyone who organises real-world events. Version 1.0
keeps only the events and what helps people get there:

- **Events** — create an event (form or AI assistant), invite people with a link or a group, answer
  (Présent / Peut-être / Absent), vote on dates, share rides, get a QR ticket in Apple Wallet, pay the organiser
  **outside** the app for a real-world event.
- **Discussions** — the chat of each event, group chats and direct messages between people who know each other, and
  message requests.
- **Settings** — profile, notifications (one switch per type), groups, shared expenses ("Pot commun"), privacy, terms,
  account deletion.

**This build has no games, no music and no party bar**: none is compiled into it, and our server offers none to
this app (B7, B9). The app is in **French only**, rated **18+**, distributed in French-speaking countries. **No ads, no tracking, no
third-party analytics SDK, no in-app purchase, nothing is sold.** The in-app terms and privacy policy describe this
app only (publisher based in France).

Button labels below are given in French exactly as on screen, with an English explanation.

### B2. Demo account and prepared data

Sign-in is by phone number + a 6-digit code received by SMS (no password). The demo number in "Sign-in information"
has a **fixed code** (also in "Sign-in information", Password field): no SMS is sent.

| Item | What it is |
|---|---|
| Demo account | Nickname "Apple-test" (Apple Review), complete profile with a photo. Ordinary member role: an event reserved to the group "Démo Apple" is published at once (**Publier**); a public event, or an invitation-only event with no group, is sent to our moderators first (**Envoyer pour validation**, see B4.3). The terms of use have not been accepted yet: their sheet appears before the first content. |
| Event **"Soirée démo Vendredi Party"** (upcoming, about four weeks after submission, see Événements › **À venir**) | Organised by us, invitation only; the demo account is invited AND co-organiser: answer (**Présent**), see who comes, event discussion (**💬 Discussion**, under the title, a few messages from the organiser); organiser side: guests and their answers, ZONE ORGANISATEUR (**Modifier** only appears on the events the demo account creates itself). QR tickets are on: answer **Présent**, then in the organiser card **Billets QR** of the event page tap **Remettre à tous les présents** (you are co-organiser) to get your own ticket (card **Ton billet**, Apple Wallet, B4.10). No price, no carpool, no "Pot commun" and no mini-poll on this event (options described below for completeness). The place has no address, so the page shows no **Itinéraire ›**. |
| Group **"Démo Apple"** | The demo account + one of our admins (2 members), with a few text messages. |
| Direct message | One message from our admin to the demo account. |
| Second demo account **"Apple-test 2"** | Number **+41 79 000 00 01**, same fixed code as the first demo account (no SMS). Shares no group or private event with "Apple-test" and has sent it a **message request** (Discussions › **Demandes**). Sign in with it to see the sender side ("Demande envoyée", input closed until accepted). |
| "Pot commun" | No pot is prepared: create one in Réglages › Pot commun › Nouveau pot commun; "Rembourser" appears on a transfer you owe: in the pot, ⋯ (top right) › **Membres** › "Ajouter quelqu'un" › type a first name › **Ajouter**, then **Ajouter une dépense** with "Payé par" that member, then tap the **Soldes** tab (the pot opens on Dépenses, where there is no "Rembourser") › **Rembourser**. A member added by hand has no payment details, so the "Rembourser" sheet says they have not filled in their payment profile yet; an IBAN or Revolut/Twint link only shows for a member who joined with their own account (link of the pot) and filled in "Mon profil de paiement". |
| Activity (bell) | A few notifications: co-organiser of the demo event, the direct message, the message request. |

If you test account deletion: please do it last. Signing in again with the same number then creates a new, empty account: it has no demo invitation, group or message.

### B3. Map of the app

When the app opens, it shows the **Événements** (Events) tab. The bottom bar is a native `UITabBar`:

| Tab (signed out) | Tab (signed in) | Built with |
|---|---|---|
| Événements (Events) | Événements | Web content (our site) |
| — | Discussions | Native SwiftUI |
| Se connecter (Sign in) | Réglages (Settings) | Native SwiftUI |

There is no other tab. Native screens opened from the Events tab: "Créer avec l'IA" (AI event assistant), the event
discussion, group pages, Apple's QR scanner (organisers checking tickets), the "Add to Apple Wallet" sheet, Calendar
(date polls only, B4.8) and the share sheet.

**Administration** (accounts of our team only; the demo accounts do not see it): one more section of Réglages, with
what each team account's rights allow: **Annonce et maintenance** (the announcement banner),
**Assistant IA** (who uses the AI and what it costs this month), **Connexions récentes** (recent sign-ins) and
**Administration du groupe**: **Propositions à valider** (event proposals), **Demandes d'adhésion** (membership
requests), **Membres**, **Rôles et droits**, **Journal des membres**, **Utilisateurs**, **Signalements** (the reports
queue: hide, warn, suspend, ban), **Annonces admin** and **Catégories et tags**.

### B4. Step-by-step tutorials

#### B4.1 Sign in

Why sign-in comes first: every feature is personal (invitations, answers, tickets, chats, groups, shared expenses). An
invitation link can be read without an account (who invites, the event, its date, the name of the place and who comes;
the exact address only after answering); answering it asks for the phone sign-in below.

1. Tap the last tab, **Se connecter**.
2. Tap the row **Se connecter** ("Avec ton numéro : tes événements et tes groupes sur tous tes appareils").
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
- Top right: **+ Proposer** (on a second line on very small screens; it moves to the bottom right once you scroll), magnifier and bell.
  **✨ Avec l'IA**: a button under the header (it floats at the bottom right once you scroll).
- Tap a card to open the event page. Top to bottom: the banner "Ne rate rien de cet événement" while this iPhone's
  notifications are off (B4.15); the event's picture (its cover, if it has one: B4.4); the title,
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
   **Pas maintenant** (then the form remains available). This is the app's own consent text (version 5): it covers
   "Créer avec l'IA" and the reading of "Pot commun" receipts, nothing else.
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
- Inviting by phone number (a group's "Inviter le numéro …"): for someone who has no account
  yet, Party keeps the number only to show the invitation if that person signs up with it. It is never sent (no SMS,
  no message from Party) and never shown to anyone else; it is deleted at sign-up, within the hour once the invitation
  is no longer pending, and at the latest 90 days after the invitation (privacy policy). The app never reads the phone's
  contacts.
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
**Valider mes dates**. The organiser later taps **Fixer cette date**, confirmed by "Fixer la soirée au … ?": "Oui" and
"Si besoin" become "Présent".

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
you, card **Ton billet** › **Afficher ›**: the QR code to show at the door and, on iPhone, Apple's badge **Ajouter à
l'app Cartes Apple** (native PassKit sheet). Organisers hand a ticket with **Remettre le billet** (one guest) or **Remettre à tous les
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

#### B4.12 Discussions (event chats, group chats, direct messages, message requests)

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
   last 60 days); search by first name, last name or nickname, never by phone number. Choosing 2 or more people creates a
   **private group** (name, emoji, colour, invitations to accept), which our administrators never read; it is moderated
   through reports, like direct messages.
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
the organisers, our admins and guests who answered **Présent** or **Peut-être** are in it; on a date poll, it opens once the date
is fixed (the page says so). **@toutlemonde** and announcements (📣, pinned) are for the organisers only.

**Ma note privée** (mini-profile or profile of a member): a private note of up to 500 characters, seen only by its
author, never by the person, never shown to our admins, never shared.

#### B4.13 Groups

Réglages › **Groupes**: your groups, **Nouveau groupe**, members, **Inviter** › **Le lien du groupe** (WhatsApp, Copier, Autre, QR code),
"Montrer mon numéro dans ce groupe" (hidden by default), leave a group. On a group's page, **Signaler le groupe**
reports its name (and **Signaler la photo du groupe** its photo) to our moderators. Group admins can set roles
(co-admin, organiser) and who may invite, create events, write or pin; optional approval of new members.
"Ajouter quelqu'un" finds a member by their exact Swiss phone number or 3 letters of a name (never a list of members);
if nobody is found it offers "Inviter le numéro …" (B4.5).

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

#### B4.14 Shared expenses ("Pot commun")

Réglages › **Pot commun**: shared expense lists for a group of people who spend together (who paid, who owes what);
names, titles and notes pass the app's word filter. A pot is joined with its link, or automatically through an event: when the organiser of
an event chose a pot for it, everyone who answers **Présent** is added to that pot, and so is anyone the organiser marks **Présent**; anyone can leave it at any time in
Réglages › Pot commun › (the pot) › ⋯ › **Quitter ce pot commun**. Members of a pot see each member's name. A member's payment details (IBAN, Revolut, PayPal,
Twint) are shown to the other members if they created the pot or joined it themselves with its link; someone added
automatically (by an event or by another member) keeps them hidden in that pot until choosing
**Montrer mes moyens de paiement dans ce pot**; either can switch it at any time. This is stated in the privacy policy. Adding an expense or a receipt photo
requires accepting the **Terms of use**, and each expense and receipt photo of another member has **Signaler** (report). Receipts can be scanned
(VisionKit; optional AI reading with consent, B4.4). It only records amounts; repayments happen outside the app: "Rembourser"
only shows that member's own payment details (IBAN or a payment link such as Revolut, PayPal, Twint or Lydia) (opens Safari or copies it). No money goes through Party and
nothing digital is unlocked.

#### B4.15 Notifications

Réglages › **Notifications**: one switch per type, grouped by subject (Événements, Discussions des groupes, Comptes et
modération, Quand j'organise…). The moon icon (top right of Réglages) pauses notifications for a while. Each event page
has **🔔 Sourdine** (mute). The app works without notifications. iOS permission is asked only when you turn them on
(e.g. the banner "Ne rate rien de cet événement" on an event page).

#### B4.16 Privacy, AI consent, blocked people, terms

Réglages › **Confidentialité**: **Personnes bloquées**, **Conditions d'utilisation** (terms, contact), "Demandes de
message" and "Confirmations de lecture", the **IA de Party** consent (**Retirer mon accord** / **Donner mon accord**),
then the full privacy policy of this app.

#### B4.17 Delete the account

Réglages › **Gérer mon compte** › type **SUPPRIMER** › **Supprimer définitivement mon compte**. It deletes the profile,
photos, answers, votes, messages, the events the person created, AI consents and AI usage log.
**Se déconnecter** (sign out) is just below.

### B5. Content that is loaded from our server

Honestly stated: the **Événements** tab is our own website, `https://party.bobycharbon.ch`, displayed in a `WKWebView`
and maintained by us. Our server recognises this app (its User-Agent) and always gives **every user of this app** the
same dedicated version: only events (no game, no music, no party bar). Our public website is separate.

- What comes from the server: the whole Events module (lists, event pages, invitations, date polls, tickets, payments,
  carpool, activity).
- What is native in the binary: tab bar, Settings and all its pages, Discussions (event chats included), Groups, the AI
  event assistant, "Pot commun", offline screen, announcement banner, QR scanner, Wallet, Calendar, push notifications.
- The page can only call a fixed set of native features exposed by the app (`window.PartyNative`: tabs, push, Wallet,
  calendar, QR scan, AI screen, event chat, announcement, haptics, and the group chat, direct message and "Nouveau
  message" screens). Server content never adds or changes native features, and no native code is downloaded: the
  pages' scripts run in WebKit only (2.5.2).
- 4.7: the pages and scripts served to the app and the native bridge `window.PartyNative` are written by the publisher.
  No third-party mini app or plug-in runs in the app, and the bridge is only injected into our own pages.
- Only our domain and our authentication provider open inside the app; **every other link opens in Safari** (no
  unrestricted web browsing).
- Because the Events tab is web content, it can be improved without a new binary; any **major new feature** delivered
  this way is described in these notes before it is turned on in production (2.3.1(a)). Pronos, Agenda (availability
  sharing, booking links), the companion (virtual pet), Souvenirs (event photos) and the event-cover editor are not available in this
  app; they would only come in a future app version submitted for review and approved.
- Event covers: an event page shows its cover when it has one. In this app, an event only gets one when the AI
  assistant drafts it from a link, a photo or a screenshot (B4.4); the picture is stored on our own server and the app
  loads it from there.

### B6. User-generated content and safety (1.2)

- **Who can post**: only signed-in people with a verified phone number (answers and votes also need a complete profile:
  first name, last name, nickname).
- **Terms of use** must be accepted before the first content (message, event, group, nickname…); they forbid harassment,
  hate, sexual or violent content, illegal content, spam; zero tolerance. Users must be **18 or older**.
- **Word filter** on messages, message requests, nicknames, names, group names, events, places and "Pot commun" texts
  (threats, incitement to suicide, sexual propositions and drug sales included).
- **Signaler** (report) on every message, profile, profile photo, event (its picture included) and poll, on group names
  and photos (**Signaler le groupe**), and on other members' "Pot commun" expenses and receipt photos.
- **Bloquer** (block) from a profile, a mini-profile, a direct chat or a message request; messages from a blocked
  person disappear at once and the block is reported to moderators.
- **Message requests**: people without a real link can only send one text message, which the recipient accepts or not;
  "Demandes de message: Personne" turns them off. Direct messages and private groups are never read by our admins;
  reported content (with its photo or voice message) is copied for moderators.
- **Moderation**: reports are read and handled by the publisher within 24 hours, with a copy of the content; the
  publisher hides content (the author is told why and how to appeal), warns, suspends or bans accounts, also in the
  app (Réglages › **Administration** › **Administration du groupe** › **Signalements**, team accounts only, B3).
- **Contact** published in the app (Settings › Confidentialité › Conditions d'utilisation) and on the support page:
  support@vendrediparty.ch.

### B7. Changes since the 1.4.3 rejection (24 November 2026)

- **Version 1.0 keeps only the events.** The games (every one of them, not only the former drinking games) and the
  music party are not in this build at all: their tabs, screens, codes and QR codes do not exist in the app, and our
  server refuses their pages and requests to this app. A link, a QR code or a notification that pointed to them opens
  the Events tab. The party bar is not in the app either.
- Also left out of version 1.0: the share extension (no extension is embedded), reading the phone's contacts ("Mes
  amis dans Party"), and in-app feedback ("Ton avis"). The app asks for no Contacts permission.
- The in-app terms and privacy policy describe this app only (no game, music, contacts, feedback or bar).
- The AI consent of the app is its own text (version 5): "Créer avec l'IA" and "Pot commun" receipts only.
- Earlier fixes kept: blocking hides messages at once and alerts moderators; reports handled within 24 hours, with our
  contact after each report; a common word filter (threats, incitement to suicide, sexual propositions, drug sales);
  "Pot commun" names, titles and notes filtered, payment details of auto-added members hidden until they choose; public
  events that mention drinks, a bar outing or tobacco are not listed in the app (only their guests and organisers see
  them); terms "18 ans et plus" shown above "J'accepte".
- Support URL: a dedicated support page (contact, publisher, FAQ); privacy URL: the app version of the policy. Wallet
  tickets show the issuer's contact on the back.
- Only the iOS app is submitted: no tvOS version is attached.

### B8. Permissions (asked only when needed)

| Permission | When it is asked |
|---|---|
| Notifications | When you turn notifications on (Settings or the event banner) |
| Camera | Scanning a ticket's QR code or a "Pot commun" receipt, or taking a profile, group or chat photo |
| Photos | Choosing a photo (profile, event, group, chat, receipt); saving an image you choose to keep |
| Microphone | Only while you dictate an event description to "Créer avec l'IA" or record a voice message |
| Speech recognition | Only while you dictate to "Créer avec l'IA" (transcription by Apple) |
| Calendars | Only in a date poll, if you choose **Juste cet événement** among the choices under **Ajouter à mon agenda**: the voted dates go into the iPhone calendar, and the unused ones are removed once the date is fixed. **Ajouter à mon agenda** itself asks for nothing: iOS offers to subscribe to the calendar "Vendredi Party" (B4.8) |

No Contacts permission, no location, no tracking, no App Tracking Transparency prompt (nothing to track).

App Privacy still lists "Contacts", only for the phone numbers typed to invite someone who has no account (kept 90 days
at most, B4.5) and for the social graph (groups, blocks): the app never reads the phone's address book.

### B9. What is not in this app

No game, no music party, no share extension, no reading of the phone's contacts, no in-app feedback, no party bar, no
Pronos, no Agenda (availability sharing, booking links; **Ajouter à mon agenda** only subscribes to the calendar
"Vendredi Party", B4.8), no companion (virtual pet), no Souvenirs, no event-cover editor (in this app, a cover only comes from the AI
assistant, B4.4). No in-app purchase, no subscription, no ads, no tracking or analytics SDK, no gambling or simulated
gambling, no loot box, no prize, sweepstake or lottery, no cryptocurrency, no virtual currency, no rewards for ratings
or reviews. Paying an organiser never unlocks anything in the app; the QR ticket is for door entry only. No third-party
sign-in (phone + SMS code only, so Sign in with Apple is not required by 4.8). The Apple TV app is not part of this
submission.

### B10. Contact

support@vendrediparty.ch — we answer during the review and can approve the demo account's proposals or prepare more
data on request.

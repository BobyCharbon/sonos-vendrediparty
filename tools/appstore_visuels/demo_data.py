"""Données de démonstration des captures App Store, sur la base de TEST seulement (jamais la production).

    .venv/bin/python tools/appstore_visuels/demo_data.py create <dossier des images de demo_assets.py>
    .venv/bin/python tools/appstore_visuels/demo_data.py clean

Personnes inventées (aucune vraie personne) : la spectatrice « Léa » se connecte avec le numéro de test 41790000210
(code fixe 123456) ; les autres sont des comptes sans téléphone, repérés par leur adresse visuels-…@demo.invalid.
Tout est écrit dans UNE transaction qui efface à la fin les notifications qu'elle a créées : aucun vrai membre de la
base de test n'est prévenu. `clean` retire tout (événements, groupes, discussions, photos, comptes).
"""
import datetime
import json
import os
import pathlib
import sys
import time
import urllib.request
import zoneinfo

import httpx

REF = "ewromqfsmcqsthftyhzm"  # base de TEST
URL = f"https://{REF}.supabase.co"
KEY = (pathlib.Path.home() / ".config/supabase-claude/test-publishable-key").read_text().strip()
TOKEN = (pathlib.Path.home() / ".config/supabase-claude/token").read_text().strip()
VIEWER_PHONE = "41790000210"
DOMAIN = "demo.invalid"

# clé → (prénom, nom, surnom)
PEOPLE = {
    "lea": ("Léa", "Martin", "Léa"), "hugo": ("Hugo", "Bernard", "Hugo"), "ines": ("Inès", "Moreau", "Inès"),
    "tom": ("Tom", "Girard", "Tom"), "zoe": ("Zoé", "Lambert", "Zoé"), "nathan": ("Nathan", "Roux", "Nathan"),
    "camille": ("Camille", "Fontaine", "Camille"), "yanis": ("Yanis", "Morel", "Yanis"),
    "chloe": ("Chloé", "Dubois", "Chloé"), "malik": ("Malik", "Fournier", "Malik"), "sarah": ("Sarah", "Leroy", "Sarah"),
    "jules": ("Jules", "Perrin", "Jules"),
}


def sql(query: str):
    req = urllib.request.Request(f"https://api.supabase.com/v1/projects/{REF}/database/query",
                                 data=json.dumps({"query": query}).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json",
                                          "User-Agent": "party-claude"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode() or "null")
    except urllib.error.HTTPError as e:
        raise SystemExit(f"SQL refusé : {e.read().decode()[:3000]}")


def q(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def login(phone: str) -> tuple[str, str]:
    base = {"apikey": KEY, "Content-Type": "application/json"}
    for _ in range(4):
        r = httpx.post(f"{URL}/auth/v1/otp", headers=base, json={"phone": phone}, timeout=30)
        if r.status_code != 429:
            break
        time.sleep(31)
    r.raise_for_status()
    r = httpx.post(f"{URL}/auth/v1/verify", headers=base, json={"type": "sms", "phone": phone, "token": "123456"}, timeout=30)
    r.raise_for_status()
    return r.json()["user"]["id"], r.json()["access_token"]


def upload(jwt: str, bucket: str, path: str, file: pathlib.Path, ctype: str):
    r = httpx.post(f"{URL}/storage/v1/object/{bucket}/{path}", content=file.read_bytes(), timeout=60,
                   headers={"apikey": KEY, "Authorization": f"Bearer {jwt}", "Content-Type": ctype})
    assert r.status_code in (200, 201) or "exists" in r.text, r.text  # déjà là : on le garde


DEMO_TITLES = ("Anniversaire de Zoé · soirée disco", "Raclette chez Inès", "Soirée jeux de société", "Karaoké de décembre",
               "Week-end au chalet")
COVER_NAMES = ("disco", "raclette", "karaoke", "chalet", "jeux")


def cover_url(jwt: str, lea: str, assets: pathlib.Path, name: str) -> str:
    path = f"{lea}/visuels-cover-{name}.jpg"
    upload(jwt, "profile-photos", path, assets / f"cover-{name}.jpg", "image/jpeg")
    r = httpx.post(f"{URL}/storage/v1/object/sign/profile-photos/{path}", json={"expiresIn": 7 * 24 * 3600}, timeout=30,
                   headers={"apikey": KEY, "Authorization": f"Bearer {jwt}"})
    r.raise_for_status()
    return f"{URL}/storage/v1{r.json()['signedURL']}"


# Jour de la passe (heure de Suisse ; VISUELS_DAY=AAAA-MM-JJ pour le fixer) : messages d'« aujourd'hui », série de
# Méninges jusqu'à hier. Toutes les captures d'une passe se font le même jour que `create`.
TODAY = datetime.date.fromisoformat(os.environ.get("VISUELS_DAY") or
                                    datetime.datetime.now(zoneinfo.ZoneInfo("Europe/Zurich")).date().isoformat())


def jour(offset: int = 0) -> str:
    """Jour de la passe + `offset` jours (AAAA-MM-JJ)."""
    return (TODAY + datetime.timedelta(days=offset)).isoformat()


def local(day: str, hm: str) -> str:
    """Heure de Suisse (novembre à mars : UTC+1) → horodatage SQL."""
    return f"timestamptz '{day} {hm}:00+01'"


def create(assets: pathlib.Path):
    lea, jwt = login(VIEWER_PHONE)
    ids = {"lea": lea}
    for k in PEOPLE:
        if k != "lea":
            ids[k] = sql(f"select gen_random_uuid() id")[0]["id"]
    # Photo de profil de Léa seulement : la base n'accepte qu'un fichier du dossier de la personne (guard_profile), et les
    # comptes inventés ne se connectent pas ; ils gardent leurs initiales.
    upload(jwt, "profile-photos", f"{lea}/visuels-lea.png", assets / "avatar-lea.png", "image/png")
    # Couvertures : la fiche n'affiche qu'une adresse https ; elles sont donc rangées dans le dossier de Léa et servies par un
    # lien signé de la base de TEST (7 jours), le temps des captures. `clean` les efface.
    covers = {name: cover_url(jwt, lea, assets, name) for name in COVER_NAMES}
    u = ids
    P = lambda k: q(u[k])  # noqa: E731
    out = ["begin;"]
    for k, (first, last, nick) in PEOPLE.items():
        if k != "lea":
            out.append(f"""insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_app_meta_data,
              raw_user_meta_data, created_at, updated_at) values ({P(k)}, '00000000-0000-0000-0000-000000000000',
              'authenticated', 'authenticated', 'visuels-{k}@{DOMAIN}', now(), '{{"provider":"email","providers":["email"]}}',
              '{{"visuels_appstore":true}}', now(), now());""")
        out.append(f"""insert into terms_acceptances (user_id, version) select {P(k)}, terms_version
              from private.moderation_settings where id = 1 on conflict do nothing;""")
        out.append(f"""update profiles set first_name={q(first)}, last_name={q(last)}, display_name={q(nick)},
              avatar_url={q(f'{lea}/visuels-lea.png') if k == 'lea' else 'null'}, role={q('member' if k == 'lea' else 'basic')} where id={P(k)};""")

    def event(key, title, desc, start, end, place, addr, cover, by, cat, mode="fixed", deadline="null"):
        out.append(f"""insert into events (id, title, description, cover_url, category_id, created_by, status, date_mode,
              starts_at, ends_at, location_name, location_address, visibility, notify_on_publish, reminders, allow_maybe,
              poll_deadline) values ({q(ids[key])}, {q(title)}, {q(desc)}, {q(covers[cover])},
              (select id from categories where name={q(cat)} limit 1), {P(by)}, 'published', '{mode}', {start or 'null'},
              {end or 'null'}, {q(place)}, {q(addr)}, 'invited', false, '{{}}', true, {deadline});""")

    for k in ("e_disco", "e_raclette", "e_jeux", "e_karaoke", "e_chalet", "g_lucioles", "g_coloc", "g_foot", "g_chorale",
              "d_hugo", "d_ines"):
        ids[k] = sql("select gen_random_uuid() id")[0]["id"]
    event("e_disco", "Anniversaire de Zoé · soirée disco",
          "Ressors tes paillettes : Zoé fête ses 30 ans ! Piste de danse, gâteau à minuit et photomaton. Dress code : disco 🪩",
          local("2026-12-12", "20:00"), local("2026-12-13", "02:00"), "La Fabrique", "Rue de la Fabrique 8, 1003 Lausanne",
          "disco", "zoe", "Soirée")
    event("e_raclette", "Raclette chez Inès", "On sort le four à raclette ! Chacun amène un petit quelque chose 🧀",
          local("2026-12-04", "19:30"), local("2026-12-04", "23:30"), "Chez Inès", "Chemin des Lilas 3, 1205 Genève",
          "raclette", "ines", "Resto")
    event("e_jeux", "Soirée jeux de société", "Jeux de plateau, jeux d'ambiance et tournoi de cartes. Débutants bienvenus 🎲",
          local("2026-12-09", "19:00"), local("2026-12-09", "23:00"), "Le Comptoir à jeux", "Rue du Marché 14, 2000 Neuchâtel",
          "jeux", "hugo", "Activité")
    event("e_karaoke", "Karaoké de décembre", "Échauffe ta voix : salle privée réservée pour toute la bande 🎤",
          local("2026-12-18", "20:30"), local("2026-12-18", "23:59"), "Studio Mélodie", "Rue du Rhône 12, 1950 Sion",
          "karaoke", "nathan", "Soirée")
    event("e_chalet", "Week-end au chalet", "Deux jours à la montagne : luge, fondue et soirées au coin du feu. Vote pour tes dates !",
          None, None, "Chalet des Mélèzes", "Route des Mayens 5, 1936 Verbier", "chalet", "tom", "Voyage", mode="poll",
          deadline=local("2026-12-14", "20:00"))
    rsvps = {"e_disco": ({"zoe", "lea", "hugo", "ines", "tom", "nathan", "camille", "yanis", "chloe", "malik"}, {"sarah", "jules"}),
             "e_raclette": ({"ines", "lea", "sarah", "hugo", "chloe", "tom"}, {"camille"}),
             "e_jeux": ({"hugo", "tom", "yanis", "camille"}, {"malik"}),
             "e_karaoke": ({"nathan", "zoe", "chloe", "malik"}, {"lea", "jules"}),
             "e_chalet": (set(), set())}
    for e, (yes, maybe) in rsvps.items():
        for k in PEOPLE:
            out.append(f"insert into event_invites (event_id, user_id, invited_by) values ({P(e)}, {P(k)}, {P(k)}) on conflict do nothing;")
        for k in yes | maybe:
            out.append(f"insert into rsvps (event_id, user_id, status) values ({P(e)}, {P(k)}, '{'yes' if k in yes else 'maybe'}') on conflict do nothing;")
    for i, (label, who) in enumerate([("Gâteau d'anniversaire", "lea"), ("Ballons et guirlandes", "ines"), ("Playlist", "hugo"),
                                       ("Jus et softs", "camille"), ("Photomaton", None), ("Chips et biscuits salés", None)]):
        out.append(f"insert into bring_items (event_id, label, claimed_by, sort, added_by, quantity) values ({P('e_disco')}, "
                   f"{q(label)}, {P(who) if who else 'null'}, {i}, {P('zoe')}, null);")
    # Les 5 mêmes votants à chaque date (jamais Léa : sa pastille), le 23 nettement devant.
    for day, votes in (("2027-01-16", {"tom": "yes", "hugo": "no", "ines": "if_needed", "zoe": "yes", "nathan": "no"}),
                       ("2027-01-23", {"tom": "yes", "hugo": "yes", "ines": "yes", "zoe": "yes", "nathan": "if_needed"}),
                       ("2027-01-30", {"tom": "if_needed", "hugo": "no", "ines": "yes", "zoe": "no", "nathan": "no"})):
        out.append(f"""with o as (insert into date_options (event_id, starts_at, ends_at, proposed_by) values ({P('e_chalet')},
              {local(day, '10:00')}, {local(day, '10:00')} + interval '2 days', {P('tom')}) returning id)
              insert into date_votes (option_id, user_id, vote) select o.id, v.u::uuid, v.vote::date_vote from o,
              (values {', '.join(f'({P(k)}, {q(v)})' for k, v in votes.items())}) v(u, vote);""")
    # Groupes (emoji et couleur de la liste fermée) et leurs messages.
    groups = {"g_lucioles": ("Les Lucioles", "🪩", "pink", "zoe", ["lea", "hugo", "ines", "tom", "nathan", "camille", "chloe"]),
              "g_coloc": ("Coloc du 12", "🏡", "mint", "sarah", ["ines"]),
              "g_foot": ("Foot du jeudi", "⚽", "sky", "malik", ["yanis", "jules", "tom", "nathan"]),
              "g_chorale": ("Chorale du lundi", "🎤", "lavender", "chloe", ["camille", "sarah"])}
    # Léa n'est que dans un groupe à elle (Les Lucioles) en plus de Membres Vendredi Party : 4 bulles entières en haut
    # d'Événements, même sur l'écran extérieur du Duo (« Tout voir » compris), et 5 conversations seulement dans Discussions
    # (aucune sous « Nouveau message » en 6,9").
    for g, (name, emoji, color, by, members) in groups.items():
        out.append(f"insert into member_groups (id, name, created_by, emoji, color) values ({P(g)}, {q(name)}, {P(by)}, {q(emoji)}, {q(color)});")
        for m in [by] + members:
            out.append(f"insert into member_group_members (group_id, user_id) values ({P(g)}, {P(m)}) on conflict do nothing;")
    msgs = [("g_lucioles", "zoe", jour(), "08:02", "Coucou la bande ! 🎉 Samedi 12, c'est ma soirée disco : vous venez ?"),
            ("g_lucioles", "hugo", jour(), "08:05", "Évidemment ! Je m'occupe de la playlist 🎶"),
            ("g_lucioles", "ines", jour(), "08:07", "Je ramène des ballons et des guirlandes ✨"),
            ("g_lucioles", "tom", jour(), "08:15", "Quelqu'un passe par Renens ? Il me reste 2 places dans la voiture 🚗"),
            ("g_lucioles", "lea", jour(), "08:21", "Moi ! Et je fais le gâteau 🎂"),
            ("g_lucioles", "zoe", jour(), "08:24", "Vous êtes les meilleurs 🥹"),
            ("g_lucioles", "nathan", jour(), "08:30", "Dress code paillettes obligatoire 😎"),
            ("g_lucioles", "chloe", jour(), "09:12", "J'ai déjà trouvé ma tenue 🪩"),
            ("g_lucioles", "camille", jour(), "09:31", "Trop hâte ! On répète la choré vendredi ? 💃"),
            ("g_coloc", "sarah", jour(), "09:05", "Qui a pris la dernière part de tarte ? 😇"),
            ("g_foot", "malik", jour(), "08:48", "Ce soir 19 h au terrain du parc, on est 9 ⚽"),
            ("g_chorale", "chloe", jour(-1), "19:40", "Répétition lundi : on attaque le nouveau morceau 🎶")]
    for g, who, day, hm, body in msgs:
        out.append(f"insert into group_messages (group_id, user_id, body) values ({P(g)}, {P(who)}, {q(body)});")
        # La base date le message à l'envoi : on lui redonne son heure (après l'insertion, comme une conversation passée).
        out.append(f"update group_messages set created_at = {local(day, hm)} where group_id = {P(g)} and body = {q(body)};")
    for d, k in (("d_hugo", "hugo"), ("d_ines", "ines")):
        a, b = sorted([u["lea"], u[k]])
        out.append(f"insert into direct_chats (id, user_a, user_b, created_by, status) values ({P(d)}, {q(a)}, {q(b)}, {P(k)}, 'active');")
    for d, who, day, hm, body in (("d_hugo", "hugo", jour(), "09:25", "Tu passes me prendre samedi ? 🚗"),
                                  ("d_ines", "lea", jour(-1), "21:14", "Je ramène le fromage pour vendredi 🧀"),
                                  ("d_ines", "ines", jour(-1), "21:16", "Parfait, merci ! 🙌")):
        out.append(f"insert into direct_messages (chat_id, user_id, body) values ({P(d)}, {P(who)}, {q(body)});")
        out.append(f"update direct_messages set created_at = {local(day, hm)} where chat_id = {P(d)} and body = {q(body)};")
    # Fil court : toute la discussion tient sous le bandeau de l'annonce épinglée (aucune bulle coupée, même sur le Duo).
    for who, hm, body, ann in (("zoe", "07:40", "Rendez-vous à 20 h, entrée par la cour 🪩", True),):
        out.append(f"insert into messages (event_id, user_id, body, created_at, announcement, pinned) values ({P('e_disco')}, "
                   f"{P(who)}, {q(body)}, {local(jour(), hm)}, {str(ann).lower()}, {str(ann).lower()});")
    # La soirée disco et le karaoké sont des événements des Lucioles (page du groupe : « Prochains événements »).
    for e in ("e_disco", "e_karaoke"):
        out.append(f"insert into event_groups (event_id, group_id, status, announce) values ({P(e)}, {P('g_lucioles')}, 'approved', false);")
    # Réponses données ces derniers jours (pas toutes à l'instant de la création).
    out.append("update rsvps r set updated_at = timestamptz '2026-11-21 18:00+01' + (abs(hashtext(r.user_id::text)) % 140) "
               f"* interval '1 hour' where r.event_id in ({', '.join(P(e) for e in rsvps)});")
    out.append(read_state(ids))
    out.append("delete from notifications where created_at = now();")  # personne n'est prévenu
    out.append("commit;")
    sql("\n".join(out))
    extras(ids, jwt, assets)
    brain(jwt, ids)
    agenda_read(jwt, ids)
    quiet(jwt, ids)
    state = pathlib.Path(__file__).with_name(".demo-state.json")
    state.write_text(json.dumps({"ids": ids, "covers": covers}, indent=1))
    print(json.dumps({"ids": ids, "covers": covers}))


# Pot commun d'un week-end PASSÉ (« Week-end à Zinal », 21-22.11 ; jamais le week-end au chalet dont la date se vote
# encore) : (titre, catégorie, montant en centimes, payé par, jour).
# Trois dépenses aux titres courts, le même jour (un seul intertitre) : sur l'écran extérieur de l'iPhone Duo, tout tient
# au-dessus de « Ajouter une dépense » (sur deux jours, « Courses » passait sous le bouton).
POT_NAME = "Week-end à Zinal"
POT = [("Chalet", "lodging", 64000, "tom", "2026-11-21"), ("Courses", "food", 18640, "lea", "2026-11-21"),
       ("Luges", "leisure", 9600, "lea", "2026-11-21")]


def extras(ids: dict, jwt: str, assets: pathlib.Path):
    """Billet QR (raclette), photo du groupe « Les Lucioles » (Léa l'a créé), discussion de la soirée disco, pot commun."""
    P = lambda k: q(ids[k])  # noqa: E731
    lea = ids["lea"]
    sql(f"update member_groups set created_by = {P('lea')} where id = {P('g_lucioles')};"
        f"insert into member_group_members (group_id, user_id) values ({P('g_lucioles')}, {P('zoe')}) on conflict do nothing;")
    photo = f"{ids['g_lucioles']}/visuels-lucioles.jpg"
    upload(jwt, "group-photos", photo, assets / "cover-disco.jpg", "image/jpeg")
    out = ["begin;", f"update member_groups set photo_path = {q(photo)} where id = {P('g_lucioles')};",
           f"update events set tickets_enabled = true where id = {P('e_raclette')};",
           f"select private.ensure_ticket({P('e_raclette')}, {P('lea')});",
           f"update event_tickets set issued_at = {local(jour(-1), '20:15')}, issued_by = {P('ines')} "
           f"where event_id = {P('e_raclette')} and user_id = {P('lea')};"]
    chat = [("hugo", "08:20", "Playlist prête 🕺"), ("lea", "08:26", "Le gâteau sera au chocolat 🎂"),
            ("chloe", "08:33", "Paillettes pour tous ✨"), ("zoe", "08:41", "Trop forts, j'ai hâte 🥹")]
    # Discussion de la raclette (Léa y a répondu Présent) : la liste des Discussions ne montre que des conversations de démo.
    for who, hm, body in (("ines", "19:58", "Le four est prêt, il ne manque plus que vous 🧀"),
                          ("sarah", "20:05", "J'apporte les cornichons et les oignons !")):
        out.append(f"insert into messages (event_id, user_id, body) values ({P('e_raclette')}, {P(who)}, {q(body)});")
        out.append(f"update messages set created_at = {local(jour(-1), hm)} where event_id = {P('e_raclette')} and body = {q(body)};")
    for who, hm, body in chat:
        out.append(f"insert into messages (event_id, user_id, body) values ({P('e_disco')}, {P(who)}, {q(body)});")
        out.append(f"update messages set created_at = {local(jour(), hm)} where event_id = {P('e_disco')} and body = {q(body)};")
    out.append(f"""with g as (insert into tc_groups (name, emoji, currency, created_by) values ({q(POT_NAME)}, '🏔️', 'CHF',
                 {P('tom')}) returning id)
               insert into tc_members (group_id, user_id, name) select g.id, m.u::uuid, m.n from g,
               (values {', '.join(f'({P(k)}, {q(PEOPLE[k][2])})' for k in ('lea', 'tom', 'hugo', 'ines', 'zoe'))}) m(u, n);""")
    for title, cat, cents, by, spent in POT:
        out.append(f"""with g as (select id from tc_groups where created_by = {P('tom')} and name = {q(POT_NAME)}),
               e as (insert into tc_expenses (group_id, title, amount_cents, paid_by, category, created_by, spent_on)
                 select g.id, {q(title)}, {cents}, (select id from tc_members where group_id = g.id and user_id = {P(by)}), {q(cat)},
                 {P(by)}, date {q(spent)} from g returning id, group_id)
               insert into tc_shares (expense_id, member_id, weight, amount_cents)
               select e.id, m.id, 1, {cents} / 5 from e join tc_members m on m.group_id = e.group_id;""")
    out += ["delete from notifications where created_at = now();", "commit;"]
    sql("\n".join(out))


SERVER = os.environ.get("VISUELS_SERVER", "http://127.0.0.1:8851")  # serveur Party local (base de TEST)

# Parties de Méninges de Léa : (jeu, score, précision, temps de réaction moyen en ms, niveau, durée en s), une semaine
# de jeu (7 jours d'affilée jusqu'à hier : série 🔥 7, Échauffement du jour encore à faire). Scores proches des médianes du
# catalogue (app/brain.py), les six domaines joués ; Vitesse en force, Flexibilité à travailler : le conseil de Méninges tient
# sur 3 lignes en 6,9" (sur 2, « Tous les jeux » tombait sous l'indicateur d'accueil).
BRAIN = [
    [("pareil", 31300, .92, 640, 3, 75), ("grille", 15800, .88, 0, 3, 80), ("encre", 16400, .9, 720, 2, 70)],
    [("autoroute", 23400, .9, 610, 3, 80), ("syllabes", 20800, .86, 0, 2, 85), ("balance", 22600, .93, 830, 3, 70)],
    [("motif", 29000, .91, 590, 3, 75), ("deux_avant", 19200, .84, 0, 3, 90), ("bascule", 16000, .89, 760, 3, 70)],
    [("nuee", 21800, .88, 650, 2, 75), ("tresor", 13400, .9, 0, 3, 80), ("gouttes", 16100, .87, 0, 3, 75)],
    [("aiguillage", 24800, .93, 600, 4, 80), ("intrus", 21300, .9, 680, 3, 70), ("courant", 15700, .86, 740, 2, 75)],
    [("pareil", 34100, .94, 590, 4, 75), ("grille", 17300, .9, 0, 4, 85), ("syllabes", 23100, .9, 0, 3, 85)],
    [("encre", 17800, .93, 690, 3, 70), ("autoroute", 25300, .92, 580, 4, 80), ("balance", 23900, .94, 790, 4, 70)],
]


def brain(jwt: str, ids: dict):
    """Une semaine de Méninges : chaque partie passe par le serveur local (/api/brain/result, mêmes bornes que l'app),
    puis la base la redate au jour joué (le serveur date à l'envoi, comme les messages plus haut)."""
    for day, plays in enumerate(BRAIN):
        for game, score, acc, rt, level, secs in plays:
            r = httpx.post(f"{SERVER}/api/brain/result", timeout=30, json={
                "token": jwt, "game": game, "score": score, "accuracy": acc, "avg_rt_ms": rt, "level": level,
                "duration_ms": secs * 1000})
            assert r.status_code == 200, r.text
    lea = ids["lea"]
    rows = sql(f"select id from brain_sessions where user_id = {q(lea)} order by played_at, id")
    assert len(rows) == sum(len(p) for p in BRAIN), rows
    i, out = 0, ["begin;"]
    for day, plays in enumerate(BRAIN):  # les 7 jours avant la passe, en soirée (heure de Suisse)
        for k in range(len(plays)):
            at = local(jour(day - 7), f"{19 + k}:{(7 * day + 11 * k) % 60:02d}")
            out.append(f"update brain_sessions set played_at = {at} where id = {q(str(rows[i]['id']))};")
            i += 1
    sql("\n".join(out + ["commit;"]))
    others(ids)


# Les autres joueurs de démonstration (comptes sans téléphone) : leurs parties passent par la même fonction de la base que
# l'app (brain_record, à leur nom), pour que « Plus chaud que … % des joueurs Party » de Léa soit réaliste (jamais 100 %).
OTHERS = {"hugo": .8, "ines": 1.08, "tom": .7, "zoe": .97, "nathan": .62, "camille": .86, "yanis": 1.18, "chloe": .76,
          "malik": .9}


def others(ids: dict):
    out = ["begin;"]
    for n, (k, f) in enumerate(OTHERS.items()):
        for game, score, acc, rt, level, secs in BRAIN[n % 7] + BRAIN[(n + 3) % 7]:
            out.append(f"select set_config('request.jwt.claims', json_build_object('sub', {q(ids[k])}, 'role', 'authenticated')::text, true);")
            out.append(f"select public.brain_record({q(game)}, {round(score * f)}, {acc}, {rt}, {level}, {secs * 1000});")
        out.append(f"update brain_sessions set played_at = {local(jour(n % 5 - 6), '18:30')} + (random() * interval '3 hours') "
                   f"where user_id = {q(ids[k])};")
    sql("\n".join(out + ["commit;"]))


def agenda_read(jwt: str, ids: dict):
    """Léa a déjà abonné son Calendrier au calendrier « Vendredi Party » : son lien est lu une fois (comme le ferait
    Calendrier), la fiche ne propose donc plus « Autre agenda… »."""
    r = httpx.post(f"{URL}/rest/v1/rpc/calendar_feed_token", json={"e": ids["e_disco"], "add": False}, timeout=30,
                   headers={"apikey": KEY, "Authorization": f"Bearer {jwt}"})
    r.raise_for_status()
    token = r.json()["token"]
    r = httpx.get(f"{SERVER}/api/calendar-feed/{token}.ics", timeout=30)
    assert r.status_code == 200 and "BEGIN:VCALENDAR" in r.text, r.text[:300]
    r = httpx.post(f"{URL}/rest/v1/rpc/calendar_feed_token", json={"e": ids["e_disco"], "add": False}, timeout=30,
                   headers={"apikey": KEY, "Authorization": f"Bearer {jwt}"})
    assert r.json().get("subscribed") is True, r.text


# Pastille de l'onglet Événements (web/events/src/lib/pending.ts, tabBadgeCount) : événements visibles sans réponse de Léa
# + notifications importantes non lues. Sur la base de TEST (partagée), les événements des autres recettes la gonflaient.
# Léa y répond donc « Pas présent » (sondages : « Non » à chaque date) : « ne vient pas » ne prévient jamais l'organisateur
# (flush_rsvp_digests ne garde que yes / maybe ; écrit par l'API SQL, auth.uid() est nul et notify_rsvp n'écrit même rien) ;
# ses notifications hors démo sont marquées lues. Tout part avec son compte au nettoyage (cascade, vérifié par `clean`).
# Reste attendu : la soirée jeux (pas encore répondu) et le sondage du chalet (pas encore voté).
EXPECTED_PENDING = ("e_jeux", "e_chalet")
LIST_SELECT = ("id,title,status,date_mode,starts_at,rsvp_deadline,poll_deadline,visibility,description,location_name,"
               "location_address,event_groups(group_id),polls(question,poll_options(label)),bring_items(label),rsvps(user_id),"
               "date_options(id,date_votes(user_id))")


def store_hidden(e: dict, vip: str | None) -> bool:
    """storeVisible (web/events/src/lib/storeEvents.ts) : l'app App Store cache un événement public « à boisson » où Léa
    n'est pour rien. Il ne compte donc pas dans la pastille, et Léa n'y répond jamais (sa réponse le ferait apparaître)."""
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
    from app.store_app import DRINK_RE
    public = e["visibility"] == "all" or any(g["group_id"] == vip for g in e.get("event_groups") or [])
    texts = [e.get("title"), e.get("description"), e.get("location_name"), e.get("location_address")]
    texts += [t for p in e.get("polls") or [] for t in [p["question"], *[o["label"] for o in p.get("poll_options") or []]]]
    texts += [b["label"] for b in e.get("bring_items") or []]
    return public and any(t and DRINK_RE.search(__import__("unicodedata").normalize("NFC", t)) for t in texts)


def pending_ids(jwt: str, lea: str) -> dict:
    """Même lecture que fetchEventList (RLS de Léa) et même règle que needsAnswer (data.ts)."""
    r = httpx.get(f"{URL}/rest/v1/events", params={"select": LIST_SELECT}, timeout=60,
                  headers={"apikey": KEY, "Authorization": f"Bearer {jwt}"})
    r.raise_for_status()
    vip = (sql("select id from member_groups where system_key = 'vip' limit 1") or [{"id": None}])[0]["id"]
    now = time.time()
    ts = lambda v: __import__("datetime").datetime.fromisoformat(v).timestamp() if v else None  # noqa: E731
    out = {}
    for e in r.json():
        mine = any(x["user_id"] == lea for x in e["rsvps"])
        if e["status"] != "published" or (e["rsvp_deadline"] and ts(e["rsvp_deadline"]) < now) or (not mine and store_hidden(e, vip)):
            continue
        if e["date_mode"] == "poll":
            if e["poll_deadline"] and ts(e["poll_deadline"]) < now:
                continue
            opts = e["date_options"] or []
            if opts and not any(v["user_id"] == lea for o in opts for v in o["date_votes"]):
                out[e["id"]] = ("poll", e["title"], [o["id"] for o in opts])
        elif e["starts_at"] and ts(e["starts_at"]) >= now - 6 * 3600 and not any(x["user_id"] == lea for x in e["rsvps"]):
            out[e["id"]] = ("fixed", e["title"], [])
    return out


def quiet(jwt: str | None = None, ids: dict | None = None):
    """Pastilles justes : état « lu » de Léa rejoué, « Pas présent » à ce qui n'est pas de la démo, notifications hors démo lues."""
    if ids is None:
        ids = json.loads(pathlib.Path(__file__).with_name(".demo-state.json").read_text())["ids"]
    if jwt is None:
        _, jwt = login(VIEWER_PHONE)
    lea, demo = ids["lea"], {ids[k] for k in ("e_disco", "e_raclette", "e_jeux", "e_karaoke", "e_chalet")}
    # État « lu » rejoué : ouvrir une discussion (passe précédente) la marque lue à l'heure réelle, avant ses messages de
    # démonstration si la passe se fait la nuit ; sans cela, les pastilles des Discussions la comptaient non lue.
    sql("begin;" + read_state(ids) + "\ndelete from notifications where created_at = now(); commit;")
    for _ in range(3):
        others = {k: v for k, v in pending_ids(jwt, lea).items() if k not in demo}
        out = ["begin;"]
        for eid, (mode, _title, opts) in others.items():
            # Une réponse refusée (complet, date limite…) ne bloque pas les autres.
            stmt = (f"insert into date_votes (option_id, user_id, vote) select o::uuid, {q(lea)}, 'no' from "
                    f"unnest(array[{', '.join(q(o) for o in opts)}]) o on conflict do nothing;" if mode == "poll" else
                    f"insert into rsvps (event_id, user_id, status) values ({q(eid)}, {q(lea)}, 'no') on conflict do nothing;")
            out.append(f"do $$ begin {stmt} exception when others then raise notice 'refus %', sqlerrm; end $$;")
        out.append(f"update notifications set read_at = now() where user_id = {q(lea)} and read_at is null "
                   f"and (event_id is null or event_id not in ({', '.join(q(e) for e in demo)}));")
        out += ["delete from notifications where created_at = now() and read_at is null;", "commit;"]
        sql("\n".join(out))
        left = pending_ids(jwt, lea)
        unread = sql(f"select count(*) n from notifications where user_id = {q(lea)} and read_at is null")[0]["n"]
        if set(left) == {ids[k] for k in EXPECTED_PENDING} and not unread:
            print("pastille", len(left), "(" + ", ".join(v[1] for v in left.values()) + ") ; réponses hors démo :", len(others))
            return
    raise SystemExit(f"pastille fausse : {[v[1] for v in left.values()]}, {unread} non lues")


def read_state(ids: dict) -> str:
    """Léa a tout lu, sauf le dernier message des Lucioles et celui de Hugo (pastilles « non lu » modestes) ;
    la discussion de Membres Vendredi Party (messages des recettes de la base de TEST) est lue aussi."""
    lea, read = q(ids["lea"]), local(jour(), "09:40")
    lucioles = local(jour(), "09:20")
    groups = [(q(ids["g_lucioles"]), lucioles)]
    rows = ", ".join(f"({g}, {lea}, {t})" for g, t in groups)
    return f"""
      insert into group_chat_settings (group_id, user_id, read_at) values {rows}
        on conflict (group_id, user_id) do update set read_at = excluded.read_at;
      insert into group_chat_settings (group_id, user_id, read_at) select id, {lea}, {read} from member_groups
        where system_key is not null on conflict (group_id, user_id) do update set read_at = excluded.read_at;
      -- Et archivée (geste de Léa) : ses messages viennent des recettes de la base de TEST ; la liste garde ses 6
      -- conversations de démonstration (« Archivées 1 » au-dessus).
      insert into chat_list_state (user_id, kind, chat_id, archived_at) select {lea}, 'group', id, {read} from member_groups
        where system_key is not null on conflict (user_id, kind, chat_id) do update set archived_at = excluded.archived_at;
      insert into direct_chat_settings (chat_id, user_id, read_at) values ({q(ids['d_ines'])}, {lea}, {read}),
        ({q(ids['d_hugo'])}, {lea}, {local(jour(), '09:00')})
        on conflict (chat_id, user_id) do update set read_at = excluded.read_at;
      insert into chat_list_state (user_id, kind, chat_id, read_at) values ({lea}, 'direct', {q(ids['d_ines'])}, {read}),
        ({lea}, 'event', {q(ids['e_raclette'])}, {read}),
        ({lea}, 'direct', {q(ids['d_hugo'])}, {local(jour(), '09:00')}), ({lea}, 'event', {q(ids['e_disco'])}, {read})
        on conflict (user_id, kind, chat_id) do update set read_at = excluded.read_at;
      insert into event_chat_prefs (event_id, user_id, last_read_at) values ({q(ids['e_disco'])}, {lea}, {read}),
        ({q(ids['e_raclette'])}, {lea}, {read})
        on conflict (event_id, user_id) do update set last_read_at = excluded.last_read_at;"""


# Fil de la soirée disco plus long pour l'écran 6,9" (le Duo, plus court, est plein sans eux) : `chat-plus` les ajoute
# après la passe du Duo, `chat-moins` les retire. Avant 08:20 (premier message du fil) et lus par Léa (09:40) : la liste des
# Discussions (dernier message, non lus) ne change pas.
CHAT_PLUS = [("camille", "08:06", "Qui a un costume disco à prêter ? 🕺"), ("nathan", "08:11", "Moi, j'en ai deux ! 😎")]
CHAT_GONE = ["Je passe prendre Hugo et Chloé à 19 h 30 🚗"]  # essai du 29.11 (fil trop long) : retiré par chat-moins


def chat_plus(add: bool):
    ids = json.loads(pathlib.Path(__file__).with_name(".demo-state.json").read_text())["ids"]
    P = lambda k: q(ids[k])  # noqa: E731
    out = ["begin;"]
    for body in CHAT_GONE + [b for _, _, b in CHAT_PLUS]:
        out.append(f"delete from messages where event_id = {P('e_disco')} and body = {q(body)};")
    for who, hm, body in CHAT_PLUS:
        if not add:
            continue
        if add:
            out.append(f"insert into messages (event_id, user_id, body, created_at) values ({P('e_disco')}, {P(who)}, {q(body)}, "
                       f"{local(jour(), hm)});")
            out.append(f"update messages set created_at = {local(jour(), hm)} where event_id = {P('e_disco')} and body = {q(body)};")
    sql("\n".join(out + ["delete from notifications where created_at = now();", "commit;"]))
    n = sql(f"select count(*) n from messages where event_id = {P('e_disco')}")[0]["n"]
    print("messages de la soirée disco :", n)


def fix():
    """Rejoue l'heure des messages et l'état « lu » sur des données déjà créées."""
    ids = json.loads(pathlib.Path(__file__).with_name(".demo-state.json").read_text())["ids"]
    sql("begin;" + read_state(ids) + "\ndelete from notifications where created_at = now(); commit;")


def clean():
    demo = "(select id from auth.users where email like '%@" + DOMAIN + "' or phone = '" + VIEWER_PHONE + "')"
    lea = sql(f"select id from auth.users where phone = '{VIEWER_PHONE}'")
    if lea:
        _, jwt = login(VIEWER_PHONE)
        # Toutes les images de démonstration du dossier de Léa (y compris d'anciennes versions : une par personne).
        names = [f"{lea[0]['id']}/visuels-{k}.png" for k in PEOPLE] + [f"{lea[0]['id']}/visuels-cover-{n}.jpg" for n in COVER_NAMES]
        httpx.request("DELETE", f"{URL}/storage/v1/object/profile-photos", json={"prefixes": names}, timeout=60,
                      headers={"apikey": KEY, "Authorization": f"Bearer {jwt}"})
        state = pathlib.Path(__file__).with_name(".demo-state.json")
        if state.exists():  # photo du groupe « Les Lucioles » (Léa l'a créé)
            gids = json.loads(state.read_text())["ids"]
            httpx.request("DELETE", f"{URL}/storage/v1/object/group-photos", json={"prefixes": [
                              f"{gids['g_lucioles']}/visuels-lucioles.jpg", f"{gids['g_coloc']}/visuels-coloc.jpg"]},
                          timeout=60, headers={"apikey": KEY, "Authorization": f"Bearer {jwt}"})
    sql(f"""begin;
      delete from events where created_by in {demo};
      delete from member_groups where created_by in {demo};
      delete from direct_chats where user_a in {demo} or user_b in {demo};
      delete from tc_expenses where group_id in (select id from tc_groups where created_by in {demo});
      delete from tc_groups where created_by in {demo};
      delete from auth.users where id in {demo};
      delete from notifications where created_at = now();
      commit;""")
    titles = ", ".join(q(t) for t in DEMO_TITLES)
    # Réponses « Pas présent » et votes « Non » de Léa aux événements des autres recettes (quiet) : partis avec son compte.
    lea_left = (f""",
      (select count(*) from rsvps where user_id = {q(lea[0]['id'])}) reponses_lea,
      (select count(*) from date_votes where user_id = {q(lea[0]['id'])}) votes_lea,
      (select count(*) from notifications where user_id = {q(lea[0]['id'])}) notifications_lea""" if lea else "")
    left = sql(f"""select
      (select count(*) from auth.users where email like '%@{DOMAIN}' or phone = '{VIEWER_PHONE}') comptes,
      (select count(*) from events where title in ({titles})) evenements,
      (select count(*) from member_groups where name in ('Les Lucioles', 'Coloc du 12', 'Foot du jeudi', 'Chorale du lundi')) groupes,
      (select count(*) from tc_groups where name in ({q(POT_NAME)}, 'Week-end au chalet')) pots,
      (select count(*) from storage.objects where name like '%/visuels-%') fichiers{lea_left}""")
    print("reste", left)
    assert all(v == 0 for v in left[0].values()), left


if __name__ == "__main__":
    if sys.argv[1] == "create":
        create(pathlib.Path(sys.argv[2]))
    elif sys.argv[1] == "quiet":
        quiet()
    elif sys.argv[1] in ("chat-plus", "chat-moins"):
        chat_plus(sys.argv[1] == "chat-plus")
    elif sys.argv[1] == "fix":
        fix()
    elif sys.argv[1] == "clean":
        clean()

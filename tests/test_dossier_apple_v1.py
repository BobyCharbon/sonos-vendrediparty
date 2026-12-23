"""Dossier de revue Apple de la version 1.0 (lot E, 23.12.2026 ; manifeste docs/app-store/manifeste-v1.md) : les notes, le
guide, le tutoriel, la fiche App Store et App Privacy ne disent que ce qui est DANS l'app. Une fonction DEHORS (jeux,
musique, extension Partager, contacts, « Ton avis », Apple TV, Zicou, Pronos, Agenda, Souvenirs, éditeur de couverture,
bar) n'y est citée que pour dire qu'elle n'y est pas ; chaque libellé cité existe dans le code compilé de l'app."""
import json
import plistlib
import re
from pathlib import Path

from app import store_app
from tests.test_compliance_1411 import swift_compiled, web_store_paragraphs
from tests.test_compliance_pronos import terms_sections
from tests.test_ios_v1_minimale import code

ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


NOTES = read("ios/appstore/review-notes.txt").strip()
GUIDE = read("docs/app-store/notes-for-review.md")
PART_B = GUIDE.split("## PART B", 1)[1]
TUTO = read("docs/app-store/tutoriel-reviewer-fr.md")
META = json.loads(read("ios/appstore/metadata-fr.json"))
LISTING = " ".join(META[k] for k in ("name", "subtitle", "keywords", "description", "promotionalText"))

# Fonctions DEHORS (anglais : notes et guide ; français : tutoriel, fiche, textes légaux de l'app).
OUT_EN = re.compile(r"\bgames?\b|\bgaming\b|\bquiz\b|Méninges|\bmusic\b|Spotify|Sonos|share extension|Partager ›|"
                    r"\bcontacts\b|Mes amis|Ton avis|\bfeedback\b|Apple TV|tvOS|Zicou|\bcompanion\b|Pronos|confetti|"
                    r"Souvenirs|cover editor|party bar|Live Activit|Activité en direct", re.I)
NOT_EN = re.compile(r"\bno\b|\bnot\b|\bnever\b|\bnor\b|\bwithout\b|left out|removed|refuses?\b|\bout of\b|absent", re.I)
OUT_FR = re.compile(r"\bjeux?\b|\bjouer\b|Méninges|\bQuiz\b|musique|Spotify|Sonos|Partager ›|extension|contacts du "
                    r"téléphone|Mes amis|Ton avis|Apple TV|tvOS|Zicou|Pronos|confettis|Souvenirs|éditeur de couverture|"
                    r"\bbar\b|Activité en direct", re.I)
NOT_FR = re.compile(r"\bni\b|\bpas\b|\baucun|\bjamais\b|\bplus\b|\bsans\b|\bhors\b|retir|absent|DEHORS|supprim", re.I)


def sentences(text: str) -> list[str]:
    flat = " ".join(text.split())
    return [s for s in re.split(r"(?<=[.;!?])\s+|\s+-\s+|\s+•\s+|\s+\|\s+", flat) if s]


def test_part_a_is_the_sent_file_and_fits_the_4000_bytes_of_app_store_connect():
    part_a = GUIDE.split("## PART A", 1)[1].split("```text\n", 1)[1].split("\n```", 1)[0].strip()
    assert part_a == NOTES
    size, breaks = len(NOTES.encode("utf-8")), NOTES.count("\n")
    assert size + breaks <= 3950, (size, breaks)  # App Store Connect compte 4 000 OCTETS (marge pour un champ qui double les \n)
    head = re.search(r"## PART A — Text for the \"Notes\" field \(([\d,]+) bytes \+ (\d+) line breaks = ([\d,]*\d)", GUIDE)
    assert head and head.groups() == (f"{size:,}", str(breaks), f"{size + breaks:,}")
    assert not re.search(r"\b\d{6}\b", NOTES)  # jamais un code de compte de démo
    for section in ("CHANGES SINCE THE 1.4.3 REJECTION", "SIGN-IN", "TRY IT", "NATIVE (4.2)", "WEB CONTENT (2.5.2)",
                    "PAYMENTS (3.1.3(e))", "DISCUSSIONS (1.2)", "AI (5.1.2(i))", "DELETION"):
        assert f"\n{section}\n" in f"\n{NOTES}\n", section
    assert "no games, no music and no party bar" in NOTES and "consent version 5" in NOTES


def test_nothing_that_is_out_of_the_app_is_described_as_in_it():
    for name, text, out, neg in (("partie A", NOTES, OUT_EN, NOT_EN), ("partie B", PART_B, OUT_EN, NOT_EN),
                                 ("tutoriel", TUTO, OUT_FR, NOT_FR)):
        for s in sentences(text):
            if out.search(s.replace("tab bar", "").replace("UITabBar", "")):
                assert neg.search(s), (name, s)
    for gone in ("compiled code is never opened", "Other compiled code", "Documented here, not hidden", "TRY IT 4",
                 "Créer une salle", "6-digit party code", "4 digits = a game", "Nouveau compte", "maintenance"):
        assert gone not in NOTES, gone
    assert "Signing in again with the same number then creates a new, empty account: it has no demo invitation, group " \
           "or message." in PART_B


def test_the_store_listing_names_only_what_the_app_does():
    assert not OUT_FR.search(LISTING.replace("ton agenda", "")), OUT_FR.search(LISTING)
    for word in ("jeu", "salle", "musique", "Partager", "contacts", "avis", "Zicou", "Pronos", "bar ", "Apple TV"):
        assert word.lower() not in LISTING.lower(), word
    assert not store_app.drinky(LISTING) and not store_app.OTHER_PLATFORM_RE.search(LISTING)
    # Barre d'onglets, pas un bar ; « no party bar » : le bar n'est cité que pour dire qu'il n'y est plus (refus du 24.11).
    bars = lambda t: t.replace("Tab bar", "").replace("tab bar", "").replace("UITabBar", "").replace("no party bar", "")
    assert not store_app.drinky(bars(NOTES)) and not store_app.OTHER_PLATFORM_RE.search(NOTES + PART_B)
    # Mots-clés : 100 OCTETS (contrôle du tour 1 : 104 octets pour 99 caractères, « é » = 2).
    assert len(META["subtitle"]) <= 30 and len(META["keywords"].encode("utf-8")) <= 100 and len(META["promotionalText"]) <= 170
    assert META["description"] in read("docs/app-store/fiche-app-store.md")
    assert META["marketingUrl"] == "" and META["privacyPolicyUrl"].endswith("/events/privacy?app=ios")


def test_age_rating_is_recomputed_for_an_app_without_games():
    rating = META["ageRating"]
    assert rating["contests"] == "NONE" and rating["violenceCartoonOrFantasy"] == "NONE"  # plus de Quiz ni de jeux 3D
    assert rating["gamblingSimulated"] == "NONE" and not rating["gambling"] and not rating["lootBox"]
    assert rating["userGeneratedContent"] and rating["messagingAndChat"] and rating["socialMedia"]
    assert rating["ageRatingOverrideV2"] == "EIGHTEEN_PLUS" and not rating["unrestrictedWebAccess"]
    table = read("ios/appstore/app-store-connect.md").split("## 4. ", 1)[1].split("## 5. ", 1)[0]
    for key in rating:
        if key != "ageRatingOverrideV2":
            assert f"(`{key}`)" in table, key  # chaque réponse envoyée a sa ligne et sa raison


def test_app_privacy_declares_exactly_the_fourteen_types_of_the_manifest():
    """Contrôle de la 1.0, tour 2 (23.12) : 14 types, Contacts compris (numéros tapés pour inviter une personne sans compte,
    graphe social ; jamais le carnet d'adresses) ; App Functionality partout, Analytics en plus pour Product Interaction
    seulement (origine d'une inscription par un lien d'invitation, lue par les statistiques de l'admin)."""
    with open(ROOT / "ios/Party/PrivacyInfo.xcprivacy", "rb") as f:
        manifest = plistlib.load(f)["NSPrivacyCollectedDataTypes"]
    types = {t["NSPrivacyCollectedDataType"] for t in manifest}
    assert len(types) == 14 and all(t["NSPrivacyCollectedDataTypeLinked"] and not t["NSPrivacyCollectedDataTypeTracking"]
                                    for t in manifest)
    app, analytics = "NSPrivacyCollectedDataTypePurposeAppFunctionality", "NSPrivacyCollectedDataTypePurposeAnalytics"
    for t in manifest:
        both = t["NSPrivacyCollectedDataType"] == "NSPrivacyCollectedDataTypeProductInteraction"
        assert t["NSPrivacyCollectedDataTypePurposes"] == ([app, analytics] if both else [app]), t["NSPrivacyCollectedDataType"]
    section = read("ios/appstore/app-store-connect.md").split("## 5. ", 1)[1].split("## 6. ", 1)[0]
    rows = re.findall(r"^\|[^|]+\|[^|]+\|[^|]+\| `(NSPrivacyCollectedDataType\w+)` \|$", section, re.M)
    assert set(rows) == types and len(rows) == 14
    assert "exactement **14 types**" in section and "finalité Analytics EN PLUS" in section
    unticked = section.split("**À DÉCOCHER", 1)[1].split("\n\n", 1)[0]
    for gone in ("Other Diagnostic Data", "Customer Support", "Gameplay Content"):
        assert gone in unticked, gone
    assert "Contacts" not in unticked and "NSPrivacyCollectedDataTypeContacts" in types
    for gone in ("OtherDiagnosticData", "CustomerSupport", "GameplayContent"):
        assert f"NSPrivacyCollectedDataType{gone}" not in types, gone
    # La checklist dit la même chose partout (§ 0, point 11, et § 6 se contredisaient avant le tour 2).
    checklist = read("docs/app-store/checklist-envoi.md")
    assert "**13 types**" not in checklist and "App Functionality seulement**" not in checklist
    for unticked in " ".join(checklist.split()).split("DÉCOCHER")[1:]:  # chaque liste « à décocher », jusqu'à sa fin
        assert "Contacts" not in re.split(r" ; |\. |\(", unticked, maxsplit=1)[0], unticked[:120]


LABELS = {  # libellé cité par la partie A → fichier qui l'affiche dans l'app (Swift compilé sans BETA, ou module web)
    "Se connecter": "ios/Party/Settings/SettingsView.swift",
    "Remettre à tous les présents": "web/events/src/components/TicketsManager.tsx",
    "Billets QR": "web/events/src/components/TicketsManager.tsx",
    "Ton billet": "web/events/src/components/TicketCard.tsx",
    "💬 Discussion": "web/events/src/components/EventChatEntry.tsx",
    "+ Proposer": "web/events/src/components/HomeHeader.tsx",
    "Sur invitation": "web/events/src/components/VisibilityChoice.tsx",
    "'Publier'": "web/events/src/components/EventForm.tsx",
    '"Demandes"': "ios/Party/Chats/ChatsView.swift",
    '"Accepter"': "ios/Party/Chats/Conversation/ConversationNeon.swift",
    '"Supprimer"': "ios/Party/Chats/Conversation/ConversationNeon.swift",
    '"Bloquer"': "ios/Party/Chats/Conversation/ConversationNeon.swift",
    '"Signaler"': "ios/Party/Chats/Conversation/ConversationNeon.swift",
    "Créer avec l'IA": "ios/Party/Assistant/AIEventView.swift",
    "Plusieurs": "web/events/src/components/InviteSheet.tsx",
    "attend ton accord": "web/events/src/components/GuestListCard.tsx",
    "J'ai payé": "web/events/src/components/PayOrganizer.tsx",
    "Montrer mes moyens de paiement dans ce pot": "ios/Party/Tricount/TricountGroupView.swift",
    '"Rembourser"': "ios/Party/Tricount/TricountGroupView.swift",
    "Demandes de message": "ios/Party/Settings/ChatPrefsSettings.swift",
    "Nouveau message": "ios/Party/Chats/ChatsView.swift",
    "J'accepte": "ios/Party/Assistant/AIConsentSheet.swift",
    '"Confidentialité"': "ios/Party/Settings/SettingsView.swift",
    "Gérer mon compte": "ios/Party/Settings/SettingsView.swift",
    "Supprimer définitivement mon compte": "ios/Party/Settings/Account/SignInView.swift",
    '"Pot commun"': "ios/Party/Settings/SettingsView.swift",
    '"Administration"': "ios/Party/Settings/SettingsView.swift",
}


def test_every_label_of_part_a_exists_in_the_app_store_build():
    for label, path in LABELS.items():
        text = read(path).replace("’", "'")
        if path.endswith(".swift"):
            text = code(swift_compiled(text, set()))  # binaire de l'App Store : sans BETA ni commentaires
        assert label in text, (label, path)
        assert label.strip("'\"").replace("💬 ", "") in NOTES, label
    redate = read("supabase/prod/2026-12-15-demo-redate-apply.sql")
    for name in ("Soirée démo Vendredi Party", "Démo Apple", "Apple-test 2"):  # données de la démo (prod après demo-redate)
        assert name in redate and name in NOTES, name


def test_round_one_admin_section_sign_in_reason_and_web_code_are_true_for_the_app_store_build():
    """Contrôle du tour 1 de la 1.0 (23.12) : les notes nomment la section Administration des comptes de l'équipe (2.3.1),
    disent pourquoi la connexion vient d'abord et qu'une invitation se lit sans compte, et ne disent plus « no code is
    downloaded » (le JavaScript des pages l'est) ; chaque libellé cité est dans le binaire de l'App Store (sans BETA)."""
    built = lambda path: code(swift_compiled(read(path), set()))
    settings = built("ios/Party/Settings/SettingsView.swift")
    admin = built("ios/Party/Settings/GroupAdmin/GroupAdminView.swift")
    reports = built("ios/Party/Settings/Moderation/ReportsAdminView.swift")
    labels = {"Annonce et maintenance": settings, "Assistant IA": settings, "Connexions récentes": settings,
              "Administration du groupe": settings, "Propositions à valider": admin, "Demandes d'adhésion": admin,
              "Membres": admin, "Rôles et droits": admin, "Journal des membres": admin, "Utilisateurs": admin,
              "Signalements": admin, "Annonces admin": admin, "Catégories et tags": admin}
    flat_b, flat_tuto = " ".join(PART_B.split()), " ".join(TUTO.split())
    for label, text in labels.items():
        assert f'"{label}"' in text and f"**{label}**" in flat_b and f"**{label}**" in flat_tuto, label
    assert 'Section("Administration")' in settings and "masquer, avertir, suspendre, bannir" in admin
    assert all(f'"{b}"' in reports for b in ("Masquer le contenu", "Avertir", "Bannir le compte")) and 'Button("Suspendre' in reports
    assert ('Accounts of our team (not the demo accounts) also see Settings > "Administration": reports queue (hide, warn, '
            'suspend, ban), approvals, members and roles, journal, announcement banner, AI usage.') in NOTES
    # Lien d'invitation lisible sans compte : route hors de la garde de session, page gardée seule, aperçu permis à anon.
    assert "Sign-in first: every feature is personal" in NOTES and "an invitation link can be read without an account" in NOTES
    layout = read("web/events/src/app/_layout.tsx")
    before = layout[: layout.index('name="invite/[token]"')]
    assert before.count("<Stack.Protected") == before.count("</Stack.Protected>")
    assert "const ALONE = /^\\/(invite|" in read("web/events/src/lib/partyShell.ts")
    assert "grant execute on function public.invite_preview(uuid, boolean) to anon, authenticated;" in read(
        "supabase/migrations/20261105200000_invitations_v2.sql")
    assert "no native code is downloaded" in NOTES and "no code is downloaded" not in NOTES
    assert "no native code is downloaded" in flat_b and "executable code" not in flat_b


def test_round_two_bar_wallet_pot_exit_and_legal_dates_are_true_for_the_app_store_build():
    """Contrôle de la 1.0, tour 2 (23.12) : le refus du 24.11 visait les jeux à boire ET le bar, la partie A dit que le bar
    n'y est plus (éteint pour l'app : tests/test_store_app.py) ; Apple Wallet seulement sur iPhone (canAddPasses) ; on
    quitte un Pot commun par le menu ⋯ du pot ; App Privacy « Contacts » sans le carnet ; dates des textes de l'app."""
    built = lambda path: code(swift_compiled(read(path), set()))
    flat_b, flat_tuto = " ".join(PART_B.split()), " ".join(TUTO.split())
    checklist = " ".join(re.sub(r"\n\s*> ", "\n", read("docs/app-store/checklist-envoi.md")).split())  # citations à plat
    assert "no games, no music and no party bar" in NOTES and "our server turns all three off for this app" in NOTES
    assert "no longer contains any game, music party or party bar" in checklist  # réponse du Resolution Center
    assert '("Ton billet", Apple Wallet on iPhone)' in NOTES and "on iPhone, Apple's badge" in flat_b
    assert "PKAddPassesViewController.canAddPasses()" in built("ios/Party/NativeWallet.swift")
    pot = built("ios/Party/Tricount/TricountGroupView.swift")
    assert 'Label("Quitter ce pot commun"' in pot and 'Image(systemName: "ellipsis.circle")' in pot
    assert "Réglages › Pot commun › (the pot) › ⋯ › **Quitter ce pot commun**" in flat_b
    assert "Réglages › Pot commun › (le pot) › ⋯ › **Quitter ce pot commun**" in flat_tuto
    assert 'App Privacy still lists "Contacts"' in flat_b and "the app never reads the phone's address book" in flat_b
    terms_date = re.search(r"TERMS_UPDATED = '([^']+)'", read("web/events/src/lib/terms.ts"))[1]
    privacy_date = re.search(r"const UPDATED = '([^']+)'", read("web/events/src/app/privacy.tsx"))[1]
    terms_ios, privacy_ios = built("ios/Party/Settings/Moderation/TermsView.swift"), built("ios/Party/Settings/Account/SignInView.swift")
    assert f'static let updated = "{terms_date}"' in terms_ios and "Version du \\(Self.updated)" in terms_ios
    assert f'static let updated = "{privacy_date}"' in privacy_ios and "Mise à jour du \\(Self.updated)" in privacy_ios
    assert f"politique « Mise à jour du {privacy_date} », CGU « Version du {terms_date} »" in checklist


def test_the_legal_texts_of_the_app_say_nothing_of_what_is_out_and_tell_the_invited_numbers():
    privacy = " ".join(web_store_paragraphs())
    terms = " ".join(t + " " + " ".join(ps) for t, ps in terms_sections(False, ()))
    for text in (privacy, terms):
        found = OUT_FR.search(text.replace("Partager » d'un événement", ""))
        assert not found, found
        for word in ("GitHub", "Spotify", "Le Masque", "Tu me connais", "réponse de jeu", "Apple TV"):
            assert word not in text, word
    assert "Inviter par numéro (groupe ou événement) : si tu invites par son numéro quelqu'un qui n'a pas encore de " \
           "compte, Party garde ce numéro seulement pour lui montrer ton invitation s'il s'inscrit avec ce numéro." in privacy
    assert "Numéros invités d'une personne sans compte (groupe ou événement) : jusqu'à son inscription" in privacy
    assert "dans l'app, cet accord, version 5, ne vaut que pour « Créer avec l'IA » et les tickets du Pot commun" in privacy
    assert "publié sur GitHub" in read("web/events/src/app/privacy.tsx")  # le site garde son texte complet

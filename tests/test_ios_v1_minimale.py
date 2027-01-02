"""Version 1.0 « strict minimum » de l'app App Store et de sa BETA TestFlight (décision de l'admin du 16.12.2026) : les Jeux,
la Musique (écran natif, « Gérer la soirée », Activité en direct, action rapide, ajout d'un titre par Partager) et la boîte
« Retours » native de l'hôte ne sont plus DANS le binaire distribué (Apple 2.5.19 : rien de caché ni de dormant). Ils ne
sont compilés qu'avec PARTY_SWIFT_CONDITIONS=BETA (BETA locale) ; le binaire App Store et la BETA TestFlight se compilent
sans. Double verrou : même décrits par la page, Jeux, Musique et Zicou n'ont ni onglet ni écran, et tout lien vers eux ouvre
Événements. Lu dans le code iOS, sans compiler (la compilation et le binaire sont vérifiés à part, voir le rapport du lot)."""
import re
from pathlib import Path

from tests.test_compliance_1411 import swift_compiled, targets, usage_texts

ROOT = Path(__file__).resolve().parents[1]
IOS = ROOT / "ios"


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def code(text: str) -> str:
    """Le code sans ses commentaires (`//` hors d'une chaîne) : ce que le binaire peut contenir."""
    out = []
    for line in text.splitlines():
        cut = next((i for i in range(len(line) - 1) if line[i:i + 2] == "//" and line[:i].count('"') % 2 == 0), None)
        out.append(line if cut is None else line[:cut])
    return "\n".join(out)


def compiled_files(flags: set[str]) -> dict[Path, str]:
    """Sources de la cible distribuée (l'app : plus aucune extension embarquée depuis le 16.12) telles que le
    compilateur les voit."""
    files = {f for name in ("Party",) for src in targets()[name]["sources"]
             for f in ([IOS / src] if src.endswith(".swift") else (IOS / src).rglob("*.swift"))}
    return {f: code(swift_compiled(f.read_text(encoding="utf-8"), flags)) for f in files}


# Types, routes et textes des fonctions sorties de l'app : jamais dans le binaire sans BETA (App Store, BETA TestFlight,
# recettes E2E_HOOKS).
GONE = ("MusicStore", "MusicView", "HostMusic", "HostPeopleView", "PartyAdminView", "TrackActivit", "LiveActivitySetting",
        "ActivityKit", "QuickAction", "PartyLink", "FeedbackAdmin", "FeedbackEditor", "FeedbackClassifyFields",
        "AdminNoticeHost", "FeedbackMeta", "GameStatsView", "BrainStats", "BrainCompare", "PurityStats", "AdminNotifyState",
        "ZicouReaction", "PartyState", "SpotifyTrack", "hostManagedScreens", "hostNativeMusic", "musicChanged",
        "Ton titre arrive", "Quitter la soirée", "Gérer la soirée", "Ajouter un titre", "Ce titre est déjà dans la file",
        "Code de la soirée requis", "code de la soirée", "accounts.spotify.com", "\"/api/state\"", "\"/api/search\"",
        "\"/api/join\"", "\"/api/queue\"", "\"/api/message\"", "\"/api/activity\"", "\"/api/admin/notify\"",
        "/api/brain", "/api/purity", "\"/api/events\"", "\"/admin\"", "Bientôt", "🤖 Android",
        "gamecontroller", "music.note", "circle.hexagongrid", "Dynamic Island", "Ta partie est gardée",
        # Lot D (16.12) : extension « Partager », « Mes amis dans Party » (contacts) et « Ton avis » hors de l'app.
        "SharedSession", "SharedKeychain", "SharedLink", "SnapshotCookieJar", "CookieWatcher", "takePendingEvent",
        "PartyKeychainGroup", "shareSession", "FeedbackView", "FeedbackStore", "FeedbackAI", "FeedbackItem",
        "/api/feedback", "Réponse à mes avis", "Nouvel avis reçu", "refreshFeedbackBadge",
        "FriendsView", "Mes amis dans Party", "ContactJoin", "DeviceContacts", "DeviceDirectory", "CNContact",
        "import Contacts", "ContactsUI", "MessageUI", "/api/account/contacts", "/api/account/invite\"", "Tes contacts sur Party",
        "Dans tes contacts", "Ajouter aux contacts", "Voir le contact", "member_mini_contact",
        "ContactNames.shared.contactHash", "ContactCardSheet", "ContactNamesBridge", "partyContacts",
        "ContactNamesSettingsView", "PhoneNumbers", "InviteList", "contactPeople", "Noms de mes contacts",
        "/api/feedback/ai",
        # Lot G (23.12) : « Modifier avec l'IA », clés et interrupteurs des fonctions absentes (Zicou, contacts).
        "Modifier avec l'IA", "AIEditTips", "AIChangesCard", "editEvent", "\"edit:\"", "/api/account/ai/event/edit",
        "aiEventEdit", "aiEditEventId", "startEditing", "editingId", "editingNotice", "Enregistrer les changements",
        "contactJoins", "contact_joins", "petDaily", "pet_daily", "petBar", "contactsScript", "zicouScript",
        # Tour 2 (23.12) : interrupteur du lien d'invitation personnel, absent de l'app comme le lien.
        "referralJoins", "referral_joins")
# Agenda, Pronos, Souvenirs, bar : compilés aussi dans les recettes E2E_HOOKS (BETA || E2E_HOOKS), jamais dans le binaire
# distribué (lot G : chemin natif de l'Agenda, route Pronos des groupes, clés du pont, interrupteurs).
TRIAL = ("souvenirs=native", "openAgenda", "agendaPath", "bookingRequested", "booking", "/events/agenda", "agendaOn",
         "pronosOn", "groupPronos", "showsPronos", "GroupPronosView", "pronosHandler", "pronosScript", "agendaScript",
         "souvenirsScript", "secretScript", "barServed", "bar_served")
# Mots des trois fonctions du lot D : jamais dans le binaire distribué (textes légaux compris, lot E du 23.12).
GONE_TEXTS = ("Ton avis", "dans tes contacts", "publié sur GitHub", "pour modifier un événement avec")
# Mots des Jeux et de la Musique : jamais dans le binaire distribué, textes légaux compris depuis le lot E (23.12 : CGU et
# politique de l'app = variante storeApp du site, le texte complet n'est compilé que dans la BETA locale).
# Lot G (23.12) : ni mot d'alcool (refus 1.4.3 : devinette de catégorie du Pot commun) ni « Soirée jeux » (exemple de l'IA).
# Contrôle de la 1.0, tour 2 (23.12) : ni émoji de boisson (🍻 🍷 des groupes : BETA seulement), ni « bêta » affichable
# (Apple 2.2 ; la case bêta-testeur ne commande plus rien depuis le 04.11) : seule la forme accentuée est cherchée, `beta`
# des identifiants et des clés JSON reste permis.
WORDS = re.compile(r"Méninges|\bQuiz\b|L'Intrus|Sonos|Spotify|Créer une salle|\bjeux\b|\bMusique\b|bière|apéro|alcool|cocktail"
                   r"|🍻|🍷|🍺|🥃|🍸|🍹|🥂|🍾|[Bb]êta|BÊTA")


def test_the_distributed_binary_compiles_no_games_no_music_and_no_native_host_inbox():
    for flags in (set(), {"E2E_HOOKS"}):
        files = compiled_files(flags)
        for f, text in files.items():
            for word in GONE + (() if flags else TRIAL):
                assert word not in text, (str(f.relative_to(ROOT)), word, sorted(flags))
            for word in GONE_TEXTS:
                assert word not in text, (str(f.relative_to(ROOT)), word, sorted(flags))
            if not flags:  # textes : le binaire distribué (les recettes ont leurs données de démo)
                found = WORDS.findall(text)
                assert not found, (str(f.relative_to(ROOT)), found, sorted(flags))
    beta = "\n".join(compiled_files({"BETA"}).values())
    for word in ("MusicStore", "HostMusic", "TrackActivit", "QuickAction", "FeedbackAdmin", "GameStatsView", "PartyLink",
                 "AIEditTips", "editEvent", "openAgenda", "bookingRequested", "petDaily", "showsPronos", "Bêta-testeur",
                 "🍻"):
        assert word in beta, word  # la BETA locale garde tout (sinon ce test ne vérifierait rien)


def test_whole_music_games_and_host_inbox_files_are_closed_behind_beta():
    whole = [*(IOS / "Party/HostMusic").glob("*.swift"), *(IOS / "Party/LiveActivity").glob("*.swift")]
    whole += [IOS / p for p in ("Party/Music/PartyLink.swift", "Party/QuickActions.swift", "Party/BrainCompare.swift",
                                "Party/Settings/Account/BrainStatsView.swift", "Party/Settings/Account/BrainModels.swift",
                                "Party/Feedback/FeedbackAdminView.swift", "Party/Feedback/FeedbackAdminModels.swift",
                                "Party/Feedback/FeedbackEditorView.swift", "Party/Feedback/FeedbackMeta.swift")]
    partial = {"Party/HostMusic/HostComponents.swift"}  # QRCodeView sert aussi au QR des groupes
    for f in whole:
        if str(f.relative_to(IOS)) in partial:
            assert "struct QRCodeView" in code(swift_compiled(f.read_text(encoding="utf-8"), set())), f
            continue
        text = f.read_text(encoding="utf-8")
        head = re.match(r"(?:\s*//[^\n]*\n)*\s*#if ([^\n]+)\n", text)
        assert head and head.group(1) == "BETA" and text.rstrip().endswith("#endif"), f
        assert code(swift_compiled(text, {"E2E_HOOKS"})).strip() == "", f


def test_no_extension_is_embedded_and_no_live_activity_is_promised():
    party = targets()["Party"]["text"]
    # Ni PartyWidgets (16.12) ni PartyShare (lot D) : aucune dépendance de la cible Party, rien dans PlugIns/.
    assert "    dependencies:\n" not in party and "- target:" not in party
    assert "NSSupportsLiveActivities:" not in party and "NSSupportsLiveActivitiesFrequentUpdates:" not in party
    assert "PartyWidgets" in targets() and "PartyShare" in targets()  # gardées pour plus tard, embarquées par aucune app
    assert "ActivityKit" not in "\n".join(compiled_files(set()).values())


def test_permission_texts_follow_what_stays_in_the_binary():
    party = targets()["Party"]
    for variant in ("STORE", "STORE_beta"):
        texts = usage_texts(party, variant)
        camera = texts["NSCameraUsageDescription"]
        assert "billet" in camera and "jeu" not in camera and "soirée" not in camera, variant
        # Micro et dictée : vocaux des discussions et « Créer avec l'IA » ; plus « Ton avis » (sorti de l'app, 16.12).
        assert "message vocal" in texts["NSMicrophoneUsageDescription"]
        assert "NSSpeechRecognitionUsageDescription" in texts and "NSCalendarsUsageDescription" in texts
        for key in ("NSMicrophoneUsageDescription", "NSSpeechRecognitionUsageDescription"):
            assert "avis" not in texts[key] and "Créer avec l'IA" in texts[key], (variant, key)
        # « Mes amis dans Party » sorti de l'app : plus de phrase Contacts (ni dans l'app App Store ni dans la BETA).
        assert "NSContactsUsageDescription" not in texts, variant
    # Manifeste : plus de « Gameplay Content » (stats de jeu sorties de l'app) ; l'audio des vocaux reste déclaré.
    import plistlib
    with open(IOS / "Party/PrivacyInfo.xcprivacy", "rb") as f:
        types = {e["NSPrivacyCollectedDataType"] for e in plistlib.load(f)["NSPrivacyCollectedDataTypes"]}
    assert "NSPrivacyCollectedDataTypeGameplayContent" not in types and "NSPrivacyCollectedDataTypeAudioData" in types
    # Lot D : ni diagnostic ni support (joints aux seuls avis). Contacts déclaré depuis le 23.12 (contrôle de la 1.0,
    # tour 2) : numéros tapés pour inviter et graphe social ; le carnet d'adresses n'est jamais lu (aucune phrase plus haut).
    for gone in ("OtherDiagnosticData", "CustomerSupport"):
        assert "NSPrivacyCollectedDataType" + gone not in types, gone
    assert "NSPrivacyCollectedDataTypeContacts" in types


def test_native_lock_keeps_games_music_and_zicou_out_whatever_the_page_describes():
    web = read("ios/Party/WebModel.swift")
    open_ = web.split("    func open(_ requested: URL) {", 1)[1].split("\n    }\n", 1)[0]
    assert open_.lstrip().startswith("// Jeux, Musique, Zicou") and "let url = Self.storeTarget(requested)" in open_
    show = web.split("    func showTabs(_ described: TabBarState) {", 1)[1].split("\n    }\n", 1)[0]
    assert "let state = described.removing(cut)" in show and 'selectTab("events")' in show
    assert "described != cutRedirected" in show  # un seul renvoi par description, jamais en boucle
    select = web.split("    func selectTab(_ id: String) {", 1)[1].split("\n    }\n", 1)[0]
    assert "guard !Self.cutTabs().contains(id) else { return }" in select
    cut = web.split("nonisolated static func cutTabs", 1)[1].split("\n    }\n", 1)[0]
    store = swift_compiled(cut, set())
    assert 'return locked ? ["music", "games", "pet", "feedback"] : ["pet", "feedback"]' in store
    assert 'return locked ? ["music", "games", "feedback"] : []' in swift_compiled(cut, {"BETA"})
    tabs = read("ios/Party/TabBarState.swift")
    assert "func removing(_ cut: Set<String>) -> TabBarState" in tabs and "func shows(_ cut: Set<String>) -> Bool" in tabs
    assert "StoreLockTests" in read("ios/PartyTests/StoreLockTests.swift")


def test_no_quick_action_is_left_on_the_icon_of_the_app_store_build():
    app = swift_compiled(read("ios/Party/PartyApp.swift"), set())
    assert "UIApplication.shared.shortcutItems = []" in app and "QuickAction" not in code(app)
    push = swift_compiled(read("ios/Party/PushRegistrar.swift"), set())
    assert "configurationForConnecting" not in push and "TrackActivities" not in push


def test_share_extension_is_neither_embedded_nor_signed_and_its_session_is_closed_behind_beta():
    """Lot D (décision de l'admin du 16.12) : l'extension « Partager › Party » n'est plus dans l'app distribuée. Le
    workflow ne signe plus PlugIns/ (signer une extension absente ferait échouer l'archive, comme pour PartyWidgets) ni
    de trousseau partagé ; la session partagée (Party/Shared) n'est compilée que dans la BETA locale."""
    flow = read(".github/workflows/ios-testflight.yml")
    assert "PartyShare.appex" not in flow and "share.entitlements" not in flow and "PartyWidgets.appex" not in flow
    steps = "\n".join(l for l in flow.splitlines() if not l.lstrip().startswith("#"))  # sans les commentaires
    assert "keychain-access-groups" not in steps and "KEYCHAIN_GROUP" not in steps
    assert 'Extension embarquée inattendue' in flow  # l'archive échoue si une extension revient sans sa signature
    party = targets()["Party"]["text"]
    assert "keychain-access-groups" not in party and "PartyKeychainGroup" not in party
    export = read("ios/ExportOptions.plist")
    assert "provisioningProfiles" not in export and "<string>automatic</string>" in export  # aucun profil d'extension
    for f in sorted((IOS / "Party/Shared").glob("*.swift")):
        text = f.read_text(encoding="utf-8")
        assert re.match(r"(?:\s*//[^\n]*\n)*\s*#if BETA\n", text) and text.rstrip().endswith("#endif"), f
        assert code(swift_compiled(text, {"E2E_HOOKS"})).strip() == "", f
    app = swift_compiled(read("ios/Party/PartyApp.swift"), set())
    web = swift_compiled(read("ios/Party/WebModel.swift"), set())
    assert "takePendingEvent" not in app and "startAIEvent" not in web and "shareSession" not in web
    # La BETA locale garde l'extension (ShareModel : seulement « Créer l'événement » sans BETA, comme avant).
    model = code(swift_compiled(read("ios/PartyShare/ShareModel.swift"), {"BETA"}))
    assert "SharedSession.savePendingEvent(link)" in model


def test_contacts_and_feedback_files_are_closed_behind_beta():
    whole = [IOS / "Party/Contacts" / n for n in ("ContactJoins.swift", "ContactsViews.swift", "Friends.swift",
                                                 "FriendsView.swift", "InviteList.swift", "MessageComposer.swift",
                                                 "PhoneNumbers.swift")]
    whole += [IOS / "Party/Feedback" / n for n in ("FeedbackAI.swift", "FeedbackModels.swift", "FeedbackStore.swift",
                                                  "FeedbackView.swift")]
    for f in whole:
        text = f.read_text(encoding="utf-8")
        assert re.match(r"(?:\s*//[^\n]*\n)*\s*#if BETA\n", text) and text.rstrip().endswith("#endif"), f
        assert code(swift_compiled(text, {"E2E_HOOKS"})).strip() == "", f
    # ContactNames : sans BETA, le remplaçant MemberNames (toujours le surnom, sans Contacts ni réseau).
    names = code(swift_compiled(read("ios/Party/Contacts/ContactNames.swift"), set()))
    assert "typealias ContactNames = MemberNames" in names and "import Combine" in names
    assert "Contacts" not in names.replace("ContactNames", "") and "api" not in names
    # Aucun fichier compilé sans BETA n'importe Contacts, ContactsUI ni MessageUI (le binaire ne les lie pas).
    for f, text in compiled_files(set()).items():
        assert not re.search(r"^\s*import (Contacts|ContactsUI|MessageUI)\b", text, re.M), f


def test_new_message_works_without_contacts():
    """« Nouveau message » (Discussions, gardées) sans le répertoire : suggestions de la base (« Croisés récemment »,
    « Dans tes groupes ») et recherche par prénom, nom ou surnom ; plus de section « Tes contacts sur Party »."""
    view = code(swift_compiled(read("ios/Party/Chats/People/NewMessageView.swift"), set()))
    assert "suggestionSections" in view and "people.suggestions()" in view and "people.search(query)" in view
    assert "Croisés récemment" in view and "Dans tes groupes" in view
    for word in ("contactsSection", "contactPeople", "askContacts", "requestAccess", "contacts.access"):
        assert word not in view, word
    api = code(swift_compiled(read("ios/Party/Chats/People/PeopleAPI.swift"), set()))
    assert '"chat_people_suggestions"' in api and '"chat_people_search"' in api and '"member_mini"' in api
    assert "contact_hash" not in api and "contactPeople" not in api


def test_no_feedback_entry_is_left_in_the_app():
    settings = code(swift_compiled(read("ios/Party/Settings/SettingsView.swift"), set()))
    assert "settings-feedback" not in settings and "feedbackEntry" not in settings and "avis" not in settings
    assert "settings-friends" not in settings
    notif = code(swift_compiled(read("ios/Party/Settings/NotificationSettingsView.swift"), set()))
    assert "avis" not in notif and "guestToggle" not in notif
    app = code(swift_compiled(read("ios/Party/PartyApp.swift"), set()))
    assert "FeedbackView" not in app and '"feedback"' not in app
    # L'accord IA ne passe plus par les routes des avis (fermées à l'app) : /api/account/ai/* seulement.
    sheet = code(swift_compiled(read("ios/Party/Assistant/AIConsentSheet.swift"), set()))
    assert "accountAIConsent(token: token)" in sheet and "setAccountAIConsent(token: token, accept: true)" in sheet
    assert "static let version = 5" in sheet


def test_lot_g_last_remains_of_the_v1_binary():
    """Lot G (23.12, vérification du binaire de la 1.0) : derniers restes retirés du binaire distribué (sans BETA)."""
    # « Créer avec l'IA » ne fait que créer : titre fixe, exemple sans jeu ni date figée, aucune route de modification.
    view = code(swift_compiled(read("ios/Party/Assistant/AIEventView.swift"), set()))
    assert 'private let title = "Créer avec l\'IA"' in view and "editing" not in view and "countdown" not in view
    examples = re.findall(r'example\("([^"]*)"\)', view)
    assert len(examples) == 3 and "on vote pour la date" in examples[2]
    assert not [e for e in examples if re.search(r"\bjeux?\b|\d+ (?:janvier|février|mars|avril|mai|juin|juillet|août|"
                                                 r"septembre|octobre|novembre|décembre)", e[:-1].replace("14 novembre", ""))]
    from app import store_app
    assert not [e for e in examples if store_app.drinky(e)]
    for path in ("ios/Party/Assistant/AIEventEditParts.swift",):
        assert code(swift_compiled(read(path), set())).strip() == "", path
    # Toute adresse d'Événements vers une fonction absente (rendez-vous de l'Agenda, prono, souvenirs) ouvre Événements :
    # liste des paramètres GARDÉS (le binaire ne nomme pas ceux qu'il refuse), verrou de l'app App Store.
    web = code(swift_compiled(read("ios/Party/WebModel.swift"), set()))
    target = web.split("nonisolated static func storeTarget", 1)[1].split("\n    }\n", 1)[0]
    assert "locked: Bool = AppConfig.storeLocked" in target and 'if locked, tab == "events"' in target
    assert 'eventsParams: Set<String> = ["tab", "event", "ticket", "chat", "activity", "path"]' in web
    shell = read("app/static/events-shell.js")
    for param in ("event", "ticket", "chat", "activity", "path"):
        assert f"params.get('{param}')" in shell, param  # chaque paramètre gardé est lu par la page
    # Pont : ni clé ni gestionnaire des fonctions absentes (la page lit une clé absente comme null).
    bridge = code(swift_compiled(read("ios/Party/NativeBridge.swift"), set()))
    for key in ("secret", "pronos", "souvenirs", "contacts", "agenda", "zicou", "editEvent"):
        assert key + ": " not in bridge and key + ":" not in bridge.replace("://", ""), key
    beta = code(swift_compiled(read("ios/Party/NativeBridge.swift"), {"BETA"}))
    assert "pronos: \\(pronosScript)," in beta and "zicou: \\(zicouScript)," in beta and "editEvent: function" in beta
    # Pot commun : la devinette de l'aperçu ne connaît que des mots que le serveur range aussi ainsi, aucun d'alcool.
    from app import tricount_logic
    editor = read("ios/Party/Tricount/ExpenseEditor.swift")
    rules = re.findall(r'\("(\w+)", \[([^\]]*)\]\)', editor.split("static func guess", 1)[1].split("\n    }\n", 1)[0])
    assert dict(rules)["drinks"] == '"boissons"'
    for cat, words in rules:
        for word in re.findall(r'"([^"]+)"', words):
            assert word in tricount_logic.KEYWORDS[cat], (cat, word)
    # Photothèque : l'usage réel du binaire (pas de couverture d'événement, absente de l'app).
    photos = usage_texts(targets()["Party"])["NSPhotoLibraryUsageDescription"]
    assert "d'événement" not in photos and "Créer avec l'IA" in photos and "ticket du Pot commun" in photos
    assert "profil" in photos and "groupe" in photos and "discussion" in photos

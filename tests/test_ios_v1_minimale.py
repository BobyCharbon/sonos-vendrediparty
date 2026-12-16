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
    """Sources des cibles distribuées (app et extension Partager) telles que le compilateur les voit."""
    files = {f for name in ("Party", "PartyShare") for src in targets()[name]["sources"]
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
        "/api/brain", "/api/purity", "\"/api/events\"", "\"/admin\"", "souvenirs=native", "Bientôt", "🤖 Android",
        "gamecontroller", "music.note", "circle.hexagongrid", "Dynamic Island", "Ta partie est gardée")
# Mots des Jeux et de la Musique, permis seulement dans les textes légaux (CGU, politique : liés mot pour mot au site,
# lot documents) et dans le verrou lui-même (identifiants des onglets coupés).
WORDS = re.compile(r"Méninges|\bQuiz\b|L'Intrus|Sonos|Spotify|Créer une salle|\bjeux\b|\bMusique\b")
LEGAL = {IOS / "Party/Settings/Account/SignInView.swift", IOS / "Party/Settings/Moderation/TermsView.swift"}
# Exemple de « Créer avec l'IA » (en attente de la décision de l'admin) : une « Soirée jeux » est un événement réel.
ALLOWED = {IOS / "Party/Assistant/AIEventView.swift": {"jeux"}}


def test_the_distributed_binary_compiles_no_games_no_music_and_no_native_host_inbox():
    for flags in (set(), {"E2E_HOOKS"}):
        files = compiled_files(flags)
        for f, text in files.items():
            for word in GONE:
                if flags and word == "souvenirs=native":
                    continue  # Souvenirs : compilés dans les recettes E2E_HOOKS (BETA || E2E_HOOKS), jamais dans l'App Store
                assert word not in text, (str(f.relative_to(ROOT)), word, sorted(flags))
            if f not in LEGAL and not flags:  # textes : le binaire distribué (les recettes ont leurs données de démo)
                found = [w for w in WORDS.findall(text) if w not in ALLOWED.get(f, set())]
                assert not found, (str(f.relative_to(ROOT)), found, sorted(flags))
    beta = "\n".join(compiled_files({"BETA"}).values())
    for word in ("MusicStore", "HostMusic", "TrackActivit", "QuickAction", "FeedbackAdmin", "GameStatsView", "PartyLink"):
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


def test_party_widgets_is_no_longer_embedded_and_no_live_activity_is_promised():
    party = targets()["Party"]["text"]
    deps = party.split("    dependencies:\n", 1)[1].split("    settings:\n", 1)[0]
    assert "- target: PartyShare" in deps and "PartyWidgets" not in deps
    assert "NSSupportsLiveActivities:" not in party and "NSSupportsLiveActivitiesFrequentUpdates:" not in party
    assert "PartyWidgets" in targets()  # gardée pour plus tard, embarquée par aucune app
    assert "ActivityKit" not in "\n".join(compiled_files(set()).values())


def test_permission_texts_follow_what_stays_in_the_binary():
    party = targets()["Party"]
    for variant in ("STORE", "STORE_beta"):
        texts = usage_texts(party, variant)
        camera = texts["NSCameraUsageDescription"]
        assert "billet" in camera and "jeu" not in camera and "soirée" not in camera, variant
        # Micro et dictée : vocaux de la discussion d'un événement, assistant IA, « Ton avis » (toujours dans l'app).
        assert "message vocal" in texts["NSMicrophoneUsageDescription"]
        assert "NSSpeechRecognitionUsageDescription" in texts and "NSCalendarsUsageDescription" in texts
    # Manifeste : plus de « Gameplay Content » (stats de jeu sorties de l'app) ; l'audio des vocaux reste déclaré.
    import plistlib
    with open(IOS / "Party/PrivacyInfo.xcprivacy", "rb") as f:
        types = {e["NSPrivacyCollectedDataType"] for e in plistlib.load(f)["NSPrivacyCollectedDataTypes"]}
    assert "NSPrivacyCollectedDataTypeGameplayContent" not in types and "NSPrivacyCollectedDataTypeAudioData" in types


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
    assert 'return locked ? ["music", "games", "pet"] : ["pet"]' in store
    assert 'return locked ? ["music", "games"] : []' in swift_compiled(cut, {"BETA"})
    tabs = read("ios/Party/TabBarState.swift")
    assert "func removing(_ cut: Set<String>) -> TabBarState" in tabs and "func shows(_ cut: Set<String>) -> Bool" in tabs
    assert "StoreLockTests" in read("ios/PartyTests/StoreLockTests.swift")


def test_no_quick_action_is_left_on_the_icon_of_the_app_store_build():
    app = swift_compiled(read("ios/Party/PartyApp.swift"), set())
    assert "UIApplication.shared.shortcutItems = []" in app and "QuickAction" not in code(app)
    push = swift_compiled(read("ios/Party/PushRegistrar.swift"), set())
    assert "configurationForConnecting" not in push and "TrackActivities" not in push


def test_share_extension_of_the_app_store_build_only_creates_an_event():
    model = code(swift_compiled(read("ios/PartyShare/ShareModel.swift"), set()))
    view = code(swift_compiled(read("ios/PartyShare/ShareViewController.swift"), set()))
    for text in (model, view):
        for word in ("SpotifyTrack", "api.search", "enqueue", "needsApp", ".added", "titre"):
            assert word not in text, word
    assert "case eventOffer" in model and "prepareEvent" in model and "Créer l'événement" in view

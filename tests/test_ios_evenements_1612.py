"""Correctifs natifs du contrôle « Événements nickel » (16.12.2026), lus dans le code iOS : jeton attendu au lancement à
froid, textes vrais (IA, profil de paiement, confidentialité = web, blocage), CGU de la description d'une discussion,
numéros de test à code fixe seulement dans les recettes."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IOS = ROOT / "ios"


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_a_cold_start_waits_for_the_token_before_saying_sign_in():
    store = read("ios/Party/Chats/ChatsStore.swift")
    run = store[store.index("private func run(loading: Bool = false"):]
    assert "guard let token = await accountToken(waiting: loading) else {" in run[:400]
    assert "var tokenWait: Duration = .seconds(10)" in store and "var tokenPoll: Duration = .milliseconds(500)" in store
    assert 'ProgressView { Text("Chargement…")' in read("ios/Party/Chats/ConversationView.swift")
    cold = read("ios/PartyUITests/NotificationColdStartUITests.swift")
    assert "BEGINSWITH 'Connecte-toi pour discuter'" in cold and 'env["NOTIF_CHAT"] == "1"' in cold


def test_the_ai_assistant_never_promises_a_shared_pot():
    view = read("ios/Party/Assistant/AIEventView.swift")
    shown = re.findall(r'(?:tip|example)\((?:"[^"]*", ){0,2}"([^"]*)"\)', view)
    assert shown and not [s for s in shown if "pot commun" in s]
    # Le serveur : jamais de pot commun par l'IA (l'organisateur l'ouvre lui-même).
    assert "Jamais le pot commun" in read("app/ai_events.py")


def test_the_payment_profile_says_who_really_sees_it():
    editor = read("ios/Party/Tricount/ExpenseEditor.swift")
    assert "Visible seulement des personnes qui partagent un pot commun" not in editor
    assert ("Visible des membres des pots communs où tu le montres et, pour tes événements payants en « On me paie », "
            "de l'organisation et des personnes qui répondent Présent.") in editor


def test_the_iphone_privacy_lists_google_like_the_web_inside_the_app():
    """L'app iPhone n'est jamais Chrome : son binaire (sans BETA) montre la politique du web dans l'app (storeApp, qui retire
    la dictée dans Chrome), mot pour mot ; la BETA garde le texte complet du site (`sections`), l'écran montre `appSections`."""
    from tests.test_compliance_1411 import swift_paragraphs, web_paragraphs, web_store_paragraphs
    web = read("web/events/src/app/privacy.tsx")
    assert "[', et la dictée vocale dans Chrome (transcription de ta voix, seulement quand tu dictes)', '']," in web
    in_app, store = web_store_paragraphs(), swift_paragraphs(())
    assert [p for p in store if p.startswith("Google : ")] == [p for p in in_app if p.startswith("Google : ")]
    assert [p for p in store if p.startswith("Apple : ")] == [p for p in in_app if p.startswith("Apple : ")]
    assert "Chrome" not in " ".join(store) and "la dictée vocale sur iPhone" in " ".join(store)
    assert "Chrome" in " ".join(web_paragraphs())  # le site garde la dictée de Chrome
    view = read("ios/Party/Settings/Account/SignInView.swift")
    assert "return AppConfig.isStoreApp ? appSections : sections" in view  # BETA : le texte de l'app à l'écran


def test_the_chat_description_opens_the_terms_sheet_then_retries():
    store = read("ios/Party/Chats/ChatsStore.swift")
    assert "enum SettingsSave { case saved, refused, terms }" in store and "catch PartyAPIError.termsRequired {" in store
    sheet = read("ios/Party/Chats/EventChatSettingsSheets.swift")
    assert "case .terms:" in sheet and "askTerms = true" in sheet and "TermsAcceptSheet(store: store.moderation)" in sheet
    assert "if accepted { Task { await saveDescription() } }" in sheet


def test_every_native_block_confirmation_says_the_moderators_are_told():
    mini = read("ios/Party/Chats/People/MiniProfileSheet.swift")
    assert ('Text("\\(blockName) ne pourra plus t\'écrire, te citer ni t\'inviter ; \\(blockName) n\'en est pas prévenu·e. '
            'Les modérateurs sont prévenus.")') in mini
    assert 'confirmationDialog("Bloquer \\(blockName) ?"' in mini
    # Tous passent par set_direct_block, qui signale d'office la personne bloquée aux modérateurs.
    for path in ("ios/Party/Chats/ChatsView.swift", "ios/Party/Chats/DirectChatInfoView.swift",
                 "ios/Party/Settings/Account/MemberCardView.swift", "ios/Party/Chats/List/ChatRequestsView.swift",
                 "ios/Party/Chats/EventChatInfoView.swift", "ios/Party/Chats/ConversationView.swift"):
        text = read(path)
        assert "Les modérateurs sont prévenus." in text or "la modération est prévenue" in text, path


def _allowed_phones() -> set[str]:
    swift = read("ios/PartyUITests/TestPhones.swift")
    singles = re.findall(r'"(\d{3})"', swift[swift.index("static let singles"):swift.index("static let ranges")])
    ranges = [range(int(a), int(b) + 1) for a, b in re.findall(r"(\d{3})\.\.\.(\d{3})", swift)]
    return {"0790000" + s for s in singles} | {"0790000" + str(n) for r in ranges for n in r}


def test_recettes_only_type_test_numbers_with_a_fixed_code():
    allowed = _allowed_phones()
    # Relu le 16.12 dans Auth › sms_test_otp (base de TEST) : 005 et 008 n'ont pas de code fixe ; jamais un vrai numéro.
    assert {"0790000005", "0790000008"}.isdisjoint(allowed) and all(p.startswith("0790000") for p in allowed)
    assert {"0790000301", "0790000302", "0790000303", "0790000004", "0790000003", "0790000006", "0790000401"} <= allowed
    for name in ("ParcoursExaminateurUITests", "RecetteEvenements2211UITests", "RecetteTutorielEvenementsUITests"):
        suite = read(f"ios/PartyUITests/{name}.swift")
        assert "TestPhones.check(" in suite, name
        for phone in re.findall(r'"(0\d{9})', suite):
            assert phone in allowed, (name, phone)
    exam = read("ios/PartyUITests/ParcoursExaminateurUITests.swift")
    assert 'guard TestPhones.check(phone) else { return }\n        field.tap()\n        app.typeText(phone)' in exam


def test_the_tutorial_recette_is_in_the_repo_and_skipped_without_its_environment():
    suite = read("ios/PartyUITests/RecetteTutorielEvenementsUITests.swift")
    assert 'throw XCTSkip("Recette à la demande (TUTO_DIR, TUTO_EVENT)")' in suite
    # Libellés de develop (a56d2283) : erreur nommée par sa section, pas de « Ouvrir › », Modifier réservé au créateur.
    assert 'web("début obligatoire")' in suite and "Ouvrir ›" not in suite and "Début : obligatoire" not in suite
    assert "static let ficheOrder" in suite and '"Itinéraire"' not in suite

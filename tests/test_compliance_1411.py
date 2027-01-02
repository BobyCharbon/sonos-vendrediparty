"""Exigences Apple du 14.11.2026 — confidentialité, données, compte (App Store Review Guidelines 5.1.1, 5.1.2, 4.8, 3.1) :
- manifestes PrivacyInfo.xcprivacy : chaque « required reason API » appelée par une cible est déclarée dans SA cible ;
- chaque permission demandée par le code a son texte NS…UsageDescription, en français ;
- suppression du compte dans l'app (5.1.1(v)) : tout part, photos de profil du Storage comprises ;
- politique de confidentialité : données ajoutées depuis le 9.11 (covoiturage, heure des réponses et des votes, liens
  nommés, demandes d'accord, « Nouveau compte ») et RGPD / DSA pour la France, la Belgique et le Luxembourg ;
- 4.8 : connexion par SMS seulement (aucun service tiers) → « Se connecter avec Apple » n'est pas exigé ;
- 3.1.1 : aucun contenu numérique vendu (billets d'événements réels : 3.1.3(e))."""
import glob
import json
import os
import plistlib
import re

import httpx
import pytest

from app import account_auth, accounts as accounts_mod


def read(path: str) -> str:
    return open(path, encoding="utf-8").read()


# ── project.yml (XcodeGen), lu sans dépendance : sources et textes d'autorisation de chaque cible ──
def targets() -> dict[str, dict]:
    out: dict[str, dict] = {}
    current = None
    in_sources = False
    in_targets = False
    for line in read("ios/project.yml").splitlines():
        if line.startswith("targets:"):
            in_targets = True
            continue
        if not in_targets or not line.strip() or line.lstrip().startswith("#"):
            continue
        if re.match(r"^  [A-Za-z]+:\s*$", line):
            current = line.strip()[:-1]
            out[current] = {"sources": [], "text": ""}
            in_sources = False
            continue
        if current is None:
            continue
        out[current]["text"] += line + "\n"
        if re.match(r"^    [a-zA-Z]", line):
            in_sources = line.strip() == "sources:"
            continue
        m = re.match(r"^      - path: (\S+)", line)
        if in_sources and m:
            out[current]["sources"].append(m.group(1))
    return out


BETA_ONLY = re.compile(r"\A(?:\s*//[^\n]*\n)*\s*#if BETA\b")  # fichier entier sous #if BETA… : absent du binaire App Store


def swift_of(target: dict, store: bool = False, flags: set[str] | None = None) -> str:
    """store : sans les fichiers compilés seulement dans la BETA locale / les recettes (#if BETA || E2E_HOOKS en tête).
    flags : le code tel que le compilateur le voit avec ces conditions (set() : le binaire distribué)."""
    files = []
    for src in target["sources"]:
        path = os.path.join("ios", src)
        files += [path] if path.endswith(".swift") else glob.glob(os.path.join(path, "**", "*.swift"), recursive=True)
    texts = [t for t in map(read, files) if not (store and BETA_ONLY.match(t))]
    return "\n".join(texts if flags is None else (swift_compiled(t, flags) for t in texts))


REQUIRED_REASON_APIS = {
    "NSPrivacyAccessedAPICategoryUserDefaults": r"\bUserDefaults\b|@AppStorage",
    # Insensible à la casse : `.contentModificationDateKey` (cache des Souvenirs) échappait à « modificationDate ».
    "NSPrivacyAccessedAPICategoryFileTimestamp": r"(?i)attributesOfItem|creationDate|modificationDate|contentAccessDate|"
                                                 r"getattrlist|\bfstat\(|\blstat\(",
    "NSPrivacyAccessedAPICategorySystemBootTime": r"systemUptime|mach_absolute_time",
    "NSPrivacyAccessedAPICategoryDiskSpace": r"volumeAvailableCapacity|volumeTotalCapacity|systemFreeSize|statfs|\bsystemSize\b",
    "NSPrivacyAccessedAPICategoryActiveKeyboards": r"activeInputModes",
}
MANIFESTS = {"Party": "ios/Party/PrivacyInfo.xcprivacy", "PartyShare": "ios/PartyShare/PrivacyInfo.xcprivacy",
             "PartyWidgets": "ios/PartyWidgets/PrivacyInfo.xcprivacy", "PartyTV": "ios/PartyTV/PrivacyInfo.xcprivacy"}


@pytest.mark.parametrize("name", sorted(MANIFESTS))
def test_each_target_declares_the_required_reason_apis_it_calls(name):
    target = targets()[name]
    assert target["sources"], name
    code = swift_of(target, store=True)  # le manifeste est celui de l'app App Store (contrôle Apple du 28.11, A4)
    with open(MANIFESTS[name], "rb") as f:
        manifest = plistlib.load(f)
    assert manifest["NSPrivacyTracking"] is False and manifest["NSPrivacyTrackingDomains"] == []
    declared = {e["NSPrivacyAccessedAPIType"]: e["NSPrivacyAccessedAPITypeReasons"] for e in manifest["NSPrivacyAccessedAPITypes"]}
    for category, pattern in REQUIRED_REASON_APIS.items():
        if re.search(pattern, code):
            assert declared.get(category), f"{name} appelle {category} sans le déclarer"
    # UserDefaults de l'app seule (CA92.1) : aucun groupe d'apps partagé (le partage passe par le trousseau).
    if "NSPrivacyAccessedAPICategoryUserDefaults" in declared:
        assert declared["NSPrivacyAccessedAPICategoryUserDefaults"] == ["CA92.1"]
        assert "suiteName" not in code


def test_no_file_date_reason_is_declared_since_only_the_souvenirs_cache_reads_file_dates():
    """Contrôle Apple du 28.11 (A4) : FileTimestamp (C617.1) n'était justifié que par le cache des Souvenirs
    (SouvenirsStore.trim, `.contentModificationDateKey`), absents du binaire App Store : aucune raison en trop."""
    pattern = REQUIRED_REASON_APIS["NSPrivacyAccessedAPICategoryFileTimestamp"]
    souvenirs = read("ios/Party/Souvenirs/SouvenirsStore.swift")
    assert re.search(pattern, souvenirs) and BETA_ONLY.match(souvenirs)
    assert not re.search(pattern, swift_of(targets()["Party"], store=True))
    with open(MANIFESTS["Party"], "rb") as f:
        declared = {e["NSPrivacyAccessedAPIType"] for e in plistlib.load(f)["NSPrivacyAccessedAPITypes"]}
    assert "NSPrivacyAccessedAPICategoryFileTimestamp" not in declared


# Ce que le code appelle → le texte d'autorisation qu'iOS exige (sinon : refus en revue, ou l'app se ferme).
PERMISSIONS = [
    (r"DataScannerViewController|AVCaptureDevice|UIImagePickerController", "NSCameraUsageDescription"),
    (r"requestRecordPermission|AVAudioRecorder", "NSMicrophoneUsageDescription"),
    (r"SFSpeechRecognizer", "NSSpeechRecognitionUsageDescription"),
    (r"CNContactStore", "NSContactsUsageDescription"),
    (r"EKEventStore", "NSCalendarsFullAccessUsageDescription"),
    (r"EKEventStore", "NSCalendarsUsageDescription"),
    (r"PhotosPicker|PHPhotoLibrary", "NSPhotoLibraryUsageDescription"),
    (r"CLLocationManager", "NSLocationWhenInUseUsageDescription"),
    (r"CMMotionManager|CMMotionActivityManager|CMPedometer", "NSMotionUsageDescription"),
    (r"CBCentralManager", "NSBluetoothAlwaysUsageDescription"),
    (r"NWBrowser|NetServiceBrowser", "NSLocalNetworkUsageDescription"),
    (r"LAContext", "NSFaceIDUsageDescription"),
    # Appui long sur une image de la page › « Ajouter à Photos » : WKWebView garde ce menu sauf allowsLinkPreview = false.
    (r"WKWebView\(", "NSPhotoLibraryAddUsageDescription"),
    # « Enregistrer » de la visionneuse photo des Discussions (avis 48a0eefd44ce).
    (r"PHAssetChangeRequest", "NSPhotoLibraryAddUsageDescription"),
]


def usage_texts(target: dict, variant: str = "STORE") -> dict[str, str]:
    """Textes d'autorisation ; ceux qui suivent la variante ($(PARTY_USAGE_…_$(PARTY_VARIANT))) sont résolus :
    « STORE » = app App Store, « STORE_beta » = BETA (contrôle Apple du 26.11)."""
    settings = dict(re.findall(r"^\s+(PARTY_USAGE_\w+): \"([^\"]+)\"", target["text"], re.M))
    out = {}
    for key, text in re.findall(r"^\s+(NS\w+UsageDescription): \"([^\"]+)\"", target["text"], re.M):
        m = re.fullmatch(r"\$\((PARTY_USAGE_\w+?_)\$\(PARTY_VARIANT\)\)", text)
        out[key] = settings[m.group(1) + variant] if m else text
    return out


@pytest.mark.parametrize("name", ["Party", "PartyTV"])
def test_every_permission_asked_by_the_code_has_its_text_in_french(name):
    target = targets()[name]
    # Le binaire distribué (sans BETA, 16.12) : la BETA locale garde des fonctions sorties de l'app (contacts) qui ne
    # demandent jamais l'accès sans leur phrase (DeviceContacts.hasUsageText, test plus bas).
    code = swift_of(target, flags=set())
    texts = usage_texts(target)
    if name == "Party":
        beta = usage_texts(target, "STORE_beta")
        assert beta.keys() == texts.keys()
        texts.update({f"{k} (BETA)": v for k, v in beta.items()})
    for pattern, key in PERMISSIONS:
        if pattern == r"WKWebView\(" and "allowsLinkPreview = false" in code:
            continue
        if re.search(pattern, code):
            assert key in texts, f"{name} : {key} manque ({pattern})"
    for key, text in texts.items():
        assert len(text) >= 30 and text.startswith(("Pour", "Seulement")), (key, text)
    assert "ATTrackingManager" not in code  # aucun suivi publicitaire, donc jamais la demande de suivi


def test_feedback_left_the_app_so_the_manifest_no_longer_declares_diagnostics():
    """« Ton avis » (qui joignait l'appareil à chaque avis) est sorti de l'app le 16.12 : FeedbackAI n'est compilé que
    dans la BETA locale, et le manifeste ne déclare plus ni diagnostic ni support. Contacts y revient le 23.12 (contrôle
    de la 1.0, tour 2) pour les numéros tapés pour inviter et le graphe social, jamais le carnet d'adresses."""
    feedback = read("ios/Party/Feedback/FeedbackAI.swift")
    assert "systemVersion" in feedback and BETA_ONLY.match(feedback)
    assert "systemVersion" not in swift_of(targets()["Party"], flags=set())
    with open(MANIFESTS["Party"], "rb") as f:
        types = {e["NSPrivacyCollectedDataType"] for e in plistlib.load(f)["NSPrivacyCollectedDataTypes"]}
    for gone in ("OtherDiagnosticData", "CustomerSupport"):
        assert "NSPrivacyCollectedDataType" + gone not in types, gone
    assert "NSPrivacyCollectedDataTypeContacts" in types


def test_the_beta_contacts_code_never_asks_without_its_permission_text():
    """La BETA locale garde « Mes amis dans Party » sans phrase NSContactsUsageDescription (retirée le 16.12) : iOS
    fermerait l'app à la demande d'accès ; elle fait donc comme un accès refusé tant que la phrase n'est pas revenue."""
    names = swift_compiled(read("ios/Party/Contacts/ContactNames.swift"), {"BETA"})
    assert 'forInfoDictionaryKey: "NSContactsUsageDescription"' in names
    assert "guard Self.hasUsageText else { return .restricted }" in names
    assert "guard Self.hasUsageText else { return false }" in names
    assert "NSContactsUsageDescription:" not in targets()["Party"]["text"]


# ── 5.1.1(v) : suppression du compte ──
def fake_supabase(delete_status=204, photos=("1.jpg", "2.jpg")):
    seen = []

    def handler(request: httpx.Request):
        body = json.loads(request.content) if request.content else None
        seen.append((request.method, request.url.path, body))
        if request.url.path == "/auth/v1/user":
            return httpx.Response(200, json={"id": "u1"})
        if request.url.path == "/storage/v1/object/list/profile-photos":
            return httpx.Response(200, json=[{"name": n, "id": n} for n in photos])
        if request.url.path == "/rest/v1/rpc/delete_my_account":
            return httpx.Response(delete_status, json={"message": "last_admin"} if delete_status >= 400 else None)
        if request.method == "DELETE" and request.url.path == "/storage/v1/object/profile-photos":
            return httpx.Response(200, json=[{"name": n} for n in json.loads(request.content)["prefixes"]])
        return httpx.Response(200, json=[])

    return accounts_mod.Accounts(b"s", httpx.Client(transport=httpx.MockTransport(handler))), seen


def test_account_deletion_also_removes_the_profile_photos_from_the_storage():
    acc, seen = fake_supabase()
    account_auth.AccountAuth(acc).delete_account("t" * 30, "SUPPRIMER")
    calls = [(m, p) for m, p, _ in seen]
    assert calls.index(("POST", "/storage/v1/object/list/profile-photos")) < calls.index(("POST", "/rest/v1/rpc/delete_my_account"))
    removal = [b for m, p, b in seen if m == "DELETE" and p == "/storage/v1/object/profile-photos"]
    assert removal == [{"prefixes": ["u1/1.jpg", "u1/2.jpg"]}]
    assert next(b for m, p, b in seen if p == "/storage/v1/object/list/profile-photos")["prefix"] == "u1"
    assert calls.index(("POST", "/rest/v1/rpc/delete_my_account")) < calls.index(("DELETE", "/storage/v1/object/profile-photos"))


def test_a_refused_deletion_keeps_the_photo():
    acc, seen = fake_supabase(delete_status=400)
    with pytest.raises(accounts_mod.AccountError, match="dernier administrateur"):
        account_auth.AccountAuth(acc).delete_account("t" * 30, "SUPPRIMER")
    assert not [p for m, p, _ in seen if m == "DELETE"]


def test_every_row_linked_to_an_account_goes_with_it():
    """delete_my_account efface auth.users : tout le reste suit par les clés étrangères (cascade, ou set null pour
    « qui a fait » sur une ligne d'un autre). Une clé sans « on delete » bloquerait toute suppression de compte."""
    sql = "\n".join(read(f) for f in sorted(glob.glob("supabase/migrations/*.sql")))
    refs = re.findall(r"references\s+(?:public\.)?profiles\s*\(\s*id\s*\)[^,\n]*|references\s+auth\.users\s*\(\s*id\s*\)[^,\n]*", sql)
    assert len(refs) > 100
    assert all(re.search(r"on delete (cascade|set null)", r) for r in refs), [r for r in refs if "on delete" not in r]
    assert "id uuid primary key references auth.users (id) on delete cascade" in sql  # profiles
    # Données ajoutées récemment : la ligne de la personne part avec elle.
    for table in ("event_carpool", "event_join_requests", "calendar_feeds", "calendar_feed_events", "wallet_passes"):
        block = re.search(rf"create table if not exists public\.{table} \((.*?)\n\);", sql, re.S).group(1)
        assert re.search(r"user_id uuid not null (unique )?references public\.profiles ?\(id\) on delete cascade", block), table
    for table in ("rsvps", "date_votes"):  # heure de la réponse (updated_at) et du vote (voted_at) : sur la ligne
        block = re.search(rf"create table {table} \((.*?)\n\);", sql, re.S).group(1)
        assert "user_id uuid not null references profiles (id) on delete cascade" in block, table


# ── Politique de confidentialité (web et iPhone, même texte) ──
def web_paragraphs() -> list[str]:
    body = read("web/events/src/app/privacy.tsx").split("const BLOCKS", 1)[1].split("export default", 1)[0]
    contact = read("web/events/src/lib/contact.ts")
    email = re.search(r"SUPPORT_EMAIL = '([^']+)'", contact).group(1)
    who = re.search(r"RESPONSIBLE = '([^']+)'", contact).group(1)
    found = re.findall(r"'((?:[^'\\]|\\.)*)'|`([^`]*)`", body)
    return [(a or b).replace("${SUPPORT_EMAIL}", email).replace("${RESPONSIBLE}", who).replace("’", "'") for a, b in found]


def swift_compiled(text: str, flags: set[str]) -> str:
    """Le source Swift tel que le compilateur le voit avec ces conditions (BETA, E2E_HOOKS, DEBUG) : les blocs
    `#if` / `#else` / `#endif` inactifs sont retirés. Conditions : noms reliés par `||` et `&&`."""
    out, stack = [], []  # stack : (bloc parent actif, condition déjà vraie, branche actuelle active)
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("#if "):
            parent = all(active for _, _, active in stack)
            cond = eval(re.sub(r"\b[A-Z_][A-Z0-9_]*\b", lambda m: str(m.group(0) in flags),
                               s[4:].replace("||", " or ").replace("&&", " and ")))
            stack.append((parent, cond, parent and cond))
        elif s == "#else":
            parent, cond, _ = stack.pop()
            stack.append((parent, True, parent and not cond))
        elif s == "#endif":
            stack.pop()
        elif all(active for _, _, active in stack):
            out.append(line)
    assert not stack, "bloc #if non fermé"
    return "\n".join(out)


def swift_literal(path: str, name: str, flags) -> list[str]:
    """Titres et paragraphes d'un tableau `static let <name>: [(String, [String])] = [ … ]` compilé avec `flags`."""
    src = swift_compiled(read(path), set(flags))
    body = src.split(f"static let {name}: [(String, [String])] = [\n", 1)[1].split("\n    ]\n", 1)[0]
    return re.findall(r'"((?:[^"\\]|\\.)*)"', body)


def swift_paragraphs(flags=("BETA",)) -> list[str]:
    """Titres et paragraphes compilés : BETA = texte complet du site (`sections`, BETA locale seulement) ; () = binaire de
    l'App Store et de la BETA TestFlight, qui n'a que le texte de l'app (`appSections`, version 1.0 du 16.12)."""
    path = "ios/Party/Settings/Account/SignInView.swift"
    return swift_literal(path, "sections" if "BETA" in flags else "appSections", flags)


def web_store_blocks() -> list[tuple[str, list[str]]]:
    """Politique montrée par l'app (privacy.tsx, storeApp) : BLOCKS moins STORE_DROP_TITLES / STORE_DROP_PARAGRAPHS, puis
    STORE_CUTS, comme le fait la page."""
    src = read("web/events/src/app/privacy.tsx")
    contact = read("web/events/src/lib/contact.ts")
    email = re.search(r"SUPPORT_EMAIL = '([^']+)'", contact).group(1)
    who = re.search(r"RESPONSIBLE = '([^']+)'", contact).group(1)
    js = lambda s: s.replace("${SUPPORT_EMAIL}", email).replace("${RESPONSIBLE}", who).replace("\\'", "'").replace("’", "'")
    strings = lambda part: [js(a or b) for a, b in re.findall(r"'((?:[^'\\]|\\.)*)'|`([^`]*)`", part)]
    const = lambda name: src.split(f"const {name}", 1)[1].split("];", 1)[0]
    drop_t, drop_p = strings(const("STORE_DROP_TITLES")), strings(const("STORE_DROP_PARAGRAPHS"))
    cuts = re.findall(r"\['((?:[^'\\]|\\.)*)', '((?:[^'\\]|\\.)*)'\]", const("STORE_CUTS"))
    body = src.split("const BLOCKS", 1)[1].split("export default", 1)[0]
    out = []
    for m in re.finditer(r"title: '((?:[^'\\]|\\.)*)',\s*paragraphs: \[(.*?)\n    \]", body, re.S):
        if js(m.group(1)) in drop_t:
            continue
        kept = []
        for p in strings(m.group(2)):
            if not p.startswith(tuple(drop_p)):
                for old, new in cuts:
                    p = p.replace(js(old), js(new))
                kept.append(p)
        out.append((js(m.group(1)), kept))
    return out


def web_store_paragraphs() -> list[str]:
    return [s for title, ps in web_store_blocks() for s in [title, *ps]]


def test_iphone_privacy_text_is_word_for_word_the_web_text():
    web, ios = web_paragraphs(), swift_paragraphs()
    assert len(web) > 50 and web == ios
    # Version 1.0 (16.12) : l'app montre la variante storeApp du web, mot pour mot ; c'est tout ce qu'en compile le binaire.
    app = web_store_paragraphs()
    assert len(app) > 40 and app == swift_paragraphs(()) and app != web


def test_privacy_policy_tells_the_data_added_since_november_9_and_the_eu_rules():
    text = " ".join(web_paragraphs())
    for words in ("Covoiturage", "ville de départ", "l'heure de chaque réponse et de chaque vote", "Nouveau compte",
                  "Liens nommés", "accord de l'organisateur", "tes photos de profil", "calendrier abonné",
                  "RGPD", "Bases légales", "portabilité", "CNIL", "Autorité de protection des données", "CNPD",
                  "DSA", "point de contact unique", "Combien de temps", "support@vendrediparty.ch"):
        assert words in text, words
    assert "23 décembre 2026" in read("web/events/src/app/privacy.tsx")  # éditeur établi en France (25.11)


def test_privacy_policy_tells_the_data_added_on_november_27():
    """Présences à la main (20261126150000), aperçu d'un lien de groupe (20261127100000), moyens de paiement du Pot commun
    par geste (20261126140000), IA en mode Modifier (draft_of d'ai_event_edit.py)."""
    text = " ".join(web_paragraphs())
    for words in ("Présences notées à la main", "60 caractères au plus", "les autres ne voient que des nombres",
                  "effacé avec l'événement", "Lien d'un groupe : sans compte", "jamais ses membres",
                  "si tu as créé le pot ou si tu l'as rejoint toi-même par son lien",
                  "« Montrer mes moyens de paiement dans ce pot »", "pour modifier un événement",
                  "sondages, qui amène quoi, prix et infos de paiement", "le texte tapé"):
        assert words in text, words


def test_privacy_policy_tells_the_music_messages_and_how_long_the_music_party_is_kept():
    """Contrôle Apple du 28.11 (A1) : messages à l'hôte et durée de la soirée Musique (purge réelle : party.purge_old,
    2 jours + tâche quotidienne), et la suppression du compte qui l'efface (party.forget_guest)."""
    from app import party
    text = " ".join(web_paragraphs())
    for words in ("Un mot à l'hôte (Musique)", "n'est lu que par l'hôte de la soirée",
                  "messages à l'hôte et ses réponses) : au plus 3 jours", "un blocage décidé par l'hôte",
                  "ta place à la soirée Musique"):
        assert words in text, words
    assert party.MUSIC_KEEP + 86400 <= 3 * 86400
    assert "23 décembre 2026" in read("web/events/src/app/privacy.tsx")


# ── 4.8 et 3.1 ──
CODE = [p for pattern in ("app/**/*.py", "app/static/**/*.js", "app/static/**/*.html", "web/events/src/**/*.ts",
                          "web/events/src/**/*.tsx", "ios/**/*.swift") for p in glob.glob(pattern, recursive=True)
        if "/vendor/" not in p and "/quizbank/" not in p]  # questions de quiz : des titres de chansons


def test_login_is_by_sms_only_so_sign_in_with_apple_is_not_required():
    """4.8 n'exige « Se connecter avec Apple » que si l'app propose un service de connexion tiers ou social (Google,
    Facebook…). Party se connecte par SMS (compte propre, Supabase/Twilio) : rien de tiers. La connexion Spotify de
    l'hôte relie un lecteur de musique, elle ne crée ni n'ouvre de compte Party."""
    third_party = re.compile(r"signInWithOAuth|signInWithIdToken|GIDSignIn|GoogleSignIn|FBSDKLogin|LoginManager\(\)|"
                             r"/auth/v1/authorize|ASWebAuthenticationSession")
    assert [p for p in CODE if third_party.search(read(p))] == []
    assert "/auth/v1/otp" in read("app/account_auth.py")


def test_nothing_digital_is_sold_outside_in_app_purchase():
    """3.1.1 : aucun achat dans l'app (pas de StoreKit, aucun prestataire de paiement) ; les billets sont ceux
    d'événements réels payés à l'organisateur hors de l'app (3.1.3(e)) ; les pièces de jeu ne s'achètent jamais."""
    pay = re.compile(r"\bStoreKit\b|SKPaymentQueue|Product\.purchase|stripe|Stripe|payrexx|datatrans|sumup|checkout\.session")
    assert [p for p in CODE if pay.search(read(p))] == []
    assert "in-app-payments" not in read("ios/project.yml") and "com.apple.developer.in-app" not in read("ios/project.yml")
    pet = "\n".join(read(p) for p in glob.glob("app/pet*.py"))
    assert not re.search(r"price_chf|chf|CHF|stripe|twint", pet)  # pièces et objets du jeu : jamais d'argent réel

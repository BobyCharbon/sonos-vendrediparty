"""tools/appstore_submit.py : envoi des captures App Store (découpage selon Apple, nombre de captures exigé), lecture de
la fiche en ligne (check), fiche, catégories et âge (fill), visuels créatifs (visuals). API simulée, aucun réseau."""
import importlib.util
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
pytest.importorskip("cryptography")
spec = importlib.util.spec_from_file_location("appstore_submit", ROOT / "tools/appstore_submit.py")
appstore_submit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(appstore_submit)


class FakeResponse:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return b""


def test_each_upload_operation_sends_its_own_slice_with_apples_headers(monkeypatch):
    # Arrange
    sent = []
    monkeypatch.setattr(appstore_submit.urllib.request, "urlopen",
                        lambda req, timeout: sent.append((req.get_method(), req.full_url, req.data,
                                                          req.get_header("Content-type"))) or FakeResponse())
    ops = [{"method": "PUT", "url": "https://upload.example/1", "offset": 0, "length": 4,
            "requestHeaders": [{"name": "Content-Type", "value": "image/png"}]},
           {"method": "PUT", "url": "https://upload.example/2", "offset": 4, "length": 3, "requestHeaders": []}]

    # Act
    appstore_submit.upload_parts(ops, b"abcdefg")

    # Assert
    assert sent == [("PUT", "https://upload.example/1", b"abcd", "image/png"),
                    ("PUT", "https://upload.example/2", b"efg", None)]


def test_screens_refuses_to_run_without_three_to_ten_screenshots(monkeypatch, tmp_path):
    # Arrange : deux captures seulement
    for name in ("1.png", "2.png"):
        (tmp_path / name).write_bytes(b"x")
    monkeypatch.setattr(appstore_submit, "SCREENSHOTS_DIR", tmp_path)

    # Act / Assert : arrêt avant tout appel à Apple
    with pytest.raises(SystemExit, match="3 à 10 captures"):
        appstore_submit.screens("cle.p8", "1.0.0")


def test_the_store_screenshots_never_show_alcohol_casino_or_zicou():
    script = (ROOT / "ios/scripts/screenshots.sh").read_text()
    captures = [line for line in script.splitlines() if line.startswith("capture ") and "warmup" not in line]
    assert len(captures) >= 3
    assert not any(word in line for line in captures for word in ("drinks", "casino", "blackjack", "pet", "mood"))


def test_the_beta_app_is_never_picked_even_when_apple_lists_it_first():
    # Arrange : le filtre bundleId d'Apple renvoie aussi la BETA, parfois en premier
    apps = [{"id": "beta", "attributes": {"bundleId": "ch.bobycharbon.party.beta"}},
            {"id": "store", "attributes": {"bundleId": "ch.bobycharbon.party"}}]

    # Act / Assert
    assert appstore_submit.pick_app(apps) == "store"
    with pytest.raises(SystemExit):
        appstore_submit.pick_app(apps[:1])


META = json.loads((ROOT / "ios/appstore/metadata-fr.json").read_text(encoding="utf-8"))
NOTES = (ROOT / "ios/appstore/review-notes.txt").read_text(encoding="utf-8").strip()
# Revue en ligne : compte de démo, code et contact ne doivent jamais sortir de check (dépôt et journaux publics).
REVIEW = {"demoAccountName": "+41 79 000 09 99", "demoAccountPassword": "135790", "demoAccountRequired": True,
          "contactFirstName": "Contactprenom", "contactLastName": "Contactnom", "contactPhone": "+41 79 123 45 67",
          "contactEmail": "support@vendrediparty.ch", "notes": NOTES}
# Déclaration d'âge d'avant (valeur dépréciée, nouvelles questions sans réponse) et attributs qu'Apple seul renvoie.
OLD_RATING = {"profanityOrCrudeHumor": "INFREQUENT_OR_MILD", "contests": "FREQUENT", "socialMedia": True,
              "kidsAgeBand": None, "koreaAgeRatingOverride": None, "ageRatingOverrideV2": "EIGHTEEN_PLUS"}
GROUP = "IPHONE_DYNAMIC_ISLAND_LARGE_PROFILE"


class FakeAsc:
    """App Store Connect simulé (version 1.0.0 modifiable) : une fiche fr-FR avec un jeu 6,9", un jeu iPhone Duo (avec
    l'ancienne 09-musique), un jeu 6,5", deux aperçus vidéo (6,9" et Duo) et, dans l'Asset Library, des placements
    (capture, aperçu, en-tête, résultats de recherche, carte d'un événement intégré) ; note chaque appel et chaque corps.
    Comme Apple, il refuse de supprimer un élément de la bibliothèque encore placé. Les filtres des listes sont ignorés :
    l'outil doit trier lui-même. `fail` : (verbe, chemin) → erreur HTTP à renvoyer."""

    def __init__(self):
        self.calls, self.sent, self.fail, self.tv = [], [], {}, []
        self.sets = {"s67": "APP_IPHONE_67", "sduo": "APP_IPHONE_DUO", "s65": "APP_IPHONE_65"}
        self.shots = {"s67": [("o1", "01-evenements.png")], "sduo": [("o2", "09-musique.png")], "s65": [("o3", "old.png")]}
        self.preview_sets = {"p1": "IPHONE_67", "p2": "IPHONE_DUO"}
        self.previews = {"p1": [("v1", "01-tour-de-l-app-886x1920.mp4")], "p2": [("v2", "01-tour-duo.mp4")]}
        # Placements de l'Asset Library : id → (type, fiche ou événement, élément placé)
        self.placements = {"pshot": ("APP_SCREENSHOT", "loc", "img-shot"), "pv": ("APP_PREVIEW", "loc", "vid-tour"),
                           "ph": ("PRODUCT_PAGE_HEADER_ASSET", "loc", "img-head"),
                           "ps": ("APP_STORE_SEARCH_RESULTS_ASSET", "loc", "img-search"),
                           "pe": ("EVENT_CARD_ASSET", "evloc", "img-event")}
        self.assets = {"img-shot": "APP_SCREENSHOTS_AND_PREVIEWS", "img-old": "APP_SCREENSHOTS_AND_PREVIEWS",
                       "img-head": "CREATIVE_ASSETS", "img-search": "CREATIVE_ASSETS", "img-event": "CREATIVE_ASSETS",
                       "img-loose": "CREATIVE_ASSETS", "vid-tour": "APP_SCREENSHOTS_AND_PREVIEWS"}
        self.new = 0

    def __call__(self, key, method, path, body=None):
        self.calls.append((method, path))
        if body is not None:
            self.sent.append((method, path, body))
        route = path.split("?")[0]
        parts = route.split("/")
        if (method, route) in self.fail:
            return {"error": self.fail[(method, route)], "detail": "ERROR"}
        if method == "PATCH":
            return {"data": {"id": parts[-1]}}
        if path.startswith("/v1/apps?filter[bundleId]"):
            return {"data": [{"id": "app", "attributes": {"bundleId": "ch.bobycharbon.party"}}]}
        if route == "/v1/apps/app/appStoreVersions":  # iPhone, ou Apple TV avec filter[platform]=TV_OS
            return {"data": self.tv if "TV_OS" in path else [
                {"id": "ver", "attributes": {"versionString": "1.0.0", "appVersionState": "PREPARE_FOR_SUBMISSION"}}]}
        if route == "/v1/appStoreVersions/ver/build":
            return {"data": {"id": "b239", "attributes": {"version": "239", "processingState": "VALID"}}}
        if route == "/v1/appStoreVersions/ver/appStoreReviewDetail":
            return {"data": {"id": "rd", "attributes": REVIEW}}
        if route == "/v1/appStoreReviewDetails/rd/appStoreReviewAttachments":
            return {"data": [{"id": "att", "attributes": {"fileName": "guide-revue-apple.pdf", "fileSize": 337306,
                                                         "assetDeliveryState": {"state": "COMPLETE"}}}]}
        if route == "/v1/appStoreVersions/ver/appStoreVersionLocalizations":
            return {"data": [{"id": "loc", "attributes": {"locale": "fr-FR", **{k: META[k] or None for k in (
                "description", "promotionalText", "keywords", "supportUrl", "marketingUrl")}}}]}
        if route == "/v1/appStoreVersionLocalizations/loc/appScreenshotSets":
            return {"data": [{"id": i, "attributes": {"screenshotDisplayType": t}} for i, t in self.sets.items()]}
        if route.startswith("/v1/appScreenshotSets/") and route.endswith("/appScreenshots"):
            return {"data": [{"id": i, "attributes": {"fileName": n}} for i, n in self.shots.get(parts[3], [])]}
        if route == "/v1/appStoreVersionLocalizations/loc/appPreviewSets":
            return {"data": [{"id": i, "attributes": {"previewType": t}} for i, t in self.preview_sets.items()]}
        if route.startswith("/v1/appPreviewSets/") and route.endswith("/appPreviews"):
            return {"data": [{"id": i, "attributes": {"fileName": n}} for i, n in self.previews[parts[3]]]}
        if route.endswith("/placements"):  # placements d'une fiche, d'une image ou d'une vidéo
            return {"data": [{"id": i, "attributes": {"placementType": t, "placementGroup": GROUP}}
                             for i, (t, where, asset) in self.placements.items() if parts[3] in (where, asset)]}
        if method == "DELETE" and parts[2] == "appAssetLibraryPlacements":
            del self.placements[parts[3]]
            return {}
        if method == "DELETE" and parts[2] in ("appAssetLibraryImages", "appAssetLibraryVideos"):
            if any(asset == parts[3] for _, _, asset in self.placements.values()):
                return {"error": 409, "detail": "STATE_ERROR.ASSET_HAS_PLACEMENTS"}
            del self.assets[parts[3]]
            return {}
        if route == "/v1/apps/app/assetLibrary":
            return {"data": {"type": "appAssetLibraries", "id": "lib"}}
        if route in ("/v1/appAssetLibraries/lib/images", "/v1/appAssetLibraries/lib/videos"):
            prefix = "img-" if route.endswith("images") else "vid-"
            return {"data": [{"id": i, "attributes": {"category": c, "fileName": f"{i}.png", "state": "PREPARE_FOR_SUBMISSION",
                                                      "imageAsset": {"width": 3840, "height": 1646}}}
                             for i, c in self.assets.items() if i.startswith(prefix)]}
        if method == "POST" and path == "/v1/appScreenshots":
            self.new += 1
            set_id = body["data"]["relationships"]["appScreenshotSet"]["data"]["id"]
            self.shots.setdefault(set_id + "-new", []).append((f"n{self.new}", body["data"]["attributes"]["fileName"]))
            return {"data": {"id": f"n{self.new}", "attributes": {"uploadOperations": []}}}
        if method == "GET" and path.startswith("/v1/appScreenshots/"):
            return {"data": {"attributes": {"assetDeliveryState": {"state": "COMPLETE"}}}}
        if route == "/v1/apps/app/appInfos":
            return {"data": [{"id": "info", "attributes": {"state": "PREPARE_FOR_SUBMISSION",
                                                           "appStoreAgeRating": "EIGHTEEN_PLUS"}}]}
        if route == "/v1/appInfos/info/appInfoLocalizations":
            return {"data": [{"id": "il", "attributes": {"locale": "fr-FR", **{k: META[k] for k in (
                "name", "subtitle", "privacyPolicyUrl")}}}]}
        if route == "/v1/appInfos/info/ageRatingDeclaration":
            return {"data": {"id": "age", "attributes": OLD_RATING}}
        if route == "/v1/appInfos/info/primaryCategory":
            return {"data": {"type": "appCategories", "id": "LIFESTYLE"}}
        if route == "/v1/appInfos/info/secondaryCategory":  # l'ancienne : Divertissement
            return {"data": {"type": "appCategories", "id": "ENTERTAINMENT"}}
        if route.startswith("/v1/appInfos/info/"):  # sous-catégories : aucune
            return {"data": None}
        if route == "/v1/builds":
            return {"data": [{"id": "b239", "attributes": {"version": "239", "processingState": "VALID",
                                                           "uploadedDate": "2026-12-22T10:00:00Z", "expired": False}}]}
        if "appAvailabilityV2" in path or "appPriceSchedule" in path:
            return {"error": 404, "detail": ""}
        return {"data": {"id": "x", "attributes": {}}}


def test_screens_replaces_the_69_and_duo_sets_and_removes_old_sizes_and_previews(monkeypatch, tmp_path):
    # Arrange : 10 captures 6,9" et 10 captures Duo, App Store Connect simulé
    big, duo = tmp_path / "big", tmp_path / "duo"
    for folder in (big, duo):
        folder.mkdir()
        for i in range(1, 11):
            (folder / f"{i:02d}-ecran.png").write_bytes(b"png")
    fake = FakeAsc()
    monkeypatch.setattr(appstore_submit, "api", fake)
    monkeypatch.setattr(appstore_submit, "SCREENSHOTS_DIR", big)
    monkeypatch.setattr(appstore_submit, "DUO_SCREENSHOTS_DIR", duo)

    # Act
    assert appstore_submit.screens("cle.p8", "1.0.0") == 0

    # Assert : anciennes captures (dont 09-musique du jeu Duo) retirées AVANT l'envoi, 10 + 10 envoyées, aperçus de
    # TOUS les types retirés, y compris celui posé par l'Asset Library ; capture et visuels créatifs placés : intacts
    deletes = [p for m, p in fake.calls if m == "DELETE"]
    assert deletes == ["/v1/appScreenshots/o1", "/v1/appScreenshots/o2", "/v1/appScreenshots/o3", "/v1/appPreviews/v1",
                       "/v1/appPreviews/v2", "/v1/appAssetLibraryPlacements/pv"]
    assert set(fake.placements) == {"pshot", "ph", "ps", "pe"}
    assert len(fake.shots["s67-new"]) == 10 and len(fake.shots["sduo-new"]) == 10
    uploads = [i for i, c in enumerate(fake.calls) if c == ("POST", "/v1/appScreenshots")]
    assert fake.calls.index(("DELETE", "/v1/appScreenshots/o1")) < uploads[0]
    assert uploads[9] < fake.calls.index(("DELETE", "/v1/appScreenshots/o2")) < uploads[10]


def test_check_lists_the_app_previews_by_type(monkeypatch, capsys):
    # Arrange
    fake = FakeAsc()
    monkeypatch.setattr(appstore_submit, "api", fake)

    # Act
    appstore_submit.details(appstore_submit.Asc("cle.p8"), "app")

    # Assert
    out = capsys.readouterr().out
    assert "aperçus vidéo IPHONE_67 : 1" in out and "01-tour-de-l-app-886x1920.mp4" in out
    assert "captures APP_IPHONE_DUO : 1" in out


# Les 10 écrans de la version 1.0 (docs/app-store/fiche-app-store.md) : ni jeu ni musique (03-jeux, 09-meninges retirées).
V1_SCREENSHOTS = ["01-evenements.png", "02-fiche.png", "03-ia.png", "04-inviter.png", "05-sondage.png", "06-billet.png",
                  "07-discussion-evenement.png", "08-discussion-groupe.png", "09-groupe.png", "10-pot-commun.png"]


def test_the_committed_store_screenshots_are_exact_rgb_copies_without_the_music_tab_capture():
    from PIL import Image
    pairs = (("docs/app-store/visuels/captures-6.9", "ios/appstore/screenshots", (1320, 2868)),
             ("docs/app-store/visuels/captures-duo", "ios/appstore/screenshots-duo", (1398, 2034)))
    for docs, store, size in pairs:
        files = sorted(p.name for p in (ROOT / docs).glob("*.png"))
        assert files == sorted(p.name for p in (ROOT / store).glob("*.png")) and 3 <= len(files) <= 10
        assert files == V1_SCREENSHOTS, files
        assert not any(word in name for name in files for word in ("musique", "jeux", "meninges"))
        for name in files:
            assert (ROOT / docs / name).read_bytes() == (ROOT / store / name).read_bytes(), name
            img = Image.open(ROOT / store / name)
            assert img.size == size and img.mode == "RGB", (name, img.size, img.mode)


def test_check_shows_everything_to_control_the_online_version_and_never_a_secret(monkeypatch, capsys):
    # Arrange
    fake = FakeAsc()
    monkeypatch.setattr(appstore_submit, "api", fake)

    # Act
    assert appstore_submit.check("cle.p8") == 0
    out = capsys.readouterr().out

    # Assert : lecture seule
    assert {m for m, _ in fake.calls} == {"GET"}
    # Version et build joint
    assert "version 1.0.0 : PREPARE_FOR_SUBMISSION" in out and "build 239 (VALID)" in out
    # Fiche fr-FR : longueurs comme App Store Connect les compte (octets), face au dépôt
    sub, promo = META["subtitle"], META["promotionalText"]
    assert f"sous-titre {sub!r} ({len(sub)} car., {len(sub.encode())} octets) (= dépôt)" in out
    assert f"texte promotionnel {promo!r} ({len(promo)} car., {len(promo.encode())} octets) (= dépôt)" in out
    assert f"description {len(META['description'])} car. (= dépôt)" in out
    assert f"mots-clés {META['keywords']!r} ({len(META['keywords'].encode())} octets) (= dépôt)" in out
    assert f"assistance {META['supportUrl']} (= dépôt)" in out and "marketing — (= dépôt)" in out
    assert f"confidentialité {META['privacyPolicyUrl']} (= dépôt)" in out
    # Catégories de l'appInfo : un écart se voit, avec la valeur attendue
    assert "primaryCategory : LIFESTYLE (= dépôt)" in out
    assert "secondaryCategory : ENTERTAINMENT (≠ dépôt : SOCIAL_NETWORKING)" in out
    # Déclaration d'âge : TOUS ses attributs, ceux du dépôt comme ceux qu'Apple seul renvoie
    for k in set(META["ageRating"]) | set(OLD_RATING):
        assert f"  âge {k} : " in out, k
    assert "âge profanityOrCrudeHumor : INFREQUENT_OR_MILD (≠ dépôt : INFREQUENT)" in out
    assert "âge sharedLocation : None (≠ dépôt : False)" in out and "âge kidsAgeBand : None\n" in out
    # Captures et aperçus par type, placements et visuels créatifs de l'Asset Library
    assert "captures APP_IPHONE_67 : 1" in out and "aperçus vidéo IPHONE_DUO : 1" in out
    assert f"PRODUCT_PAGE_HEADER_ASSET {GROUP} : 1" in out and f"APP_STORE_SEARCH_RESULTS_ASSET {GROUP} : 1" in out
    assert "img-head.png (3840 × 1646, PREPARE_FOR_SUBMISSION) : PRODUCT_PAGE_HEADER_ASSET" in out
    assert "img-loose.png (3840 × 1646, PREPARE_FOR_SUBMISSION) : sans placement" in out
    # Revue : notes en octets + retours, pièce jointe, compte de démo masqué
    size, breaks = len(NOTES.encode()), NOTES.count("\n")
    assert f"notes {size} octets + {breaks} retours = {size + breaks} (= dépôt)" in out
    assert "pièces jointes : guide-revue-apple.pdf (329 Ko, COMPLETE)" in out and "compte de démo oui (…99)" in out
    # Apple TV : demandée à part, aucune ici
    assert "- version tvOS : aucune" in out and any("filter[platform]=TV_OS" in p for _, p in fake.calls)
    for secret in ("+41 79 000 09 99", "135790", "+41 79 123 45 67", "Contactprenom", "Contactnom"):
        assert secret not in out, secret
    assert "contact support@vendrediparty.ch" in out  # l'adresse d'assistance attendue, publique, s'affiche


def test_check_says_when_apple_cannot_be_read_instead_of_showing_an_empty_state(monkeypatch, capsys):
    # Arrange : build, placements de la fiche, vidéos de la bibliothèque et placements d'un visuel illisibles
    fake = FakeAsc()
    fake.fail.update({("GET", "/v1/appStoreVersions/ver/build"): 500,
                      ("GET", "/v1/appStoreVersionLocalizations/loc/placements"): 403,
                      ("GET", "/v1/appAssetLibraries/lib/videos"): 403,
                      ("GET", "/v1/appAssetLibraryImages/img-head/placements"): 403})
    monkeypatch.setattr(appstore_submit, "api", fake)

    # Act
    assert appstore_submit.check("cle.p8") == 0
    out = capsys.readouterr().out

    # Assert : l'erreur, jamais « aucun » ni « sans placement » (l'admin nettoierait à la main d'après ces lignes)
    assert "build : HTTP 500" in out and "AUCUN build joint" not in out
    assert "placements : HTTP 403" in out and "visuels créatifs (videos) : HTTP 403" in out
    assert "img-head.png (3840 × 1646, PREPARE_FOR_SUBMISSION) : HTTP 403" in out


@pytest.mark.parametrize("fail, code", [
    ((("GET", "/v1/appStoreVersionLocalizations/loc/placements"), 403), 0),  # Asset Library illisible : captures envoyées
    ((("DELETE", "/v1/appAssetLibraryPlacements/pv"), 404), 0),  # déjà parti avec son jeu d'aperçus
    ((("DELETE", "/v1/appAssetLibraryPlacements/pv"), 409), 1),  # aperçu encore en ligne : le workflow doit le dire
])
def test_screens_only_fails_when_an_old_preview_stays(monkeypatch, tmp_path, fail, code):
    for i in range(1, 4):
        (tmp_path / f"{i:02d}-ecran.png").write_bytes(b"png")
    fake = FakeAsc()
    fake.fail[fail[0]] = fail[1]
    monkeypatch.setattr(appstore_submit, "api", fake)
    monkeypatch.setattr(appstore_submit, "SCREENSHOTS_DIR", tmp_path)
    monkeypatch.setattr(appstore_submit, "DUO_SCREENSHOTS_DIR", tmp_path / "aucun")
    assert appstore_submit.screens("cle.p8", "1.0.0") == code


def test_check_never_shows_a_personal_contact_email(monkeypatch, capsys):
    # Journaux du workflow d'un dépôt public : une autre adresse que celle de l'assistance reste masquée
    monkeypatch.setitem(REVIEW, "contactEmail", "prenom.nom@exemple.ch")
    monkeypatch.setattr(appstore_submit, "api", FakeAsc())
    appstore_submit.check("cle.p8")
    out = capsys.readouterr().out
    assert "prenom.nom@exemple.ch" not in out and "e-mail oui (…ch)" in out


def test_fill_sends_promotional_text_categories_and_the_whole_age_rating(monkeypatch):
    # Arrange
    fake = FakeAsc()
    monkeypatch.setattr(appstore_submit, "api", fake)

    # Act
    assert appstore_submit.fill("cle.p8", "1.0.0") == 0

    # Assert : catégories = relations de l'appInfo (doc « Modify an app info »), sans attributs
    bodies = {path: body for method, path, body in fake.sent if method == "PATCH"}
    assert bodies["/v1/appInfos/info"] == {"data": {"type": "appInfos", "id": "info", "relationships": {
        "primaryCategory": {"data": {"type": "appCategories", "id": "LIFESTYLE"}},
        "secondaryCategory": {"data": {"type": "appCategories", "id": "SOCIAL_NETWORKING"}}}}}
    assert bodies["/v1/ageRatingDeclarations/age"]["data"]["attributes"] == META["ageRating"]
    loc = bodies["/v1/appStoreVersionLocalizations/loc"]["data"]["attributes"]
    assert loc["promotionalText"] == META["promotionalText"] and loc["marketingUrl"] is None
    sent = json.dumps(fake.sent)
    assert "INFREQUENT_OR_MILD" not in sent and "demoAccountPassword" not in sent
    # Notes de la partie A et publication manuelle (checklist § 0), jamais le code de démo
    review = bodies["/v1/appStoreReviewDetails/rd"]["data"]["attributes"]
    assert review["notes"] == appstore_submit.NOTES_FILE.read_text().strip() and review["demoAccountRequired"] is True
    assert bodies["/v1/appStoreVersions/ver"]["data"]["attributes"] == {"releaseType": "MANUAL"}


def test_fill_tries_everything_and_fails_when_apple_refuses_a_patch(monkeypatch):
    # Arrange : Apple refuse la déclaration d'âge (un seul attribut refusé annule tout le PATCH)
    fake = FakeAsc()
    fake.fail[("PATCH", "/v1/ageRatingDeclarations/age")] = 409
    monkeypatch.setattr(appstore_submit, "api", fake)

    # Act / Assert : code 1 pour le workflow, et la suite est quand même envoyée
    assert appstore_submit.fill("cle.p8", "1.0.0") == 1
    patched = [p for m, p in fake.calls if m == "PATCH"]
    assert patched.index("/v1/ageRatingDeclarations/age") < patched.index("/v1/appStoreVersionLocalizations/loc")
    assert "/v1/appStoreReviewDetails/rd" in patched


def test_visuals_removes_only_the_creative_visuals_then_their_unused_library_assets(monkeypatch):
    # Arrange
    fake = FakeAsc()
    monkeypatch.setattr(appstore_submit, "api", fake)

    # Act : l'image d'un autre emplacement (carte d'événement) reste placée, donc code 1
    assert appstore_submit.visuals("cle.p8", "1.0.0") == 1

    # Assert : en-tête et résultats de recherche retirés de la fiche AVANT toute suppression dans la bibliothèque
    deletes = [p for m, p in fake.calls if m == "DELETE"]
    assert deletes[:2] == ["/v1/appAssetLibraryPlacements/ph", "/v1/appAssetLibraryPlacements/ps"]
    assert set(fake.placements) == {"pshot", "pv", "pe"}  # jamais une capture, un aperçu ni un autre emplacement
    assert set(fake.assets) == {"img-shot", "img-old", "img-event", "vid-tour"}  # visuels créatifs libres supprimés
    assert not any(p.endswith(("/img-shot", "/img-old", "/vid-tour")) for p in deletes)
    assert not any(m == "POST" for m, _ in fake.calls)


def test_visuals_never_creates_a_version(monkeypatch):
    fake = FakeAsc()
    monkeypatch.setattr(appstore_submit, "api", fake)
    with pytest.raises(SystemExit, match="introuvable"):
        appstore_submit.visuals("cle.p8", "2.0.0")
    assert {m for m, _ in fake.calls} == {"GET"}


# Déclaration d'âge selon la doc de l'API (AgeRatingDeclarationUpdateRequest.Data.Attributes, App Store Connect API
# 4.6.1, lue le 23.12.2026) : 13 fréquences et 13 oui / non, puis l'override.
AGE_LEVELS = ("alcoholTobaccoOrDrugUseOrReferences", "contests", "gamblingSimulated", "gunsOrOtherWeapons",
              "horrorOrFearThemes", "matureOrSuggestiveThemes", "medicalOrTreatmentInformation", "profanityOrCrudeHumor",
              "sexualContentGraphicAndNudity", "sexualContentOrNudity", "violenceCartoonOrFantasy", "violenceRealistic",
              "violenceRealisticProlongedGraphicOrSadistic")
AGE_FLAGS = ("advertising", "ageAssurance", "datingAndRelationships", "gambling", "healthOrWellnessTopics", "lootBox",
             "messagingAndChat", "parentalControls", "sharedLocation", "socialMedia", "socialMediaAgeRestricted",
             "unrestrictedWebAccess", "userGeneratedContent")


def test_metadata_declares_the_whole_current_age_rating_and_the_categories():
    rating = META["ageRating"]
    # Ni kidsAgeBand, ni réglages de la Corée, ni ageRatingOverride (déprécié) : rien d'autre que les réponses
    assert set(rating) == set(AGE_LEVELS) | set(AGE_FLAGS) | {"ageRatingOverrideV2"}
    assert all(rating[k] in ("NONE", "INFREQUENT", "FREQUENT") for k in AGE_LEVELS)  # *_OR_MILD : déprécié (API 4.1)
    assert all(isinstance(rating[k], bool) for k in AGE_FLAGS) and rating["ageRatingOverrideV2"] == "EIGHTEEN_PLUS"
    # Questions du 16.11.2026 et réseaux sociaux limités par l'âge : aucune position, aucune rencontre, pas d'API
    # Declared Age Range
    assert not rating["sharedLocation"] and not rating["datingAndRelationships"] and not rating["socialMediaAgeRestricted"]
    assert (META["primaryCategory"], META["secondaryCategory"]) == ("LIFESTYLE", "SOCIAL_NETWORKING")


def test_the_workflow_offers_the_visuals_mode():
    workflow = (ROOT / ".github/workflows/ios-appstore.yml").read_text(encoding="utf-8")
    assert "options: [check, fill, screens, visuals, attach, submit, cancel]" in workflow
    assert 'tools/appstore_submit.py visuals "$KEY_PATH" "$VERSION"' in workflow


def test_visuals_accepts_that_apple_keeps_a_visual_already_submitted_once(monkeypatch, capsys):
    """Essai réel du 23.12 : les placements partent, mais Apple refuse de supprimer de la bibliothèque un visuel déjà
    soumis (409 ASSET_PREVIOUSLY_SUBMITTED_FOR_REVIEW). Sans placement, il ne s'affiche nulle part : code 0."""
    # Arrange
    fake = FakeAsc()
    real = fake.__call__

    def call(key, method, path, body=None):
        if method == "DELETE" and path.startswith(("/v1/appAssetLibraryImages/", "/v1/appAssetLibraryVideos/")):
            fake.calls.append((method, path))
            return {"error": 409, "detail": '{"errors":[{"code":"STATE_ERROR.ASSET_PREVIOUSLY_SUBMITTED_FOR_REVIEW"}]}'}
        return real(key, method, path, body)
    monkeypatch.setattr(appstore_submit, "api", call)

    # Act
    code = appstore_submit.visuals("cle.p8", "1.0.0")

    # Assert
    out = capsys.readouterr().out
    assert code == 0 and "gardé par Apple (déjà soumis une fois), sans placement" in out


@pytest.mark.parametrize("build", ["216", "233", "240", "abc", ""])
def test_submit_refuses_any_build_from_before_the_1_0(monkeypatch, build):
    """Contrôle du 23.12 : les builds 201 à 233 (jeux, musique, bar) restent VALID chez Apple ; submit n'envoie que le
    build de main (au moins 241), avant tout appel à Apple."""
    called = []
    monkeypatch.setattr(appstore_submit, "api", lambda *a, **k: called.append(a) or {})
    with pytest.raises(SystemExit, match="refusé"):
        appstore_submit.submit("cle.p8", "1.0.0", build)
    assert not called

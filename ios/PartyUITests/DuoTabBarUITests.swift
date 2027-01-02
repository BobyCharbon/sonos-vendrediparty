import XCTest

/// iPhone Duo (simulateur « iPhone Duo », iOS 27.1+) : la barre d'onglets suit le système (verticale sur le côté de
/// l'écran extérieur) et un toucher passe toujours par la page (PartyTabs.select), qui allume l'onglet choisi.
/// Sur un autre iPhone, la même recette vérifie la barre du bas (rien n'a changé). Il faut le site chargé par l'app
/// (site de test en Debug, ou PARTY_BASE_URL) : ignoré sans TEST_RUNNER_PARTY_DUO_UI=1
/// (`xcodebuild test … -only-testing:PartyUITests/DuoTabBarUITests TEST_RUNNER_PARTY_DUO_UI=1`, plus
/// TEST_RUNNER_PARTY_DUO_VERTICAL=1 sur l'écran extérieur du Duo, où la barre doit être verticale).
final class DuoTabBarUITests: XCTestCase {
    override func setUpWithError() throws {
        continueAfterFailure = false
        try XCTSkipUnless(ProcessInfo.processInfo.environment["PARTY_DUO_UI"] == "1", "Recette Duo : site requis")
    }

    private func snapshot(_ app: XCUIApplication, _ name: String) {
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = name
        shot.lifetime = .keepAlways
        add(shot)
    }

    /// Version 1.0 (décision du 16.12) : ni Jeux ni Musique dans l'app ; la barre a Événements et l'onglet du compte
    /// (« Se connecter », ou Discussions et Réglages une fois connecté). Les deux premiers boutons servent de repères.
    private func accountTab(_ app: XCUIApplication) -> XCUIElement {
        app.buttons.matching(NSPredicate(format: "label IN {'Réglages', 'Se connecter'}")).firstMatch
    }

    func testTheTabBarFollowsTheSystemAndTouchesReachThePage() {
        let app = XCUIApplication()
        // Départ connu : l'onglet Événements (la page le retient dans vp_tab).
        app.launchEnvironment["PARTY_DEBUG_JS"] = "localStorage.setItem('vp_tab','events');"
        app.launch()
        // Barre du bas : élément « tab bar » ; barre verticale du système : rangée dans une « toolbar ».
        let events = app.buttons["Événements"]
        let account = accountTab(app)
        XCTAssertTrue(events.waitForExistence(timeout: 40), app.debugDescription)
        XCTAssertTrue(account.waitForExistence(timeout: 10), app.debugDescription)
        XCTAssertFalse(app.buttons["Jeux"].exists, "onglet Jeux dans l'app 1.0")
        XCTAssertFalse(app.buttons["Musique"].exists, "onglet Musique dans l'app 1.0")
        let screen = app.windows.firstMatch.frame
        if ProcessInfo.processInfo.environment["PARTY_DUO_VERTICAL"] == "1" {
            // Écran extérieur du Duo : boutons empilés dans la colonne de droite (sous la barre d'état).
            XCTAssertEqual(events.frame.midX, account.frame.midX, accuracy: 2)
            XCTAssertGreaterThan(account.frame.midY, events.frame.midY)
            XCTAssertGreaterThan(events.frame.minX, screen.width * 0.75, "barre verticale à droite attendue : \(events.frame)")
        } else {
            // Autres iPhone (et Duo ouvert en portrait) : la barre du bas, comme avant.
            XCTAssertTrue(app.tabBars.buttons["Événements"].exists)
            XCTAssertEqual(events.frame.midY, account.frame.midY, accuracy: 2)
            XCTAssertGreaterThan(events.frame.minY, screen.height * 0.8)
        }
        snapshot(app, "duo-1-depart")

        account.tap()
        let selected = NSPredicate(format: "isSelected == true")
        wait(for: [expectation(for: selected, evaluatedWith: account)], timeout: 10)
        snapshot(app, "duo-2-compte")

        events.tap()
        wait(for: [expectation(for: selected, evaluatedWith: events)], timeout: 10)
        XCTAssertFalse(account.isSelected)
    }

    /// « Retour » en haut de la barre verticale (comme Safari) quand la page a un écran derrière ; il le referme.
    func testBackSitsAtTheTopOfTheVerticalBarAndClosesThePageLayer() throws {
        try XCTSkipUnless(ProcessInfo.processInfo.environment["PARTY_DUO_VERTICAL"] == "1", "iPhone Duo seulement")
        let app = XCUIApplication()
        // Onglet Événements (page ; plus de Jeux dans l'app 1.0), puis une feuille de la page (pile Nav) s'ouvre : il y a
        // un écran derrière.
        app.launchEnvironment["PARTY_DEBUG_JS"] = """
        localStorage.setItem('vp_tab','events');
        addEventListener('load', function () { setTimeout(function () {
          document.getElementById('installSheet').classList.remove('hidden'); }, 1500); });
        """
        app.launch()
        let back = app.buttons["duo-back"]
        XCTAssertTrue(back.waitForExistence(timeout: 40), app.debugDescription)
        let events = app.buttons["Événements"]
        XCTAssertEqual(back.frame.midX, events.frame.midX, accuracy: 4, "Retour dans la barre verticale : \(back.frame)")
        XCTAssertLessThan(back.frame.midY, events.frame.midY, "Retour au-dessus des onglets")
        snapshot(app, "duo-4-retour")
        back.tap()
        wait(for: [expectation(for: NSPredicate(format: "exists == false"), evaluatedWith: back)], timeout: 10)
        snapshot(app, "duo-5-apres-retour")
    }

    /// Réglages natifs › Notifications : iOS pose le « ‹ » de la pile en haut de la colonne de la barre verticale, sous
    /// la barre d'onglets du système ; il doit ramener aux Réglages (retour de l'admin, 19.11 : il ne faisait rien).
    func testSettingsBackInTheVerticalBarClosesTheSubPage() throws {
        try XCTSkipUnless(ProcessInfo.processInfo.environment["PARTY_DUO_VERTICAL"] == "1", "iPhone Duo seulement")
        let app = XCUIApplication()
        app.launch()
        // Onglet Réglages, nommé « Se connecter » sans compte (barre verticale : rangée d'une « toolbar »).
        let settings = app.toolbars.buttons.matching(NSPredicate(format: "label IN {'Réglages', 'Se connecter'}")).firstMatch
        XCTAssertTrue(settings.waitForExistence(timeout: 40), app.debugDescription)
        settings.tap()
        let notifications = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Notifications'")).firstMatch
        XCTAssertTrue(notifications.waitForExistence(timeout: 15), app.debugDescription)
        notifications.tap()
        // Dans la colonne, le « ‹ » de la pile n'est plus dans sa barre de navigation : bouton « BackButton ».
        let back = app.buttons["BackButton"]
        XCTAssertTrue(back.waitForExistence(timeout: 10), app.debugDescription)
        XCTAssertGreaterThan(back.frame.minX, app.windows.firstMatch.frame.width * 0.75, "« ‹ » dans la colonne : \(back.frame)")
        snapshot(app, "duo-6-notifications")
        back.tap()
        wait(for: [expectation(for: NSPredicate(format: "exists == false"), evaluatedWith: back)], timeout: 10)
        XCTAssertTrue(notifications.waitForExistence(timeout: 5), "Retour aux Réglages attendu")
        snapshot(app, "duo-7-retour-reglages")
    }

    /// Écrans natifs (Discussions, Réglages ; la Musique n'est plus dans l'app 1.0) sur l'écran extérieur du Duo : rien sous
    /// la colonne de la barre d'état ni sous la barre verticale (recette du 19.11 : « Entrer » et la fin de la consigne de
    /// l'écran natif de la Musique passaient dessous). Ici, Réglages sans compte : la ligne « Se connecter » et ses lignes.
    func testNativeScreensStayLeftOfTheStatusColumn() throws {
        try XCTSkipUnless(ProcessInfo.processInfo.environment["PARTY_DUO_VERTICAL"] == "1", "iPhone Duo seulement")
        let app = XCUIApplication()
        app.launchEnvironment["PARTY_DEBUG_JS"] = "localStorage.setItem('vp_tab','events');"
        app.launch()
        let account = accountTab(app)
        XCTAssertTrue(account.waitForExistence(timeout: 40), app.debugDescription)
        account.tap()
        let signIn = app.descendants(matching: .any).matching(NSPredicate(format: "label BEGINSWITH 'Se connecter, '")).firstMatch
        let notifications = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Notifications'")).firstMatch
        XCTAssertTrue(signIn.waitForExistence(timeout: 30) || notifications.waitForExistence(timeout: 5),
                      "Réglages (écran natif)\n\(app.debugDescription)")
        sleep(2)
        snapshot(app, "duo-6-reglages")
        // La colonne de droite (heure, réseau, barre d'onglets) commence au bord gauche des boutons d'onglets.
        let column = account.frame.minX
        for row in [signIn, notifications] where row.exists {
            XCTAssertLessThanOrEqual(row.frame.maxX, column, "« \(row.label) » sous la colonne de droite : \(row.frame) / \(column)")
        }
    }

    /// Onglet Événements (module web dans le cadre de la page), compte connecté : l'accueil prend toute la largeur jusqu'à
    /// la colonne de droite (retour de l'admin du 19.11 sur son Duo plié : ~64 % de la largeur, « Événements » coupé en
    /// trois lignes, filtres coupés, « + Proposer » sur la liste). Session de test : TEST_RUNNER_PARTY_DUO_SESSION.
    func testTheEventsHomeUsesTheWholeWidthUpToTheColumn() throws {
        try XCTSkipUnless(ProcessInfo.processInfo.environment["PARTY_DUO_VERTICAL"] == "1", "iPhone Duo seulement")
        let session = try XCTUnwrap(ProcessInfo.processInfo.environment["PARTY_DUO_SESSION"], "session de test (TEST_RUNNER_PARTY_DUO_SESSION)")
        let app = XCUIApplication()
        app.launchEnvironment["PARTY_DEBUG_JS"] = "localStorage.setItem('sb-ewromqfsmcqsthftyhzm-auth-token', \(session));"
            + "localStorage.setItem('vp_tab','events');localStorage.setItem('vp_install_dismissed','1');"
        app.launch()
        let title = app.webViews.staticTexts["Événements"].firstMatch
        let bell = app.webViews.buttons["home-bell"].exists ? app.webViews.buttons["home-bell"]
            : app.webViews.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Activité' OR label BEGINSWITH 'Notifications'")).firstMatch
        XCTAssertTrue(title.waitForExistence(timeout: 60), app.debugDescription)
        let propose = app.webViews.buttons["Proposer un événement"]
        XCTAssertTrue(propose.waitForExistence(timeout: 30), "« + Proposer »")
        sleep(3)
        snapshot(app, "duo-7-evenements")
        let column = app.buttons["Événements"].frame.minX  // bord gauche de la barre verticale (plus de Musique en 1.0)
        // Une seule ligne pour « Événements » (coupé en trois avant : ~90 pt de haut).
        XCTAssertLessThan(title.frame.height, 64, "titre « Événements » sur plusieurs lignes : \(title.frame)")
        // Le contenu va jusqu'à la colonne (marge de la page comprise), « + Proposer » reste dans le contenu.
        if bell.exists { XCTAssertGreaterThan(bell.frame.maxX, column - 60, "en-tête arrêté loin de la colonne : \(bell.frame) / \(column)") }
        XCTAssertLessThanOrEqual(propose.frame.maxX, column, "« + Proposer » sous la colonne : \(propose.frame)")
    }

    /// Pont du pli : la page reçoit la posture (événement « party-fold », `<html data-posture>`). Duo fermé : « closed ».
    func testThePageKnowsThePosture() throws {
        try XCTSkipUnless(ProcessInfo.processInfo.environment["PARTY_DUO_VERTICAL"] == "1", "iPhone Duo seulement")
        let app = XCUIApplication()
        // Sonde de test : un bouton lisible par XCUITest recopie ce que la page a reçu.
        app.launchEnvironment["PARTY_DEBUG_JS"] = """
        window.addEventListener('party-fold', function (e) {
          var b = document.getElementById('fold-probe') || document.createElement('button');
          b.id = 'fold-probe'; b.style.cssText = 'position:fixed;top:120px;left:20px;z-index:99999';
          b.textContent = 'posture ' + e.detail.posture + ' ' + document.documentElement.getAttribute('data-posture');
          (document.body || document.documentElement).appendChild(b);
        });
        """
        app.launch()
        XCTAssertTrue(app.buttons["posture closed closed"].waitForExistence(timeout: 40), app.debugDescription)
        snapshot(app, "duo-3-posture")
    }

    /// Connexion (28.11) : sur Réglages, l'onglet Discussions apparaît (compte connecté, nouvelle liste d'onglets). La barre
    /// garde Réglages sélectionné et un toucher sur Événements l'ouvre.
    func testTheBarFollowsThePageWhenATabAppearsOnSettings() {
        let app = XCUIApplication()
        // Départ : Événements. 6 s après le chargement, la page montre l'onglet Discussions, comme après la connexion.
        app.launchEnvironment["PARTY_DEBUG_JS"] = """
        localStorage.setItem('vp_tab','events');localStorage.setItem('vp_install_dismissed','1');
        addEventListener('load', function () { setTimeout(function () {
          document.querySelector('#tabs [data-tab="chats"]').classList.remove('hidden'); }, 6000); });
        """
        app.launch()
        let bar = ProcessInfo.processInfo.environment["PARTY_DUO_VERTICAL"] == "1" ? app.toolbars : app.tabBars
        let settings = bar.buttons.matching(NSPredicate(format: "label IN {'Réglages', 'Se connecter'}")).firstMatch
        let events = bar.buttons["Événements"]
        XCTAssertTrue(settings.waitForExistence(timeout: 40), app.debugDescription)
        settings.tap()
        let selected = NSPredicate(format: "isSelected == true")
        wait(for: [expectation(for: selected, evaluatedWith: settings)], timeout: 10)
        XCTAssertTrue(bar.buttons["Discussions"].waitForExistence(timeout: 20), app.debugDescription)
        sleep(2)
        snapshot(app, "duo-8-onglet-ajoute")
        XCTAssertTrue(settings.isSelected, "Réglages affiché : la barre doit le garder sélectionné\n\(app.debugDescription)")
        XCTAssertFalse(events.isSelected, "Événements sélectionné alors que la page montre Réglages")
        events.tap()
        wait(for: [expectation(for: selected, evaluatedWith: events)], timeout: 10)
        XCTAssertFalse(settings.isSelected)
    }

    /// Vraie connexion par SMS (Release E2E_HOOKS + serveur local + base de TEST, numéro de test à code fixe :
    /// TEST_RUNNER_PARTY_DUO_PHONE / TEST_RUNNER_PARTY_DUO_CODE). Retour du 28.11 : après la connexion par Réglages, l'onglet
    /// Événements (sélectionné) montrait la page Réglages du module pour un compte pas encore actif (profil incomplet).
    func testAfterSignInTheBarShowsSettingsAndEventsOpens() throws {
        let env = ProcessInfo.processInfo.environment
        guard let phone = env["PARTY_DUO_PHONE"], let code = env["PARTY_DUO_CODE"] else {
            throw XCTSkip("Recette réelle : TEST_RUNNER_PARTY_DUO_PHONE et TEST_RUNNER_PARTY_DUO_CODE")
        }
        let app = XCUIApplication()
        app.launchEnvironment["PARTY_DEBUG_JS"] = "localStorage.setItem('vp_install_dismissed','1');"
        app.launch()
        let bar = env["PARTY_DUO_VERTICAL"] == "1" ? app.toolbars : app.tabBars
        let settings = bar.buttons.matching(NSPredicate(format: "label IN {'Réglages', 'Se connecter'}")).firstMatch
        let events = bar.buttons["Événements"]
        XCTAssertTrue(settings.waitForExistence(timeout: 40), app.debugDescription)
        settings.tap()
        let signIn = app.staticTexts["Se connecter"].firstMatch
        XCTAssertTrue(signIn.waitForExistence(timeout: 15), app.debugDescription)
        signIn.tap()
        let field = app.textFields["login-phone"]
        XCTAssertTrue(field.waitForExistence(timeout: 10), "champ du numéro")
        field.tap()
        app.typeText(phone)
        app.buttons["login-send"].tap()
        let codeField = app.textFields["login-code"]
        XCTAssertTrue(codeField.waitForExistence(timeout: 20), "champ du code")
        codeField.tap()
        app.typeText(code)
        XCTAssertTrue(bar.buttons["Réglages"].waitForExistence(timeout: 30), "connecté : onglet « Réglages »")
        // Aussitôt, comme une personne (et la recette des captures) : le module Événements se recharge encore.
        snapshot(app, "duo-9-apres-connexion")
        let selected = NSPredicate(format: "isSelected == true")
        XCTAssertTrue(bar.buttons["Réglages"].isSelected, "Réglages affiché : la barre doit le garder sélectionné\n\(app.debugDescription)")
        XCTAssertFalse(events.isSelected, "Événements sélectionné alors que la page montre Réglages")
        events.tap()
        wait(for: [expectation(for: selected, evaluatedWith: events)], timeout: 10)
        // Onglet Événements : jamais la page Réglages du module dans son cadre (elle y restait, profil incomplet ou
        // Événements fermés au compte), ni après un second toucher sur l'onglet.
        let moduleSettings = app.webViews.staticTexts["Réglages"]
        let gone = NSPredicate(format: "exists == false")
        sleep(6)
        snapshot(app, "duo-10-evenements")
        let firstTap = !moduleSettings.exists
        events.tap()
        sleep(8)
        snapshot(app, "duo-11-evenements-retouche")
        XCTAssertTrue(firstTap, "Événements : la page Réglages du module est restée dans le cadre")
        wait(for: [expectation(for: gone, evaluatedWith: moduleSettings)], timeout: 5)
    }

    /// Parcours de l'examinateur (captures du 28.11, 6,9") : app neuve, compte ACTIF, connexion par Réglages, puis un autre
    /// onglet (Jeux à l'époque ; Discussions dans l'app 1.0, qui n'a plus de Jeux), puis Événements : l'onglet montrait
    /// encore la page Réglages du module, même 90 s plus tard. Il montre la liste.
    /// TEST_RUNNER_PARTY_DUO_PHONE / _CODE (numéro de test d'un compte actif), TEST_RUNNER_PARTY_DUO_EXPECT (titre
    /// d'un événement que ce compte voit, facultatif).
    func testAfterSignInThenGamesTheEventsTabShowsTheList() throws {
        let env = ProcessInfo.processInfo.environment
        guard let phone = env["PARTY_DUO_PHONE"], let code = env["PARTY_DUO_CODE"] else {
            throw XCTSkip("Recette réelle : TEST_RUNNER_PARTY_DUO_PHONE et TEST_RUNNER_PARTY_DUO_CODE")
        }
        let app = XCUIApplication()
        app.launchEnvironment["PARTY_DEBUG_JS"] = "localStorage.setItem('vp_install_dismissed','1');"
        app.launch()
        let bar = env["PARTY_DUO_VERTICAL"] == "1" ? app.toolbars : app.tabBars
        let settings = bar.buttons.matching(NSPredicate(format: "label IN {'Réglages', 'Se connecter'}")).firstMatch
        XCTAssertTrue(settings.waitForExistence(timeout: 40), app.debugDescription)
        settings.tap()
        let entry = app.descendants(matching: .any).matching(NSPredicate(format: "label BEGINSWITH 'Se connecter, '")).firstMatch
        let row = entry.waitForExistence(timeout: 20) ? entry : app.cells.staticTexts["Se connecter"].firstMatch
        XCTAssertTrue(row.exists, app.debugDescription)
        row.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
        let field = app.textFields["login-phone"]
        XCTAssertTrue(field.waitForExistence(timeout: 10), "champ du numéro")
        field.tap()
        app.typeText(phone)
        app.buttons["login-send"].tap()
        let codeField = app.textFields["login-code"]
        XCTAssertTrue(codeField.waitForExistence(timeout: 20), "champ du code")
        codeField.tap()
        app.typeText(code)
        XCTAssertTrue(bar.buttons["Réglages"].waitForExistence(timeout: 30), "connecté : onglet « Réglages »")
        // Pause après la connexion et dans l'autre onglet (TEST_RUNNER_PARTY_DUO_PAUSE, secondes ; 0 par défaut : le module
        // se recharge encore, comme le test des captures qui touchait aussitôt).
        let pause = UInt32(env["PARTY_DUO_PAUSE"] ?? "0") ?? 0
        sleep(pause)
        XCTAssertFalse(bar.buttons["Jeux"].exists, "onglet Jeux dans l'app 1.0")
        XCTAssertTrue(bar.buttons["Discussions"].waitForExistence(timeout: 20), "connecté : onglet Discussions")
        bar.buttons["Discussions"].tap()
        sleep(pause)
        snapshot(app, "examinateur-1-discussions")
        bar.buttons["Événements"].tap()
        let moduleSettings = app.webViews.staticTexts["Réglages"]
        sleep(12)
        snapshot(app, "examinateur-2-evenements")
        XCTAssertFalse(moduleSettings.exists, "Événements : la page Réglages du module est restée dans le cadre\n\(app.debugDescription)")
        if let title = env["PARTY_DUO_EXPECT"] {
            let card = app.descendants(matching: .any).matching(NSPredicate(format: "label BEGINSWITH %@", title)).firstMatch
            XCTAssertTrue(card.waitForExistence(timeout: 60), "liste des événements\n\(app.debugDescription)")
        }
        snapshot(app, "examinateur-3-liste")
    }

    /// Recette du 28.11 (données de tools/appstore_visuels/demo_data.py, compte déjà connecté) : billet et « Signaler »
    /// hors de la barre verticale du Duo ; Discussions (bas de la liste sous « Nouveau message », invite de la recherche) ;
    /// discussion d'un événement (invite du champ, marge sous l'annonce épinglée). Captures jointes au résultat.
    func testDemoSheetsAndChatsOnTheOuterScreen() throws {
        let env = ProcessInfo.processInfo.environment
        guard env["PARTY_DUO_DEMO"] == "1" else { throw XCTSkip("Recette : TEST_RUNNER_PARTY_DUO_DEMO=1") }
        continueAfterFailure = true
        let app = XCUIApplication()
        app.launchEnvironment["PARTY_DEBUG_JS"] = "localStorage.setItem('vp_install_dismissed','1');"
        app.launch()
        let bar = env["PARTY_DUO_VERTICAL"] == "1" ? app.toolbars : app.tabBars
        let any = { (p: String) in app.descendants(matching: .any).matching(NSPredicate(format: p)).firstMatch }
        XCTAssertTrue(bar.buttons["Événements"].waitForExistence(timeout: 40))
        bar.buttons["Événements"].tap()
        let raclette = any("label BEGINSWITH 'Raclette chez Inès'")
        XCTAssertTrue(raclette.waitForExistence(timeout: 60), "liste")
        raclette.tap()
        let show = app.buttons["Afficher ton billet à montrer à l’entrée"]
        XCTAssertTrue(show.waitForExistence(timeout: 40), "billet sur la fiche\n\(app.debugDescription)")
        show.tap()
        sleep(3)
        snapshot(app, "lot23-billet")
        let barLeft = bar.buttons["Événements"].frame.minX  // bord gauche de la barre verticale (plus de Jeux en 1.0)
        for label in ["Fermer", "Nouveau QR (l’ancien ne marchera plus)", "Fermer la fenêtre"] {
            let b = app.buttons[label].firstMatch
            if b.exists { XCTAssertLessThanOrEqual(b.frame.maxX, barLeft, "« \(label) » sous la barre verticale") }
        }
        app.buttons["Fermer"].firstMatch.tap()
        sleep(1)
        let report = app.buttons["Signaler cet événement"]
        for _ in 0..<8 where !report.isHittable { app.swipeUp(velocity: .slow) }
        if report.exists {
            report.tap()
            sleep(2)
            snapshot(app, "lot23-signaler")
            let close = app.buttons["Fermer la fenêtre"].firstMatch
            if close.exists {
                XCTAssertLessThanOrEqual(close.frame.maxX, barLeft, "✕ de « Signaler » sous la barre verticale")
                close.tap()
            }
        }
        bar.buttons["Discussions"].tap()
        sleep(4)
        snapshot(app, "lot23-discussions")
        for _ in 0..<6 { app.swipeUp() }
        sleep(2)
        snapshot(app, "lot23-discussions-bas")
        for _ in 0..<6 { app.swipeDown() }
        let party = any("label BEGINSWITH 'Anniversaire de'")
        if party.waitForExistence(timeout: 10) {
            party.tap()
            sleep(4)
            snapshot(app, "lot23-discussion-evenement")
            app.swipeDown(velocity: .slow)
            sleep(1)
            snapshot(app, "lot23-discussion-evenement-remonte")
        }
    }
}

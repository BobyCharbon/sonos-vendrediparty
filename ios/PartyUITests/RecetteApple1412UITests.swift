import XCTest

/// Recette RÉELLE avant le renvoi à Apple (15.12.2026, refus 1.4.3), point 3 : Pot commun dans l'app App Store, configuration
/// Release, serveur Party local de develop branché sur la base de TEST, drapeaux de la prod. Données préparées par
/// tests/supabase_live/recette_apple_1412_pot.py (pot « Pot recette 1512 » : une dépense de Vera, une de Victor = l'iPhone,
/// ajouté par la base ; CGU de Victor retirées). Chaque écran est photographié avec son arbre d'accessibilité dans RECETTE_DIR ;
/// un « Payer » à l'écran fait échouer le test.
///   TEST_RUNNER_RECETTE_DIR=… TEST_RUNNER_RECETTE_PHONE=0790000105 xcodebuild test-without-building … (build Release,
///   ENABLE_TESTABILITY=YES PARTY_SWIFT_CONDITIONS=E2E_HOOKS PARTY_BASE_URL=http://127.0.0.1:<port>)
///   -only-testing:PartyUITests/RecetteApple1412UITests
final class RecetteApple1412UITests: XCTestCase {
    private let env = ProcessInfo.processInfo.environment
    private var dir: URL!
    private var app: XCUIApplication!
    private var step = 0

    override func setUpWithError() throws {
        guard let path = env["RECETTE_DIR"], env["RECETTE_PHONE"] != nil else { throw XCTSkip("Recette à la demande (RECETTE_DIR, RECETTE_PHONE)") }
        dir = URL(fileURLWithPath: path)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        continueAfterFailure = true
        addUIInterruptionMonitor(withDescription: "Alertes d'iOS") { alert in
            for label in ["Autoriser", "Allow", "OK", "Ne pas autoriser"] where alert.buttons[label].exists {
                alert.buttons[label].tap()
                return true
            }
            return false
        }
    }

    private func record(_ name: String) {
        step += 1
        let base = String(format: "ios-%02d-%@", step, name)
        sleep(1)
        try? app.screenshot().pngRepresentation.write(to: dir.appendingPathComponent("\(base).png"))
        let tree = app.debugDescription
        try? tree.write(to: dir.appendingPathComponent("\(base).txt"), atomically: true, encoding: .utf8)
        // « Rembourser », jamais « Payer » (Apple 3.1.3(e)) : libellés et valeurs seulement, pas les identifiants.
        for line in tree.split(separator: "\n") where line.range(of: #"(label|value): '[^']*\bPayer\b"#, options: .regularExpression) != nil {
            XCTFail("\(base) : « Payer » dans \(line.trimmingCharacters(in: .whitespaces))")
        }
    }

    private func tab(_ label: String) -> XCUIElement {
        app.tabBars.buttons[label].exists ? app.tabBars.buttons[label]
            : app.buttons.matching(NSPredicate(format: "label == %@", label)).firstMatch
    }

    private func signIn(_ phone: String) {
        let settings = app.buttons.matching(NSPredicate(format: "label IN {'Réglages', 'Se connecter'}")).firstMatch
        XCTAssertTrue(settings.waitForExistence(timeout: 240), "onglet Réglages / Se connecter")  // 1er lancement lent sur un simulateur neuf
        settings.tap()
        sleep(3)
        record("avant-connexion")
        // Même ligne que ParcoursExaminateurUITests.openSignInRow (libellé combiné « Se connecter, Avec ton numéro… »).
        let field = app.textFields["login-phone"]
        for _ in 0..<3 where !field.exists {
            let entry = app.descendants(matching: .any).matching(NSPredicate(format: "label BEGINSWITH 'Se connecter, '")).firstMatch
            let row = entry.waitForExistence(timeout: 20) ? entry : app.cells.staticTexts["Se connecter"].firstMatch
            if row.exists { row.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap() }
            if field.waitForExistence(timeout: 20) { break }
            record("ligne-se-connecter-introuvable")
            settings.tap()
        }
        guard field.waitForExistence(timeout: 10) else { return XCTFail("champ du numéro") }
        field.tap()
        app.typeText(phone)
        app.sendLoginCode()
        let code = app.textFields["login-code"]
        XCTAssertTrue(code.waitForExistence(timeout: 30), "champ du code")
        code.tap()
        app.typeText("123456")
        sleep(6)
        record("connecte")
    }

    /// Une ligne de dépense (bouton dont le libellé contient son titre).
    private func expense(_ title: String) -> XCUIElement {
        app.buttons.matching(NSPredicate(format: "label CONTAINS %@", title)).firstMatch
    }

    func testPotCommun() {
        app = XCUIApplication()
        app.launchEnvironment["PARTY_DEBUG_JS"] = "localStorage.setItem('vp_install_dismissed','1');"
        app.launch()
        signIn(env["RECETTE_PHONE"]!)
        let pot = env["RECETTE_POT"] ?? "Pot recette 1512"
        let other = env["RECETTE_OTHER"] ?? "Courses de Vera"
        let mine = env["RECETTE_MINE"] ?? "Essence de Victor"

        // Réglages › Pot commun › le pot.
        tab("Réglages").tap()
        sleep(2)
        let row = app.staticTexts["Pot commun"].firstMatch
        for _ in 0..<8 where !(row.exists && row.isHittable) { app.swipeUp(velocity: .slow) }
        XCTAssertTrue(row.exists, "Réglages › Pot commun")
        row.tap()
        sleep(4)
        record("pot-commun-liste")
        let potRow = app.staticTexts[pot].firstMatch
        XCTAssertTrue(potRow.waitForExistence(timeout: 20), "pot « \(pot) »")
        potRow.tap()
        sleep(4)
        record("pot")

        // Dépense d'un autre : « Signaler » (menu de l'appui long ET fiche) ; la mienne : jamais.
        let theirs = expense(other)
        XCTAssertTrue(theirs.waitForExistence(timeout: 15), "dépense « \(other) »")
        theirs.press(forDuration: 1.2)
        sleep(1)
        let menuReport = app.buttons["Signaler la dépense"].firstMatch
        XCTAssertTrue(menuReport.waitForExistence(timeout: 5), "« Signaler la dépense » sur la dépense d'un autre")
        record("appui-long-depense-autre")
        app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.08)).tap()  // referme le menu
        sleep(1)
        theirs.tap()
        sleep(2)
        XCTAssertTrue(app.buttons["tc-report-expense"].waitForExistence(timeout: 8), "« Signaler cette dépense » dans sa fiche")
        record("fiche-depense-autre")
        app.buttons["Annuler"].firstMatch.tap()
        sleep(2)
        let own = expense(mine)
        XCTAssertTrue(own.waitForExistence(timeout: 10), "dépense « \(mine) »")
        own.press(forDuration: 1.2)
        sleep(1)
        XCTAssertFalse(app.buttons["Signaler la dépense"].exists, "« Signaler la dépense » sur MA dépense")
        record("appui-long-ma-depense")
        app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.08)).tap()
        sleep(1)
        own.tap()
        sleep(2)
        XCTAssertFalse(app.buttons["tc-report-expense"].exists, "« Signaler cette dépense » dans MA fiche")
        record("fiche-ma-depense")
        app.buttons["Annuler"].firstMatch.tap()
        sleep(2)

        // Première dépense de Victor (CGU retirées) : la feuille des conditions s'ouvre avant l'enregistrement.
        app.buttons["tc-add"].tap()
        sleep(2)
        let amount = app.textFields["tc-amount"]
        if amount.waitForExistence(timeout: 8) { amount.tap(); app.typeText("12") }
        app.textFields["tc-title"].tap()
        app.typeText("Glaces")
        record("nouvelle-depense")
        app.buttons["tc-save"].tap()
        let accept = app.buttons["terms-accept"]
        XCTAssertTrue(accept.waitForExistence(timeout: 15), "conditions demandées avant la première dépense")
        record("cgu-avant-premiere-depense")
        for _ in 0..<4 where !accept.isHittable { app.swipeUp(velocity: .slow) }
        accept.tap()
        sleep(5)
        record("apres-cgu")
        XCTAssertTrue(expense("Glaces").waitForExistence(timeout: 15), "dépense enregistrée après les conditions")
        // Recette du 15.12 : l'éditeur revenait VIDE après « J'accepte » (dépense perdue) ; on le referme pour la suite.
        if app.buttons["tc-save"].exists {
            record("editeur-apres-cgu")
            app.buttons["Annuler"].firstMatch.tap()
            sleep(2)
        }

        // Soldes : « Rembourser » (jamais « Payer ») ; Vera a créé le pot : ses moyens de paiement sont montrés.
        app.buttons["Soldes"].firstMatch.tap()
        sleep(2)
        record("soldes")
        let pay = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Rembourser'")).firstMatch
        for _ in 0..<4 where !(pay.exists && pay.isHittable) { app.swipeUp(velocity: .slow) }
        XCTAssertTrue(pay.exists, "bouton « Rembourser »")
        pay.tap()
        sleep(2)
        record("rembourser")
        if app.buttons["Fermer"].exists { app.buttons["Fermer"].tap() }
        sleep(1)

        // Mes moyens de paiement : cachés tant que je ne touche pas « Montrer mes moyens de paiement dans ce pot ».
        app.buttons["tc-menu"].tap()
        sleep(1)
        app.buttons["Membres"].firstMatch.tap()
        sleep(2)
        let toggle = app.switches["tc-show-payment"]
        for _ in 0..<4 where !(toggle.exists && toggle.isHittable) { app.swipeUp(velocity: .slow) }
        XCTAssertTrue(toggle.exists, "« Montrer mes moyens de paiement dans ce pot »")
        XCTAssertEqual(toggle.value as? String, "0", "éteint au départ (ajouté par la base)")
        record("membres-moyens-caches")
        if toggle.switches.firstMatch.exists { toggle.switches.firstMatch.tap() } else { toggle.tap() }
        sleep(3)
        XCTAssertEqual(toggle.value as? String, "1", "allumé par mon geste")
        record("membres-moyens-montres")
    }
}

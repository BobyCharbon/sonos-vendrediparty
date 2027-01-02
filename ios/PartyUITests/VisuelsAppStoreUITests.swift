import XCTest

/// Captures brutes des visuels App Store de la version 1.0 (tools/appstore_visuels, docs/app-store/visuels/README.md) :
/// simulateur 6,9" (1320 × 2868) ou iPhone Duo, configuration Release, serveur Party local branché sur la base de TEST,
/// données de démonstration de tools/appstore_visuels/demo_data.py (spectatrice « Léa », numéro de test à code fixe).
/// Rien ne s'exécute sans VISUELS_DIR.
///   TEST_RUNNER_VISUELS_DIR=… TEST_RUNNER_VISUELS_JS=… TEST_RUNNER_VISUELS_SERVER=http://127.0.0.1:<port>
///   xcodebuild test -configuration Release ENABLE_TESTABILITY=YES PARTY_SWIFT_CONDITIONS=E2E_HOOKS
///   PARTY_BASE_URL=http://127.0.0.1:<port> -only-testing:PartyUITests/VisuelsAppStoreUITests
final class VisuelsAppStoreUITests: XCTestCase {
    private let env = ProcessInfo.processInfo.environment
    private var dir: URL!
    private var app: XCUIApplication!
    /// Barre d'onglets de l'app 1.0 (manifeste docs/app-store/manifeste-v1.md) : ni Jeux ni Musique.
    private let tabs = ["Événements", "Discussions", "Réglages"]

    override func setUpWithError() throws {
        guard let path = env["VISUELS_DIR"] else { throw XCTSkip("Captures à la demande (VISUELS_DIR)") }
        dir = URL(fileURLWithPath: path)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        continueAfterFailure = true
        addUIInterruptionMonitor(withDescription: "Alertes d'iOS") { alert in
            // Notifications (« Refuser » / « Autoriser ») : acceptées, comme dans allowNotifications.
            for label in ["Ne pas autoriser", "Don’t Allow", "Plus tard", "OK", "Autoriser", "Allow"] where alert.buttons[label].exists {
                alert.buttons[label].tap()
                return true
            }
            return false
        }
    }

    /// Capture de tout l'écran (barre d'état comprise, réglée par `simctl status_bar`).
    /// L'arbre d'accessibilité est écrit à côté (`.txt`) : on y cherche jeux, musique, boissons… en plus de l'œil.
    /// La barre d'onglets n'a que les 3 onglets de la 1.0 : barre du bas (exactement eux, dans l'ordre) ou barre verticale
    /// de l'écran extérieur de l'iPhone Duo (eux, avec le « Retour » éventuel), jamais Jeux ni Musique.
    private func shot(_ name: String, wait: UInt32 = 2) {
        sleep(wait)
        // Demande d'iOS arrivée en retard (notifications, simulateur chargé) : jamais sur une capture.
        let alert = XCUIApplication(bundleIdentifier: "com.apple.springboard").alerts.firstMatch
        if alert.exists {
            let allow = alert.buttons.matching(NSPredicate(format: "label IN %@", ["Autoriser", "Allow"])).firstMatch
            if allow.exists { allow.tap() } else { alert.buttons.firstMatch.tap() }
            sleep(3)
        }
        try? XCUIScreen.main.screenshot().pngRepresentation.write(to: dir.appendingPathComponent("\(name).png"))
        try? app.debugDescription.write(to: dir.appendingPathComponent("\(name).txt"), atomically: true, encoding: .utf8)
        for bar in [app.tabBars, app.toolbars] {
            for gone in ["Jeux", "Musique"] { XCTAssertFalse(bar.buttons[gone].exists, "onglet \(gone) sur \(name)") }
        }
        // Page plein écran sans barre (page d'un groupe) : rien à compter.
        let bottom = app.tabBars.firstMatch
        if bottom.exists {
            XCTAssertEqual(bottom.buttons.allElementsBoundByIndex.map(\.label), tabs, "onglets sur \(name)")
        } else if app.toolbars.buttons["Événements"].exists {
            for t in tabs { XCTAssertTrue(app.toolbars.buttons[t].exists, "onglet \(t) sur \(name)") }
        }
        for bar in [app.tabBars, app.toolbars] {
            // Pastille de l'onglet Événements : celle des données (demo_data.py quiet), jamais réécrite par la page.
            let events = bar.buttons["Événements"]
            // « Créer avec l'IA » est une feuille par-dessus la barre : sa pastille n'est pas à l'écran.
            if let want = env["VISUELS_EVENTS_BADGE"], events.exists, !name.hasPrefix("brut-ia") {
                // Valeur dite par iOS dans la langue du simulateur (« 2 éléments » en français, « 2 items » en anglais).
                let value = events.value as? String ?? ""
                XCTAssertTrue(["\(want) items", "\(want) éléments"].contains(value), "pastille \(value) sur \(name)")
            }
        }
    }

    /// Élément à l'écran (une ligne de liste hors de l'écran existe aussi dans l'arbre).
    private func onScreen(_ predicate: String) -> Bool {
        let window = app.windows.firstMatch.frame
        return app.descendants(matching: .any).matching(NSPredicate(format: predicate)).allElementsBoundByIndex
            .contains { $0.exists && !$0.frame.isEmpty && window.intersects($0.frame) }
    }

    /// Glissés tenus, sans élan (jamais depuis un bord), jusqu'à ce que le haut (`top`) ou le bas de `el` soit à `y`
    /// (points de l'écran), à 2 pt près. Le défilement ne part qu'après ~10 pt de glissé : ajoutés à chaque geste.
    private func scroll(_ el: XCUIElement, top: Bool = false, to y: CGFloat) {
        for _ in 0..<4 {
            guard el.exists else { return }
            let dy = y - (top ? el.frame.minY : el.frame.maxY)
            print("VISUELS défilement « \(el.label.prefix(30)) » : \(el.frame) → \(top ? "haut" : "bas") à \(y), reste \(dy)")
            // Cadre pas encore posé (infini) : jamais de geste (« Unreasonable upper limit » arrêtait tout le test).
            if !dy.isFinite || abs(dy) <= 2 { return }
            let h = app.windows.firstMatch.frame.height
            let start = app.coordinate(withNormalizedOffset: .zero)
                .withOffset(CGVector(dx: app.frame.midX * 0.6, dy: dy < 0 ? h * 0.8 : h * 0.2))
            start.press(forDuration: 0.2, thenDragTo: start.withOffset(CGVector(dx: 0, dy: dy + (dy < 0 ? -10 : 10))),
                        withVelocity: .slow, thenHoldForDuration: 0.8)
            sleep(1)
        }
    }

    /// Remonte `el` (glissé tenu depuis le milieu de l'écran) tant qu'il est sous le bas de l'écran ou pas touchable.
    private func bringUp(_ el: XCUIElement, margin: CGFloat = 160) {
        for _ in 0..<5 where el.exists && (el.frame.minY > app.windows.firstMatch.frame.height - margin || !el.isHittable) {
            let mid = app.coordinate(withNormalizedOffset: CGVector(dx: 0.4, dy: 0.6))
            mid.press(forDuration: 0.1, thenDragTo: mid.withOffset(CGVector(dx: 0, dy: -250)), withVelocity: .slow,
                      thenHoldForDuration: 0.3)
            sleep(1)
        }
    }

    private var shortScreen: Bool { app.windows.firstMatch.frame.height < 800 }

    private func any(_ predicate: String) -> XCUIElement {
        app.descendants(matching: .any).matching(NSPredicate(format: predicate)).firstMatch
    }

    /// Onglet : barre du bas, ou barre verticale du système sur l'écran extérieur de l'iPhone Duo (une « toolbar »).
    private func tab(_ label: String, timeout: TimeInterval = 40) -> XCUIElement {
        let predicate = NSPredicate(format: "label IN %@", label.components(separatedBy: "|"))
        let deadline = Date().addingTimeInterval(timeout)
        repeat {
            for bar in [app.tabBars, app.toolbars] {
                let t = bar.buttons.matching(predicate).firstMatch
                if t.exists { return t }
            }
            usleep(500_000)
        } while Date() < deadline
        XCTFail("onglet \(label)")
        return app.tabBars.buttons.matching(predicate).firstMatch
    }

    /// Bandeau « Ne rate rien de cet événement » (fiche) : dans l'app, il n'a que « Continuer », qui ouvre la demande
    /// d'iOS ; on l'accepte une fois (comme un invité qui veut être prévenu) et le bandeau disparaît pour de bon.
    private func allowNotifications(timeout: TimeInterval) {
        let more = app.buttons["Continuer"]
        guard more.waitForExistence(timeout: timeout) else { return }
        more.tap()
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        let allow = springboard.alerts.buttons.matching(NSPredicate(format: "label IN %@", ["Autoriser", "Allow"])).firstMatch
        if allow.waitForExistence(timeout: 25) { allow.tap() }
        // Le bandeau s'en va une fois la réponse d'iOS reçue.
        _ = more.waitForNonExistence(timeout: 10)
        sleep(2)
    }

    private func launch(_ js: String = "") {
        app = XCUIApplication()
        app.launchEnvironment["PARTY_DEBUG_JS"] = "localStorage.setItem('vp_install_dismissed','1');" + (env["VISUELS_JS"] ?? "") + js
        app.launch()
    }

    private func signIn() {
        tab("Réglages|Se connecter").tap()
        // Ligne « Se connecter, Avec ton numéro… » (libellé combiné ; même geste que ParcoursExaminateurUITests) : jamais le
        // texte de l'onglet du même nom.
        let entry = app.descendants(matching: .any).matching(NSPredicate(format: "label BEGINSWITH 'Se connecter, '")).firstMatch
        // Toucher trop tôt (app tout juste lancée) : l'onglet restait sur Événements ; un second toucher suffit.
        if !entry.waitForExistence(timeout: 20) { tab("Réglages|Se connecter").tap() }
        let row = entry.waitForExistence(timeout: 20) ? entry : app.cells.staticTexts["Se connecter"].firstMatch
        if !row.exists { shot("echec-reglages", wait: 0) }
        XCTAssertTrue(row.exists, "« Se connecter » dans Réglages")
        row.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
        let field = app.textFields["login-phone"]
        XCTAssertTrue(field.waitForExistence(timeout: 10), "champ du numéro")
        field.tap()
        app.typeText(env["VISUELS_PHONE"] ?? "0790000210")
        app.buttons["login-send"].tap()
        let code = app.textFields["login-code"]
        XCTAssertTrue(code.waitForExistence(timeout: 20), "champ du code")
        code.tap()
        app.typeText("123456")
        XCTAssertTrue(app.staticTexts["Léa"].waitForExistence(timeout: 30), "connectée en Léa")
    }

    func testCaptures() {
        launch()
        signIn()
        let only = env["VISUELS_ONLY"] ?? "events,event,invite,poll,ticket,chats,groups,pot,ia,chat,eventchat"
        let steps = Set(only.split(separator: ",").map(String.init))

        if steps.contains("events") || steps.contains("event") {
            // Barre verticale du Duo : après la connexion (page Réglages), elle peut garder « Événements » sélectionné ;
            // un toucher sur un onglet déjà sélectionné ne fait rien, d'où le passage par Discussions.
            if tab("Événements").isSelected { tab("Discussions").tap(); sleep(2) }
            tab("Événements").tap()
            XCTAssertTrue(any("label BEGINSWITH 'Raclette chez Inès'").waitForExistence(timeout: 90), "liste des événements")
            // La liste existe aussi cachée derrière Réglages (barre verticale du Duo restée sur Réglages) : retouchée.
            for _ in 0..<3 where !onScreen("label BEGINSWITH 'Raclette chez Inès'") {
                tab("Discussions").tap(); sleep(2); tab("Événements").tap(); sleep(4)
            }
            sleep(6)
            // Écran court (Duo) : « Avec l'IA » sorti par le haut (le haut de l'écran tombe avant les bulles des groupes).
            let second = any("label BEGINSWITH 'Anniversaire de Zoé'")
            let ai = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Créer un événement avec'")).firstMatch
            if shortScreen, second.waitForExistence(timeout: 10), ai.exists { scroll(ai, to: -4) }
            shot("brut-evenements", wait: 2)
            if steps.contains("event") {
                // Après ce glissé, la carte ne s'ouvrait plus au toucher (Duo) : liste remise en haut, puis le geste d'avant.
                if shortScreen { scroll(second, top: true, to: second.frame.minY + 200) }
                let disco = any("label BEGINSWITH 'Anniversaire de Zoé'")
                bringUp(disco)
                disco.tap()
                XCTAssertTrue(any("label CONTAINS 'Rue de la Fabrique'").waitForExistence(timeout: 60), "fiche de l'événement")
                // Bandeau « Ne rate rien de cet événement » (notifications de l’appareil éteintes) : accepté une fois.
                allowNotifications(timeout: 10)
                // « Réponds en un geste » (02) : la date en haut, juste sous la barre du haut (« ‹ Événements », Sourdine),
                // puis le lieu, « À propos », « Dans ton agenda » et « Ta réponse » (Présent / Peut-être / Absent) entiers.
                // Écran court (Duo) : « Ta réponse » entière en bas de l'écran.
                let date = any("label BEGINSWITH 'Samedi 16 janvier'")
                let bar = any("label CONTAINS[c] 'sourdine'")  // « Mettre cet événement en sourdine »
                let note = app.textFields.matching(NSPredicate(format: "label BEGINSWITH 'Un petit mot perso'")).firstMatch
                if date.waitForExistence(timeout: 10), bar.exists {
                    sleep(2)
                    if shortScreen, note.exists {
                        scroll(note, to: app.windows.firstMatch.frame.height - 15)  // le lieu entier sous la barre du haut
                    } else {
                        scroll(date, top: true, to: bar.frame.maxY + 13)  // « Envoyer à un ami » juste sous la barre
                    }
                }
                shot("brut-fiche", wait: 4)
                // Marques de tiers : Léa a déjà abonné son Calendrier (demo_data.py), la fiche ne propose plus « Autre agenda… ».
                XCTAssertFalse(onScreen("label CONTAINS 'Google' OR label CONTAINS 'Outlook'"), "marque de tiers sur la fiche")
                app.swipeUp(velocity: .slow)
                shot("brut-fiche-2")
                app.swipeUp(velocity: .slow)
                shot("brut-fiche-3")
            }
        }

        // Fiche d'un événement depuis la liste (retour à la liste à la fin).
        func openEvent(_ title: String, until text: String) -> Bool {
            if !tab("Événements").isSelected { tab("Événements").tap() }
            let card = any("label BEGINSWITH '\(title)'")
            guard card.waitForExistence(timeout: 60) else { return false }
            bringUp(card)
            card.tap()
            let ok = any("label CONTAINS '\(text)'").waitForExistence(timeout: 60)
            allowNotifications(timeout: 2)
            return ok
        }
        func backToList() {
            let back = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Événements'")).firstMatch
            if back.exists { back.tap() }
            sleep(2)
        }

        if steps.contains("invite") || steps.contains("event") {
            backToList()
        }
        if steps.contains("invite"), openEvent("Karaoké de janvier", until: "Rue du Rhône") {
            // Léa co-organise le karaoké : carte « Invités » › « + Inviter » → feuille de l'organisation, lien « Plusieurs »
            // préparé d'avance (« ✓ Lien prêt »), puis son QR code (« Montre ce code »).
            let invite = app.buttons["Inviter"]
            for _ in 0..<6 where !invite.exists || !invite.isHittable { app.swipeUp(velocity: .slow); sleep(1) }
            bringUp(invite, margin: 140)
            XCTAssertTrue(invite.exists, "« + Inviter » de la carte Invités")
            invite.tap()
            XCTAssertTrue(any("label BEGINSWITH '✓ Lien prêt'").waitForExistence(timeout: 30), "feuille Inviter, lien prêt")
            shot("brut-inviter", wait: 3)
            let qr = app.buttons["QR code"]
            if qr.exists {
                qr.tap()
                XCTAssertTrue(any("label == 'Montre ce code'").waitForExistence(timeout: 15), "QR code de l'invitation")
                shot("brut-inviter-qr", wait: 3)
            }
            app.terminate()
            launch()
        }

        if steps.contains("poll") {
            // Pastille « Sondages » : la carte du sondage en tête.
            // Barre verticale du Duo : après une relance, l'onglet peut rester sur Réglages (Événements caché derrière).
            if tab("Événements").isSelected { tab("Discussions").tap(); sleep(2) }
            tab("Événements").tap()
            let pill = any("label BEGINSWITH 'Sondages'")
            _ = pill.waitForExistence(timeout: 60)
            // La pastille à l'écran (une autre « Sondages… » existe dans les pages cachées).
            let shown = app.descendants(matching: .any).matching(NSPredicate(format: "label BEGINSWITH 'Sondages'"))
                .allElementsBoundByIndex.first { $0.exists && $0.isHittable } ?? pill
            shown.tap()
            sleep(2)
        }
        if steps.contains("poll"), openEvent("Week-end au chalet", until: "Chalet des Mélèzes") {
            shot("brut-sondage", wait: 3)
            // La carte « Quelle date ? » posée juste sous la barre du haut (jamais une section coupée au-dessus) : glissé
            // tenu, sans élan, de la carte jusqu'au haut de l'écran.
            let card = any("label BEGINSWITH 'Quelle date'")
            // Carte encore sous le bas de l'écran (écran court du Duo) : on la remonte d'abord. Jamais un glissé qui part du
            // bord du bas (c'est le geste de l'écran d'accueil d'iOS).
            for _ in 0..<3 where card.exists && card.frame.midY > app.windows.firstMatch.frame.height - 120 {
                app.swipeUp(velocity: .slow)
                sleep(1)
            }
            if card.exists {
                let from = app.coordinate(withNormalizedOffset: .zero).withOffset(CGVector(dx: app.frame.midX, dy: card.frame.midY))
                // Haut de la carte ≈ 20 pt au-dessus de son titre ; barre du haut ≈ 24 pt sous « Sourdine ».
                let bar = any("label CONTAINS 'Sourdine'")
                let goal = bar.exists ? bar.frame.maxY + 42 : 142
                let to = app.coordinate(withNormalizedOffset: .zero).withOffset(CGVector(dx: app.frame.midX,
                                                                                         dy: card.frame.midY - card.frame.minY + goal))
                from.press(forDuration: 0.2, thenDragTo: to, withVelocity: .slow, thenHoldForDuration: 0.6)
            } else { app.swipeUp(velocity: .slow) }
            shot("brut-sondage-2")
            backToList()
            // Retour au filtre « À venir » (la liste suivante y cherche ses cartes).
            let upcoming = any("label BEGINSWITH 'À venir'")
            if upcoming.exists { upcoming.tap(); sleep(2) }
        }

        if steps.contains("ticket"), openEvent("Raclette chez Inès", until: "Chemin des Lilas") {
            shot("brut-raclette", wait: 3)
            let ticket = any("label CONTAINS[c] 'billet'")
            if ticket.waitForExistence(timeout: 5) {
                ticket.tap()
                shot("brut-billet", wait: 3)
                let close = app.buttons["Fermer"]
                if close.exists { close.tap(); sleep(1) }
            }
            backToList()
        }

        if steps.contains("chats") {
            tab("Discussions").tap()
            allowNotifications(timeout: 6)
            XCTAssertTrue(any("label CONTAINS 'Les Lucioles'").waitForExistence(timeout: 30), "liste des discussions")
            // Liste remontée tout en haut (grand titre « Discussions »), comme à l'ouverture de l'onglet.
            let mid = app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.4))
            mid.press(forDuration: 0.1, thenDragTo: mid.withOffset(CGVector(dx: 0, dy: 160)), withVelocity: .slow, thenHoldForDuration: 0.2)
            shot("brut-discussions", wait: 5)
            // Seules des conversations de démonstration à l'écran (jamais le groupe partagé de la base de TEST).
            XCTAssertFalse(onScreen("label CONTAINS 'Message supprimé' OR label == 'Discussion Vendredi Party'"), "conversation hors démo")
        }

        if steps.contains("groups") {
            tab("Réglages").tap()
            let groups = app.buttons["settings-groups"]
            if groups.waitForExistence(timeout: 15) {
                groups.tap()
                XCTAssertTrue(any("label BEGINSWITH 'Les Lucioles'").waitForExistence(timeout: 30), "liste des groupes")
                shot("brut-groupes", wait: 3)
                any("label BEGINSWITH 'Les Lucioles'").tap()
                XCTAssertTrue(app.staticTexts["group-page-name"].waitForExistence(timeout: 30), "page du groupe")
                _ = any("label CONTAINS 'Anniversaire de Zoé'").waitForExistence(timeout: 20)
                shot("brut-groupe", wait: 4)
                app.swipeUp(velocity: .slow)
                shot("brut-groupe-2")
            }
            app.terminate()
            launch()
        }

        if steps.contains("pot") {
            tab("Réglages").tap()
            // Ligne « Pot commun » (section « Autres apps ») : plus bas que l'écran, la liste la crée en défilant.
            let pot = any("identifier == 'settings-tricount' OR label BEGINSWITH 'Pot commun'")
            _ = app.buttons["settings-groups"].waitForExistence(timeout: 15)
            for _ in 0..<6 where !pot.exists || !pot.isHittable { app.swipeUp(velocity: .slow); sleep(1) }
            if pot.waitForExistence(timeout: 15) {
                pot.tap()
                let g = any("label CONTAINS 'Week-end à Zinal'")
                XCTAssertTrue(g.waitForExistence(timeout: 30), "pot commun")
                g.tap()
                _ = any("label CONTAINS 'Courses'").waitForExistence(timeout: 30)
                shot("brut-pot", wait: 3)
                // Onglet « Soldes » : la barre de chacun et « Pour tout régler » (Léa doit sa part : « Rembourser »).
                let balances = app.segmentedControls.buttons["Soldes"]
                if balances.waitForExistence(timeout: 10) { balances.tap() } else { app.buttons["Soldes"].firstMatch.tap() }
                let pay = app.buttons["Rembourser"]
                XCTAssertTrue(pay.waitForExistence(timeout: 20), "« Rembourser » sous Soldes")
                // Écran court (Duo) : « Dépenses | Soldes » en haut de l'écran (le total sorti par le haut, jamais coupé par le
                // coin arrondi de la maquette), « Rembourser » au-dessus du bouton flottant « Ajouter une dépense ».
                let seg = app.segmentedControls.firstMatch
                if shortScreen, seg.exists { sleep(2); scroll(seg, top: true, to: 24) }
                shot("brut-pot-soldes", wait: 3)
            }
            app.terminate()
            launch()
        }

        if steps.contains("ia") {
            app.terminate()
            app = XCUIApplication()
            app.launchEnvironment["PARTY_DEBUG_JS"] = "localStorage.setItem('vp_install_dismissed','1');" + (env["VISUELS_JS"] ?? "")
            app.launchEnvironment["PARTY_DEBUG_AI_EVENT"] = env["VISUELS_AI_DRAFT"] ?? "tips"
            app.launchEnvironment["PARTY_DEBUG_AI_SAID"] = env["VISUELS_AI_SAID"] ?? ""
            app.launch()
            let step = any("label == 'Étape 1 sur 3 : La soirée'")
            XCTAssertTrue(step.waitForExistence(timeout: 40), "Créer avec l'IA")
            shot("brut-ia", wait: 3)
            app.swipeUp(velocity: .slow)
            shot("brut-ia-2")
            app.terminate()
            launch()
        }

        if steps.contains("chat") {
            // Conversation du groupe « Les Lucioles ». Vers la fin : l'ouvrir la marque lue (pastille des Discussions).
            tab("Discussions").tap()
            allowNotifications(timeout: 4)
            let row = any("label CONTAINS 'Les Lucioles'")
            XCTAssertTrue(row.waitForExistence(timeout: 30), "liste des discussions")
            row.tap()
            XCTAssertTrue(any("label CONTAINS 'On répète la choré'").waitForExistence(timeout: 30), "conversation du groupe")
            shot("brut-conversation", wait: 3)
            app.terminate()
            launch()
        }

        if steps.contains("eventchat") {
            // Discussion native de l'événement, ouverte depuis Discussions (comme une notification l'ouvrirait). En DERNIER :
            // l'ouvrir la marque lue à l'heure réelle.
            tab("Discussions").tap()
            allowNotifications(timeout: 4)
            let row = any("label CONTAINS 'Anniversaire de Zoé'")
            XCTAssertTrue(row.waitForExistence(timeout: 30), "discussion de l'événement dans la liste")
            row.tap()
            XCTAssertTrue(any("label CONTAINS[c] 'trop forts'").waitForExistence(timeout: 30), "discussion de l'événement")
            shot("brut-discussion-evenement", wait: 3)
        }
    }

    /// Aperçu vidéo (App Preview) : un tour de l'app, filmé par `simctl io recordVideo` (tools/appstore_visuels/apercu.sh).
    /// Le début et la fin du tour sont notés dans VISUELS_DIR/apercu-temps.txt (secondes depuis 1970) pour couper la vidéo.
    func testApercu() {
        launch()
        signIn()
        tab("Événements").tap()
        XCTAssertTrue(any("label BEGINSWITH 'Raclette chez Inès'").waitForExistence(timeout: 90), "liste des événements")
        sleep(6)
        var marks = [String(Date().timeIntervalSince1970)]
        sleep(3)
        app.swipeUp(velocity: .slow)
        sleep(1)
        app.swipeDown(velocity: .slow)
        sleep(1)
        any("label BEGINSWITH 'Anniversaire de Zoé'").tap()
        _ = any("label CONTAINS 'Rue de la Fabrique'").waitForExistence(timeout: 30)
        sleep(3)
        app.swipeUp(velocity: .slow)
        sleep(2)
        app.swipeUp(velocity: .slow)
        sleep(2)
        tab("Discussions").tap()
        sleep(3)
        any("label CONTAINS 'Les Lucioles'").tap()
        _ = any("label CONTAINS 'On répète la choré'").waitForExistence(timeout: 20)
        sleep(4)
        app.navigationBars.buttons.firstMatch.tap()
        sleep(2)
        tab("Réglages").tap()
        sleep(4)
        marks.append(String(Date().timeIntervalSince1970))
        try? marks.joined(separator: "\n").write(to: dir.appendingPathComponent("apercu-temps.txt"), atomically: true, encoding: .utf8)
    }
}

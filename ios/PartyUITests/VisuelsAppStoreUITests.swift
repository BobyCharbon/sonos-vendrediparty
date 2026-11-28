import XCTest

/// Captures brutes des visuels App Store (tools/appstore_visuels, docs/app-store/visuels/README.md) : simulateur 6,9"
/// (1320 × 2868), configuration Release, serveur Party local branché sur la base de TEST, données de démonstration de
/// tools/appstore_visuels/demo_data.py (spectatrice « Léa », numéro de test à code fixe). Rien ne s'exécute sans VISUELS_DIR.
///   TEST_RUNNER_VISUELS_DIR=… TEST_RUNNER_VISUELS_JS=… TEST_RUNNER_VISUELS_SERVER=http://127.0.0.1:<port>
///   xcodebuild test -configuration Release ENABLE_TESTABILITY=YES PARTY_SWIFT_CONDITIONS=E2E_HOOKS
///   PARTY_BASE_URL=http://127.0.0.1:<port> -only-testing:PartyUITests/VisuelsAppStoreUITests
final class VisuelsAppStoreUITests: XCTestCase {
    private let env = ProcessInfo.processInfo.environment
    private var dir: URL!
    private var app: XCUIApplication!

    override func setUpWithError() throws {
        guard let path = env["VISUELS_DIR"] else { throw XCTSkip("Captures à la demande (VISUELS_DIR)") }
        dir = URL(fileURLWithPath: path)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        continueAfterFailure = true
        addUIInterruptionMonitor(withDescription: "Alertes d'iOS") { alert in
            for label in ["Ne pas autoriser", "Don’t Allow", "Plus tard", "OK"] where alert.buttons[label].exists {
                alert.buttons[label].tap()
                return true
            }
            return false
        }
    }

    /// Capture de tout l'écran (barre d'état comprise, réglée par `simctl status_bar`).
    /// L'arbre d'accessibilité est écrit à côté (`.txt`) : on y cherche Musique, bar, Zicou… en plus de l'œil. Jamais
    /// d'onglet Musique sur une capture (dans l'app App Store, il n'existe qu'après un code de soirée à 6 chiffres).
    private func shot(_ name: String, wait: UInt32 = 2) {
        sleep(wait)
        try? XCUIScreen.main.screenshot().pngRepresentation.write(to: dir.appendingPathComponent("\(name).png"))
        try? app.debugDescription.write(to: dir.appendingPathComponent("\(name).txt"), atomically: true, encoding: .utf8)
        for bar in [app.tabBars, app.toolbars] {
            XCTAssertFalse(bar.buttons["Musique"].exists, "onglet Musique sur \(name)")
            // Pastille de l'onglet Événements : celle des données (demo_data.py quiet), jamais réécrite par la page.
            let events = bar.buttons["Événements"]
            // « Créer avec l'IA » (05) est une feuille par-dessus la barre : sa pastille n'est pas à l'écran.
            if let want = env["VISUELS_EVENTS_BADGE"], events.exists, !name.hasPrefix("brut-ia") {
                XCTAssertEqual(events.value as? String, "\(want) items", "pastille de l'onglet Événements sur \(name)")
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
            if abs(dy) <= 2 { return }
            let h = app.windows.firstMatch.frame.height
            let start = app.coordinate(withNormalizedOffset: .zero)
                .withOffset(CGVector(dx: app.frame.midX * 0.6, dy: dy < 0 ? h * 0.8 : h * 0.2))
            start.press(forDuration: 0.2, thenDragTo: start.withOffset(CGVector(dx: 0, dy: dy + (dy < 0 ? -10 : 10))),
                        withVelocity: .slow, thenHoldForDuration: 0.8)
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
        if allow.waitForExistence(timeout: 8) { allow.tap() }
        sleep(3)
    }

    /// Onglet Jeux de l'app App Store : prénom choisi dans la liste (« Léa », jamais tapé) et case « J'ai 18 ans ou plus… »,
    /// une fois par appareil.
    private func enterGames() {
        tab("Jeux").tap()
        let terms = app.switches.matching(NSPredicate(format: "label BEGINSWITH %@", "J'ai 18 ans")).firstMatch
        guard terms.waitForExistence(timeout: 10) else { return }
        shot("brut-jeux-prenom", wait: 1)
        // Toucher la case elle-même (à gauche) : au centre de la ligne, on touche le lien « conditions d'utilisation ».
        if (terms.value as? String) != "1" { terms.coordinate(withNormalizedOffset: CGVector(dx: 0.07, dy: 0.3)).tap() }
        sleep(1)
        XCTAssertEqual(terms.value as? String, "1", "case des 18 ans cochée")
        sleep(1)
        app.switches["Léa"].tap()
        sleep(3)
    }

    private func launch(_ js: String = "") {
        app = XCUIApplication()
        // Jamais rouvert au milieu d'une partie (salle de jeux d'une capture précédente) : la barre d'onglets reste là.
        app.launchEnvironment["PARTY_DEBUG_JS"] = "localStorage.setItem('vp_install_dismissed','1');"
            + "localStorage.removeItem('vp_game');localStorage.removeItem('vp_room');" + (env["VISUELS_JS"] ?? "") + js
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

    /// Requête au serveur local (joueurs inventés qui rejoignent la salle de jeux).
    @discardableResult
    private func post(_ path: String, _ body: [String: Any]) -> Int {
        guard let server = env["VISUELS_SERVER"], let url = URL(string: server + path) else { return 0 }
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try? JSONSerialization.data(withJSONObject: body)
        let done = DispatchSemaphore(value: 0)
        var status = 0
        URLSession.shared.dataTask(with: req) { _, r, _ in
            status = (r as? HTTPURLResponse)?.statusCode ?? 0
            done.signal()
        }.resume()
        _ = done.wait(timeout: .now() + 15)
        return status
    }

    func testCaptures() {
        launch()
        signIn()
        let only = env["VISUELS_ONLY"] ?? "events,event,eventchat,poll,ticket,chats,pot,ia,meninges,games"
        let steps = Set(only.split(separator: ",").map(String.init))

        if steps.contains("events") || steps.contains("event") {
            // Barre verticale du Duo : après la connexion (page Réglages), elle peut garder « Événements » sélectionné ;
            // un toucher sur un onglet déjà sélectionné ne fait rien, d'où le passage par Jeux.
            if tab("Événements").isSelected { tab("Jeux").tap(); sleep(2) }
            tab("Événements").tap()
            XCTAssertTrue(any("label BEGINSWITH 'Raclette chez Inès'").waitForExistence(timeout: 90), "liste des événements")
            // La liste existe aussi cachée derrière Réglages (barre verticale du Duo restée sur Réglages) : retouchée.
            for _ in 0..<3 where !onScreen("label BEGINSWITH 'Raclette chez Inès'") {
                tab("Jeux").tap(); sleep(2); tab("Événements").tap(); sleep(4)
            }
            sleep(6)
            // Écran court (Duo) : « Avec l'IA » sorti par le haut (le haut de l'écran tombe avant les bulles des groupes) ;
            // la 2e carte (soirée disco) finit alors juste au-dessus du bas de l'écran, « À venir » dessous, caché.
            let second = any("label BEGINSWITH 'Anniversaire de Zoé'")
            let ai = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Créer un événement avec'")).firstMatch
            if shortScreen, second.waitForExistence(timeout: 10), ai.exists { scroll(ai, to: -4) }
            shot("brut-evenements", wait: 2)
            if steps.contains("event") {
                // Après ce glissé, la carte ne s'ouvrait plus au toucher (Duo) : liste remise en haut, puis le geste d'avant.
                if shortScreen { scroll(second, top: true, to: second.frame.minY + 200) }
                // Écran court (Duo) : la carte, sous le bandeau du sondage, peut finir sous le bas de l'écran ; on la remonte.
                let disco = any("label BEGINSWITH 'Anniversaire de Zoé'")
                for _ in 0..<3 where disco.exists && disco.frame.minY > app.windows.firstMatch.frame.height - 160 {
                    let mid = app.coordinate(withNormalizedOffset: CGVector(dx: 0.4, dy: 0.6))
                    mid.press(forDuration: 0.1, thenDragTo: mid.withOffset(CGVector(dx: 0, dy: -250)), withVelocity: .slow,
                              thenHoldForDuration: 0.3)
                    sleep(1)
                }
                disco.tap()
                XCTAssertTrue(any("label CONTAINS 'Rue de la Fabrique'").waitForExistence(timeout: 60), "fiche de l'événement")
                // Bandeau « Ne rate rien de cet événement » (notifications de l’appareil éteintes) : accepté une fois.
                allowNotifications(timeout: 3)
                // Écran court (Duo) : la date, le lieu, son adresse et « Itinéraire » entiers (la couverture remonte sous la
                // barre du haut), le bas de l'écran juste avant la carte « À propos ».
                let address = app.links.matching(NSPredicate(format: "label BEGINSWITH 'Rue de la Fabrique'")).firstMatch
                if shortScreen, address.waitForExistence(timeout: 5) {
                    sleep(2)
                    scroll(address, to: app.windows.firstMatch.frame.height - 18)
                }
                shot("brut-fiche", wait: 4)
                // Marques de tiers : Léa a déjà abonné son Calendrier (demo_data.py), la fiche ne propose plus « Autre agenda… ».
                XCTAssertFalse(onScreen("label CONTAINS 'Google' OR label CONTAINS 'Outlook'"), "marque de tiers sur la fiche")
                app.swipeUp(velocity: .slow)
                shot("brut-fiche-2")
                app.swipeUp(velocity: .slow)
                shot("brut-fiche-3")
                app.swipeUp(velocity: .slow)
                shot("brut-fiche-4")
            }
        }

        // Fiche d'un événement depuis la liste (retour à la liste à la fin).
        func openEvent(_ title: String, until text: String) -> Bool {
            if !tab("Événements").isSelected { tab("Événements").tap() }
            let card = any("label BEGINSWITH '\(title)'")
            guard card.waitForExistence(timeout: 60) else { return false }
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

        if steps.contains("poll") {
            // Pastille « Sondages » : la carte du sondage en tête.
            tab("Événements").tap()
            let pill = any("label BEGINSWITH 'Sondages'")
            if pill.waitForExistence(timeout: 60) { pill.tap() }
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
        }

        if steps.contains("ticket"), openEvent("Raclette chez Inès", until: "Chemin des Lilas") {
            shot("brut-raclette", wait: 3)
            let ticket = any("label CONTAINS[c] 'billet'")
            if ticket.waitForExistence(timeout: 5) {
                ticket.tap()
                shot("brut-billet", wait: 3)
            }
            app.swipeUp(velocity: .slow)
            shot("brut-raclette-2")
            backToList()
        }

        if steps.contains("chats") || steps.contains("chat") {
            tab("Discussions").tap()
            allowNotifications(timeout: 6)
            XCTAssertTrue(any("label CONTAINS 'Les Lucioles'").waitForExistence(timeout: 30), "liste des discussions")
            // Liste remontée tout en haut (grand titre « Discussions »), comme à l'ouverture de l'onglet.
            let mid = app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.4))
            mid.press(forDuration: 0.1, thenDragTo: mid.withOffset(CGVector(dx: 0, dy: 160)), withVelocity: .slow, thenHoldForDuration: 0.2)
            // Écran court (écran extérieur de l'iPhone Duo) : la liste remontée juste assez pour que sa dernière ligne finisse
            // au-dessus de « Nouveau message » (devenu rond en défilant) ; jamais un bouton par-dessus une conversation, et les
            // filtres restent entiers sous la recherche (au bout de la liste, ils étaient coupés).
            let fab = app.buttons["chats-new-message"]
            if app.windows.firstMatch.frame.height < 800, fab.exists {
                let rows = app.descendants(matching: .any).matching(NSPredicate(format: "identifier BEGINSWITH 'chat-row-'"))
                    .allElementsBoundByIndex.filter { $0.exists && !$0.frame.isEmpty }
                if let last = rows.max(by: { $0.frame.maxY < $1.frame.maxY }) {
                    let dy = (fab.frame.minY - 4) - last.frame.maxY
                    if dy < 0 {
                        let start = app.coordinate(withNormalizedOffset: CGVector(dx: 0.4, dy: 0.6))
                        start.press(forDuration: 0.1, thenDragTo: start.withOffset(CGVector(dx: 0, dy: dy - 10)), withVelocity: .slow,
                                    thenHoldForDuration: 0.6)
                        sleep(1)
                    }
                }
            }
            shot("brut-discussions", wait: 5)
            // Seules des conversations de démonstration à l'écran (jamais le groupe partagé de la base de TEST).
            XCTAssertFalse(onScreen("label CONTAINS 'Message supprimé' OR label == 'Discussion Vendredi Party'"), "conversation hors démo")
            if steps.contains("chat") {
                any("label CONTAINS 'Les Lucioles'").tap()
                XCTAssertTrue(any("label CONTAINS 'On répète la choré'").waitForExistence(timeout: 30), "conversation")
                shot("brut-conversation", wait: 3)
                app.navigationBars.buttons.firstMatch.tap()
                sleep(1)
            }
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
                shot("brut-groupe", wait: 4)
                app.swipeUp(velocity: .slow)
                shot("brut-groupe-2")
            }
        }

        if steps.contains("pot") {
            tab("Réglages").tap()
            let pot = any("identifier == 'settings-tricount' OR label BEGINSWITH 'Pot commun'")
            if pot.waitForExistence(timeout: 15) {
                pot.tap()
                let g = any("label CONTAINS 'Week-end à Zinal'")
                XCTAssertTrue(g.waitForExistence(timeout: 30), "pot commun")
                shot("brut-pot-liste", wait: 3)
                g.tap()
                _ = any("label CONTAINS 'Courses'").waitForExistence(timeout: 30)
                shot("brut-pot", wait: 3)
            }
        }

        if steps.contains("ia") {
            app.terminate()
            app = XCUIApplication()
            app.launchEnvironment["PARTY_DEBUG_JS"] = "localStorage.setItem('vp_install_dismissed','1');"
                + "localStorage.removeItem('vp_game');localStorage.removeItem('vp_room');" + (env["VISUELS_JS"] ?? "")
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

        if steps.contains("meninges") {
            // Méninges (jeu solo) : l'accueil, puis un mini-jeu de l'Échauffement du jour.
            enterGames()
            shot("brut-jeux-accueil", wait: 4)
            let go = any("label == 'Faire chauffer'")
            XCTAssertTrue(go.waitForExistence(timeout: 30), "Faire chauffer")
            for _ in 0..<6 where go.exists && !go.isHittable { app.swipeUp(velocity: .slow) }
            if go.exists {
                go.tap()
                // Accueil de Méninges chargé (« Chauffe en cours… » d'abord, plus long sur le Duo).
                _ = any("label == 'Commencer'").waitForExistence(timeout: 40)
                sleep(3)
                // Duo : L'Échauffement entier (5 jeux et « Commencer ») en haut de l'écran, la Température sortie par le haut
                // (sur cet écran court, son bas tranchait la phrase de l'Échauffement). 6,9" : remonté jusqu'aux premières
                // tuiles (« Vitesse ») entières, le bas de l'écran avant « Mémoire » (ouvert en haut, « Tous les jeux » était
                // sous l'indicateur d'accueil).
                let warm = any("label BEGINSWITH 'L’Échauffement, ' OR label BEGINSWITH \"L'Échauffement, \"")
                let tile = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Pareil'")).firstMatch
                if shortScreen, warm.exists { scroll(warm, top: true, to: 8) }
                if !shortScreen, tile.exists { scroll(tile, to: app.windows.firstMatch.frame.height - 8) }
                shot("brut-meninges", wait: 3)
                let start = any("label == 'Commencer'")
                if start.waitForExistence(timeout: 10) {
                    start.tap()
                    shot("brut-meninges-2", wait: 3)
                    let play = any("label == 'C’est parti' OR label == \"C'est parti\"")
                    if play.waitForExistence(timeout: 10) {
                        play.tap()
                        shot("brut-meninges-3", wait: 3)
                        shot("brut-meninges-4", wait: 2)
                    }
                }
            }
            app.terminate()
            launch()
        }

        if steps.contains("games") {
            enterGames()
            let create = app.buttons["Créer une salle"]
            XCTAssertTrue(create.waitForExistence(timeout: 30), "Créer une salle")
            create.tap()
            let code = app.staticTexts.matching(NSPredicate(format: "label MATCHES '^[0-9]{4}$'")).firstMatch
            XCTAssertTrue(code.waitForExistence(timeout: 20), "code de la salle")
            let room = code.label
            let players = [("Hugo", "quiz"), ("Inès", "quiz"), ("Tom", "president"), ("Zoé", "quiz"), ("Nathan", "heist"), ("Chloé", "neon")]
            // Prénoms de la liste de l'app (store_app.PLAYER_NAMES, décision du 28.11) : jamais un prénom tapé.
            for (i, (name, vote)) in players.enumerated() {
                let gid = "visuels-joueur-\(i + 1)"
                XCTAssertEqual(post("/api/games/\(room)", ["guest_id": gid, "name": name, "action": "join"]), 200, "\(name) rejoint")
                XCTAssertEqual(post("/api/games/\(room)", ["guest_id": gid, "name": name, "action": "rvote", "target": vote]), 200,
                               "\(name) vote \(vote)")
            }
            // Écran court (écran extérieur de l'iPhone Duo) : le code et ses joueurs en haut, puis les jeux à voter ; jamais
            // un titre de section coupé par le bas de l'écran.
            let scan = any("label == 'Scannez pour rejoindre'")
            if app.windows.firstMatch.frame.height < 800, scan.waitForExistence(timeout: 10) {
                sleep(3)
                let from = app.coordinate(withNormalizedOffset: .zero).withOffset(CGVector(dx: app.frame.midX * 0.5, dy: scan.frame.midY))
                let to = app.coordinate(withNormalizedOffset: .zero).withOffset(CGVector(dx: app.frame.midX * 0.5, dy: 88))
                from.press(forDuration: 0.2, thenDragTo: to, withVelocity: .slow, thenHoldForDuration: 0.6)
            }
            shot("brut-jeux", wait: 5)
            app.swipeUp(velocity: .slow)
            shot("brut-jeux-2")
        }
        if steps.contains("eventchat") {
            // Discussion native de l'événement, ouverte depuis Discussions (comme une notification l'ouvrirait). En DERNIER :
            // l'ouvrir la marque lue à l'heure réelle, avant celle de ses messages de démonstration (« aujourd'hui », 8 h)
            // quand la passe se fait la nuit ; ensuite, les pastilles des Discussions la comptaient non lue.
            app.terminate()
            launch()
            tab("Discussions").tap()
            allowNotifications(timeout: 4)
            let row = any("label CONTAINS 'Anniversaire de Zoé'")
            XCTAssertTrue(row.waitForExistence(timeout: 30), "discussion de l'événement dans la liste")
            row.tap()
            XCTAssertTrue(any("label CONTAINS[c] 'trop forts'").waitForExistence(timeout: 30), "discussion de l'événement")
            shot("brut-discussion-evenement", wait: 3)
            let close = app.buttons["event-chat-close"]
            // « ‹ Discussions » (BackButton : barre du haut, ou colonne de droite sur l'écran extérieur de l'iPhone Duo).
            // Jamais le premier bouton de la barre au hasard : sur le Duo, c'était « Infos de la discussion ».
            let back = app.buttons["BackButton"]
            if close.exists { close.tap() } else if back.exists { back.tap() } else { app.navigationBars.buttons.firstMatch.tap() }
            sleep(2)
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
        tab("Jeux").tap()
        sleep(4)
        marks.append(String(Date().timeIntervalSince1970))
        try? marks.joined(separator: "\n").write(to: dir.appendingPathComponent("apercu-temps.txt"), atomically: true, encoding: .utf8)
    }
}

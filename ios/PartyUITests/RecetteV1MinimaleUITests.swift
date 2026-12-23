import XCTest

/// Recette RÉELLE de la version 1.0 « strict minimum Événements » (lot V, 23.12.2026 ; manifeste docs/app-store/manifeste-v1.md),
/// avant la BETA 239. Simulateur, configuration Release (ENABLE_TESTABILITY=YES PARTY_SWIFT_CONDITIONS=E2E_HOOKS
/// PARTY_BASE_URL=http://127.0.0.1:<port>), serveur Party local du même commit sur la base de TEST, drapeaux de la prod.
/// Chaque étape : capture + arbre d'accessibilité (V1_DIR/NN-nom.png|.txt), verdict ✅ / ❌ dans V1_DIR/verdicts.txt, texte
/// technique (undefined, NaN, erreur brute, « Introuvable »…) → échec ; mot d'une fonction DEHORS hors écran légal →
/// anomalies.txt (à recouper : contenus de la base de TEST, `#if BETA || E2E_HOOKS`).
/// a) onglets ; b) entrées mortes (Jeux, Musique, code, QR, notification, Agenda) → Événements ; c) fiche (Présent, billet QR
/// remis, bouton Cartes), discussion de l'événement, Discussions (« Nouveau message » sans contacts, demande 302 → 303 vue et
/// acceptée par 303), Pot commun (pot, dépense, « Rembourser »), « Créer avec l'IA » (accord version 5 de l'app), Réglages ;
/// d) clavier du formulaire « + Proposer » (Titre puis « Chercher un lieu »).
/// Lancé à la demande (données préparées avant, comptes de test à code fixe de TestPhones, aucun SMS) :
///   TEST_RUNNER_V1_DIR=… TEST_RUNNER_V1_EVENT=<événement de 301, 302 invité, billets QR> TEST_RUNNER_V1_TITLE=…
///   TEST_RUNNER_V1_PEER=<identifiant du compte 303> xcodebuild test-without-building … -only-testing:PartyUITests/RecetteV1MinimaleUITests
/// Le billet (remis par l'organisateur) et les notifications simulées viennent de l'extérieur : la recette écrit
/// « ticket-please » ou « push-<nom>.json » dans V1_DIR, un script les lit (SQL sur TEST, `xcrun simctl push`).
/// testK (TEST_RUNNER_V1_LOCKED=1) rejoue a) et b) sur l'app SANS E2E_HOOKS (verrou natif : `storeLocked`), même simulateur,
/// APRÈS testB sans désinstaller l'app : l'autorisation des notifications vient de testB (ce build ne peut pas la demander),
/// et la session connectée aussi (`.xctestrun` dont UITargetAppPath vise l'app de ce build).
/// Jamais : publier, signaler, bloquer, supprimer le compte (la ligne est seulement vue).
final class RecetteV1MinimaleUITests: XCTestCase {
    private let env = ProcessInfo.processInfo.environment
    private var dir: URL!
    private var app: XCUIApplication!
    /// Numérotation des captures sur toute la suite (une seule exécution de xcodebuild).
    private static var step = 0
    /// Numéro du compte connecté par cette exécution (nil : à vérifier dans les Réglages).
    private static var account: String?

    private var phoneA: String { env["V1_PHONE_A"] ?? "0790000302" }
    private var nameA: String { env["V1_NAME_A"] ?? "QA Apple" }
    private var phoneB: String { env["V1_PHONE_B"] ?? "0790000303" }
    private var nameB: String { env["V1_NAME_B"] ?? "QA Orga" }
    private var event: String { env["V1_EVENT"] ?? "" }
    private var eventTitle: String { env["V1_TITLE"] ?? "[QA] V1 Soirée billets" }
    private var peer: String { env["V1_PEER"] ?? "c0509f3d-aa3c-4609-96ac-6b2e907db570" }

    static let signedOut = ["Événements", "Se connecter"]
    static let signedIn = ["Événements", "Discussions", "Réglages"]
    /// Textes qu'aucun écran ne doit montrer (valeurs JS, erreurs brutes, porte fermée du serveur).
    static let technical = ["undefined", "NaN", "[object Object]", "Invalid Date", "The operation couldn", "The Internet connection",
                            "Error Domain", "Could not connect", "TypeError", "SyntaxError", "Introuvable", "Not Found",
                            "Internal Server Error", "Bientôt", "n'est pas disponible dans l'app"]
    /// Mots des fonctions DEHORS (manifeste) : notés, à recouper (les événements de la base de TEST peuvent les contenir).
    static let outside = ["Jeux", "Musique", "Zicou", "Ton avis", "Mes amis dans Party", "Pronos", "Agenda", "Souvenirs",
                          "Spotify", "GitHub", "Salle de jeux", "Méninges", "Mes stats de jeu", "Bulle de Zicou", "Modifier avec l'IA"]

    override func setUpWithError() throws {
        guard let path = env["V1_DIR"] else { throw XCTSkip("Recette à la demande (V1_DIR)") }
        dir = URL(fileURLWithPath: path)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        continueAfterFailure = true
        addUIInterruptionMonitor(withDescription: "Alertes d'iOS") { alert in
            for label in ["Autoriser", "Allow"] where alert.buttons[label].exists {
                alert.buttons[label].tap()
                return true
            }
            return false
        }
    }

    // MARK: Outils

    private func append(_ file: String, _ text: String) {
        let url = dir.appendingPathComponent(file)
        if let handle = try? FileHandle(forWritingTo: url) {
            handle.seekToEndOfFile()
            handle.write(text.data(using: .utf8)!)
            try? handle.close()
        } else {
            try? text.data(using: .utf8)!.write(to: url)
        }
    }

    /// Verdict d'une étape (✅ / ❌), écrit dans verdicts.txt ; ❌ fait échouer le test sans l'arrêter.
    private func verdict(_ what: String, _ ok: Bool, _ detail: String = "", file: StaticString = #filePath, line: UInt = #line) {
        append("verdicts.txt", "\(ok ? "✅" : "❌") \(what)\(detail.isEmpty ? "" : " — \(detail)")\n")
        if !ok { XCTFail("\(what) — \(detail)", file: file, line: line) }
    }

    /// Capture + arbre d'accessibilité. `legal` : CGU / politique (textes du lot documents, jamais comptés ici).
    private func record(_ name: String, legal: Bool = false, screen: Bool = false) {
        Self.step += 1
        let base = String(format: "%02d-%@", Self.step, name)
        sleep(1)
        let png = screen ? XCUIScreen.main.screenshot().pngRepresentation : app.screenshot().pngRepresentation
        try? png.write(to: dir.appendingPathComponent("\(base).png"))
        let tree = app.debugDescription
        try? tree.write(to: dir.appendingPathComponent("\(base).txt"), atomically: true, encoding: .utf8)
        for line in tree.split(separator: "\n") {
            // Les identifiants de code (accessibilityIdentifier) ne sont pas lus : seulement les libellés et valeurs.
            let shown = line.replacingOccurrences(of: #"identifier: '[^']*'"#, with: "", options: .regularExpression)
            for word in Self.technical where shown.contains(word) {
                let note = "\(base) : « \(word) » dans \(shown.trimmingCharacters(in: .whitespaces))\n"
                append("anomalies.txt", "TECHNIQUE " + note)
                XCTFail(note)
            }
            for word in Self.outside where shown.contains(word) {
                append(legal ? "textes-legaux.txt" : "anomalies.txt",
                       "\(legal ? "LÉGAL" : "DEHORS ?") \(base) : « \(word) » dans \(shown.trimmingCharacters(in: .whitespaces))\n")
            }
        }
    }

    private func launch(_ js: String = "", fresh: Bool = false) {
        app = XCUIApplication()
        var script = "localStorage.setItem('vp_install_dismissed','1');"
        if fresh { script = "if(!sessionStorage.getItem('v1fresh')){sessionStorage.setItem('v1fresh','1');localStorage.clear();}" + script }
        app.launchEnvironment["PARTY_DEBUG_JS"] = script + js
        app.launchEnvironment["PARTY_CLEAR_CHATS_CACHE"] = "1"
        app.launch()
    }

    private func any(_ format: String, _ args: CVarArg...) -> XCUIElement {
        app.descendants(matching: .any).matching(NSPredicate(format: format, argumentArray: args)).firstMatch
    }

    /// Texte de la page, sans tenir compte de la casse (« Ton billet » est lu « Afficher ton billet… » dans son bouton).
    private func web(_ text: String) -> XCUIElement {
        app.webViews.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS[c] %@", text)).firstMatch
    }

    /// Bouton OU lien de la page, résolu à chaque lecture : un élément pas encore affiché (billet remis plus tard, bouton
    /// de l'IA) est bien attendu (choisir boutons ou liens au moment de l'appel faisait attendre un lien qui ne vient jamais).
    private func webButton(_ format: String, _ args: CVarArg...) -> XCUIElement {
        let kinds = NSPredicate(format: "elementType == %d OR elementType == %d",
                                XCUIElement.ElementType.button.rawValue, XCUIElement.ElementType.link.rawValue)
        let predicate = NSCompoundPredicate(andPredicateWithSubpredicates: [kinds, NSPredicate(format: format, argumentArray: args)])
        return app.webViews.descendants(matching: .any).matching(predicate).firstMatch
    }

    private func tab(_ label: String) -> XCUIElement {
        app.tabBars.buttons[label].exists ? app.tabBars.buttons[label]
            : app.buttons.matching(NSPredicate(format: "label == %@", label)).firstMatch
    }

    /// Libellés de la barre d'onglets native (sans la pastille éventuelle).
    private var tabLabels: [String] {
        let bar = app.tabBars.firstMatch
        guard bar.exists else { return [] }
        return bar.buttons.allElementsBoundByIndex.map { $0.label.components(separatedBy: ", ").first ?? $0.label }
    }

    private var selectedTab: String {
        app.tabBars.firstMatch.buttons.allElementsBoundByIndex.first(where: \.isSelected)?.label ?? "—"
    }

    /// Cadres des éléments au libellé exact `label`, lus dans UNE image de l'arbre (« {{x, y}, {l, h}}, … label: '…' »).
    private func framesOf(_ label: String) -> [CGRect] {
        let tree = app.debugDescription
        let pattern = #"\{\{([-0-9.]+), ([-0-9.]+)\}, \{([0-9.]+), ([0-9.]+)\}\}[^\n]*label: '"# + NSRegularExpression.escapedPattern(for: label) + "'"
        guard let regex = try? NSRegularExpression(pattern: pattern) else { return [] }
        return regex.matches(in: tree, range: NSRange(tree.startIndex..., in: tree)).compactMap { match in
            let values = (1...4).compactMap { Range(match.range(at: $0), in: tree).flatMap { Double(tree[$0]) } }
            return values.count == 4 ? CGRect(x: values[0], y: values[1], width: values[2], height: values[3]) : nil
        }
    }

    /// Libellés affichés, lus dans UNE image de l'arbre (debugDescription) : parcourir `allElementsBoundByIndex` pendant
    /// qu'une liste défile échouait (« No matches found for Element at index 20 », recette du 23.12).
    private func shownLabels() -> Set<String> {
        let tree = app.debugDescription
        let regex = try? NSRegularExpression(pattern: "label: '([^']*)'")
        let range = NSRange(tree.startIndex..., in: tree)
        return Set((regex?.matches(in: tree, range: range) ?? []).compactMap { match in
            Range(match.range(at: 1), in: tree).map { String(tree[$0]) }
        })
    }

    private func waitTabs(_ expected: [String], timeout: TimeInterval = 40) -> Bool {
        let end = Date().addingTimeInterval(timeout)
        while Date() < end {
            if tabLabels == expected { return true }
            sleep(1)
        }
        return tabLabels == expected
    }

    private func visible(_ element: XCUIElement) -> Bool {
        guard element.exists, element.isHittable else { return false }
        let view = app.webViews.firstMatch.exists ? app.webViews.firstMatch.frame : app.frame
        let bar = app.tabBars.firstMatch.exists && app.tabBars.firstMatch.isHittable ? app.tabBars.firstMatch.frame.minY : app.frame.maxY
        return element.frame.minY >= view.minY && element.frame.maxY <= min(view.maxY, bar)
    }

    @discardableResult
    private func reveal(_ element: XCUIElement, timeout: TimeInterval = 20) -> Bool {
        _ = element.waitForExistence(timeout: timeout)
        for _ in 0..<10 where !visible(element) { drag(from: 0.7, to: 0.4) }
        for _ in 0..<10 where !visible(element) { drag(from: 0.35, to: 0.7) }
        return visible(element)
    }

    private func drag(from: CGFloat, to: CGFloat) {
        let view = app.webViews.firstMatch.exists ? app.webViews.firstMatch : app.windows.firstMatch
        view.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: from))
            .press(forDuration: 0.05, thenDragTo: view.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: to)),
                   withVelocity: .slow, thenHoldForDuration: 0.1)
    }

    private func waitFile(_ name: String, timeout: TimeInterval = 90) -> String? {
        let url = dir.appendingPathComponent(name)
        let end = Date().addingTimeInterval(timeout)
        while Date() < end {
            if let text = try? String(contentsOf: url, encoding: .utf8) { return text }
            sleep(1)
        }
        return nil
    }

    private func signal(_ name: String, _ text: String = "1") {
        try? FileManager.default.removeItem(at: dir.appendingPathComponent(name.replacingOccurrences(of: "-please", with: "-done")))
        try? text.write(to: dir.appendingPathComponent(name), atomically: true, encoding: .utf8)
    }

    private func waitSelected(_ element: XCUIElement, _ timeout: TimeInterval = 15) -> Bool {
        let end = Date().addingTimeInterval(timeout)
        while Date() < end {
            if element.exists && element.isSelected { return true }
            sleep(1)
        }
        return element.exists && element.isSelected
    }

    /// Réglages › « Se connecter » (ligne au libellé combiné « Se connecter, Avec ton numéro… »), touchée par son centre.
    private func openSignInRow() {
        guard !app.textFields["login-phone"].exists else { return }
        for _ in 0..<3 { app.swipeDown(velocity: .fast) }
        let entry = any("label BEGINSWITH 'Se connecter, '")
        let row = entry.waitForExistence(timeout: 15) ? entry : app.cells.staticTexts["Se connecter"].firstMatch
        if row.exists { row.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap() }
    }

    private func signedIn(as name: String) -> Bool {
        any("label BEGINSWITH %@", "Mon profil : \(name)").waitForExistence(timeout: 6)
    }

    /// Réglages › « Se déconnecter », puis la confirmation. La ligne est amenée AU-DESSUS de la barre d'onglets et touchée
    /// par ses coordonnées : sous la barre, XCUITest calculait un point de toucher hors de l'écran ({-1, -1}) et rien ne
    /// partait (recette du 23.12).
    private func signOut() {
        tab("Réglages").tap()
        sleep(2)
        let out = app.staticTexts["Se déconnecter"].firstMatch
        let barTop = app.tabBars.firstMatch.exists ? app.tabBars.firstMatch.frame.minY : app.frame.maxY
        for _ in 0..<10 where !(out.exists && out.frame.minY > 120 && out.frame.maxY < barTop - 12) { app.swipeUp(velocity: .slow) }
        guard out.exists else { return XCTFail("« Se déconnecter » absent") }
        let row = out.frame
        out.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
        // La confirmation : un autre « Se déconnecter » (menu ancré à la ligne sur iOS 26, posé sur la barre d'onglets),
        // jamais la ligne elle-même. Son cadre est lu dans UNE image de l'arbre, puis touché par coordonnées : parcourir
        // les éléments pendant que le menu s'anime échouait (« No matches found for Element at index 2 »).
        var confirmed = false
        for _ in 0..<10 where !confirmed {
            sleep(1)
            if let frame = framesOf("Se déconnecter").last(where: { $0.height > 0 && abs($0.midY - row.midY) > 8 }) {
                app.coordinate(withNormalizedOffset: .zero).withOffset(CGVector(dx: frame.midX, dy: frame.midY)).tap()
                confirmed = true
            }
        }
        XCTAssertTrue(app.tabBars.buttons["Se connecter"].waitForExistence(timeout: 30), "déconnecté")
        Self.account = nil
        sleep(2)
    }

    /// Connexion par Réglages avec un numéro de test à code fixe (aucun SMS) ; un autre compte connecté est d'abord déconnecté.
    private func signIn(_ phone: String, as name: String) {
        guard TestPhones.check(phone) else { return }
        let settings = app.tabBars.buttons.matching(NSPredicate(format: "label IN {'Réglages', 'Se connecter'}")).firstMatch
        XCTAssertTrue(settings.waitForExistence(timeout: 40), "onglet Réglages / Se connecter")
        settings.tap()
        sleep(2)
        if app.tabBars.buttons["Réglages"].exists {
            for _ in 0..<3 { app.swipeDown(velocity: .fast) }
            if signedIn(as: name) { Self.account = phone; return }
            signOut()
            tab("Se connecter").tap()
            sleep(2)
        }
        openSignInRow()
        let field = app.textFields["login-phone"]
        guard field.waitForExistence(timeout: 15) else { return XCTFail("champ du numéro absent") }
        field.tap()
        app.typeText(phone)
        app.sendLoginCode()
        let code = app.textFields["login-code"]
        guard code.waitForExistence(timeout: 30) else { return XCTFail("champ du code absent") }
        code.tap()
        app.typeText("123456")
        if app.tabBars.buttons["Discussions"].waitForExistence(timeout: 40) { Self.account = phone }
        XCTAssertEqual(Self.account, phone, "connecté en \(name)")
        sleep(3)
    }

    /// L'app (relancée) avec le bon compte : connecté en `name` (déjà vérifié par cette exécution), sinon connexion.
    private func ready(_ phone: String, _ name: String, js: String = "") {
        launch(js)
        let settings = app.tabBars.buttons.matching(NSPredicate(format: "label IN {'Réglages', 'Se connecter'}")).firstMatch
        XCTAssertTrue(settings.waitForExistence(timeout: 120), "barre d'onglets")  // machine chargée : lancement lent
        if Self.account == phone, app.tabBars.buttons["Discussions"].waitForExistence(timeout: 20) { return }
        signIn(phone, as: name)
    }

    private func openEventsJS(_ path: String) -> String {
        "addEventListener('load',()=>setTimeout(()=>PartyEvents.open('/events\(path)'),1500));"
    }

    /// La fiche de l'événement A (relance de l'app avec PartyEvents.open), connecté en A ; la fiche, pas la carte de la liste.
    private func openEventA() -> Bool {
        ready(phoneA, nameA)
        for _ in 0..<2 {
            launch(openEventsJS("/event/\(event)"))
            // Repères de la fiche (jamais la carte de la liste) : « Tu viens ? » avant la réponse, « Ta réponse » après.
            let card = web("Tu viens"), answered = web("Ta réponse"), ticket = web("ton billet")
            if web(eventTitle).waitForExistence(timeout: 60),
               card.waitForExistence(timeout: 20) || answered.exists || ticket.exists { return true }
            record("fiche-pas-ouverte")
        }
        return false
    }

    /// Capture de l'écran entier sans attendre (bannière d'une notification, qui part en quelques secondes).
    private func shotNow(_ name: String) {
        Self.step += 1
        let base = String(format: "%02d-%@", Self.step, name)
        try? XCUIScreen.main.screenshot().pngRepresentation.write(to: dir.appendingPathComponent("\(base).png"))
    }

    /// Événements choisi, liste visible, barre exacte, aucun texte technique : l'entrée morte ne mène nulle part ailleurs.
    private func expectEventsHome(_ what: String) {
        let events = app.tabBars.buttons["Événements"]
        _ = events.waitForExistence(timeout: 40)
        let selected = waitSelected(events, 30)
        let home = app.webViews.buttons["Proposer un événement"].waitForExistence(timeout: 30) || web(eventTitle).exists
        sleep(2)
        let labels = tabLabels
        let alert = app.alerts.firstMatch.exists
        record(what.replacingOccurrences(of: " ", with: "-"))
        verdict("b) \(what) → Événements", selected && home && labels == Self.signedIn && !alert,
                "onglet choisi : \(selectedTab) ; liste : \(home) ; onglets : \(labels) ; alerte : \(alert)")
    }

    /// Notification simulée (charge APNs avec « url », poussée par `xcrun simctl push`), touchée dans sa bannière.
    private func pushAndTap(_ name: String, title: String, url: String) -> Bool {
        let payload = #"{"aps":{"alert":{"title":"\#(title)","body":"Recette lot V (simulée)"},"sound":"default"},"url":"\#(url)"}"#
        try? payload.write(to: dir.appendingPathComponent("push-\(name).json"), atomically: true, encoding: .utf8)
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        let note = springboard.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", title)).firstMatch
        guard note.waitForExistence(timeout: 40) else {
            record("notification-\(name)-absente", screen: true)
            return false
        }
        shotNow("notification-\(name)")
        note.tap()
        return true
    }

    /// Autorisation des notifications (sinon `simctl push` n'affiche rien) : PartyNative.push.register(), la demande d'iOS
    /// seule (aucun abonnement envoyé au serveur), puis « Autoriser ».
    private func allowNotifications() {
        launch("addEventListener('load',()=>setTimeout(()=>{try{PartyNative.push.register()}catch(e){}},2500));")
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        let allow = springboard.buttons.matching(NSPredicate(format: "label IN {'Autoriser', 'Allow'}")).firstMatch
        if allow.waitForExistence(timeout: 20) { allow.tap() }
        sleep(2)
    }

    // MARK: a) Barre d'onglets : exactement Événements (+ Discussions, Réglages connecté) ; ni Jeux, ni Musique, ni Zicou, ni « Ton avis »

    func testA_TabsSignedOutThenSignedIn() {
        launch(fresh: true)
        let settings = app.tabBars.buttons.matching(NSPredicate(format: "label IN {'Réglages', 'Se connecter'}")).firstMatch
        XCTAssertTrue(settings.waitForExistence(timeout: 120), "barre d'onglets")  // machine chargée : lancement lent
        if app.tabBars.buttons["Réglages"].exists { signOut() }  // installation déjà connectée (relance de la recette)
        let out = waitTabs(Self.signedOut)
        sleep(2)
        record("a-deconnecte")
        verdict("a) onglets sans compte", out, "\(tabLabels)")
        signIn(phoneA, as: nameA)
        let inside = waitTabs(Self.signedIn)
        record("a-connecte-302")
        verdict("a) onglets connecté (302)", inside, "\(tabLabels)")
        for label in ["Jeux", "Musique", "Zicou", "Ton avis"] {
            verdict("a) pas d'onglet « \(label) »", !app.tabBars.buttons[label].exists && !tabLabels.contains(label))
        }
    }

    // MARK: b) Entrées mortes : toutes ouvrent Événements, sans impasse ni message technique

    func testB_DeadEntriesOpenEvents() {
        ready(phoneA, nameA)
        // Onglet retenu par la page (vp_tab) : Jeux, Musique, Zicou, « Ton avis ».
        for kept in ["games", "music", "pet", "feedback"] {
            launch("localStorage.setItem('vp_tab','\(kept)');")
            expectEventsHome("onglet retenu \(kept)")
        }
        // Adresses (QR, lien universel, lien d'une ancienne notification) chargées dans la page de l'app.
        let entries = [("tab games", "/?tab=games"), ("tab music", "/?tab=music"), ("QR soiree pin", "/?pin=123456"),
                       ("code de jeu", "/?game=1234"), ("tab feedback", "/?tab=feedback"), ("tab pet", "/?tab=pet"),
                       ("lien de jeu", "/?tab=games&game=1234"),
                       ("Agenda booking", "/?tab=events&booking=0e31cf6a-0000-4000-8000-00000000dead")]
        for (name, path) in entries {
            launch("if(!sessionStorage.getItem('v1entry')){sessionStorage.setItem('v1entry','1');location.replace('\(path)');}")
            expectEventsHome("adresse \(name)")
        }
        // Notifications simulées (Jeux, Musique) : le toucher passe par l'app (model.open), comme un lien universel.
        allowNotifications()
        for (name, title, url) in [("jeu", "[QA] V1 Partie 1234", "/?tab=games&game=1234"),
                                   ("musique", "[QA] V1 Ton titre passe", "/?tab=music"),
                                   ("soiree", "[QA] V1 Soirée Musique", "/?pin=123456")] {
            tab("Événements").tap()
            let shown = pushAndTap(name, title: title, url: url)
            verdict("b) notification \(name) affichée et touchée", shown)
            if shown { expectEventsHome("notification \(name)") }
        }
    }

    // MARK: c1) Fiche : Présent, billet QR remis, bouton « Ajouter à l'app Cartes Apple »

    func testC_PresentTicketAndWallet() {
        let opened = openEventA()
        record("c-fiche")
        verdict("c) fiche de l'événement ouverte", opened, eventTitle)
        guard opened else { return }
        let present = webButton("label BEGINSWITH 'Présent' OR label CONTAINS ': Présent'")
        let already = web("Ton billet").exists
        if !already {
            verdict("c) bouton Présent", reveal(present), present.exists ? present.label : "absent")
            if present.exists { present.tap() }
            sleep(4)
            record("c-present")
        }
        let pending = web("Ton billet arrivera quand l’organisateur l’aura validé")
        let shownTicket = webButton("label BEGINSWITH 'Afficher ton billet'")
        verdict("c) Présent noté, billet en attente de l'organisateur (ou déjà remis)",
                shownTicket.exists || pending.waitForExistence(timeout: 30) || shownTicket.exists)
        if !shownTicket.exists {
            signal("ticket-please")
            let done = waitFile("ticket-done") ?? "rien"
            append("verdicts.txt", "   (billet remis par l'organisateur, SQL : \(done.contains("billet") ? "ok" : done.prefix(200)))\n")
        }
        if !shownTicket.waitForExistence(timeout: 45) {
            record("c-billet-pas-encore")
            _ = openEventA()  // relecture de la fiche
        }
        verdict("c) billet QR remis sur la fiche", shownTicket.waitForExistence(timeout: 60))
        reveal(shownTicket)
        record("c-billet-remis")
        if shownTicket.exists { shownTicket.tap() }
        let qr = app.webViews.images.matching(NSPredicate(format: "label == 'QR code de ton billet'")).firstMatch
        verdict("c) QR du billet affiché", qr.waitForExistence(timeout: 15))
        record("c-billet-qr")
        let close = app.webViews.buttons.matching(NSPredicate(format: "label == 'Fermer'")).firstMatch
        if close.exists { close.tap() }
        sleep(1)
        let wallet = webButton("label CONTAINS 'Cartes Apple'")
        verdict("c) bouton « Ajouter à l'app Cartes Apple »", reveal(wallet), wallet.exists ? wallet.label : "absent")
        record("c-bouton-cartes")
        if wallet.exists {
            wallet.tap()
            sleep(6)
            record("c-cartes-apres-toucher", screen: true)
            // Serveur local : certificats jetables et adresse http → l'ajout réel échoue (attendu) ; la prod a les vrais.
            let said = app.webViews.staticTexts.matching(NSPredicate(format: "label CONTAINS 'Cartes' OR label CONTAINS 'refusée' OR label CONTAINS 'valable' OR label CONTAINS 'Réessaie'"))
                .allElementsBoundByIndex.map(\.label).joined(separator: " | ")
            append("verdicts.txt", "   (toucher de Cartes, attendu en local : échec sans vrais certificats ; à l'écran : \(said.isEmpty ? "rien" : String(said.prefix(300))))\n")
            if app.buttons["Annuler"].exists { app.buttons["Annuler"].tap() }
        }
    }

    // MARK: c2) Discussion de l'événement : un message envoyé

    func testD_EventChatMessage() {
        guard openEventA() else { return verdict("d) fiche ouverte pour la discussion", false) }
        let discussion = webButton("label CONTAINS 'Discussion'")
        verdict("c) bouton Discussion de la fiche", reveal(discussion))
        discussion.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
        let field = app.descendants(matching: .any)["chat-message"]
        verdict("c) discussion de l'événement ouverte (écran natif)", field.waitForExistence(timeout: 30))
        record("c-discussion")
        let text = "[QA] V1 message de recette \(Int(Date().timeIntervalSince1970) % 100000)"
        field.tap()
        app.typeText(text)
        app.buttons["chat-send"].tap()
        let bubble = app.staticTexts.matching(NSPredicate(format: "label CONTAINS %@", text)).firstMatch
        let sent = bubble.waitForExistence(timeout: 20)
        sleep(3)
        let failed = any("label CONTAINS 'Pas envoyé'").exists
        record("c-discussion-message")
        verdict("c) message envoyé dans la discussion de l'événement", sent && !failed, "pas envoyé : \(failed)")
    }

    // MARK: c3) Discussions : « Nouveau message » sans contacts, demande de message 302 → 303

    func testE_MessageRequestSent() {
        ready(phoneA, nameA)
        tab("Discussions").tap()
        sleep(4)
        record("c-discussions-302")
        let fab = app.buttons["chats-new-message"]
        if fab.waitForExistence(timeout: 10) {
            fab.tap()
        } else {
            app.buttons["chats-more"].tap()
            app.buttons.matching(NSPredicate(format: "label == 'Nouveau message'")).firstMatch.tap()
        }
        let screen = app.descendants(matching: .any)["new-message"]
        verdict("c) « Nouveau message » ouvert", screen.waitForExistence(timeout: 15))
        sleep(2)
        record("c-nouveau-message")
        let contacts = app.descendants(matching: .any)["new-message-contacts"].exists
            || screen.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS[c] 'contacts'")).firstMatch.exists
        // Suggestions : lignes (new-message-person-…) et tuiles « Croisés récemment » (« Prénom, soirée en commun »).
        let rows = app.descendants(matching: .any).matching(NSPredicate(format: "identifier BEGINSWITH 'new-message-person-'")).count
        let tiles = Set(screen.buttons.allElementsBoundByIndex.map(\.label).filter { $0.contains(", ") })
        verdict("c) « Nouveau message » sans contacts du téléphone, avec des suggestions", !contacts && rows + tiles.count > 0,
                "suggestions : \(rows) ligne(s), tuiles \(tiles.sorted())")
        let search = app.textFields["new-message-search"]
        search.tap()
        app.typeText(nameB)
        let person = app.descendants(matching: .any)["new-message-person-\(peer)"]
        let found = person.waitForExistence(timeout: 20)
        sleep(1)
        record("c-recherche-nom")
        verdict("c) recherche par nom : « \(nameB) » trouvé (demande)", found && person.label.contains(nameB) && person.label.contains("demande"),
                found ? person.label : "absent")
        guard found, person.label.contains(nameB) else { return }
        person.tap()
        sleep(1)
        let note = app.descendants(matching: .any)["new-message-note"]
        verdict("c) « Ce sera une demande de message »", note.waitForExistence(timeout: 5) && note.label.contains("demande"),
                note.exists ? note.label : "absent")
        let write = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Écrire à'")).firstMatch
        guard write.waitForExistence(timeout: 5) else { return verdict("c) bouton « Écrire à »", false) }
        write.tap()
        let field = app.descendants(matching: .any)["chat-message"]
        verdict("c) conversation de la demande ouverte", field.waitForExistence(timeout: 20))
        record("c-demande-ouverte")
        let text = "[QA] V1 demande de recette, à ignorer"
        field.tap()
        app.typeText(text)
        app.buttons["chat-send"].tap()
        let bubble = app.staticTexts.matching(NSPredicate(format: "label CONTAINS %@", text)).firstMatch
        let sent = bubble.waitForExistence(timeout: 20)
        sleep(3)
        record("c-demande-envoyee")
        verdict("c) demande de message envoyée par 302", sent && !any("label CONTAINS 'Pas envoyé'").exists)
    }

    // MARK: c4) 303 voit la demande et l'accepte

    func testF_MessageRequestAcceptedBy303() {
        ready(phoneB, nameB)
        tab("Discussions").tap()
        sleep(4)
        record("c-discussions-303")
        let requests = app.descendants(matching: .any)["chats-requests"]
        if requests.waitForExistence(timeout: 20) {
            requests.tap()
        } else {
            app.buttons["chats-more"].tap()
            app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Demandes de message'")).firstMatch.tap()
        }
        let message = app.staticTexts.matching(NSPredicate(format: "label CONTAINS '[QA] V1 demande de recette'")).firstMatch
        verdict("c) 303 voit la demande de 302", message.waitForExistence(timeout: 20))
        record("c-demande-recue")
        let accept = app.buttons.matching(NSPredicate(format: "identifier IN {'chat-request-accept', 'request-accept'}")).firstMatch
        guard accept.waitForExistence(timeout: 10) else { return verdict("c) bouton Accepter", false) }
        accept.tap()
        let field = app.descendants(matching: .any)["chat-message"]
        let open = field.waitForExistence(timeout: 20)
        sleep(2)
        record("c-demande-acceptee")
        verdict("c) demande acceptée : la conversation s'ouvre, on peut répondre", open)
    }

    // MARK: c5) Pot commun : un pot, une dépense, « Rembourser »

    func testG_PotCommun() {
        ready(phoneB, nameB)
        tab("Réglages").tap()
        sleep(2)
        openRow("Pot commun")
        record("c-pots")
        let new = app.buttons.matching(NSPredicate(format: "label CONTAINS 'Nouveau pot commun'")).firstMatch
        guard new.waitForExistence(timeout: 15) else { return verdict("c) « Nouveau pot commun »", false) }
        new.tap()
        let name = app.textFields["tc-create-name"]
        XCTAssertTrue(name.waitForExistence(timeout: 10))
        name.tap()
        app.typeText("[QA] V1 Pot")
        let me = app.textFields["Ton prénom dans ce pot commun"]
        if me.exists { me.tap(); app.typeText("Orga") }
        record("c-pot-nouveau")
        app.buttons["tc-create-go"].tap()
        let add = app.buttons["tc-add"]
        verdict("c) pot commun créé", add.waitForExistence(timeout: 20))
        record("c-pot-cree")
        // Une personne ajoutée à la main, qui paie : la dette est la mienne, « Rembourser » apparaît pour moi.
        app.buttons["tc-menu"].tap()
        app.buttons.matching(NSPredicate(format: "label == 'Membres'")).firstMatch.tap()
        let first = app.textFields["Prénom"]
        if first.waitForExistence(timeout: 10) {
            first.tap()
            app.typeText("Léa")
            app.buttons.matching(NSPredicate(format: "label == 'Ajouter'")).firstMatch.tap()
            _ = app.staticTexts["Léa"].waitForExistence(timeout: 10)
            record("c-pot-membres")
            let ok = app.buttons.matching(NSPredicate(format: "label IN {'OK', 'Fermer', 'Terminé'}")).firstMatch
            if ok.exists { ok.tap() }
        }
        sleep(1)
        add.tap()
        let amount = app.textFields["tc-amount"]
        XCTAssertTrue(amount.waitForExistence(timeout: 10), "montant")
        amount.tap()
        app.typeText("30")
        let title = app.textFields["tc-title"]
        title.tap()
        app.typeText("[QA] Courses")
        // « Payé par » : la première puce « Léa » (la seconde est dans « Pour qui ? »).
        let payer = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Léa'")).firstMatch
        if payer.exists { payer.tap() }
        record("c-depense")
        app.buttons["tc-save"].tap()
        let expense = app.staticTexts.matching(NSPredicate(format: "label CONTAINS '[QA] Courses'")).firstMatch
        verdict("c) dépense enregistrée", expense.waitForExistence(timeout: 20))
        record("c-depense-enregistree")
        let balances = app.buttons["Soldes"].exists ? app.buttons["Soldes"] : app.segmentedControls.buttons["Soldes"]
        if balances.exists { balances.tap() }
        let pay = app.buttons.matching(NSPredicate(format: "label CONTAINS 'Rembourser'")).firstMatch
        for _ in 0..<4 where !(pay.exists && pay.isHittable) { app.swipeUp(velocity: .slow) }
        record("c-pot-soldes")
        verdict("c) « Rembourser » visible", pay.waitForExistence(timeout: 10))
    }

    // MARK: c6) « Créer avec l'IA » : feuille d'accord (version 5, texte de l'app), puis arrêt au premier refus du serveur

    func testH_CreateWithAIConsent() {
        ready(phoneB, nameB)
        tab("Événements").tap()
        sleep(4)
        let ai = webButton("label BEGINSWITH %@", "Créer un événement avec l'IA")
        let onHome = ai.waitForExistence(timeout: 30)
        verdict("c) « ✨ Avec l'IA » sur l'accueil des Événements", onHome)
        if onHome {
            ai.tap()
        } else {
            app.terminate()
            app = XCUIApplication()
            app.launchEnvironment["PARTY_DEBUG_AI_EVENT"] = "tips"
            app.launch()
        }
        let text = app.textViews["ai-text"]
        verdict("c) écran « Créer avec l'IA »", text.waitForExistence(timeout: 20))
        record("c-ia")
        text.tap()
        app.typeText("Raclette de recette samedi prochain à 19 h chez moi")
        app.buttons["Envoyer"].firstMatch.tap()
        let title = app.staticTexts.matching(NSPredicate(format: "label CONTAINS %@", "Utiliser l'IA de Party")).firstMatch
        let sheet = title.waitForExistence(timeout: 20)
        sleep(1)
        record("c-ia-accord")
        // Le texte de l'accord et sa note (AIConsent.text / footnote), pas l'écran derrière la feuille.
        let body = any("label BEGINSWITH %@", "Quand tu utilises l'IA")
        let foot = any("label BEGINSWITH 'Jamais ton numéro'")
        let words = [title, body, foot].filter(\.exists).map(\.label).joined(separator: " ")
        let lower = words.lowercased()
        append("verdicts.txt", "   (texte de l'accord : \(words))\n")
        verdict("c) feuille d'accord IA ouverte", sheet && body.exists)
        verdict("c) accord de l'app : ni « avis » ni « GitHub »", body.exists && !lower.contains("avis") && !lower.contains("github"))
        verdict("c) accord de l'app : « Créer avec l'IA » et le Pot commun, rien d'autre", words.contains("Créer avec l'IA")
                && words.contains("Pot commun") && !words.contains("Modifier") && !words.contains("Ton avis"))
        let accept = app.buttons["event-ai-accept"]
        guard accept.exists else { return }
        accept.tap()
        let error = app.descendants(matching: .any)["ai-error"]
        let refused = error.waitForExistence(timeout: 40)
        sleep(2)
        record("c-ia-apres-accord")
        // Sans clé IA en local : on s'arrête au premier refus du serveur (message lisible, jamais technique).
        append("verdicts.txt", "   (après l'accord : \(refused ? error.label : "pas de message d'erreur") )\n")
        let close = app.buttons.matching(NSPredicate(format: "label IN {'Fermer', 'Annuler'}")).firstMatch
        if close.exists { close.tap() }
    }

    // MARK: d) Clavier : formulaire « + Proposer », champ Titre puis « Chercher un lieu », au-dessus du clavier (jamais publié)

    func testI_KeyboardOnTheProposeForm() {
        ready(phoneB, nameB)
        tab("Événements").tap()
        sleep(4)
        let propose = webButton("label CONTAINS 'Proposer' OR label == '+'")
        guard propose.waitForExistence(timeout: 30) else { return verdict("d) « + Proposer »", false) }
        propose.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
        sleep(3)
        let simple = webButton("label CONTAINS 'Simple'")
        if simple.exists, simple.isHittable { simple.tap(); sleep(1) }
        record("d-formulaire")
        let title = app.webViews.textFields.firstMatch
        verdict("d) champ Titre", title.waitForExistence(timeout: 15))
        title.tap()
        let keyboard = app.keyboards.firstMatch
        _ = keyboard.waitForExistence(timeout: 10)
        app.typeText("[QA] V1 Clavier (jamais publié)")
        sleep(2)
        record("d-titre-clavier")
        let top1 = keyboard.exists ? keyboard.frame.minY : app.frame.maxY
        verdict("d) Titre visible au-dessus du clavier", keyboard.exists && title.frame.maxY <= top1 + 1 && title.frame.minY >= 0,
                "titre \(Int(title.frame.minY))→\(Int(title.frame.maxY)), clavier \(Int(top1))")
        let place = app.webViews.textFields.matching(NSPredicate(format: "label CONTAINS 'Chercher un lieu' OR placeholderValue CONTAINS 'Chercher un lieu'")).firstMatch
        let done = app.toolbars.buttons
        if keyboard.exists, done.count > 0 { done.element(boundBy: done.count - 1).tap() }
        sleep(1)
        for _ in 0..<10 where !(place.exists && place.isHittable && place.frame.midY > app.frame.height * 0.5) { drag(from: 0.65, to: 0.45) }
        guard place.exists else { return verdict("d) champ « Chercher un lieu »", false) }
        place.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
        _ = keyboard.waitForExistence(timeout: 10)
        sleep(2)
        record("d-lieu-clavier")
        let top2 = keyboard.exists ? keyboard.frame.minY : app.frame.maxY
        verdict("d) « Chercher un lieu » visible au-dessus du clavier", keyboard.exists && place.frame.maxY <= top2 + 1
                && place.frame.minY >= app.webViews.firstMatch.frame.minY, "lieu \(Int(place.frame.minY))→\(Int(place.frame.maxY)), clavier \(Int(top2))")
        app.terminate()  // rien n'est enregistré ni publié
    }

    // MARK: c7) Réglages : suppression du compte visible (non confirmée), CGU et confidentialité qui s'ouvrent

    func testJ_Settings() {
        ready(phoneB, nameB)
        tab("Réglages").tap()
        sleep(2)
        var seen = Set<String>()
        for i in 0..<4 {
            seen.formUnion(shownLabels())
            record("c-reglages-\(i)")
            app.swipeUp(velocity: .slow)
        }
        for _ in 0..<5 { app.swipeDown(velocity: .fast) }
        let gone = ["Mes amis dans Party", "Mes stats de jeu", "Bulle de Zicou", "Pronos", "Agenda", "Ton avis", "Retours",
                    "Invités et messages", "Admin de la soirée"].filter { seen.contains($0) }
        verdict("c) Réglages sans ligne d'une fonction DEHORS", gone.isEmpty, gone.joined(separator: ", "))
        let kept = ["Notifications", "Pot commun", "Confidentialité", "Gérer mon compte", "Se déconnecter"].filter { !seen.contains($0) }
        verdict("c) Réglages : lignes gardées présentes", kept.isEmpty, kept.isEmpty ? "" : "absentes : \(kept.joined(separator: ", "))")
        // Notifications : aucun interrupteur des Jeux, de la Musique ni de Zicou.
        openRow("Notifications")
        record("c-notifications")
        var notes = Set<String>()
        for _ in 0..<5 { notes.formUnion(shownLabels()); app.swipeUp(velocity: .slow) }
        record("c-notifications-bas")
        let noisy = notes.filter { l in ["Jeux", "Musique", "Zicou", "Ton titre", "Pronos", "Agenda", "Souvenirs", "avis"].contains { l.contains($0) } }
        append("verdicts.txt", "   (Notifications, interrupteurs à recouper avec #if BETA || E2E_HOOKS : \(noisy.sorted().joined(separator: " | ")))\n")
        back()
        openRow("Gérer mon compte")
        let delete = app.buttons["delete-account"]
        for _ in 0..<6 where !(delete.exists && delete.isHittable) { app.swipeUp(velocity: .slow) }
        record("c-gerer-mon-compte")
        verdict("c) suppression du compte visible (non touchée)", delete.exists)
        back()
        openRow("Confidentialité")
        record("c-confidentialite", legal: true)
        verdict("c) politique de confidentialité ouverte", app.navigationBars["Confidentialité"].exists || any("label BEGINSWITH 'Vendredi Party · Mise à jour'").exists)
        for i in 0..<3 { app.swipeUp(velocity: .fast); record("c-confidentialite-\(i)", legal: true) }
        for _ in 0..<6 { app.swipeDown(velocity: .fast) }
        // « Conditions d'utilisation » est en haut de la page (section « Mes choix ») : on la laisse se poser puis on la
        // touche par ses coordonnées (en défilant pour la « rendre touchable », la liste la sortait de l'écran et de l'arbre).
        let terms = app.buttons["terms"]
        if !terms.waitForExistence(timeout: 5) { for _ in 0..<3 { app.swipeDown(velocity: .fast) } }
        sleep(1)
        if terms.waitForExistence(timeout: 5) { terms.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap() }
        let termsOpen = app.navigationBars["Conditions d'utilisation"].waitForExistence(timeout: 10)
        record("c-cgu", legal: true)
        verdict("c) conditions d'utilisation ouvertes", termsOpen)
        for i in 0..<2 { app.swipeUp(velocity: .fast); record("c-cgu-\(i)", legal: true) }
    }

    /// Une ligne des Réglages, amenée au-dessus de la barre d'onglets puis touchée par ses coordonnées (comme signOut).
    private func openRow(_ title: String) {
        tab("Réglages").tap()
        for _ in 0..<5 { app.swipeDown(velocity: .fast) }
        let cell = app.staticTexts[title].firstMatch
        let barTop = app.tabBars.firstMatch.exists ? app.tabBars.firstMatch.frame.minY : app.frame.maxY
        for _ in 0..<8 where !(cell.exists && cell.frame.minY > 120 && cell.frame.maxY < barTop - 12) { app.swipeUp(velocity: .slow) }
        guard cell.exists else { return verdict("c) ligne « \(title) »", false) }
        cell.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
        sleep(3)
    }

    private func back() {
        let button = app.navigationBars.buttons["Réglages"].exists ? app.navigationBars.buttons["Réglages"] : app.navigationBars.buttons.firstMatch
        if button.exists { button.tap() }
        sleep(1)
    }

    // MARK: K) Verrou natif : l'app SANS E2E_HOOKS (comme l'App Store et la BETA), mêmes onglets, mêmes notifications

    func testK_LockedBuildTabsAndNotifications() throws {
        try XCTSkipUnless(env["V1_LOCKED"] == "1", "Build sans E2E_HOOKS seulement (TEST_RUNNER_V1_LOCKED=1)")
        app = XCUIApplication()
        app.launch()  // aucun PARTY_DEBUG_JS dans ce build : rien n'est injecté
        let settings = app.tabBars.buttons.matching(NSPredicate(format: "label IN {'Réglages', 'Se connecter'}")).firstMatch
        XCTAssertTrue(settings.waitForExistence(timeout: 120), "barre d'onglets")  // machine chargée : lancement lent
        let expected = app.tabBars.buttons["Réglages"].exists ? Self.signedIn : Self.signedOut
        let ok = waitTabs(expected)
        record("k-onglets-verrou-natif")
        verdict("a) [build distribué] onglets", ok, "\(tabLabels)")
        guard expected == Self.signedIn else { return }
        for (name, title, url) in [("jeu", "[QA] V1 Verrou partie", "/?tab=games&game=1234"),
                                   ("musique", "[QA] V1 Verrou titre", "/?tab=music"),
                                   ("soiree", "[QA] V1 Verrou soirée", "/?pin=123456"),
                                   ("avis", "[QA] V1 Verrou avis", "/?tab=feedback")] {
            tab("Événements").tap()
            let shown = pushAndTap("verrou-\(name)", title: title, url: url)
            verdict("b) [build distribué] notification \(name) affichée et touchée", shown)
            if shown { expectEventsHome("[build distribué] notification \(name)") }
        }
    }
}

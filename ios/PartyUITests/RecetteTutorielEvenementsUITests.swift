import XCTest

/// Recette RÉELLE de la partie Événements du tutoriel de la revue Apple (docs/app-store/tutoriel-reviewer-fr.md §3, notes
/// B4.2-B4.13, partie A « TRY IT 1-2 »), dans le simulateur, configuration Release comme l'App Store : serveur Party local
/// branché sur la base de TEST, drapeaux de la prod. Données préparées avant (script de recette) :
/// « [QA] Soirée démo » (sur invitation, billets QR allumés, forum allumé, covoiturage éteint, sans prix) créée par TUTO_ORGA
/// (rôle Organisateur), TUTO_APPLE co-organisateur et invité (Guest+, CGU pas encore acceptées : comme Apple-test),
/// TUTO_MEMBRE invité (compte neuf) ; groupe « [QA] Démo Apple » (organisateur + co-organisateur).
/// Chaque écran : capture + arbre d'accessibilité dans TUTO_DIR ; tout texte suspect ou toute fonction absente de l'app
/// App Store (Souvenirs, couverture, Pronos, bar, « ✨ IA », « Modifier avec l'IA », Zicou, onglet Musique) va dans
/// anomalies.txt et fait échouer le test. Écarts au tutoriel (libellé, ordre) : ecarts.txt.
/// Rien n'est envoyé qui préviendrait l'équipe réelle de la base de TEST : « Signaler », « Bloquer », « Envoyer pour
/// validation » et le profil d'un compte neuf sont ouverts, photographiés, puis annulés.
///   TEST_RUNNER_TUTO_DIR=… TEST_RUNNER_TUTO_EVENT=<id> [TEST_RUNNER_TUTO_TITLE='[QA] Soirée démo']
///   [TEST_RUNNER_TUTO_GROUP='[QA] Démo Apple'] [TEST_RUNNER_TUTO_APPLE=0790000302] [TEST_RUNNER_TUTO_MEMBRE=0790000301]
///   [TEST_RUNNER_TUTO_ORGA=0790000303] xcodebuild test-without-building … (build Release, ENABLE_TESTABILITY=YES
///   PARTY_SWIFT_CONDITIONS=E2E_HOOKS PARTY_BASE_URL=http://127.0.0.1:<port>)
///   -only-testing:PartyUITests/RecetteTutorielEvenementsUITests/<test> : un test à la fois, dans l'ordre des noms ;
///   test0 et test6 / test7 sur une app neuve (autre compte), test1 à test5 dans la même installation (compte TUTO_APPLE).
/// Numéros : seulement ceux à code fixe de TestPhones (jamais un vrai SMS), refusés avant d'être tapés sinon.
/// Écrite par la recette native du 16.12.2026 (BETA 237), libellés alignés sur develop a56d2283 (fiche, formulaire).
final class RecetteTutorielEvenementsUITests: XCTestCase {
    private let env = ProcessInfo.processInfo.environment
    private var dir: URL!
    private var app: XCUIApplication!
    private var prefix = "x"
    private var step = 0

    private var event: String { env["TUTO_EVENT"] ?? "" }
    private var title: String { env["TUTO_TITLE"] ?? "[QA] Soirée démo" }
    private var group: String { env["TUTO_GROUP"] ?? "[QA] Démo Apple" }

    /// Textes qu'un examinateur ne doit jamais voir (valeurs JS, erreurs brutes, fonctions éteintes).
    static let suspicious = ["undefined", "NaN", "[object Object]", "Bientôt", "Invalid Date", "The operation couldn",
                             "The Internet connection", "Error Domain", "Could not connect", "TypeError", "null"]
    /// Absents de l'app App Store (BETA = copie exacte) : regex sur les libellés et valeurs.
    /// « couverture » : celle d'un événement (éditeur absent de l'app) ; la photo d'un GROUPE devient sa couverture (permis).
    static let notInStore = [#"Souvenirs"#, #"(?i)couverture(?! du groupe)"#, #"Pronos?\b"#, #"(?i)\bbar\b"#, #"✨ IA\b"#,
                             #"Modifier avec l[’']IA"#, #"Zicou"#, #"Compagnon"#, #"📅 Agenda"#, #"🍻|🍺|🥃|🍸|🍹|🍷"#]

    override func setUpWithError() throws {
        guard let path = env["TUTO_DIR"], !event.isEmpty else { throw XCTSkip("Recette à la demande (TUTO_DIR, TUTO_EVENT)") }
        dir = URL(fileURLWithPath: path)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        continueAfterFailure = true
        addUIInterruptionMonitor(withDescription: "Alertes d'iOS") { alert in
            // Notifications et Photos : autorisées ; Contacts, position : refusées. Calendrier : géré par le test.
            for label in ["Autoriser", "Allow", "Autoriser l’accès complet", "Ne pas autoriser", "Don’t Allow"] where alert.buttons[label].exists {
                alert.buttons[label].tap()
                return true
            }
            return false
        }
    }

    // MARK: Outils

    /// Textes montrés (libellés, valeurs, textes d'aide) d'un arbre d'accessibilité, jamais les identifiants de code.
    private func shownTexts(_ tree: String) -> [String] {
        let regex = try! NSRegularExpression(pattern: #"(?:label|value|placeholderValue): '([^']*)'"#)
        var texts: [String] = []
        for line in tree.split(separator: "\n") {
            let text = String(line)
            for match in regex.matches(in: text, range: NSRange(text.startIndex..., in: text)) {
                if let range = Range(match.range(at: 1), in: text) { texts.append(String(text[range])) }
            }
        }
        return texts
    }

    private func record(_ name: String, strict: Bool = true) {
        step += 1
        let base = String(format: "%@-%02d-%@", prefix, step, name)
        sleep(1)
        try? app.screenshot().pngRepresentation.write(to: dir.appendingPathComponent("\(base).png"))
        let tree = app.debugDescription
        try? tree.write(to: dir.appendingPathComponent("\(base).txt"), atomically: true, encoding: .utf8)
        guard strict else { return }
        for text in Set(shownTexts(tree)) {
            for word in Self.suspicious where text.contains(word) {
                // « null » seulement en mot isolé (jamais dans « annuler »).
                if word == "null", text.range(of: #"\bnull\b"#, options: .regularExpression) == nil { continue }
                fail("\(base) : « \(word) » dans « \(text) »")
            }
            for pattern in Self.notInStore where text.range(of: pattern, options: .regularExpression) != nil {
                fail("\(base) : absent de l'app App Store, mais vu (\(pattern)) : « \(text) »")
            }
        }
        if app.tabBars.buttons["Musique"].exists { fail("\(base) : onglet Musique hors d'une soirée") }
    }

    private func fail(_ note: String, file: StaticString = #filePath, line: UInt = #line) {
        append("anomalies.txt", note + "\n")
        XCTFail(note, file: file, line: line)
    }

    /// Écart au tutoriel (libellé, ordre, bouton) : noté, le test continue.
    private func gap(_ note: String) {
        append("ecarts.txt", "\(prefix) : \(note)\n")
    }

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

    private func launch(fresh: Bool = false, js: String = "") {
        app = XCUIApplication()
        var script = "localStorage.setItem('vp_install_dismissed','1');"
        if fresh { script = "if(!sessionStorage.tuto){sessionStorage.tuto='1';localStorage.clear();localStorage.setItem('vp_install_dismissed','1');}" }
        // TUTO_JS : script de mesure ajouté pour un essai (ex. hauteurs de la page clavier ouvert), jamais nécessaire.
        app.launchEnvironment["PARTY_DEBUG_JS"] = script + js + (env["TUTO_JS"] ?? "")
        app.launchEnvironment["PARTY_CLEAR_CHATS_CACHE"] = "1"
        app.launch()
    }

    private func tab(_ label: String) -> XCUIElement {
        app.tabBars.buttons[label].exists ? app.tabBars.buttons[label]
            : app.buttons.matching(NSPredicate(format: "label == %@", label)).firstMatch
    }

    /// Élément de la page (vue web) dont le libellé contient ce texte.
    private func web(_ text: String) -> XCUIElement {
        app.webViews.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", text)).firstMatch
    }

    private func webButton(_ format: String, _ args: CVarArg...) -> XCUIElement {
        let predicate = NSPredicate(format: format, argumentArray: args.map { $0 as Any })
        let buttons = app.webViews.buttons.matching(predicate)
        return buttons.firstMatch.exists ? buttons.firstMatch : app.webViews.links.matching(predicate).firstMatch
    }

    private var webFrame: CGRect {
        let view = app.webViews.firstMatch
        var frame = view.exists ? view.frame : app.frame
        if app.tabBars.firstMatch.exists { frame.size.height = min(frame.maxY, app.tabBars.firstMatch.frame.minY) - frame.minY }
        return frame
    }

    private func onScreen(_ element: XCUIElement) -> Bool {
        guard element.exists else { return false }
        let f = element.frame, v = webFrame
        // Le centre de l'élément dans la partie visible de la page (sous l'en-tête, au-dessus de la barre d'onglets).
        // En-tête collant de la page (« ‹ Événements », titre du formulaire) : ~120 points en haut.
        return f.height > 0 && f.midY >= v.minY + 140 && f.midY <= v.maxY - 24
    }

    /// Amène l'élément à l'écran par de vrais glissers (doigt sur la page), vers le bas puis vers le haut.
    @discardableResult
    private func reveal(_ element: XCUIElement, timeout: TimeInterval = 15) -> Bool {
        guard element.waitForExistence(timeout: timeout) else { return false }
        for _ in 0..<12 where !onScreen(element) {
            let v = webFrame
            let start = app.coordinate(withNormalizedOffset: .zero).withOffset(CGVector(dx: v.midX, dy: v.minY + v.height * 0.7))
            let end = app.coordinate(withNormalizedOffset: .zero).withOffset(CGVector(dx: v.midX, dy: v.minY + v.height * 0.35))
            if element.frame.midY > v.maxY - 24 { start.press(forDuration: 0.05, thenDragTo: end) } else { end.press(forDuration: 0.05, thenDragTo: start) }
            usleep(600_000)
        }
        return onScreen(element)
    }

    private func tapWeb(_ element: XCUIElement, _ what: String, timeout: TimeInterval = 15, header: Bool = false) -> Bool {
        // Bouton de l'en-tête collant (« + Proposer », « Modifier ») : touché sur place.
        if header, element.waitForExistence(timeout: timeout), element.frame.midY >= 0, element.frame.midY < 140 {
            element.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
            return true
        }
        guard reveal(element, timeout: timeout) else {
            fail("\(prefix) : « \(what) » introuvable à l'écran")
            return false
        }
        element.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
        return true
    }

    private func toTop() {
        for _ in 0..<6 { app.swipeDown(velocity: .fast) }
    }

    /// Réglages › « Se connecter » (ligne de la liste au libellé « Se connecter, Avec ton numéro… »).
    private func openSignInRow() {
        guard !app.textFields["login-phone"].exists else { return }
        let entry = app.descendants(matching: .any).matching(NSPredicate(format: "label BEGINSWITH 'Se connecter, '")).firstMatch
        let row = entry.waitForExistence(timeout: 15) ? entry : app.cells.staticTexts["Se connecter"].firstMatch
        if row.exists { row.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap() }
    }

    private func signIn(_ phone: String) {
        guard TestPhones.check(phone) else { return }
        let settings = app.buttons.matching(NSPredicate(format: "label IN {'Réglages', 'Se connecter'}")).firstMatch
        XCTAssertTrue(settings.waitForExistence(timeout: 30), "onglet Réglages / Se connecter")
        if tab("Discussions").exists { return }  // déjà connecté (même installation)
        settings.tap()
        sleep(2)
        openSignInRow()
        let field = app.textFields["login-phone"]
        guard field.waitForExistence(timeout: 15) else { return fail("\(prefix) : champ du numéro absent") }
        field.tap()
        app.typeText(phone)
        record("connexion-numero")
        app.sendLoginCode()
        let code = app.textFields["login-code"]
        guard code.waitForExistence(timeout: 30) else { return fail("\(prefix) : champ du code absent") }
        code.tap()
        app.typeText("123456")
        XCTAssertTrue(tab("Discussions").waitForExistence(timeout: 30), "connecté : onglet Discussions")
        sleep(2)
        record("connexion-faite")
    }

    /// Barre d'onglets native (tutoriel §1) : Jeux, Événements, Discussions, Réglages ; pas de Musique hors soirée.
    private func checkTabBar(signedIn: Bool) {
        let bar = app.tabBars.firstMatch
        guard bar.waitForExistence(timeout: 20) else { return fail("\(prefix) : barre d'onglets NATIVE (UITabBar) absente") }
        let labels = bar.buttons.allElementsBoundByIndex.map(\.label)
        append("onglets.txt", "\(prefix) : \(labels)\n")
        let expected = signedIn ? ["Jeux", "Événements", "Discussions", "Réglages"] : ["Jeux", "Événements", "Se connecter"]
        if labels != expected { gap("onglets \(labels), le tutoriel §1 dit \(expected)") }
    }

    /// Sur la fiche de l'événement de la démo (jamais sur la liste : ses cartes ont leurs propres « Présent à … »).
    private var onFiche: Bool {
        // Repère de la fiche : « Signaler cet événement » (invités) ou « ZONE ORGANISATEUR » (créateur : pas de signalement).
        (web("Signaler cet événement").exists || web("ZONE ORGANISATEUR").exists)
            && !app.webViews.links.matching(NSPredicate(format: "label BEGINSWITH %@", title + ",")).firstMatch.exists
    }

    /// Avant toute action de la fiche : sinon le test s'arrête (une action ne doit jamais toucher un autre événement).
    private func requireFiche(_ what: String) -> Bool {
        if onFiche { return true }
        record("pas-sur-la-fiche-\(what)", strict: false)
        fail("\(prefix) : pas sur la fiche de « \(title) » avant « \(what) » : action annulée")
        return false
    }

    /// Événements › la carte « [QA] Soirée démo » de « À venir » (lien « titre, date ») › sa fiche. Si la carte ne
    /// s'ouvre pas : noté, puis le lien de l'événement (?tab=events&event=<id>, celui des notifications).
    @discardableResult
    private func openEvent() -> Bool {
        tab("Événements").tap()
        sleep(4)
        let card = app.webViews.links.matching(NSPredicate(format: "label BEGINSWITH %@", title + ",")).firstMatch
        if card.waitForExistence(timeout: 30) {
            if reveal(card) { card.coordinate(withNormalizedOffset: CGVector(dx: 0.3, dy: 0.3)).tap() }
        } else {
            gap("liste : carte « \(title) » absente de « À venir »")
        }
        if !web("Ajouter à mon agenda").waitForExistence(timeout: 20) {
            record("carte-ne-s-ouvre-pas", strict: false)
            gap("la carte « \(title) » ne s'ouvre pas au toucher : ouverte par son lien")
            app.terminate()
            launch(js: "if(!sessionStorage.fiche){sessionStorage.fiche='1';location.replace('/?tab=events&event=\(event)');}")
            guard web("Ajouter à mon agenda").waitForExistence(timeout: 40) else { fail("\(prefix) : fiche introuvable"); return false }
        }
        sleep(2)
        toTop()
        return onFiche
    }

    /// Repères de la fiche dans l'ordre du tutoriel §3.2 (develop a56d2283) : « Ta présence » (organisation), puis la carte
    /// Discussion avant Invités ; « Itinéraire » seulement pour un lieu avec adresse (la démo n'en a pas) ; le billet n'existe
    /// qu'après « Présent » et la remise ; « Signaler cet événement » absent pour le créateur.
    static let ficheOrder = ["À propos", "Ajouter à mon agenda", "Ta présence", "Ouvrir la discussion", "Invités",
                             "Qui vient", "Qui amène quoi", "Signaler cet événement", "ZONE ORGANISATEUR"]

    /// Ordre des sections de la fiche (tutoriel §3.2), d'après la position de chaque repère dans la page.
    private func checkOrder(_ marks: [String]) {
        var seen: [(String, CGFloat)] = []
        for mark in marks {
            let element = web(mark)
            if element.exists { seen.append((mark, element.frame.minY)) } else { gap("fiche : « \(mark) » absent (tutoriel §3.2)") }
        }
        append("ordre-fiche.txt", "\(prefix) : " + seen.map { "\($0.0)@\(Int($0.1))" }.joined(separator: " · ") + "\n")
        for (a, b) in zip(seen, seen.dropFirst()) where b.1 < a.1 {
            gap("fiche : « \(b.0) » est AU-DESSUS de « \(a.0) » (tutoriel §3.2 : l'inverse)")
        }
    }

    /// « Envoyer une photo » de la barre de saisie native (PhotosPicker ; « chat-photo » est la photo d'une bulle).
    private var photoButton: XCUIElement {
        app.buttons.matching(NSPredicate(format: "label == 'Envoyer une photo' OR identifier == 'photo'")).firstMatch
    }

    private func closeSheets() {
        for label in ["Fermer", "Close", "Annuler", "Cancel", "OK", "Terminé"] {
            let b = app.buttons[label].firstMatch
            if b.exists, b.isHittable { b.tap(); sleep(1); return }
        }
    }

    // MARK: test0 — compte neuf (TUTO_MEMBRE) : premier lancement, connexion, « Profil à compléter » (photographié, pas enregistré)

    func test0NewAccount() {
        prefix = "t0-neuf"
        launch(fresh: true)
        sleep(8)
        record("premier-lancement")
        checkTabBar(signedIn: false)
        tab("Événements").tap(); sleep(4); record("visiteur-evenements")
        signIn(env["TUTO_MEMBRE"] ?? "0790000301")
        checkTabBar(signedIn: true)
        let row = app.staticTexts["Profil à compléter"].firstMatch
        if row.waitForExistence(timeout: 20) {
            record("reglages-profil-a-completer")
            row.tap()
            let first = app.collectionViews.textFields["profile-first"].firstMatch
            if first.waitForExistence(timeout: 15) {
                record("mon-profil-vide")
                first.tap(); app.typeText("Membre")
                app.collectionViews.textFields["profile-last"].firstMatch.tap(); app.typeText("Recette")
                let nickname = app.collectionViews.textFields["profile-nickname"].firstMatch
                for _ in 0..<5 where !(nickname.exists && nickname.isHittable) { app.collectionViews.firstMatch.swipeUp(velocity: .slow) }
                if nickname.exists { nickname.tap(); app.typeText("QA Membre") }
                let tip = app.buttons.matching(NSPredicate(format: "label IN {'Continue', 'Continuer'}")).firstMatch
                if tip.exists { tip.tap() }
                record("mon-profil-rempli-NON-enregistre")
                // PAS « Enregistrer » : un profil qui devient complet prévient l'équipe RÉELLE de la base de TEST (« Nouveau compte »).
                if app.navigationBars.buttons["BackButton"].exists { app.navigationBars.buttons["BackButton"].tap() }
                else if app.navigationBars.buttons["Réglages"].exists { app.navigationBars.buttons["Réglages"].tap() }
                sleep(1)
            } else {
                fail("\(prefix) : « Mon profil » ne s'ouvre pas depuis « Profil à compléter »")
            }
        } else {
            record("profil-a-completer-absent")
            fail("\(prefix) : « Profil à compléter » absent pour un compte neuf (tutoriel §2)")
        }
        tab("Événements").tap(); sleep(5); record("neuf-evenements")
        let card = web(title)
        if card.waitForExistence(timeout: 15) {
            _ = tapWeb(card, "carte de l'invitation")
            sleep(4)
            record("neuf-fiche-invitation")
        } else {
            record("neuf-pas-de-carte")
        }
    }

    // MARK: test1 — TRY IT 1 côté co-organisateur (TUTO_APPLE) : liste, fiche, « Présent », billet QR

    func test1CoorganizerTicket() {
        prefix = "t1-apple"
        launch(fresh: true)
        sleep(6)
        signIn(env["TUTO_APPLE"] ?? "0790000302")
        checkTabBar(signedIn: true)
        tab("Événements").tap()
        sleep(5)
        record("liste")
        // §3.1 : pastilles, + Proposer, loupe, cloche, ✨ Avec l'IA.
        for pill in ["À venir", "Sondages", "Brouillons", "Passés", "Filtres"] where !web(pill).exists { gap("liste : pastille « \(pill) » absente (§3.1)") }
        if !webButton("label CONTAINS 'Proposer' OR label == '+'").exists { gap("liste : « + Proposer » absent (§3.1)") }
        if !webButton("label CONTAINS[c] 'avec l'").exists { gap("liste : « ✨ Avec l'IA » absent (§3.1)") }
        if !webButton("label CONTAINS[c] 'recherche' OR label CONTAINS[c] 'chercher'").exists { gap("liste : loupe (recherche) introuvable par son libellé") }
        if !webButton("label CONTAINS[c] 'activité' OR label CONTAINS[c] 'notifications'").exists { gap("liste : cloche (Activité) introuvable par son libellé") }
        openEvent()
        record("fiche-haut")
        // En-tête : 🔔 Sourdine ; Modifier seulement pour le créateur ou un rôle qui a le droit (§3.2 : le co-organisateur
        // Guest+ n'a pas Modifier, voulu) ; jamais « ✨ IA » dans l'app App Store.
        if !webButton("label CONTAINS[c] 'sourdine'").exists { gap("fiche : « 🔔 Sourdine » absent de l'en-tête (§3.2)") }
        if webButton("label CONTAINS 'Modifier'").exists { gap("fiche : « Modifier » montré au co-organisateur Guest+ (§3.2 : créateur ou droit)") }
        checkOrder(Self.ficheOrder)
        for i in 1...5 {
            app.swipeUp(velocity: .slow)
            record("fiche-bas-\(i)")
        }
        toTop()
        // §3.6 : Présent · Peut-être · Absent.
        for label in ["Peut-être", "Absent"] where !webButton("label == %@", label).exists { gap("réponse : bouton « \(label) » absent (§3.6)") }
        let present = webButton("label == 'Présent' OR label == '✓ Présent'")
        if requireFiche("Présent"), tapWeb(present, "Présent") {
            sleep(3)
            if app.buttons["terms-accept"].exists || web("J’accepte").exists { record("cgu-a-la-reponse") }
            record("present")
        }
        // §3.10 / TRY IT 1 : carte « Billets QR » › « Remettre à tous les présents », puis « Ton billet » › « Afficher › ».
        let handAll = webButton("label BEGINSWITH 'Remettre à tous les présents'")
        if requireFiche("Remettre"), tapWeb(handAll, "Remettre à tous les présents", timeout: 20) {
            sleep(2)
            record("remettre-confirmation")
            let confirm = webButton("label IN {'Remettre', 'Confirmer', 'Oui', 'Remettre les billets'} OR label BEGINSWITH 'Remettre 1'")
            if confirm.exists { confirm.tap() }
            sleep(4)
            record("billets-remis")
        }
        toTop()
        showTicket()
    }

    /// Carte « Ton billet » › « Afficher › » (bouton « Afficher ton billet à montrer à l'entrée ») : QR, badge Cartes Apple.
    private func showTicket() {
        let show = webButton("label BEGINSWITH 'Afficher ton billet'")
        if requireFiche("Afficher ton billet"), tapWeb(show, "Ton billet › Afficher ›", timeout: 20) {
            sleep(4)
            record("billet-qr")
            let wallet = app.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS 'Cartes Apple' OR label CONTAINS 'Apple Wallet'")).firstMatch
            append("billet.txt", "badge Cartes Apple : \(wallet.exists)\n")
            closeSheets()
            sleep(1)
            record("billet-ferme")
        }
    }

    // MARK: test1b — même compte, CGU pas encore acceptées (comme Apple-test) : discussion › infos › « Réglages de la
    // discussion » › description › Enregistrer : la feuille des CGU s'ouvre (« Plus tard » : la raison est dite), puis
    // « J'accepte » : la description part toute seule (contrôle du 16.12 ; avant : message générique, sans feuille).

    func test1bCoorganizerChatDescriptionTerms() {
        prefix = "t1b-apple"
        launch()
        signIn(env["TUTO_APPLE"] ?? "0790000302")
        openEvent()
        let open = webButton("label BEGINSWITH 'Ouvrir la discussion'")
        let top = webButton("label BEGINSWITH 'Discussion'")
        guard requireFiche("Discussion"), tapWeb(open.exists ? open : top, "Ouvrir la discussion") else { return }
        let field = app.descendants(matching: .any).matching(identifier: "chat-message").firstMatch
        guard field.waitForExistence(timeout: 30) else { record("discussion-pas-native"); return fail("\(prefix) : discussion native non ouverte") }
        app.buttons["event-chat-info"].tap()
        let settings = app.descendants(matching: .any).matching(identifier: "event-chat-settings").firstMatch
        _ = settings.waitForExistence(timeout: 10)
        for _ in 0..<6 where !(settings.exists && settings.isHittable) { app.swipeUp(velocity: .slow) }
        guard settings.exists else { record("infos-sans-reglages"); return fail("\(prefix) : « Réglages de la discussion » absent (co-organisateur)") }
        settings.tap()
        let text = app.descendants(matching: .any).matching(identifier: "event-chat-description").firstMatch
        guard text.waitForExistence(timeout: 10) else { record("reglages-sans-description"); return fail("\(prefix) : champ de la description absent") }
        text.tap()
        app.typeText("Code d'entrée 4521, parking derrière la maison.")
        let save = app.buttons["event-chat-description-save"]
        save.tap()
        let accept = app.buttons["terms-accept"]
        guard accept.waitForExistence(timeout: 15) else { record("pas-de-feuille-cgu"); return fail("\(prefix) : pas de feuille des CGU à l'enregistrement de la description") }
        record("description-feuille-cgu")
        app.buttons["terms-later"].tap()
        let later = app.descendants(matching: .any).matching(NSPredicate(format: "label BEGINSWITH 'Pour enregistrer la description'")).firstMatch
        XCTAssertTrue(later.waitForExistence(timeout: 5), "« Plus tard » : la raison s'affiche sous la description")
        record("description-plus-tard")
        save.tap()
        guard accept.waitForExistence(timeout: 15) else { return fail("\(prefix) : la feuille des CGU ne revient pas au nouvel essai") }
        accept.tap()
        let saved = app.descendants(matching: .any).matching(NSPredicate(format: "label == 'Enregistrée'")).firstMatch
        XCTAssertTrue(saved.waitForExistence(timeout: 15), "description enregistrée toute seule après « J'accepte »")
        record("description-enregistree")
        closeSheets()
        sleep(1)
        if app.buttons["event-chat-close"].exists { app.buttons["event-chat-close"].tap() }
    }

    // MARK: test2 — même compte : « Ajouter à mon agenda », discussion NATIVE (envoi, appui long, Signaler, Bloquer, photo)

    func test2CoorganizerAgendaAndChat() {
        prefix = "t2-apple"
        launch()
        signIn(env["TUTO_APPLE"] ?? "0790000302")
        openEvent()
        record("fiche-avec-billet")
        showTicket()
        toTop()
        let agenda = webButton("label CONTAINS 'Ajouter à mon agenda' OR label CONTAINS 'agenda'")
        if requireFiche("agenda"), tapWeb(agenda, "Ajouter à mon agenda") {
            sleep(4)
            record("agenda-apres-toucher", strict: false)
            let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
            for target in [app!, springboard] where target.alerts.firstMatch.exists {
                append("agenda.txt", "alerte : \(target.alerts.firstMatch.label) / boutons \(target.alerts.firstMatch.buttons.allElementsBoundByIndex.map(\.label))\n")
                let cancel = target.alerts.firstMatch.buttons.matching(NSPredicate(format: "label IN {'Annuler', 'Cancel', 'Ne pas autoriser', 'Don’t Allow'}")).firstMatch
                if cancel.exists { cancel.tap() }
            }
            sleep(2)
            if app.state != .runningForeground { append("agenda.txt", "l'app est passée derrière (\(app.state.rawValue))\n"); app.activate(); sleep(2) }
            record("agenda-retour")
        }
        // §3.13 : « 💬 Discussion » sous le titre ou carte Discussion › « Ouvrir la discussion » : écran NATIF (ConversationView).
        toTop()
        let open = webButton("label BEGINSWITH 'Ouvrir la discussion'")
        let top = webButton("label BEGINSWITH 'Discussion'")
        if !tapWeb(open.exists ? open : top, "Ouvrir la discussion") { return }
        let field = app.descendants(matching: .any).matching(identifier: "chat-message").firstMatch
        guard field.waitForExistence(timeout: 30) else { record("discussion-pas-native"); return fail("\(prefix) : discussion native non ouverte") }
        sleep(2)
        record("discussion-native")
        XCTAssertFalse(app.webViews.descendants(matching: .any).matching(identifier: "chat-message").firstMatch.exists,
                       "le champ Message n'est pas dans la page web (écran natif)")
        field.tap()
        app.typeText("Bonjour depuis la recette")
        app.buttons["chat-send"].tap()
        sleep(2)
        if app.buttons["terms-accept"].waitForExistence(timeout: 6) {
            record("cgu-premier-message")
            app.buttons["terms-accept"].tap()
            sleep(3)
        }
        record("message-envoye")
        // Appui long sur le message de l'organisateur : Répondre · Copier · Signaler (§4).
        let other = app.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS 'Bienvenue dans la discussion'")).firstMatch
        if other.waitForExistence(timeout: 10) {
            other.press(forDuration: 1.2)
            sleep(1)
            record("appui-long")
            for label in ["Répondre", "Copier", "Signaler"] where !app.buttons[label].exists { gap("appui long : « \(label) » absent (§4)") }
            if app.buttons["Signaler"].exists {
                app.buttons["Signaler"].tap()
                sleep(2)
                record("signaler-feuille")
                // PAS d'envoi (les modérateurs réels de la base de TEST seraient prévenus).
                closeSheets()
                if app.buttons["report-send"].exists { app.swipeDown(velocity: .fast) }
                sleep(1)
            } else {
                app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.15)).tap()
            }
        } else {
            fail("\(prefix) : message de l'organisateur introuvable dans la discussion native")
        }
        // Mini-profil (toucher le nom ou la photo) › Bloquer : confirmation photographiée, puis Annuler.
        let author = app.descendants(matching: .any).matching(NSPredicate(format: "label BEGINSWITH 'QA Orga'")).firstMatch
        if author.exists, author.isHittable {
            author.tap()
            sleep(2)
            record("mini-profil")
            let block = app.descendants(matching: .any).matching(identifier: "mini-profile-block").firstMatch
            if block.exists {
                block.tap()
                sleep(1)
                record("bloquer-confirmation")
                let cancel = app.buttons.matching(NSPredicate(format: "label IN {'Annuler', 'Cancel'}")).firstMatch
                if cancel.exists { cancel.tap() } else { app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.1)).tap() }
                sleep(1)
            } else {
                gap("mini-profil : « Bloquer » absent")
            }
            let close = app.descendants(matching: .any).matching(identifier: "mini-profile-close").firstMatch
            if close.exists { close.tap() } else { closeSheets() }
            sleep(1)
        } else {
            gap("discussion : nom de l'auteur (mini-profil) pas touchable")
        }
        // Photo : le choix s'ouvre, puis annulé (rien n'est envoyé).
        let photo = photoButton
        if photo.exists {
            photo.tap()
            sleep(3)
            record("photo-choix", strict: false)
            closeSheets()
            if app.navigationBars.buttons["Cancel"].exists { app.navigationBars.buttons["Cancel"].tap() }
            sleep(1)
        } else {
            gap("discussion : bouton « Envoyer une photo » absent")
        }
        record("discussion-avant-retour")
        let back = app.buttons["event-chat-close"]
        if back.exists { back.tap() } else { fail("\(prefix) : pas de « ‹ » pour quitter la discussion") }
        sleep(2)
        XCTAssertFalse(field.exists, "discussion refermée")
        record("retour-fiche")
    }

    // MARK: test3 — même compte : Invités › + Inviter › Plusieurs › Partager le lien… (feuille de partage d'iOS), retour liste

    func test3CoorganizerInviteShare() {
        prefix = "t3-apple"
        launch()
        signIn(env["TUTO_APPLE"] ?? "0790000302")
        openEvent()
        let invite = webButton("label == 'Inviter' OR label == '+ Inviter' OR label BEGINSWITH '+ Inviter'")
        guard requireFiche("Inviter"), tapWeb(invite, "+ Inviter") else { return }
        sleep(2)
        record("inviter-feuille")
        let several = webButton("label CONTAINS 'Plusieurs'")
        if tapWeb(several, "Plusieurs") {
            sleep(1)
            record("inviter-plusieurs")
        }
        let share = webButton("label BEGINSWITH 'Partager le lien'")
        if tapWeb(share, "Partager le lien…") {
            sleep(4)
            record("feuille-de-partage-ios", strict: false)
            let activity = app.otherElements["ActivityListView"].exists || app.collectionViews.cells.matching(NSPredicate(format: "label IN {'Copier', 'Copy', 'Messages'}")).firstMatch.exists
            append("partage.txt", "feuille de partage native visible : \(activity)\n")
            if !activity { gap("« Partager le lien… » : la feuille de partage d'iOS ne s'ouvre pas") }
            let close = app.buttons.matching(NSPredicate(format: "label IN {'Fermer', 'Close'}")).firstMatch
            if close.exists { close.tap() } else { app.swipeDown(velocity: .fast) }
            sleep(2)
            record("apres-partage")
        }
        closeSheets()
        // Retour : jamais coincé (‹ de la page, sinon l'onglet Événements).
        let back = webButton("label BEGINSWITH 'Retour' OR label == '‹' OR label CONTAINS 'Revenir'")
        if back.exists, back.isHittable { back.tap() } else { gap("fiche : pas de bouton « Retour » visible en haut à gauche"); tab("Événements").tap() }
        sleep(3)
        record("retour-liste")
        if !web("À venir").exists { fail("\(prefix) : retour à la liste impossible (coincé sur la fiche ?)") }
    }

    // MARK: test4 — TRY IT 2 : + Proposer › Sur invitation › groupe « Démo Apple · 2 » › Publier (sans validation)

    func test4CoorganizerCreatesForTheGroup() {
        prefix = "t4-apple"
        launch()
        signIn(env["TUTO_APPLE"] ?? "0790000302")
        tab("Événements").tap()
        sleep(4)
        // « + Proposer » de l'en-tête ; « + » seul en dernier recours (la bulle « + » de « Tes groupes » crée un GROUPE).
        let named = webButton("label CONTAINS 'Proposer'")
        let propose = named.waitForExistence(timeout: 10) ? named : webButton("label == '+'")
        guard tapWeb(propose, "+ Proposer", header: true) else { return }
        sleep(3)
        record("proposer")
        if !web("Simple").exists || !web("Avancé").exists { gap("formulaire : choix « Simple / Avancé » absent (§3.3)") }
        let simple = webButton("label CONTAINS 'Simple'")
        if simple.exists, simple.isHittable { simple.tap(); sleep(1) }
        let titleField = app.webViews.textFields.firstMatch
        if titleField.waitForExistence(timeout: 10) {
            titleField.tap()
            app.typeText("[QA] Créé dans l'app")
        } else {
            fail("\(prefix) : champ Titre introuvable")
        }
        record("formulaire-titre")
        // Clavier refermé (✓ de la barre au-dessus du clavier), sinon il couvre le bas du formulaire.
        let bar = app.toolbars.buttons
        if app.keyboards.firstMatch.exists, bar.count > 0 { bar.element(boundBy: bar.count - 1).tap(); sleep(1) }
        if app.keyboards.firstMatch.exists { app.webViews.staticTexts["Titre"].firstMatch.tap(); sleep(1) }
        // Par défaut « Publique + lien » : « Envoyer pour validation » (Guest+), JAMAIS touché ici.
        let send = webButton("label CONTAINS 'Envoyer pour validation'")
        if reveal(send, timeout: 8) { record("defaut-envoyer-pour-validation") } else { gap("formulaire : « Envoyer pour validation » pas vu par défaut (§3.3)") }
        let invited = webButton("label CONTAINS 'Sur invitation'")
        if tapWeb(invited, "Sur invitation") {
            sleep(1)
            record("sur-invitation")
        }
        let groupBox = web("\(group) · 2").exists ? web("\(group) · 2") : web(group)
        if tapWeb(groupBox, "groupe « \(group) · 2 »") {
            sleep(1)
            record("groupe-coche")
        }
        if !web("\(group) · 2").exists { gap("formulaire : le groupe ne s'affiche pas « \(group) · 2 » (§3.3 / TRY IT 2 : « Démo Apple · 2 »)") }
        let publish = webButton("label == 'Publier' OR label BEGINSWITH 'Publier'")
        if tapWeb(publish, "Publier") {
            sleep(3)
            if app.buttons["terms-accept"].exists || web("J’accepte").exists {
                record("cgu-publication")
                if app.buttons["terms-accept"].exists { app.buttons["terms-accept"].tap() } else { web("J’accepte").tap() }
                sleep(4)
            }
            record("publie")
            if web("En attente de validation").exists { fail("\(prefix) : l'événement réservé au groupe attend une validation (TRY IT 2 : « live at once »)") }
        }
    }

    // MARK: test4b — TRY IT 2 jusqu'au bout : titre et date préremplis par l'adresse (/event/new?title=…&start=…, le sélecteur
    // de date d'iOS n'est pas automatisé), puis « Sur invitation » › « [QA] Démo Apple · 2 » › « Publier » › CGU › fiche en ligne.

    func test4bPublishForTheGroup() {
        prefix = "t4b-apple"
        launch(fresh: true)
        sleep(6)
        signIn(env["TUTO_APPLE"] ?? "0790000302")
        app.terminate()
        let start = env["TUTO_START"] ?? "2027-01-14T19:00:00+01:00"
        let enc = { (s: String) in s.addingPercentEncoding(withAllowedCharacters: .alphanumerics) ?? s }
        launch(js: "addEventListener('load',()=>setTimeout(()=>PartyEvents.open('/events/event/new?title=\(enc("[QA] TRY IT 2 écran"))&start=\(enc(start))'),1500));")
        let send = app.webViews.buttons.matching(NSPredicate(format: "label == 'Envoyer pour validation'")).firstMatch
        guard send.waitForExistence(timeout: 60) else { record("formulaire-absent"); return fail("\(prefix) : formulaire prérempli absent") }
        sleep(2)
        record("formulaire-prerempli")
        let invited = webButton("label CONTAINS 'Sur invitation'")
        guard tapWeb(invited, "Sur invitation") else { return }
        sleep(1)
        let groupBox = web("\(group) · 2")
        guard tapWeb(groupBox, "groupe « \(group) · 2 »") else { return }
        sleep(1)
        record("groupe-coche")
        let publish = app.webViews.buttons.matching(NSPredicate(format: "label == 'Publier'")).firstMatch
        guard reveal(publish, timeout: 10), publish.label == "Publier" else { record("pas-de-publier"); return fail("\(prefix) : bouton exactement « Publier » absent") }
        // Erreur du formulaire nommée par sa section depuis a56d2283 : « Quand : début obligatoire ».
        if web("début obligatoire").exists { return fail("\(prefix) : la date préremplie n'est pas prise") }
        publish.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
        sleep(3)
        let acceptWeb = app.webViews.buttons.matching(NSPredicate(format: "label BEGINSWITH 'J’accepte' OR label BEGINSWITH \"J'accepte\"")).firstMatch
        if app.buttons["terms-accept"].waitForExistence(timeout: 6) || acceptWeb.exists {
            record("cgu-a-la-publication")
            if app.buttons["terms-accept"].exists { app.buttons["terms-accept"].tap() } else { acceptWeb.tap() }
            sleep(5)
        } else {
            gap("publication : pas de feuille des CGU (CGU retirées avant ce test)")
        }
        record("apres-publier")
        let online = web("Ajouter à mon agenda").waitForExistence(timeout: 30)
        record("fiche-publiee")
        if web("En attente de validation").exists || web("attend").exists && web("validation").exists {
            fail("\(prefix) : l'événement réservé au groupe attend une validation (TRY IT 2 : « live at once »)")
        }
        XCTAssertTrue(online, "fiche de l'événement publié")
    }

    // MARK: test5 — lien ?tab=events&event=<id>&chat=1 (celui des notifications) : discussion native, fiche derrière

    func test5ChatLink() {
        prefix = "t5-lien"
        launch(js: "if(!sessionStorage.lien){sessionStorage.lien='1';location.replace('/?tab=events&event=\(event)&chat=1');}")
        let field = app.descendants(matching: .any).matching(identifier: "chat-message").firstMatch
        if !field.waitForExistence(timeout: 40) { record("lien-pas-de-discussion"); return fail("\(prefix) : ?chat=1 n'ouvre pas la discussion native") }
        sleep(2)
        record("lien-discussion-native")
        // Photo de l'auteur (« Profil de QA Orga ») › mini-profil › Bloquer : confirmation photographiée, puis Annuler
        // (Bloquer prévient les modérateurs réels de la base de TEST : jamais confirmé ici).
        let avatar = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Profil de '")).firstMatch
        if avatar.waitForExistence(timeout: 10) {
            avatar.tap()
            sleep(3)
            record("mini-profil")
            let block = app.descendants(matching: .any).matching(identifier: "mini-profile-block").firstMatch
            if block.waitForExistence(timeout: 5) {
                block.tap()
                sleep(1)
                record("bloquer-confirmation")
                let cancel = app.buttons.matching(NSPredicate(format: "label IN {'Annuler', 'Cancel'}")).firstMatch
                if cancel.exists { cancel.tap() } else { app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.08)).tap() }
                sleep(1)
                record("bloquer-annule")
            } else {
                gap("mini-profil (natif) : « Bloquer » absent")
            }
            let close = app.descendants(matching: .any).matching(identifier: "mini-profile-close").firstMatch
            if close.exists { close.tap() } else { app.swipeDown(velocity: .fast) }
            sleep(1)
        } else {
            gap("discussion native : photo de l'auteur (mini-profil) introuvable")
        }
        // « Envoyer une photo » : le choix de photo d'iOS s'ouvre, puis Annuler (rien n'est envoyé).
        let photo = photoButton
        if photo.exists {
            photo.tap()
            sleep(3)
            record("photo-choix", strict: false)
            let cancel = app.buttons.matching(NSPredicate(format: "label IN {'Annuler', 'Cancel', 'Fermer', 'Close'}")).firstMatch
            if cancel.exists { cancel.tap() } else { app.swipeDown(velocity: .fast) }
            sleep(2)
        }
        record("lien-avant-retour")
        app.buttons["event-chat-close"].tap()
        sleep(2)
        record("lien-fiche-derriere")
        if !web("Signaler cet événement").exists && !web(title).exists { fail("\(prefix) : pas de fiche derrière la discussion") }
    }

    // MARK: test6 — membre simple invité (TUTO_MEMBRE, profil complété avant) : chiffres seulement, Peut-être, discussion

    func test6Member() {
        prefix = "t6-membre"
        launch(fresh: true)
        sleep(6)
        signIn(env["TUTO_MEMBRE"] ?? "0790000301")
        openEvent()
        record("fiche-membre")
        if web("ZONE ORGANISATEUR").exists { fail("\(prefix) : ZONE ORGANISATEUR montrée à un simple invité") }
        if webButton("label CONTAINS 'Modifier'").exists { fail("\(prefix) : « Modifier » montré à un simple invité") }
        if web("Remettre à tous les présents").exists { fail("\(prefix) : « Remettre à tous les présents » montré à un simple invité") }
        let maybe = webButton("label == 'Peut-être'")
        if requireFiche("Peut-être"), tapWeb(maybe, "Peut-être") {
            sleep(3)
            record("peut-etre")
        }
        for i in 1...4 {
            app.swipeUp(velocity: .slow)
            record("membre-bas-\(i)")
        }
        toTop()
        let invite = webButton("label == 'Inviter' OR label == '+ Inviter' OR label BEGINSWITH '+ Inviter'")
        if requireFiche("Inviter"), tapWeb(invite, "+ Inviter (invité)") {
            sleep(2)
            record("membre-inviter")
            closeSheets()
        }
        let open = webButton("label BEGINSWITH 'Ouvrir la discussion'")
        if tapWeb(open, "Ouvrir la discussion (Peut-être)") {
            let field = app.descendants(matching: .any).matching(identifier: "chat-message").firstMatch
            if field.waitForExistence(timeout: 30) {
                record("membre-discussion")
                app.buttons["event-chat-close"].tap()
                sleep(1)
            } else {
                record("membre-discussion-fermee")
                fail("\(prefix) : discussion pas ouverte pour un « Peut-être »")
            }
        }
    }

    // MARK: test8 — « Ne rate rien de cet événement » › Continuer : autorisation des notifications d'iOS (avant
    // NotificationColdStartUITests, même installation : la notification ?tab=events&event=<id>&chat=1 envoyée par simctl push)

    func test8EnableNotifications() {
        prefix = "t8-notif"
        launch()
        signIn(env["TUTO_ORGA"] ?? "0790000303")
        openEvent()
        let go = webButton("label == 'Continuer' OR label BEGINSWITH 'Activer les notifications'")
        guard requireFiche("Continuer"), tapWeb(go, "Ne rate rien de cet événement › Continuer") else { return }
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        let allow = springboard.alerts.buttons.matching(NSPredicate(format: "label IN {'Autoriser', 'Allow'}")).firstMatch
        if allow.waitForExistence(timeout: 10) {
            record("alerte-notifications-ios", strict: false)
            allow.tap()
        } else {
            gap("« Continuer » : pas d'alerte d'autorisation d'iOS")
        }
        sleep(3)
        record("notifications-allumees")
        if web("Ne rate rien de cet événement").exists { gap("le bandeau « Ne rate rien » reste affiché après l'autorisation") }
    }

    // MARK: test9 — app FERMÉE, toucher la notification d'un message de l'événement (url ?tab=events&event=<id>&chat=1,
    // envoyée de l'extérieur par `xcrun simctl push` avec le titre TUTO_NOTIF_TITLE) : la discussion NATIVE doit s'ouvrir
    // avec son champ « Message », jamais « Connecte-toi pour discuter » (compte connecté). Même installation que test8.

    func test9ColdStartChatNotification() {
        prefix = "t9-notif-froid"
        let title = env["TUTO_NOTIF_TITLE"] ?? "QA-Notif-1612"
        app = XCUIApplication()
        app.terminate()
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        let note = springboard.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", title)).firstMatch
        if !note.waitForExistence(timeout: 90) {
            let top = springboard.coordinate(withNormalizedOffset: CGVector(dx: 0.3, dy: 0.01))
            top.press(forDuration: 0.1, thenDragTo: springboard.coordinate(withNormalizedOffset: CGVector(dx: 0.3, dy: 0.7)))
        }
        guard note.waitForExistence(timeout: 10) else { return fail("\(prefix) : notification « \(title) » introuvable") }
        note.tap()
        XCTAssertTrue(app.wait(for: .runningForeground, timeout: 20), "l'app ne s'est pas ouverte")
        let field = app.descendants(matching: .any).matching(identifier: "chat-message").firstMatch
        let signIn = app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH 'Connecte-toi pour discuter'")).firstMatch
        let loading = app.descendants(matching: .any).matching(NSPredicate(format: "label == 'Chargement…'")).firstMatch
        record("au-premier-plan", strict: false)
        let run = env["TUTO_RUN"] ?? "1"
        // Relevé chaque seconde : « Connecte-toi pour discuter » ne doit JAMAIS s'afficher (avant le 16.12 : de 2 à 8 s).
        var firstField = -1, errorSeen: [Int] = [], loadingSeen: [Int] = []
        for t in 0...30 {
            if field.exists, firstField < 0 { firstField = t }
            if signIn.exists { errorSeen.append(t) }
            if loading.exists { loadingSeen.append(t) }
            if t == 2 || (firstField == t) { record("apres-\(t)s", strict: false) }
            if firstField >= 0 && t >= firstField + 3 { break }
            sleep(1)
        }
        append("notif-froid.txt", "essai \(run) : champ Message dès \(firstField) s · « Chargement… » vu à \(loadingSeen) s · « Connecte-toi pour discuter » vu à \(errorSeen) s\n")
        if !errorSeen.isEmpty { fail("\(prefix) : « Connecte-toi pour discuter » affiché à \(errorSeen) s alors que le compte est connecté") }
        XCTAssertTrue(field.exists, "champ Message de la discussion native après la notification")
    }

    // MARK: test7 — organisateur (TUTO_ORGA) : ZONE ORGANISATEUR, Scanner, Remettre le billet, Relancer, Modifier

    func test7Organizer() {
        prefix = "t7-orga"
        launch(fresh: true)
        sleep(6)
        signIn(env["TUTO_ORGA"] ?? "0790000303")
        openEvent()
        record("fiche-orga")
        checkOrder(Self.ficheOrder.filter { $0 != "Signaler cet événement" })  // on ne signale pas son propre événement
        for label in ["ZONE ORGANISATEUR", "Scanner les billets", "Billets QR"] where !web(label).exists { gap("organisateur : « \(label) » absent (§3.10)") }
        for i in 1...6 {
            app.swipeUp(velocity: .slow)
            record("orga-bas-\(i)")
        }
        toTop()
        let edit = webButton("label CONTAINS 'Modifier'")
        if requireFiche("Modifier"), tapWeb(edit, "Modifier", header: true) {
            sleep(4)
            record("modifier-formulaire")
            for i in 1...6 {
                app.swipeUp(velocity: .slow)
                record("modifier-bas-\(i)")
            }
            let cancel = webButton("label IN {'Annuler', 'Fermer', 'Retour'} OR label BEGINSWITH 'Retour'")
            if cancel.exists { cancel.tap() } else { tab("Événements").tap() }
            sleep(2)
            if app.alerts.firstMatch.exists { record("modifier-quitter-alerte"); app.alerts.firstMatch.buttons.firstMatch.tap() }
            record("modifier-ferme")
        }
    }
}

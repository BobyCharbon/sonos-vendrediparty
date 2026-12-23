import XCTest

/// VRAI essai du clavier dans l'app (16.12) : clavier ouvert sur une page (formulaire « + Proposer », recherche de la
/// feuille Inviter, champ en bas d'écran) ou dans l'onglet Discussions, le contenu va jusqu'au clavier, sans la bande sombre
/// vide d'avant : la barre d'onglets native prenait la hauteur du clavier EN PLUS de la sienne (iPhone 17 Pro : page 429 pt,
/// barre ‹ ˅ ✓ à 488, bande de 59 pt ; barre d'onglets remontée de 791 à 610). Après : page 478, bande 10 pt (marge de la
/// barre flottante d'iOS), barre d'onglets immobile à 791. Mesures (cadres de la vue web, de la barre d'onglets, du clavier
/// et de sa barre, hauteur visible de la page par une sonde visualViewport) dans $CLAVIER_DIR/mesures.txt.
/// Lot C2 (23.12) : un champ touché sous le futur clavier (« Chercher un lieu ») remonte au-dessus du clavier (ios-app.js).
/// Lancé à la main contre un serveur Party local branché sur la base de TEST (build Release, ENABLE_TESTABILITY=YES
/// PARTY_SWIFT_CONDITIONS=E2E_HOOKS PARTY_BASE_URL=http://127.0.0.1:<port>) :
///   TEST_RUNNER_CLAVIER_DIR=… TEST_RUNNER_CLAVIER_EVENT=<événement publié du compte> [TEST_RUNNER_CLAVIER_PHONE=0790000303]
///   xcodebuild test-without-building … -only-testing:PartyUITests/ClavierBandeUITests (test1 puis test2, même installation).
final class ClavierBandeUITests: XCTestCase {
    private let env = ProcessInfo.processInfo.environment
    private var dir: URL!
    private var app: XCUIApplication!
    private var prefix = "x"
    private var step = 0
    /// Bande tolérée entre le bas visible de la page et la barre du clavier : la marge transparente de la barre flottante.
    private let tolerance: CGFloat = 14

    private var event: String { env["CLAVIER_EVENT"] ?? "" }

    override func setUpWithError() throws {
        guard let path = env["CLAVIER_DIR"], !event.isEmpty else { throw XCTSkip("Essai réel à la demande (CLAVIER_DIR, CLAVIER_EVENT)") }
        dir = URL(fileURLWithPath: path)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        continueAfterFailure = true
        addUIInterruptionMonitor(withDescription: "Alertes d'iOS") { alert in
            for label in ["Autoriser", "Allow", "Ne pas autoriser", "Don’t Allow"] where alert.buttons[label].exists {
                alert.buttons[label].tap()
                return true
            }
            return false
        }
    }

    // MARK: Outils

    /// Sonde de la page : hauteur visible (visualViewport) lue par l'arbre d'accessibilité (image « lotcvv … »).
    private static let probe = """
    (function(){function put(){var d=document.getElementById('lotc-vv');if(!d){if(!document.body)return;d=document.createElement('div');\
    d.id='lotc-vv';d.setAttribute('role','img');d.style.cssText='position:fixed;left:0;top:0;width:4px;height:4px;pointer-events:none;\
    z-index:2147483647';document.body.appendChild(d);}var v=window.visualViewport;d.setAttribute('aria-label','lotcvv h='+\
    Math.round(v?v.height:innerHeight)+' top='+Math.round(v?v.offsetTop:0)+' ih='+innerHeight+' sy='+Math.round(scrollY));}\
    document.addEventListener('DOMContentLoaded',put);if(window.visualViewport){visualViewport.addEventListener('resize',put);\
    visualViewport.addEventListener('scroll',put);}addEventListener('resize',put);addEventListener('scroll',put);setInterval(put,300);})();
    """

    private func launch(js: String = "") {
        app = XCUIApplication()
        app.launchEnvironment["PARTY_DEBUG_JS"] = "localStorage.setItem('vp_install_dismissed','1');" + Self.probe + js
        app.launchEnvironment["PARTY_CLEAR_CHATS_CACHE"] = "1"
        app.launch()
    }

    private func append(_ text: String) {
        let url = dir.appendingPathComponent("mesures.txt")
        if let handle = try? FileHandle(forWritingTo: url) {
            handle.seekToEndOfFile()
            handle.write(text.data(using: .utf8)!)
            try? handle.close()
        } else {
            try? text.data(using: .utf8)!.write(to: url)
        }
    }

    private func shot(_ name: String) {
        step += 1
        let base = String(format: "%@-%02d-%@", prefix, step, name)
        try? app.screenshot().pngRepresentation.write(to: dir.appendingPathComponent("\(base).png"))
        try? app.debugDescription.write(to: dir.appendingPathComponent("\(base).txt"), atomically: true, encoding: .utf8)
    }

    private func r(_ f: CGRect) -> String {
        f.isEmpty ? "—" : String(format: "y %.0f→%.0f (h %.0f)", f.minY, f.maxY, f.height)
    }

    private var probeLabel: String {
        let probe = app.webViews.descendants(matching: .any).matching(NSPredicate(format: "label BEGINSWITH 'lotcvv'")).firstMatch
        return probe.exists ? probe.label : "sonde absente"
    }

    /// Hauteur visible de la page (visualViewport.height), en points.
    private var visibleHeight: CGFloat? {
        let label = probeLabel
        guard let range = label.range(of: #"h=(\d+)"#, options: .regularExpression) else { return nil }
        return CGFloat(Double(label[range].dropFirst(2)) ?? 0)
    }

    /// Barre ‹ ˅ ✓ d'un champ de page : la barre d'outils posée juste au-dessus des touches (jamais celle d'un écran natif).
    private var accessoryBar: CGRect? {
        let keyboard = app.keyboards.firstMatch
        guard keyboard.exists else { return nil }
        let keys = keyboard.frame
        return app.toolbars.allElementsBoundByIndex.map(\.frame)
            .filter { $0.height > 0 && $0.minY > keys.minY - 140 && $0.maxY <= keys.minY + 2 }
            .min { $0.minY < $1.minY }
    }

    /// Haut du clavier tel qu'on le voit : sa barre ‹ ˅ ✓ si elle existe, sinon les touches (l'élément « clavier » de
    /// XCUITest ne compte pas la rangée des suggestions : ~45 pt au-dessus des touches dans un écran natif).
    private var keyboardTop: CGFloat? {
        let keyboard = app.keyboards.firstMatch
        guard keyboard.exists else { return nil }
        return accessoryBar?.minY ?? keyboard.frame.minY
    }

    /// Mesure d'un état : cadres + bande entre le bas visible de la page et le clavier (nil sans clavier).
    @discardableResult
    private func measure(_ name: String, field: XCUIElement? = nil) -> CGFloat? {
        let web = app.webViews.firstMatch.exists ? app.webViews.firstMatch.frame : .zero
        let tab = app.tabBars.firstMatch.exists ? app.tabBars.firstMatch.frame : .zero
        let keyboard = app.keyboards.firstMatch.exists ? app.keyboards.firstMatch.frame : .zero
        let bar = accessoryBar ?? .zero
        var band: CGFloat?
        var line = "\(prefix) \(name) | écran h \(Int(app.frame.height)) | vue web \(r(web)) | onglets \(r(tab)) | clavier \(r(keyboard)) | barre ‹˅✓ \(r(bar)) | \(probeLabel)"
        if let top = keyboardTop, web.height > 0, accessoryBar != nil {
            // Bas visible de la page : le cadre de la vue web, ou moins si WebKit retire lui-même le clavier (sonde).
            let pageBottom = visibleHeight.map { min(web.maxY, web.minY + $0) } ?? web.maxY
            band = top - pageBottom
            line += String(format: " | bas visible de la page %.0f | BANDE %.0f pt", pageBottom, top - pageBottom)
        }
        if let field, field.exists {
            line += " | champ \(r(field.frame))"
            if let top = keyboardTop { line += String(format: " | champ au-dessus du clavier : %@", field.frame.maxY <= top + 1 ? "oui" : "NON") }
        }
        append(line + "\n")
        return band
    }

    private func tab(_ label: String) -> XCUIElement {
        app.tabBars.buttons[label].exists ? app.tabBars.buttons[label]
            : app.buttons.matching(NSPredicate(format: "label == %@", label)).firstMatch
    }

    private func web(_ text: String) -> XCUIElement {
        app.webViews.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", text)).firstMatch
    }

    private func webButton(_ format: String) -> XCUIElement {
        let predicate = NSPredicate(format: format)
        let buttons = app.webViews.buttons.matching(predicate)
        return buttons.firstMatch.exists ? buttons.firstMatch : app.webViews.links.matching(predicate).firstMatch
    }

    private func drag(from: CGFloat, to: CGFloat) {
        let view = app.webViews.firstMatch
        view.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: from))
            .press(forDuration: 0.05, thenDragTo: view.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: to)),
                   withVelocity: .slow, thenHoldForDuration: 0.1)
    }

    /// Ferme le clavier par le ✓ de sa barre (dernier bouton), sinon par un toucher en haut de la page.
    private func closeKeyboard() {
        let buttons = app.toolbars.buttons
        if app.keyboards.firstMatch.exists, buttons.count > 0 { buttons.element(boundBy: buttons.count - 1).tap() }
        if app.keyboards.firstMatch.exists { app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.12)).tap() }
        _ = app.keyboards.firstMatch.waitForNonExistence(timeout: 5)
        sleep(1)
    }

    /// Écran natif (fil d'une discussion) : le clavier se ferme en glissant le fil vers le bas.
    private func closeNativeKeyboard() {
        for _ in 0..<3 where app.keyboards.firstMatch.exists {
            app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.25))
                .press(forDuration: 0.05, thenDragTo: app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.75)))
            _ = app.keyboards.firstMatch.waitForNonExistence(timeout: 3)
        }
        sleep(1)
    }

    private func signIn(_ phone: String) {
        let settings = app.buttons.matching(NSPredicate(format: "label IN {'Réglages', 'Se connecter'}")).firstMatch
        XCTAssertTrue(settings.waitForExistence(timeout: 40), "onglet Réglages / Se connecter")
        if tab("Discussions").exists { return }  // déjà connecté (même installation)
        guard TestPhones.check(phone) else { return }
        settings.tap()
        sleep(2)
        if !app.textFields["login-phone"].exists {
            let entry = app.descendants(matching: .any).matching(NSPredicate(format: "label BEGINSWITH 'Se connecter, '")).firstMatch
            let row = entry.waitForExistence(timeout: 15) ? entry : app.cells.staticTexts["Se connecter"].firstMatch
            if row.exists { row.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap() }
        }
        let field = app.textFields["login-phone"]
        guard field.waitForExistence(timeout: 15) else { return XCTFail("champ du numéro absent") }
        field.tap()
        app.typeText(phone)
        sleep(1)
        // Écran NATIF à saisie, barre d'onglets visible : le bouton reste au-dessus du clavier.
        measure("connexion-numero (natif)", field: app.buttons["login-send"])
        shot("connexion-numero")
        app.sendLoginCode()
        let code = app.textFields["login-code"]
        guard code.waitForExistence(timeout: 30) else { return XCTFail("champ du code absent") }
        code.tap()
        app.typeText("123456")
        XCTAssertTrue(tab("Discussions").waitForExistence(timeout: 40), "connecté : onglet Discussions")
        sleep(2)
    }

    // MARK: test1 — formulaire « + Proposer » : champ Titre, puis un champ en bas d'écran

    func test1ProposeForm() {
        prefix = "t1"
        launch()
        signIn(env["CLAVIER_PHONE"] ?? "0790000303")
        tab("Événements").tap()
        sleep(4)
        let propose = webButton("label CONTAINS 'Proposer' OR label == '+'")
        XCTAssertTrue(propose.waitForExistence(timeout: 30), "« + Proposer » absent")
        propose.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
        sleep(3)
        let simple = webButton("label CONTAINS 'Simple'")
        if simple.exists, simple.isHittable { simple.tap(); sleep(1) }
        measure("formulaire sans clavier")
        shot("formulaire")
        let before = (app.webViews.firstMatch.frame, app.tabBars.firstMatch.exists ? app.tabBars.firstMatch.frame : .zero, visibleHeight)

        let title = app.webViews.textFields.firstMatch
        XCTAssertTrue(title.waitForExistence(timeout: 15), "champ Titre absent")
        title.tap()
        XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 10), "le clavier ne s'ouvre pas")
        app.typeText("[QA] Clavier")
        sleep(2)
        let band = measure("formulaire titre, clavier ouvert", field: title)
        shot("formulaire-titre-clavier")
        // La barre d'onglets ne bouge pas : derrière le clavier, au même endroit que clavier fermé (pas de saut).
        if !before.1.isEmpty { XCTAssertEqual(app.tabBars.firstMatch.frame, before.1, "clavier ouvert : la barre d'onglets a bougé") }
        XCTAssertNotNil(band, "mesure impossible (sonde ou clavier)")
        if let band { XCTAssertLessThanOrEqual(band, tolerance, "bande vide de \(band) pt entre la page et le clavier") }
        XCTAssertLessThanOrEqual(title.frame.maxY, (keyboardTop ?? .greatestFiniteMagnitude) + 1, "le champ Titre est caché par le clavier")

        closeKeyboard()
        measure("formulaire clavier fermé")
        shot("formulaire-clavier-ferme")
        let after = (app.webViews.firstMatch.frame, app.tabBars.firstMatch.exists ? app.tabBars.firstMatch.frame : .zero, visibleHeight)
        XCTAssertEqual(after.0, before.0, "la vue web ne revient pas à sa place")
        XCTAssertEqual(after.1, before.1, "la barre d'onglets ne revient pas à sa place")
        XCTAssertEqual(after.2, before.2, "la page ne retrouve pas sa hauteur")

        // Un champ en bas de l'écran (sous le futur clavier) : la page le remonte au-dessus du clavier, sans bande.
        let screen = app.frame.height
        var low: XCUIElement?
        for _ in 0..<10 {
            let fields = app.webViews.textFields.allElementsBoundByIndex + app.webViews.textViews.allElementsBoundByIndex
            low = fields.first { $0.frame.height > 0 && $0.frame.midY > screen * 0.62 && $0.frame.maxY < (after.1.isEmpty ? screen - 40 : after.1.minY - 8) && $0.isHittable }
            if low != nil { break }
            drag(from: 0.62, to: 0.45)
            sleep(1)
        }
        guard let low else { shot("pas-de-champ-en-bas"); return XCTFail("aucun champ en bas de l'écran") }
        measure("champ bas, avant toucher", field: low)
        low.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
        XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 10), "le clavier ne s'ouvre pas (champ bas)")
        sleep(2)
        let lowBand = measure("champ bas, clavier ouvert", field: low)
        shot("champ-bas-clavier")
        if let lowBand { XCTAssertLessThanOrEqual(lowBand, tolerance, "champ bas : bande vide de \(lowBand) pt") }
        // Lot C2 (23.12) : la vue web rétrécit APRÈS le toucher, WebKit ne remonte plus rien ; ios-app.js remet le champ
        // au milieu de la page visible (avant : 618→667 pt pour une page visible jusqu'à 505, caché).
        XCTAssertLessThanOrEqual(low.frame.maxY, (keyboardTop ?? .greatestFiniteMagnitude) + 1, "le champ du bas reste caché par le clavier")
        XCTAssertGreaterThanOrEqual(low.frame.minY, app.webViews.firstMatch.frame.minY, "le champ du bas est passé au-dessus de la page")
        closeKeyboard()
        measure("champ bas, clavier fermé")
        shot("champ-bas-ferme")
        XCTAssertEqual(app.webViews.firstMatch.frame, before.0, "la vue web ne revient pas à sa place (champ bas)")
    }

    // MARK: test2 — fiche de l'événement : recherche de la feuille Inviter, puis la discussion (écran NATIF)

    func test2InviteSearchAndEventChat() {
        prefix = "t2"
        launch(js: "addEventListener('load',()=>setTimeout(()=>PartyEvents.open('/events/event/\(event)'),2500));")
        signIn(env["CLAVIER_PHONE"] ?? "0790000303")
        let invite = app.webViews.buttons.matching(NSPredicate(format: "label == 'Inviter'")).firstMatch
        XCTAssertTrue(invite.waitForExistence(timeout: 60), "la fiche (bouton Inviter) ne s'ouvre pas")
        for _ in 0..<8 where !(invite.isHittable && invite.frame.midY < app.frame.height - 120) { drag(from: 0.7, to: 0.4) }
        measure("fiche sans clavier")
        shot("fiche")
        let before = (app.webViews.firstMatch.frame, app.tabBars.firstMatch.exists ? app.tabBars.firstMatch.frame : .zero)
        invite.tap()
        let search = app.webViews.textFields.matching(NSPredicate(format: "label CONTAINS 'Chercher une personne'")).firstMatch
        XCTAssertTrue(search.waitForExistence(timeout: 20), "feuille Inviter : recherche absente")
        sleep(1)
        for _ in 0..<6 where !(search.isHittable && search.frame.maxY < app.frame.height - 100) { drag(from: 0.6, to: 0.35) }
        shot("feuille-inviter")
        search.tap()
        XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 10), "le clavier ne s'ouvre pas (Inviter)")
        app.typeText("q")
        sleep(2)
        let band = measure("Inviter, recherche, clavier ouvert", field: search)
        shot("feuille-inviter-recherche-clavier")
        if let band { XCTAssertLessThanOrEqual(band, tolerance, "Inviter : bande vide de \(band) pt") }
        XCTAssertLessThanOrEqual(search.frame.maxY, (keyboardTop ?? .greatestFiniteMagnitude) + 1, "la recherche est cachée par le clavier")
        closeKeyboard()
        measure("Inviter, clavier fermé")
        shot("feuille-inviter-ferme")
        let close = app.webViews.buttons.matching(NSPredicate(format: "label == 'Fermer'")).firstMatch
        if close.exists { close.tap(); sleep(1) }
        XCTAssertEqual(app.webViews.firstMatch.frame, before.0, "la vue web ne revient pas à sa place (Inviter)")
        if !before.1.isEmpty { XCTAssertEqual(app.tabBars.firstMatch.frame, before.1, "la barre d'onglets ne revient pas (Inviter)") }

        // Discussion de l'événement : écran natif (ConversationView), qui garde son propre évitement du clavier.
        let discussion = webButton("label CONTAINS 'Discussion'")
        for _ in 0..<8 where !(discussion.exists && discussion.isHittable) { drag(from: 0.35, to: 0.7) }
        XCTAssertTrue(discussion.exists, "bouton Discussion absent")
        discussion.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
        let message = app.textFields["chat-message"].exists ? app.textFields["chat-message"] : app.textViews["chat-message"]
        let field = message.waitForExistence(timeout: 20) ? message : app.descendants(matching: .any)["chat-message"]
        XCTAssertTrue(field.waitForExistence(timeout: 10), "discussion : champ Message absent")
        sleep(1)
        measure("discussion sans clavier", field: field)
        shot("discussion")
        field.tap()
        XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 10), "le clavier ne s'ouvre pas (discussion)")
        sleep(2)
        measure("discussion clavier ouvert", field: field)
        shot("discussion-clavier")
        if let top = keyboardTop {
            XCTAssertLessThanOrEqual(field.frame.maxY, top + 1, "discussion : le champ est caché par le clavier")
            XCTAssertLessThanOrEqual(top - field.frame.maxY, 75, "discussion : bande au-dessus du clavier (\(top - field.frame.maxY) pt)")
        }
        closeNativeKeyboard()
        measure("discussion clavier fermé", field: field)
        shot("discussion-clavier-ferme")
    }

    // MARK: test3 — onglet Discussions (écran NATIF au-dessus de la barre d'onglets) : la conversation de l'événement

    func test3ChatsTabConversation() {
        prefix = "t3"
        launch()
        signIn(env["CLAVIER_PHONE"] ?? "0790000303")
        tab("Discussions").tap()
        sleep(3)
        let before = app.tabBars.firstMatch.exists ? app.tabBars.firstMatch.frame : .zero
        let row = app.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@ AND identifier BEGINSWITH 'chat-row-'", env["CLAVIER_TITLE"] ?? "[QA] Lot C clavier")).firstMatch
        let anyRow = row.waitForExistence(timeout: 20) ? row
            : app.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", env["CLAVIER_TITLE"] ?? "[QA] Lot C clavier")).firstMatch
        shot("discussions")
        XCTAssertTrue(anyRow.waitForExistence(timeout: 10), "Discussions : la conversation de l'événement est absente")
        anyRow.tap()
        let field = app.descendants(matching: .any)["chat-message"]
        XCTAssertTrue(field.waitForExistence(timeout: 20), "Discussions : champ Message absent")
        sleep(1)
        measure("onglet Discussions sans clavier", field: field)
        shot("conversation")
        field.tap()
        XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 10), "le clavier ne s'ouvre pas (onglet Discussions)")
        sleep(2)
        measure("onglet Discussions clavier ouvert", field: field)
        shot("conversation-clavier")
        if let top = keyboardTop {
            XCTAssertLessThanOrEqual(field.frame.maxY, top + 1, "onglet Discussions : le champ est caché par le clavier")
            XCTAssertLessThanOrEqual(top - field.frame.maxY, 75, "onglet Discussions : bande au-dessus du clavier (\(top - field.frame.maxY) pt)")
        }
        if !before.isEmpty { XCTAssertEqual(app.tabBars.firstMatch.frame, before, "onglet Discussions : la barre d'onglets a bougé") }
        closeNativeKeyboard()
        measure("onglet Discussions clavier fermé", field: field)
        shot("conversation-clavier-ferme")
        if !before.isEmpty { XCTAssertEqual(app.tabBars.firstMatch.frame, before, "onglet Discussions : la barre ne revient pas") }
    }
}

import XCTest

/// Toucher une notification, app FERMÉE, ouvre la bonne page (campagne de tests du 14.11.2026 : l'agent APNs soupçonnait
/// que `partyOpenURL` partait avant que la vue SwiftUI l'écoute). Essai réel dans le simulateur, piloté de l'extérieur :
///   1. ce test ferme l'app (notifications déjà autorisées) ;
///   2. pendant qu'il attend, `xcrun simctl push <appareil> <bundle> charge.apns` avec `"url": "/?tab=events&event=<id>"` (adresse de send-push) ;
///   3. ce test touche la notification dans le Centre de notifications, puis attend le titre de l'événement dans l'app.
/// TEST_RUNNER_NOTIF_TITLE = titre de la notification, TEST_RUNNER_NOTIF_EXPECT = texte attendu sur la page ouverte ;
/// TEST_RUNNER_NOTIF_CHAT=1 pour un message de la discussion d'un événement (« &chat=1 » : écran natif attendu) ;
/// TEST_RUNNER_NOTIF_SHOTS = dossier des captures (2 s après l'ouverture, puis page ouverte).
final class NotificationColdStartUITests: XCTestCase {
    private let env = ProcessInfo.processInfo.environment

    func testTappingANotificationWhileClosedOpensItsPage() throws {
        guard let title = env["NOTIF_TITLE"], !title.isEmpty, let expected = env["NOTIF_EXPECT"] else {
            throw XCTSkip("Essai piloté de l'extérieur (NOTIF_TITLE, NOTIF_EXPECT)")
        }
        let app = XCUIApplication()
        app.terminate()  // app fermée : le toucher la lance à froid
        XCTAssertEqual(app.state, .notRunning, "l'app doit être fermée avant le toucher")

        // La notification est envoyée de l'extérieur (simctl push) une fois ce test lancé : bannière, sinon le Centre.
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        let note = springboard.descendants(matching: .any)
            .matching(NSPredicate(format: "label CONTAINS %@", title)).firstMatch
        if !note.waitForExistence(timeout: 60) {
            // Centre de notifications : glisser depuis le haut de l'écran.
            let top = springboard.coordinate(withNormalizedOffset: CGVector(dx: 0.3, dy: 0.01))
            top.press(forDuration: 0.1, thenDragTo: springboard.coordinate(withNormalizedOffset: CGVector(dx: 0.3, dy: 0.7)))
        }
        XCTAssertTrue(note.waitForExistence(timeout: 10), "notification « \(title) » introuvable")
        note.tap()

        XCTAssertTrue(app.wait(for: .runningForeground, timeout: 20), "l'app ne s'est pas ouverte")
        // Message d'une discussion d'événement (« &chat=1 », NOTIF_CHAT=1) : la discussion NATIVE s'ouvre par-dessus la fiche
        // (la page derrière sort alors de l'arbre d'accessibilité) ; on attend son champ « Message ».
        let page = env["NOTIF_CHAT"] == "1"
            ? app.descendants(matching: .any).matching(identifier: "chat-message").firstMatch
            : app.webViews.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", expected)).firstMatch
        // Compte connecté : jamais « Connecte-toi pour discuter » pendant que la page charge la session (recette du 16.12 :
        // affiché de 2 à 8 s, 3 fois sur 3 ; ChatsStore relit désormais le jeton, « Chargement… » en attendant).
        let signIn = app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH 'Connecte-toi pour discuter'")).firstMatch
        let shots = env["NOTIF_SHOTS"].map { URL(fileURLWithPath: $0) }
        var seen: [Int] = []
        var opened = false
        for second in 0..<30 where !opened {
            if signIn.exists { seen.append(second) }
            if second == 2 { try? shots.map { try app.screenshot().pngRepresentation.write(to: $0.appendingPathComponent("notif-froid-2s.png")) } }
            opened = page.waitForExistence(timeout: 1)
        }
        try? shots.map { try app.screenshot().pngRepresentation.write(to: $0.appendingPathComponent("notif-froid.png")) }
        XCTAssertTrue(opened, "la page de la notification (« \(expected) ») ne s'est pas ouverte")
        XCTAssertTrue(seen.isEmpty, "« Connecte-toi pour discuter » affiché (\(seen) s après l'ouverture) alors que le compte est connecté")
    }
}

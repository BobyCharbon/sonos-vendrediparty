import Foundation
import Testing
@testable import Party

/// Contrôle du 16.12.2026 : notification d'un message d'événement touchée app FERMÉE. L'écran natif s'ouvre avant que la
/// page ait chargé la session : « Connecte-toi pour discuter avec les invités » restait 6 à 8 s alors qu'on était connecté.
/// Le premier chargement relit maintenant le jeton (« Chargement… ») ; l'erreur seulement s'il ne vient jamais. Et la
/// description de la discussion d'un événement passe par la feuille des CGU (terms_required), puis un nouvel essai.
struct ChatsColdStartTests {
    @MainActor
    private func store(tokenAfter calls: Int?) -> (ChatsStore, LateToken) {
        let web = LateToken(after: calls)
        let api = PartyAPI(base: URL(string: "https://party.test")!, jar: ColdStartNoCookies(), protocolClasses: [ColdStartServer.self])
        let store = ChatsStore(api: api, web: web, forEvents: true)
        store.tokenPoll = .milliseconds(20)
        return (store, web)
    }

    @MainActor @Test("Jeton pas encore chargé par la page : la discussion s'ouvre dès qu'il arrive, sans « Connecte-toi »")
    func waitsForTheTokenInsteadOfSayingSignIn() async {
        let (store, web) = store(tokenAfter: 4)
        store.tokenWait = .seconds(5)
        await store.open("e1")
        #expect(store.error == nil && store.conversation?.id == "e1" && web.calls > 4)
        store.close()
    }

    @MainActor @Test("Vraiment pas connecté : « Connecte-toi pour discuter avec les invités », après l'attente seulement")
    func saysSignInWhenTheTokenNeverComes() async {
        let (store, web) = store(tokenAfter: nil)
        store.tokenWait = .milliseconds(150)
        await store.open("e1")
        #expect(store.error == "Connecte-toi pour discuter avec les invités" && store.conversation == nil && web.calls > 2)
    }

    @MainActor @Test("Description de la discussion refusée faute de CGU : .terms (la feuille s'ouvre), aucun message d'erreur")
    func descriptionAsksForTheTermsFirst() async {
        let (store, web) = store(tokenAfter: 0)
        await store.open("e1")
        let result = await store.saveSettings(write: nil, description: "Code 4521")
        #expect(result == .terms && store.notice == nil && store.conversation?.description == nil)
        let refused = await store.saveSettings(write: "nope", description: nil)
        #expect(refused == .refused && store.notice != nil)
        withExtendedLifetime(web) {}
        store.close()
    }
}

/// La page n'a pas encore sa session : nil pour les `after` premières lectures (nil : jamais de jeton).
@MainActor
private final class LateToken: WebStorage {
    let after: Int?
    private(set) var calls = 0
    init(after: Int?) { self.after = after }

    func accountToken() async -> String? {
        calls += 1
        guard let after, calls > after else { return nil }
        return "jeton"
    }

    func guestIdentity() async -> GuestIdentity? { nil }
    func readLocal(_ key: String) async -> String? { nil }
    func writeLocal(_ key: String, _ value: String?) {}
    func shareSession() async {}
    func refreshFeedbackBadge() {}
    func openInPage(_ url: URL) {}
    func accountChanged() async {}
    func storeSession(key: String, json: String) async {}
    func clearSession() async {}
}

private final class ColdStartNoCookies: CookieJar {
    func allCookies() async -> [HTTPCookie] { [] }
    func keep(_ cookies: [HTTPCookie]) async {}
}

/// Serveur simulé : la discussion « e1 » ; réglages : CGU exigées pour une description (403 terms_required, comme
/// guard_event_chat), « qui peut écrire » inconnu refusé (400).
private final class ColdStartServer: URLProtocol {
    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override func startLoading() {
        var status = 200
        var body: [String: Any] = [:]
        let sent = request.httpBodyStream.flatMap(Self.read) ?? request.httpBody ?? Data()
        let payload = (try? JSONSerialization.jsonObject(with: sent)) as? [String: Any] ?? [:]
        switch request.url?.path ?? "" {
        case "/api/account/event-chat/open":
            body = ["id": "e1", "name": "Raclette", "member": true, "admin": true, "organizer": true, "event": true, "notify": "all",
                    "can_name_admins": false, "reactions": [String](), "members": [Any](), "messages": [Any]()]
        case "/api/account/event-chat/settings":
            if payload["description"] != nil {
                status = 403
                body = ["code": "terms_required", "detail": "Accepte les conditions d'utilisation de Party pour publier."]
            } else {
                status = 400
                body = ["detail": "« Qui peut écrire » : all ou staff."]
            }
        case "/api/account/event-chat/read": body = ["ok": true]
        default: status = 404; body = ["detail": "Not Found"]
        }
        let response = HTTPURLResponse(url: request.url!, statusCode: status, httpVersion: nil, headerFields: nil)!
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: (try? JSONSerialization.data(withJSONObject: body)) ?? Data())
        client?.urlProtocolDidFinishLoading(self)
    }

    override func stopLoading() {}

    private static func read(_ stream: InputStream) -> Data {
        stream.open()
        defer { stream.close() }
        var data = Data()
        var buffer = [UInt8](repeating: 0, count: 4096)
        while stream.hasBytesAvailable {
            let n = stream.read(&buffer, maxLength: buffer.count)
            if n <= 0 { break }
            data.append(buffer, count: n)
        }
        return data
    }
}

import Foundation
import OSLog

enum PartyAPIError: LocalizedError, Equatable {
    /// Le code de la soirée est demandé (cookie absent ou nouveau code).
    case needsCode
    /// Message du serveur (« Ce titre est déjà dans la file 🙂 »…).
    case server(String)
    /// Titre déjà dans la file : à confirmer (ajout de l'hôte).
    case duplicate(String)
    /// La base exige les conditions d'utilisation avant de publier (403 {"code": "terms_required"}, terms_enforced) :
    /// l'écran ouvre la feuille des CGU (TermsAcceptSheet) puis relance l'action.
    case termsRequired(String)
    case offline

    var errorDescription: String? {
        switch self {
        case .needsCode:
            #if BETA
            return "Code de la soirée requis"
            #else
            return "Connexion requise : reconnecte-toi avec ton numéro."
            #endif
        case .server(let message), .duplicate(let message), .termsRequired(let message): return message
        // Jamais « injoignable » (avis eb710b132330) : réseau coupé ou serveur lent, on dit quoi faire.
        case .offline: return "Party ne répond pas pour l'instant : vérifie ta connexion, puis réessaie."
        }
    }
}

/// Cookies de la session (code d'accès, compte) : ceux de la vue web dans l'app (WebCookieJar),
/// une copie prise dans le trousseau partagé dans l'extension « Partager » (SharedSession).
@MainActor
protocol CookieJar: AnyObject {
    func allCookies() async -> [HTTPCookie]
    func keep(_ cookies: [HTTPCookie]) async
}

/// Appels au serveur Party pour les écrans natifs, avec la MÊME session que la vue web : les cookies sont
/// joints à chaque appel, et ceux que le serveur pose sont rangés.
/// (Un HTTPCookieStorage à part n'est pas fiable sur iOS : les cookies passent donc explicitement.)
@MainActor
final class PartyAPI {
    private let base: URL
    private let jar: CookieJar
    private let session: URLSession
    private let log = Logger(subsystem: "ch.bobycharbon.party", category: "api")

    /// protocolClasses : serveur simulé des tests (URLProtocol) ; nil en vrai.
    init(base: URL, jar: CookieJar, protocolClasses: [AnyClass]? = nil) {
        self.base = base
        self.jar = jar
        let config = URLSessionConfiguration.default
        if let protocolClasses { config.protocolClasses = protocolClasses }
        config.httpCookieStorage = nil
        config.httpShouldSetCookies = false
        config.httpCookieAcceptPolicy = .never
        config.requestCachePolicy = .reloadIgnoringLocalCacheData
        config.timeoutIntervalForRequest = 15
        // L'app se signale : l'hôte connecté n'a pas à saisir le code des invités (app/main.py, require_guest).
        config.httpAdditionalHeaders = ["X-Party-Native": "ios"]
        session = URLSession(configuration: config)
    }

    func url(_ path: String) -> URL? {
        URL(string: path, relativeTo: base)?.absoluteURL
    }

    // Musique (soirée de l'hôte) : compilée dans la BETA seulement (décision du 16.12, 2.5.19).
    #if BETA
    func state(guestID: String) async throws -> PartyState {
        try await get("/api/state", query: ["guest_id": guestID])
    }

    func search(_ query: String) async throws -> [SpotifyTrack] {
        try await get("/api/search", query: ["q": query])
    }

    func join(code: String) async throws {
        try await post("/api/join", body: ["pin": code])
    }

    /// « Quitter la soirée » : jeton révoqué par le serveur (app/main.py guest_leave).
    func leave(guestID: String) async throws {
        try await post("/api/leave", body: ["guest_id": guestID])
    }

    func hello(guestID: String, name: String) async throws {
        try await post("/api/hello", body: ["guest_id": guestID, "guest_name": name])
    }

    /// Ajoute un titre ; renvoie les bandeaux de Zicou du serveur (« +5 🪙 pour Zicou », app/pet_reactions.py), vides
    /// pour un invité sans compte, au-delà du plafond du jour ou réactions coupées.
    @discardableResult
    func enqueue(trackID: String, guestID: String, name: String) async throws -> [ZicouReaction] {
        let added: EnqueueResult = try await postDecoding("/api/queue", body: ["track_id": trackID, "guest_id": guestID,
                                                                             "guest_name": name])
        return added.zicou ?? []
    }
    #endif

    /// Fonctions en bêta du serveur (app/features.py) : le Compagnon est éteint en production tant qu'il est en bêta.
    func features() async throws -> PartyFeatures {
        try await get("/api/features", query: [:])
    }

    // Zicou et messages à l'hôte de la soirée (Musique) : BETA seulement.
    #if BETA
    /// Réglages › Compagnon : « Réactions de Zicou » (on nil : simple lecture). Compte relié aux jeux seulement (acct-…).
    func zicouReactions(guestID: String, on: Bool? = nil) async throws -> ZicouReactionsPrefs {
        var body: [String: Any] = ["guest_id": guestID]
        if let on { body["on"] = on }
        return try await postDecoding("/api/pet/reactions/prefs", body: body)
    }

    func message(_ text: String, guestID: String, name: String) async throws {
        try await post("/api/message", body: ["guest_id": guestID, "guest_name": name, "text": text])
    }
    #endif

    /// Notification « ton titre passe » : appareil inscrit chez Apple (APNs), comme push.js dans l'app.
    /// keepPrefs : abonnement depuis les Réglages, sans allumer « Mon titre passe » (sinon le serveur l'allume).
    func subscribePush(guestID: String, device: [String: Any], keepPrefs: Bool = false) async throws {
        try await post("/api/push/subscribe", body: ["guest_id": guestID, "subscription": device, "keep_prefs": keepPrefs])
    }

    func unsubscribePush(endpoint: String) async throws {
        try await post("/api/push/unsubscribe", body: ["endpoint": endpoint])
    }

    // Activité en direct et file de la Musique : BETA seulement (décision du 16.12).
    #if BETA
    /// Live Activity tenue à jour par le serveur : jeton de l'activité d'une demande (vide : plus suivie).
    func activityToken(guestID: String, requestID: String, token: String, environment: String) async throws {
        try await post("/api/activity", body: ["guest_id": guestID, "request_id": requestID, "token": token,
                                               "environment": environment, "topic": Bundle.main.bundleIdentifier ?? ""])
    }

    /// Jeton de démarrage par push (iOS 17.2+) ; vide : plus de démarrage (réglage coupé).
    func activityStartToken(guestID: String, token: String, environment: String) async throws {
        try await post("/api/activity/start", body: ["guest_id": guestID, "token": token,
                                                     "environment": environment, "topic": Bundle.main.bundleIdentifier ?? ""])
    }

    func remove(requestID: String, guestID: String) async throws {
        try await post("/api/queue/remove", body: ["request_id": requestID, "guest_id": guestID])
    }
    #endif

    // MARK: Réglages › Notifications

    /// Ce que l'invité reçoit du serveur Party (titre qui passe, réponse à ses avis, nouvelles parties).
    func notifyPrefs(guestID: String) async throws -> GuestNotifyState {
        try await get("/api/notify", query: ["guest_id": guestID])
    }

    func setNotify(guestID: String, kind: String, on: Bool) async throws -> GuestNotifyState {
        try await postDecoding("/api/notify", body: ["guest_id": guestID, "kind": kind, "on": on])
    }

    // Hôte de la soirée (messages de la Musique, parties, avis reçus) : BETA seulement (décision du 16.12).
    #if BETA
    /// Hôte seulement (session vp_admin) : messages, nouvelles parties, nouveaux avis.
    func adminNotifyPrefs() async throws -> AdminNotifyState {
        try await get("/api/admin/notify", query: [:])
    }

    func setAdminNotify(kind: String, on: Bool) async throws -> AdminNotifyState {
        try await postDecoding("/api/admin/notify", body: ["kind": kind, "on": on])
    }

    func subscribeAdminPush(device: [String: Any]) async throws {
        try await post("/api/admin/push/subscribe", body: ["subscription": device])
    }
    #endif

    /// Préférences des événements du compte (Supabase), avec le jeton de session du membre.
    func eventNotifyPrefs(token: String) async throws -> EventNotifyState {
        try await postDecoding("/api/account/notifications", body: ["token": token])
    }

    /// patch : champs de notification_prefs ; NSNull() coupe les heures de silence.
    func updateEventNotifyPrefs(token: String, patch: [String: Any]) async throws -> EventNotifyState {
        try await postDecoding("/api/account/notifications/update", body: ["token": token, "patch": patch])
    }

    // Agenda et Pronos : absents du binaire de l'App Store (contrôle Apple du 26.11) ; BETA et recettes seulement.
    #if BETA || E2E_HOOKS
    /// Agenda (17.11) : une fonction de la base par le relais du serveur ; réponse brute {"result": …} (+ "realtime" pour
    /// agenda_badge). Refus : PartyAPIError.server(phrase à montrer), termsRequired, needsCode (connexion expirée).
    func agendaRPC(token: String, fn: String, args: [String: Any] = [:]) async throws -> [String: Any] {
        guard let url = url("/api/account/agenda/rpc") else { throw PartyAPIError.offline }
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONSerialization.data(withJSONObject: ["token": token, "fn": fn, "args": args])
        return (try JSONSerialization.jsonObject(with: try await send(request)) as? [String: Any]) ?? [:]
    }

    /// Pronos (17.11) : relais des fonctions prono_* de la base (POST /api/account/pronos/rpc).
    func pronosRPC(token: String, fn: String, args: [String: Any] = [:]) async throws -> [String: Any] {
        guard let url = url("/api/account/pronos/rpc") else { throw PartyAPIError.offline }
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONSerialization.data(withJSONObject: ["token": token, "fn": fn, "args": args])
        return (try JSONSerialization.jsonObject(with: try await send(request)) as? [String: Any]) ?? [:]
    }
    #endif

    /// Pause des notifications : what = "all" (lune) ou "chats" (Discussions) ; span = 30m, 1h, 2h, morning ou off.
    func setNotificationPause(token: String, what: String, span: String) async throws -> EventNotifyState {
        try await postDecoding("/api/account/notifications/pause", body: ["token": token, "what": what, "span": span])
    }

    // MARK: Réglages › Mon profil (session du compte)

    func profile(token: String) async throws -> MemberProfile {
        try await postDecoding("/api/account/profile", body: ["token": token])
    }

    /// photo : JPEG carré déjà réduit (ProfilePhoto.jpeg) ; nil garde la photo actuelle.
    func updateProfile(token: String, firstName: String, lastName: String, nickname: String, photo: Data?) async throws -> MemberProfile {
        var body: [String: Any] = ["token": token, "first_name": firstName, "last_name": lastName, "display_name": nickname]
        if let photo { body["photo"] = photo.base64EncodedString() }
        return try await postDecoding("/api/account/profile/update", body: body)
    }

    /// Notifications des événements du compte sur cet iPhone (jeton APNs, envoyé par Supabase).
    func registerEventsPush(token: String, device: String, on: Bool) async throws {
        try await post("/api/account/push", body: ["token": token, "device": device, "on": on])
    }

    func subscriptions(token: String) async throws -> Subscriptions {
        try await postDecoding("/api/account/subscriptions", body: ["token": token])
    }

    /// kind : category | tag.
    func setSubscription(token: String, kind: String, id: String, on: Bool) async throws -> Subscriptions {
        try await postDecoding("/api/account/subscriptions/set", body: ["token": token, "kind": kind, "id": id, "on": on])
    }

    // MARK: Ton avis (pas besoin du code de la soirée) : BETA seulement, sorti de l'app App Store le 16.12
    #if BETA

    /// token : jeton du compte, dans l'en-tête (jamais dans l'adresse) : les avis du même numéro envoyés depuis l'autre
    /// site (test ↔ prod) ou l'autre app reviennent aussi.
    func feedback(guestID: String, token: String? = nil) async throws -> [FeedbackItem] {
        guard let base = url("/api/feedback"), var parts = URLComponents(url: base, resolvingAgainstBaseURL: true) else {
            throw PartyAPIError.offline
        }
        parts.queryItems = [URLQueryItem(name: "guest_id", value: guestID)]
        guard let full = parts.url else { throw PartyAPIError.offline }
        var request = URLRequest(url: full)
        if let token, !token.isEmpty { request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization") }
        let list = try JSONDecoder().decode(FeedbackList.self, from: try await send(request))
        return list.mine
    }

    /// token : jeton du compte ; le serveur vérifie le droit « Écrire un avis » (Guest+ et au-dessus, ou l'hôte).
    func sendFeedback(guestID: String, name: String, kind: String, text: String, fromTab: String?, token: String?) async throws -> [FeedbackItem] {
        var body: [String: Any] = ["guest_id": guestID, "name": name, "kind": kind, "text": text, "token": token ?? ""]
        if let fromTab { body["context"] = ["tab": fromTab] }  // l'onglet d'où vient l'idée, pour l'hôte
        let list: FeedbackList = try await postDecoding("/api/feedback", body: body)
        return list.mine
    }

    /// L'auteur réécrit son avis encore ouvert ; le serveur garde l'ancien texte et l'heure (POST /api/feedback/edit).
    func editFeedback(guestID: String, id: String, text: String, token: String?) async throws -> [FeedbackItem] {
        let list: FeedbackList = try await postDecoding("/api/feedback/edit",
                                                        body: ["guest_id": guestID, "id": id, "text": text, "token": token ?? ""])
        return list.mine
    }

    func markFeedbackSeen(guestID: String, token: String? = nil) async throws {
        try await post("/api/feedback/seen", body: ["guest_id": guestID, "token": token ?? ""])
    }
    #endif

    // Pochettes et flux en direct de la soirée (Musique) : BETA seulement (décision du 16.12).
    #if BETA
    /// Pochette : les pochettes Sonos passent par /art, réservé aux invités (cookie de la session).
    func imageData(_ path: String) async -> Data? {
        guard let url = url(path) else { return nil }
        return try? await send(URLRequest(url: url))
    }

    /// Flux en direct du serveur (SSE) : une ligne par changement d'état.
    func liveEvents() async throws -> URLSession.AsyncBytes {
        guard let url = url("/api/events") else { throw PartyAPIError.offline }
        var request = URLRequest(url: url, timeoutInterval: .infinity)
        request.setValue("text/event-stream", forHTTPHeaderField: "Accept")
        await attachCookies(to: &request)
        let (bytes, _) = try await session.bytes(for: request)
        return bytes
    }
    #endif

    // MARK: Requêtes

    func get<T: Decodable>(_ path: String, query: [String: String]) async throws -> T {
        guard var parts = url(path).flatMap({ URLComponents(url: $0, resolvingAgainstBaseURL: true) }) else {
            throw PartyAPIError.offline
        }
        parts.queryItems = query.map { URLQueryItem(name: $0.key, value: $0.value) }
        guard let url = parts.url else { throw PartyAPIError.offline }
        let data = try await send(URLRequest(url: url))
        return try JSONDecoder().decode(T.self, from: data)
    }

    /// `timeout` : plus long que les 15 s habituelles pour ce qui prend du temps côté serveur (l'assistant IA réfléchit
    /// 20 à 40 s) ; sinon l'app abandonnait et affichait « injoignable » alors que la réponse arrivait.
    func postDecoding<T: Decodable>(_ path: String, body: [String: Any], timeout: TimeInterval? = nil) async throws -> T {
        guard let url = url(path) else { throw PartyAPIError.offline }
        var request = URLRequest(url: url)
        if let timeout { request.timeoutInterval = timeout }
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONSerialization.data(withJSONObject: body)
        return try JSONDecoder().decode(T.self, from: try await send(request))
    }

    func post(_ path: String, body: [String: Any], timeout: TimeInterval? = nil) async throws {
        guard let url = url(path) else { throw PartyAPIError.offline }
        var request = URLRequest(url: url)
        if let timeout { request.timeoutInterval = timeout }
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONSerialization.data(withJSONObject: body)
        _ = try await send(request)
    }

    private func send(_ request: URLRequest) async throws -> Data {
        var request = request
        await attachCookies(to: &request)
        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.data(for: request)
        } catch {
            log.error("\(request.url?.path ?? "?", privacy: .public) : \(error.localizedDescription, privacy: .public)")
            throw PartyAPIError.offline
        }
        await keepCookies(from: response)
        let status = (response as? HTTPURLResponse)?.statusCode ?? 0
        if !(200..<300).contains(status) {
            log.error("\(request.url?.path ?? "?", privacy: .public) : HTTP \(status)")
        }
        #if BETA
        if status == 401 && request.url?.path != "/api/join" { throw PartyAPIError.needsCode }
        #else
        if status == 401 { throw PartyAPIError.needsCode }
        #endif
        guard (200..<300).contains(status) else {
            let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any]
            let detail = json?["detail"]
            if json?["code"] as? String == "terms_required" {
                throw PartyAPIError.termsRequired(detail as? String ?? "Accepte les conditions d'utilisation de Party pour publier.")
            }
            #if BETA
            // Doublon (ajout de l'hôte) : {"duplicate": true, "message": …} ; l'hôte décide d'ajouter quand même.
            if let info = detail as? [String: Any], info["duplicate"] as? Bool == true {
                throw PartyAPIError.duplicate(info["message"] as? String ?? "Ce titre est déjà dans la file")
            }
            #endif
            throw PartyAPIError.server(detail as? String ?? (detail as? [String: Any])?["message"] as? String ?? "Erreur, réessaie")
        }
        return data
    }

    // MARK: Cookies partagés avec la vue web

    private func attachCookies(to request: inout URLRequest) async {
        guard let url = request.url else { return }
        let matching = await jar.allCookies().filter { Self.cookie($0, appliesTo: url) }
        for (field, value) in HTTPCookie.requestHeaderFields(with: matching) {
            request.setValue(value, forHTTPHeaderField: field)
        }
    }

    private func keepCookies(from response: URLResponse) async {
        guard let http = response as? HTTPURLResponse, let url = http.url,
              let fields = http.allHeaderFields as? [String: String] else { return }
        let received = HTTPCookie.cookies(withResponseHeaderFields: fields, for: url)
        if !received.isEmpty { await jar.keep(received) }
    }

    /// Règles d'envoi d'un cookie : domaine (sous-domaines compris s'il commence par « . »), chemin, HTTPS.
    nonisolated static func cookie(_ cookie: HTTPCookie, appliesTo url: URL) -> Bool {
        guard let host = url.host?.lowercased() else { return false }
        let domain = cookie.domain.lowercased()
        let bare = domain.hasPrefix(".") ? String(domain.dropFirst()) : domain
        let domainOK = host == bare || host.hasSuffix("." + bare)
        let pathOK = url.path.isEmpty ? cookie.path == "/" : url.path.hasPrefix(cookie.path)
        return domainOK && pathOK && (!cookie.isSecure || url.scheme == "https")
    }
}

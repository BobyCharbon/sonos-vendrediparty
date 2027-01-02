import Combine
import Foundation
import UIKit

/// Invité tel que la page web le connaît (localStorage : vp_guest, vp_name) : même identité dans les deux écrans.
struct GuestIdentity: Equatable {
    let id: String
    var name: String
}

/// Accès de l'écran natif à la page web : identité de l'invité et réglages partagés (localStorage).
@MainActor
protocol WebStorage: AnyObject {
    func guestIdentity() async -> GuestIdentity?
    func readLocal(_ key: String) async -> String?
    func writeLocal(_ key: String, _ value: String?)
    #if BETA
    /// Copie la session pour l'extension « Partager » (BETA seulement : l'app App Store n'embarque plus l'extension).
    func shareSession() async
    #endif
    #if BETA
    /// La page recalcule la pastille de « Ton avis » (retours vus ou envoyés depuis l'écran natif ; BETA seulement).
    func refreshFeedbackBadge()
    #endif
    /// Ouvre une adresse du site dans la page (QR code d'une partie de jeu…).
    func openInPage(_ url: URL)
    /// Jeton de session du compte (Supabase), renouvelé par la page s'il expire ; nil : pas connecté.
    func accountToken() async -> String?
    /// Le profil du compte a changé : la page le relit (surnom, photo, droits).
    func accountChanged() async
    /// Connexion native : la session Supabase est rangée là où la page et le module Événements la lisent.
    func storeSession(key: String, json: String) async
    /// Déconnexion native : la page oublie la session (module Événements compris) et reprend l'identité d'invité.
    func clearSession() async
    #if BETA
    /// La soirée Musique a changé pour ce téléphone (rejointe, quittée, fermée) : la page relit /api/state et
    /// montre ou retire l'onglet Musique de l'app App Store (index.html setMusicIn, décision du 27.11).
    func musicChanged()
    #endif
}

// Musique : compilée dans la BETA seulement ; absente du binaire de l'App Store et de la BETA TestFlight (décision du
// 16.12, 2.5.19). GuestIdentity et WebStorage, plus haut, servent à toute l'app.
#if BETA
extension WebStorage {
    func musicChanged() {}
}

/// Onglet Musique natif : état de la soirée en direct, recherche, ajout, messages à l'hôte.
@MainActor
final class MusicStore: ObservableObject {
    enum Phase: Equatable {
        case loading
        case needsCode
        case closed
        case ready(PartyState)
        case offline(String)

        /// L'état sans son contenu : l'écran anime le passage d'un état à l'autre, pas chaque rafraîchissement.
        var kind: String {
            switch self {
            case .loading: return "loading"
            case .needsCode: return "code"
            case .closed: return "closed"
            case .ready: return "ready"
            case .offline: return "offline"
            }
        }
    }


    struct Notice: Equatable {
        let text: String
        let isError: Bool
    }

    @Published private(set) var phase: Phase = .loading
    /// Moment de la dernière réponse : les heures de passage (eta) en dépendent.
    @Published private(set) var receivedAt = Date()
    @Published var query = "" { didSet { scheduleSearch() } }
    @Published private(set) var results: [SpotifyTrack] = []
    @Published private(set) var searching = false
    @Published private(set) var busyTrack: String?
    @Published var notice: Notice?
    /// Prénom demandé avant le premier ajout (même règle que la page web).
    @Published var asksName = false
    @Published private(set) var notifyWhenPlaying = false
    /// Type « titre qui passe » choisi sur le serveur (nil : pas encore lu).
    private var trackWanted: Bool?

    private let api: PartyAPI
    private weak var web: WebStorage?
    private var identity: GuestIdentity?
    private var waitingTrack: SpotifyTrack?
    private var liveTask: Task<Void, Never>?
    private var searchTask: Task<Void, Never>?

    private static let searchDelay: Duration = .milliseconds(350)
    private static let reconnectDelay: Duration = .seconds(3)
    private static let minimumQuery = 2
    private static let pushKey = PushRegistrar.pageKey
    private static let artworkAttempts = 2
    private static let artworkRetryDelay: Duration = .seconds(2)

    init(api: PartyAPI, web: WebStorage) {
        self.api = api
        self.web = web
        // Jetons des Live Activities : le serveur les tient à jour quand l'app est fermée.
        TrackActivities.report = { [weak self] requestID, token in
            Task { await self?.reportActivity(requestID: requestID, token: token) }
        }
    }

    private nonisolated let artCache = NSCache<NSString, UIImage>()

    /// Pochette déjà en mémoire, sans attendre (NSCache se lit depuis n'importe quel fil).
    nonisolated func cachedArtwork(_ path: String) -> UIImage? {
        path.isEmpty ? nil : artCache.object(forKey: path as NSString)
    }

    /// L'enceinte Sonos met parfois trop de temps à fournir une pochette : une seconde tentative un peu plus tard.
    func artwork(_ path: String) async -> UIImage? {
        guard !path.isEmpty else { return nil }
        if let hit = artCache.object(forKey: path as NSString) { return hit }
        for attempt in 0..<Self.artworkAttempts {
            if attempt > 0 { try? await Task.sleep(for: Self.artworkRetryDelay) }
            guard !Task.isCancelled else { return nil }
            if let data = await api.imageData(path), let image = UIImage(data: data) {
                artCache.setObject(image, forKey: path as NSString)
                return image
            }
        }
        return nil
    }

    // MARK: Cycle de vie : actif tant que l'onglet est affiché

    func start() {
        Task { await reload() }
        guard liveTask == nil else { return }
        liveTask = Task { [weak self] in await self?.followLiveEvents() }
    }

    func stop() {
        liveTask?.cancel()
        liveTask = nil
    }

    private func followLiveEvents() async {
        while !Task.isCancelled {
            do {
                for try await line in try await api.liveEvents().lines where line.hasPrefix("data:") {
                    await reload()
                }
            } catch {
                // Coupure réseau ou serveur redémarré : on se reconnecte.
            }
            try? await Task.sleep(for: Self.reconnectDelay)
        }
    }

    #if DEBUG
    /// Simulateur : PARTY_DEBUG_MOTION=music rejoue une soirée figée (MotionDemo) pour regarder les animations.
    private(set) var demo = false

    func showDemo(_ phase: Phase, notice: Notice? = nil) {
        demo = true
        receivedAt = Date()
        self.phase = phase
        if let notice { self.notice = notice }
    }
    #endif

    func reload(retryCode: Bool = true) async {
        #if DEBUG
        if demo { return }
        #endif
        guard let me = await currentIdentity() else { return }

        do {
            let state = try await api.state(guestID: me.id)
            receivedAt = Date()
            settle(state.active ? .ready(state) : .closed)
            if state.active { TrackActivities.sync(state, receivedAt: receivedAt) }  // « Ton titre arrive »
            if let serverName = state.name, !serverName.isEmpty, serverName != me.name { remember(name: serverName) }
            if trackWanted == nil { trackWanted = (try? await api.notifyPrefs(guestID: me.id))?.prefs["track"] }
            let subscribed = await hasPushSubscription()
            notifyWhenPlaying = subscribed && trackWanted == true
            await web?.shareSession()
        } catch PartyAPIError.needsCode {
            // Code saisi dans la page juste avant (Jeux › Code) : le cookie de la vue web arrive parfois une fraction de
            // seconde après l'ouverture de l'écran (simulateur, 27.11) ; un seul nouvel essai avant de redemander le code.
            if retryCode, phase.kind != "ready" {
                try? await Task.sleep(for: .seconds(1))
                return await reload(retryCode: false)
            }
            settle(.needsCode)
        } catch {
            if case .ready = phase { return }  // une coupure brève ne fait pas disparaître la soirée affichée
            phase = .offline(error.localizedDescription)
        }
    }

    /// Nouvel état ; entrer dans la soirée ou en sortir (code, fermeture, retrait) prévient la page, qui décide de
    /// l'onglet Musique (la barre native suit sa description).
    private func settle(_ next: Phase) {
        let was = phase.kind, now = next.kind
        phase = next
        if was != now, was == "ready" || now == "ready" { web?.musicChanged() }
    }

    // MARK: Actions

    /// « Quitter la soirée » (app App Store) : le serveur révoque l'accès de ce téléphone ; l'onglet Musique part.
    func leave() async {
        do {
            let me = await currentIdentity()
            try await api.leave(guestID: me?.id ?? "")
            settle(.needsCode)
            web?.musicChanged()
        } catch {
            show(error)
        }
    }

    func join(code: String) async {
        let code = code.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !code.isEmpty else { return }
        do {
            try await api.join(code: code)
            await reload()
        } catch {
            show(error)
        }
    }

    /// QR code scanné : code de la soirée → rejoindre ; partie de jeu → ouverte dans la page.
    func handleScanned(_ text: String) async {
        switch PartyLink.parse(text, isInternal: AppConfig.isInternal) {
        case .party(let code)?:
            await join(code: code)
            if case .ready = phase { notice = Notice(text: "Bienvenue dans la soirée 🎉", isError: false) }
        case .page(let url)?:
            web?.openInPage(url)
        case nil:
            notice = Notice(text: "Ce QR code n'est pas celui d'une soirée Party", isError: true)
        }
    }

    /// Bandeau après un ajout : avec la réaction de Zicou (« +5 🪙 pour Zicou ») quand le serveur en renvoie une.
    nonisolated static func addedText(_ title: String, zicou: [ZicouReaction]) -> String {
        let added = "« \(title) » ajouté 🎶"
        guard let reaction = zicou.first?.text, !reaction.isEmpty else { return added }
        return "\(added)\n\(reaction)"
    }

    func add(_ track: SpotifyTrack) async {
        guard let me = await currentIdentity() else { return }
        guard !me.name.isEmpty else {
            waitingTrack = track
            asksName = true
            return
        }
        busyTrack = track.id
        defer { busyTrack = nil }
        do {
            let zicou = try await api.enqueue(trackID: track.id, guestID: me.id, name: me.name)
            query = ""
            notice = Notice(text: MusicStore.addedText(track.title, zicou: zicou), isError: false)
            await reload()
        } catch {
            show(error)
        }
    }

    func confirm(name: String) async {
        let name = name.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !name.isEmpty, let me = await currentIdentity() else { return }
        remember(name: name)
        try? await api.hello(guestID: me.id, name: name)
        if let track = waitingTrack {
            waitingTrack = nil
            await add(track)
        }
    }

    func remove(_ item: QueueItem) async {
        guard let rid = item.rid, let me = await currentIdentity() else { return }
        do {
            try await api.remove(requestID: rid, guestID: me.id)
            await reload()
        } catch {
            show(error)
        }
    }

    func send(message: String) async -> Bool {
        let text = message.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty, let me = await currentIdentity() else { return false }
        do {
            try await api.message(text, guestID: me.id, name: me.name.isEmpty ? "Invité" : me.name)
            notice = Notice(text: "Message envoyé à l'hôte", isError: false)
            await reload()
            return true
        } catch {
            show(error)
            return false
        }
    }

    /// « Me prévenir quand mon titre passe » : abonne cet iPhone au besoin, puis le type « titre qui passe ».
    /// Éteint, seul ce type est coupé : l'iPhone reste abonné aux autres notifications choisies dans les Réglages.
    func setNotifyWhenPlaying(_ on: Bool) async {
        guard let me = await currentIdentity() else { return }
        do {
            let subscribed = await hasPushSubscription()
            if on && !subscribed {
                let device = try await PushRegistrar.shared.device()
                try await api.subscribePush(guestID: me.id, device: device)
                web?.writeLocal(Self.pushKey, String(data: try JSONSerialization.data(withJSONObject: device), encoding: .utf8))
            }
            trackWanted = try await api.setNotify(guestID: me.id, kind: "track", on: on).prefs["track"] ?? on
            if on { notice = Notice(text: "Tu seras prévenu quand ton titre passe 🔔", isError: false) }
        } catch {
            show(error)
        }
        let subscribed = await hasPushSubscription()
        notifyWhenPlaying = subscribed && trackWanted == true
    }

    /// Choix fait dans Réglages › Notifications : l'interrupteur de l'écran Musique suit.
    func trackPreferenceChanged(_ on: Bool, subscribed: Bool) {
        trackWanted = on
        notifyWhenPlaying = subscribed && on
    }

    private func reportActivity(requestID: String?, token: String) async {
        guard let me = await currentIdentity() else { return }
        if let requestID {
            try? await api.activityToken(guestID: me.id, requestID: requestID, token: token, environment: PushRegistrar.environment)
        } else {
            try? await api.activityStartToken(guestID: me.id, token: token, environment: PushRegistrar.environment)
        }
    }

    // MARK: Recherche

    private func scheduleSearch() {
        searchTask?.cancel()
        let text = query.trimmingCharacters(in: .whitespacesAndNewlines)
        guard text.count >= Self.minimumQuery else {
            results = []
            searching = false
            return
        }
        searchTask = Task { [weak self] in
            try? await Task.sleep(for: Self.searchDelay)
            guard !Task.isCancelled, let self else { return }
            self.searching = true
            defer { self.searching = false }
            do {
                let found = try await self.api.search(text)
                if !Task.isCancelled { self.results = found }
            } catch {
                if !Task.isCancelled { self.show(error) }
            }
        }
    }

    // MARK: Outils

    private func currentIdentity() async -> GuestIdentity? {
        if let identity { return identity }
        identity = await web?.guestIdentity()
        return identity
    }

    private func remember(name: String) {
        identity?.name = name
        web?.writeLocal("vp_name", name)
    }

    private func hasPushSubscription() async -> Bool {
        guard await web?.readLocal(Self.pushKey) != nil else { return false }
        return await PushRegistrar.shared.status() == "granted"
    }

    private func show(_ error: Error) {
        if case PartyAPIError.needsCode = error { settle(.needsCode); return }
        notice = Notice(text: error.localizedDescription, isError: true)
    }
}
#endif

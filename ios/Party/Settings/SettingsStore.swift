import Combine
import Foundation
import UIKit

/// Réglages natifs : le compte relié (carte du haut) et Réglages › Notifications, rangées par catégorie.
/// Trois sources : le serveur Party (invité, hôte), Supabase via le serveur (événements du compte),
/// et cet iPhone (autorisation iOS, Live Activity).
@MainActor
final class SettingsStore: ObservableObject {
    struct Notice: Equatable {
        let text: String
        let isError: Bool
    }

    enum EventsPhase: Equatable {
        case signedOut
        case loading
        case ready(EventNotifyState)
        case failed(String)
    }

    @Published private(set) var account: AccountSummary?
    /// Autorisation iOS : granted, denied ou default (jamais demandée).
    @Published private(set) var permission = "default"
    /// nil : code de la soirée pas encore saisi (le serveur refuse) ou hors ligne.
    @Published private(set) var guest: GuestNotifyState?
    #if BETA
    /// nil : pas l'hôte.
    @Published private(set) var host: AdminNotifyState?
    #endif
    /// Cet iPhone reçoit les notifications du COMPTE (événements, discussions…), même sans code de soirée (retour de
    /// l'admin du 19.11 : l'interrupteur du haut restait grisé en prod). Coupé seulement par l'interrupteur ; allumé sinon.
    @Published private(set) var accountOnDevice = UserDefaults.standard.object(forKey: SettingsStore.accountOnDeviceKey) as? Bool ?? true
    static let accountOnDeviceKey = "party.accountPushOnDevice"
    #if BETA
    /// Réglages › Compagnon : bandeaux « +5 🪙 pour Zicou » ; nil : pas de compte relié aux jeux (ou hors ligne).
    @Published private(set) var zicouReactions: Bool?
    /// Compagnon (Zicou) en bêta : ses réglages n'apparaissent que si le serveur l'a allumé (site de test). BETA seulement.
    @Published private(set) var compagnon = false
    #endif
    /// Discussions ouvertes sur ce site (/api/features.discussions) : sinon leurs réglages de notification sont cachés.
    @Published private(set) var discussions = false
    #if BETA || E2E_HOOKS
    /// Bar de la soirée allumé sur ce site (/api/features.bar) : sinon ses réglages de notification sont cachés.
    @Published private(set) var bar = false
    /// Agenda et Pronos allumés sur ce site (/api/features, 19.11 : site de test seulement) : sinon ni ligne ni réglage.
    /// BETA et recettes seulement : absents du binaire de l'App Store et de la BETA TestFlight, comme leurs écrans.
    @Published private(set) var agendaOn = false
    @Published private(set) var pronosOn = false
    #endif
    @Published private(set) var events: EventsPhase = .signedOut
    #if BETA
    @Published private(set) var liveActivities = LiveActivitySetting.isEnabled
    #endif
    /// Mon profil ; nil tant qu'il n'est pas lu (ou pas connecté).
    @Published private(set) var profile: MemberProfile?
    @Published private(set) var profileError: String?
    @Published private(set) var savingProfile = false
    @Published private(set) var subscriptions: Subscriptions?
    @Published private(set) var subscriptionsError: String?
    /// Type en cours d'enregistrement (interrupteur désactivé pendant ce temps).
    @Published private(set) var saving: Set<String> = []
    @Published var notice: Notice?

    private let api: PartyAPI
    private weak var web: WebStorage?
    #if BETA
    private let isHost: () -> Bool
    /// L'interrupteur de l'écran Musique suit le type « titre qui passe ».
    private let trackChanged: (Bool, Bool) -> Void
    #endif

    /// Réglages › Groupes (même session de compte).
    private(set) lazy var groups = GroupsStore(api: api, web: web)
    private(set) lazy var tricount = TricountStore(api: api, web: web)
    /// Réglages › Autres apps › Agenda : pastille des demandes de rendez-vous, calendriers de l'iPhone (PartyNative.agenda).
    /// Agenda et Pronos : BETA seulement, absents du binaire de l'App Store (contrôle Apple du 26.11).
    #if BETA || E2E_HOOKS
    private(set) lazy var agenda = AgendaStore(api: api, web: web)
    /// Réglages › Autres apps › Pronos (17.11) : pastille « à jouer / à dévoiler » et écrans natifs.
    private(set) lazy var pronos = PronosStore(api: api, web: web)
    #endif
    private(set) lazy var aiEvent: AIEventStore = {
        let store = AIEventStore(api: api, web: web)
        store.moderation = moderation  // CGU exigées : feuille « Avant de publier » puis nouvel essai
        return store
    }()
    private(set) lazy var groupAdmin = GroupAdminStore(api: api, web: web)
    /// Connexion, déconnexion, suppression, annonces, stats de jeu.
    private(set) lazy var session = AccountStore(api: api, web: web, settings: self)
    /// Nom public, numéro montré par groupe, fiches profil.
    private(set) lazy var privacy = PrivacyStore(api: api, web: web)
    /// Réglages › Mes amis dans Party : contacts inscrits, à inviter, mon lien personnel.
    private(set) lazy var friends = FriendsStore(api: api, web: web)
    /// Lune des Réglages et pause des Discussions.
    private(set) lazy var pause = PauseStore(api: api, web: web)
    /// Modération commune : Personnes bloquées, conditions d'utilisation (Réglages › Confidentialité).
    private(set) lazy var moderation = ModerationStore(api: api, web: web)
    /// Réglages › Confidentialité › Discussions (18.11) : demandes de message, confirmations de lecture.
    private(set) lazy var chatPrefs = ChatPrefsStore(api: api, web: web)

    #if BETA
    init(api: PartyAPI, web: WebStorage, isHost: @escaping () -> Bool, trackChanged: @escaping (Bool, Bool) -> Void) {
        self.api = api
        self.web = web
        self.isHost = isHost
        self.trackChanged = trackChanged
    }

    var hostMode: Bool { host != nil }
    #else
    // Hôte de la soirée (Musique, parties, avis reçus) et « Ton titre arrive » : BETA seulement (décision du 16.12).
    init(api: PartyAPI, web: WebStorage) {
        self.api = api
        self.web = web
    }

    var hostMode: Bool { false }
    #endif
    var deviceSubscribed: Bool {
        permission == "granted" && (guest?.subscribed == true || (account != nil && accountOnDevice))
    }
    /// L'interrupteur du haut : avec le code de la soirée (Musique) OU un compte connecté.
    var deviceToggleEnabled: Bool { guest != nil || account != nil }

    // MARK: Chargement

    /// Écran affiché : le compte seulement (rapide), la carte du haut en dépend.
    func refreshAccount() async {
        account = AccountSummary.parse(await web?.readLocal("vp_account"))
    }

    /// Ouverture de l'app : le compte connecté reçoit ses notifications sur cet iPhone, si iOS les autorise et que
    /// l'interrupteur du haut n'a pas été coupé. Jamais de demande d'iOS ici (aucune fenêtre au lancement).
    func syncAccountPushQuietly() async {
        await refreshAccount()
        permission = await PushRegistrar.shared.status()
        guard account != nil, permission == "granted", accountOnDevice else { return }
        await syncEventsPush(true)
    }

    /// Avant la déconnexion : cet iPhone ne reçoit plus les notifications des événements de ce compte.
    func accountWillSignOut() async {
        await syncEventsPush(false)
    }

    /// Après connexion ou déconnexion : tout ce qui venait de l'ancien compte est oublié, la carte du haut relue.
    func accountSwitched() async {
        profile = nil
        profileError = nil
        subscriptions = nil
        events = .signedOut
        await refreshAccount()
    }

    func loadNotifications() async {
        await refreshAccount()
        permission = await PushRegistrar.shared.status()
        #if BETA
        liveActivities = LiveActivitySetting.isEnabled
        #endif
        async let party: Void = loadParty()
        async let member: Void = loadEvents()
        _ = await (party, member)
        if permission == "granted" && (guest?.subscribed == true || accountOnDevice) { await syncEventsPush(true) }
    }

    /// Les événements du compte arrivent sur cet iPhone tant que ses notifications sont actives (sans erreur
    /// affichée : rien à faire pour la personne si le compte n'est pas connecté).
    private func syncEventsPush(_ on: Bool) async {
        guard account != nil, let token = await web?.accountToken() else { return }
        let known = on ? nil : await savedDevice()
        // Couper sans code de soirée : le jeton de cet iPhone (déjà autorisé, aucune demande d'iOS).
        let fresh = on || (known == nil && permission == "granted")
        guard let device = fresh ? try? await PushRegistrar.shared.register() : known else { return }
        try? await api.registerEventsPush(token: token, device: device, on: on)
    }

    private func savedDevice() async -> String? {
        await savedEndpoint().flatMap { $0.hasPrefix("apns:") ? String($0.dropFirst(5)) : nil }
    }

    /// Drapeaux du serveur (/api/features), lus dès l'ouverture des Réglages : sans eux, « Autres apps › Agenda » ne
    /// s'affichait qu'après un passage par Notifications (recette du 23.11).
    func loadFeatures() async {
        guard let features = try? await api.features() else { return }
        // App App Store (refus 1.4.3, 2.5.19) : Zicou, bar, Agenda et Pronos restent éteints quoi que dise le serveur ;
        // seule une version décrite à Apple pourra les rallumer.
        #if BETA || E2E_HOOKS
        let store = AppConfig.storeLocked  // recettes Release (E2E_HOOKS) : Pronos, Agenda gardés
        #endif
        #if BETA
        compagnon = !store && features.compagnon  // Zicou : BETA seulement
        #endif
        discussions = features.discussions
        #if BETA || E2E_HOOKS
        bar = !store && features.bar
        agendaOn = !store && features.agenda
        pronosOn = !store && features.pronos
        #endif
    }

    private func loadParty() async {
        await loadFeatures()
        if let me = await web?.guestIdentity() {
            guest = try? await api.notifyPrefs(guestID: me.id)
            #if BETA
            zicouReactions = compagnon && me.id.hasPrefix("acct-")
                ? (try? await api.zicouReactions(guestID: me.id))?.enabled : nil
            #endif
        }
        #if BETA
        host = isHost() ? try? await api.adminNotifyPrefs() : nil
        #endif
    }

    private func loadEvents() async {
        guard account != nil, let token = await web?.accountToken() else {
            events = .signedOut
            return
        }
        if case .ready = events {} else { events = .loading }
        do {
            let state = try await api.eventNotifyPrefs(token: token)
            events = .ready(state)
            pause.apply(state.prefs)
        } catch {
            events = .failed(Self.accountMessage(error))
        }
    }

    // MARK: Mon profil

    func loadProfile() async {
        guard let token = await web?.accountToken() else {
            profileError = "Connecte-toi pour modifier ton profil"
            return
        }
        do {
            profile = try await api.profile(token: token)
            profileError = nil
        } catch {
            profileError = Self.accountMessage(error)
        }
    }

    /// true : enregistré. La page relit le compte (surnom et photo partout : jeux, carte des Réglages).
    func saveProfile(first: String, last: String, nickname: String, photo: Data?) async -> Bool {
        guard let token = await web?.accountToken() else { return false }
        savingProfile = true
        defer { savingProfile = false }
        do {
            profile = try await api.updateProfile(token: token, firstName: ProfileRules.clean(first), lastName: ProfileRules.clean(last),
                                                  nickname: ProfileRules.clean(nickname), photo: photo)
            await web?.accountChanged()
            await refreshAccount()
            notice = Notice(text: "✓ Profil enregistré", isError: false)
            return true
        } catch {
            notice = Notice(text: Self.accountMessage(error), isError: true)
            return false
        }
    }

    // MARK: Abonnements

    func loadSubscriptions() async {
        guard let token = await web?.accountToken() else {
            subscriptionsError = "Connecte-toi pour suivre des catégories et des tags"
            return
        }
        do {
            subscriptions = try await api.subscriptions(token: token)
            subscriptionsError = nil
        } catch {
            subscriptionsError = Self.accountMessage(error)
        }
    }

    func setSubscription(_ kind: String, _ id: String, _ on: Bool) async {
        guard let before = subscriptions, let token = await web?.accountToken() else { return }
        subscriptions = before.setting(kind, id, on)
        await save("sub." + id) {
            do {
                subscriptions = try await api.setSubscription(token: token, kind: kind, id: id, on: on)
            } catch {
                subscriptions = before
                throw PartyAPIError.server(Self.accountMessage(error))
            }
        }
    }

    // MARK: Cet iPhone

    /// Notifications de la soirée sur cet iPhone (musique, jeux, avis) : abonnement de l'appareil.
    func setDevice(_ on: Bool) async {
        // Soirée (code saisi dans Musique) : l'abonnement de l'invité en plus de celui du compte.
        let me = guest == nil ? nil : await web?.guestIdentity()
        await save("device") {
            if on {
                if let me { try await subscribeDevice(me) } else { _ = try await PushRegistrar.shared.register() }
                setAccountOnDevice(true)
                await syncEventsPush(true)
            } else {
                await syncEventsPush(false)
                setAccountOnDevice(false)
                if me != nil, let endpoint = await savedEndpoint() {
                    try await api.unsubscribePush(endpoint: endpoint)
                    web?.writeLocal(PushRegistrar.pageKey, nil)
                }
            }
            if let me { guest = try await api.notifyPrefs(guestID: me.id) }
            permission = await PushRegistrar.shared.status()
            #if BETA
            trackChanged(guest?.prefs["track"] ?? true, deviceSubscribed)
            #endif
        }
    }

    private func setAccountOnDevice(_ on: Bool) {
        accountOnDevice = on
        UserDefaults.standard.set(on, forKey: Self.accountOnDeviceKey)
    }

    #if BETA
    func setLiveActivities(_ on: Bool) {
        LiveActivitySetting.isEnabled = on
        liveActivities = on
        if !on { TrackActivities.endAll() }
        notice = Notice(text: on ? "Le décompte de ton titre s'affichera dans la Dynamic Island"
                                 : "Plus de décompte dans la Dynamic Island", isError: false)
    }
    #endif

    /// Bandeau « Active les notifications » d'un événement (avis c77d117ab172, 13.11) : la demande d'iOS, puis cet iPhone
    /// abonné (soirée et événements du compte) ; refusées avant : les Réglages d'iOS s'ouvrent (seul endroit pour les rallumer).
    func enableFromPage() async -> String {
        if await PushRegistrar.shared.status() == "denied" {
            openSystemSettings()
            return "denied"
        }
        await setDevice(true)
        permission = await PushRegistrar.shared.status()
        return permission
    }

    func openSystemSettings() {
        if let url = URL(string: UIApplication.openNotificationSettingsURLString) { UIApplication.shared.open(url) }
    }

    // MARK: Soirée (invité, hôte)

    /// Un type choisi alors que l'iPhone n'est pas abonné : on l'abonne d'abord, sinon rien n'arriverait.
    func setGuest(_ kind: String, _ on: Bool) async {
        guard let me = await web?.guestIdentity() else { return }
        await save(kind) {
            if on && !deviceSubscribed { try await subscribeDevice(me) }
            guest = try await api.setNotify(guestID: me.id, kind: kind, on: on)
            #if BETA
            if kind == "track" { trackChanged(on, deviceSubscribed) }
            #endif
        }
    }

    #if BETA
    /// Réactions de Zicou (serveur Party, app/pet_reactions.py) : jamais une notification, seulement un bandeau.
    func setZicouReactions(_ on: Bool) async {
        guard let me = await web?.guestIdentity(), me.id.hasPrefix("acct-") else { return }
        await save("pet.reactions") {
            zicouReactions = try await api.zicouReactions(guestID: me.id, on: on).enabled
        }
    }
    #endif

    #if BETA
    func setHost(_ kind: String, _ on: Bool) async {
        await save("host." + kind) {
            if on {
                let device = try await PushRegistrar.shared.device()
                try await api.subscribeAdminPush(device: device)
                permission = await PushRegistrar.shared.status()
            }
            host = try await api.setAdminNotify(kind: kind, on: on)
        }
    }
    #endif

    // MARK: Événements (compte)

    func setEvents(_ key: String, _ value: Any) async {
        guard case .ready(var state) = events, let token = await web?.accountToken() else { return }
        let before = state
        state.prefs = Self.applying(key, value, to: state.prefs)
        events = .ready(state)  // tout de suite à l'écran ; remis comme avant si l'enregistrement échoue
        await save("events." + key) {
            do {
                events = .ready(try await api.updateEventNotifyPrefs(token: token, patch: [key: value]))
            } catch {
                events = .ready(before)
                throw PartyAPIError.server(Self.accountMessage(error))
            }
        }
    }

    func setQuietHours(_ on: Bool) async {
        guard case .ready(var state) = events, let token = await web?.accountToken() else { return }
        let before = state
        state.prefs.quietStart = on ? QuietTime.defaultStart : nil
        state.prefs.quietEnd = on ? QuietTime.defaultEnd : nil
        events = .ready(state)
        let patch: [String: Any] = on ? ["quiet_start": QuietTime.defaultStart, "quiet_end": QuietTime.defaultEnd]
                                      : ["quiet_start": NSNull(), "quiet_end": NSNull()]
        await save("events.quiet") {
            do {
                events = .ready(try await api.updateEventNotifyPrefs(token: token, patch: patch))
            } catch {
                events = .ready(before)
                throw PartyAPIError.server(Self.accountMessage(error))
            }
        }
    }

    /// Début ou fin des heures de silence ; début = fin refusé (la plage serait vide).
    func setQuietTime(start: Bool, _ date: Date) async {
        guard case .ready(let state) = events else { return }
        let text = QuietTime.text(date)
        if QuietTime.same(text, start ? state.prefs.quietEnd : state.prefs.quietStart) {
            notice = Notice(text: "Le début et la fin des heures de silence doivent être différents", isError: true)
            return
        }
        await setEvents(start ? "quiet_start" : "quiet_end", text)
    }

    func toggleReminder(_ key: String, _ on: Bool) async {
        guard case .ready(let state) = events else { return }
        await setEvents("reminders", EventChoices.reminders(state.prefs.reminders, toggling: key, on: on))
    }

    // MARK: Outils

    private func subscribeDevice(_ me: GuestIdentity) async throws {
        let device = try await PushRegistrar.shared.device()
        try await api.subscribePush(guestID: me.id, device: device, keepPrefs: true)
        web?.writeLocal(PushRegistrar.pageKey, String(data: try JSONSerialization.data(withJSONObject: device), encoding: .utf8))
        #if BETA
        if isHost() { try? await api.subscribeAdminPush(device: device) }
        #endif
        permission = await PushRegistrar.shared.status()
    }

    private func savedEndpoint() async -> String? {
        guard let saved = await web?.readLocal(PushRegistrar.pageKey), let data = saved.data(using: .utf8) else { return nil }
        return (try? JSONSerialization.jsonObject(with: data) as? [String: Any])?["endpoint"] as? String
    }

    private func save(_ key: String, _ work: () async throws -> Void) async {
        saving.insert(key)
        defer { saving.remove(key) }
        do {
            try await work()
        } catch PartyAPIError.needsCode {
            #if BETA
            notice = Notice(text: AppConfig.isStoreApp ? "Entre d'abord le code de la soirée (champ Code de l'onglet Jeux)" : "Entre d'abord le code de la soirée (onglet Musique)", isError: true)
            #else
            notice = Notice(text: "Connecte-toi d'abord avec ton numéro, puis réessaie.", isError: true)
            #endif
        } catch {
            notice = Notice(text: error.localizedDescription, isError: true)
        }
    }

    /// Le serveur répond 401 quand la session du compte a expiré (PartyAPI le lit comme « code requis »).
    private static func accountMessage(_ error: Error) -> String {
        if case PartyAPIError.needsCode = error { return "Ta connexion a expiré : reconnecte-toi dans Événements" }
        return error.localizedDescription
    }

    static func applying(_ key: String, _ value: Any, to prefs: EventNotificationPrefs) -> EventNotificationPrefs {
        var p = prefs
        switch (key, value) {
        case ("push_enabled", let v as Bool): p.pushEnabled = v
        case ("new_event", let v as String): p.newEvent = v
        case ("event_changed", let v as Bool): p.eventChanged = v
        case ("poll_new", let v as Bool): p.pollNew = v
        case ("date_fixed", let v as Bool): p.dateFixed = v
        case ("poll_nudge", let v as Bool): p.pollNudge = v
        case ("waitlist", let v as Bool): p.waitlist = v
        case ("reminders", let v as [String]): p.reminders = v
        case ("chat", let v as String): p.chat = v
        case ("rsvp_mine", let v as Bool): p.rsvpMine = v
        case ("proposals", let v as Bool): p.proposals = v
        case ("group_broadcasts", let v as Bool): p.groupBroadcasts = v
        case ("announcements", let v as Bool): p.announcements = v
        case ("rsvp_set", let v as Bool): p.rsvpSet = v
        case ("invites", let v as Bool): p.invites = v
        case ("proposal_result", let v as Bool): p.proposalResult = v
        case ("link_join", let v as Bool): p.linkJoin = v
        case ("group_messages", let v as Bool): p.groupMessages = v
        case ("group_invites", let v as Bool): p.groupInvites = v
        case ("group_joins", let v as Bool): p.groupJoins = v
        case ("group_added", let v as Bool): p.groupAdded = v
        case ("ticket_pay_declared", let v as Bool): p.ticketPayDeclared = v
        case ("ticket_pay_confirmed", let v as Bool): p.ticketPayConfirmed = v
        case ("ticket_issued", let v as Bool): p.ticketIssued = v
        case ("direct_messages", let v as Bool): p.directMessages = v
        case ("message_requests", let v as Bool): p.messageRequests = v
        #if BETA || E2E_HOOKS
        case ("booking_requests", let v as Bool): p.bookingRequests = v
        case ("pronos", let v as Bool): p.pronos = v
        case ("bar_served", let v as Bool): p.barServed = v
        case ("bar_changed", let v as Bool): p.barChanged = v
        case ("bar_refund_confirmed", let v as Bool): p.barRefundConfirmed = v
        case ("bar_refund_declared", let v as Bool): p.barRefundDeclared = v
        #endif
        #if BETA
        case ("contact_joins", let v as Bool): p.contactJoins = v
        case ("referral_joins", let v as Bool): p.referralJoins = v
        case ("pet_daily", let v as Bool): p.petDaily = v
        case ("pet_alerts", let v as Bool): p.petAlerts = v
        case ("pet_gifts", let v as Bool): p.petGifts = v
        case ("pet_streaks", let v as Bool): p.petStreaks = v
        case ("pet_bar", let v as Bool): p.petBar = v
        #endif
        case ("moderation_reports", let v as Bool): p.moderationReports = v
        case ("moderation_notices", let v as Bool): p.moderationNotices = v
        case ("member_signups", let v as Bool): p.memberSignups = v
        case ("announce_requests", let v as Bool): p.announceRequests = v
        case ("group_event_requests", let v as Bool): p.groupEventRequests = v
        case ("announce_results", let v as Bool): p.announceResults = v
        case ("quiet_start", let v as String): p.quietStart = v
        case ("quiet_end", let v as String): p.quietEnd = v
        default: break
        }
        return p
    }
}

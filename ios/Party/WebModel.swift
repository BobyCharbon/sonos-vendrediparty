import Combine
import WebKit

/// État partagé de la vue web : la page à ouvrir et l'écran « hors ligne ».
@MainActor
final class WebModel: ObservableObject {
    @Published var failed = false
    /// Le serveur a répondu « occupé » (502/503/504) au chargement de la page : il redémarre (mise à jour).
    @Published var serverBusy = false
    /// Message pour tout le monde décrit par la page (notice.js) : maintenance, information, annonce, serveur absent.
    @Published private(set) var notice: PartyNoticeState?
    #if BETA || E2E_HOOKS
    /// Pyramide : cartes à mémoriser, dans un panneau protégé des captures (SecretCards.swift ; absent de l'App Store).
    @Published private(set) var secretCards: SecretCardsState?
    #endif
    /// Écran « Créer un événement avec l'IA », demandé par le module Événements.
    @Published var aiEventOpen = false
    #if BETA
    /// « ✨ Modifier avec l'IA » sur un événement : son id (nil : l'écran IA crée un événement). BETA locale seulement.
    @Published var aiEditEventId: String?
    #endif
    /// « Scanner les billets » (module Événements) : lecteur QR natif ouvert, le texte lu revient à la page.
    @Published var ticketScanOpen = false
    /// Discussion d'un événement ouverte en natif (« Discussion » sur sa fiche, notification) : l'id de l'événement.
    @Published var eventChatID: String?
    #if BETA || E2E_HOOKS
    /// Pronos (17.11) : écran natif par-dessus la page (PartyNative.pronos, notification ?prono=<id>).
    /// BETA seulement : absents du binaire de l'App Store (contrôle Apple du 26.11).
    @Published var pronoRoute: PronoRoute?
    /// Pronos d'un groupe (page native du groupe) : seulement s'ils sont allumés sur le site.
    var groupPronos: PronosStore? { settings?.pronosOn == true ? settings?.pronos : nil }
    #endif
    #if BETA || E2E_HOOKS
    /// Souvenirs (24.11) : appareil photo ou story en plein écran (PartyNative.souvenirs, notification, bulle).
    /// BETA seulement : absents du binaire de l'App Store (contrôle Apple du 26.11).
    @Published var souvenirRoute: SouvenirRoute?
    /// Données des Souvenirs (relais /api/account/souvenirs/rpc, envoi des photos, bulles des Discussions).
    private(set) var souvenirs: SouvenirsStore?
    /// Événement de l'écran Souvenirs ouvert : la page le relit à la fermeture.
    private var souvenirEvent: String?
    private var waitingSouvenir: SouvenirRoute?
    #endif
    /// Discussions v2 (18.11) : « Nouveau message » ou mini-profil demandés par la page (PartyNative.chat).
    @Published var peopleRoute: PeopleRoute?
    /// Groupes en natif (18.11, « tout en natif ») : liste, page ou création, plein écran par-dessus l'app.
    @Published var groupRoute: GroupRoute?
    /// Personnes des Discussions (Nouveau message, mini-profil, « Envoyer un message ») : relais /api/account/chats/rpc.
    private(set) var people: PeopleStore?
    /// Ses infos ouvertes d'emblée (« Réglages » de la fiche : PartyNative.chat.openEventSettings).
    @Published var eventChatInfo = false
    /// Données de cette discussion (même écran que Discussions, routes de l'événement).
    private(set) var eventChats: ChatsStore?
    private var ticketScanReply: CheckedContinuation<String?, Never>?
    private var chatsPreloaded = false
    #if BETA
    /// « Ajouter un titre » choisi avant que la page ait décrit ses onglets (lancement à froid).
    private var musicSearchWanted = false
    #endif
    /// Onglets de la page affichée ; nil sur une page sans barre d'onglets (admin, TV…).
    @Published private(set) var tabs: TabBarState?
    #if BETA
    /// Bulle de Zicou décrite par la page (pet/zicou-home.js) ; nil tant que la page n'en a rien dit (Zicou éteint).
    @Published private(set) var zicouBubble: ZicouBubbleState?
    #endif
    #if BETA
    /// Écrans que l'hôte gère dans la page (« Gérer la soirée », « Gérer les retours ») plutôt qu'en vue invité
    /// native ; retenu écran par écran, d'une ouverture à l'autre. Sans effet pour un invité.
    @Published private(set) var hostManagedScreens = WebModel.savedManagedScreens() {
        didSet { UserDefaults.standard.set(hostManagedScreens.sorted(), forKey: Self.hostScreensKey) }
    }
    private static let hostScreensKey = "hostManagedScreens"
    /// Réglage de la version précédente (Musique seulement), repris une fois.
    private static let legacyMusicKey = "musicHostManages"
    #endif
    /// Dernier onglet de contenu (Musique, Jeux…) : contexte d'une idée envoyée depuis « Ton avis ».
    private(set) var lastContentTab: String?
    private static let settingsTabs: Set<String> = ["feedback", "account", "host", "notice", "stats"]
    /// Écrans de la page rangés sous Réglages (index.html, SUB_SCREENS) : ouverts depuis les Réglages natifs.
    private static let settingsSubScreens: Set<String> = ["host", "notice", "stats"]
    let start: URL
    weak var webView: WKWebView?
    /// Adresse demandée avant que la vue web existe (app lancée par un lien ou une notification).
    private var pending: URL?
    /// Page en cours de chargement qui n'a pas encore décrit ses onglets.
    private var awaitingTabs = false

    init(start: URL) {
        self.start = start
    }

    /// Onglets natifs (Musique, Ton avis : BETA seulement depuis le 16.12), avec la même session que la page.
    #if BETA
    private(set) var music: MusicStore?
    private(set) var feedback: FeedbackStore?
    #endif
    private(set) var settings: SettingsStore?
    #if BETA
    private(set) var hostMusic: HostMusicStore?
    /// Retours reçus (hôte), dans l'onglet « Retours » natif.
    private(set) var feedbackAdmin: FeedbackAdminStore?
    #endif
    /// Discussions de groupe (avis n°10), onglet natif.
    private(set) var chats: ChatsStore?
    /// Discussions ouvertes sur ce site (/api/features.discussions ; absent ou hors ligne : fermées). Fermées : ni
    /// onglet, ni « Écrire », ni conversation ouverte par un lien ou une notification.
    @Published private(set) var discussions = false
    private var api: PartyAPI?
    private var accountCheck: Task<Void, Never>?

    #if BETA
    /// L'hôte gère la soirée dans l'écran natif (« Gérer la soirée ») plutôt qu'en vue invité ; retenu.
    @Published var hostNativeMusic = UserDefaults.standard.bool(forKey: "hostNativeMusic") {
        didSet { UserDefaults.standard.set(hostNativeMusic, forKey: "hostNativeMusic") }
    }
    #endif
    #if BETA
    private var cookieWatcher: CookieWatcher?
    #endif

    /// Page du compte ouverte depuis les Réglages natifs (Mon profil, Confidentialité…) : la page s'affiche à la
    /// place de l'écran natif ; « Réglages » (ou l'onglet) y revient.
    @Published private(set) var pageDetail: String?

    /// Ce que les Réglages natifs ouvrent dans la page, en attendant leur version native.
    enum PagePlace: Equatable {
        /// Écran du module Événements (/settings/profile…), dans l'onglet Réglages.
        case account(String)
        /// Onglet de la page (notice : Annonce et maintenance, feedback : Ton avis).
        case tab(String)
        #if BETA
        /// Page /admin de la soirée (Musique de l'hôte, BETA seulement).
        case admin
        #endif
        #if BETA || E2E_HOOKS
        /// Agenda (17.11) : /events/agenda dans l'onglet Événements (Réglages › Autres apps › Agenda). Absent du binaire
        /// de l'App Store et de la BETA TestFlight, comme tout l'Agenda.
        case agenda
        #endif
    }

    func attach(_ webView: WKWebView) {
        self.webView = webView
        let cookieStore = webView.configuration.websiteDataStore.httpCookieStore
        let api = PartyAPI(base: start, jar: WebCookieJar(cookieStore))
        self.api = api
        refreshFeatures()
        // Session d'hôte (vp_admin) ou code saisi après le chargement de la page : l'extension « Partager »
        // reçoit la session à jour à chaque changement de cookie. BETA seulement : l'app App Store et la BETA TestFlight
        // n'embarquent plus l'extension (décision du 16.12), rien ne part dans un trousseau partagé.
        #if BETA
        cookieWatcher = CookieWatcher(store: cookieStore) { [weak self] in
            Task { await self?.shareSession() }
        }
        #endif
        #if BETA
        music = MusicStore(api: api, web: self)
        music?.start()  // suivi de la file dès le lancement (PartyApp le relance au retour au premier plan)
        feedback = FeedbackStore(api: api, web: self) { [weak self] in self?.lastContentTab }
        #endif
        #if BETA
        hostMusic = HostMusicStore(api: api, web: self)
        feedbackAdmin = FeedbackAdminStore(api: api, web: self)
        #endif
        chats = ChatsStore(api: api, web: self)
        // Discussions natives : la pastille de l'onglet (page, `chatsBadge`) suit la liste aussitôt (lu, nouveau message).
        chats?.onBadge = { [weak self] n in self?.webView?.evaluateJavaScript(Self.chatsBadgeScript(n)) }
        eventChats = ChatsStore(api: api, web: self, forEvents: true)
        people = PeopleStore(api: api, web: self,
                             openChat: { [weak self] chat in self?.openChatNow(chat) },
                             openEvent: { [weak self] event in self?.openEvent(event) })
        // « Répondre » depuis une notification de discussion : le jeton du compte vient de la page (agent G).
        ChatNotificationActions.web = self
        // Notification touchée avant que l'app soit prête (lancement à froid) : la discussion s'ouvre maintenant.
        if let waiting = waitingEventChat {
            waitingEventChat = nil
            openEventChat(waiting.id, info: waiting.info)
        }
        // App App Store : pas de Souvenirs (ni bulles, ni bandeau, ni story) : le store reste nil.
        #if BETA || E2E_HOOKS
        souvenirs = AppConfig.storeLocked ? nil : SouvenirsStore(api: api, web: self)
        souvenirs?.openStory = { [weak self] event in self?.openSouvenirs(.story(event)) }
        if let waiting = waitingSouvenir {
            waitingSouvenir = nil
            openSouvenirs(waiting)
        }
        #endif
        // Noms des contacts (« Nom · pseudo ») : reconnaissance au lancement, puis à chaque changement du répertoire.
        // BETA seulement : l'app App Store ne lit jamais le répertoire (16.12).
        #if BETA
        ContactNames.shared.configure(api: api, web: self)
        #endif
        #if BETA
        settings = SettingsStore(api: api, web: self, isHost: { [weak self] in self?.isHost ?? false },
                                 trackChanged: { [weak self] on, subscribed in
                                     self?.music?.trackPreferenceChanged(on, subscribed: subscribed)
                                 })
        #else
        settings = SettingsStore(api: api, web: self)
        #endif
        webView.load(URLRequest(url: pending ?? start))
        pending = nil
    }

    #if BETA
    /// Crée un événement avec l'IA à partir d'un lien (partagé depuis Safari, Instagram… par l'extension « Partager »,
    /// BETA seulement depuis le 16.12).
    func startAIEvent(link: String) {
        guard let store = settings?.aiEvent else {
            SharedSession.savePendingEvent(link)  // l'app n'est pas prête : on réessaiera à la prochaine ouverture
            return
        }
        aiEditEventId = nil
        aiEventOpen = true
        Task { await store.start(link: link) }
    }
    #endif

    /// Ouvre le lecteur QR natif pour un billet ; rend le texte lu, ou nil si l'on ferme (une demande à la fois).
    func scanTicket() async -> String? {
        finishTicketScan(nil)
        return await withCheckedContinuation { reply in
            ticketScanReply = reply
            ticketScanOpen = true
        }
    }

    /// Fin du scan (QR lu, ou feuille fermée) : la page reçoit la réponse une seule fois.
    func finishTicketScan(_ text: String?) {
        let reply = ticketScanReply
        ticketScanReply = nil
        ticketScanOpen = false
        reply?.resume(returning: text)
    }

    func open(_ requested: URL) {
        // Jeux, Musique, Zicou (décision du 16.12) : un lien, un QR ou une notification vers eux ouvre Événements.
        let url = Self.storeTarget(requested)
        // Lien d'un pot commun (/pot/<lien>, ancien /tricount/<lien>) : Réglages › Pot commun ouvre « Rejoindre », la page ne change pas.
        if AppConfig.isInternal(url), let link = Self.tricountLink(in: url) {
            settings?.tricount.pendingJoin = link
            selectTab("account")
            return
        }
        // Lien d'invitation dans Party (/events/join/<lien>) : la feuille native « X t'invite sur Party » (Réglages).
        if AppConfig.isInternal(url), let invite = Self.appInviteLink(in: url) {
            settings?.friends.received(invite)
            selectTab("account")
            return
        }
        var target = AppConfig.isInternal(url) ? url : start
        // Demande de rendez-vous (Agenda allumé sur ce site) : page déjà prête → ouverte dans le module ; sinon la page la
        // lit au chargement (events-shell.js, PartyEvents.target). App App Store : storeTarget l'a déjà retirée.
        #if BETA || E2E_HOOKS
        if tabs != nil, webView != nil, settings?.agendaOn == true, let booking = Self.bookingRequested(in: target) {
            openAgenda(booking: booking)
            return
        }
        #endif
        // Notification d'un prono (?tab=events&prono=<id>) : le prono en natif, la page reste sur Événements.
        #if BETA || E2E_HOOKS
        if let prono = PronoRoute.requested(in: target) {
            openPronos(.open(prono))
            var parts = URLComponents(url: target, resolvingAgainstBaseURL: true)
            let kept = parts?.queryItems?.filter { $0.name != "prono" }
            parts?.queryItems = kept
            target = parts?.url ?? target
        }
        #endif
        // Notification « Les souvenirs sont dévoilés » (?tab=events&event=<id>&souvenirs=1) : la fiche derrière, la story
        // native par-dessus. (« souvenirs=review », photo signalée, reste à la page : la fiche en relecture.)
        #if BETA || E2E_HOOKS
        if let event = SouvenirLinks.storyRequested(in: target) {
            openSouvenirs(.story(event))
            target = SouvenirLinks.withoutStory(target)
        }
        #endif
        // Lien de la discussion d'un événement (/events/event/<id>/chat) : la fiche dans la page Party, la discussion
        // en natif par-dessus (même chemin que la notification).
        if AppConfig.isInternal(url), let event = Self.eventChatPath(in: url),
           var parts = URLComponents(url: start, resolvingAgainstBaseURL: true) {
            parts.queryItems = [URLQueryItem(name: "tab", value: "events"), URLQueryItem(name: "event", value: event),
                                URLQueryItem(name: "chat", value: "1")]
            target = parts.url ?? target
        }
        // Notification d'un message d'événement (?tab=events&event=<id>&chat=1) : la fiche dans la page, la discussion
        // en natif par-dessus.
        if let event = Self.eventChatRequested(in: target) {
            openEventChat(event)
            var parts = URLComponents(url: target, resolvingAgainstBaseURL: true)
            let kept = parts?.queryItems?.filter { $0.name != "chat" }
            parts?.queryItems = kept
            target = parts?.url ?? target
        }
        // Notification de discussion (?tab=chats&chat=<groupe>) : l'écran natif ouvre la conversation.
        if discussions { chats?.requested = Self.chatRequested(in: target) ?? chats?.requested }
        guard let webView else {
            pending = target
            return
        }
        failed = false
        webView.load(URLRequest(url: target))
    }

    func showTabs(_ described: TabBarState) {
        awaitingTabs = false
        // Double verrou (décision du 16.12) : même décrits par la page, Jeux, Musique et Zicou n'ont ni bouton ni écran ;
        // une page restée sur l'un d'eux repart sur Événements (une fois par description, jamais en boucle).
        let cut = Self.cutTabs()
        let state = described.removing(cut)
        if described.shows(cut), described != cutRedirected {
            cutRedirected = described
            selectTab("events")
        }
        #if BETA
        if musicSearchWanted {
            musicSearchWanted = false
            selectTab("music")
        }
        #endif
        if discussions && !chatsPreloaded {  // page chargée (session lisible) : la liste est prête avant l'onglet
            chatsPreloaded = true
            Task { [weak self] in await self?.chats?.preload() }
        }
        guard state != tabs else { return }
        let active = state.activeIndex.map { state.tabs[$0].id }
        if let active, !Self.settingsTabs.contains(active) {
            lastContentTab = active
        }
        if active != pageDetail { pageDetail = nil }
        tabs = state
    }

    /// Dernière description de la page renvoyée vers Événements (onglet coupé) : un seul renvoi par état.
    private var cutRedirected: TabBarState?

    /// Onglets que l'app ne montre jamais, même décrits par la page : Jeux et Musique hors de l'app App Store et de la BETA
    /// TestFlight (décision du 16.12, `storeLocked` ; les recettes E2E_HOOKS les gardent), Zicou partout où il n'est pas
    /// compilé (binaire sans BETA).
    nonisolated static func cutTabs(locked: Bool = AppConfig.storeLocked) -> Set<String> {
        // « Ton avis » (feedback) : sorti de l'app le 16.12 (le serveur refuse /api/feedback* à l'app, même en BETA locale).
        #if BETA
        return locked ? ["music", "games", "feedback"] : []
        #else
        return locked ? ["music", "games", "pet", "feedback"] : ["pet", "feedback"]
        #endif
    }

    /// Adresse vers un onglet coupé (?tab=games|music|pet, ?game= d'une partie, ?pin= de la soirée Musique, ?pet=) :
    /// Événements à la place (lien universel, QR, notification), sans message ni renvoi au site.
    nonisolated static func storeTarget(_ url: URL, cut: Set<String> = cutTabs(), locked: Bool = AppConfig.storeLocked) -> URL {
        guard !cut.isEmpty, var parts = URLComponents(url: url, resolvingAgainstBaseURL: true) else { return url }
        let items = parts.queryItems ?? []
        func has(_ name: String) -> Bool { items.contains { $0.name == name } }
        let tab = items.first { $0.name == "tab" }?.value ?? ""
        // App App Store et BETA : une adresse d'Événements ne garde que les paramètres d'une page de l'app ; celle d'une
        // fonction absente (demande de rendez-vous de l'Agenda, prono, souvenirs…) ouvre donc Événements (fiche gardée).
        if locked, tab == "events", items.contains(where: { !eventsParams.contains($0.name) }) {
            parts.queryItems = items.filter { eventsParams.contains($0.name) }
            return parts.url ?? url
        }
        let gone = cut.contains(tab) || (cut.contains("games") && has("game")) || (cut.contains("music") && has("pin"))
            || (cut.contains("pet") && has("pet"))
        guard gone else { return url }
        parts.path = "/"
        parts.queryItems = [URLQueryItem(name: "tab", value: "events")]
        parts.fragment = nil
        return parts.url ?? url
    }

    /// Paramètres d'Événements lus par la page (events-shell.js, PartyEvents.target) pour une page de l'app : fiche,
    /// billet scanné, discussion, Activité, page du module (?path=, que le module garde lui-même).
    nonisolated static let eventsParams: Set<String> = ["tab", "event", "ticket", "chat", "activity", "path"]

    var isHost: Bool { tabs?.host == true }

    /// Barre d'onglets dessinée par l'app (Discussions retirées quand le site les a fermées).
    var visibleTabs: TabBarState? { tabs?.visible(discussions: discussions) }

    /// Fonctions ouvertes sur ce site (au lancement et au retour au premier plan). Une erreur réseau garde l'état connu.
    func refreshFeatures() {
        guard let api else { return }
        Task { [weak self] in
            guard let features = try? await api.features() else { return }
            self?.featuresChanged(features)
        }
    }

    /// Compte supprimé (ou fermé) ailleurs pendant que l'app était ouverte : le serveur refuse le jeton (401). On
    /// déconnecte proprement et on montre l'écran de connexion, au lieu de laisser le module Événements afficher
    /// « Connexion interrompue » en boucle (recette du 26.11, D8). Hors ligne ou serveur lent : rien ne change.
    func dropAccountIfGone() {
        guard let api, accountCheck == nil else { return }
        accountCheck = Task { [weak self] in
            defer { self?.accountCheck = nil }
            guard let self, AccountSummary.parse(await self.readLocal("vp_account")) != nil,
                  let token = await self.accountToken() else { return }
            do {
                try await api.post("/api/account/link", body: ["token": token])
            } catch PartyAPIError.needsCode {
                await self.clearSession()
                await self.settings?.accountSwitched()
                self.settings?.notice = .init(text: "Ton compte n'est plus connecté : reconnecte-toi avec ton numéro.", isError: false)
                self.selectTab("account")  // « Se connecter »
            } catch {}
        }
    }

    func featuresChanged(_ features: PartyFeatures) {
        guard features.discussions != discussions else { return }
        discussions = features.discussions
        if discussions, tabs != nil, !chatsPreloaded {
            chatsPreloaded = true
            Task { [weak self] in await self?.chats?.preload() }
        }
    }

    nonisolated static func tricountLink(in url: URL) -> String? {
        let parts = url.pathComponents
        guard parts.count == 3, ["pot", "tricount"].contains(parts[1]),
              parts[2].range(of: "^[0-9a-fA-F-]{36}$", options: .regularExpression) != nil else { return nil }
        return parts[2].lowercased()
    }

    nonisolated static func appInviteLink(in url: URL) -> String? {
        let parts = url.pathComponents
        guard parts.count == 4, parts[1] == "events", parts[2] == "join",
              parts[3].range(of: "^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", options: .regularExpression) != nil
        else { return nil }
        return parts[3].lowercased()
    }

    nonisolated static func chatRequested(in url: URL) -> String? {
        let items = URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems ?? []
        guard items.first(where: { $0.name == "tab" })?.value == "chats",
              let chat = items.first(where: { $0.name == "chat" })?.value,
              chat.range(of: "^[0-9a-fA-F-]{36}$", options: .regularExpression) != nil else { return nil }
        return chat.lowercased()
    }

    /// Onglet natif affiché (nil : la page). L'hôte qui gère cet écran garde la page.
    var nativeScreen: String? {
        guard let screen = visibleTabs?.nativeScreen, screen != pageDetail else { return nil }
        #if BETA
        return isHost && hostManagedScreens.contains(screen) ? nil : screen
        #else
        return screen
        #endif
    }

    func show(_ place: PagePlace) {
        switch place {
        case .account(let path):
            guard let script = Self.call("frameRoute", path) else { return }
            pageDetail = "account"
            webView?.evaluateJavaScript(script)
        case .tab(let id) where Self.settingsSubScreens.contains(id):
            // Sous-écran de Réglages dans la page (Invités et messages, Mes stats) : pas de bouton dans la barre
            // d'onglets, on l'ouvre directement ; la page s'affiche à la place des Réglages natifs (« ‹ Réglages »).
            guard let script = Self.call("showTab", id) else { return }
            pageDetail = "account"
            webView?.evaluateJavaScript(script)
        case .tab(let id):
            selectTab(id)
        #if BETA
        case .admin:
            open(start.appendingPathComponent("admin"))
        #endif
        #if BETA || E2E_HOOKS
        case .agenda:
            openAgenda(booking: nil)
        #endif
        }
    }

    /// Retour aux Réglages natifs ; le module revient à sa page d'accueil pour la prochaine fois.
    func closePageDetail() {
        pageDetail = nil
        webView?.evaluateJavaScript("typeof frameRoute === 'function' && frameRoute('/account')")
        Task { await settings?.refreshAccount() }
    }

    #if BETA
    /// Écran natif que l'hôte gère en ce moment dans la page (bouton « Vue invité » pour revenir).
    var hostManagedScreen: String? {
        guard isHost, let screen = tabs?.nativeScreen, hostManagedScreens.contains(screen) else { return nil }
        return screen
    }

    func hostManages(_ screen: String) -> Bool {
        hostManagedScreens.contains(screen)
    }

    /// « Ancienne version » : la gestion de la soirée dans la page, en secours.
    func manageMusicInPage() {
        hostNativeMusic = false
        setHostManages(true, screen: "music")
    }

    /// L'hôte passe de la vue invité (natif) à la gestion dans la page pour cet écran, et inversement.
    func setHostManages(_ manages: Bool, screen: String) {
        if manages { hostManagedScreens.insert(screen) } else { hostManagedScreens.remove(screen) }
    }

    private static func savedManagedScreens() -> Set<String> {
        let defaults = UserDefaults.standard
        // « Retours » se gère désormais en natif : un ancien choix « dans la page » est oublié.
        if let saved = defaults.stringArray(forKey: hostScreensKey) { return Set(saved).subtracting(["feedback"]) }
        return defaults.bool(forKey: legacyMusicKey) ? ["music"] : []
    }
    #endif

    /// Nouvelle page : la barre actuelle reste jusqu'à ce que la page décrive la sienne (pas de clignement
    /// au rechargement) ; une page sans barre d'onglets (admin, TV…) la retire à la fin du chargement.
    func pageStarted() {
        awaitingTabs = true
        #if BETA || E2E_HOOKS
        secretCards = nil  // page rechargée : elle redemandera le panneau si la partie en est encore là
        #endif
    }

    /// iPhone Duo : posture et pli de l'écran (Fold.swift) ; nil sur les autres iPhone.
    @Published private(set) var fold: FoldState?

    func foldChanged(_ state: FoldState?) {
        fold = state
        if let state { webView?.evaluateJavaScript(state.script) }
    }

    func pageLoaded() {
        #if BETA
        Task { await shareSession() }
        #endif
        // Notifications du compte sur cet iPhone dès l'ouverture, sans passer par les Réglages (retour du 19.11).
        Task { [weak self] in try? await Task.sleep(nanoseconds: 3_000_000_000); await self?.settings?.syncAccountPushQuietly() }
        if let fold { webView?.evaluateJavaScript(fold.script) }  // page rechargée : elle reçoit l'état aussitôt
        guard awaitingTabs else { return }
        awaitingTabs = false
        tabs = nil
    }

    nonisolated static func eventChatRequested(in url: URL) -> String? {
        let items = URLComponents(url: url, resolvingAgainstBaseURL: true)?.queryItems ?? []
        func value(_ name: String) -> String? { items.first { $0.name == name }?.value }
        guard value("tab") == "events", value("chat") == "1", let id = value("event"),
              id.range(of: "^[0-9a-fA-F-]{36}$", options: .regularExpression) != nil else { return nil }
        return id.lowercased()
    }

    #if BETA || E2E_HOOKS
    /// Pronos (17.11) : liste, prono ou création, en écran natif par-dessus la page ; la base vérifie les droits.
    func openPronos(_ route: PronoRoute) {
        guard settings?.pronosOn == true else { return }  // Pronos gardés en test (19.11)
        Motion.animate(Motion.smooth) { pronoRoute = route }
    }
    #endif

    #if BETA || E2E_HOOKS
    /// Souvenirs : appareil photo ou story, plein écran par-dessus tout (la base vérifie les droits).
    func openSouvenirs(_ route: SouvenirRoute) {
        if AppConfig.storeLocked { return }
        guard souvenirs != nil else { waitingSouvenir = route; return }
        souvenirEvent = route.eventID
        Motion.animate(Motion.smooth) { souvenirRoute = route }
    }

    /// Fermeture de l'appareil photo ou de la story : la page relit son compteur (window.PartySouvenirs.changed),
    /// les bulles des Discussions sont relues.
    func souvenirsClosed() {
        souvenirRoute = nil
        if let event = souvenirEvent, let script = SouvenirLinks.changedScript(event) { webView?.evaluateJavaScript(script) }
        souvenirEvent = nil
        Task { await souvenirs?.refreshBubbles() }
    }
    #endif

    /// Groupes : la page d'un groupe, sa création (« new ») ou la liste (nil). Écrans NATIFS (18.11) par le relais des
    /// Discussions ; Discussions indisponibles (« Bientôt ») : les pages du module Événements, comme avant.
    func openGroupPage(_ target: String?) {
        if canWriteDirect {
            guard let route = GroupRoute.from(target) else { return }
            Motion.animate(Motion.smooth) { groupRoute = route }
            return
        }
        guard let path = GroupLook.pagePath(target) else { return }
        selectTab("events")
        webView?.evaluateJavaScript("window.PartyEvents && PartyEvents.open('\(path)')")
    }

    /// « Créer un événement pour le groupe » (page native du groupe) : le formulaire du module Événements, groupe coché.
    func openNewEvent(group: String) {
        guard let id = UUID(uuidString: group) else { return }
        selectTab("events")
        webView?.evaluateJavaScript("window.PartyEvents && PartyEvents.open('/events/event/new?group=\(id.uuidString.lowercased())')")
    }

    #if BETA || E2E_HOOKS
    /// Agenda (17.11) : la page de l'Agenda, ou une demande de rendez-vous (toucher de la notification booking_request),
    /// dans l'onglet Événements, sans recharger Party. BETA et recettes seulement (Agenda absent du binaire distribué).
    func openAgenda(booking: String?) {
        guard let path = Self.agendaPath(booking: booking) else { return }
        selectTab("events")
        webView?.evaluateJavaScript("window.PartyEvents && PartyEvents.open('\(path)')")
    }

    nonisolated static func agendaPath(booking: String?) -> String? {
        guard let booking else { return "/events/agenda" }
        guard let id = UUID(uuidString: booking) else { return nil }
        return "/events/agenda?booking=\(id.uuidString.lowercased())"
    }

    /// Notification d'une demande de rendez-vous : « /?tab=events&booking=<id> » (send-push, tapPath).
    nonisolated static func bookingRequested(in url: URL) -> String? {
        let items = URLComponents(url: url, resolvingAgainstBaseURL: true)?.queryItems ?? []
        guard items.first(where: { $0.name == "tab" })?.value == "events",
              let id = items.first(where: { $0.name == "booking" })?.value.flatMap(UUID.init(uuidString:)) else { return nil }
        return id.uuidString.lowercased()
    }
    #endif

    /// « Discussion » de la page d'un groupe (module Événements) : sa discussion dans l'onglet Discussions natif.
    func openGroupChat(_ id: String) {
        guard let chats, let id = UUID(uuidString: id) else { return }
        chats.requested = id.uuidString.lowercased()
        selectTab("chats")
    }

    /// « Discussion » d'un événement (sa fiche, une notification, un lien /events/event/<id>/chat) : l'écran natif façon
    /// WhatsApp, poussé par-dessus la page ; `info` : ses infos et réglages s'ouvrent d'emblée.
    func openEventChat(_ id: String, info: Bool = false) {
        guard id.range(of: "^[0-9a-fA-F-]{36}$", options: .regularExpression) != nil else { return }
        guard eventChats != nil else { waitingEventChat = (id, info); return }
        eventChatInfo = info
        Motion.animate(Motion.smooth) { eventChatID = id.lowercased() }
    }

    /// « ‹ » ou glissé depuis le bord : retour à la fiche de l'événement.
    func closeEventChat() {
        eventChatInfo = false
        eventChatID = nil
        // La fiche relit sa pastille des non-lus (EventChatEntry écoute « party-native-chat:closed »), cadre compris.
        webView?.evaluateJavaScript(Self.chatClosedScript)
    }

    /// La pastille de l'onglet Discussions est relue aussi : la discussion lue depuis la fiche ne compte plus (19.11).
    nonisolated static let chatClosedScript = "(function(){var e='party-native-chat:closed';window.dispatchEvent(new Event(e));"
        + "var f=document.getElementById('eventsFrame');try{f&&f.contentWindow&&f.contentWindow.dispatchEvent(new Event(e));}catch(x){}"
        + "if(typeof refreshChatsBadge==='function')refreshChatsBadge();})()"

    nonisolated static func chatsBadgeScript(_ n: Int) -> String {
        "typeof setChatsBadge==='function'&&setChatsBadge(\(max(0, n)))"
    }

    /// Discussion demandée avant que l'app soit prête (notification touchée au lancement).
    private var waitingEventChat: (id: String, info: Bool)?

    /// Lien vers la discussion d'un événement (/events/event/<id>/chat) : l'id de l'événement.
    nonisolated static func eventChatPath(in url: URL) -> String? {
        let parts = url.pathComponents
        guard parts.count == 5, parts[1] == "events", parts[2] == "event", parts[4] == "chat",
              parts[3].range(of: "^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", options: .regularExpression) != nil
        else { return nil }
        return parts[3].lowercased()
    }

    /// Événement créé par l'assistant IA : l'onglet Événements l'ouvre.
    func openEvent(_ id: String) {
        guard id.range(of: "^[0-9a-fA-F-]{36}$", options: .regularExpression) != nil else { return }
        selectTab("events")
        webView?.evaluateJavaScript("window.PartyEvents && PartyEvents.open('/events/event/\(id)')")
    }

    #if BETA || E2E_HOOKS
    /// Souvenirs : la fiche derrière la story native ; elle le sait (pas de didacticiel d'office).
    func openEvent(_ id: String, souvenirsNative: Bool) {
        guard souvenirsNative else { return openEvent(id) }
        guard id.range(of: "^[0-9a-fA-F-]{36}$", options: .regularExpression) != nil else { return }
        selectTab("events")
        webView?.evaluateJavaScript("window.PartyEvents && PartyEvents.open('/events/event/\(id)?souvenirs=native')")
    }
    #endif

    /// « Créer avec l'IA », étape 2 : le brouillon vient d'être enregistré, la page « Qui est invité » s'ouvre dans
    /// Événements (pré-réglage de qui voit, personnes citées cochées d'avance) ; on y choisit soi-même puis on publie.
    func openInvite(_ created: AIEvent.Created) {
        guard let path = AIEvent.invitePath(created.id, suggested: created.suggested.map(\.id), preset: created.preset) else { return }
        selectTab("events")
        webView?.evaluateJavaScript("window.PartyEvents && PartyEvents.open('\(path)')")
    }

    /// Messages directs : Discussions présentes et ouvertes (pas « Bientôt », réservé aux bêta-testeurs en production).
    var canWriteDirect: Bool {
        discussions && chats != nil && tabs?.tabs.contains { $0.id == "chats" && !$0.soon } == true
    }

    /// « Envoyer un message » : LA conversation privée avec ce membre (créée au besoin par `open_direct_chat` :
    /// conversation ou demande de message), ouverte dans l'onglet Discussions. Le numéro de la personne dans mes
    /// contacts (empreinte) prouve qu'on se connaît.
    func writeDirect(to user: String) async -> WriteDirectResult {
        guard let people else { return .refused(PeopleText.refusal(nil)) }
        return await people.openDirect(user)
    }

    /// Une conversation (directe ou de groupe) dans l'onglet Discussions natif, par-dessus rien : la discussion
    /// d'événement, les pronos et la feuille des personnes se ferment.
    func openChatNow(_ chat: String) {
        guard let chats, let id = UUID(uuidString: chat) else { return }
        if eventChatID != nil { closeEventChat() }
        #if BETA || E2E_HOOKS
        pronoRoute = nil
        #endif
        peopleRoute = nil
        groupRoute = nil
        chats.requested = id.uuidString.lowercased()
        selectTab("chats")
    }

    /// Pont de la page (PartyNative.chat.openDirect) : la conversation NATIVE avec cette personne ; si la base refuse
    /// (ou demande les règles), son mini-profil s'ouvre avec la raison et « Envoyer un message ».
    func openDirectFromPage(_ user: String) {
        guard canWriteDirect, let id = UUID(uuidString: user) else { return }
        let target = id.uuidString.lowercased()
        Task {
            if await writeDirect(to: target) != .opened { Motion.animate(Motion.smooth) { peopleRoute = .profile(target) } }
        }
    }

    /// Pont de la page (PartyNative.chat.newMessage) : « Nouveau message », avec la carte d'une soirée (event_id).
    func openNewMessage(event: String?) {
        guard canWriteDirect else { return }
        Motion.animate(Motion.smooth) { peopleRoute = .newMessage(event: event.flatMap(UUID.init(uuidString:))?.uuidString.lowercased()) }
    }

    #if BETA
    /// Fiche d'un membre › son Zicou : l'onglet Zicou de la page, sur sa visite (ami) ou sur le mien (« Adopter le mien »).
    func openZicou(visit: String?) {
        selectTab("pet")
        if let visit, visit.range(of: "^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", options: .regularExpression) != nil {
            webView?.evaluateJavaScript("window.Pet && Pet.visit('\(visit)')")
        }
    }
    #endif

    /// Lien interne « ?tab=chats&chat=<id> » suivi dans la page déjà chargée (fiche d'un joueur › Écrire, toucher
    /// d'une notification) : l'écran natif ouvre la conversation, la page ne se recharge pas.
    func openNativeChat(_ url: URL) -> Bool {
        // Discussion d'un événement (?tab=events&event=<id>&chat=1 ou /events/event/<id>/chat) : la fiche derrière, sans
        // recharger la page, et l'écran natif par-dessus.
        if tabs != nil, let event = Self.eventChatRequested(in: url) ?? Self.eventChatPath(in: url), eventChats != nil {
            openEvent(event)
            openEventChat(event)
            return true
        }
        // Souvenirs dévoilés (?tab=events&event=<id>&souvenirs=1) suivi dans la page : la fiche derrière, la story native.
        #if BETA || E2E_HOOKS
        if tabs != nil, souvenirs != nil, let event = SouvenirLinks.storyRequested(in: url) {
            openEvent(event, souvenirsNative: true)
            openSouvenirs(.story(event))
            return true
        }
        #endif
        guard discussions, tabs != nil, let chats, let chat = Self.chatRequested(in: url) else { return false }
        chats.requested = chat
        selectTab("chats")
        return true
    }

    #if BETA
    /// Toucher d'un onglet natif : la page l'applique comme un toucher dans sa propre barre.
    /// Action rapide de l'icône : le Compagnon (adresse de la page) ou Musique avec la recherche prête.
    func perform(_ action: QuickAction) {
        switch action.target() {
        case .page(let url):
            open(url)
        case .addTrack:
            if tabs == nil { musicSearchWanted = true } else { selectTab("music") }
            QuickAction.requestMusicSearch()
        }
    }
    #endif

    #if BETA || E2E_HOOKS
    func showSecretCards(_ state: SecretCardsState?) {
        guard state != secretCards else { return }
        secretCards = state
    }
    #endif

    func showNotice(_ state: PartyNoticeState?) {
        guard state != notice else { return }
        notice = state
    }

    /// ✕ d'une information ou d'une annonce : la page retient ce message comme masqué (même mémoire que le web).
    func hideNotice(_ id: String) {
        notice = nil
        guard let script = Self.call("window.PartyNotice && PartyNotice.hide", id) else { return }
        webView?.evaluateJavaScript(script)
    }

    #if BETA
    func showZicouBubble(_ state: ZicouBubbleState) {
        guard state != zicouBubble else { return }
        zicouBubble = state
    }

    /// Toucher de la bulle native : la page ouvre Zicou (onglet, ou l'accueil de l'œuf).
    func openZicouBubble() {
        webView?.evaluateJavaScript("window.ZicouHome && ZicouHome.openFromApp && ZicouHome.openFromApp()")
    }
    #endif

    func selectTab(_ id: String) {
        guard id.allSatisfy({ $0.isLetter }) else { return }  // identifiants de la page : events, chats…
        guard !Self.cutTabs().contains(id) else { return }  // Jeux, Musique, Zicou : jamais ouverts (16.12)
        if id == pageDetail { closePageDetail() }
        webView?.evaluateJavaScript("window.PartyTabs && PartyTabs.select('\(id)')")
    }

    /// Retour de la barre verticale (iPhone Duo) : l'écran d'avant de la page, sinon « ‹ Réglages ».
    var canGoBack: Bool {
        (nativeScreen == nil && visibleTabs?.back == true) || pageDetail != nil
    }

    func goBack() {
        if nativeScreen == nil, visibleTabs?.back == true {
            webView?.evaluateJavaScript("window.PartyTabs && PartyTabs.back && PartyTabs.back()")
        } else if pageDetail != nil {
            closePageDetail()
        }
    }

    /// Nouvel essai automatique depuis l'écran « hors ligne », qui reste affiché jusqu'au chargement réussi.
    func retryQuietly() {
        guard let webView, !webView.isLoading else { return }
        webView.load(URLRequest(url: webView.url ?? start))
    }

    func reload() {
        failed = false
        guard let webView else { return }
        if webView.url == nil {
            webView.load(URLRequest(url: start))
        } else {
            webView.reload()
        }
    }
}

extension WebModel: WebStorage {
    #if BETA
    /// Copie la session (identité + cookies du site) dans le trousseau partagé avec l'extension « Partager ».
    func shareSession() async {
        guard let webView, var me = await guestIdentity() else { return }
        // Prénom saisi dans l'extension « Partager » alors que la page n'en avait pas : la page le reprend.
        if me.name.isEmpty, let shared = SharedSession.load(), shared.guestID == me.id, !shared.name.isEmpty {
            me.name = shared.name
            writeLocal("vp_name", shared.name)
        }
        let cookies = await webView.configuration.websiteDataStore.httpCookieStore.allCookies()
            .filter { PartyAPI.cookie($0, appliesTo: start) }
        SharedSession.save(SessionSnapshot(base: start, guestID: me.id, name: me.name, cookies: cookies.map(StoredCookie.init)))
    }
    #endif

    func guestIdentity() async -> GuestIdentity? {
        guard let id = await readLocal("vp_guest"), !id.isEmpty else { return nil }
        return GuestIdentity(id: id, name: await readLocal("vp_name") ?? "")
    }

    func readLocal(_ key: String) async -> String? {
        guard let webView, let script = Self.call("localStorage.getItem", key) else { return nil }
        return try? await webView.evaluateJavaScript(script) as? String
    }

    func openInPage(_ url: URL) {
        open(url)
    }

    /// linkAccount (index.html) : relit le compte (vp_account) et l'identité de joueur ; le module Événements
    /// rechargé reprend le nouveau profil.
    func accountChanged() async {
        guard let webView else { return }
        let script = "if (typeof linkAccount === 'function') await linkAccount(); "
            + "const f = document.getElementById('eventsFrame'); if (f && f.contentWindow) f.contentWindow.location.reload();"
        _ = try? await webView.callAsyncJavaScript(script, arguments: [:], contentWorld: .page)
    }

    func storeSession(key: String, json: String) async {
        guard let webView else { return }
        _ = try? await webView.callAsyncJavaScript("localStorage.setItem(key, value)", arguments: ["key": key, "value": json],
                                                   contentWorld: .page)
        await accountChanged()
    }

    func clearSession() async {
        #if BETA
        PetWidgetBridge.forget()  // widgets Zicou : plus de compte, plus de Zicou
        #endif
        guard let webView else { return }
        // Le module Événements est rechargé avant de relier le compte : il ne peut plus réécrire l'ancienne session.
        let script = """
            const forget = () => Object.keys(localStorage).filter((k) => /^sb-.+-auth-token$/.test(k)).forEach((k) => localStorage.removeItem(k));
            forget();
            const f = document.getElementById('eventsFrame');
            if (f && f.contentWindow) f.contentWindow.location.reload();
            await new Promise((done) => setTimeout(done, 400));
            forget();
            if (typeof linkAccount === 'function') await linkAccount();
            """
        _ = try? await webView.callAsyncJavaScript(script, arguments: [:], contentWorld: .page)
    }

    /// freshToken (index.html) : jeton du compte, renouvelé au besoin par le serveur et réécrit pour le module.
    func accountToken() async -> String? {
        guard let webView else { return nil }
        let script = "return typeof freshToken === 'function' ? await freshToken() : null"
        let value = try? await webView.callAsyncJavaScript(script, arguments: [:], contentWorld: .page)
        return (value as? String).flatMap { $0.isEmpty ? nil : $0 }
    }

    #if BETA
    func refreshFeedbackBadge() {
        webView?.evaluateJavaScript("typeof loadFeedback === 'function' && loadFeedback(false)")
    }
    #endif

    #if BETA
    func musicChanged() {
        webView?.evaluateJavaScript("window.PartyMusic && window.PartyMusic.check(); true")
    }
    #endif

    func writeLocal(_ key: String, _ value: String?) {
        let script = value.flatMap { Self.call("localStorage.setItem", key, $0) } ?? Self.call("localStorage.removeItem", key)
        guard let script else { return }
        webView?.evaluateJavaScript(script)
    }

    /// Appel JavaScript aux arguments encodés en JSON (aucune injection possible).
    private static func call(_ function: String, _ arguments: String...) -> String? {
        guard let data = try? JSONSerialization.data(withJSONObject: arguments),
              let list = String(data: data, encoding: .utf8) else { return nil }
        return "\(function)(...\(list))"
    }
}

/// Cookies de la vue web : la Musique native partage la session du site.
@MainActor
final class WebCookieJar: CookieJar {
    private let store: WKHTTPCookieStore

    init(_ store: WKHTTPCookieStore) {
        self.store = store
    }

    func allCookies() async -> [HTTPCookie] {
        await store.allCookies()
    }

    func keep(_ cookies: [HTTPCookie]) async {
        for cookie in cookies { await store.setCookie(cookie) }
    }
}

#if BETA
/// Prévient à chaque changement de cookie de la vue web (WKHTTPCookieStoreObserver), regroupé sur 0,5 s (session de
/// l'extension « Partager », BETA seulement).
@MainActor
final class CookieWatcher: NSObject, WKHTTPCookieStoreObserver {
    private let store: WKHTTPCookieStore
    private let changed: () -> Void
    private var pending: Task<Void, Never>?
    private static let settleDelay: Duration = .milliseconds(500)

    init(store: WKHTTPCookieStore, changed: @escaping () -> Void) {
        self.store = store
        self.changed = changed
        super.init()
        store.add(self)
    }

    nonisolated func cookiesDidChange(in cookieStore: WKHTTPCookieStore) {
        Task { @MainActor in self.schedule() }
    }

    private func schedule() {
        pending?.cancel()
        pending = Task { [weak self] in
            try? await Task.sleep(for: Self.settleDelay)
            guard !Task.isCancelled else { return }
            self?.changed()
        }
    }
}
#endif

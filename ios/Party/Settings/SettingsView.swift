import SwiftUI

/// Onglet Réglages natif, à la manière des Réglages de l'iPhone : le compte en tête, puis Notifications.
/// Tout est natif ; seuls les écrans d'un événement (voir, modifier) s'ouvrent dans le module Événements.
struct SettingsView: View {
    @ObservedObject var store: SettingsStore
    let topInset: CGFloat
    let isHost: Bool
    #if BETA
    var hostMusic: HostMusicStore?
    #endif
    #if BETA
    /// « Ton avis » / « Retours » (page, native-tabs.js) : libellé et pastille des avis à traiter ou des réponses. BETA
    /// seulement : « Ton avis » est sorti de l'app App Store le 16.12 (l'hôte gère les avis sur le site).
    var feedbackEntry: TabBarState.FeedbackEntry?
    /// Zicou présent sur ce site (la page a décrit sa bulle) : ligne « Bulle de Zicou » (BETA seulement).
    var zicouAvailable = false
    #endif
    let open: (WebModel.PagePlace) -> Void
    @State private var confirmSignOut = false
    #if BETA
    @AppStorage(ZicouBubblePrefs.shownKey) private var zicouBubbleShown = true
    #endif
    @State private var joinLink: JoinLink?
    @Environment(\.openGroupPage) private var openGroupPage

    /// Section « Administration » : sans BETA, ses lignes n'existent que pour admin et groupAdmin (l'hôte seul y aurait vu
    /// une section vide, contrôle de la 1.0, tour 2) ; la BETA locale garde les outils de la soirée de l'hôte.
    private var showsAdministration: Bool {
        #if BETA
        if isHost { return true }
        #endif
        return store.account?.admin == true || store.account?.groupAdmin == true
    }

    var body: some View {
        NavigationStack {
            List {
                accountSection
                if store.account != nil {
                    MoonBanner(store: store.pause)
                }
                Section {
                    NavigationLink {
                        NotificationSettingsView(store: store)
                    } label: {
                        SettingsRow(symbol: "bell.badge.fill", tint: .red, title: "Notifications",
                                    hint: Self.notificationsHint)
                    }
                    if store.account != nil {
                        if let openGroupPage {
                            // Nouvelle liste des groupes (17.11) : celle du module Événements, façon WhatsApp.
                            Button { openGroupPage.open(nil) } label: {
                                SettingsRow(symbol: "person.3.fill", tint: .blue, title: "Groupes",
                                            hint: "Les groupes dont tu fais partie ; crée les tiens")
                            }
                            .foregroundStyle(.primary)
                            .accessibilityIdentifier("settings-groups")
                        } else {
                            NavigationLink {
                                GroupsView(store: store.groups, privacy: store.privacy, moderation: store.moderation)
                            } label: {
                                SettingsRow(symbol: "person.3.fill", tint: .blue, title: "Groupes",
                                            hint: "Les groupes dont tu fais partie ; crée les tiens")
                            }
                        }
                        // « Mes amis dans Party » (contacts du téléphone) : BETA seulement, sorti de l'app le 16.12.
                        #if BETA
                        NavigationLink {
                            FriendsView(store: store.friends, privacy: store.privacy)
                        } label: {
                            SettingsRow(symbol: "person.2.circle.fill", tint: .pink, title: "Mes amis dans Party",
                                        hint: "Tes contacts inscrits sur Party ; invite les autres")
                        }
                        .accessibilityIdentifier("settings-friends")
                        #endif
                    }
                }
                if store.account != nil {
                    // « Autres apps » (17.11) : des apps à part entière dans Party (Agenda, Pot commun), pas des
                    // réglages ; plus tard peut-être un lanceur dans la barre d'onglets. Binaire de l'App Store : la
                    // seule ligne Pot commun, sans en-tête ni pied (contrôle de la 1.0, tour 2).
                    Section {
                        // Agenda (17.11) : la page /events/agenda dans l'onglet Événements ; pastille = demandes en attente.
                        // Agenda et Pronos : BETA seulement (absents du binaire de l'App Store, contrôle du 26.11).
                        #if BETA || E2E_HOOKS
                        if store.agendaOn { AgendaRow(agenda: store.agenda) { open(.agenda) } }
                        // Pronos (17.11) : pour l'honneur ; pastille = à jouer + résultats à donner.
                        if store.pronosOn {
                            NavigationLink {
                                PronosListView(store: store.pronos)
                            } label: {
                                PronosRow(pronos: store.pronos)
                            }
                            .accessibilityIdentifier("settings-pronos")
                        }
                        #endif
                        NavigationLink {
                            TricountListView(store: store.tricount, myName: store.account?.name ?? "")
                        } label: {
                            SettingsRow(symbol: "banknote.fill", tint: .green, title: "Pot commun",
                                        hint: "Dépenses partagées : qui a payé, qui doit quoi, remboursements")
                        }
                        .accessibilityIdentifier("settings-tricount")
                    } header: {
                        #if BETA || E2E_HOOKS
                        Text("Autres apps")
                        #endif
                    } footer: {
                        #if BETA || E2E_HOOKS
                        Text("Des apps à part entière dans Party, à côté des soirées.")
                        #endif
                    }
                    .accessibilityIdentifier("settings-other-apps")
                }
                #if BETA
                if zicouAvailable {
                    Section {
                        Toggle(isOn: $zicouBubbleShown) {
                            SettingsRow(symbol: "circle.circle.fill", tint: .purple, title: "Bulle de Zicou",
                                        hint: "Sa petite tête par-dessus l'app ; fais-la glisser pour la déplacer")
                        }
                        .tint(Palette.accent)
                        .accessibilityIdentifier("settings-zicou-bubble")
                    } footer: {
                        Text("Masquée, Zicou reste dans son onglet.")
                    }
                }
                #endif
                if showsAdministration {
                    Section("Administration") {
                        #if BETA
                        if isHost || store.account?.admin == true {
                            if let hostMusic {
                                NavigationLink { HostPeopleView(store: hostMusic) } label: {
                                    SettingsRow(symbol: "person.2.fill", tint: .blue, title: "Invités et messages",
                                                hint: "Messages des invités, invités, bannis, journal")
                                }
                                NavigationLink {
                                    PartyAdminView(store: hostMusic, openMusic: { open(.tab("music")) }, openWebAdmin: { open(.admin) })
                                } label: {
                                    SettingsRow(symbol: "slider.horizontal.3", tint: .gray, title: "Admin de la soirée",
                                                hint: "État, code et QR, jeux en cours, arrêt ; la musique dans Musique")
                                }
                            }
                        }
                        #endif
                        if store.account?.admin == true {
                            // Avis eb710b132330 : un message pour tout le monde (maintenance, information, annonce).
                            page(.tab("notice"), "megaphone.fill", .orange, "Annonce et maintenance",
                                 "Un message pour tout le monde, sur tous les onglets")
                                .accessibilityIdentifier("settings-notice")
                            NavigationLink { AIUsageView(store: store.tricount) } label: {
                                SettingsRow(symbol: "sparkles", tint: .purple, title: "Assistant IA",
                                            hint: "Qui l'utilise et ce que ça coûte ce mois-ci")
                            }
                        }
                        if store.account?.groupAdmin == true {
                            // Avis 0abef7ffe7ba (13.11) : les connexions récentes en un toucher (Root et Admin).
                            RecentSignInsRow(admin: store.groupAdmin)
                        }
                        if store.account?.groupAdmin == true {
                            NavigationLink {
                                GroupAdminView(store: store.groupAdmin, session: store.session, open: open)
                            } label: {
                                SettingsRow(symbol: "shield.lefthalf.filled", tint: .indigo, title: "Administration du groupe",
                                            hint: "Propositions, demandes, membres, rôles et droits, journal")
                            }
                        }
                    }
                }
                // « Mes stats de jeu » et « Ton avis » : BETA seulement (sortis de l'app le 16.12) ; sans eux, pas de section vide.
                #if BETA
                Section {
                    if store.account != nil {
                        NavigationLink {
                            GameStatsView(store: store.session) { open(.tab("games")) }
                        } label: {
                            SettingsRow(symbol: "trophy.fill", tint: .orange, title: "Mes stats de jeu",
                                        hint: Self.statsHint)
                        }
                    }
                    // « Ton avis » : l'hôte (« Retours »), et les comptes Guest+ et au-dessus (droit « Écrire un avis »).
                    // Sorti de la barre d'onglets le 4.11 (onglet Zicou) : sa pastille est reportée ici. BETA seulement
                    // depuis le 16.12 (ni ligne ni écran dans l'app App Store, l'hôte compris : les avis se gèrent sur le site).
                    if Self.showsFeedback(isHost: isHost, account: store.account?.feedback == true, entry: feedbackEntry) {
                        page(.tab("feedback"), "bubble.left.and.bubble.right.fill", .green, Self.feedbackTitle(isHost: isHost, entry: feedbackEntry),
                             isHost ? "Les idées et bugs des invités ; ton avis aussi" : "Une idée, un bug ? Écris à l'équipe de Party",
                             badge: feedbackEntry?.badge)
                        .accessibilityIdentifier("settings-feedback")
                    }
                }
                #endif
                Section {
                    NavigationLink { PrivacyView(moderation: store.account != nil ? store.moderation : nil,
                                             chatPrefs: store.account != nil ? store.chatPrefs : nil) } label: {
                        SettingsRow(symbol: "lock.fill", tint: .blue, title: "Confidentialité",
                                    hint: store.account != nil ? "Personnes bloquées, conditions d'utilisation, tes données" : "Tes données et tes choix")
                    }
                    if store.account != nil {
                        NavigationLink {
                            DeleteAccountView(store: store.session, isAdmin: store.account?.admin == true)
                        } label: {
                            SettingsRow(symbol: "gearshape.fill", tint: .gray, title: "Gérer mon compte", hint: "Suppression du compte")
                        }
                        Button { confirmSignOut = true } label: {
                            SettingsRow(symbol: "rectangle.portrait.and.arrow.right", tint: .red, title: "Se déconnecter",
                                        hint: Self.signOutHint)
                        }
                        .foregroundStyle(.primary)
                        .disabled(store.session.busy)
                    }
                }
                Section {
                } footer: {
                    Text("Party ! \(Self.version)").frame(maxWidth: .infinity)
                }
            }
            .listStyle(.insetGrouped)
            .scrollContentBackground(.hidden)
            // Connexion, déconnexion, droits relus : les sections apparaissent ou s'en vont en glissant,
            // au lieu de surgir d'un coup quand le compte arrive après l'affichage.
            .motion(Motion.smooth, value: store.account != nil)
            .motion(Motion.smooth, value: store.account?.admin)
            .motion(Motion.smooth, value: store.account?.groupAdmin)
            #if BETA
            .motion(Motion.smooth, value: store.account?.feedback)
            #endif
            .background(AppConfig.background)
            .navigationTitle("Réglages")
            // Lien d'invitation dans Party ouvert dans l'app (/events/join/<lien>) : « X t'invite sur Party ».
            // Gardé jusqu'à la connexion : la feuille revient alors et le lien est réclamé.
            .sheet(item: $joinLink) { link in
                JoinInviteSheet(store: store.friends, invite: link.id, signedIn: store.account != nil)
                    .presentationDetents([.medium])
            }
            .onReceive(store.friends.$pendingInvite.dropFirst()) { invite in
                if let invite { joinLink = JoinLink(id: invite) }
            }
            .onChange(of: store.account != nil) { signedIn in
                if signedIn, let invite = store.friends.pendingInvite { joinLink = JoinLink(id: invite) }
            }
            // Lune en haut à droite (avis de l'admin) : pause de tout, sauf les notifications admin.
            .toolbar {
                if store.account != nil {
                    ToolbarItem(placement: .navigationBarTrailing) { MoonMenu(store: store.pause) }
                }
            }
        }
        .tint(Palette.accent)
        .padding(.top, topInset)
        .background(AppConfig.background.ignoresSafeArea())
        .task {
            await store.refreshAccount()
            await store.loadFeatures()
            await store.pause.load()
        }
        // « Connexions récentes » (Root, Admin) : les droits d'administration sont lus ici, la ligne vide ne se montre pas.
        .task(id: store.account?.groupAdmin) {
            if store.account?.groupAdmin == true && store.groupAdmin.overview == nil { await store.groupAdmin.loadOverview() }
        }
        .confirmationDialog("Se déconnecter de ce compte ?", isPresented: $confirmSignOut, titleVisibility: .visible) {
            Button("Se déconnecter", role: .destructive) { Task { await store.session.signOut() } }
        } message: {
            Text("Tu pourras te reconnecter avec ton numéro. Les notifications des événements s'arrêtent sur cet iPhone.")
        }
        .overlay(alignment: .bottom) { SessionNotice(store: store.session) }
        // Lien d'un pot commun ouvert (lien universel) : « Rejoindre » s'affiche par-dessus les Réglages.
        .sheet(item: Binding(get: { store.tricount.pendingJoin.map(TricountLink.init) }, set: { store.tricount.pendingJoin = $0?.id })) { link in
            JoinTricountView(store: store.tricount, link: link.id, myName: store.account?.name ?? "") { _ in }
        }
    }

    @ViewBuilder
    private var accountSection: some View {
        Section {
            if let account = store.account {
                NavigationLink { ProfileView(store: store) } label: {
                    HStack(spacing: 14) {
                        Avatar(photo: account.photo, name: account.name)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(account.name.isEmpty ? "Profil à compléter" : account.name).font(.title3.weight(.semibold))
                            Text("Mon profil : surnom, photo, prénom et nom").font(.footnote).foregroundStyle(.secondary)
                        }
                    }
                    .padding(.vertical, 4)
                }
                .accessibilityLabel("Mon profil : \(account.name)")
            } else {
                NavigationLink { SignInView(store: store.session) } label: {
                    HStack(spacing: 14) {
                        Avatar(photo: nil, name: "")
                        VStack(alignment: .leading, spacing: 2) {
                            Text("Se connecter").font(.title3.weight(.semibold))
                            Text(Self.signInHint)
                                .font(.footnote).foregroundStyle(.secondary)
                        }
                    }
                    .padding(.vertical, 4)
                }
            }
        }
    }

    // Jeux et Musique : hors du binaire de l'App Store et de la BETA TestFlight (décision du 16.12, 2.5.19) ; ces lignes ne
    // les citent plus.
    #if BETA
    static let notificationsHint = AppConfig.isStoreApp ? "Jeux, avis et événements ; catégories et tags suivis" : "Musique, jeux, avis et événements ; catégories et tags suivis"
    static let signInHint = "Avec ton numéro : événements, jeux à compte et tes stats sur tous tes appareils"
    static let signOutHint = "Cet iPhone oublie ton compte ; tu restes invité de la soirée"
    #else
    static let notificationsHint = "Événements et discussions ; catégories et tags suivis"
    static let signInHint = "Avec ton numéro : tes événements et tes groupes sur tous tes appareils"
    static let signOutHint = "Cet iPhone oublie ton compte"
    #endif

    #if BETA
    /// « Mes stats de jeu » : le Purify Test n'est pas compilé dans le binaire de l'App Store (e2e du 27.11).
    static var statsHint: String {
        #if BETA || E2E_HOOKS
        AppConfig.isStoreApp ? "Méninges : scores, profil, records" : "Purify Test et Méninges : scores, profil, records"
        #else
        "Méninges : scores, profil, records"
        #endif
    }
    #endif

    #if BETA
    /// La page a décrit la bulle de Zicou : ligne « Bulle de Zicou » (BETA seulement, absente de l'App Store).
    func zicouBubbleSetting(_ available: Bool) -> SettingsView {
        var view = self
        view.zicouAvailable = available
        return view
    }
    #endif

    #if BETA
    static func showsFeedback(isHost: Bool, account: Bool, entry: TabBarState.FeedbackEntry?) -> Bool {
        isHost || account || entry?.allowed == true
    }

    static func feedbackTitle(isHost: Bool, entry: TabBarState.FeedbackEntry?) -> String {
        entry?.label ?? (isHost ? "Retours" : "Ton avis")
    }
    #endif

    private func page(_ place: WebModel.PagePlace, _ symbol: String, _ tint: Color, _ title: String, _ hint: String,
                      badge: String? = nil) -> some View {
        Button { open(place) } label: {
            HStack {
                SettingsRow(symbol: symbol, tint: tint, title: title, hint: hint)
                Spacer(minLength: 0)
                if let badge {
                    Text(badge)
                        .font(.footnote.weight(.semibold)).foregroundStyle(.white)
                        .padding(.horizontal, 7).frame(minWidth: 22, minHeight: 22)
                        .background(Color.red, in: Capsule())
                        .accessibilityLabel("\(badge) à voir")
                }
                Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(.tertiary)
            }
        }
        .foregroundStyle(.primary)
    }

    private static var version: String {
        let info = Bundle.main.infoDictionary
        return "\(info?["CFBundleShortVersionString"] as? String ?? "") (\(info?["CFBundleVersion"] as? String ?? ""))"
    }
}

/// Ligne des Réglages : pastille colorée avec symbole, titre et explication courte.
struct SettingsRow: View {
    let symbol: String
    let tint: Color
    let title: String
    var hint: String?

    var body: some View {
        HStack(spacing: 12) {
            Image(systemName: symbol)
                .font(.system(size: 15, weight: .semibold))
                .foregroundStyle(.white)
                .frame(width: 29, height: 29)
                .background(tint, in: RoundedRectangle(cornerRadius: 7, style: .continuous))
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 2) {
                Text(title)
                if let hint { Text(hint).font(.footnote).foregroundStyle(.secondary) }
            }
        }
        .accessibilityElement(children: .combine)
    }
}

private struct Avatar: View {
    let photo: String?
    let name: String

    var body: some View {
        // Photo du compte téléchargée : fondu depuis l'initiale.
        AsyncImage(url: photo.flatMap(URL.init(string:)), transaction: Transaction(animation: Motion.pick(Motion.fade))) { phase in
            if let image = phase.image {
                image.resizable().scaledToFill().transition(.opacity)
            } else {
                Text(name.first.map(String.init) ?? "")
                    .font(.title2.weight(.bold))
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .overlay { if name.isEmpty { Image(systemName: "person.fill").font(.title2) } }
            }
        }

        .frame(width: 58, height: 58)
        .background(Palette.accent.opacity(0.35))
        .clipShape(Circle())
        .accessibilityHidden(true)
    }
}

/// Bandeau « Tu es déconnecté »… (le compte est suivi par son propre store).
private struct SessionNotice: View {
    @ObservedObject var store: AccountStore

    var body: some View { AdminNotice(notice: $store.notice) }
}

#if BETA || E2E_HOOKS
/// Réglages › Autres apps › « Pronos » : pastille rouge = pronos à jouer + résultats à donner (relue à l'affichage).
struct PronosRow: View {
    @ObservedObject var pronos: PronosStore

    var body: some View {
        HStack {
            SettingsRow(symbol: "sparkles", tint: Color(hex: 0x7B6CF6), title: "Pronos", hint: "Devine, joue pour l'honneur, grimpe au classement")
            Spacer(minLength: 0)
            if let badge = AgendaRow.badge(pronos.badge) {
                Text(badge)
                    .font(.footnote.weight(.semibold)).foregroundStyle(.white)
                    .padding(.horizontal, 7).frame(minWidth: 22, minHeight: 22)
                    .background(Color.red, in: Capsule())
                    .accessibilityLabel("\(pronos.badge) à jouer ou à dévoiler")
                    .transition(.scale.combined(with: .opacity))
            }
        }
        .motion(Motion.snappy, value: pronos.badge)
        .task { await pronos.refreshBadge() }
    }
}

/// Réglages › Autres apps › « Agenda » : ouvre /events/agenda ; pastille rouge = demandes de rendez-vous en attente,
/// relue à l'affichage, au signal temps réel user:<id> et au retour au premier plan (AgendaStore).
struct AgendaRow: View {
    @ObservedObject var agenda: AgendaStore
    let open: () -> Void

    var body: some View {
        Button(action: open) {
            HStack {
                SettingsRow(symbol: "calendar.badge.clock", tint: .indigo, title: "Agenda", hint: "Ta semaine et qui est libre")
                Spacer(minLength: 0)
                if let badge = Self.badge(agenda.pending) {
                    Text(badge)
                        .font(.footnote.weight(.semibold)).foregroundStyle(.white)
                        .padding(.horizontal, 7).frame(minWidth: 22, minHeight: 22)
                        .background(Color.red, in: Capsule())
                        .accessibilityLabel(agenda.pending == 1 ? "1 demande de rendez-vous" : "\(agenda.pending) demandes de rendez-vous")
                        .accessibilityIdentifier("settings-agenda-badge")
                        .transition(.scale.combined(with: .opacity))
                }
                Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(.tertiary)
            }
            .motion(Motion.snappy, value: agenda.pending)
        }
        .foregroundStyle(.primary)
        .accessibilityIdentifier("settings-agenda")
        .task { await agenda.startLive() }
        .onDisappear { agenda.stopLive() }
    }

    /// « 1 », « 2 »… ; « 99+ » au-delà ; rien à 0.
    static func badge(_ pending: Int) -> String? {
        pending <= 0 ? nil : pending > 99 ? "99+" : String(pending)
    }
}
#endif

private struct TricountLink: Identifiable { let id: String }
private struct JoinLink: Identifiable { let id: String }

/// Réglages › « Connexions récentes » (avis 0abef7ffe7ba) : seulement pour qui voit la liste complète des inscrits
/// (Root, Admin : access.full, comme « Utilisateurs » dans Administration du groupe).
private struct RecentSignInsRow: View {
    @ObservedObject var admin: GroupAdminStore

    var body: some View {
        Group {
            if admin.overview?.access.full == true {
                NavigationLink { GroupUsersView(store: admin) } label: {
                    SettingsRow(symbol: "clock.fill", tint: .teal, title: "Connexions récentes",
                                hint: "Qui s'est connecté aujourd'hui, hier, cette semaine")
                }
                .accessibilityIdentifier("settings-recent-sign-ins")
            }
        }
    }
}

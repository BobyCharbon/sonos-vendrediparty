import SwiftUI

enum AppConfig {
    /// Site chargé : https://partytest… en Debug, https://party… en Release (PARTY_BASE_URL dans project.yml).
    static let baseURL: URL = {
        let raw = Bundle.main.object(forInfoDictionaryKey: "PartyBaseURL") as? String ?? ""
        return URL(string: raw) ?? URL(string: "https://party.bobycharbon.ch")!
    }()

    /// Domaines ouverts DANS l'app : le site, et les connexions qui doivent revenir avec les cookies du site.
    /// Tout le reste (open.spotify.com, Google Agenda, Maps…) part dans Safari ou l'app concernée.
    /// Le site de test (partytest…) ne s'ouvre DANS l'app que dans la BETA, jamais dans l'app de l'App Store
    /// (contrôle du 26.11 : Zicou et fonctions en essai y sont allumés).
    static var internalHosts: [String] {
        #if BETA
        return !isBetaBundle ? ["party.bobycharbon.ch", "accounts.spotify.com"]
                   : ["party.bobycharbon.ch", "partytest.bobycharbon.ch", "accounts.spotify.com"]
        #else
        // Connexion Spotify de l'hôte (Musique) : BETA seulement (décision du 16.12) ; ici Spotify part dans Safari.
        return !isBetaBundle ? ["party.bobycharbon.ch"] : ["party.bobycharbon.ch", "partytest.bobycharbon.ch"]
        #endif
    }
    /// Base Supabase EXACTE (jamais n'importe quel `*.supabase.co`) : celle de la prod ; la BETA y ajoute la base de TEST.
    static var supabaseHosts: [String] {
        !isBetaBundle ? ["gsuetixzobooggeaubvb.supabase.co"]
                   : ["gsuetixzobooggeaubvb.supabase.co", "ewromqfsmcqsthftyhzm.supabase.co"]
    }

    /// Ajouté à l'User-Agent : le site peut reconnaître l'app (`PartyApp-iOS/`). L'app de l'App Store ajoute
    /// « PartyStore » : le site y masque Casino et Blackjack (jeux d'argent simulés, refusés par Apple pour un
    /// compte développeur individuel ; STORE_APP_MARK dans app/main.py). La BETA (TestFlight) les garde.
    static let userAgentSuffix: String = {
        let version = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "1"
        return "PartyApp-iOS/\(version)" + (isStoreApp ? " PartyStore" : "")
    }()

    /// Party BETA (….beta, TestFlight) : branchée sur le site et la base de TEST. Ne change QUE les adresses.
    static var isBetaBundle: Bool { (Bundle.main.bundleIdentifier ?? "").hasSuffix(".beta") }
    /// Comportement de l'app App Store (« PartyStore », jeux et fonctions coupés) : VendrediParty ET Party BETA.
    /// Décision de l'admin du 27.11 : « il faut que la bêta soit une version 100 % correcte pour Apple » — la BETA
    /// est la copie exacte de l'app envoyée à Apple, seuls son nom, son icône et le site de test diffèrent.
    static var isStoreApp: Bool { true }

    /// Fonctions en essai (bar, Agenda, Pronos, Souvenirs, cartes secrètes de la Pyramide) coupées quoi que dise le
    /// serveur (refus 1.4.3, 2.5.19). Les recettes Release (E2E_HOOKS, jamais dans le build de l'App Store) les gardent.
    /// Binaire de l'App Store : ni Zicou (`#if BETA`), ni cartes secrètes, Pronos, Agenda, Souvenirs (`#if BETA || E2E_HOOKS`).
    static var storeLocked: Bool {
        #if E2E_HOOKS
        return false
        #else
        return isStoreApp
        #endif
    }

    /// Fond de la page (#0e0b16, background_color du manifeste) : pas de flash blanc au lancement.
    static let background = Color(red: 14 / 255, green: 11 / 255, blue: 22 / 255)
    static let uiBackground = UIColor(red: 14 / 255, green: 11 / 255, blue: 22 / 255, alpha: 1)
    /// Rose de la webapp (--accent) : onglet actif de la barre native.
    static let uiAccent = UIColor(red: 1, green: 79 / 255, blue: 154 / 255, alpha: 1)

    /// Pages qui reçoivent le pont natif (`PartyNative` et ses gestionnaires) : le site de l'app seulement (et le site
    /// de TEST dans la BETA), jamais accounts.spotify.com ni la base Supabase, pourtant ouverts DANS l'app (contrôle
    /// Apple du 26.11).
    static var bridgeHosts: [String] {
        let base = baseURL.host?.lowercased() ?? ""
        return !isBetaBundle ? [base] : Array(Set([base, "partytest.bobycharbon.ch"])).sorted()
    }

    static func mayUseBridge(_ url: URL) -> Bool {
        guard let host = url.host?.lowercased() else { return false }
        return bridgeHosts.contains(host)
    }

    static func isInternal(_ url: URL) -> Bool {
        guard let host = url.host?.lowercased() else { return false }
        // Le site chargé par l'app (PARTY_BASE_URL) l'est toujours : serveur local des essais sur simulateur compris.
        return host == baseURL.host?.lowercased() || internalHosts.contains(host) || supabaseHosts.contains(host)
    }
}

extension Notification.Name {
    /// Adresse à ouvrir dans la vue web (toucher d'une notification).
    static let partyOpenURL = Notification.Name("partyOpenURL")
    /// Jeton APNs reçu ou erreur d'enregistrement.
    static let partyPushToken = Notification.Name("partyPushToken")
}

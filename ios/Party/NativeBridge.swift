import UIKit
import WebKit

/// Ce que la page voit en plus dans l'app :
/// - `navigator.standalone === true` : la page se comporte comme l'app installée (pas d'invitation « Ajouter à
///   l'écran d'accueil », ios-app.js actif — voir CLAUDE.md, barre d'onglets iOS) ;
/// - `navigator.vibrate()` : rendu en retour haptique (Safari iOS l'ignore, l'app le rend enfin réel) ;
/// - `window.PartyNative.push.register()` : jeton APNs, puisque Web Push n'existe pas dans un WKWebView.
enum NativeBridge {
    static let hapticHandler = "partyHaptic"
    static let pushHandler = "partyPush"
    static let tabsHandler = "partyTabs"
    static let aiHandler = "partyAI"
    static let scanHandler = "partyScan"
    static let chatHandler = "partyChat"
    #if BETA || E2E_HOOKS
    static let pronosHandler = "partyPronos"  // Pronos : BETA et recettes seulement
    #endif

    /// `PartyNative.zicou` : présent seulement dans la BETA (Zicou compilé) ; ailleurs absent, la page garde sa pastille.
    #if BETA
    private static let zicouScript =
        "{ update: function (state) { try { window.webkit.messageHandlers.\(ZicouBubbleHandler.handler).postMessage(state); } catch (e) {} } }"
    #endif

    /// App App Store : ni Pronos, ni Agenda (EventKit), ni cartes secrètes de la Pyramide (contrôle du 26.11, 2.5.19).
    #if BETA || E2E_HOOKS
    private static let pronosScript = AppConfig.storeLocked ? "null" : """
        {
          open: function (id) { try { window.webkit.messageHandlers.\(pronosHandler).postMessage("open:" + id); } catch (e) {} },
          list: function (group) { try { window.webkit.messageHandlers.\(pronosHandler).postMessage(group ? "list:" + group : "list"); } catch (e) {} },
          create: function (ctx) {
            var c = ctx || {};
            try { window.webkit.messageHandlers.\(pronosHandler).postMessage(c.group ? "create:group:" + c.group : c.event ? "create:event:" + c.event : "create"); } catch (e) {}
          }
        }
        """
    private static let agendaScript = AppConfig.storeLocked ? "null" : AgendaBridge.script
    #endif
    /// Noms des contacts (avis f780431defe7) : promesse de { user_id: "Nom du contact" } pour « Nom · pseudo » dans le
    /// module Événements ; noms lus sur cet iPhone, donnés seulement aux pages de Party. « Mes amis dans Party » et les
    /// contacts sont sortis de l'app App Store et de la BETA TestFlight (16.12) : ni clé ni gestionnaire.
    #if BETA
    private static let contactsScript = """
        {
          names: function () { return window.webkit.messageHandlers.\(ContactNamesBridge.handler).postMessage("names"); },
          // « Ajouter aux contacts » (fiche d'un membre) : fiche Contacts d'Apple préremplie ; promesse à sa fermeture.
          add: function (person) {
            return window.webkit.messageHandlers.\(ContactNamesBridge.handler).postMessage(Object.assign({ action: "add" }, person || {}));
          }
        }
        """
    #endif
    /// Souvenirs : aucun écran natif dans l'app App Store (contrôle Apple du 26.11) : ni clé ni gestionnaire.
    #if BETA || E2E_HOOKS
    private static let souvenirsScript = AppConfig.storeLocked ? "null" : SouvenirsBridge.script
    #endif
    /// Cartes secrètes de la Pyramide (jeu absent de l'app App Store) : BETA et recettes seulement.
    #if BETA || E2E_HOOKS
    private static let secretScript = AppConfig.storeLocked ? "null" : """
        {
          update: function (state) {
            try { window.webkit.messageHandlers.\(SecretCardsHandler.handler).postMessage(state || null); } catch (e) {}
          }
        }
        """
    #endif

    // Script injecté : aucun commentaire JavaScript n'y nomme une fonction absente de l'app App Store (contrôle Apple,
    // tour 3). `secret` = cartes à mémoriser de la Pyramide (panneau qu'une capture rend noir) ; `pronos` = écrans natifs
    // des Pronos ; `souvenirs` = appareil photo, story protégée, « Mes souvenirs » dans Photos (window.PartySouvenirs.changed
    // à la fermeture) ; `agenda` = calendriers de l'iPhone (EventKit, plages « pris » arrondies seulement) ; `zicou` =
    // bulle native de la BETA (pet/zicou-home.js) ; `ai.editEvent` = « Modifier avec l'IA ». Le binaire de l'App Store
    // et de la BETA TestFlight n'a pas même leurs clés (2.5.19) : la page lit une clé absente comme null (`?.`, `&&`).
    #if BETA || E2E_HOOKS
    private static let trialKeys = """
        secret: \(secretScript),
        pronos: \(pronosScript),
        souvenirs: \(souvenirsScript),
        agenda: \(agendaScript),
        """
    #else
    private static let trialKeys = ""
    #endif
    #if BETA
    private static let betaKeys = """
        contacts: \(contactsScript),
        zicou: \(zicouScript),
        """
    private static let aiEditKey = """
        ,
          editEvent: function (id) {
            try { window.webkit.messageHandlers.\(aiHandler).postMessage("edit:" + id); } catch (e) {}
          }
        """
    #else
    private static let betaKeys = ""
    private static let aiEditKey = ""
    #endif

    /// Hôtes du pont, en tableau JavaScript : le script est injecté dans toutes les frames, mais ne pose rien ailleurs.
    static let bridgeHostsJS = "[" + AppConfig.bridgeHosts.map { "\"\($0)\"" }.joined(separator: ",") + "]"

    private static let script = """
    (function () {
      if (\(bridgeHostsJS).indexOf(String(location.hostname).toLowerCase()) < 0) return;
      try { Object.defineProperty(navigator, "standalone", { get: function () { return true; }, configurable: true }); } catch (e) {}
      navigator.vibrate = function (pattern) {
        try { window.webkit.messageHandlers.\(hapticHandler).postMessage([].concat(pattern || 0)); } catch (e) {}
        return true;
      };
      window.PartyNative = {
        platform: "ios",
        version: "\(AppConfig.userAgentSuffix)",
        push: {
          // Promesse : { token, environment, bundleId } ; rejetée si l'utilisateur refuse les notifications.
          register: function () { return window.webkit.messageHandlers.\(pushHandler).postMessage({ action: "register" }); },
          status: function () { return window.webkit.messageHandlers.\(pushHandler).postMessage({ action: "status" }); },
          // Bandeau d'un événement : demande d'iOS + abonnement de cet iPhone ; refusées : ouvre les Réglages d'iOS.
          enable: function () { return window.webkit.messageHandlers.\(pushHandler).postMessage({ action: "enable" }); }
        },
        // Message pour tout le monde (notice.js) : maintenance, information, annonce ; l'app le dessine sur tous
        // ses écrans. null : plus rien à montrer.
        notice: {
          update: function (state) {
            try { window.webkit.messageHandlers.\(PartyNoticeHandler.handler).postMessage(state || null); } catch (e) {}
          }
        },
        \(trialKeys)
        \(betaKeys)
        // Barre d'onglets native : la page la décrit (app/static/native-tabs.js), l'app la dessine.
        tabs: {
          update: function (state) {
            try { window.webkit.messageHandlers.\(tabsHandler).postMessage(state); } catch (e) {}
          }
        },
        // Assistant IA : « ✨ Avec l'IA » (Événements) ouvre l'écran natif où l'on décrit l'événement à voix haute.
        ai: {
          createEvent: function () {
            try { window.webkit.messageHandlers.\(aiHandler).postMessage("event"); } catch (e) {}
          }\(aiEditKey)
        },
        // Discussion d'un événement : écran natif façon WhatsApp, poussé par-dessus la fiche (16.11). version 2 (17.11) :
        // l'écran de la discussion DANS l'événement (en-tête, cloche des notifications), et ses réglages ouverts d'emblée.
        chat: {
          version: 2,
          openEvent: function (id) {
            try { window.webkit.messageHandlers.\(chatHandler).postMessage("event:" + id); } catch (e) {}
          },
          // Page d'un groupe › « Discussion » (17.11) : la discussion du groupe dans l'onglet Discussions natif.
          openGroup: function (id) {
            try { window.webkit.messageHandlers.\(chatHandler).postMessage("group:" + id); } catch (e) {}
          },
          // Discussions v2 (18.11) : la conversation NATIVE avec une personne (fiche, « Écrire »), créée au besoin
          // (conversation ou demande de message, la base décide) ; refusée : son mini-profil natif avec la raison.
          openDirect: function (userId) {
            try { window.webkit.messageHandlers.\(chatHandler).postMessage("direct:" + userId); } catch (e) {}
          },
          // « Nouveau message » natif ; { event_id } (« Envoyer à un ami » d'une soirée) joint la carte de la soirée.
          newMessage: function (opts) {
            var o = opts || {}, e = o.event_id || o.event;
            try { window.webkit.messageHandlers.\(chatHandler).postMessage(e ? "new:" + e : "new"); } catch (e2) {}
          },
          // Fiche › Discussion › réglages (17.11) : la discussion de l'événement, ses infos et réglages ouverts d'emblée.
          openEventSettings: function (id) {
            try { window.webkit.messageHandlers.\(chatHandler).postMessage("settings:" + id); } catch (e) {}
          }
        },
        // « Scanner les billets » (Événements) : lecteur QR d'Apple ; promesse du texte lu, ou null si l'on ferme.
        scan: {
          qr: function () { return window.webkit.messageHandlers.\(scanHandler).postMessage("qr"); }
        },
        // Sondage de dates (avis 9ddbdea7fe8f) : toutes les dates dans le calendrier de l'iPhone, puis, la date fixée,
        // la bonne reste et les autres partent. Promesses : add → { added, total } ou { denied } ; status → { added } ;
        // settle → { changed } ; pending → [identifiants d'événements].
        calendar: {
          add: function (req) { return window.webkit.messageHandlers.\(NativeCalendarBridge.handler).postMessage(Object.assign({ action: "add" }, req || {})); },
          status: function (id) { return window.webkit.messageHandlers.\(NativeCalendarBridge.handler).postMessage({ action: "status", eventId: String(id) }); },
          settle: function (req) { return window.webkit.messageHandlers.\(NativeCalendarBridge.handler).postMessage(Object.assign({ action: "settle" }, req || {})); },
          pending: function () { return window.webkit.messageHandlers.\(NativeCalendarBridge.handler).postMessage({ action: "pending" }); }
        },
        // « Ajouter à l'app Cartes Apple » (billet) : feuille d'ajout PassKit ; promesse résolue à sa fermeture.
        wallet: {
          available: \(NativeWallet.available ? "true" : "false"),
          add: function (url) { return window.webkit.messageHandlers.\(NativeWallet.handler).postMessage(String(url)); }
        }
      };
    })();
    """

    @MainActor
    static func install(in controller: WKUserContentController, model: WebModel) {
        // Toutes les frames : le module Événements tourne dans une iframe de la page Party.
        controller.addUserScript(WKUserScript(source: script, injectionTime: .atDocumentStart, forMainFrameOnly: false))
        #if DEBUG || E2E_HOOKS
        // Captures d'écran sur simulateur : SIMCTL_CHILD_PARTY_DEBUG_JS="localStorage.setItem('vp_tab','games')".
        if let debugJS = ProcessInfo.processInfo.environment["PARTY_DEBUG_JS"] {
            controller.addUserScript(WKUserScript(source: debugJS, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        }
        #endif
        controller.add(HapticHandler(), name: hapticHandler)
        controller.addScriptMessageHandler(PushHandler(model: model), contentWorld: .page, name: pushHandler)
        controller.add(TabsHandler(model: model), name: tabsHandler)
        controller.add(PartyNoticeHandler(model: model), name: PartyNoticeHandler.handler)
        #if BETA || E2E_HOOKS
        if !AppConfig.storeLocked { controller.add(SecretCardsHandler(model: model), name: SecretCardsHandler.handler) }
        #endif
        controller.add(AIHandler(model: model), name: aiHandler)
        controller.add(ChatHandler(model: model), name: chatHandler)
        #if BETA || E2E_HOOKS
        if !AppConfig.storeLocked { controller.add(PronosHandler(model: model), name: pronosHandler) }
        #endif
        controller.addScriptMessageHandler(ScanHandler(model: model), contentWorld: .page, name: scanHandler)
        controller.addScriptMessageHandler(WalletHandler(), contentWorld: .page, name: NativeWallet.handler)
        #if BETA
        controller.addScriptMessageHandler(ContactNamesBridge(), contentWorld: .page, name: ContactNamesBridge.handler)
        #endif
        controller.addScriptMessageHandler(NativeCalendarBridge(), contentWorld: .page, name: NativeCalendarBridge.handler)
        #if BETA || E2E_HOOKS
        if !AppConfig.storeLocked {
            controller.addScriptMessageHandler(AgendaBridge(model: model), contentWorld: .page, name: AgendaBridge.handler)
        }
        #endif
        #if BETA || E2E_HOOKS
        if !AppConfig.storeLocked {
            controller.addScriptMessageHandler(SouvenirsBridge(model: model), contentWorld: .page, name: SouvenirsBridge.handler)
        }
        #endif
        // Zicou → widgets et Live Activity de l'éclosion (lecture des réponses /api/pet/* de la page). BETA seulement.
        #if BETA
        PetWidgetBridge.install(in: controller)
        controller.add(ZicouBubbleHandler(model: model), name: ZicouBubbleHandler.handler)
        #endif
    }
}

/// Onglets décrits par la page principale → barre d'onglets native (les iframes ne comptent pas).
private final class TabsHandler: NSObject, WKScriptMessageHandler {
    private weak var model: WebModel?

    init(model: WebModel) {
        self.model = model
    }

    @MainActor
    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame, AppConfig.mayUseBridge(message.frameInfo.securityOrigin.url),
              let state = TabBarState(message: message.body) else { return }
        model?.showTabs(state)
    }
}

/// « ✨ Avec l'IA » dans Événements (cadre du module compris) → écran natif de création d'événement.
private final class AIHandler: NSObject, WKScriptMessageHandler {
    private weak var model: WebModel?

    init(model: WebModel) {
        self.model = model
    }

    @MainActor
    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard AppConfig.mayUseBridge(message.frameInfo.securityOrigin.url), let body = message.body as? String else { return }
        #if BETA
        if body == "event" {
            model?.aiEditEventId = nil
        } else if body.hasPrefix("edit:"), !AppConfig.storeLocked, let id = UUID(uuidString: String(body.dropFirst(5))) {
            // « Modifier avec l'IA » : BETA locale seulement, et jamais quand elle se comporte en app App Store (contrôle
            // Apple du 15.12, 2.5.19) ; le serveur vérifie que la personne peut modifier l'événement.
            model?.aiEditEventId = id.uuidString.lowercased()
        } else {
            return
        }
        #else
        guard body == "event" else { return }  // binaire distribué : créer seulement (« Modifier avec l'IA » absent)
        #endif
        model?.aiEventOpen = true
    }
}

/// « Discussion » d'un événement (module Événements, cadre compris) → écran natif de la discussion.
private final class ChatHandler: NSObject, WKScriptMessageHandler {
    private weak var model: WebModel?

    init(model: WebModel) {
        self.model = model
    }

    @MainActor
    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard AppConfig.mayUseBridge(message.frameInfo.securityOrigin.url), let body = message.body as? String else { return }
        if let people = PeopleRoute.bridge(body) {
            if let user = people.direct { model?.openDirectFromPage(user) }
            if case .newMessage(let event) = people.newMessage { model?.openNewMessage(event: event) }
            return
        }
        if body.hasPrefix("group:"), let id = UUID(uuidString: String(body.dropFirst(6))) {
            model?.openGroupChat(id.uuidString)  // la base vérifie que la personne fait partie du groupe
            return
        }
        guard let request = Self.parse(body) else { return }
        model?.openEventChat(request.id, info: request.settings)  // la base vérifie que la personne peut lire cette discussion
    }

    /// « event:<id> » : la discussion ; « settings:<id> » : la discussion, ses infos et réglages ouverts.
    nonisolated static func parse(_ body: String) -> (id: String, settings: Bool)? {
        for (prefix, settings) in [("event:", false), ("settings:", true)] where body.hasPrefix(prefix) {
            guard let id = UUID(uuidString: String(body.dropFirst(prefix.count))) else { return nil }
            return (id.uuidString.lowercased(), settings)
        }
        return nil
    }
}

#if BETA || E2E_HOOKS
/// Pronos (module Événements, cadre compris) → écrans natifs ; seuls « open:<uuid> », « list[:<uuid>] » et
/// « create[:group|event:<uuid>] » sont acceptés (PronoRoute.parse).
private final class PronosHandler: NSObject, WKScriptMessageHandler {
    private weak var model: WebModel?

    init(model: WebModel) {
        self.model = model
    }

    @MainActor
    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard AppConfig.mayUseBridge(message.frameInfo.securityOrigin.url), let body = message.body as? String,
              let route = PronoRoute.parse(body) else { return }
        model?.openPronos(route)
    }
}
#endif

/// « Scanner les billets » dans Événements (cadre du module compris) → lecteur QR natif ; le texte lu revient à la page.
private final class ScanHandler: NSObject, WKScriptMessageHandlerWithReply {
    private weak var model: WebModel?

    init(model: WebModel) {
        self.model = model
    }

    @MainActor
    func userContentController(_ controller: WKUserContentController,
                               didReceive message: WKScriptMessage) async -> (Any?, String?) {
        guard AppConfig.mayUseBridge(message.frameInfo.securityOrigin.url) else { return (nil, "Origine refusée") }
        guard message.body as? String == "qr", let model else { return (nil, "Action inconnue") }
        return (await model.scanTicket() as Any?, nil)
    }
}

/// `navigator.vibrate([durée, pause, durée…])` → un choc haptique par vibration, au même rythme.
private final class HapticHandler: NSObject, WKScriptMessageHandler {
    private static let lightMaxMs = 20
    private static let mediumMaxMs = 60

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let pattern = message.body as? [NSNumber], AppConfig.mayUseBridge(message.frameInfo.securityOrigin.url) else { return }
        var delayMs = 0
        for (index, value) in pattern.map(\.intValue).enumerated() where value > 0 {
            if index % 2 == 0 {
                let style = Self.style(forDurationMs: value)
                DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(delayMs)) {
                    UIImpactFeedbackGenerator(style: style).impactOccurred()
                }
            }
            delayMs += value
        }
    }

    private static func style(forDurationMs ms: Int) -> UIImpactFeedbackGenerator.FeedbackStyle {
        if ms <= lightMaxMs { return .light }
        return ms <= mediumMaxMs ? .medium : .heavy
    }
}

/// Inscription aux notifications natives, appelée par la page (bouton « Activer les notifications »).
private final class PushHandler: NSObject, WKScriptMessageHandlerWithReply {
    private weak var model: WebModel?

    init(model: WebModel) {
        self.model = model
    }

    @MainActor
    func userContentController(_ controller: WKUserContentController,
                               didReceive message: WKScriptMessage) async -> (Any?, String?) {
        guard AppConfig.mayUseBridge(message.frameInfo.securityOrigin.url) else { return (nil, "Origine refusée") }
        let action = (message.body as? [String: Any])?["action"] as? String
        do {
            switch action {
            case "register":
                let token = try await PushRegistrar.shared.register()
                return (["token": token, "environment": PushRegistrar.environment, "bundleId": Bundle.main.bundleIdentifier ?? ""], nil)
            case "status":
                return (["status": await PushRegistrar.shared.status()], nil)
            case "enable":
                guard let settings = model?.settings else { return (nil, "Réglages pas encore prêts") }
                return (["status": await settings.enableFromPage()], nil)
            default:
                return (nil, "Action inconnue")
            }
        } catch {
            return (nil, error.localizedDescription)
        }
    }
}

#if BETA
/// `PartyNative.contacts.names()` → { identifiant de compte : nom du contact } (vide sans accès aux contacts).
final class ContactNamesBridge: NSObject, WKScriptMessageHandlerWithReply {
    static let handler = "partyContacts"

    @MainActor
    func userContentController(_ controller: WKUserContentController,
                               didReceive message: WKScriptMessage) async -> (Any?, String?) {
        guard AppConfig.mayUseBridge(message.frameInfo.securityOrigin.url) else { return (nil, "Origine refusée") }
        if message.body as? String == "names" { return (ContactNames.shared.names, nil) }
        guard let body = message.body as? [String: Any], body["action"] as? String == "add",
              let phone = body["phone"] as? String, PhoneNumbers.e164(phone) != nil else { return (nil, "Action inconnue") }
        let contact = ContactCardSheet.newContact(phone: phone, firstName: body["firstName"] as? String,
                                                  lastName: body["lastName"] as? String, pseudo: body["nickname"] as? String ?? "")
        await ContactCardSheet.present(.new(contact))
        return (true, nil)
    }
}
#endif

extension WKSecurityOrigin {
    var url: URL {
        URL(string: "\(`protocol`)://\(host)") ?? URL(string: "about:blank")!
    }
}

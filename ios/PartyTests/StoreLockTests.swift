import Foundation
import Testing
@testable import Party

/// Double verrou du 16.12 : Jeux, Musique et Zicou n'ont ni onglet ni écran dans l'app App Store et la BETA TestFlight,
/// même si la page les décrit, et tout lien ou notification vers eux ouvre Événements (WebModel.cutTabs / storeTarget,
/// TabBarState.removing / shows).
struct StoreLockTests {
    private let cut: Set<String> = ["music", "games", "pet", "feedback"]

    private func tab(_ id: String, _ active: Bool) -> [String: Any] {
        ["id": id, "label": id, "active": active, "soon": false]
    }

    @Test("Un lien vers un jeu, la soirée Musique ou Zicou ouvre Événements", arguments: [
        "https://party.bobycharbon.ch/?tab=games", "https://party.bobycharbon.ch/?game=1234",
        "https://party.bobycharbon.ch/?pin=123456", "https://party.bobycharbon.ch/?tab=music",
        "https://party.bobycharbon.ch/?tab=pet", "https://party.bobycharbon.ch/?tab=games&pet=1",
        "https://party.bobycharbon.ch/?pet=1#chest",
        // « Ton avis » (notification « Réponse à ton avis », ancien lien) : sorti de l'app le 16.12.
        "https://party.bobycharbon.ch/?tab=feedback",
    ])
    func cutLinksOpenEvents(_ link: String) throws {
        let url = try #require(URL(string: link))
        #expect(WebModel.storeTarget(url, cut: cut).absoluteString == "https://party.bobycharbon.ch/?tab=events")
    }

    @Test("Les liens des Événements, des Discussions et du compte ne changent pas ; sans coupure, rien ne change")
    func otherLinksStay() throws {
        for link in ["https://party.bobycharbon.ch/?tab=events&event=0b9f1c2e-1d6a-4a8e-9f3e-2a6b7c8d9e0f&chat=1",
                     "https://party.bobycharbon.ch/events/join/0b9f1c2e-1d6a-4a8e-9f3e-2a6b7c8d9e0f",
                     "https://party.bobycharbon.ch/?tab=chats&chat=0b9f1c2e-1d6a-4a8e-9f3e-2a6b7c8d9e0f",
                     "https://party.bobycharbon.ch/?tab=account", "https://party.bobycharbon.ch/"] {
            let url = try #require(URL(string: link))
            #expect(WebModel.storeTarget(url, cut: cut) == url, "\(link)")
        }
        let games = try #require(URL(string: "https://party.bobycharbon.ch/?tab=games"))
        #expect(WebModel.storeTarget(games, cut: []) == games)
    }

    @Test("App App Store : une adresse d'Événements vers une fonction absente (rendez-vous, prono, souvenirs) ouvre Événements")
    func eventsLinksKeepOnlyTheParamsOfTheApp() throws {
        let id = "0b9f1c2e-1d6a-4a8e-9f3e-2a6b7c8d9e0f"
        let base = "https://party.bobycharbon.ch/?tab=events"
        for (link, expected) in [(base + "&booking=\(id)", base), (base + "&prono=\(id)", base),
                                 (base + "&event=\(id)&souvenirs=1", base + "&event=\(id)")] {
            let url = try #require(URL(string: link))
            #expect(WebModel.storeTarget(url, cut: cut, locked: true).absoluteString == expected, "\(link)")
            #expect(WebModel.storeTarget(url, cut: cut, locked: false) == url, "\(link)")  // recettes : la route native
        }
        // Fiche, billet scanné, discussion, Activité, page du module : gardés tels quels.
        for link in [base + "&event=\(id)&ticket=" + String(repeating: "a", count: 64), base + "&event=\(id)&chat=1",
                     base + "&activity=1", base + "&path=%2Fevent%2F\(id)%2Finvite"] {
            let url = try #require(URL(string: link))
            #expect(WebModel.storeTarget(url, cut: cut, locked: true) == url, "\(link)")
        }
    }

    @Test("La barre ne garde ni Jeux, ni Musique, ni Zicou ; une page restée sur l'un d'eux est repérée")
    func tabsWithoutCutOnes() throws {
        let body: [String: Any] = ["hidden": false, "native": ["music", "account"], "host": false, "screen": "games",
                                   "tabs": [tab("events", false), tab("games", true), tab("music", false), tab("account", false)]]
        let state = try #require(TabBarState(message: body))
        let shown = state.removing(cut)
        #expect(shown.tabs.map(\.id) == ["events", "account"] && shown.native == ["account"] && shown.screen == nil)
        #expect(shown.activeIndex == nil && shown.nativeScreen == nil)
        #expect(state.shows(cut) && !shown.shows(cut))
        #expect(state.removing([]) == state)
        let events = try #require(TabBarState(message: ["hidden": false, "tabs": [tab("events", true), tab("games", false)]]))
        #expect(!events.shows(cut))
    }

    @Test("Hors BETA, Zicou est toujours coupé ; Jeux et Musique le sont dès que l'app se comporte en App Store")
    func cutTabsByBuild() {
        // « Ton avis » (feedback) aussi depuis le 16.12 : jamais compilé sans BETA, coupé par le verrou en BETA.
        #if BETA
        #expect(WebModel.cutTabs(locked: true) == ["music", "games", "feedback"] && WebModel.cutTabs(locked: false).isEmpty)
        #else
        #expect(WebModel.cutTabs(locked: true) == ["music", "games", "pet", "feedback"]
                && WebModel.cutTabs(locked: false) == ["pet", "feedback"])
        #endif
    }
}

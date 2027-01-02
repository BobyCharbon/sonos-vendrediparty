import Foundation
import Testing
import UIKit
@testable import Party

/// Réglages › Notifications : réponses du serveur et règles appliquées avant chaque enregistrement.
struct SettingsTests {
    private func decode<T: Decodable>(_ json: String) throws -> T {
        try JSONDecoder().decode(T.self, from: Data(json.utf8))
    }

    @Test("Invité et hôte : un oui/non par type (GET /api/notify, /api/admin/notify)")
    func decodesPartyPrefs() throws {
        let guest: GuestNotifyState = try decode(#"{"prefs": {"track": true, "feedback": false}, "subscribed": true}"#)
        #expect(guest.prefs == ["track": true, "feedback": false] && guest.subscribed)
        #if BETA  // hôte de la soirée : BETA seulement (décision du 16.12)
        let host: AdminNotifyState = try decode(#"{"admin_notify": {"messages": true, "games": false, "feedback": true}}"#)
        #expect(host.prefs["feedback"] == true && host.prefs["games"] == false)
        #endif
    }

    @Test("Événements : la ligne notification_prefs de Supabase, heures de silence en heure Postgres")
    func decodesEventPrefs() throws {
        let state: EventNotifyState = try decode("""
        {"approver": true, "prefs": {"user_id": "u1", "push_enabled": true, "quiet_start": "23:00:00", "quiet_end": "08:00:00",
         "new_event": "subscribed", "event_changed": true, "poll_new": false, "date_fixed": true, "poll_nudge": true,
         "waitlist": false, "reminders": ["1d", "2h"], "chat": "mentions", "rsvp_mine": true, "proposals": false}}
        """)
        #expect(state.approver && state.prefs.hasQuietHours && state.prefs.newEvent == "subscribed")
        #expect(state.prefs.reminders == ["1d", "2h"] && !state.prefs.pollNew && state.prefs.chat == "mentions")
        #expect(QuietTime.text(QuietTime.date(state.prefs.quietStart)) == "23:00")
    }

    @Test("Rappels : cochés dans l'ordre du temps, jamais en double")
    func remindersStayOrdered() {
        #expect(EventChoices.reminders(["0h", "1d"], toggling: "7d", on: true) == ["7d", "1d", "0h"])
        #expect(EventChoices.reminders(["7d", "1d"], toggling: "1d", on: true) == ["7d", "1d"])
        #expect(EventChoices.reminders(["7d", "1d"], toggling: "7d", on: false) == ["1d"])
    }

    @Test("Heures de silence : début et fin identiques refusés, secondes Postgres ignorées")
    func quietHoursMustDiffer() {
        #expect(QuietTime.same("23:00", "23:00:00"))
        #expect(!QuietTime.same("23:00", "08:00"))
        #expect(!QuietTime.same(nil, "08:00"))
    }

    @Test("Un choix change le seul champ visé, avec le bon type")
    @MainActor
    func applyingChangesOneField() throws {
        let state: EventNotifyState = try decode("""
        {"approver": false, "prefs": {"push_enabled": true, "quiet_start": null, "quiet_end": null, "new_event": "all",
         "event_changed": true, "poll_new": true, "date_fixed": true, "poll_nudge": true, "waitlist": true,
         "reminders": [], "chat": "all", "rsvp_mine": true, "proposals": false}}
        """)
        let changed = SettingsStore.applying("chat", "none", to: state.prefs)
        #expect(changed.chat == "none" && changed.newEvent == "all")
        #expect(SettingsStore.applying("waitlist", false, to: state.prefs).waitlist == false)
        // Type inattendu : rien ne change.
        #expect(SettingsStore.applying("waitlist", "non", to: state.prefs) == state.prefs)
    }

    @Test("Compte relié : lu dans vp_account, absent si déconnecté")
    func parsesAccount() {
        #expect(AccountSummary.parse(#"{"name": "Boby", "photo": null, "beta": true, "admin": true}"#)
                == AccountSummary(name: "Boby", photo: nil, admin: true, groupAdmin: true, feedback: true))
        #expect(AccountSummary.parse(nil) == nil)
        #expect(AccountSummary.parse("") == nil)
        #expect(AccountSummary.parse("null") == nil)
    }

    @Test("Onglet Réglages déclaré natif par la page : affiché en natif")
    func accountTabIsNative() throws {
        let state = try #require(TabBarState(message: [
            "hidden": false, "native": ["music", "feedback", "account"], "host": false,
            "tabs": [["id": "music", "label": "Musique", "active": false, "badge": NSNull(), "soon": false],
                     ["id": "account", "label": "Réglages", "active": true, "badge": NSNull(), "soon": false]],
        ] as [String: Any]))
        #expect(state.nativeScreen == "account")
    }

    @Test("Mon profil : décodé, statut lisible, téléphone facultatif")
    func decodesProfile() throws {
        let p: MemberProfile = try decode(#"{"id": "u1", "display_name": "Boby", "first_name": null, "last_name": "T", "phone": null, "avatar_url": null, "role": "member", "status": "active", "photo": null}"#)
        #expect(p.firstName == "" && p.roleLabel == "Membre VIP" && p.phone == nil)
        let membre: MemberProfile = try decode(#"{"id": "u3", "role": "basic", "status": "active"}"#)
        #expect(membre.roleLabel == "Membre")
        let banned: MemberProfile = try decode(#"{"id": "u2", "role": "admin", "status": "banned"}"#)
        #expect(banned.roleLabel == "Accès retiré")
    }

    @Test("Mon profil : tout obligatoire, surnom 12 caractères au plus (un ancien plus long reste), espaces nettoyés")
    func profileRules() {
        #expect(ProfileRules.isComplete(first: "Ludo", last: "T", nickname: "Boby"))   // photo facultative
        #expect(!ProfileRules.isComplete(first: "  ", last: "T", nickname: "Boby"))
        #expect(!ProfileRules.isComplete(first: "Ludo", last: "", nickname: "Boby"))
        #expect(ProfileRules.isComplete(first: "Ludo", last: "T", nickname: String(repeating: "x", count: 12)))
        #expect(!ProfileRules.isComplete(first: "Ludo", last: "T", nickname: String(repeating: "x", count: 13)))
        // Surnom de 16 caractères d'avant la règle : on peut encore changer sa photo ou son nom sans y toucher.
        #expect(ProfileRules.isComplete(first: "Ludo", last: "T", nickname: "Nina la recette!", saved: "Nina la recette!"))
        #expect(!ProfileRules.isComplete(first: "Ludo", last: "T", nickname: "Nina la recette?", saved: "Nina la recette!"))
        #expect(ProfileRules.clean("  Jean   Paul ") == "Jean Paul")
        // « Enregistrer » grisé : ce qui manque, comme le web (IdentityForm missingText).
        #expect(ProfileRules.missingText(first: "Ludo", last: "T", nickname: "Boby") == nil)
        #expect(ProfileRules.missingText(first: " ", last: "T", nickname: "Boby") == "Écris ton prénom pour continuer.")
        #expect(ProfileRules.missingText(first: "", last: "", nickname: "") == "Écris ton prénom, ton nom et ton surnom pour continuer.")
        #expect(ProfileRules.missingText(first: "Ludo", last: "", nickname: "") == "Écris ton nom et ton surnom pour continuer.")
    }

    @Test("Photo : carré centré, 1024 px au plus, JPEG")
    func photoIsASquareJPEG() throws {
        #expect(ProfilePhoto.square(of: CGSize(width: 3000, height: 2000)) == CGRect(x: 500, y: 0, width: 2000, height: 2000))
        #expect(ProfilePhoto.square(of: CGSize(width: 1000, height: 2000), offset: CGPoint(x: 0, y: -1)).minY == 0)
        let image = UIGraphicsImageRenderer(size: CGSize(width: 1600, height: 1200)).image { ctx in
            UIColor.systemPink.setFill(); ctx.fill(CGRect(x: 0, y: 0, width: 1600, height: 1200))
        }
        let data = try #require(ProfilePhoto.jpeg(from: image))
        #expect(data.starts(with: [0xFF, 0xD8, 0xFF]))
        let out = try #require(UIImage(data: data))
        #expect(out.size.width == out.size.height && out.size.width <= ProfilePhoto.side)
    }

    @Test("Abonnements : décodés, choix appliqué sans toucher à l'autre liste")
    func subscriptionsToggle() throws {
        let subs: Subscriptions = try decode(##"{"categories": [{"id": "c1", "name": "Soirée", "color": "#ff0000", "icon": "🎉"}], "tags": [{"id": "t1", "name": "techno", "color": null}], "category_ids": ["c1"], "tag_ids": []}"##)
        #expect(subs.follows("category", "c1") && !subs.follows("tag", "t1") && subs.count == 1)
        let next = subs.setting("tag", "t1", true).setting("category", "c1", false)
        #expect(next.tagIDs == ["t1"] && next.categoryIDs.isEmpty && subs.categoryIDs == ["c1"])
    }

    #if BETA  // Activité en direct de la Musique : BETA seulement (décision du 16.12)
    @Test("Live Activity poussée par le serveur : content-state et attributs décodés comme ActivityKit")
    func decodesServerLiveActivityPayload() throws {
        // Produits par app/live_activity.py (dates en secondes depuis 2001, comme une Date Swift).
        let state: TrackActivityAttributes.ContentState = try decode(#"{"arrival": 821693100.0, "playing": false, "paused": true, "remaining": 120.5, "ahead": 2}"#)
        #expect(state.arrival == Date(timeIntervalSince1970: 1_800_000_300))
        #expect(state.paused && !state.playing && state.remaining == 120.5 && state.ahead == 2)
        let attributes: TrackActivityAttributes = try decode(#"{"requestID": "rq", "addedAt": 821692800.0, "trackID": "t", "title": "T", "artist": "A"}"#)
        #expect(attributes.requestID == "rq" && attributes.addedAt == Date(timeIntervalSince1970: 1_800_000_000))
    }
    #endif

    @Test("Groupes : décodés, les miens se composent, Vendredi Party est un groupe du système")
    func decodesGroups() throws {
        let list: GroupList = try decode(#"{"groups": [{"id": "g1", "name": "Les footeux", "system": false, "mine": true, "members": [{"id": "u2", "name": "Léa"}]}, {"id": "g2", "name": "Vendredi Party", "system": true, "mine": false, "members": []}], "people": [{"id": "u2", "name": "Léa"}]}"#)
        #expect(list.groups.map(\.name) == ["Les footeux", "Vendredi Party"])
        #expect(list.groups[0].mine && !list.groups[0].system && list.groups[1].system && !list.groups[1].mine)
        #expect(list.people.first?.name == "Léa")
        #expect(list.others == nil && list.group("g2")?.name == "Vendredi Party")
    }

    @Test("Groupes : les groupes des autres (Admins du site seulement) se décodent à part et s'ouvrent comme les miens")
    func decodesOtherGroupsForSiteAdmins() throws {
        let list: GroupList = try decode(#"{"groups": [{"id": "g1", "name": "Les footeux", "system": false, "mine": true, "inside": true, "members": []}], "others": [{"id": "g3", "name": "DreamTeam", "system": false, "mine": true, "inside": false, "members": [{"id": "u4", "name": "Lidia"}]}], "people": []}"#)
        #expect(list.groups.map(\.name) == ["Les footeux"])
        #expect(list.others?.map(\.name) == ["DreamTeam"])
        #expect(list.group("g3")?.mine == true && list.group("g3")?.inside == false)
    }
}

// « Ton avis » : compilé dans la BETA seulement (PARTY_SWIFT_CONDITIONS=BETA) ; absent du binaire de l'App Store et de la
// BETA TestFlight (décision de l'admin du 16.12, 2.5.19 : « Ton avis » sorti de l'app, le site le garde).
#if BETA

import Foundation

/// Un retour envoyé par cet invité (GET /api/feedback, app/feedback.py `mine`).
struct FeedbackItem: Decodable, Equatable, Identifiable {
    let id: String
    /// Secondes depuis 1970 (time.time() côté serveur).
    let at: Double
    let kind: String
    let text: String
    /// new · progress · done · declined : le serveur ne montre jamais les statuts internes de l'hôte
    /// (à mûrir, questions, prêt, plus tard → « new » ; bloqué, chez Claude, à vérifier → « progress »).
    let status: String
    /// Mot de l'hôte, une fois le retour terminé ou refusé.
    let reply: String
    /// Terminé depuis la dernière visite de l'onglet : mis en avant, puis marqué « vu ».
    let unseen: Bool
    /// Titre de la version reformulée par l'IA (absent pour un avis écrit sans elle).
    var title: String?
    /// Dernière modification du texte par son auteur (0 : jamais), retour de l'admin du 08.11.
    var edited_at: Double?

    var date: Date { Date(timeIntervalSince1970: at) }
    var editedDate: Date? { (edited_at ?? 0) > 0 ? Date(timeIntervalSince1970: edited_at!) : nil }
    /// Terminé ou pas retenu : le texte ne change plus.
    var editable: Bool { status != "done" && status != "declined" }
}

struct FeedbackList: Decodable {
    let mine: [FeedbackItem]
}

/// Types et états, avec les mêmes mots que la page web (index.html, FB_STATUS).
enum FeedbackKind: String, CaseIterable, Identifiable {
    case idea, bug, other

    var id: String { rawValue }

    var label: String {
        switch self {
        case .idea: return "💡 Idée"
        case .bug: return "🐞 Bug"
        case .other: return "💬 Autre"
        }
    }

    var placeholder: String {
        switch self {
        case .idea:
            #if BETA
            return "Ex. : un mode d'équipe au Quiz, plus de cartes au Divan…"
            #else
            return "Ex. : un rappel de plus avant un événement, un tri des invités…"
            #endif
        case .bug: return "Ce qui s'est passé, et sur quel écran"
        case .other: return "Ton message pour l'organisateur"
        }
    }

    static func label(for raw: String) -> String {
        FeedbackKind(rawValue: raw)?.label ?? ""
    }
}

enum FeedbackStatus {
    static func label(for status: String) -> String {
        switch status {
        case "new": return "Envoyé"
        case "progress": return "🔧 En cours de correction"
        case "done": return "✅ Terminé"
        case "declined": return "🚫 Pas retenu"
        default: return ""
        }
    }
}

/// Règles du serveur (app/main.py, send_feedback) rappelées avant l'envoi.
enum FeedbackRules {
    static let minimumLength = 30
    /// L'hôte note pour lui-même (FEEDBACK_ADMIN_MIN_LENGTH) : un titre court suffit.
    static let adminMinimumLength = 5
    static let maximumLength = 1000

    /// « 12 / 1000 · encore 18 caractères minimum », puis « 42 / 1000 ».
    static func counter(_ count: Int, minimum: Int = minimumLength) -> String {
        let missing = minimum - count
        guard missing > 0 else { return "\(count) / \(maximumLength)" }
        return "\(count) / \(maximumLength) · encore \(missing) caractère\(missing > 1 ? "s" : "") minimum"
    }
}

#endif

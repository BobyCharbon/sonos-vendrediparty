import SwiftUI

/// Accord « IA de Party » montré par l'app (Apple 5.1.2(i)), version 5 (CONSENT_VERSION de app/ai_feedback.py).
/// App App Store et BETA TestFlight (décision du 16.12) : le texte ne dit que ce que CETTE app envoie, « Créer avec l'IA »
/// et les tickets du Pot commun (ni « Ton avis », ni GitHub, ni « Modifier avec l'IA », sortis de l'app). Le serveur garde
/// cet accord avec la portée « app » : il ne vaut pas pour ce que seul le texte du site décrit (le site redemande).
/// BETA locale : le texte du site (index.html #fbAiConsent, web/events/src/lib/aiConsent.ts), qui garde « Ton avis ».
enum AIConsent {
    static let version = 5
    static let title = "✨ Utiliser l'IA de Party ?"
    #if BETA
    static let text = "Quand tu utilises l'IA, Party envoie ce que tu lui confies à Anthropic (Claude) : le texte de ton avis (et la transcription de ta voix) ; avec l'assistant des événements, ta description, tes captures d'écran, tes photos et les liens que tu donnes, ainsi que ton surnom, les noms de tes groupes, les catégories et étiquettes des événements et les personnes déjà choisies, sous un alias (P1, P2…), jamais leur nom ; pour modifier un événement avec l'IA, aussi son contenu actuel (titre, description, date, lieu, sondages, qui amène quoi, prix et infos de paiement) ; pour un ticket du pot commun, sa photo. Pour corriger l'app, ton avis peut aussi être publié sur GitHub, où tout le monde peut le lire, puis lu par Claude, sans ton prénom ni ton numéro."
    static let footnote = "Jamais ton numéro. Un seul accord pour toute l'IA de Party, que tu peux retirer à tout moment dans Réglages › Confidentialité. Sans accord, tout marche sans l'IA."
    static let scope = "Un seul accord pour toute l'IA de Party (Ton avis, assistant des événements, tickets). Sans accord, tout marche sans l'IA."
    #else
    static let text = "Quand tu utilises l'IA, Party envoie ce que tu lui confies à Anthropic (Claude) : avec « Créer avec l'IA », ta description (écrite ou dictée), tes captures d'écran, tes photos et les liens que tu donnes, ainsi que ton surnom, les noms de tes groupes, les catégories et étiquettes des événements et les personnes déjà choisies, sous un alias (P1, P2…), jamais leur nom ; pour un ticket du Pot commun, sa photo."
    static let footnote = "Jamais ton numéro. Un seul accord pour l'IA de cette app, que tu peux retirer à tout moment dans Réglages › Confidentialité. Sans accord, tout marche sans l'IA."
    static let scope = "Un seul accord pour l'IA de cette app (assistant des événements, tickets du Pot commun). Sans accord, tout marche sans l'IA."
    #endif
}

/// Feuille d'accord avant d'envoyer quoi que ce soit à l'IA (Apple 5.1.2(i)) : assistant des événements, tickets du Pot
/// commun (et « Ton avis » dans la BETA locale). « J'accepte » est enregistré par le serveur, par compte
/// (POST /api/account/ai/consent) ; fermer la feuille d'un geste ne vaut pas accord.
struct AIConsentSheet: View {
    struct Copy: Equatable {
        let title: String
        let text: String
        let footnote: String
        let decline: String
        let acceptID: String
    }

    let copy: Copy
    let answer: (Bool) -> Void

    var body: some View {
        // Tout le texte de l'accord se lit (recette du 27.11 : coupé en .medium) : défilement + feuille agrandissable.
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                Text(copy.title).font(.title2.weight(.bold))
                Text(copy.text).fixedSize(horizontal: false, vertical: true)
                Text(copy.footnote).font(.subheadline).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                Button { answer(true) } label: {
                    Text("J'accepte").bold().frame(maxWidth: .infinity, minHeight: 44)
                }
                .buttonStyle(.borderedProminent).tint(Palette.accent).accessibilityIdentifier(copy.acceptID)
                Button { answer(false) } label: {
                    Text(copy.decline).frame(maxWidth: .infinity, minHeight: 44)
                }
                .buttonStyle(.bordered)
            }
            .padding(24)
        }
        .presentationDetents([.medium, .large])
        .presentationDragIndicator(.visible)
    }
}

/// Même feuille partout (texte de l'accord AIConsent) ; seuls le bouton de refus et l'identifiant d'accessibilité changent
/// selon l'endroit.
extension AIConsentSheet.Copy {
    static func shared(decline: String, acceptID: String) -> AIConsentSheet.Copy {
        AIConsentSheet.Copy(title: AIConsent.title, text: AIConsent.text, footnote: AIConsent.footnote, decline: decline,
                            acceptID: acceptID)
    }

    #if BETA
    /// « Ton avis » (BETA locale seulement : sorti de l'app App Store le 16.12).
    static let feedback = shared(decline: "Écrire sans l'IA", acceptID: "feedback-ai-accept")
    #endif
    /// Assistant des événements.
    static let event = shared(decline: "Pas maintenant", acceptID: "event-ai-accept")
    /// Pot commun › Scanner un ticket.
    static let receipt = shared(decline: "Saisir à la main", acceptID: "receipt-ai-accept")
}

/// Accord IA d'un compte, gardé par le serveur (même accord pour les événements et les tickets) : POST
/// /api/account/ai/status et /consent (AIConsentSettings.swift), plus jamais /api/feedback/ai/* (fermé à l'app, 16.12).
extension PartyAPI {
    func aiConsentAccepted(token: String) async -> Bool {
        (try? await accountAIConsent(token: token))?.accepted == true
    }

    func acceptAIConsent(token: String) async throws -> Bool {
        try await setAccountAIConsent(token: token, accept: true).accepted
    }
}

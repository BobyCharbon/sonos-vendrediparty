// Extension « Partager › Party » : compilé dans la BETA seulement (PARTY_SWIFT_CONDITIONS=BETA) ; absent du binaire de
// l'App Store et de la BETA TestFlight, qui n'embarquent plus l'extension (décision de l'admin du 16.12, 2.5.19).
#if BETA

import Foundation

/// Ce que l'extension « Partager » recherche : le premier lien du texte partagé (Spotify envoie
/// « Écoute … https://open.spotify.com/track/… »), sinon le texte lui-même (recherche Spotify).
enum SharedLink {
    static func query(from shared: String) -> String {
        let text = shared.trimmingCharacters(in: .whitespacesAndNewlines)
        let detector = try? NSDataDetector(types: NSTextCheckingResult.CheckingType.link.rawValue)
        let range = NSRange(text.startIndex..., in: text)
        if let link = detector?.firstMatch(in: text, range: range)?.url, link.scheme?.hasPrefix("http") == true {
            return link.absoluteString
        }
        return text
    }
}

#endif

import SwiftUI

/// « Nom du contact · pseudo » : le nom du répertoire en principal, le pseudo Party en plus petit.
/// Sans BETA (app App Store, BETA TestFlight) : jamais de nom de contact, le pseudo seul.
struct PersonLabel: Equatable {
    let primary: String
    /// Pseudo Party, quand un nom de contact le remplace (et qu'il est différent).
    let secondary: String?

    init(contact: String?, pseudo: String) {
        let name = contact?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        let nick = pseudo.trimmingCharacters(in: .whitespacesAndNewlines)
        if name.isEmpty {
            primary = nick
            secondary = nil
        } else {
            primary = name
            secondary = nick.isEmpty || nick.compare(name, options: [.caseInsensitive, .diacriticInsensitive]) == .orderedSame ? nil : nick
        }
    }

    /// Texte sur une ligne (« Marie Dupont · Mimi »), pour la voix et les textes simples.
    var text: String { secondary.map { "\(primary) · \($0)" } ?? primary }
}

/// « Nom du contact · pseudo » : le nom du répertoire (police de l'appelant), le pseudo Party en plus petit et gris.
/// Sans contact : le pseudo seul, comme avant.
struct PersonName: View {
    let id: String?
    let pseudo: String
    var pseudoFont: Font = .footnote
    @ObservedObject private var contacts = ContactNames.shared

    init(id: String?, pseudo: String, pseudoFont: Font = .footnote) {
        self.id = id
        self.pseudo = pseudo
        self.pseudoFont = pseudoFont
    }

    var body: some View {
        let label = contacts.label(for: id, pseudo: pseudo)
        HStack(alignment: .firstTextBaseline, spacing: 4) {
            Text(label.primary).lineLimit(1)
            if let nick = label.secondary {
                Text("· \(nick)").font(pseudoFont).foregroundStyle(.secondary).lineLimit(1).layoutPriority(-1)
            }
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(label.text)
    }
}

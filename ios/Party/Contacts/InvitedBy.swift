import SwiftUI

// Invitation reçue par un lien personnel (/events/join/<lien> ouvert dans l'app : « X t'invite sur Party ») et
// « Invité par » de la fiche d'un membre (admins). Aucun accès au répertoire : gardé dans l'app App Store (16.12).

extension PartyAPI {
    private struct PreviewReply: Decodable { let invite: AppInvitePreview? }

    func appInvitePreview(_ invite: String) async throws -> AppInvitePreview? {
        let reply: PreviewReply = try await postDecoding("/api/account/invite/preview", body: ["invite": invite])
        return reply.invite
    }

    func claimAppInvite(token: String, invite: String) async throws -> AppInviteClaim {
        try await postDecoding("/api/account/invite/claim", body: ["token": token, "invite": invite])
    }

    private struct InvitedByReply: Decodable { let invitedBy: [InvitedBy]?; enum CodingKeys: String, CodingKey { case invitedBy = "invited_by" } }

    /// nil : pas le droit « Voir qui a invité qui ».
    func invitedBy(token: String, id: String) async throws -> [InvitedBy]? {
        let reply: InvitedByReply = try await postDecoding("/api/account/card/invited-by", body: ["token": token, "id": id])
        return reply.invitedBy
    }
}

struct AppInvitePreview: Decodable, Equatable, Sendable { let inviter: String }

/// Le nom de l'inviteur n'est jamais renvoyé à l'invité : « qui a invité qui » est réservé aux admins.
struct AppInviteClaim: Decodable, Equatable, Sendable { let new: Bool }

/// Une arrivée par lien, pour la fiche d'un membre (admins) : qui, par quel lien, quand.
struct InvitedBy: Decodable, Equatable, Identifiable, Sendable {
    let inviter: String
    let via: String
    let targetName: String?
    let at: Date?

    var id: String { "\(via)-\(at?.timeIntervalSince1970 ?? 0)-\(targetName ?? "")" }

    enum CodingKeys: String, CodingKey { case inviter, via, at, targetName = "target_name" }

    init(inviter: String, via: String, targetName: String?, at: Date?) {
        self.inviter = inviter
        self.via = via
        self.targetName = targetName
        self.at = at
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        inviter = try c.decodeIfPresent(String.self, forKey: .inviter) ?? ""
        via = try c.decode(String.self, forKey: .via)
        targetName = try c.decodeIfPresent(String.self, forKey: .targetName)
        at = (try c.decodeIfPresent(String.self, forKey: .at)).flatMap(PartyDates.parse)
    }

    /// « via le groupe Les amis », « via l'événement Halloween », « avec son lien Party ».
    var how: String {
        switch via {
        case "group": return "via le groupe \(targetName ?? "(supprimé)")"
        case "event": return "via l'événement \(targetName ?? "(supprimé)")"
        default: return "avec son lien Party"
        }
    }
}

/// Dates de Postgres (« 2026-11-03T10:00:00.518591+00:00 », avec ou sans fractions).
enum PartyDates {
    static func parse(_ text: String) -> Date? {
        let fractional = ISO8601DateFormatter()
        fractional.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let date = fractional.date(from: text) { return date }
        return ISO8601DateFormatter().date(from: text)
    }
}

/// Fiche d'un membre › « Invité par » : admins seulement (droit « Voir qui a invité qui », vérifié par la base).
struct InvitedBySection: View {
    let rows: [InvitedBy]

    var body: some View {
        Section {
            ForEach(rows) { row in
                VStack(alignment: .leading, spacing: 2) {
                    Text(row.inviter.isEmpty ? "Compte supprimé" : row.inviter).font(.body.weight(.medium))
                    Text(row.how + (row.at.map { " · " + $0.formatted(Date.FormatStyle(date: .abbreviated, time: .omitted, locale: .party)) } ?? ""))
                        .font(.footnote).foregroundStyle(.secondary)
                }
                .accessibilityElement(children: .combine)
            }
        } header: {
            Text("Invité par")
        } footer: {
            Text("Visible seulement des admins (droit « Voir qui a invité qui »).")
        }
    }
}

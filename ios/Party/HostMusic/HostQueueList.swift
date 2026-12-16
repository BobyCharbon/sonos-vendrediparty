// Musique (soirée de l'hôte) : compilée dans la BETA seulement ; absente du binaire de l'App Store et de la BETA TestFlight (décision du 16.12, 2.5.19).
#if BETA

import SwiftUI
import UIKit

/// File d'attente de l'hôte : chaque titre a sa poignée « réorganiser » (≡) à droite. Appui long sur la poignée,
/// puis glisser vers le haut ou le bas : le titre suit le doigt, les autres s'écartent, et au lâcher il prend
/// cette place (un seul déplacement côté Sonos). Ailleurs sur la ligne, appui long ou « … » : les autres actions.
struct HostQueueList: View {
    let tracks: [AdminState.QueueTrack]
    let editable: Bool
    let receivedAt: Date
    let busy: Set<String>
    /// Glissement en cours : la page arrête de défiler pendant ce temps.
    @Binding var dragging: Bool
    let action: (AdminState.QueueTrack, String) -> Void
    let move: (AdminState.QueueTrack, Int) -> Void
    let artwork: (String) async -> UIImage?

    static let rowHeight: CGFloat = 68
    /// Règle de l'admin : tout retrait demande une confirmation.
    @State private var removing: AdminState.QueueTrack?
    /// Titre reposé : il glisse jusqu'à sa case (ressort de la poignée, un peu plus vif que Motion.snappy).
    private static let settle = Animation.spring(response: 0.3, dampingFraction: 0.85)

    /// Ordre gardé à l'écran entre le lâcher et la réponse du serveur : le titre reste là où on l'a posé.
    private static let confirmTimeout: Duration = .seconds(4)
    @State private var lifted: Int?
    @State private var offset: CGFloat = 0
    @State private var target: Int?
    @State private var localOrder: [AdminState.QueueTrack]?
    /// Titre tout juste posé : il glisse les derniers points jusqu'à sa case (le doigt n'est jamais pile dessus).
    @State private var settling: (id: String, offset: CGFloat)?

    /// Ce qui est affiché : l'ordre posé à la main tant que le serveur ne l'a pas confirmé.
    private var shown: [AdminState.QueueTrack] { localOrder ?? tracks }

    var body: some View {
        let list = shown
        let ids = QueueOrder.stableIDs(list)
        VStack(spacing: 0) {
            // Identité stable (clé du titre) : après un déplacement, chaque ligne garde sa vue et sa pochette.
            ForEach(Array(zip(list.indices, ids)), id: \.1) { index, id in
                row(list[index], index: index)
                    .frame(height: Self.rowHeight)
                    .offset(y: shift(for: index, id: id))
                    .zIndex(lifted == index || settling?.id == id ? 1 : 0)
                    .animation(lifted == index ? nil : .spring(response: 0.28, dampingFraction: 0.85), value: target)
            }
        }
        // Titre ajouté par un invité, retiré, passé : les lignes s'écartent ou se resserrent au lieu de sauter.
        // (Un déplacement confirmé par le serveur ne change rien à l'écran : l'ordre posé était déjà affiché.)
        .motion(Motion.snappy, value: tracks.map(\.id))
        // Nouvel état du serveur (déplacement confirmé, ou file changée ailleurs) : c'est lui qui fait foi.
        .onChange(of: tracks.map(\.id)) { _ in localOrder = nil }
        .confirmationDialog(removing.map { "Retirer « \($0.title) » de la file ?" } ?? "",
                            isPresented: Binding(get: { removing != nil }, set: { if !$0 { removing = nil } }),
                            titleVisibility: .visible, presenting: removing) { x in
            Button("Retirer", role: .destructive) { action(x, "remove") }
            Button("Annuler", role: .cancel) {}
        }
    }

    /// Décalage d'une ligne pendant le glissement : la ligne prise suit le doigt, celles qu'elle survole s'écartent.
    private func shift(for index: Int, id: String) -> CGFloat {
        if let settling, settling.id == id { return settling.offset }
        guard let lifted, let target else { return 0 }
        if index == lifted { return offset }
        if lifted < target, index > lifted, index <= target { return -Self.rowHeight }
        if lifted > target, index >= target, index < lifted { return Self.rowHeight }
        return 0
    }

    private func row(_ track: AdminState.QueueTrack, index: Int) -> some View {
        let isLifted = lifted == index
        return HStack(spacing: 10) {
            // Appui long sur le titre (pas sur la poignée) : les actions. La poignée, elle, sert à glisser.
            HStack(spacing: 10) {
                HostArtwork(path: track.art, load: artwork)
                VStack(alignment: .leading, spacing: 2) {
                    Text(track.title).font(.subheadline.weight(.semibold)).lineLimit(1)
                    Text(track.artist).font(.caption).foregroundStyle(.secondary).lineLimit(1)
                    HStack(spacing: 6) {
                        if let by = track.by { Text("ajouté par \(by)").font(.caption2.weight(.semibold)).foregroundStyle(Palette.accent) }
                        let eta = PassageTime.text(eta: track.eta, receivedAt: receivedAt)
                        if !eta.isEmpty { Text(eta).font(.caption2).foregroundStyle(.secondary) }
                        if let service = track.service { Text(service).font(.caption2).foregroundStyle(.secondary) }
                    }
                    .lineLimit(1)
                }
                Spacer(minLength: 4)
            }
            .contentShape(Rectangle())
            .contextMenu { if editable && lifted == nil { actions(track, index: index) } }
            if editable {
                if busy.contains("q.\(track.id)") {
                    ProgressView().frame(width: 32)
                } else {
                    actionsMenu(track, index: index)
                }
                handle(index: index)
            }
        }
        .padding(.horizontal, 10)
        .frame(maxHeight: .infinity)
        .background(isLifted ? Palette.mine : (track.isRequest ? Palette.mine.opacity(0.55) : Palette.card),
                    in: RoundedRectangle(cornerRadius: 14, style: .continuous))
        .padding(.vertical, 3)
        .scaleEffect(isLifted ? 1.03 : 1)
        .shadow(color: .black.opacity(isLifted ? 0.45 : 0), radius: 12, y: 6)
    }

    private func actionsMenu(_ track: AdminState.QueueTrack, index: Int) -> some View {
        Menu {
            actions(track, index: index)
        } label: {
            Image(systemName: "ellipsis.circle").font(.title3).foregroundStyle(.secondary).frame(width: 32, height: 44)
        }
        .accessibilityLabel("Actions pour \(track.title)")
    }

    @ViewBuilder
    private func actions(_ track: AdminState.QueueTrack, index: Int) -> some View {
        if index > 0 {
            Button { action(track, "next") } label: { Label("Jouer ensuite", systemImage: "text.line.first.and.arrowtriangle.forward") }
            Button { action(track, "up") } label: { Label("Monter", systemImage: "arrow.up") }
        }
        if index < shown.count - 1 {
            Button { action(track, "down") } label: { Label("Descendre", systemImage: "arrow.down") }
        }
        Button { action(track, "play") } label: { Label("Jouer maintenant", systemImage: "play.fill") }
        Button(role: .destructive) { removing = track } label: { Label("Retirer", systemImage: "trash") }
    }

    /// Poignée : seul endroit d'où l'on fait glisser (appui long, puis on bouge le doigt).
    private func handle(index: Int) -> some View {
        Image(systemName: "line.3.horizontal")
            .font(.title3.weight(.semibold))
            .foregroundStyle(lifted == index ? Palette.accent : .secondary)
            .frame(width: 40, height: Self.rowHeight)
            .contentShape(Rectangle())
            // Priorité sur le défilement de la page : une fois l'appui long reconnu, le doigt déplace le titre.
            .highPriorityGesture(
                LongPressGesture(minimumDuration: 0.25)
                    // Repère de l'écran : la ligne bouge avec le doigt, son propre repère fausserait la distance.
                    .sequenced(before: DragGesture(minimumDistance: 0, coordinateSpace: .global))
                    .onChanged { value in
                        guard case .second(true, let drag) = value else { return }
                        if lifted == nil { lift(index) }
                        offset = drag?.translation.height ?? 0
                        let next = QueueOrder.index(from: index, translation: offset, rowHeight: Self.rowHeight, count: shown.count)
                        if next != target {
                            target = next
                            UISelectionFeedbackGenerator().selectionChanged()
                        }
                    }
                    .onEnded { _ in drop() }
            )
            .accessibilityElement()
            .accessibilityLabel("Réorganiser")
            .accessibilityIdentifier("Réorganiser")
            .accessibilityAddTraits(.isButton)
            .accessibilityHint("Appui long puis glisser vers le haut ou le bas ; ou « … » pour monter, descendre, jouer ensuite")
    }

    private func lift(_ index: Int) {
        lifted = index
        target = index
        dragging = true
        Haptics.press()
    }

    private func drop() {
        dragging = false
        let list = shown
        guard let lifted, let target, let position = QueueOrder.targetPosition(in: list, from: lifted, to: target) else {
            // Reposé à sa place : il y retourne en douceur.
            Motion.animate(Self.settle) { self.lifted = nil; self.target = nil; offset = 0 }
            return
        }
        Haptics.tap()
        let moved = QueueOrder.moving(list, from: lifted, to: target)
        let id = QueueOrder.stableIDs(moved)[target]
        // Le titre prend sa nouvelle place sans repasser par l'ancienne : seul l'écart restant au doigt s'anime.
        var instant = Transaction()
        instant.disablesAnimations = true
        withTransaction(instant) {
            localOrder = moved
            settling = (id, offset - CGFloat(target - lifted) * Self.rowHeight)
            self.lifted = nil
            self.target = nil
            offset = 0
        }
        DispatchQueue.main.async {  // image suivante : le titre part bien de là où le doigt l'a laissé
            Motion.animate(Self.settle) { settling = (id, 0) }
        }
        move(list[lifted], position)
        Task {
            try? await Task.sleep(for: Self.confirmTimeout)
            // Pas de réponse qui change la file (déplacement refusé) : retour à l'ordre réel.
            if localOrder == moved { Motion.animate(Motion.snappy) { localOrder = nil } }
            settling = nil
        }
    }
}

/// Pochette d'un titre : chargée avec la session du site (/art pour les pochettes Sonos), gardée en mémoire.
struct HostArtwork: View {
    let path: String
    let load: (String) async -> UIImage?
    var size: CGFloat = 46
    @State private var image: UIImage?

    var body: some View {
        Group {
            if let image {
                Image(uiImage: image).resizable().scaledToFill().transition(.opacity)
            } else {
                Image(systemName: "music.note").foregroundStyle(.secondary).transition(.opacity)
            }
        }
        .frame(width: size, height: size)
        .background(Color.white.opacity(0.06))
        .clipShape(RoundedRectangle(cornerRadius: 8, style: .continuous))
        .task(id: path) {
            let loaded = path.isEmpty ? nil : await load(path)
            guard !Task.isCancelled else { return }
            Motion.animate(Motion.fade) { image = loaded }  // pochette : fondu, pas d'apparition sèche
        }

        .accessibilityHidden(true)
    }
}

#endif

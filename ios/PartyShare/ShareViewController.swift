import SwiftUI
import UIKit
import UniformTypeIdentifiers

/// Point d'entrée de l'extension « Partager › Party » (NSExtensionPrincipalClass) : lit le lien partagé
/// et affiche ShareView.
final class ShareViewController: UIViewController {
    private let model = ShareModel()

    override func viewDidLoad() {
        super.viewDidLoad()
        // Fond sombre de Party quelle que soit l'apparence de l'iPhone (recette du 27.11 : en apparence claire, le texte
        // restait noir sur le fond sombre, preferredColorScheme ne descendant pas jusqu'à la feuille de l'extension).
        overrideUserInterfaceStyle = .dark
        view.backgroundColor = UIColor(red: 14 / 255, green: 11 / 255, blue: 22 / 255, alpha: 1)
        let host = UIHostingController(rootView: ShareView(model: model, close: { [weak self] in self?.finish() }))
        host.overrideUserInterfaceStyle = .dark
        host.view.backgroundColor = .clear
        addChild(host)
        host.view.frame = view.bounds
        host.view.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        view.addSubview(host.view)
        host.didMove(toParent: self)

        Task { @MainActor in
            await model.start(shared: await sharedText())
            #if BETA
            for await phase in model.$phase.values {
                if case .added = phase {  // titre ajouté à la file : on referme aussitôt
                    finish()
                    break
                }
            }
            #endif
        }
    }

    private func finish() {
        extensionContext?.completeRequest(returningItems: nil)
    }

    /// Lien (URL) ou texte du premier élément partagé.
    private func sharedText() async -> String {
        let providers = (extensionContext?.inputItems as? [NSExtensionItem] ?? []).flatMap { $0.attachments ?? [] }
        for provider in providers where provider.hasItemConformingToTypeIdentifier(UTType.url.identifier) {
            if let url = try? await provider.loadItem(forTypeIdentifier: UTType.url.identifier) as? URL {
                return url.absoluteString
            }
        }
        for provider in providers where provider.hasItemConformingToTypeIdentifier(UTType.plainText.identifier) {
            if let text = try? await provider.loadItem(forTypeIdentifier: UTType.plainText.identifier) as? String {
                return text
            }
        }
        return ""
    }
}

struct ShareView: View {
    @ObservedObject var model: ShareModel
    let close: () -> Void

    private static let accent = Color(red: 1, green: 79 / 255, blue: 154 / 255)
    private static let card = Color(red: 0.11, green: 0.085, blue: 0.17)
    private static let background = Color(red: 14 / 255, green: 11 / 255, blue: 22 / 255)

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 14) { content }.padding(16)
            }
            // Lien d'une page : « Créer l'événement » en bas, à portée du pouce (l'assistant IA s'en charge dans l'app).
            .safeAreaInset(edge: .bottom) {
                if model.link != nil && model.phase != .eventReady {
                    Button { model.prepareEvent() } label: {
                        Label("Créer l'événement", systemImage: "sparkles")
                            .font(.headline).frame(maxWidth: .infinity).padding(.vertical, 14)
                    }
                    .buttonStyle(.borderedProminent)
                    .padding(.horizontal, 16).padding(.bottom, 8)
                }
            }
            .background(Self.background.ignoresSafeArea())
            .navigationTitle("Partager dans Party")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Fermer", action: close) }
            }
        }
        .tint(Self.accent)
        .environment(\.colorScheme, .dark)
        .preferredColorScheme(.dark)
    }

    @ViewBuilder
    private var content: some View {
        switch model.phase {
        #if BETA
        case .loading:
            ProgressView("Recherche du titre…").frame(maxWidth: .infinity).padding(.top, 40)
        case .needsApp:
            message("music.note.house", "Ouvre Party ! une fois — avec le code de la soirée, ou connecté en hôte — puis partage à nouveau ce titre.")
        case .added(let title):
            message("checkmark.circle.fill", "« \(title) » est dans la file 🎶")
        #else
        case .loading:
            ProgressView().frame(maxWidth: .infinity).padding(.top, 40)
        #endif
        case .failed(let reason):
            message("exclamationmark.triangle", reason)
        case .eventOffer:
            message("sparkles", "Crée un événement à partir de ce lien : l'assistant de Party prépare la fiche, tu la relis avant de publier.")
        case .eventReady:
            message("sparkles", "C'est prêt ✨ Ouvre Party : l'assistant crée l'événement à partir de ce lien.")
        #if BETA
        case .choose(let tracks):
            TextField("Ton prénom", text: $model.name)
                .textInputAutocapitalization(.words)
                .padding(12)
                .background(Self.card, in: RoundedRectangle(cornerRadius: 14, style: .continuous))
            ForEach(tracks) { track in row(track) }
        #endif
        }
    }

    #if BETA
    private func row(_ track: SpotifyTrack) -> some View {
        HStack(spacing: 12) {
            AsyncImage(url: URL(string: track.image)) { image in
                image.resizable().scaledToFill()
            } placeholder: {
                Image(systemName: "music.note").foregroundStyle(.secondary)
            }
            .frame(width: 56, height: 56)
            .background(Color.white.opacity(0.06))
            .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
            VStack(alignment: .leading, spacing: 2) {
                Text(track.title).font(.headline).lineLimit(2)
                Text(track.artist).font(.subheadline).foregroundStyle(.secondary).lineLimit(1)
            }
            Spacer(minLength: 0)
            Button {
                Task { await model.add(track) }
            } label: {
                if model.adding == track.id { ProgressView() } else { Text("Ajouter").bold() }
            }
            .buttonStyle(.borderedProminent)
            .disabled(model.name.trimmingCharacters(in: .whitespaces).isEmpty || model.adding != nil)
        }
        .padding(12)
        .background(Self.card, in: RoundedRectangle(cornerRadius: 14, style: .continuous))
    }
    #endif

    private func message(_ symbol: String, _ text: String) -> some View {
        VStack(spacing: 14) {
            Image(systemName: symbol).font(.system(size: 44)).foregroundStyle(Self.accent)
            Text(text).multilineTextAlignment(.center)
        }
        .frame(maxWidth: .infinity)
        .padding(.top, 32)
    }
}

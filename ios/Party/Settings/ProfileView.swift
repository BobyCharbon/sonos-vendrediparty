import PhotosUI
import SwiftUI

/// Réglages › Mon profil : photo, prénom et nom (privés), surnom (public). Mêmes règles que le module Événements :
/// prénom, nom et surnom obligatoires (photo facultative), le surnom tient en 12 caractères.
struct ProfileView: View {
    @ObservedObject var store: SettingsStore

    @State private var first = ""
    @State private var last = ""
    @State private var nickname = ""
    @State private var picked: PhotosPickerItem?
    @State private var newPhoto: UIImage?
    @State private var newPhotoData: Data?
    @State private var photoError: String?
    @State private var filled = false
    /// CGU exigées (terms_enforced) avant un nouveau surnom : la feuille, puis l'enregistrement repart.
    @State private var askTerms = false
    /// Champ actif : le formulaire le fait remonter au-dessus du clavier (recette iPhone du 27.11 : Nom et Surnom cachés).
    private enum Field: Hashable { case first, last, nickname }
    @FocusState private var focused: Field?

    var body: some View {
        ScrollViewReader { proxy in
        Form {
            // « Enregistrer » grisé : on dit ce qui manque, juste dessous (comme le web, IdentityForm).
            if filled, let missing = ProfileRules.missingText(first: first, last: last, nickname: nickname) {
                Section {
                    Label(missing, systemImage: "exclamationmark.circle").font(.footnote).foregroundStyle(.orange)
                        .accessibilityIdentifier("profile-missing")
                }
            }
            photoSection
            Section {
                TextField("Prénom", text: $first).textContentType(.givenName)
                    .focused($focused, equals: .first).id(Field.first).accessibilityIdentifier("profile-first")
                TextField("Nom", text: $last).textContentType(.familyName)
                    .focused($focused, equals: .last).id(Field.last).accessibilityIdentifier("profile-last")
            } header: {
                Text("Identité")
            } footer: {
                Text("🔒 Ton prénom et ton nom ne sont visibles que par toi et les admins, sauf si tu choisis de les montrer ci-dessous.")
            }
            NamePrivacySection(store: store.privacy)
            Section {
                TextField("Surnom", text: $nickname)
                    .focused($focused, equals: .nickname).id(Field.nickname).accessibilityIdentifier("profile-nickname")
                    .onChange(of: nickname) { new in
                        // Un surnom d'avant la règle (plus long) reste affiché tel quel ; dès qu'on y touche, il passe à 12.
                        if new.count > ProfileRules.nicknameLength && new != store.profile?.displayName {
                            nickname = String(new.prefix(ProfileRules.nicknameLength))
                        }
                    }
            } header: {
                Text("Surnom")
            } footer: {
                #if BETA
                Text("👀 Ce que tout le monde voit : jeux, événements, discussions. \(nickname.count) / \(ProfileRules.nicknameLength)")
                #else
                Text("👀 Ce que tout le monde voit : événements, groupes, discussions. \(nickname.count) / \(ProfileRules.nicknameLength)")
                #endif
            }
            if let profile = store.profile {
                Section("Compte") {
                    LabeledContent("Statut", value: profile.roleLabel)
                    if let phone = profile.phone, !phone.isEmpty {
                        LabeledContent("Numéro de connexion", value: "+" + phone.trimmingCharacters(in: CharacterSet(charactersIn: "+")))
                    }
                }
            }
        }
        .onChange(of: focused) { field in
            guard let field else { return }
            // Le clavier monte en ~0,3 s : on vise le champ une fois la place connue.
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) { withAnimation { proxy.scrollTo(field, anchor: .center) } }
        }
        }
        .textInputAutocapitalization(.words)
        .scrollContentBackground(.hidden)
        .background(AppConfig.background.ignoresSafeArea())
        .navigationTitle("Mon profil")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .confirmationAction) {
                if store.savingProfile {
                    ProgressView().transition(.opacity)
                } else {
                    Button("Enregistrer") { Haptics.tap(); save() }.bold().disabled(!canSave).transition(.opacity)
                }
            }
        }
        .overlay {
            AdminLoading(loaded: store.profile != nil, error: store.profileError) { await store.loadProfile() }
        }
        .motion(Motion.smooth, value: store.profile == nil)
        // En haut et 6 s (recette iPhone du 28.11) : en bas, au-dessus du clavier, le bandeau « Plus tard » couvrait le
        // champ Surnom et partait avant d'être lu.
        .overlay(alignment: .top) { SettingsNoticeBanner(store: store, seconds: 6).padding(.top, 8) }
        .task {
            await store.loadProfile()
            fill()
        }
        .onChange(of: picked) { item in Task { await load(item) } }
        .sheet(isPresented: $askTerms) {
            TermsAcceptSheet(store: store.moderation, title: "Avant de choisir ton surnom") { accepted in
                if accepted { save() } else {
                    focused = nil
                    store.notice = .init(text: TermsLater.message("choisir ton surnom", button: "Enregistrer"), isError: true)
                }
            }
        }
    }

    // MARK: Photo

    private var photoSection: some View {
        Section {
            VStack(spacing: 12) {
                photoPreview
                PhotosPicker(selection: $picked, matching: .images) {
                    Label(hasPhoto ? "Changer de photo" : "Choisir une photo", systemImage: "photo.on.rectangle")
                }
                .buttonStyle(.bordered)
                if let photoError { Text(photoError).font(.footnote).foregroundStyle(.red).motionTransition(.unfold) }
            }
            .motion(Motion.snappy, value: photoError)
            .frame(maxWidth: .infinity)
            .padding(.vertical, 6)
        } footer: {
            #if BETA
            Text("Facultative, mais vivement conseillée : elle aide les autres à te reconnaître, dans les jeux comme dans les événements. La photo est recadrée en carré.")
            #else
            Text("Facultative, mais vivement conseillée : elle aide les autres à te reconnaître dans les événements et les groupes. La photo est recadrée en carré.")
            #endif
        }
    }

    @ViewBuilder
    private var photoPreview: some View {
        Group {
            if let newPhoto {
                Image(uiImage: newPhoto).resizable().scaledToFill().transition(.opacity)
            } else {
                AsyncImage(url: store.profile?.photo.flatMap(URL.init(string:)),
                           transaction: Transaction(animation: Motion.pick(Motion.fade))) { phase in
                    if let image = phase.image {
                        image.resizable().scaledToFill().transition(.opacity)
                    } else {
                        Image(systemName: "person.crop.circle.fill").resizable().foregroundStyle(.secondary)
                    }
                }
                .transition(.opacity)
            }
        }
        // Nouvelle photo choisie : elle remplace l'ancienne en fondu, sans clignoter.
        .motion(Motion.smooth, value: newPhoto)

        .frame(width: 110, height: 110)
        .clipShape(Circle())
        .accessibilityLabel(newPhoto == nil ? "Ta photo de profil" : "Aperçu de ta nouvelle photo")
    }

    private func load(_ item: PhotosPickerItem?) async {
        guard let item else { return }
        photoError = nil
        guard let data = try? await item.loadTransferable(type: Data.self), let image = UIImage(data: data),
              let jpeg = ProfilePhoto.jpeg(from: image), let square = UIImage(data: jpeg) else {
            photoError = "Cette photo n'a pas pu être lue. Choisis-en une autre."
            return
        }
        newPhoto = square
        newPhotoData = jpeg
    }

    // MARK: Enregistrement

    private var hasPhoto: Bool { newPhotoData != nil || store.profile?.photo != nil }

    private var changed: Bool {
        guard let p = store.profile else { return false }
        return newPhotoData != nil || ProfileRules.clean(first) != p.firstName || ProfileRules.clean(last) != p.lastName
            || ProfileRules.clean(nickname) != p.displayName
    }

    private var canSave: Bool {
        changed && ProfileRules.isComplete(first: first, last: last, nickname: nickname, saved: store.profile?.displayName ?? "")
    }

    private func fill() {
        guard !filled, let p = store.profile else { return }
        filled = true
        first = p.firstName
        last = p.lastName
        nickname = p.displayName
    }

    private func save() {
        focused = nil
        Task {
            if nickname != store.profile?.displayName, !(await store.moderation.termsAccepted()) {
                askTerms = true
                return
            }
            if await store.saveProfile(first: first, last: last, nickname: nickname, photo: newPhotoData) {
                newPhotoData = nil
                newPhoto = nil
                filled = false
                fill()
            }
        }
    }
}

/// « Afficher mon nom et prénom » sur ma fiche profil (caché par défaut).
private struct NamePrivacySection: View {
    @ObservedObject var store: PrivacyStore

    var body: some View {
        Section {
            Toggle(isOn: Binding(get: { store.privacy?.showName ?? false }, set: { on in Task { await store.setNamePublic(on) } })) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Afficher mon nom et prénom")
                    Text("Visibles par tous les comptes sur ta fiche profil.").font(.footnote).foregroundStyle(.secondary)
                }
            }
            .disabled(store.saving || store.privacy == nil)
        } header: {
            Text("Ma fiche profil")
        } footer: {
            Text(store.error ?? "Ton numéro reste caché : tu peux le montrer groupe par groupe (Réglages › Groupes).")
        }
        .task { await store.load() }
    }
}

import SwiftUI

/// Un pot commun : en tête, le total et MON solde en grand ; puis les dépenses (par jour), les soldes de chacun avec
/// « pour tout régler » (le moins de virements possible), et en mode avancé les statistiques par catégorie.
struct TricountGroupView: View {
    @ObservedObject var store: TricountStore
    let id: String
    @State private var tab = Tab.expenses
    @State private var editing: TricountDraft?
    @State private var paying: TC.Settle?
    @State private var showMembers = false
    @State private var showSettings = false
    @State private var confirmLeave = false
    @State private var reporting: ReportTarget?
    @Environment(\.dismiss) private var dismiss

    enum Tab: String, CaseIterable, Identifiable {
        case expenses, balances, stats
        var id: String { rawValue }
        var label: String { ["expenses": "Dépenses", "balances": "Soldes", "stats": "Stats"][rawValue] ?? rawValue }
    }

    var body: some View {
        Group {
            if let g = store.group, g.id == id {
                content(g).transition(.opacity)
            } else if let error = store.error {
                Text(error).foregroundStyle(.secondary).padding().transition(.opacity)
            } else {
                ProgressView().transition(.opacity)
            }
        }
        // Chargement → pot commun : fondu ; les relectures du même pot ne rejouent rien.
        .motion(Motion.smooth, value: store.group?.id == id)
        .background(AppConfig.background.ignoresSafeArea())
        .navigationTitle(store.group?.name ?? "Pot commun")
        .navigationBarTitleDisplayMode(.inline)
        .task { await store.open(id) }
        .refreshable { await store.open(id) }
        .overlay(alignment: .bottom) { TCNotice(text: $store.notice) }
        .tcTermsGate(store)
    }

    private func content(_ g: TC.Group) -> some View {
        ScrollView {
            VStack(spacing: 16) {
                header(g)
                Picker("Vue", selection: $tab) {
                    ForEach(Tab.allCases.filter { store.advanced || $0 != .stats }) { Text($0.label).tag($0) }
                }
                .pickerStyle(.segmented)
                switch tab {
                case .expenses: expenses(g).transition(.opacity)
                case .balances: balances(g).transition(.opacity)
                case .stats: stats(g).transition(.opacity)
                }
            }
            // Dépenses ↔ Soldes ↔ Stats : fondu enchaîné ; dépense ajoutée, modifiée ou supprimée : la liste s'écarte.
            .motion(Motion.smooth, value: tab)
            .motion(Motion.snappy, value: g.expenses.map(\.id))
            .motion(Motion.smooth, value: g.members.map(\.balance_cents))
            .onChange(of: tab) { _ in Haptics.selection() }
            .padding(.horizontal, 16)
            .padding(.bottom, 110)
        }
        .overlay(alignment: .bottom) {
            if !g.archived {
                Button { Haptics.tap(); editing = TricountDraft(group: g) } label: {
                    Label("Ajouter une dépense", systemImage: "plus").font(.headline).frame(maxWidth: .infinity).padding(.vertical, 16)
                }
                .buttonStyle(.borderedProminent)
                .buttonBorderShape(.capsule)
                .padding(.horizontal, 24).padding(.bottom, 18)
                .shadow(color: .black.opacity(0.35), radius: 12, y: 6)
                .accessibilityIdentifier("tc-add")
            }
        }
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                Menu {
                    if let link = g.link.flatMap(URL.init(string:)) {
                        ShareLink(item: link, subject: Text("Rejoins « \(g.name) »"),
                                  message: Text("Rejoins mon pot commun « \(g.name) » dans l'app Party : ")) {
                            Label("Partager le lien", systemImage: "square.and.arrow.up")
                        }
                    }
                    Button { showMembers = true } label: { Label("Membres", systemImage: "person.2") }
                    Button { showSettings = true } label: { Label("Réglages du pot commun", systemImage: "gearshape") }
                    // Signaler le nom du pot (contrôle Apple du 27.11, 1.2) ; caché pour son créateur (la base le refuse).
                    if !Self.createdByMe(g) {
                        Button { reporting = Self.report(pot: g.id, name: g.name) } label: {
                            Label("Signaler le nom du pot", systemImage: "flag")
                        }
                        .accessibilityIdentifier("tc-report-pot")
                    }
                    Button(role: .destructive) { confirmLeave = true } label: { Label("Quitter ce pot commun", systemImage: "rectangle.portrait.and.arrow.right") }
                } label: { Image(systemName: "ellipsis.circle") }
                .accessibilityLabel("Plus d'options")
                .accessibilityIdentifier("tc-menu")
            }
        }
        .sheet(item: Binding(get: { editing.map(EditingBox.init) }, set: { editing = $0?.draft })) { box in
            ExpenseEditor(store: store, group: g, draft: box.draft)
        }
        .sheet(item: $paying) { t in PaySheet(store: store, group: g, transfer: t) }
        .sheet(item: $reporting) { ReportSheet(store: store.moderation, target: $0) }
        .sheet(isPresented: $showMembers) { MembersSheet(store: store) }
        .sheet(isPresented: $showSettings) { GroupSettingsSheet(store: store, group: g) }
        .confirmationDialog("Quitter ce pot commun ?", isPresented: $confirmLeave, titleVisibility: .visible) {
            Button("Quitter", role: .destructive) { Task { if await store.leave() { dismiss() } } }
        } message: {
            Text("Tes dépenses restent dans le pot commun. Tu pourras revenir avec le lien.")
        }
    }

    /// Créateur du pot : la base ne donne pas created_by ; un pot créé à la main (tc_create) a son créateur en premier
    /// membre (membres triés par date d'arrivée, lui seul à la création). Pot d'un événement : organisateur et présents
    /// arrivent ensemble, l'ordre n'y dit rien ; le menu reste (la base refuse alors avec sa phrase).
    static func createdByMe(_ g: TC.Group) -> Bool {
        g.event == nil && g.members.first?.me == true
    }

    /// « C'est remboursé » : seulement le payeur ou le receveur du virement ; un membre ajouté à la main (sans compte) ne
    /// peut pas le noter lui-même, alors tout membre le peut pour lui (sinon personne ne pourrait solder ce virement).
    static func maySettle(_ t: TC.Settle, in g: TC.Group) -> Bool {
        guard let me = g.me else { return false }
        if t.from == me || t.to == me { return true }
        return g.member(t.from)?.linked != true || g.member(t.to)?.linked != true
    }

    /// Signaler (contrôle Apple du 27.11) : le nom du pot (type tc_group) ou le prénom d'un membre (tc_member).
    static func report(pot id: String, name: String) -> ReportTarget {
        let n = name.trimmingCharacters(in: .whitespacesAndNewlines)
        return ReportTarget(kind: .tcGroup, id: id, label: n.isEmpty ? "le nom de ce pot" : "le nom « \(n) »")
    }

    static func report(member: TC.Member) -> ReportTarget {
        ReportTarget(kind: .tcMember, id: member.id, label: "le prénom « \(member.name) »")
    }

    // ── En-tête : total et mon solde ──
    private func header(_ g: TC.Group) -> some View {
        VStack(spacing: 10) {
            Text(g.emoji).font(.system(size: 44))
            if let event = g.event {
                Label("Pot de l'événement « \(event.title) »", systemImage: "calendar")
                    .font(.footnote.weight(.semibold)).foregroundStyle(.secondary).multilineTextAlignment(.center)
            }
            Text(TCColor.phrase(g.my_balance_cents, g.currency))
                .scaledFont(size: 30, weight: .heavy, design: .rounded, relativeTo: .largeTitle).foregroundStyle(TCColor.of(g.my_balance_cents))
                .contentTransition(.numericText()).multilineTextAlignment(.center)
                .accessibilityIdentifier("tc-my-balance")
            HStack(spacing: 18) {
                stat("Total", Money.text(g.total_cents, g.currency))
                Divider().frame(height: 30)
                stat("Ma part", Money.text(g.my_spent_cents, g.currency))
                Divider().frame(height: 30)
                stat("Personnes", "\(g.active.count)")
            }
            if g.archived { Text("Archivé : lecture seule").font(.caption.weight(.semibold)).foregroundStyle(.secondary) }
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, 20).padding(.horizontal, 12)
        .background(LinearGradient(colors: [TCColor.of(g.my_balance_cents).opacity(0.22), Palette.card],
                                   startPoint: .top, endPoint: .bottom), in: RoundedRectangle(cornerRadius: 26, style: .continuous))
        .padding(.top, 8)
        .motion(Motion.smooth, value: g.my_balance_cents)
    }

    private func stat(_ label: String, _ value: String) -> some View {
        VStack(spacing: 2) {
            Text(value).font(.headline.monospacedDigit()).lineLimit(1).minimumScaleFactor(0.7)
                .contentTransition(.numericText())
            Text(label).font(.caption).foregroundStyle(.secondary)
        }
    }

    // ── Dépenses, par jour ──
    @ViewBuilder private func expenses(_ g: TC.Group) -> some View {
        if g.expenses.isEmpty {
            VStack(spacing: 10) {
                Text("🧾").font(.system(size: 44))
                Text("Aucune dépense pour l'instant").font(.headline)
                Text("Ajoute la première : courses, essence, resto… On calcule qui doit quoi.").font(.subheadline)
                    .foregroundStyle(.secondary).multilineTextAlignment(.center)
            }
            .padding(30)
        } else {
            let days = Dictionary(grouping: g.expenses) { $0.spent_on ?? "" }
            ForEach(days.keys.sorted(by: >), id: \.self) { day in
                VStack(alignment: .leading, spacing: 8) {
                    Text(Self.dayLabel(day)).font(.footnote.weight(.semibold)).foregroundStyle(.secondary).textCase(.uppercase)
                    VStack(spacing: 0) {
                        ForEach(days[day] ?? []) { e in
                            Button { if !g.archived { editing = TricountDraft(expense: e, group: g) } } label: { ExpenseRow(store: store, expense: e, group: g) }
                                .buttonStyle(PressableStyle(scale: 0.98))
                                // Signaler (contrôle Apple du 26.11) : aussi dans un pot archivé, où la dépense ne s'ouvre plus.
                                .contextMenu {
                                    // Pas sur sa propre dépense : la base refuse de signaler son propre contenu (recette de nuit).
                                    if !e.isTransfer && e.reportable(me: g.me) {
                                        Button { reporting = ExpenseEditor.report(expense: e.id, title: e.title) } label: {
                                            Label("Signaler la dépense", systemImage: "flag")
                                        }
                                    }
                                    if e.receipt_url != nil && e.reportable(me: g.me) {
                                        Button { reporting = ExpenseEditor.report(receipt: e.id) } label: {
                                            Label("Signaler la photo du ticket", systemImage: "flag")
                                        }
                                    }
                                }
                                .motionTransition()
                            if e.id != days[day]?.last?.id { Divider().padding(.leading, 62) }
                        }
                    }
                    .background(Palette.card, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
                }
                .motionTransition()
            }
        }
    }

    static func dayLabel(_ day: String) -> String {
        guard let date = TricountDraft.day.date(from: day) else { return day }
        if Calendar.current.isDateInToday(date) { return "Aujourd'hui" }
        if Calendar.current.isDateInYesterday(date) { return "Hier" }
        return date.formatted(.dateTime.weekday(.wide).day().month(.wide).locale(Locale(identifier: "fr_CH")))
    }

    // ── Soldes et remboursements ──
    @ViewBuilder private func balances(_ g: TC.Group) -> some View {
        let biggest = max(1, g.members.map { abs($0.balance_cents) }.max() ?? 1)
        VStack(spacing: 10) {
            ForEach(g.members.filter { $0.left != true || $0.balance_cents != 0 }) { m in
                HStack(spacing: 12) {
                    // « Personne bloquée » (blocage, 27.11) tenait mal sur une ligne : deux lignes, puis plus petit (recette du 27.11).
                    Text(m.name + (m.me ? " (toi)" : "")).font(.subheadline.weight(.semibold)).lineLimit(2).minimumScaleFactor(0.75)
                        .frame(width: 110, alignment: .leading)
                    GeometryReader { geo in
                        let half = geo.size.width / 2
                        let w = half * CGFloat(abs(m.balance_cents)) / CGFloat(biggest)
                        ZStack(alignment: .leading) {
                            Rectangle().fill(Color.white.opacity(0.08)).frame(width: 2).offset(x: half - 1)
                            RoundedRectangle(cornerRadius: 6).fill(TCColor.of(m.balance_cents))
                                .frame(width: max(3, w)).offset(x: m.balance_cents >= 0 ? half : half - w)
                        }
                    }
                    .frame(height: 22)
                    Text(m.balance_cents == 0 ? "0" : Money.text(m.balance_cents, g.currency, sign: true))
                        .font(.subheadline.monospacedDigit().weight(.bold)).foregroundStyle(TCColor.of(m.balance_cents))
                        .contentTransition(.numericText())
                        .frame(width: 104, alignment: .trailing).lineLimit(1).minimumScaleFactor(0.7)
                }
            }
        }
        .padding(16)
        .background(Palette.card, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
        VStack(alignment: .leading, spacing: 10) {
            Text("Pour tout régler").font(.headline)
            if g.settle.isEmpty {
                Label("Personne ne doit rien à personne 🎉", systemImage: "checkmark.seal.fill").foregroundStyle(TCColor.owed)
                    .motionTransition(.scale(scale: 0.9).combined(with: .opacity))
            } else {
                Text("\(g.settle.count) virement\(g.settle.count > 1 ? "s" : "") suffi\(g.settle.count > 1 ? "sent" : "t")")
                    .font(.caption).foregroundStyle(.secondary)
                ForEach(g.settle, id: \.self) { t in
                    VStack(alignment: .leading, spacing: 10) {
                        HStack {
                            Text("\(t.from_name)").bold() + Text(" → ") + Text("\(t.to_name)").bold()
                            Spacer()
                            Text(Money.text(t.amount_cents, g.currency)).font(.headline.monospacedDigit())
                        }
                        HStack(spacing: 10) {
                            if t.from == g.me {
                                Button { paying = t } label: { Label("Rembourser", systemImage: "arrow.uturn.left") }.buttonStyle(.borderedProminent)
                            }
                            if Self.maySettle(t, in: g) {
                                Button { Haptics.tap(); Task { await store.settle(t) } } label: { Label("C'est remboursé", systemImage: "checkmark") }
                                    .buttonStyle(.bordered)
                                    .disabled(g.archived || store.busy)
                            }
                        }
                        .controlSize(.small)
                    }
                    .padding(14)
                    .background(Color.white.opacity(0.05), in: RoundedRectangle(cornerRadius: 14, style: .continuous))
                    .motionTransition()
                }

            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(16)
        .background(Palette.card, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
    }

    // ── Statistiques (mode avancé) ──
    @ViewBuilder private func stats(_ g: TC.Group) -> some View {
        let top = max(1, g.by_category.first?.amount_cents ?? 1)
        VStack(alignment: .leading, spacing: 12) {
            Text("Par catégorie").font(.headline)
            if g.by_category.isEmpty { Text("Pas encore de dépense.").foregroundStyle(.secondary) }
            ForEach(g.by_category, id: \.category) { c in
                VStack(alignment: .leading, spacing: 4) {
                    HStack {
                        Text("\(c.emoji) \(c.label)")
                        Spacer()
                        Text(Money.text(c.amount_cents, g.currency)).monospacedDigit().bold()
                        Text("\(Int((Double(c.amount_cents) / Double(max(1, g.total_cents)) * 100).rounded())) %").font(.caption).foregroundStyle(.secondary)
                            .frame(width: 44, alignment: .trailing)
                    }
                    GeometryReader { geo in
                        Capsule().fill(Palette.accent.gradient).frame(width: max(4, geo.size.width * CGFloat(c.amount_cents) / CGFloat(top)))
                    }
                    .frame(height: 8)
                }
            }
        }
        .padding(16)
        .background(Palette.card, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
        VStack(alignment: .leading, spacing: 8) {
            Text("Qui a payé quoi").font(.headline)
            ForEach(g.active) { m in
                let paid = g.expenses.filter { !$0.isTransfer && $0.paid_by == m.id }.reduce(0) { $0 + $1.group_amount_cents }
                HStack { Text(m.name); Spacer(); Text(Money.text(paid, g.currency)).monospacedDigit() }
            }
        }
        .padding(16)
        .background(Palette.card, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
    }
}

/// Une dépense dans la liste : catégorie, titre, qui a payé, montant, et ma part.
struct ExpenseRow: View {
    @ObservedObject var store: TricountStore
    let expense: TC.Expense
    let group: TC.Group

    var body: some View {
        HStack(spacing: 12) {
            Text(expense.isTransfer ? "🔁" : store.category(expense.category)?.emoji ?? "💸").font(.system(size: 24))
                .frame(width: 42, height: 42).background(Color.white.opacity(0.06), in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            VStack(alignment: .leading, spacing: 2) {
                Text(expense.isTransfer ? "\(expense.paid_by_name) a remboursé \(expense.parts.first?.name ?? "?")" : expense.title)
                    .font(.body.weight(.semibold)).lineLimit(1)
                Text(expense.isTransfer ? "Remboursement" : "Payé par \(expense.paid_by_name)\(expense.receipt_url != nil ? " · 📎 ticket" : "")")
                    .font(.caption).foregroundStyle(.secondary).lineLimit(1)
            }
            Spacer(minLength: 8)
            VStack(alignment: .trailing, spacing: 2) {
                Text(Money.text(expense.group_amount_cents, group.currency)).font(.body.monospacedDigit().weight(.semibold))
                if !expense.isTransfer {
                    Text(expense.my_part_cents > 0 ? "ta part \(Money.text(expense.my_part_cents, group.currency))" : "pas pour toi")
                        .font(.caption).foregroundStyle(.secondary)
                }
            }
        }
        .padding(.horizontal, 12).padding(.vertical, 10)
        .contentShape(Rectangle())
    }
}

/// Feuille d'une dépense : modifier ↔ Identifiable pour .sheet(item:).
private struct EditingBox: Identifiable {
    let draft: TricountDraft
    var id: String { draft.id ?? "new" }
}

/// « Payer » : les coordonnées de celui qu'on rembourse (IBAN copiable, lien Revolut / PayPal…, Twint).
struct PaySheet: View {
    @ObservedObject var store: TricountStore
    let group: TC.Group
    let transfer: TC.Settle
    @Environment(\.dismiss) private var dismiss
    @Environment(\.openURL) private var openURL
    @State private var copied = false

    var body: some View {
        let creditor = group.member(transfer.to)
        let pay = creditor?.payment
        NavigationStack {
            List {
                Section {
                    VStack(spacing: 6) {
                        Text("Tu rembourses \(transfer.to_name)").font(.headline)
                        Text(Money.text(transfer.amount_cents, group.currency)).scaledFont(size: 40, weight: .heavy, design: .rounded, relativeTo: .largeTitle)
                    }
                    .frame(maxWidth: .infinity).padding(.vertical, 8)
                }
                if let pay, !pay.isEmpty {
                    if let iban = pay.iban, !iban.isEmpty {
                        Section("Virement bancaire") {
                            VStack(alignment: .leading, spacing: 4) {
                                Text(iban).font(.body.monospaced()).textSelection(.enabled)
                                if let holder = pay.holder, !holder.isEmpty { Text(holder).font(.caption).foregroundStyle(.secondary) }
                            }
                            Button {
                                UIPasteboard.general.string = iban.replacingOccurrences(of: " ", with: "")
                                copied = true
                            } label: { Label(copied ? "IBAN copié" : "Copier l'IBAN", systemImage: copied ? "checkmark" : "doc.on.doc") }
                        }
                    }
                    let links = pay.links.sorted { $0.key < $1.key }
                    if !links.isEmpty {
                        Section("Rembourser rapidement") {
                            ForEach(links, id: \.key) { kind, value in
                                if kind == "twint" {
                                    Button { UIPasteboard.general.string = value } label: { Label("Twint : \(value) (copier)", systemImage: "iphone") }
                                } else if let url = Self.payURL(value) {
                                    Button { openURL(url) } label: { Label(Self.label(kind), systemImage: "arrow.up.right.square") }
                                }
                            }
                        }
                    }
                    if let note = pay.note, !note.isEmpty { Section { Text(note).foregroundStyle(.secondary) } }
                } else {
                    Section {
                        Text("\(transfer.to_name) n'a pas encore rempli son profil de paiement. Demande-lui son IBAN ou un lien Revolut, Twint…")
                            .foregroundStyle(.secondary)
                    }
                }
                Section {
                    Button {
                        Task { await store.settle(transfer); if !store.needsTerms { dismiss() } }
                    } label: { Label("J'ai remboursé \(transfer.to_name)", systemImage: "checkmark.circle.fill") }
                }
            }
            .navigationTitle("Rembourser")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Fermer") { dismiss() } } }
        }
        .presentationDetents([.medium, .large])
        .tcTermsGate(store) { await store.settle(transfer) }
    }

    /// Lien de paiement ouvert seulement en https (le serveur le garantit déjà ; double sécurité, contrôle Apple du 28.11).
    static func payURL(_ value: String) -> URL? {
        guard let url = URL(string: value), url.scheme?.lowercased() == "https", url.host?.isEmpty == false else { return nil }
        return url
    }

    static func label(_ kind: String) -> String {
        ["revolut": "Rembourser avec Revolut", "paypal": "Rembourser avec PayPal", "lydia": "Rembourser avec Lydia", "other": "Ouvrir le lien de paiement"][kind] ?? kind
    }
}

/// Membres : ajouter un prénom (quelqu'un sans compte), renommer, retirer ; qui a rejoint avec son compte.
struct MembersSheet: View {
    @ObservedObject var store: TricountStore
    @Environment(\.dismiss) private var dismiss
    @State private var newName = ""
    @State private var renaming: TC.Member?
    @State private var renameText = ""
    /// Règle de l'admin : tout retrait demande une confirmation (contrôle Apple tour 7).
    @State private var removing: TC.Member?
    @State private var reporting: ReportTarget?
    /// Nouveau lien : l'ancien cesse de marcher pour tout le monde, donc demandé d'abord (contrôle final).
    @State private var renewing = false

    var body: some View {
        NavigationStack {
            List {
                if let g = store.group {
                    Section {
                        ForEach(g.active) { m in
                            HStack {
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(m.name + (m.me ? " (toi)" : "")).font(.body.weight(.semibold))
                                    Text(m.linked == true ? "A rejoint avec son compte" : "Ajouté à la main (peut reprendre son prénom avec le lien)")
                                        .font(.caption).foregroundStyle(.secondary)
                                }
                                Spacer()
                                if !(m.payment?.isEmpty ?? true) { Image(systemName: "arrow.uturn.left.circle.fill").foregroundStyle(TCColor.owed)
                                    .accessibilityLabel("Montre comment le rembourser") }
                            }
                            .swipeActions {
                                if !m.me {
                                    Button { removing = m } label: { Label("Retirer", systemImage: "trash") }.tint(.red)
                                }
                                Button { renaming = m; renameText = m.name } label: { Label("Renommer", systemImage: "pencil") }.tint(.blue)
                            }
                            // Tout membre renomme tout membre : on peut aussi signaler son propre prénom.
                            .contextMenu {
                                Button { reporting = TricountGroupView.report(member: m) } label: {
                                    Label("Signaler ce prénom", systemImage: "flag")
                                }
                            }
                        }
                    } footer: { Text("Glisse une ligne pour renommer ou retirer, appuie longtemps pour signaler un prénom. Une personne qui a des dépenses reste dans les comptes.") }
                    if let on = store.myShowPayment {
                        Section {
                            Toggle("Montrer mes moyens de paiement dans ce pot", isOn: Binding(
                                get: { on }, set: { value in Task { await store.setShowPayment(value) } }))
                                .disabled(store.busy)
                                .accessibilityIdentifier("tc-show-payment")
                        } footer: {
                            Text("Les membres de ce pot verront ton IBAN et tes liens de paiement (Revolut, TWINT…) pour te rembourser. Éteint, ils ne voient rien.")
                        }
                    }
                    Section("Ajouter quelqu'un") {
                        HStack {
                            TextField("Prénom", text: $newName)
                            Button("Ajouter") {
                                let name = newName
                                newName = ""
                                Task { await store.addMember(name) }
                            }
                            .disabled(newName.trimmingCharacters(in: .whitespaces).isEmpty)
                        }
                    }
                    if let link = g.link.flatMap(URL.init(string:)) {
                        Section {
                            ShareLink(item: link, message: Text("Rejoins mon pot commun « \(g.name) » dans l'app Party : ")) {
                                Label("Partager le lien pour rejoindre", systemImage: "square.and.arrow.up")
                            }
                            Button { renewing = true } label: { Label("Nouveau lien (l'ancien ne marchera plus)", systemImage: "arrow.clockwise") }
                        }
                    }
                }
            }
            .navigationTitle("Membres")
            .sheet(item: $reporting) { ReportSheet(store: store.moderation, target: $0) }
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("OK") { dismiss() } } }
            .confirmationDialog(removing.map { "Retirer \($0.name) du pot ?" } ?? "",
                                isPresented: Binding(get: { removing != nil }, set: { if !$0 { removing = nil } }),
                                titleVisibility: .visible, presenting: removing) { m in
                Button("Retirer", role: .destructive) { Task { await store.removeMember(m.id) } }
                Button("Annuler", role: .cancel) {}
            } message: { _ in Text("Une personne qui a des dépenses reste dans les comptes.") }
            .confirmationDialog("Créer un nouveau lien ?", isPresented: $renewing, titleVisibility: .visible) {
                Button("Nouveau lien", role: .destructive) { Task { await store.renewLink() } }
                Button("Annuler", role: .cancel) {}
            } message: { Text("L'ancien lien ne marchera plus pour personne.") }
            .alert("Renommer", isPresented: Binding(get: { renaming != nil }, set: { if !$0 { renaming = nil } })) {
                TextField("Prénom", text: $renameText)
                Button("Annuler", role: .cancel) {}
                Button("OK") { if let m = renaming { Task { await store.renameMember(m.id, renameText) } } }
            }
        }
        .tcTermsGate(store)
    }
}

/// Réglages d'un pot commun : nom, emoji, monnaie, archiver.
struct GroupSettingsSheet: View {
    @ObservedObject var store: TricountStore
    let group: TC.Group
    @Environment(\.dismiss) private var dismiss
    @State private var name = ""
    @State private var emoji = ""
    @State private var currency = ""

    var body: some View {
        NavigationStack {
            Form {
                Section("Nom") { TextField("Nom", text: $name) }
                Section("Emoji") {
                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack { ForEach(CreateTricountView.emojis, id: \.self) { e in
                            Button { emoji = e } label: {
                                Text(e).font(.system(size: 28)).frame(width: 46, height: 46)
                                    .background(emoji == e ? Palette.accent.opacity(0.3) : .clear, in: RoundedRectangle(cornerRadius: 12))
                            }.buttonStyle(.plain)
                        } }
                    }
                }
                Section {
                    Picker("Monnaie", selection: $currency) { ForEach(store.currencies, id: \.self) { Text($0).tag($0) } }
                } footer: { Text("Les montants déjà saisis gardent leur monnaie ; les totaux s'affichent dans la monnaie du pot commun.") }
                Section {
                    Button(group.archived ? "Désarchiver" : "Archiver (lecture seule)") {
                        Task { await store.update(archived: !group.archived); if !store.needsTerms { dismiss() } }
                    }
                }
            }
            .navigationTitle("Réglages du pot commun")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Annuler") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Enregistrer") {
                        Task { await store.update(name: name, emoji: emoji, currency: currency); if !store.needsTerms { dismiss() } }
                    }
                }
            }
            .onAppear { name = group.name; emoji = group.emoji; currency = group.currency }
        }
        .tcTermsGate(store)
    }
}

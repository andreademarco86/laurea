import AppKit
import SwiftUI

/// The kinds of work, shown in the window's left column. The first four hold items, listed in the middle column;
/// the examining standards and calibration are single pages.
enum Library: String, CaseIterable, Identifiable, Hashable {
    case dissertations, papers, supervision, coursework, standards, calibration

    var id: String { rawValue }
    static let collections: [Library] = [.dissertations, .papers, .supervision, .coursework]
    static let pages: [Library] = [.standards, .calibration]

    var title: String {
        switch self {
        case .dissertations: "Dissertations"
        case .papers: "Paper Reviews"
        case .supervision: "Supervision"
        case .coursework: "Coursework"
        case .standards: "Examining Standards"
        case .calibration: "Calibration"
        }
    }

    var icon: String {
        switch self {
        case .dissertations: "graduationcap"
        case .papers: "doc.text.magnifyingglass"
        case .supervision: "text.bubble"
        case .coursework: "tablecells"
        case .standards: "text.book.closed"
        case .calibration: "dial.medium"
        }
    }

    var tint: Color {
        switch self {
        case .dissertations: .indigo
        case .papers: .teal
        case .supervision: .orange
        case .coursework: .mint
        case .standards: .brown
        case .calibration: .green
        }
    }

    var hasItems: Bool { Library.collections.contains(self) }

    /// ⌘1 to ⌘6, in sidebar order.
    var shortcut: KeyEquivalent { KeyEquivalent(Character(String((Library.allCases.firstIndex(of: self) ?? 0) + 1))) }

    /// What a PDF added to this library becomes.
    var importKind: ImportKind? {
        switch self {
        case .dissertations: .examination
        case .papers: .review
        case .supervision: .supervision
        default: nil
        }
    }

    /// The New… choice for this library.
    var newTitle: String {
        switch self {
        case .dissertations: "Examine a Dissertation"
        case .papers: "Review a Paper"
        case .supervision: "Feedback on a Draft"
        case .coursework: "Mark Coursework"
        default: ""
        }
    }

    var newSummary: String {
        switch self {
        case .dissertations: "BSc, MSc or PhD: marks, viva questions and corrections."
        case .papers: "For a journal or conference: recommendation, scores and changes."
        case .supervision: "As a supervisor: priorities, comments and edits for the next draft."
        case .coursework: "A whole cohort against your rubric: marks, feedback and an Excel sheet."
        default: ""
        }
    }

    var menuTitle: String {
        switch self {
        case .dissertations: "New Examination…"
        case .papers: "New Paper Review…"
        case .supervision: "New Draft Feedback…"
        case .coursework: "New Coursework Marking…"
        default: ""
        }
    }

    var emptyText: String {
        switch self {
        case .dissertations: "Add a dissertation PDF to examine, or drop one here."
        case .papers: "Add a paper PDF to review, or drop one here."
        case .supervision: "Add a student's draft PDF for feedback, or drop one here."
        case .coursework: "Start marking an assignment: give the brief, then add the cohort's submissions."
        default: ""
        }
    }

    var nothingSelected: String {
        switch self {
        case .dissertations: "No Examination Selected"
        case .papers: "No Review Selected"
        case .supervision: "No Draft Selected"
        case .coursework: "No Coursework Selected"
        default: ""
        }
    }

    /// The library an examination, review or draft belongs to.
    init(exam: ExamSummary) {
        self = exam.isReview ? .papers : exam.isSupervision ? .supervision : .dissertations
    }
}

// MARK: - Left column

struct LibrarySidebar: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        let selection = Binding<Library?>(get: { model.library }, set: { if let l = $0 { model.requestLibrary(l) } })
        List(selection: selection) {
            Section {
                ForEach(Library.collections) { lib in
                    Label(lib.title, systemImage: lib.icon)
                        .badge(model.count(lib))
                        .tag(lib)
                }
            }
            Section("Examiner") {
                ForEach(Library.pages) { lib in
                    Label(lib.title, systemImage: lib.icon).tag(lib)
                }
            }
        }
        .listStyle(.sidebar)
        .safeAreaInset(edge: .bottom, spacing: 0) {
            VStack(spacing: 0) { Divider(); EngineStatusBar() }.background(.bar)
        }
    }
}

// MARK: - Middle column

struct ItemList: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        let lib = model.library
        let selection = Binding<SidebarItem?>(get: { model.selection }, set: { model.requestSelection($0) })
        List(selection: selection) {
            if lib == .coursework {
                ForEach(model.marking.filtered) { c in
                    CourseworkRow(coursework: c)
                        .tag(SidebarItem.coursework(c.id))
                        .contextMenu {
                            Button("Show in Finder") { model.marking.reveal(id: c.id) }
                            Divider()
                            Button("Move to Trash…", role: .destructive) { model.marking.confirmDelete(c.id) }
                                .disabled(c.state == "running")
                        }
                }
            } else {
                ForEach(groups(for: lib), id: \.[0].id) { versions in
                    row(versions[0])
                    ForEach(versions.dropFirst()) { other in versionRow(other) }
                }
            }
        }
        .listStyle(.inset)
        .alternatingRowBackgrounds(.disabled)
        .navigationTitle(lib.title)
        .searchable(text: Binding(get: { model.search }, set: { model.search = $0 }), prompt: "Search \(lib.title)")
        .onDeleteCommand { model.confirmDeleteSelected() }
        .dropDestination(for: URL.self) { urls, _ in
            let pdfs = urls.filter { $0.pathExtension.lowercased() == "pdf" }
            guard let kind = lib.importKind, !pdfs.isEmpty else { return false }
            Task { for url in pdfs { await model.importPDF(url, kind: kind) } }
            return true
        }
        .overlay {
            if model.engineReady && model.count(lib) == 0 {
                if model.search.isEmpty {
                    ContentUnavailableView {
                        Label("No \(lib.title)", systemImage: lib.icon)
                    } description: {
                        Text(lib.emptyText)
                    } actions: {
                        Button(lib.menuTitle.replacingOccurrences(of: "New ", with: "Add ")) { model.newItem(in: lib) }
                    }
                } else {
                    ContentUnavailableView.search(text: model.search)
                }
            }
        }
        .toolbar {
            ToolbarItem {
                Button { model.newItem(in: lib) } label: { Label(lib.menuTitle, systemImage: "plus") }
                    .help(lib.menuTitle.replacingOccurrences(of: "…", with: ""))
                    .disabled(!model.engineReady)
            }
        }
    }

    /// One group per piece of work: a dissertation's examination then its corrections checks (oldest first); a paper's
    /// or a student's newest round or draft, then the earlier ones beneath it.
    private func groups(for lib: Library) -> [[ExamSummary]] {
        let items = model.filteredExams.filter { Library(exam: $0) == lib }
        let oldestFirst = lib == .dissertations
        return Dictionary(grouping: items) { $0.series ?? $0.id }.values
            .map { $0.sorted { oldestFirst ? $0.roundNumber < $1.roundNumber : $0.roundNumber > $1.roundNumber } }
            .sorted { $0[0].created > $1[0].created }
    }

    /// A later or earlier version beneath its main row: a review round, a corrections check or a draft.
    private func versionRow(_ exam: ExamSummary) -> some View {
        EarlierRoundRow(exam: exam)
            .tag(SidebarItem.exam(exam.id))
            .contextMenu { menu(exam) }
    }

    private func row(_ exam: ExamSummary) -> some View {
        ExamRow(exam: exam)
            .tag(SidebarItem.exam(exam.id))
            .contextMenu { menu(exam) }
    }

    @ViewBuilder private func menu(_ exam: ExamSummary) -> some View {
        Button("Show in Finder") {
            NSWorkspace.shared.activateFileViewerSelecting([model.backend.examsDir.appendingPathComponent(exam.id)])
        }
        Divider()
        Button("Move to Trash…", role: .destructive) { model.confirmDelete(exam.id) }
            .disabled(exam.state == "running")
    }
}

// MARK: - New…

/// The New… window (⌘N): one card per kind of work.
struct NewItemSheet: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            Text("What would you like to do?").font(.title2.weight(.semibold))
            NewItemCards { lib in
                dismiss()
                // Let the sheet close before a file panel or the next sheet opens.
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) { model.newItem(in: lib) }
            }
            HStack {
                Text("You can also drop PDFs on the window.").font(.callout).foregroundStyle(.secondary)
                Spacer()
                Button("Cancel", role: .cancel) { dismiss() }.keyboardShortcut(.cancelAction)
            }
        }
        .padding(24)
        .frame(width: 600)
    }
}

/// The four kinds of work as cards: in the New… window and on the welcome screen.
struct NewItemCards: View {
    let choose: (Library) -> Void

    var body: some View {
        Grid(horizontalSpacing: 16, verticalSpacing: 16) {
            GridRow {
                card(.dissertations)
                card(.papers)
            }
            GridRow {
                card(.supervision)
                card(.coursework)
            }
        }
    }

    private func card(_ lib: Library) -> some View {
        StartCard(icon: lib.icon, tint: lib.tint, title: lib.newTitle, text: lib.newSummary) { choose(lib) }
    }
}

// MARK: - Shared header

/// The header at the top of every editor: a tile on the left (marks, a recommendation or an icon), the title and
/// subtitle, and a row of status pills ending with whether the edits are saved.
struct ItemHeader<Tile: View, Pills: View>: View {
    @Environment(AppModel.self) private var model
    let title: String
    var subtitle: String = ""
    @ViewBuilder var tile: Tile
    @ViewBuilder var pills: Pills

    var body: some View {
        HStack(alignment: .center, spacing: 22) {
            tile
            VStack(alignment: .leading, spacing: 8) {
                Text(title).font(.title3.weight(.semibold)).lineLimit(3)
                if !subtitle.isEmpty {
                    Text(subtitle).foregroundStyle(.secondary).lineLimit(3)
                }
                HStack(spacing: 8) {
                    pills
                    if model.dirty {
                        Pill(text: "Edited", icon: "pencil", tint: .orange)
                    } else {
                        Pill(text: "Saved", icon: "checkmark.circle.fill", tint: .green)
                    }
                }
            }
            Spacer(minLength: 0)
        }
        .padding(.vertical, 8)
    }
}

/// A rounded tile with a symbol, for headers.
struct HeaderTile: View {
    let icon: String
    let tint: Color

    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 18).fill(tint.gradient.opacity(0.18))
            Image(systemName: icon).font(.system(size: 34, weight: .medium)).foregroundStyle(tint)
        }
        .frame(width: 92, height: 92)
        .accessibilityHidden(true)
    }
}

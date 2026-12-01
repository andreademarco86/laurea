import AppKit
import SwiftUI

/// The kinds of work, shown in the window's left column. The first four hold items, listed in the middle column;
/// the standards and calibration are single pages.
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
        case .standards: "Standards"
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

    /// The Standards page, for this kind of work.
    var standardsSubtitle: String {
        switch self {
        case .papers: "How papers are reviewed, in plain words"
        case .supervision: "How drafts get feedback, in plain words"
        case .coursework: "How coursework is marked, in plain words"
        default: "How dissertations are examined, in plain words"
        }
    }

    var standardsIntro: String {
        switch self {
        case .papers: "Describe how you want papers reviewed. Every future review follows your standards."
        case .supervision: "Describe the feedback you want students to get on their drafts. Every future draft follows your standards."
        case .coursework: "Describe how you want coursework marked. Every future marking run follows your standards."
        default: "Describe how you want dissertations examined and corrections checked. Every future examination follows your standards."
        }
    }

    var standardsPrompt: String {
        switch self {
        case .papers: "Describe a change, or ask how papers are reviewed…"
        case .supervision: "Describe a change, or ask how drafts get feedback…"
        case .coursework: "Describe a change, or ask how coursework is marked…"
        default: "Describe a change, or ask how dissertations are examined…"
        }
    }

    var standardsSuggestions: [String] {
        switch self {
        case .papers: [
            "Always ask whether the code and data will be released, and say what is missing.",
            "Be gentler with writing problems in papers by authors writing in a second language.",
            "How do you decide between minor and major revision?",
        ]
        case .supervision: [
            "For BSc students, keep the priorities to three and explain each in simple terms.",
            "Always comment on whether the research questions are answerable in the time left.",
            "How does feedback on a proposal differ from feedback on a full draft?",
        ]
        case .coursework: [
            "Don't mark down for code style unless the brief asks for it.",
            "In the feedback, always name one specific thing the student did well.",
            "How do you decide a mark when the report and the code disagree?",
        ]
        default: [
            "Be stricter about reproducibility: penalise missing code or data release in (c) and (d).",
            "Add a house rule: always ask one viva question about ethics and data protection.",
            "How is a PhD thesis marked differently from an MSc dissertation?",
            "What is checked in astronomy and physics theses?",
        ]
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
        // Two lists share the selection: the kinds of work at the top, and the examiner's own pages pinned at the
        // bottom, above the engine status. Each highlights only its own rows.
        let work = Binding<Library?>(get: { model.library.hasItems ? model.library : nil },
                                     set: { if let l = $0 { model.requestLibrary(l) } })
        let pages = Binding<Library?>(get: { model.library.hasItems ? nil : model.library },
                                      set: { if let l = $0 { model.requestLibrary(l) } })
        List(selection: work) {
            ForEach(Library.collections) { lib in
                Label(lib.title, systemImage: lib.icon)
                    .badge(model.count(lib))
                    .tag(lib)
            }
        }
        .listStyle(.sidebar)
        .safeAreaInset(edge: .bottom, spacing: 0) {
            VStack(spacing: 0) {
                List(selection: pages) {
                    ForEach(Library.pages) { lib in
                        Label(lib.title, systemImage: lib.icon).tag(lib)
                    }
                }
                .listStyle(.sidebar)
                .scrollDisabled(true)
                .frame(height: 74)
                VStack(spacing: 0) { Divider(); EngineStatusBar() }.background(.bar)
            }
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

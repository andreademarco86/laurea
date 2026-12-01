import AppKit
import PDFKit
import SwiftUI

struct ContentView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        @Bindable var model = model
        NavigationSplitView {
            SidebarView()
                .navigationSplitViewColumnWidth(min: 230, ideal: 270, max: 360)
        } detail: {
            DetailView()
                .inspector(isPresented: $model.showPDF) {
                    PDFInspector()
                        .inspectorColumnWidth(min: 360, ideal: 520, max: 900)
                }
        }
        .dropDestination(for: URL.self) { urls, _ in
            let pdfs = urls.filter { $0.pathExtension.lowercased() == "pdf" }
            if !pdfs.isEmpty { model.dropped(pdfs) }
            return !pdfs.isEmpty
        }
        .confirmationDialog(model.pendingImports.count == 1 ? "What is this PDF?" : "What are these \(model.pendingImports.count) PDFs?",
                            isPresented: $model.showImportChoice) {
            Button("Dissertations to Examine") { model.importPending(.examination) }
            Button("Papers to Review") { model.importPending(.review) }
            Button("Drafts for Feedback") { model.importPending(.supervision) }
            Button("Cancel", role: .cancel) { model.pendingImports = [] }
        } message: {
            Text("Dissertations get an examiner's report with marks. Papers get a review for a journal or conference. Drafts get a supervisor's feedback for the next draft.")
        }
        .alert(model.isCoursework ? "Save changes to the marks?" : "Save changes to the \(model.documentNoun)?", isPresented: $model.showDiscardAlert) {
            Button("Save") { Task { await model.confirmDiscard(save: true) } }
            Button("Don't Save", role: .destructive) { Task { await model.confirmDiscard(save: false) } }
            Button("Cancel", role: .cancel) { model.pendingSelection = nil }
        } message: {
            Text("Your changes will be lost if you don't save them.")
        }
        .alert("Something went wrong", isPresented: Binding(get: { model.errorMessage != nil }, set: { if !$0 { model.errorMessage = nil } })) {
            Button("OK", role: .cancel) {}
        } message: {
            Text(model.errorMessage ?? "")
        }
        .confirmationDialog("Move “\(model.deleteTargetName)” to the Trash?", isPresented: $model.showDeleteConfirm) {
            Button("Move to Trash", role: .destructive) { Task { await model.deleteSelected() } }
        } message: {
            Text("Its PDF, report or review and working notes are moved to the Trash, and it is removed from your calibration. You can restore the files from the Trash.")
        }
        .sheet(isPresented: $model.showRevise) { ReviseSheet() }
        .sheet(isPresented: $model.showNewCoursework) { NewCourseworkSheet() }
        .confirmationDialog("Move this coursework to the Trash?", isPresented: $model.showDeleteCoursework) {
            Button("Move to Trash", role: .destructive) { Task { await model.deleteCoursework() } }
        } message: {
            Text("Its brief, rubric, submissions, marks and exports are moved to the Trash. You can restore them from the Trash.")
        }
        .sheet(isPresented: $model.showSetup) { SetupView().environment(model) }
    }
}

// MARK: - Sidebar

struct SidebarView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        let selection = Binding<SidebarItem?>(get: { model.selection }, set: { model.requestSelection($0) })
        List(selection: selection) {
            Section {
                Label("Examining Standards", systemImage: "text.book.closed")
                    .tag(SidebarItem.skill)
                Label("Calibration", systemImage: "dial.medium")
                    .tag(SidebarItem.calibration)
            }
            let dissertations = model.filteredExams.filter(\.isDissertation)
            let reviews = model.filteredExams.filter(\.isReview)
            let drafts = model.filteredExams.filter(\.isSupervision)
            if !dissertations.isEmpty || (reviews.isEmpty && drafts.isEmpty) {
                // One group per dissertation: its examination, then the corrections checks that followed.
                let groups = Dictionary(grouping: dissertations) { $0.series ?? $0.id }.values
                    .map { $0.sorted { $0.roundNumber < $1.roundNumber } }
                    .sorted { $0[0].created > $1[0].created }
                Section("Examinations") {
                    ForEach(groups, id: \.[0].id) { versions in
                        row(versions[0])
                        ForEach(versions.dropFirst()) { later in versionRow(later) }
                    }
                }
            }
            if !reviews.isEmpty {
                // One group per paper: the newest round, then its earlier rounds beneath it.
                let papers = Dictionary(grouping: reviews) { $0.series ?? $0.id }.values
                    .map { $0.sorted { $0.roundNumber > $1.roundNumber } }
                    .sorted { $0[0].created > $1[0].created }
                Section("Paper Reviews") {
                    ForEach(papers, id: \.[0].id) { rounds in
                        row(rounds[0])
                        ForEach(rounds.dropFirst()) { earlier in versionRow(earlier) }
                    }
                }
            }
            let courseworks = model.filteredCourseworks
            if !courseworks.isEmpty {
                Section("Coursework") {
                    ForEach(courseworks) { c in
                        CourseworkRow(coursework: c)
                            .tag(SidebarItem.coursework(c.id))
                            .contextMenu {
                                Button("Move to Trash…", role: .destructive) { model.confirmDeleteCoursework(c.id) }
                                    .disabled(c.state == "running")
                            }
                    }
                }
            }
            if !drafts.isEmpty {
                // One group per piece of work: the newest draft, then the earlier drafts beneath it.
                let works = Dictionary(grouping: drafts) { $0.series ?? $0.id }.values
                    .map { $0.sorted { $0.roundNumber > $1.roundNumber } }
                    .sorted { $0[0].created > $1[0].created }
                Section("Supervision") {
                    ForEach(works, id: \.[0].id) { versions in
                        row(versions[0])
                        ForEach(versions.dropFirst()) { earlier in versionRow(earlier) }
                    }
                }
            }
        }
        .listStyle(.sidebar)
        .onDeleteCommand { if model.isCoursework { model.confirmDeleteCoursework() } else { model.confirmDelete() } }
        .searchable(text: Binding(get: { model.search }, set: { model.search = $0 }), placement: .sidebar, prompt: "Search")
        .safeAreaInset(edge: .bottom, spacing: 0) {
            VStack(spacing: 0) { Divider(); EngineStatusBar() }.background(.bar)
        }
        .overlay {
            if model.engineReady && model.exams.isEmpty && model.courseworks.isEmpty {
                ContentUnavailableView {
                    Label("Nothing Here Yet", systemImage: "doc.text.magnifyingglass")
                } description: {
                    Text("Drag a dissertation or paper PDF here, or click the Add button.")
                }
            }
        }
        .toolbar {
            ToolbarItem {
                Menu {
                    Button("New Examination…") { model.chooseAndImport() }
                    Button("New Paper Review…") { model.chooseAndImport(.review) }
                    Button("New Draft Feedback…") { model.chooseAndImport(.supervision) }
                    Button("New Coursework Marking…") { model.startNewCoursework() }
                } label: {
                    Label("New", systemImage: "plus")
                } primaryAction: {
                    model.chooseAndImport()
                }
                .menuIndicator(.hidden)
                .help("Add a dissertation to examine (⌘N); hold for a paper to review (⇧⌘N) or a draft for feedback (⇧⌘D)")
                .disabled(!model.engineReady)
            }
        }
    }

    /// A later or earlier version beneath its main row: a review round, a corrections check or a draft.
    private func versionRow(_ exam: ExamSummary) -> some View {
        EarlierRoundRow(exam: exam)
            .tag(SidebarItem.exam(exam.id))
            .contextMenu {
                Button("Move to Trash…", role: .destructive) { model.confirmDelete(exam.id) }
                    .disabled(exam.state == "running")
            }
    }

    private func row(_ exam: ExamSummary) -> some View {
        ExamRow(exam: exam)
            .tag(SidebarItem.exam(exam.id))
            .contextMenu {
                Button("Show in Finder") {
                    NSWorkspace.shared.activateFileViewerSelecting([model.backend.examsDir.appendingPathComponent(exam.id)])
                }
                Divider()
                Button("Move to Trash…", role: .destructive) { model.confirmDelete(exam.id) }
                    .disabled(exam.state == "running")
            }
    }
}

struct ExamRow: View {
    let exam: ExamSummary
    @Environment(\.backgroundProminence) private var prominence

    var body: some View {
        // On the selected (accent-coloured) row, secondary text is plain white at reduced opacity.
        let secondary = prominence == .increased ? AnyShapeStyle(Color.white.opacity(0.85)) : AnyShapeStyle(.secondary)
        VStack(alignment: .leading, spacing: 2) {
            Text(exam.displayName).font(.headline).lineLimit(exam.isReview ? 2 : 1)
            if exam.isReview {
                if let v = exam.venue, exam.state != "new" {
                    Text(v).font(.subheadline).foregroundStyle(secondary).lineLimit(1)
                }
            } else if exam.isCorrections {
                Text("Corrections check").font(.subheadline).foregroundStyle(secondary).lineLimit(1)
            } else if !exam.title.isEmpty {
                Text(exam.title).font(.subheadline).foregroundStyle(secondary).lineLimit(2)
            }
            if exam.state == "running" {
                SidebarProgress(exam: exam)
            }
            HStack(spacing: 6) {
                StatusBadge(state: exam.state, running: exam.runningText)
                if exam.isReview {
                    if exam.roundNumber > 1 { RoundCapsule(round: exam.roundNumber) }
                    Spacer()
                    if let r = exam.recommendation, !r.isEmpty {
                        ToneCapsule(text: r, tone: exam.tone)
                    }
                } else if exam.isCorrections {
                    Spacer()
                    if let o = exam.outcome, !o.isEmpty { OutcomeCapsule(outcome: o) }
                } else if exam.isSupervision {
                    RoundCapsule(round: exam.roundNumber, label: "Draft \(exam.roundNumber)")
                    if let l = exam.level, let lv = Level(rawValue: l), exam.state != "new" { LevelCapsule(level: lv) }
                    Spacer()
                } else {
                    if let l = exam.level, let lv = Level(rawValue: l), exam.state != "new" {
                        LevelCapsule(level: lv)
                    }
                    Spacer()
                }
                if exam.kind == "examination", let t = exam.total {
                    Text(exam.viva.map { "\(Fmt.mark(t + $0))/100" } ?? "\(Fmt.mark(t))/\(exam.dissertation_max ?? 90)")
                        .font(.caption.monospacedDigit()).foregroundStyle(secondary)
                }
            }
        }
        .padding(.vertical, 3)
    }
}

/// An earlier round of a paper, shown compactly beneath its newest round.
struct EarlierRoundRow: View {
    let exam: ExamSummary
    @Environment(\.backgroundProminence) private var prominence

    var body: some View {
        HStack(spacing: 6) {
            Image(systemName: "arrow.turn.down.right").font(.caption2).foregroundStyle(.tertiary)
            Text(exam.versionLabel).font(.caption.weight(.medium))
            Spacer()
            if exam.state == "running" {
                ProgressView().controlSize(.mini).tint(prominence == .increased ? .white : nil)
            } else if exam.state != "done" {
                StatusBadge(state: exam.state, running: exam.runningText)
            }
            if let r = exam.recommendation, !r.isEmpty { ToneCapsule(text: r, tone: exam.tone) }
            if let o = exam.outcome, !o.isEmpty { OutcomeCapsule(outcome: o) }
        }
        .foregroundStyle(prominence == .increased ? AnyShapeStyle(Color.white) : AnyShapeStyle(.secondary))
        .padding(.leading, 10)
        .accessibilityLabel("\(exam.versionLabel) of \(exam.displayName)")
    }
}

struct RoundCapsule: View {
    let round: Int
    var label: String? = nil
    @Environment(\.backgroundProminence) private var prominence

    var body: some View {
        let selected = prominence == .increased
        Text(label ?? "Round \(round)")
            .font(.caption2.weight(.bold))
            .padding(.horizontal, 7).padding(.vertical, 2)
            .foregroundStyle(selected ? Color.white : Color.purple)
            .background(selected ? Color.black.opacity(0.18) : Color.purple.opacity(0.15), in: .capsule)
    }
}

/// Run progress in a sidebar row: the same stages as the main screen.
struct SidebarProgress: View {
    let exam: ExamSummary
    @Environment(\.backgroundProminence) private var prominence

    var body: some View {
        let selected = prominence == .increased
        VStack(alignment: .leading, spacing: 2) {
            if exam.run_kind == "revise" || exam.progress == nil {
                ProgressView().progressViewStyle(.linear).tint(selected ? .white : .accentColor)
            } else {
                // Drawn by hand so the bar stays visible on the accent-coloured selected row.
                let value = min(1, max(0.03, exam.progress ?? 0))
                GeometryReader { geo in
                    ZStack(alignment: .leading) {
                        Capsule().fill(selected ? Color.white.opacity(0.3) : Color.secondary.opacity(0.2))
                        Capsule().fill(selected ? Color.white : Color.accentColor)
                            .frame(width: geo.size.width * value)
                    }
                }
                .frame(height: 4)
                .animation(.easeInOut, value: exam.progress)
            }
            Text(exam.run_kind == "revise" ? "Revising…" : (exam.phase?.isEmpty == false ? "\(exam.phase!)…" : "Starting…"))
                .font(.caption2).foregroundStyle(selected ? AnyShapeStyle(Color.white.opacity(0.85)) : AnyShapeStyle(.secondary))
                .lineLimit(1)
        }
        .controlSize(.mini)
        .padding(.vertical, 2)
        .accessibilityElement(children: .combine)
        .accessibilityLabel("\(exam.runningText) progress \(Int((exam.progress ?? 0) * 100)) percent")
    }
}

/// A corrections check's outcome: accepted (green) or further corrections required (orange).
struct OutcomeCapsule: View {
    let outcome: String
    @Environment(\.backgroundProminence) private var prominence

    var body: some View {
        let accepted = outcome.lowercased().contains("accepted")
        ToneCapsule(text: accepted ? "Accepted" : "Further corrections", tone: accepted ? "accept" : "borderline")
            .help(outcome)
    }
}

struct StatusBadge: View {
    let state: String
    var running = "Examining"
    @Environment(\.backgroundProminence) private var prominence

    var body: some View {
        let (text, tint, icon): (String, Color, String) = switch state {
        case "running": (running, .accentColor, "hourglass")
        case "done": ("Ready", .green, "checkmark.circle.fill")
        case "error", "interrupted", "cancelled": ("Needs attention", .orange, "exclamationmark.triangle.fill")
        default: ("Not started", .secondary, "circle.dashed")
        }
        HStack(spacing: 4) {
            if state == "running" {
                ProgressView().controlSize(.mini).tint(prominence == .increased ? .white : nil)
            } else {
                Image(systemName: icon)
            }
            Text(text)
        }
        .font(.caption)
        // On a selected (prominent) row, coloured text is unreadable: use the selection's own foreground.
        .foregroundStyle(prominence == .increased ? Color.white : tint)
    }
}

// MARK: - Detail router

struct DetailView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        Group {
            if let err = model.engineError {
                ContentUnavailableView {
                    Label("The Examination Engine Could Not Start", systemImage: "exclamationmark.triangle")
                } description: {
                    Text(err)
                }
            } else if !model.engineReady {
                ProgressView("Starting…")
            } else {
                switch model.selection {
                case .calibration:
                    CalibrationView()
                case .skill:
                    SkillView()
                case .exam:
                    if let d = model.detail {
                        ExamView(detail: d)
                    } else {
                        ProgressView()
                    }
                case .coursework:
                    if let c = model.coursework {
                        CourseworkView(detail: c)
                            .toolbar { CourseworkToolbar(detail: c) }
                    } else {
                        ProgressView()
                    }
                case nil:
                    WelcomeView()
                }
            }
        }
    }
}

struct ExamView: View {
    @Environment(AppModel.self) private var model
    let detail: ExamDetail

    var body: some View {
        Group {
            if detail.state == "running" {
                RunningView(detail: detail)
            } else if detail.isReview {
                if model.reviewDraft == nil { ReviewStartView(detail: detail) } else { ReviewEditor() }
            } else if detail.isDocument {
                if model.docDraft == nil { DocStartView(detail: detail) } else { DocumentEditor() }
            } else if model.draft == nil {
                StartView(detail: detail)
            } else {
                ReportEditor()
            }
        }
        .navigationTitle(title)
        .navigationSubtitle(detail.isReview ? (detail.venue_form?.name ?? "")
                            : detail.isCorrections ? "Corrections check"
                            : detail.isSupervision ? (model.docDraft?.header["draft"] ?? "Feedback on a draft")
                            : (model.draft?.title ?? ""))
        .toolbar { ExamToolbar(detail: detail) }
    }

    private var title: String {
        let file = detail.status.original_name ?? detail.pdf
        if detail.isReview { return model.reviewDraft?.paper.isEmpty == false ? model.reviewDraft!.paper : file }
        if detail.isDocument {
            let student = model.docDraft?.header["student"] ?? detail.student
            return student.isEmpty ? file : student
        }
        return model.draft?.student.isEmpty == false ? model.draft!.student : file
    }
}

struct CourseworkToolbar: ToolbarContent {
    @Environment(AppModel.self) private var model
    let detail: CourseworkDetail

    var body: some ToolbarContent {
        ToolbarItemGroup(placement: .primaryAction) {
            Button { Task { await model.exportCoursework() } } label: { Label("Export Excel", systemImage: "square.and.arrow.up") }
                .help("Export the marks and feedback as an Excel file (⇧⌘E)")
                .disabled(detail.running || detail.students.count == detail.unmarked)
            Button { Task { await model.save() } } label: {
                if model.isSaving { ProgressView().controlSize(.small) } else { Label("Save", systemImage: "checkmark") }
            }
            .help("Save your mark and feedback edits (⌘S)")
            .disabled(!model.canSave)
            Button { model.revealCoursework() } label: { Label("Show in Finder", systemImage: "folder") }
                .help("Show this coursework's folder in Finder")
            if !detail.running {
                Button(role: .destructive) { model.confirmDeleteCoursework() } label: { Label("Move to Trash", systemImage: "trash") }
                    .help("Move this coursework to the Trash (⌘⌫)")
            }
        }
    }
}

struct ExamToolbar: ToolbarContent {
    @Environment(AppModel.self) private var model
    let detail: ExamDetail

    var body: some ToolbarContent {
        ToolbarItemGroup(placement: .primaryAction) {
            if model.hasDraft && detail.state != "running" {
                let noun = model.documentNoun
                let report = detail.kind == "examination" || detail.kind == nil
                Button { model.showRevise = true } label: { Label("Revise \(noun.capitalized)", systemImage: "pencil.line") }
                    .help("Describe a change to the \(noun) (⇧⌘R)")
                Button { Task { await model.exportWord() } } label: {
                    Label("Export \(noun.capitalized)", systemImage: "square.and.arrow.up")
                }
                .help(report ? model.exportBlocker ?? "Export the signed Word report with the viva and final marks (⇧⌘E)"
                             : detail.isCorrections ? "Export the signed corrections report as a Word document (⇧⌘E)"
                             : "Export the \(noun) as a Word document (⇧⌘E)")
                Button { Task { await model.save() } } label: {
                    if model.isSaving { ProgressView().controlSize(.small) } else { Label("Save", systemImage: "checkmark") }
                }
                .help("Save the \(noun) (⌘S)")
                .disabled(!model.canSave)
            }
            if detail.state != "running" {
                Button(role: .destructive) { model.confirmDelete() } label: { Label("Move to Trash", systemImage: "trash") }
                    .help(detail.isReview ? "Move this review to the Trash (⌘⌫)" : "Move this examination to the Trash (⌘⌫)")
            }
            Button { model.showPDF.toggle() } label: { Label("PDF", systemImage: "sidebar.trailing") }
                .help(detail.isReview ? "Show or hide the paper (⌥⌘P)" : "Show or hide the dissertation (⌥⌘P)")
        }
    }
}

// MARK: - Not started / error

struct StartView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.openSettings) private var openSettings
    let detail: ExamDetail

    var body: some View {
        @Bindable var model = model
        VStack(spacing: 18) {
            Image(systemName: "doc.text.magnifyingglass")
                .font(.system(size: 54, weight: .light))
                .foregroundStyle(.secondary)
            Text(detail.status.original_name ?? detail.pdf).font(.title2.weight(.semibold))
            if ["error", "interrupted", "cancelled"].contains(detail.state), let msg = detail.status.message, !msg.isEmpty {
                GroupBox {
                    ScrollView {
                        Text(msg).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading)
                    }
                    .frame(maxHeight: 180)
                } label: {
                    Label("The last run didn't finish", systemImage: "exclamationmark.triangle.fill").foregroundStyle(.orange)
                }
                .frame(maxWidth: 560)
            } else {
                Text("Laurea reads the whole dissertation, assesses the evidence against the marking criteria, and drafts an examiner’s report for you to review.")
                    .multilineTextAlignment(.center).foregroundStyle(.secondary).frame(maxWidth: 460)
            }
            Picker("Level", selection: $model.newLevel) {
                ForEach(Level.allCases) { Text($0.label).tag($0) }
            }
            .pickerStyle(.segmented)
            .frame(width: 240)
            .help("BSc, MSc or PhD: the expected standard and your calibration depend on the level")
            HStack(spacing: 10) {
                Button { Task { await model.examine() } } label: {
                    Text(detail.state == "new" ? "Examine \(model.newLevel.noun)" : "Run Again").frame(minWidth: 180)
                }
                .buttonStyle(.borderedProminent)
                .keyboardShortcut(.defaultAction)
                Button {
                    model.settingsTab = "marking"
                    openSettings()
                } label: {
                    Label("Marking Weights…", systemImage: "slider.horizontal.3")
                }
                .help("Change the marking weights, grading scale and summary length")
            }
            .controlSize(.large)
            let sc = detail.markingScheme
            Text("Marked out of \(sc.dissertationMax), viva out of \(sc.viva). An examination takes a while; you can keep working in Laurea meanwhile.")
                .font(.caption).foregroundStyle(.tertiary)
                .multilineTextAlignment(.center).frame(maxWidth: 460)
        }
        .padding(40)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

// MARK: - Running

struct RunningView: View {
    @Environment(AppModel.self) private var model
    let detail: ExamDetail

    var body: some View {
        let p = model.progress
        VStack(alignment: .leading, spacing: 16) {
            HStack(alignment: .center, spacing: 14) {
                Image(systemName: detail.status.run_kind == "revise" ? "pencil.line" : detail.isReview ? "doc.text.magnifyingglass" : "text.magnifyingglass")
                    .font(.system(size: 30, weight: .medium))
                    .foregroundStyle(.tint)
                    .symbolEffect(.pulse, options: .repeating)
                    .frame(width: 52, height: 52)
                    .background(Color.accentColor.opacity(0.12), in: .rect(cornerRadius: 12))
                VStack(alignment: .leading, spacing: 4) {
                    Text(detail.status.run_kind == "revise" ? "Revising the \(model.documentNoun.capitalized)"
                         : detail.isReview ? (detail.round > 1 ? "Reviewing the Revised Version" : "Reviewing the Paper")
                         : detail.isCorrections ? "Checking the Corrections"
                         : detail.isSupervision ? "Reading the Draft"
                         : "Examining the \(Level(rawValue: detail.status.level ?? "msc")?.noun ?? "Dissertation")")
                        .font(.title2.weight(.semibold))
                    Text(detail.status.original_name ?? detail.pdf).foregroundStyle(.secondary)
                }
                Spacer()
                Button("Stop", role: .destructive) { Task { await model.stopRun() } }
            }
            if detail.status.run_kind == "revise" {
                ProgressView().progressViewStyle(.linear)
                Text("Applying your request…").foregroundStyle(.secondary)
            } else {
                ProgressView(value: p?.fraction ?? 0.02)
                    .progressViewStyle(.linear)
                    .animation(.easeInOut, value: p?.fraction)
                HStack {
                    Text((p?.phases.first { $0.state == "current" }?.label).map { "\($0)…" } ?? "Starting…")
                    Spacer()
                    ElapsedText(start: p?.started ?? detail.status.started)
                }
                .font(.callout).foregroundStyle(.secondary)
                VStack(alignment: .leading, spacing: 10) {
                    ForEach(p?.phases ?? []) { ph in
                        HStack(spacing: 10) {
                            Group {
                                if ph.state == "current" {
                                    ProgressView().controlSize(.small)
                                } else {
                                    Image(systemName: ph.state == "done" ? "checkmark.circle.fill" : "circle")
                                        .foregroundStyle(ph.state == "done" ? Color.green : Color.secondary.opacity(0.5))
                                        .contentTransition(.symbolEffect(.replace))
                                }
                            }
                            .frame(width: 18)
                            .animation(.default, value: ph.state)
                            Text(ph.label)
                                .fontWeight(ph.state == "current" ? .semibold : .regular)
                                .foregroundStyle(ph.state == "pending" ? .secondary : .primary)
                        }
                    }
                }
                .padding(.top, 4)
            }
            Text("You can keep working in Laurea while this runs. You'll be notified when the \(model.documentNoun) is ready.")
                .font(.caption).foregroundStyle(.tertiary)
        }
        .padding(28)
        .frame(maxWidth: 580)
        .background(.regularMaterial, in: .rect(cornerRadius: 16))
        .overlay(RoundedRectangle(cornerRadius: 16).strokeBorder(.separator.opacity(0.5)))
        .shadow(color: .black.opacity(0.08), radius: 20, y: 8)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

struct ElapsedText: View {
    let start: String?

    var body: some View {
        TimelineView(.periodic(from: .now, by: 30)) { ctx in
            Text(label(now: ctx.date)).monospacedDigit()
        }
    }

    func label(now: Date) -> String {
        guard let start, let d = ISO8601DateFormatter.local.date(from: start) else { return "" }
        let m = max(0, Int(now.timeIntervalSince(d) / 60))
        return m < 1 ? "Just started" : "\(m) min"
    }
}

extension ISO8601DateFormatter {
    static let local: ISO8601DateFormatter = {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withFullDate, .withTime, .withColonSeparatorInTime, .withDashSeparatorInDate]
        f.timeZone = .current
        return f
    }()
}

// MARK: - Revise sheet

struct ReviseSheet: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        @Bindable var model = model
        VStack(alignment: .leading, spacing: 12) {
            Text("Revise the \(model.documentNoun.capitalized)").font(.headline)
            Text("Describe the change. The \(model.documentNoun) is revised and its references are re-checked.")
                .font(.callout).foregroundStyle(.secondary)
            TextEditor(text: $model.reviseText)
                .font(.body)
                .frame(minHeight: 120)
                .scrollContentBackground(.hidden)
                .padding(6)
                .background(.background, in: .rect(cornerRadius: 6))
                .overlay(RoundedRectangle(cornerRadius: 6).stroke(.separator))
            if model.dirty {
                Label("Save your own edits first, or they will be overwritten.", systemImage: "exclamationmark.triangle.fill")
                    .font(.caption).foregroundStyle(.orange)
            }
            HStack {
                Spacer()
                Button("Cancel", role: .cancel) { dismiss() }.keyboardShortcut(.cancelAction)
                Button("Revise") { dismiss(); Task { await model.revise() } }
                    .keyboardShortcut(.defaultAction)
                    .disabled(model.reviseText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || model.dirty)
            }
        }
        .padding(20)
        .frame(width: 520)
    }
}

// MARK: - PDF inspector

struct PDFInspector: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        VStack(spacing: 0) {
            if let url = model.pdfURL {
                PDFKitView(url: url, labels: model.detail?.page_labels ?? [], target: model.pdfTarget, currentLabel: Binding(get: { model.pdfCurrentLabel }, set: { model.pdfCurrentLabel = $0 }))
                PDFFooter(url: url)
            } else {
                ContentUnavailableView("No PDF", systemImage: "doc")
            }
        }
    }
}

private struct PDFFooter: View {
    @Environment(AppModel.self) private var model
    let url: URL

    var body: some View {
        HStack {
            Text(model.pdfCurrentLabel.isEmpty ? "" : "Page \(model.pdfCurrentLabel)")
                .font(.caption).foregroundStyle(.secondary)
            Spacer()
            Button("Open in Preview") { NSWorkspace.shared.open(url) }.buttonStyle(.link).font(.caption)
        }
        .padding(.horizontal, 10).padding(.vertical, 6)
    }
}

struct PDFKitView: NSViewRepresentable {
    let url: URL
    let labels: [String]
    let target: PDFTarget?
    @Binding var currentLabel: String

    func makeCoordinator() -> Coordinator { Coordinator(self) }

    func makeNSView(context: Context) -> PDFView {
        let v = PDFView()
        v.autoScales = true
        v.displayMode = .singlePageContinuous
        v.backgroundColor = .windowBackgroundColor
        context.coordinator.observe(v)
        return v
    }

    func updateNSView(_ v: PDFView, context: Context) {
        let coordinator = context.coordinator
        let labelsChanged = coordinator.parent.labels != labels
        coordinator.parent = self
        if coordinator.loadedURL != url {
            coordinator.loadedURL = url
            coordinator.clearMarks()
            v.document = PDFDocument(url: url)
            coordinator.scheduleLabelUpdate(for: v)
        } else if labelsChanged {
            coordinator.scheduleLabelUpdate(for: v)
        }
        if let t = target, t.token != coordinator.lastToken {
            coordinator.lastToken = t.token
            go(v, to: t, coordinator: coordinator)
        }
    }

    /// PDF page indices that carry a printed label, most plausible first. Labels guessed from page text can repeat
    /// (a contents page listing "36"), so a page whose neighbours continue the numbering comes first.
    private func pageIndices(for label: String, in doc: PDFDocument) -> [Int] {
        var found = labels.indices.filter { labels[$0].lowercased() == label }
        if found.isEmpty { found = (0..<doc.pageCount).filter { doc.page(at: $0)?.label?.lowercased() == label } }
        guard let n = Int(label) else { return found }
        func consistent(_ i: Int) -> Bool {
            (i > 0 && labels.indices.contains(i - 1) && Int(labels[i - 1]) == n - 1)
                || (labels.indices.contains(i + 1) && Int(labels[i + 1]) == n + 1)
        }
        return found.filter(consistent) + found.filter { !consistent($0) }
    }

    private func go(_ v: PDFView, to target: PDFTarget, coordinator: Coordinator) {
        coordinator.clearMarks()
        guard let doc = v.document else { return }
        let label = target.reference.label
        var indices = target.reference.physical ? [] : pageIndices(for: label, in: doc)
        if indices.isEmpty, let n = Int(label), n >= 1, n <= doc.pageCount { indices = [n - 1] }
        guard let first = indices.first, let page = doc.page(at: first) else { return }
        // Exact anchors on the cited page (or another page with the same label); a quoted passage may also sit
        // on a neighbouring page when the citation is a page out.
        var search = indices
        for d in [1, -1, 2, -2] where (0..<doc.pageCount).contains(first + d) && !search.contains(first + d) { search.append(first + d) }
        for i in search {
            guard let p = doc.page(at: i) else { continue }
            let anchors = indices.contains(i) ? target.highlights
                : target.highlights.filter { $0.split(whereSeparator: \.isWhitespace).count >= 4 }
            if let selection = evidenceSelection(on: p, candidates: anchors) {
                coordinator.mark(selection, on: p, alpha: 0.5)
                v.go(to: selection)
                return
            }
        }
        if let selection = contextSelection(on: page, context: target.context) {
            coordinator.mark(selection, on: page, alpha: 0.3)  // best match, so a lighter highlight
            v.go(to: selection)
        } else {
            v.go(to: page)
        }
    }

    /// The sentence on the page that shares the most distinctive words with the comment; nil unless the match is clear.
    private func contextSelection(on page: PDFPage, context: String) -> PDFSelection? {
        guard !context.isEmpty, let text = page.string else { return nil }
        let stop: Set<String> = ["which", "their", "there", "these", "those", "would", "could", "should", "about", "between",
                                 "without", "within", "where", "while", "other", "after", "before", "because", "student",
                                 "dissertation", "thesis", "chapter", "section", "using", "based", "shows", "shown"]
        func words(_ s: String) -> Set<String> {
            Set(s.lowercased().split { !$0.isLetter && !$0.isNumber && $0 != "-" }
                .map(String.init).filter { $0.count >= 5 && !stop.contains($0) })
        }
        let wanted = words(context)
        guard wanted.count >= 3 else { return nil }
        let ns = text as NSString
        var best: (score: Int, range: NSRange)?
        var second = 0
        ns.enumerateSubstrings(in: NSRange(location: 0, length: ns.length), options: .bySentences) { sentence, range, _, _ in
            guard let sentence, sentence.count >= 25 else { return }
            let score = words(sentence).intersection(wanted).count
            if score > (best?.score ?? 0) { second = best?.score ?? 0; best = (score, range) }
            else if score > second { second = score }
        }
        guard let best, best.score >= 3, best.score > second else { return nil }
        return page.selection(for: best.range)
    }

    private func evidenceSelection(on page: PDFPage, candidates: [String]) -> PDFSelection? {
        guard !candidates.isEmpty, let text = page.string else { return nil }
        let pageRange = NSRange(text.startIndex..., in: text)
        for candidate in candidates {
            let parts = candidate.split(whereSeparator: \.isWhitespace)
            guard parts.count >= 2 else { continue }
            let words = parts.map { NSRegularExpression.escapedPattern(for: String($0)) }.joined(separator: #"\s+"#)
            // Check this page only and avoid highlighting a repeated label or a substring of a longer identifier.
            let pattern = #"(?<![\p{L}\p{N}])"# + words + #"(?![\p{L}\p{N}]|[.\-]\p{N})"#
            guard let regex = try? NSRegularExpression(pattern: pattern, options: .caseInsensitive) else { continue }
            let matches = regex.matches(in: text, range: pageRange)
            if matches.count == 1, let match = matches.first, let selection = page.selection(for: match.range) {
                return selection
            }
        }
        return nil
    }

    final class Coordinator: NSObject {
        var parent: PDFKitView
        var lastToken: UUID?
        var loadedURL: URL?
        /// Temporary highlight annotations, drawn as part of the page; never saved (the document is not written).
        private var marks: [(page: PDFPage, annotation: PDFAnnotation)] = []

        func mark(_ selection: PDFSelection, on page: PDFPage, alpha: CGFloat) {
            for line in selection.selectionsByLine() {
                let bounds = line.bounds(for: page)
                guard !bounds.isEmpty else { continue }
                let annotation = PDFAnnotation(bounds: bounds.insetBy(dx: -1, dy: -1), forType: .highlight, withProperties: nil)
                annotation.color = NSColor.systemYellow.withAlphaComponent(alpha)
                page.addAnnotation(annotation)
                marks.append((page, annotation))
            }
        }

        func clearMarks() {
            for m in marks { m.page.removeAnnotation(m.annotation) }
            marks = []
        }
        private var observer: NSObjectProtocol?
        private var labelUpdatePending = false

        init(_ p: PDFKitView) { parent = p }

        deinit {
            if let observer { NotificationCenter.default.removeObserver(observer) }
        }

        func observe(_ view: PDFView) {
            observer = NotificationCenter.default.addObserver(forName: .PDFViewPageChanged, object: view, queue: .main) {
                [weak self, weak view] _ in
                if let view { self?.scheduleLabelUpdate(for: view) }
            }
        }

        func scheduleLabelUpdate(for view: PDFView) {
            guard !labelUpdatePending else { return }
            labelUpdatePending = true
            DispatchQueue.main.async { [weak self, weak view] in
                guard let self else { return }
                self.labelUpdatePending = false
                guard let view, let page = view.currentPage, let doc = view.document else { return }
                let index = doc.index(for: page)
                let labels = self.parent.labels
                let label = labels.indices.contains(index) && !labels[index].isEmpty ? labels[index] : (page.label ?? "\(index + 1)")
                if label != self.parent.currentLabel { self.parent.currentLabel = label }
            }
        }
    }
}

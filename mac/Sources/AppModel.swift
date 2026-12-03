import AppKit
import Observation
import SwiftUI
import UniformTypeIdentifiers

enum SidebarItem: Hashable {
    case skill
    case calibration
    case exam(String)
    case coursework(String)
}

struct PDFTarget: Equatable {
    let reference: PageReference
    let highlights: [String]
    /// The comment the page was opened from; used to find the best-matching passage when no exact anchor exists.
    var context: String = ""
    let token = UUID()
}

struct Banner: Equatable {
    enum Kind { case success, warning, failure }
    let kind: Kind
    let text: String
}

@Observable
@MainActor
final class AppModel {
    static let shared = AppModel()
    static var current: AppModel? { shared }
    var settingsSaveTask: Task<Void, Never>?
    var pdfCurrentLabel = ""

    // Engine
    var engineReady = false
    var engineError: String?

    // Sidebar
    var exams: [ExamSummary] = []
    var search = ""
    var saveCount = 0
    var filteredExams: [ExamSummary] {
        let q = search.trimmingCharacters(in: .whitespaces).lowercased()
        guard !q.isEmpty else { return exams }
        return exams.filter { ($0.student + " " + $0.title + " " + $0.pdf).lowercased().contains(q) }
    }
    var selection: SidebarItem?
    var pendingSelection: SidebarItem??
    /// The kind of work shown in the window's left column, and the item last open in each.
    var library: Library = .dissertations
    var pendingLibrary: Library?
    @ObservationIgnored var lastSelection: [Library: SidebarItem] = [:]
    /// The New… window (⌘N).
    var showNewItem = false
    var showDiscardAlert = false

    // Selected examination
    var detail: ExamDetail?
    var draft: ReportDraft? { didSet { draftRevision &+= 1 } }
    /// The selected paper review's editable draft (nil for examinations).
    var reviewDraft: ReviewDraft? { didSet { draftRevision &+= 1 } }
    /// The selected corrections check's or supervision feedback's editable draft.
    var docDraft: DocDraft? { didSet { draftRevision &+= 1 } }
    var isReview: Bool { detail?.isReview ?? false }
    var isDocument: Bool { detail?.isDocument ?? false }
    var hasDraft: Bool { draft != nil || reviewDraft != nil || docDraft != nil }
    /// What the selected work's text is called, for menus and messages.
    var documentNoun: String {
        guard let d = detail else { return "report" }
        if d.isReview { return "review" }
        if d.isCorrections { return "corrections report" }
        if d.isSupervision { return "feedback" }
        return "report"
    }
    /// Bumped on every change to the draft, so a finishing save can tell whether newer edits exist.
    @ObservationIgnored private(set) var draftRevision = 0

    // MARK: Text editing buffers
    // Typing goes into a small per-field buffer, so a keystroke redraws only that field instead of the whole
    // report. The draft is updated when typing pauses, and before anything reads it (save, export, revise, switch).
    @ObservationIgnored var buffers: [String: EditBuffer] = [:]
    @ObservationIgnored private var commitTask: Task<Void, Never>?

    func buffer(_ key: String, _ binding: Binding<String>) -> EditBuffer {
        if let b = buffers[key] { return b }
        let b = EditBuffer(text: binding.wrappedValue) { binding.wrappedValue = $0 }
        buffers[key] = b
        return b
    }

    /// A binding into one part of the draft, for sections that redraw only when their own content changes.
    func draftBinding<T>(_ path: WritableKeyPath<ReportDraft, T>) -> Binding<T> {
        Binding(get: { [unowned self] in (self.draft ?? ReportDraft())[keyPath: path] },
                set: { [unowned self] value in
                    guard self.draft != nil else { return }
                    self.draft![keyPath: path] = value
                    self.dirty = true
                })
    }

    /// A binding into one part of the review draft.
    func reviewBinding<T>(_ path: WritableKeyPath<ReviewDraft, T>) -> Binding<T> {
        Binding(get: { [unowned self] in (self.reviewDraft ?? ReviewDraft())[keyPath: path] },
                set: { [unowned self] value in
                    guard self.reviewDraft != nil else { return }
                    self.reviewDraft![keyPath: path] = value
                    self.dirty = true
                })
    }

    /// A header row of the document draft.
    func docHeader(_ key: String) -> Binding<String> {
        Binding(get: { [unowned self] in self.docDraft?.header[key] ?? "" },
                set: { [unowned self] value in
                    guard self.docDraft != nil else { return }
                    self.docDraft!.header[key] = value
                    self.dirty = true
                })
    }

    /// A free-text section of the document draft.
    func docText(_ key: String) -> Binding<String> {
        Binding(get: { [unowned self] in self.docDraft?.texts[key] ?? "" },
                set: { [unowned self] value in
                    guard self.docDraft != nil else { return }
                    self.docDraft!.texts[key] = value
                    self.dirty = true
                })
    }

    /// A list section of the document draft.
    func docItems(_ key: String) -> Binding<[TextItem]> {
        Binding(get: { [unowned self] in self.docDraft?.items[key] ?? [] },
                set: { [unowned self] value in
                    guard self.docDraft != nil else { return }
                    self.docDraft!.items[key] = value
                    self.dirty = true
                })
    }

    var docDate: Binding<String> {
        Binding(get: { [unowned self] in self.docDraft?.date ?? "" },
                set: { [unowned self] value in
                    guard self.docDraft != nil else { return }
                    self.docDraft!.date = value
                    self.dirty = true
                })
    }

    /// Strengths or weaknesses of criterion `index`, safe while the draft is being replaced.
    func criterionItems(_ index: Int, strengths: Bool) -> Binding<[TextItem]> {
        Binding(get: { [unowned self] in
                    guard let d = self.draft, d.criteria.indices.contains(index) else { return [] }
                    return strengths ? d.criteria[index].strengths : d.criteria[index].weaknesses
                },
                set: { [unowned self] items in
                    guard self.draft?.criteria.indices.contains(index) == true else { return }
                    if strengths { self.draft!.criteria[index].strengths = items } else { self.draft!.criteria[index].weaknesses = items }
                    self.dirty = true
                })
    }

    func edited(_ b: EditBuffer) {
        b.pending = true
        draftRevision &+= 1
        if !dirty { dirty = true }
        commitTask?.cancel()
        commitTask = Task { [weak self] in
            try? await Task.sleep(for: .milliseconds(600))
            guard !Task.isCancelled else { return }
            self?.commitEdits()
        }
    }

    /// Write any buffered typing into the draft.
    func commitEdits() {
        commitTask?.cancel()
        commitTask = nil
        for b in buffers.values where b.pending {
            b.pending = false
            b.commit(b.text)
        }
    }

    func resetBuffers() {
        commitTask?.cancel()
        commitTask = nil
        buffers = [:]
    }
    var dirty = false
    var note = "" { didSet { draftRevision &+= 1 } }
    var banner: Banner?
    var progress: ProgressInfo?
    var isSaving = false
    var newLevel: Level = .msc
    /// Supervision: what the draft is, and what the supervisor wants the feedback to focus on.
    var newDraftType: DraftType = .chapter
    var newFocus = ""
    /// Paper reviews: the venue list and the venue chosen for a new review.
    var venues: [Venue] = []
    var newVenueID = ""
    var newVenue: Venue? { venues.first { $0.id == newVenueID } }
    /// PDFs dropped on the window, waiting for the examiner to say whether they are dissertations or papers.
    var pendingImports: [URL] = []
    var showImportChoice = false

    /// The authors' response to the previous review, the candidate's list of corrections, or the student's notes.
    var showResponsePaste = false
    var responseDraft = ""

    // Panels and sheets
    var showPDF = false
    var pdfTarget: PDFTarget?
    /// Where the open PDF's sections, figures and tables are, read in the background when an item opens.
    var pdfIndex: PDFIndex?
    @ObservationIgnored var pdfIndexURL: URL?
    var showRevise = false
    var reviseText = ""
    var showDeleteConfirm = false
    var deleteTargetID: String?

    /// Ask before moving an examination (default: the selected one) to the Trash.
    func confirmDelete(_ id: String? = nil) {
        guard let target = id ?? selectedExamID else { return }
        if exams.first(where: { $0.id == target })?.state == "running" {
            errorMessage = "Stop this examination before moving it to the Trash."
            return
        }
        deleteTargetID = target
        showDeleteConfirm = true
    }

    var deleteTargetName: String {
        guard let id = deleteTargetID, let e = exams.first(where: { $0.id == id }) else { return "this examination" }
        return e.displayName
    }
    var errorMessage: String?

    // Settings
    var settings = SettingsInfo()

    var pollTask: Task<Void, Never>?
    private var listTask: Task<Void, Never>?
    let backend = Backend.shared

    // The areas with their own state. Each keeps a reference back here for selection, saving and messages.
    @ObservationIgnored lazy var marking = CourseworkStore(app: self)
    @ObservationIgnored lazy var engine = EngineStore(app: self)
    @ObservationIgnored lazy var standards = StandardsStore(app: self)
    @ObservationIgnored lazy var calibration = CalibrationStore(app: self)
    @ObservationIgnored lazy var roast = RoastStore(app: self)

    init() {}

    // MARK: Lifecycle

    func boot() async {
        do {
            try await backend.start()
            engineReady = true
            roast.installTrigger()
            SystemIntegration.requestNotifications()
            await loadSettings()
            await loadVenues()
            Task { await checkSetupNeeded() }
            await refreshList()
            await marking.refresh()
            Snapshot.runIfRequested(self)
            listTask = Task { [weak self] in
                while !Task.isCancelled {
                    try? await Task.sleep(for: .seconds(5))
                    if let self, self.anyRunning { await self.refreshList() }
                    if let self, self.marking.list.contains(where: { $0.state == "running" }) { await self.marking.refresh() }
                }
            }
        } catch {
            engineError = error.localizedDescription
        }
    }

    var anyRunning: Bool { exams.contains { $0.state == "running" } }
    var selectedExamID: String? { if case .exam(let id) = selection { return id } else { return nil } }
    var isCoursework: Bool { if case .coursework = selection { return true } else { return false } }

    // MARK: Sidebar

    func refreshList() async {
        guard engineReady, let list: [ExamSummary] = try? await backend.get("/api/exams") else { return }
        let before = Dictionary(uniqueKeysWithValues: exams.map { ($0.id, $0.state) })
        for e in list where before[e.id] == "running" && e.state != "running" { SystemIntegration.notifyReady(e) }
        if list != exams { exams = list }
        // keep the main screen in step with the sidebar (e.g. a run that started or finished elsewhere)
        if let id = selectedExamID, let d = detail, let e = list.first(where: { $0.id == id }), e.state != d.state, !dirty {
            await load(id, keepBanner: true)
            if e.state == "running" { startPolling(id) }
        }
        SystemIntegration.updateDockBadge(running: list.filter { $0.state == "running" }.count)
    }

    /// Called by the sidebar's selection binding; asks before throwing away edits.
    func requestSelection(_ item: SidebarItem?) {
        guard item != selection else { return }
        if dirty {
            pendingSelection = .some(item)
            showDiscardAlert = true
            return
        }
        Task { await select(item) }
    }

    func confirmDiscard(save: Bool) async {
        commitEdits()
        if save { await self.save(); if dirty { return } }
        dirty = false
        if let lib = pendingLibrary { library = lib }
        pendingLibrary = nil
        if case .some(let item) = pendingSelection { await select(item) }
        pendingSelection = nil
    }

    /// Called by the left column; asks before throwing away edits, then opens the item last open there.
    func requestLibrary(_ lib: Library) {
        guard lib != library else { return }
        if lib == .standards && library.hasItems { standards.scope = library }  // teach the kind of work you were in
        let target: SidebarItem? = lib == .standards ? .skill : lib == .calibration ? .calibration : lastSelection[lib]
        if dirty {
            pendingLibrary = lib
            pendingSelection = .some(target)
            showDiscardAlert = true
            return
        }
        library = lib
        Task { await select(target) }
    }

    /// How many pieces of work a library holds (a paper's rounds or a dissertation's checks count once).
    func count(_ lib: Library) -> Int {
        switch lib {
        case .coursework: return marking.filtered.count
        case .dissertations, .papers, .supervision:
            return Set(filteredExams.filter { Library(exam: $0) == lib }.map { $0.series ?? $0.id }).count
        default: return 0
        }
    }

    /// Starts a new piece of work of this kind: chooses PDFs, or opens the new-assignment sheet.
    func newItem(in lib: Library) {
        if lib == .coursework { marking.startNew() } else if let kind = lib.importKind { chooseAndImport(kind) }
    }

    /// The library an item belongs to.
    func library(of item: SidebarItem) -> Library? {
        switch item {
        case .skill: return .standards
        case .calibration: return .calibration
        case .coursework: return .coursework
        case .exam(let id): return exams.first { $0.id == id }.map(Library.init(exam:))
        }
    }

    /// Opens Standards for a kind of work: the one shown, unless another is given.
    func openStandards(for lib: Library? = nil) {
        standards.scope = lib ?? (library.hasItems ? library : standards.scope)
        requestLibrary(.standards)
    }

    /// Move the selected item (examination, review, draft or coursework) to the Trash, after asking.
    func confirmDeleteSelected() {
        if isCoursework { marking.confirmDelete() } else { confirmDelete() }
    }

    func select(_ item: SidebarItem?) async {
        resetBuffers()
        selection = item
        if let item, let lib = library(of: item) {
            library = lib
            if lib.hasItems { lastSelection[lib] = item }
        }
        pollTask?.cancel()
        marking.reset()
        detail = nil; draft = nil; reviewDraft = nil; docDraft = nil; dirty = false; banner = nil; progress = nil
        showPDF = false
        pdfTarget = nil
        pdfCurrentLabel = ""
        switch item {
        case .exam(let id): await load(id)
        case .coursework(let id): await marking.load(id)
        case .calibration: await calibration.load()
        case .skill: await standards.loadChat(); await standards.loadHistory()
        case nil: break
        }
    }

    /// `ifRevision`: apply the fetched report only if the draft has not changed since then (no edit is overwritten).
    func load(_ id: String, keepBanner: Bool = false, ifRevision: Int? = nil) async {
        do {
            let d: ExamDetail = try await backend.get("/api/exams/\(id)")
            guard selectedExamID == id else { return }
            if let r = ifRevision, draftRevision != r { return }
            detail = d
            indexPDF()
            resetBuffers()
            if d.isReview {
                draft = nil; docDraft = nil
                reviewDraft = d.review.map(ReviewDraft.init)
                note = d.paper_calibration?.note ?? ""
                if let v = d.status.venue ?? settings.venue, venues.contains(where: { $0.id == v }) { newVenueID = v }
            } else if d.isDocument {
                draft = nil; reviewDraft = nil
                if let doc = d.document, let spec = d.doc_spec { docDraft = DocDraft(doc, spec: spec) } else { docDraft = nil }
                note = ""
                newDraftType = DraftType(rawValue: d.status.draft_type ?? "") ?? .chapter
                newFocus = d.status.focus ?? ""
            } else {
                reviewDraft = nil; docDraft = nil
                draft = d.report.map { ReportDraft($0, scheme: d.markingScheme) }
                note = d.calibration?.note ?? ""
            }
            dateOptOut = d.status.date_opt_out ?? false
            dirty = false
            if !keepBanner { banner = nil }
            if let l = d.status.level, let lv = Level(rawValue: l) { newLevel = lv }
            if d.state == "running" { startPolling(id) }
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    // MARK: Report editor view state (lives here: the app builds without the SwiftUI macro plugin)

    var vivaExpanded = true
    var summaryExpanded = true
    var criteriaExpanded = true
    /// The Settings tab to show: "general", "marking" or "engine".
    var settingsTab = "general"
    var correctionsExpanded = true
    var previousExpanded = true

    /// The standards in use: taught ones in the data folder, else the app's own.
    var standardsURL: URL? { settings.skill_path.map { URL(fileURLWithPath: $0) } }

    /// The examiner turned the declaration date off for this examination: export must not add one.
    var dateOptOut = false

    // MARK: Setup Assistant and signature

    var showSetup = false
    var setupStep = 0
    var signatureVersion = 0
    var signatureDropping = false

    var setupCompletedBefore: Bool { UserDefaults.standard.bool(forKey: "setupComplete") }
    var hasSignature: Bool { _ = signatureVersion; return FileManager.default.fileExists(atPath: backend.signatureURL.path) }
    var signatureImage: NSImage? { _ = signatureVersion; return NSImage(contentsOf: backend.signatureURL) }

    func openSetup() {
        setupStep = 0
        showSetup = true
        Task { await engine.load() }
    }

    func completeSetup() {
        UserDefaults.standard.set(true, forKey: "setupComplete")
        showSetup = false
        setupStep = 0
    }

    /// Shown on first launch, or when the chosen engine is not ready to examine.
    func checkSetupNeeded() async {
        await engine.load()
        if ProcessInfo.processInfo.environment["DE_SNAPSHOT_DIR"] != nil { return }
        if !setupCompletedBefore || !engine.ready {
            setupStep = setupCompletedBefore ? 1 : 0
            showSetup = true
        }
    }

    func chooseSignature() {
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [.png, .jpeg, .tiff, .heic, .image]
        panel.message = "Choose an image of your signature (ideally on a white or transparent background)"
        panel.prompt = "Use Signature"
        if panel.runModal() == .OK, let url = panel.url { saveSignature(from: url) }
    }

    func saveSignature(from url: URL) {
        guard let img = NSImage(contentsOf: url), let tiff = img.tiffRepresentation,
              let rep = NSBitmapImageRep(data: tiff), let png = rep.representation(using: .png, properties: [:]) else {
            errorMessage = "That file isn't an image Laurea can read. Try a PNG or JPEG."
            return
        }
        do {
            try FileManager.default.createDirectory(at: backend.signatureURL.deletingLastPathComponent(), withIntermediateDirectories: true)
            try png.write(to: backend.signatureURL, options: .atomic)
            signatureVersion += 1
        } catch {
            errorMessage = "Couldn't save the signature: \(error.localizedDescription)"
        }
    }

    // MARK: Settings

    /// A second opinion from another signed-in engine on disputed marks and points.
    var secondOpinion: Binding<Bool> {
        Binding(get: { [unowned self] in self.settings.second_opinion ?? true },
                set: { [unowned self] on in
                    self.settings.second_opinion = on
                    Task {
                        do { self.settings = try await self.backend.send("PUT", "/api/settings", ["second_opinion": on]) }
                        catch { self.errorMessage = error.localizedDescription }
                    }
                })
    }

    func loadSettings() async {
        if let s: SettingsInfo = try? await backend.get("/api/settings") { settings = s }
    }

    func saveSettings() async {
        struct Body: Encodable { let examiner_name, institution: String; let marking_scheme: [String: Int]?; let summary_words: Int?
                                 let grading_scale: GradingScale? }
        let s = settings
        let scheme = s.marking_scheme.flatMap { Scheme.isValid($0) ? $0 : nil }
        let r: SettingsInfo? = try? await backend.send("PUT", "/api/settings",
            Body(examiner_name: s.examiner_name ?? "", institution: s.institution ?? "",
                 marking_scheme: scheme, summary_words: s.summary_words,
                 grading_scale: s.grading_scale.flatMap { $0.isValid ? $0 : nil }))
        if let r {
            // keep in-progress (not yet valid) weight and scale edits on screen
            let editing = settings.marking_scheme, editingScale = settings.grading_scale
            settings = r
            if let editing, !Scheme.isValid(editing) { settings.marking_scheme = editing }
            if let editingScale, !editingScale.isValid { settings.grading_scale = editingScale }
        }
    }
}

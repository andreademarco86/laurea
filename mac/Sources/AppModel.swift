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
    @ObservationIgnored private var buffers: [String: EditBuffer] = [:]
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

    private func resetBuffers() {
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

    // Panels and sheets
    var showPDF = false
    var pdfTarget: PDFTarget?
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

    // Skill chat
    var skillChat: SkillChat?
    var skillInput = ""
    var skillHistory: [SkillRevision] = []
    var skillSending = false
    private var skillPoll: Task<Void, Never>?

    // Calibration and settings
    var calibration: CalibrationInfo?
    var settings = SettingsInfo()

    private var pollTask: Task<Void, Never>?
    private var listTask: Task<Void, Never>?
    let backend = Backend.shared

    init() {}

    // MARK: Lifecycle

    func boot() async {
        do {
            try await backend.start()
            engineReady = true
            SystemIntegration.requestNotifications()
            await loadSettings()
            await loadVenues()
            Task { await checkSetupNeeded() }
            await refreshList()
            await refreshCourseworks()
            Snapshot.runIfRequested(self)
            listTask = Task { [weak self] in
                while !Task.isCancelled {
                    try? await Task.sleep(for: .seconds(5))
                    if let self, self.anyRunning { await self.refreshList() }
                    if let self, self.courseworks.contains(where: { $0.state == "running" }) { await self.refreshCourseworks() }
                }
            }
        } catch {
            engineError = error.localizedDescription
        }
    }

    var anyRunning: Bool { exams.contains { $0.state == "running" } }
    var selectedExamID: String? { if case .exam(let id) = selection { return id } else { return nil } }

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
        if case .some(let item) = pendingSelection { await select(item) }
        pendingSelection = nil
    }

    func select(_ item: SidebarItem?) async {
        resetBuffers()
        selection = item
        pollTask?.cancel()
        cwPoll?.cancel()
        coursework = nil; cwMarks = [:]; rubricDraft = []; rubricEdited = false
        detail = nil; draft = nil; reviewDraft = nil; docDraft = nil; dirty = false; banner = nil; progress = nil
        showPDF = false
        pdfTarget = nil
        pdfCurrentLabel = ""
        switch item {
        case .exam(let id): await load(id)
        case .coursework(let id): await loadCoursework(id)
        case .calibration: await loadCalibration()
        case .skill: await loadSkillChat(); await loadSkillHistory()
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

    // MARK: Import

    func chooseAndImport(_ kind: ImportKind = .examination) {
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [.pdf]
        panel.allowsMultipleSelection = true
        panel.message = kind.chooseMessage
        panel.prompt = "Add"
        if panel.runModal() == .OK {
            Task { for url in panel.urls { await importPDF(url, kind: kind) } }
        }
    }

    /// PDFs dropped on the window: ask whether they are dissertations or papers.
    func dropped(_ urls: [URL]) {
        pendingImports = urls
        showImportChoice = true
    }

    func importPending(_ kind: ImportKind) {
        let urls = pendingImports
        pendingImports = []
        Task { for url in urls { await importPDF(url, kind: kind) } }
    }

    func loadVenues() async {
        if let v: VenuesInfo = try? await backend.get("/api/venues") {
            venues = v.venues
            if newVenue == nil { newVenueID = settings.venue.flatMap { id in v.venues.first { $0.id == id }?.id } ?? v.venues.first?.id ?? "" }
        }
    }

    /// What adding the next version of the selected work is called: a paper's revised version, a dissertation's
    /// corrected version, or a student's next draft.
    var nextVersionLabel: String? {
        guard let d = detail else { return nil }
        if d.isReview { return "Add Revised Version…" }
        if d.isSupervision { return "Add Next Draft…" }
        if d.isCorrections || d.report != nil { return "Add Corrected Version…" }
        return nil
    }

    /// Adds the next version of the selected work (a revised paper, a corrected dissertation or a student's next
    /// draft) as the next round of the same series, then opens it.
    func addNextVersion() {
        guard let d = detail, nextVersionLabel != nil, let latest = d.latestRound?.id ?? selectedExamID else { return }
        let kind: ImportKind = d.isReview ? .review : d.isSupervision ? .supervision : .examination
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [.pdf]
        panel.message = d.isReview ? "Choose the revised version of the paper"
            : d.isSupervision ? "Choose the student's next draft" : "Choose the corrected version of the dissertation"
        panel.prompt = (nextVersionLabel ?? "Add").replacingOccurrences(of: "…", with: "")
        if panel.runModal() == .OK, let url = panel.url {
            Task { await importPDF(url, kind: kind, previous: latest) }
        }
    }

    // The authors' optional response to the previous review
    var showResponsePaste = false
    var responseDraft = ""

    func attachResponse() {
        guard let id = selectedExamID else { return }
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [.pdf]
        panel.message = isReview ? "Choose the authors' response to the previous review"
            : detail?.isSupervision == true ? "Choose the student's notes on what they changed"
            : "Choose the candidate's list of corrections"
        panel.prompt = "Attach"
        guard panel.runModal() == .OK, let url = panel.url, let data = try? Data(contentsOf: url) else { return }
        Task {
            do {
                let name = url.lastPathComponent.addingPercentEncoding(withAllowedCharacters: .alphanumerics) ?? "response.pdf"
                _ = try await backend.data("POST", "/api/exams/\(id)/response", body: data,
                                           headers: ["Content-Type": "application/pdf", "X-Filename": name], timeout: 120)
                await load(id)
            } catch { errorMessage = error.localizedDescription }
        }
    }

    func setResponse(text: String) async {
        guard let id = selectedExamID else { return }
        do {
            let _: OK = try await backend.send("POST", "/api/exams/\(id)/response", ["text": text])
            await load(id)
        } catch { errorMessage = error.localizedDescription }
    }

    func importPDF(_ url: URL, kind: ImportKind = .examination, previous: String? = nil) async {
        guard url.pathExtension.lowercased() == "pdf", let data = try? Data(contentsOf: url) else {
            errorMessage = "\(url.lastPathComponent) is not a readable PDF."
            return
        }
        do {
            let name = url.lastPathComponent.addingPercentEncoding(withAllowedCharacters: .alphanumerics) ?? "dissertation.pdf"
            var headers = ["X-Filename": name]
            if kind != .examination { headers["X-Kind"] = kind.rawValue }
            if let previous { headers["X-Previous"] = previous }
            let d = try await backend.data("POST", "/api/exams", body: data, headers: headers, timeout: 300)
            let e = try JSONDecoder().decode(ExamSummary.self, from: d)
            await refreshList()
            requestSelection(.exam(e.id))
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    // MARK: Runs

    func examine() async {
        guard let id = selectedExamID else { return }
        do {
            var body = ["provider": activeEngine.rawValue, "level": newLevel.rawValue]
            if isReview {
                guard !newVenueID.isEmpty else { errorMessage = "Choose the venue the paper is for."; return }
                body = ["provider": activeEngine.rawValue, "venue": newVenueID]
            } else if detail?.isSupervision == true {
                body["draft_type"] = newDraftType.rawValue
                body["focus"] = newFocus
            } else if detail?.isCorrections == true {
                body = ["provider": activeEngine.rawValue]
            }
            let _: OK = try await backend.send("POST", "/api/exams/\(id)/examine", body)
            await refreshList()
            await load(id)
            startPolling(id)
        } catch { errorMessage = error.localizedDescription }
    }

    func stopRun() async {
        guard let id = selectedExamID else { return }
        try? await backend.post("/api/exams/\(id)/cancel")
        await refreshList()
        await load(id)
    }

    func revise() async {
        commitEdits()
        guard let id = selectedExamID else { return }
        let text = reviseText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return }
        do {
            let body = ["provider": activeEngine.rawValue, "instruction": text]
            let _: OK = try await backend.send("POST", "/api/exams/\(id)/revise", body)
            reviseText = ""
            await refreshList()
            await load(id)
            startPolling(id)
        } catch { errorMessage = error.localizedDescription }
    }

    private func startPolling(_ id: String) {
        pollTask?.cancel()
        pollTask = Task { [weak self] in
            while !Task.isCancelled {
                guard let self else { return }
                if let p: ProgressInfo = try? await self.backend.get("/api/exams/\(id)/progress?since=999999") {
                    guard self.selectedExamID == id else { return }
                    if self.progress != p { self.progress = p }
                    if p.state != "running" {
                        await self.refreshList()
                        await self.load(id)
                        return
                    }
                }
                try? await Task.sleep(for: .seconds(1.5))
            }
        }
    }

    // MARK: Editing

    func markEdited() { dirty = true }

    func setMark(_ index: Int, _ value: Int) {
        guard var d = draft else { return }
        d.criteria[index].mark = max(0, min(d.criteria[index].spec.max, value))
        draft = d
        dirty = true
    }

    var proposedTotal: Int? {
        guard let d = detail else { return nil }
        let ps = CRITERIA.map { d.proposedMark($0.key) }
        return ps.contains(where: { $0 == nil }) ? nil : ps.compactMap { $0 }.reduce(0, +)
    }

    func openPDF(at reference: PageReference? = nil, highlighting highlights: [String] = [], context: String = "") {
        showPDF = true
        if let reference { pdfTarget = PDFTarget(reference: reference, highlights: highlights, context: context) }
    }

    var pdfURL: URL? {
        guard let d = detail else { return nil }
        return backend.examsDir.appendingPathComponent(d.id).appendingPathComponent(d.pdf)
    }

    var reportDocxURL: URL? {
        guard let d = detail else { return nil }
        let stem = (d.pdf as NSString).deletingPathExtension
        let suffix = d.isReview ? "_paper_review" : d.isCorrections ? "_corrections_report" : d.isSupervision ? "_feedback" : "_examiner_report"
        let u = backend.examsDir.appendingPathComponent(d.id).appendingPathComponent("\(stem)\(suffix).docx")
        return FileManager.default.fileExists(atPath: u.path) ? u : nil
    }

    // MARK: Save / export

    var canSave: Bool { (hasDraft || isCoursework) && dirty && !isSaving }

    /// Saves the report; returns true when it was stored. The Word report is produced only at export.
    @discardableResult
    func save() async -> Bool {
        commitEdits()
        if isCoursework { return await saveCoursework() }
        if isReview { return await saveReview() }
        if isDocument { return await saveDocument() }
        guard let id = selectedExamID, var d = draft else { return false }
        let revision = draftRevision
        if d.vivaInvalid { errorMessage = "The viva mark must be a number from 0 to \(d.vivaMax)."; return false }
        if let l = Level(rawValue: detail?.status.level ?? "msc") { d.docTitle = "\(l.label) \(l.noun) - Examiner's Report" }
        struct Body: Encodable { let report: APIReport; let note: String; let date_opt_out: Bool }
        isSaving = true
        defer { isSaving = false }
        do {
            let r: SaveResult = try await backend.send("PUT", "/api/exams/\(id)/report", Body(report: d.payload, note: note, date_opt_out: dateOptOut))
            let issues = r.check.split(separator: "\n").filter { $0.hasPrefix("ERROR") || $0.hasPrefix("WARNING") }
                .map { $0.replacingOccurrences(of: "ERROR: ", with: "").replacingOccurrences(of: "WARNING: ", with: "") }
            var text = "Saved."
            if let c = r.calibration { text += " Learned \(Level(rawValue: detail?.status.level ?? "msc")?.label ?? "") offset: \(Fmt.signed(c.total, digits: 1)) from \(c.n) examination\(c.n == 1 ? "" : "s")." }
            if !r.render_ok {
                banner = Banner(kind: .failure, text: "Saved, but the Word document could not be produced.\n" + r.render)
            } else if !r.check_ok {
                banner = Banner(kind: .failure, text: "Saved, but the report checker found problems:\n• " + issues.joined(separator: "\n• "))
            } else {
                banner = Banner(kind: issues.isEmpty ? .success : .warning, text: issues.isEmpty ? text : text + "\n• " + issues.joined(separator: "\n• "))
            }
            // Only settle the state of the examination and draft version this save started from.
            guard selectedExamID == id else { await refreshList(); return r.render_ok }
            if draftRevision != revision {
                banner = Banner(kind: .warning, text: "Saved, but you made changes while saving. Save again to include them.")
                await refreshList()
                return false
            }
            dirty = false
            saveCount += 1
            await load(id, keepBanner: true, ifRevision: draftRevision)
            await refreshList()
            return r.render_ok
        } catch {
            errorMessage = error.localizedDescription
            return false
        }
    }

    /// Why the report can't be exported yet, or nil. The Word report comes last: after the review and the viva,
    /// signed, with the viva and final marks.
    var exportBlocker: String? {
        guard let d = draft else { return "There is no report to export yet." }
        if d.viva == nil { return "Add the viva mark after the oral, then export." }
        if !hasSignature { return "Add your signature in Settings → General, then export." }
        return nil
    }

    /// Exporting is the examiner's confirmation of the final report, so it saves any edits, dates an undated report
    /// (unless the examiner turned the date off), then produces the signed Word report with the viva and final marks.
    /// Everything is pinned to the examination selected when export began.
    func exportWord() async {
        commitEdits()
        if isReview { await exportReview(); return }
        if isDocument { await exportDocument(); return }
        guard let id = selectedExamID, let exam = detail, exam.id == id, var d = draft else { return }
        if let blocker = exportBlocker { errorMessage = blocker; return }
        if d.date.trimmingCharacters(in: .whitespaces).isEmpty && !dateOptOut {
            let f = DateFormatter(); f.dateFormat = "dd/MM/yyyy"
            d.date = f.string(from: .now)
            draft = d
            dirty = true
        }
        if dirty {
            let saved = await save()
            guard selectedExamID == id else { errorMessage = "The selection changed during export. Export again."; return }
            guard saved else {
                errorMessage = "The report could not be saved, so nothing was exported. Check the message above and try again."
                return
            }
        }
        struct Exported: Decodable { let path: String }
        let exported: Exported
        do {
            exported = try await backend.send("POST", "/api/exams/\(id)/export", [String: String]())
        } catch {
            errorMessage = error.localizedDescription
            return
        }
        guard selectedExamID == id else { errorMessage = "The selection changed during export. Export again."; return }
        // The Word report is saved with the examination; show it in Finder.
        let url = URL(fileURLWithPath: exported.path)
        banner = Banner(kind: .success, text: "Word report exported: \(url.lastPathComponent)")
        NSWorkspace.shared.activateFileViewerSelecting([url])
    }

    func revealInFinder() {
        guard let d = detail else { return }
        let folder = backend.examsDir.appendingPathComponent(d.id)
        NSWorkspace.shared.activateFileViewerSelecting([reportDocxURL ?? folder.appendingPathComponent(d.pdf)])
    }

    func deleteSelected() async {
        guard let id = deleteTargetID ?? selectedExamID else { return }
        deleteTargetID = nil
        do {
            try await backend.post("/api/exams/\(id)/delete")
            if id == selectedExamID {
                dirty = false
                await select(nil)
            }
            await refreshList()
        } catch { errorMessage = error.localizedDescription }
    }

    // MARK: Paper reviews

    /// Changes the review's recommendation and keeps the summary in step: its closing assessment names the
    /// recommendation in the option's own words, so the old option's wording there becomes the new one's.
    func setRecommendation(_ value: String) {
        commitEdits()
        guard var r = reviewDraft, value != r.recommendation, let scale = detail?.venue_form?.recommendation else { return }
        if let old = scale.option(r.recommendation), let new = scale.option(value) {
            r.summary = Self.retarget(r.summary, from: old.label, to: new.label, labels: scale.options.map(\.label))
        }
        r.recommendation = value
        reviewDraft = r
        dirty = true
        buffers["summary"]?.text = r.summary  // the open summary editor shows the change at once
    }

    /// Replaces the old option's wording with the new one's in the summary's closing paragraph only, keeping the
    /// sentence's capitalisation. Longer labels that contain the old one ('weak accept' for 'accept') are left alone,
    /// and 'acceptance' and 'rejection' follow their options.
    static func retarget(_ summary: String, from old: String, to new: String, labels: [String]) -> String {
        let parts = summary.components(separatedBy: "\n\n")
        guard var last = parts.last, !old.isEmpty else { return summary }
        func noun(_ label: String) -> String? { ["accept": "acceptance", "reject": "rejection"][label.lowercased()] }
        var forms = [(old, new)]
        if let n = noun(old) { forms.append((n, noun(new) ?? new)) }
        let longer = labels.filter { $0.count > old.count && $0.range(of: old, options: .caseInsensitive) != nil }
        for (from, to) in forms {
            let pattern = #"(?<![\w-])"# + NSRegularExpression.escapedPattern(for: from) + #"(?![\w-])"#
            guard let regex = try? NSRegularExpression(pattern: pattern, options: .caseInsensitive) else { continue }
            let ns = last as NSString
            for m in regex.matches(in: last, range: NSRange(location: 0, length: ns.length)).reversed() {
                // Skip a match that is part of a longer option's name, e.g. 'accept' inside 'weak accept'.
                let inLonger = longer.contains { label in
                    let lr = (ns.lowercased as NSString)
                    var search = NSRange(location: 0, length: ns.length)
                    while true {
                        let f = lr.range(of: label.lowercased(), options: [], range: search)
                        if f.location == NSNotFound { return false }
                        if NSIntersectionRange(f, m.range).length > 0 { return true }
                        search = NSRange(location: f.location + 1, length: ns.length - f.location - 1)
                    }
                }
                if inLonger { continue }
                let found = ns.substring(with: m.range)
                var replacement = to
                if found == found.lowercased() { replacement = to.lowercased() }
                else if found.first?.isUppercase == true { replacement = to.prefix(1).uppercased() + to.dropFirst() }
                last = (last as NSString).replacingCharacters(in: m.range, with: replacement)
            }
        }
        return (parts.dropLast() + [last]).joined(separator: "\n\n")
    }

    /// Saves the review; returns true when it was stored.
    @discardableResult
    func saveReview() async -> Bool {
        guard let id = selectedExamID, let d = reviewDraft else { return false }
        let revision = draftRevision
        struct Body: Encodable { let review: APIReview; let note: String }
        isSaving = true
        defer { isSaving = false }
        do {
            let r: PaperSaveResult = try await backend.send("PUT", "/api/exams/\(id)/report", Body(review: d.payload, note: note))
            let issues = r.check.split(separator: "\n").filter { $0.hasPrefix("ERROR") || $0.hasPrefix("WARNING") }
                .map { $0.replacingOccurrences(of: "ERROR: ", with: "").replacingOccurrences(of: "WARNING: ", with: "") }
            var text = "Saved."
            if let c = r.paper_calibration, c.ready {
                text += " Learned tendency for papers: \(Fmt.signed(c.shift * 100))% of the scale, from \(c.n) review\(c.n == 1 ? "" : "s")."
            }
            if !r.check_ok {
                banner = Banner(kind: .failure, text: "Saved, but the review checker found problems:\n• " + issues.joined(separator: "\n• "))
            } else {
                banner = Banner(kind: issues.isEmpty ? .success : .warning, text: issues.isEmpty ? text : text + "\n• " + issues.joined(separator: "\n• "))
            }
            guard selectedExamID == id else { await refreshList(); return true }
            if draftRevision != revision {
                banner = Banner(kind: .warning, text: "Saved, but you made changes while saving. Save again to include them.")
                await refreshList()
                return false
            }
            dirty = false
            saveCount += 1
            await load(id, keepBanner: true, ifRevision: draftRevision)
            await refreshList()
            return true
        } catch {
            errorMessage = error.localizedDescription
            return false
        }
    }

    /// Saves a corrections report or supervision feedback; returns true when it was stored.
    @discardableResult
    func saveDocument() async -> Bool {
        guard let id = selectedExamID, let d = docDraft, let spec = detail?.doc_spec else { return false }
        let revision = draftRevision
        struct Body: Encodable { let document: APIDocument }
        isSaving = true
        defer { isSaving = false }
        do {
            let r: SaveResult = try await backend.send("PUT", "/api/exams/\(id)/report", Body(document: d.payload(spec)))
            let issues = r.check.split(separator: "\n").filter { $0.hasPrefix("ERROR") || $0.hasPrefix("WARNING") }
                .map { $0.replacingOccurrences(of: "ERROR: ", with: "").replacingOccurrences(of: "WARNING: ", with: "") }
            if !r.check_ok {
                banner = Banner(kind: .failure, text: "Saved, but the checker found problems:\n• " + issues.joined(separator: "\n• "))
            } else {
                banner = Banner(kind: issues.isEmpty ? .success : .warning, text: issues.isEmpty ? "Saved." : "Saved.\n• " + issues.joined(separator: "\n• "))
            }
            guard selectedExamID == id else { await refreshList(); return true }
            if draftRevision != revision {
                banner = Banner(kind: .warning, text: "Saved, but you made changes while saving. Save again to include them.")
                await refreshList()
                return false
            }
            dirty = false
            saveCount += 1
            await load(id, keepBanner: true, ifRevision: draftRevision)
            await refreshList()
            return true
        } catch {
            errorMessage = error.localizedDescription
            return false
        }
    }

    /// Saves any edits first, so the Word document matches the one on screen. A corrections report is signed and dated.
    func exportDocument() async {
        commitEdits()
        guard let id = selectedExamID, docDraft != nil else { return }
        if detail?.doc_spec?.declaration == true && !hasSignature {
            errorMessage = "Add your signature in Settings → General, then export. The corrections report is signed."
            return
        }
        if dirty { guard await saveDocument() else { return } }
        struct Exported: Decodable { let path: String }
        do {
            let exported: Exported = try await backend.send("POST", "/api/exams/\(id)/export", [String: String]())
            guard selectedExamID == id else { return }
            let url = URL(fileURLWithPath: exported.path)
            banner = Banner(kind: .success, text: "Word document exported: \(url.lastPathComponent)")
            NSWorkspace.shared.activateFileViewerSelecting([url])
            await load(id, keepBanner: true)
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    /// Saves any edits first, so the Word review matches the one on screen.
    func exportReview() async {
        commitEdits()
        guard let id = selectedExamID, detail?.review != nil else { return }
        if dirty { guard await saveReview() else { return } }
        struct Exported: Decodable { let path: String }
        do {
            let exported: Exported = try await backend.send("POST", "/api/exams/\(id)/export", [String: String]())
            guard selectedExamID == id else { return }
            let url = URL(fileURLWithPath: exported.path)
            banner = Banner(kind: .success, text: "Word review exported: \(url.lastPathComponent)")
            NSWorkspace.shared.activateFileViewerSelecting([url])
        } catch {
            errorMessage = error.localizedDescription
        }
    }


    // MARK: Coursework

    /// Assignments being marked, for the sidebar.
    var courseworks: [CourseworkSummary] = []
    /// The selected assignment.
    var coursework: CourseworkDetail?
    /// Unsaved edits to the selected assignment: marks and feedback by student code, and the rubric being edited.
    var cwMarks: [String: CWMarks] = [:]
    var rubricDraft: [RubricSection] = []
    var rubricTotal: Double = 100
    var rubricEdited = false
    var showNewCoursework = false
    var showBriefEditor = false
    // The new-assignment and brief sheets
    var newCourseworkTitle = ""
    var newCourseworkBrief = ""
    var newCourseworkFile: URL?
    var briefTitleDraft = ""
    var briefDraft = ""

    func startNewCoursework() {
        newCourseworkTitle = ""; newCourseworkBrief = ""; newCourseworkFile = nil
        showNewCoursework = true
    }
    private var cwPoll: Task<Void, Never>?

    var selectedCourseworkID: String? { if case .coursework(let id) = selection { return id } else { return nil } }
    var filteredCourseworks: [CourseworkSummary] {
        let q = search.trimmingCharacters(in: .whitespaces).lowercased()
        return q.isEmpty ? courseworks : courseworks.filter { $0.title.lowercased().contains(q) }
    }
    var isCoursework: Bool { selectedCourseworkID != nil }

    func refreshCourseworks() async {
        guard engineReady, let list: [CourseworkSummary] = try? await backend.get("/api/coursework") else { return }
        let before = Dictionary(uniqueKeysWithValues: courseworks.map { ($0.id, $0.state) })
        for c in list where before[c.id] == "running" && c.state != "running" { SystemIntegration.notifyMarked(c) }
        if list != courseworks { courseworks = list }
    }

    func loadCoursework(_ id: String, keepEdits: Bool = false) async {
        do {
            let c: CourseworkDetail = try await backend.get("/api/coursework/\(id)")
            guard selectedCourseworkID == id else { return }
            coursework = c
            if !keepEdits {
                cwMarks = c.marks
                rubricDraft = c.rubric.sections
                rubricTotal = c.rubric.total ?? 100
                rubricEdited = false
                dirty = false
            }
            if c.running { pollCoursework(id) }
        } catch { errorMessage = error.localizedDescription }
    }

    private func pollCoursework(_ id: String) {
        cwPoll?.cancel()
        cwPoll = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: .seconds(2))
                guard let self, self.selectedCourseworkID == id else { return }
                guard let c: CourseworkDetail = try? await self.backend.get("/api/coursework/\(id)") else { continue }
                guard self.selectedCourseworkID == id else { return }
                self.coursework = c
                // Newly marked students appear as they finish, without overwriting the tutor's own edits.
                for (code, m) in c.marks where self.cwMarks[code] == nil || !self.dirty { self.cwMarks[code] = m }
                await self.refreshCourseworks()
                if !c.running {
                    if !self.dirty { self.cwMarks = c.marks }
                    if !self.rubricEdited { self.rubricDraft = c.rubric.sections; self.rubricTotal = c.rubric.total ?? 100 }
                    return
                }
            }
        }
    }

    /// Creates an assignment from a pasted brief or a brief file, then reads its rubric.
    func createCoursework(title: String, brief: String, briefFile: URL?) async {
        struct Body: Encodable { let title: String; let task: String; let task_path: String? }
        isSaving = true
        defer { isSaving = false }
        do {
            let made: CourseworkSummary = try await backend.send("POST", "/api/coursework",
                                                                 Body(title: title, task: brief, task_path: briefFile?.path))
            showNewCoursework = false
            await refreshCourseworks()
            await select(.coursework(made.id))
            await extractRubric()
        } catch { errorMessage = error.localizedDescription }
    }

    func updateBrief(title: String? = nil, brief: String? = nil) async {
        guard let id = selectedCourseworkID else { return }
        struct Body: Encodable { let title: String?; let task: String? }
        do {
            let c: CourseworkDetail = try await backend.send("PUT", "/api/coursework/\(id)/task", Body(title: title, task: brief))
            coursework = c
            await refreshCourseworks()
        } catch { errorMessage = error.localizedDescription }
    }

    func extractRubric() async {
        guard let id = selectedCourseworkID else { return }
        do {
            let _: OK = try await backend.send("POST", "/api/coursework/\(id)/rubric", ["provider": activeEngine.rawValue])
            await loadCoursework(id)
            pollCoursework(id)
        } catch { errorMessage = error.localizedDescription }
    }

    /// Saves the rubric as edited; confirming it lets marking start.
    func saveRubric(confirm: Bool) async {
        guard let id = selectedCourseworkID else { return }
        struct Section: Encodable { let name: String; let max: Double; let criteria: String }
        struct Body: Encodable { let sections: [Section]; let total: Double; let confirmed: Bool }
        let sections = rubricDraft.map { Section(name: $0.name, max: $0.max, criteria: $0.criteria ?? "") }
        do {
            let c: CourseworkDetail = try await backend.send("PUT", "/api/coursework/\(id)/rubric",
                                                             Body(sections: sections, total: rubricTotal, confirmed: confirm))
            coursework = c
            rubricDraft = c.rubric.sections
            rubricTotal = c.rubric.total ?? 100
            rubricEdited = false
            if !dirty { cwMarks = c.marks }
        } catch { errorMessage = error.localizedDescription }
    }

    func addSubmissions() {
        guard let id = selectedCourseworkID else { return }
        let panel = NSOpenPanel()
        panel.canChooseFiles = true
        panel.canChooseDirectories = true
        panel.allowsMultipleSelection = true
        panel.message = "Choose the submissions: a folder (one folder or file per student, as exported from your VLE), zip files, or the students' files"
        panel.prompt = "Add Submissions"
        guard panel.runModal() == .OK, !panel.urls.isEmpty else { return }
        Task {
            do {
                let _: OK = try await backend.send("POST", "/api/coursework/\(id)/submissions", ["paths": panel.urls.map(\.path)])
                await loadCoursework(id)
                pollCoursework(id)
            } catch { errorMessage = error.localizedDescription }
        }
    }

    func renameStudent(_ code: String, to name: String) async {
        guard let id = selectedCourseworkID, !name.trimmingCharacters(in: .whitespaces).isEmpty else { return }
        struct Student: Encodable { let code: String; let name: String }
        struct Body: Encodable { let students: [Student] }
        do {
            let c: CourseworkDetail = try await backend.send("PUT", "/api/coursework/\(id)/students",
                                                             Body(students: [Student(code: code, name: name)]))
            coursework = c
        } catch { errorMessage = error.localizedDescription }
    }

    func removeStudents(_ codes: [String]) async {
        guard let id = selectedCourseworkID else { return }
        do {
            let c: CourseworkDetail = try await backend.send("POST", "/api/coursework/\(id)/remove", ["codes": codes])
            coursework = c
            for code in codes { cwMarks[code] = nil }
            await refreshCourseworks()
        } catch { errorMessage = error.localizedDescription }
    }

    /// Marks every unmarked student, or the ones given.
    func markCoursework(_ codes: [String] = []) async {
        guard let id = selectedCourseworkID else { return }
        if dirty { guard await saveCoursework() else { return } }
        if rubricEdited { await saveRubric(confirm: true) }
        struct Body: Encodable { let provider: String; let codes: [String] }
        do {
            let _: OK = try await backend.send("POST", "/api/coursework/\(id)/mark", Body(provider: activeEngine.rawValue, codes: codes))
            await loadCoursework(id)
            await refreshCourseworks()
            pollCoursework(id)
        } catch { errorMessage = error.localizedDescription }
    }

    func stopCoursework() async {
        guard let id = selectedCourseworkID else { return }
        try? await backend.post("/api/coursework/\(id)/cancel")
        await loadCoursework(id, keepEdits: true)
    }

    func cwMark(_ code: String, _ key: String) -> Binding<String> {
        Binding(get: { [unowned self] in self.cwMarks[code]?.sections[key].map { Fmt.mark($0) } ?? "" },
                set: { [unowned self] text in
                    let t = text.trimmingCharacters(in: .whitespaces).replacingOccurrences(of: ",", with: ".")
                    var m = self.cwMarks[code] ?? CWMarks(sections: [:], feedback: "")
                    if t.isEmpty { m.sections[key] = nil } else if let v = Double(t) { m.sections[key] = v } else { return }
                    let keys = self.coursework?.sections.map(\.key) ?? []
                    m.total = keys.allSatisfy { m.sections[$0] != nil } ? keys.reduce(0) { $0 + (m.sections[$1] ?? 0) } : nil
                    self.cwMarks[code] = m
                    self.dirty = true
                })
    }

    func cwFeedback(_ code: String) -> Binding<String> {
        Binding(get: { [unowned self] in self.cwMarks[code]?.feedback ?? "" },
                set: { [unowned self] text in
                    var m = self.cwMarks[code] ?? CWMarks(sections: [:], feedback: "")
                    m.feedback = text
                    self.cwMarks[code] = m
                    self.dirty = true
                })
    }

    /// Saves the tutor's mark and feedback edits.
    @discardableResult
    func saveCoursework() async -> Bool {
        guard let id = selectedCourseworkID, let c = coursework else { return false }
        let changed = cwMarks.filter { c.marks[$0.key] != $0.value }
        if changed.isEmpty { dirty = false; return true }
        for (code, m) in changed {
            for s in c.sections {
                if let v = m.sections[s.key], v < 0 || v > s.max {
                    let name = c.students.first { $0.code == code }?.name ?? code
                    errorMessage = "\(name)'s mark for \(s.name) must be between 0 and \(Fmt.mark(s.max))."
                    return false
                }
            }
        }
        struct Mark: Encodable { let sections: [String: Double]; let feedback: String }
        struct Body: Encodable { let marks: [String: Mark] }
        isSaving = true
        defer { isSaving = false }
        do {
            let body = Body(marks: changed.mapValues { Mark(sections: $0.sections, feedback: $0.feedback) })
            let updated: CourseworkDetail = try await backend.send("PUT", "/api/coursework/\(id)/marks", body)
            coursework = updated
            cwMarks = updated.marks
            dirty = false
            saveCount += 1
            banner = Banner(kind: .success, text: "Saved.")
            return true
        } catch {
            errorMessage = error.localizedDescription
            return false
        }
    }

    func exportCoursework() async {
        guard let id = selectedCourseworkID else { return }
        if dirty { guard await saveCoursework() else { return } }
        struct Exported: Decodable { let path: String }
        do {
            let exported: Exported = try await backend.send("POST", "/api/coursework/\(id)/export", [String: String]())
            let url = URL(fileURLWithPath: exported.path)
            banner = Banner(kind: .success, text: "Excel file exported: \(url.lastPathComponent)")
            NSWorkspace.shared.activateFileViewerSelecting([url])
            await loadCoursework(id, keepEdits: true)
        } catch { errorMessage = error.localizedDescription }
    }

    func revealCoursework(_ code: String? = nil) {
        guard let id = selectedCourseworkID ?? deleteCourseworkID else { return }
        Task { let _: OK? = try? await backend.send("POST", "/api/coursework/\(id)/reveal", ["code": code ?? ""]) }
    }

    var deleteCourseworkID: String?
    var showDeleteCoursework = false

    func confirmDeleteCoursework(_ id: String? = nil) {
        guard let target = id ?? selectedCourseworkID else { return }
        deleteCourseworkID = target
        showDeleteCoursework = true
    }

    func deleteCoursework() async {
        guard let id = deleteCourseworkID else { return }
        deleteCourseworkID = nil
        do {
            try await backend.post("/api/coursework/\(id)/delete")
            if id == selectedCourseworkID { dirty = false; await select(nil) }
            await refreshCourseworks()
        } catch { errorMessage = error.localizedDescription }
    }

    // MARK: Calibration

    /// "bsc", "msc", "phd" or "paper".
    var calibrationScope = "msc"
    var paperCalibration: PaperCalibrationInfo?

    func loadCalibration() async {
        if calibrationScope == "paper" {
            paperCalibration = try? await backend.get("/api/calibration?level=paper")
        } else {
            calibration = try? await backend.get("/api/calibration?level=\(calibrationScope)")
        }
    }

    func setInclude(_ examID: String, _ include: Bool) async {
        struct Body: Encodable { let include: Bool }
        let _: OK? = try? await backend.send("PUT", "/api/calibration/\(examID)", Body(include: include))
        await loadCalibration()
    }

    func openCalibrationNotes() {
        NSWorkspace.shared.open(backend.calibrationNotes)
    }

    // MARK: Skill chat

    var skillBusy: Bool { skillSending || (skillChat?.running ?? false) }

    func loadSkillChat() async {
        if let c: SkillChat = try? await backend.get("/api/skill/chat") {
            skillChat = c
            if c.running { startSkillPolling() }
        }
    }

    func loadSkillHistory() async {
        skillHistory = (try? await backend.get("/api/skill/history")) ?? []
    }

    func sendSkillMessage(_ text: String? = nil) async {
        let msg = (text ?? skillInput).trimmingCharacters(in: .whitespacesAndNewlines)
        guard !msg.isEmpty, !skillBusy else { return }
        skillSending = true
        defer { skillSending = false }
        do {
            let body = ["provider": activeEngine.rawValue, "message": msg]
            let _: OK = try await backend.send("POST", "/api/skill/chat", body)
            skillInput = ""
            await loadSkillChat()
            startSkillPolling()
        } catch { errorMessage = error.localizedDescription }
    }

    private func startSkillPolling() {
        skillPoll?.cancel()
        skillPoll = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: .seconds(1.2))
                guard let self, let c: SkillChat = try? await self.backend.get("/api/skill/chat") else { continue }
                self.skillChat = c
                if !c.running {
                    await self.loadSkillHistory()
                    await self.loadSettings()
                    return
                }
            }
        }
    }

    func stopSkill() async { try? await backend.post("/api/skill/chat/stop") }

    func newSkillConversation() async {
        try? await backend.post("/api/skill/chat/new")
        await loadSkillChat()
    }

    func undoSkillChange(_ revision: String) async {
        do {
            let _: OK = try await backend.send("POST", "/api/skill/undo", ["revision": revision])
            await loadSkillChat()
            await loadSkillHistory()
        } catch { errorMessage = error.localizedDescription }
    }

    // MARK: Report editor view state (lives here: the app builds without the SwiftUI macro plugin)

    var vivaExpanded = true
    var summaryExpanded = true
    var criteriaExpanded = true
    /// The Settings tab to show: "general", "marking" or "engine".
    var settingsTab = "general"
    var correctionsExpanded = true
    var previousExpanded = true

    /// The examining standards in use: taught ones in the data folder, else the app's own.
    var standardsURL: URL? { settings.skill_path.map { URL(fileURLWithPath: $0) } }

    /// The examiner turned the declaration date off for this examination: export must not add one.
    var dateOptOut = false

    // MARK: Setup Assistant and signature

    var showSetup = false
    var setupStep = 0
    var signatureVersion = 0
    var signatureDropping = false

    var setupCompletedBefore: Bool { UserDefaults.standard.bool(forKey: "setupComplete") }
    var activeEngineReady: Bool {
        engines?.providers[activeEngine.rawValue]?.signed_in == true
    }
    var hasSignature: Bool { _ = signatureVersion; return FileManager.default.fileExists(atPath: backend.signatureURL.path) }
    var signatureImage: NSImage? { _ = signatureVersion; return NSImage(contentsOf: backend.signatureURL) }

    func openSetup() {
        setupStep = 0
        showSetup = true
        Task { await loadEngines() }
    }

    func completeSetup() {
        UserDefaults.standard.set(true, forKey: "setupComplete")
        showSetup = false
        setupStep = 0
    }

    /// Shown on first launch, or when the chosen engine is not ready to examine.
    func checkSetupNeeded() async {
        await loadEngines()
        if ProcessInfo.processInfo.environment["DE_SNAPSHOT_DIR"] != nil { return }
        if !setupCompletedBefore || !activeEngineReady {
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

    // MARK: Examination engines

    var engines: EnginesInfo?
    var models: [String: ModelsInfo] = [:]
    var loadingModels: Set<String> = []
    private var enginePoll: Task<Void, Never>?

    var activeEngine: Engine { Engine(rawValue: settings.provider ?? "claude") ?? .claude }

    func loadEngines() async {
        if let loaded: EnginesInfo = try? await backend.get("/api/assistant") {
            for e in Engine.allCases where loaded.providers[e.rawValue]?.signed_in != true {
                models[e.rawValue] = nil
            }
            engines = loaded
        }
        await loadModels()
    }

    func loadModels() async {
        let e = activeEngine
        guard engines?.providers[e.rawValue]?.signed_in == true,
              models[e.rawValue] == nil, !loadingModels.contains(e.rawValue) else { return }
        loadingModels.insert(e.rawValue)
        defer { loadingModels.remove(e.rawValue) }
        if let result: ModelsInfo = try? await backend.get("/api/models?provider=\(e.rawValue)"),
           e == activeEngine, engines?.providers[e.rawValue]?.signed_in == true {
            models[e.rawValue] = result
        }
    }

    func setEngine(_ e: Engine, model: String? = nil, effort: String? = nil) async {
        let changed = e != activeEngine
        let modelID = model ?? (changed ? "" : settings.model ?? "")
        var chosenEffort = effort ?? (changed ? Engine.defaultEffort : settings.effort ?? Engine.defaultEffort)
        if chosenEffort != Engine.adaptiveEffort,
           let option = models[e.rawValue]?.models.first(where: { $0.id == modelID }),
           !option.efforts.isEmpty, !option.efforts.contains(chosenEffort) {
            chosenEffort = ["medium", "high"].first(where: option.efforts.contains) ?? option.efforts[0]
        }
        struct Body: Encodable { let provider, model, effort: String }
        let choice = Body(provider: e.rawValue, model: modelID, effort: chosenEffort)
        do {
            settings = try await backend.send("PUT", "/api/settings", choice)
            await loadModels()
        } catch { errorMessage = error.localizedDescription }
    }

    func installEngine(_ e: Engine) async {
        await engineAction("install", for: e)
    }

    func signIn(_ e: Engine) async {
        if activeEngine != e { await setEngine(e) }
        await engineAction("sign-in", for: e)
    }

    func cancelSignIn(_ e: Engine) async {
        await engineAction("cancel-sign-in", for: e)
    }

    func signOut(_ e: Engine) async {
        await engineAction("sign-out", for: e)
    }

    private func engineAction(_ action: String, for e: Engine) async {
        do {
            try await backend.post("/api/engines/\(e.rawValue)/\(action)")
            watchEngines()
        } catch { errorMessage = error.localizedDescription }
    }

    private func watchEngines() {
        enginePoll?.cancel()
        enginePoll = Task { [weak self] in
            for _ in 0..<170 {
                guard let self, !Task.isCancelled else { return }
                await self.loadEngines()
                let busy = self.engines?.providers.values.contains {
                    $0.installing?.state == "running" || $0.sign_in?.state == "running"
                } ?? false
                if !busy { return }
                try? await Task.sleep(for: .seconds(2))
            }
        }
    }

    // MARK: Settings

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

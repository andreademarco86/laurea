import AppKit
import Observation
import SwiftUI

/// Coursework marking: the assignments, the selected one, and the tutor's unsaved marks and rubric edits.
@Observable
@MainActor
final class CourseworkStore {
    @ObservationIgnored unowned let app: AppModel

    init(app: AppModel) { self.app = app }

    /// Assignments being marked, for the sidebar.
    var list: [CourseworkSummary] = []
    /// The selected assignment.
    var detail: CourseworkDetail?
    /// Unsaved edits to the selected assignment: marks and feedback by student code, and the rubric being edited.
    var marks: [String: CWMarks] = [:]
    var rubricDraft: [RubricSection] = []
    var rubricTotal: Double = 100
    var rubricEdited = false
    var showNew = false
    var showBriefEditor = false
    // The new-assignment and brief sheets
    var newTitle = ""
    var newBrief = ""
    var newFile: URL?
    var briefTitleDraft = ""
    var briefDraft = ""

    /// Forget the selected assignment and its unsaved edits (the selection changed).
    func reset() {
        pollTask?.cancel()
        detail = nil; marks = [:]; rubricDraft = []; rubricEdited = false
    }

    func startNew() {
        newTitle = ""; newBrief = ""; newFile = nil
        showNew = true
    }
    private var pollTask: Task<Void, Never>?

    var selectedID: String? { if case .coursework(let id) = app.selection { return id } else { return nil } }
    var filtered: [CourseworkSummary] {
        let q = app.search.trimmingCharacters(in: .whitespaces).lowercased()
        return q.isEmpty ? list : list.filter { $0.title.lowercased().contains(q) }
    }

    func refresh() async {
        guard app.engineReady, let fetched: [CourseworkSummary] = try? await app.backend.get("/api/coursework") else { return }
        let before = Dictionary(uniqueKeysWithValues: list.map { ($0.id, $0.state) })
        for c in fetched where before[c.id] == "running" && c.state != "running" { SystemIntegration.notifyMarked(c) }
        if fetched != list { list = fetched }
    }

    func load(_ id: String, keepEdits: Bool = false) async {
        do {
            let c: CourseworkDetail = try await app.backend.get("/api/coursework/\(id)")
            guard selectedID == id else { return }
            detail = c
            if !keepEdits {
                marks = c.marks
                rubricDraft = c.rubric.sections
                rubricTotal = c.rubric.total ?? 100
                rubricEdited = false
                app.dirty = false
            }
            if c.running { poll(id) }
        } catch { app.errorMessage = error.localizedDescription }
    }

    private func poll(_ id: String) {
        pollTask?.cancel()
        pollTask = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: .seconds(2))
                guard let self, selectedID == id else { return }
                guard let c: CourseworkDetail = try? await app.backend.get("/api/coursework/\(id)") else { continue }
                guard selectedID == id else { return }
                detail = c
                // Newly marked students appear as they finish, without overwriting the tutor's own edits.
                for (code, m) in c.marks where marks[code] == nil || !app.dirty { marks[code] = m }
                await refresh()
                if !c.running {
                    if !app.dirty { marks = c.marks }
                    if !self.rubricEdited { self.rubricDraft = c.rubric.sections; self.rubricTotal = c.rubric.total ?? 100 }
                    return
                }
            }
        }
    }

    /// Creates an assignment from a pasted brief or a brief file, then reads its rubric.
    func create(title: String, brief: String, briefFile: URL?) async {
        struct Body: Encodable { let title: String; let task: String; let task_path: String? }
        app.isSaving = true
        defer { app.isSaving = false }
        do {
            let made: CourseworkSummary = try await app.backend.send("POST", "/api/coursework",
                                                                 Body(title: title, task: brief, task_path: briefFile?.path))
            showNew = false
            await refresh()
            await app.select(.coursework(made.id))
            await extractRubric()
        } catch { app.errorMessage = error.localizedDescription }
    }

    func updateBrief(title: String? = nil, brief: String? = nil) async {
        guard let id = selectedID else { return }
        struct Body: Encodable { let title: String?; let task: String? }
        do {
            let c: CourseworkDetail = try await app.backend.send("PUT", "/api/coursework/\(id)/task", Body(title: title, task: brief))
            detail = c
            await refresh()
        } catch { app.errorMessage = error.localizedDescription }
    }

    /// Light or thorough marking for this cohort, saved with it.
    var depth: Binding<String> {
        Binding(get: { [unowned self] in detail?.depth ?? "light" },
                set: { [unowned self] depth in
                    guard let id = selectedID else { return }
                    Task {
                        do {
                            let c: CourseworkDetail = try await app.backend.send("PUT", "/api/coursework/\(id)/task", ["depth": depth])
                            detail = c
                        } catch { app.errorMessage = error.localizedDescription }
                    }
                })
    }

    func extractRubric() async {
        guard let id = selectedID else { return }
        do {
            let _: OK = try await app.backend.send("POST", "/api/coursework/\(id)/rubric", ["provider": app.engine.active.rawValue])
            await load(id)
            poll(id)
        } catch { app.errorMessage = error.localizedDescription }
    }

    /// Saves the rubric as edited; confirming it lets marking start.
    func saveRubric(confirm: Bool) async {
        guard let id = selectedID else { return }
        struct Section: Encodable { let name: String; let max: Double; let criteria: String }
        struct Body: Encodable { let sections: [Section]; let total: Double; let confirmed: Bool }
        let sections = rubricDraft.map { Section(name: $0.name, max: $0.max, criteria: $0.criteria ?? "") }
        do {
            let c: CourseworkDetail = try await app.backend.send("PUT", "/api/coursework/\(id)/rubric",
                                                             Body(sections: sections, total: rubricTotal, confirmed: confirm))
            detail = c
            rubricDraft = c.rubric.sections
            rubricTotal = c.rubric.total ?? 100
            rubricEdited = false
            if !app.dirty { marks = c.marks }
        } catch { app.errorMessage = error.localizedDescription }
    }

    func addSubmissions() {
        guard let id = selectedID else { return }
        let panel = NSOpenPanel()
        panel.canChooseFiles = true
        panel.canChooseDirectories = true
        panel.allowsMultipleSelection = true
        panel.message = "Choose the submissions: a folder (one folder or file per student, as exported from your VLE), zip files, or the students' files"
        panel.prompt = "Add Submissions"
        guard panel.runModal() == .OK, !panel.urls.isEmpty else { return }
        Task {
            do {
                let _: OK = try await app.backend.send("POST", "/api/coursework/\(id)/submissions", ["paths": panel.urls.map(\.path)])
                await load(id)
                poll(id)
            } catch { app.errorMessage = error.localizedDescription }
        }
    }

    func renameStudent(_ code: String, to name: String) async {
        guard let id = selectedID, !name.trimmingCharacters(in: .whitespaces).isEmpty else { return }
        struct Student: Encodable { let code: String; let name: String }
        struct Body: Encodable { let students: [Student] }
        do {
            let c: CourseworkDetail = try await app.backend.send("PUT", "/api/coursework/\(id)/students",
                                                             Body(students: [Student(code: code, name: name)]))
            detail = c
        } catch { app.errorMessage = error.localizedDescription }
    }

    func removeStudents(_ codes: [String]) async {
        guard let id = selectedID else { return }
        do {
            let c: CourseworkDetail = try await app.backend.send("POST", "/api/coursework/\(id)/remove", ["codes": codes])
            detail = c
            for code in codes { marks[code] = nil }
            await refresh()
        } catch { app.errorMessage = error.localizedDescription }
    }

    /// Marks every unmarked student, or the ones given.
    func mark(_ codes: [String] = []) async {
        guard let id = selectedID else { return }
        if app.dirty { guard await save() else { return } }
        if rubricEdited { await saveRubric(confirm: true) }
        struct Body: Encodable { let provider: String; let codes: [String] }
        do {
            let _: OK = try await app.backend.send("POST", "/api/coursework/\(id)/mark", Body(provider: app.engine.active.rawValue, codes: codes))
            await load(id)
            await refresh()
            poll(id)
        } catch { app.errorMessage = error.localizedDescription }
    }

    func stop() async {
        guard let id = selectedID else { return }
        try? await app.backend.post("/api/coursework/\(id)/cancel")
        await load(id, keepEdits: true)
    }

    func markBinding(_ code: String, _ key: String) -> Binding<String> {
        Binding(get: { [unowned self] in marks[code]?.sections[key].map { Fmt.mark($0) } ?? "" },
                set: { [unowned self] text in
                    let t = text.trimmingCharacters(in: .whitespaces).replacingOccurrences(of: ",", with: ".")
                    var m = marks[code] ?? CWMarks(sections: [:], feedback: "")
                    if t.isEmpty { m.sections[key] = nil } else if let v = Double(t) { m.sections[key] = v } else { return }
                    let keys = detail?.sections.map(\.key) ?? []
                    m.total = keys.allSatisfy { m.sections[$0] != nil } ? keys.reduce(0) { $0 + (m.sections[$1] ?? 0) } : nil
                    marks[code] = m
                    app.dirty = true
                })
    }

    func feedbackBinding(_ code: String) -> Binding<String> {
        Binding(get: { [unowned self] in marks[code]?.feedback ?? "" },
                set: { [unowned self] text in
                    var m = marks[code] ?? CWMarks(sections: [:], feedback: "")
                    m.feedback = text
                    marks[code] = m
                    app.dirty = true
                })
    }

    /// Saves the tutor's mark and feedback edits.
    @discardableResult
    func save() async -> Bool {
        guard let id = selectedID, let c = detail else { return false }
        let changed = marks.filter { c.marks[$0.key] != $0.value }
        if changed.isEmpty { app.dirty = false; return true }
        for (code, m) in changed {
            for s in c.sections {
                if let v = m.sections[s.key], v < 0 || v > s.max {
                    let name = c.students.first { $0.code == code }?.name ?? code
                    app.errorMessage = "\(name)'s mark for \(s.name) must be between 0 and \(Fmt.mark(s.max))."
                    return false
                }
            }
        }
        struct Mark: Encodable { let sections: [String: Double]; let feedback: String }
        struct Body: Encodable { let marks: [String: Mark] }
        app.isSaving = true
        defer { app.isSaving = false }
        do {
            let body = Body(marks: changed.mapValues { Mark(sections: $0.sections, feedback: $0.feedback) })
            let updated: CourseworkDetail = try await app.backend.send("PUT", "/api/coursework/\(id)/marks", body)
            detail = updated
            marks = updated.marks
            app.dirty = false
            app.saveCount += 1
            app.banner = Banner(kind: .success, text: "Saved.")
            return true
        } catch {
            app.errorMessage = error.localizedDescription
            return false
        }
    }

    func export() async {
        guard let id = selectedID else { return }
        if app.dirty { guard await save() else { return } }
        struct Exported: Decodable { let path: String }
        do {
            let exported: Exported = try await app.backend.send("POST", "/api/coursework/\(id)/export", [String: String]())
            let url = URL(fileURLWithPath: exported.path)
            app.banner = Banner(kind: .success, text: "Excel file exported: \(url.lastPathComponent)")
            NSWorkspace.shared.activateFileViewerSelecting([url])
            await load(id, keepEdits: true)
        } catch { app.errorMessage = error.localizedDescription }
    }

    /// Shows the assignment's folder (or one student's files) in Finder.
    func reveal(_ code: String? = nil, id: String? = nil) {
        guard let id = id ?? selectedID ?? deleteID else { return }
        Task { let _: OK? = try? await app.backend.send("POST", "/api/coursework/\(id)/reveal", ["code": code ?? ""]) }
    }

    var deleteID: String?
    var showDelete = false

    func confirmDelete(_ id: String? = nil) {
        guard let target = id ?? selectedID else { return }
        deleteID = target
        showDelete = true
    }

    func delete() async {
        guard let id = deleteID else { return }
        deleteID = nil
        do {
            try await app.backend.post("/api/coursework/\(id)/delete")
            if id == selectedID { app.dirty = false; await app.select(nil) }
            await refresh()
        } catch { app.errorMessage = error.localizedDescription }
    }
}

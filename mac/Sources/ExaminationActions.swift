import AppKit
import SwiftUI
import UniformTypeIdentifiers

/// What the examiner does with a dissertation, paper or draft: adding PDFs and later versions, running the
/// examination, review or check, saving and exporting the report, review or document.
extension AppModel {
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
            var body = ["provider": engine.active.rawValue, "level": newLevel.rawValue]
            if isReview {
                guard !newVenueID.isEmpty else { errorMessage = "Choose the venue the paper is for."; return }
                body = ["provider": engine.active.rawValue, "venue": newVenueID]
            } else if detail?.isSupervision == true {
                body["draft_type"] = newDraftType.rawValue
                body["focus"] = newFocus
            } else if detail?.isCorrections == true {
                body = ["provider": engine.active.rawValue]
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
            let body = ["provider": engine.active.rawValue, "instruction": text]
            let _: OK = try await backend.send("POST", "/api/exams/\(id)/revise", body)
            reviseText = ""
            await refreshList()
            await load(id)
            startPolling(id)
        } catch { errorMessage = error.localizedDescription }
    }

    func startPolling(_ id: String) {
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

    /// Reads where the PDF's sections, figures and tables are, off the main thread, once per PDF.
    func indexPDF() {
        guard let url = pdfURL, url != pdfIndexURL else { return }
        pdfIndexURL = url
        pdfIndex = nil
        Task {
            let index = await Task.detached(priority: .utility) { PDFIndex.build(url: url) }.value
            guard pdfIndexURL == url else { return }
            pdfIndex = index
        }
    }

    /// Opens the PDF at a section, figure, table or algorithm, with its heading or caption highlighted.
    func openPDF(at place: PDFIndex.Place, context: String) {
        openPDF(at: PageReference(label: String(place.page + 1), physical: true), highlighting: [place.text], context: context)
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
        if isCoursework { return await marking.save() }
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
}

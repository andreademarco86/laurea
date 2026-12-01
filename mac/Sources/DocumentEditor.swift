import AppKit
import SwiftUI

// Corrections checks and supervision feedback: plain section documents (a header, then text or list sections), laid
// out from the engine's DocSpec. The same editor serves both.

// MARK: - Start

struct DocStartView: View {
    @Environment(AppModel.self) private var model
    let detail: ExamDetail

    private var explanation: String {
        if detail.isCorrections {
            return "Laurea checks each correction you required in your report against this corrected version: done, partly done or not done, and where. The mark agreed at the viva stays as it is."
        }
        if detail.round > 1 {
            return "Laurea reads this draft with your earlier feedback in mind: what improved, what is still open, and the priorities for the next draft."
        }
        return "Laurea reads the draft as a supervisor would and drafts feedback for the student: where it stands for the level, the priorities for the next draft, comments by section and line edits."
    }

    var body: some View {
        @Bindable var model = model
        ScrollView {
            VStack(spacing: 18) {
                Image(systemName: detail.isCorrections ? "checklist" : "text.bubble")
                    .font(.system(size: 54, weight: .light))
                    .foregroundStyle(.secondary)
                Text(detail.status.original_name ?? detail.pdf).font(.title2.weight(.semibold))
                if detail.isSupervision && detail.round > 1 {
                    RoundCapsule(round: detail.round, label: "Draft \(detail.round)")
                }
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
                    Text(explanation)
                        .multilineTextAlignment(.center).foregroundStyle(.secondary).frame(maxWidth: 480)
                }
                if detail.isSupervision {
                    Picker("Level", selection: $model.newLevel) {
                        ForEach(Level.allCases) { Text($0.label).tag($0) }
                    }
                    .pickerStyle(.segmented)
                    .frame(width: 240)
                    .help("BSc, MSc or PhD: what the finished work is expected to reach")
                    Picker("Draft", selection: $model.newDraftType) {
                        ForEach(DraftType.allCases) { Text($0.label).tag($0) }
                    }
                    .pickerStyle(.segmented)
                    .frame(maxWidth: 480)
                    VStack(alignment: .leading, spacing: 4) {
                        Text("Focus (optional)").font(.caption).foregroundStyle(.secondary)
                        TextField("Focus", text: $model.newFocus,
                                  prompt: Text("e.g. the literature review, and whether the aims follow from it"), axis: .vertical)
                            .labelsHidden()
                            .lineLimit(2...4)
                    }
                    .frame(maxWidth: 480)
                }
                if detail.round > 1 {
                    ResponseAttachment(response: detail.response).frame(maxWidth: 560)
                }
                Button { Task { await model.examine() } } label: {
                    Text(detail.state == "new" ? (detail.isCorrections ? "Check Corrections" : "Give Feedback") : "Run Again")
                        .frame(minWidth: 180)
                }
                .buttonStyle(.borderedProminent)
                .controlSize(.large)
                .keyboardShortcut(.defaultAction)
                Text(detail.isSupervision
                     ? "An indicative grade stays in your internal notes and is never shown in the feedback."
                     : "The report is signed and dated when you export it.")
                    .font(.caption).foregroundStyle(.tertiary)
            }
            .padding(40)
            .frame(maxWidth: .infinity)
        }
    }
}

// MARK: - Editor

struct DocumentEditor: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        let d = model.docDraft ?? DocDraft()
        if let detail = model.detail, let spec = detail.doc_spec {
            Form {
                Section {
                    DocHeaderView(draft: d, detail: detail)
                    RoundsBar()
                }
                if let b = model.banner { BannerSection(banner: b) }
                DocDetailsSection(fields: spec.header, values: d.header).equatable()
                ForEach(spec.sections.filter { show($0, draft: d, round: detail.round) }, id: \.key) { s in
                    DocSectionView(spec: s, text: d.texts[s.key] ?? "", items: d.items[s.key] ?? [],
                                   kind: detail.kind ?? "").equatable()
                }
                if spec.declaration { DocDeclarationSection() }
                if let notes = detail.supervision { SupervisionNotesSection(notes: notes).equatable() }
            }
            .formStyle(.grouped)
            .sensoryFeedback(.success, trigger: model.saveCount)
        } else {
            ContentUnavailableView("This document's layout is unavailable", systemImage: "exclamationmark.triangle")
        }
    }

    /// Optional sections ("Since the last draft") appear from the second version on, or when they have content.
    private func show(_ s: DocSectionSpec, draft: DocDraft, round: Int) -> Bool {
        guard s.optional == true else { return true }
        return round > 1 || !(draft.texts[s.key] ?? "").isEmpty || !(draft.items[s.key] ?? []).isEmpty
    }
}

struct DocHeaderView: View {
    @Environment(AppModel.self) private var model
    let draft: DocDraft
    let detail: ExamDetail

    var body: some View {
        let student = draft.header["student"] ?? ""
        HStack(alignment: .center, spacing: 22) {
            ZStack {
                RoundedRectangle(cornerRadius: 18).fill(tint.gradient.opacity(0.18))
                Image(systemName: detail.isCorrections ? "checklist" : "text.bubble")
                    .font(.system(size: 34, weight: .medium))
                    .foregroundStyle(tint)
            }
            .frame(width: 92, height: 92)
            VStack(alignment: .leading, spacing: 8) {
                Text(student.isEmpty ? (detail.isCorrections ? "Corrections check" : "Feedback on a draft") : student)
                    .font(.title3.weight(.semibold)).lineLimit(2)
                Text(subtitle).foregroundStyle(.secondary).lineLimit(2)
                HStack(spacing: 8) {
                    if detail.isCorrections, let o = draft.header["outcome"], !o.isEmpty {
                        OutcomeCapsule(outcome: o)
                    }
                    if detail.isSupervision {
                        RoundCapsule(round: detail.round, label: "Draft \(detail.round)")
                    }
                    if let l = detail.status.level, let lv = Level(rawValue: l) { LevelCapsule(level: lv) }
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

    private var tint: Color {
        guard detail.isCorrections else { return .orange }
        let accepted = draft.header["outcome"]?.lowercased().contains("accepted") ?? false
        return accepted ? .green : .blue
    }

    private var subtitle: String {
        if detail.isCorrections { return draft.header["title"].flatMap { $0.isEmpty ? nil : $0 } ?? "Corrections check" }
        let what = draft.header["draft"] ?? ""
        return what.isEmpty ? (DraftType(rawValue: detail.status.draft_type ?? "")?.label ?? "Draft") : what
    }
}

struct DocDetailsSection: View, Equatable {
    @Environment(AppModel.self) private var model
    let fields: [DocHeaderField]
    let values: [String: String]

    static func == (a: Self, b: Self) -> Bool { a.fields == b.fields && a.values == b.values }

    var body: some View {
        Section("Details") {
            ForEach(fields, id: \.key) { f in
                if let choices = f.choices, !choices.isEmpty {
                    let current = values[f.key] ?? ""
                    Picker(f.label, selection: model.docHeader(f.key)) {
                        if !choices.contains(current) { Text(current.isEmpty ? "Not decided" : current).tag(current) }
                        ForEach(choices, id: \.self) { Text($0).tag($0) }
                    }
                } else {
                    BufferedField(f.label, key: "doc.header.\(f.key)", text: model.docHeader(f.key))
                }
            }
        }
    }
}

struct DocSectionView: View, Equatable {
    @Environment(AppModel.self) private var model
    let spec: DocSectionSpec
    let text: String
    let items: [TextItem]
    let kind: String

    static func == (a: Self, b: Self) -> Bool { a.spec == b.spec && a.text == b.text && a.items == b.items && a.kind == b.kind }

    /// What to write in each section, and how to add an item.
    private var guidance: (prompt: String, add: String, caption: String?) {
        switch spec.key {
        case "summary": ("What the corrected version changed, whether the corrections are complete, and the outcome", "", "80–200 words, no page references or marks.")
        case "substantial": ("(S1) Done: what was required. What changed and where (§x.y, p. N).", "Add Substantial Correction", "One item for each substantial correction in your report, in order.")
        case "minor": ("(C1) Done: what was required. What changed and where (p. N).", "Add Minor Correction", "One item for each minor correction in your report, in order.")
        case "new": ("A problem the corrections introduced, with its location", "Add New Issue", "Only problems the corrections introduced; leave empty if none.")
        case "further": ("What is still wrong, where, and what to do", "Add Further Correction", "Only when further corrections are required.")
        case "overview": ("Where the draft stands, written to the student", "", "100–250 words to the student. No marks or grades.")
        case "progress": ("What improved since the last draft, and which earlier priorities are still open", "", nil)
        case "priorities": ("What to do next and why it matters (§x.y, p. N)", "Add Priority", "Three to five, most important first.")
        case "comments": ("Section: what works and what to change", "Add Comment", nil)
        case "edits": ("p. N: the small fix", "Add Line Edit", "Five to fifteen small fixes.")
        case "questions": ("A question to talk through together", "Add Question", "Two to four.")
        default: ("", "Add", nil)
        }
    }

    var body: some View {
        let g = guidance
        Section {
            if let caption = g.caption {
                Text(caption).font(.caption).foregroundStyle(.secondary)
            }
            if spec.kind == "list" {
                BulletList(items: model.docItems(spec.key), prompt: g.prompt, addLabel: g.add, numbered: true)
            } else {
                BufferedField(spec.title, key: "doc.text.\(spec.key)", text: model.docText(spec.key), prompt: g.prompt,
                              axis: .vertical)
                    .labelsHidden()
                RefChips(text: text).equatable()
            }
        } header: {
            HStack {
                Text(spec.title)
                Spacer()
                if spec.kind == "list" {
                    Text(items.isEmpty ? "None" : "\(items.count)").font(.caption).monospacedDigit().foregroundStyle(.secondary)
                } else {
                    Text("\(wordCount(text)) words").font(.caption).monospacedDigit().foregroundStyle(.secondary)
                }
            }
        }
    }
}

/// A corrections report is signed and dated when it is exported.
struct DocDeclarationSection: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        let date = model.docDate
        Section("Declaration") {
            DatePicker("Date", selection: Binding(get: { DeclarationSection.df.date(from: date.wrappedValue) ?? .now },
                                                  set: { date.wrappedValue = DeclarationSection.df.string(from: $0) }),
                       displayedComponents: .date)
            Text(date.wrappedValue.isEmpty ? "Dated on the day you export, unless you pick a date. Your signature is added at export."
                 : "Your signature is added when you export.")
                .font(.caption).foregroundStyle(.secondary)
        }
    }
}

/// For the supervisor only: the indicative grade band and each reader's view. Never part of the feedback.
struct SupervisionNotesSection: View, Equatable {
    let notes: SupervisionNotes

    private let roles = ["methods", "field", "holistic"]

    var body: some View {
        Section {
            DisclosureGroup("Internal notes") {
                VStack(alignment: .leading, spacing: 12) {
                    if let ind = notes.indicative {
                        HStack(alignment: .firstTextBaseline, spacing: 10) {
                            Text(ind.grade)
                                .font(.title3.weight(.bold))
                                .padding(.horizontal, 10).padding(.vertical, 2)
                                .background(Color.orange.opacity(0.15), in: .rect(cornerRadius: 6))
                            VStack(alignment: .leading, spacing: 2) {
                                Text("Indicative grade if submitted as it stands").font(.callout.weight(.semibold))
                                Text(PanelReview.plain(ind.reason)).font(.callout).foregroundStyle(.secondary)
                                    .textSelection(.enabled)
                            }
                        }
                    }
                    Grid(alignment: .topLeading, horizontalSpacing: 12, verticalSpacing: 6) {
                        ForEach(roles, id: \.self) { role in
                            if let note = notes.notes[role], !note.isEmpty {
                                GridRow {
                                    Text(role.capitalized).fontWeight(.semibold).frame(width: 84, alignment: .leading)
                                    Text(PanelReview.plain(note)).foregroundStyle(.secondary).textSelection(.enabled)
                                        .frame(maxWidth: .infinity, alignment: .leading)
                                }
                                .font(.callout)
                            }
                        }
                    }
                    Text("For you only: never included in the feedback or its Word copy.")
                        .font(.caption).foregroundStyle(.secondary)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.top, 8)
            }
        }
    }
}

import AppKit
import SwiftUI

// Marking a cohort's coursework: the brief, the rubric, the submissions (real names stay on this Mac; the marker
// sees codes), the marks table, flags for the tutor, and the Excel export.

struct CourseworkView: View {
    @Environment(AppModel.self) private var model
    let detail: CourseworkDetail

    var body: some View {
        Form {
            Section { CourseworkHeader(detail: detail) }
            if let b = model.banner { BannerSection(banner: b) }
            if let m = detail.message, !m.isEmpty {
                Section {
                    Label(m, systemImage: detail.phase == "error" ? "exclamationmark.triangle.fill" : "info.circle")
                        .foregroundStyle(detail.phase == "error" ? Color.orange : Color.secondary)
                        .textSelection(.enabled)
                }
            }
            BriefSection(detail: detail)
            RubricEditorSection(detail: detail)
            SubmissionsSection(detail: detail)
            if !detail.students.isEmpty {
                MarksTableSection(detail: detail)
            }
            FlagsSection(detail: detail)
        }
        .formStyle(.grouped)
        .navigationTitle(detail.title)
        .navigationSubtitle("\(detail.students.count) students · \(detail.students.count - detail.unmarked) marked")
        .sheet(isPresented: Binding(get: { model.marking.showBriefEditor }, set: { model.marking.showBriefEditor = $0 })) {
            BriefEditorSheet()
        }
    }
}

struct CourseworkHeader: View {
    @Environment(AppModel.self) private var model
    let detail: CourseworkDetail

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            ItemHeader(title: detail.title,
                       subtitle: "\(detail.students.count) submission\(detail.students.count == 1 ? "" : "s") · \(detail.students.count - detail.unmarked) marked · marked out of \(Fmt.mark(detail.markTotal))") {
                HeaderTile(icon: "tablecells", tint: .mint)
            } pills: {
                if detail.rubric.confirmed == true {
                    Pill(text: "Rubric confirmed", icon: "checkmark.seal.fill", tint: .green)
                } else {
                    Pill(text: "Rubric to confirm", icon: "exclamationmark.circle", tint: .orange)
                }
                Pill(text: detail.depth == "thorough" ? "Thorough marking" : "Light marking", icon: "gauge.with.dots.needle.33percent", tint: .secondary)
                    .help("Change it beside Mark All")
            }
            if detail.running, let p = detail.progress {
                VStack(alignment: .leading, spacing: 4) {
                    if p.total > 0 {
                        ProgressView(value: Double(p.done), total: Double(max(p.total, 1))).progressViewStyle(.linear)
                    } else {
                        ProgressView().progressViewStyle(.linear)
                    }
                    HStack {
                        Text(p.phase + "…").font(.callout).foregroundStyle(.secondary)
                        Spacer()
                        Button("Stop", role: .destructive) { Task { await model.marking.stop() } }
                    }
                }
            }
        }
    }
}

struct BriefSection: View {
    @Environment(AppModel.self) private var model
    let detail: CourseworkDetail

    var body: some View {
        Section {
            DisclosureGroup("Assignment brief") {
                ScrollView {
                    Text(detail.task).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading)
                }
                .frame(maxHeight: 220)
                HStack {
                    Spacer()
                    Button("Edit Brief…") {
                        model.marking.briefTitleDraft = detail.title
                        model.marking.briefDraft = detail.task
                        model.marking.showBriefEditor = true
                    }
                    .disabled(detail.running)
                }
            }
        }
    }
}

struct RubricEditorSection: View {
    @Environment(AppModel.self) private var model
    let detail: CourseworkDetail

    var body: some View {
        @Bindable var model = model
        Section {
            if model.marking.rubricDraft.isEmpty {
                HStack {
                    Text("One overall mark out of")
                    TextField("Total", value: Binding(get: { model.marking.rubricTotal }, set: { model.marking.rubricTotal = $0; model.marking.rubricEdited = true }),
                              format: .number)
                        .frame(width: 70).multilineTextAlignment(.trailing)
                    Spacer()
                }
            } else {
                ForEach(Array(model.marking.rubricDraft.enumerated()), id: \.offset) { i, section in
                    HStack(spacing: 10) {
                        TextField("Section", text: Binding(get: { model.marking.rubricDraft.indices.contains(i) ? model.marking.rubricDraft[i].name : "" },
                                                           set: { if model.marking.rubricDraft.indices.contains(i) { model.marking.rubricDraft[i].name = $0; model.marking.rubricEdited = true } }))
                        Text("out of").foregroundStyle(.secondary)
                        TextField("Max", value: Binding(get: { model.marking.rubricDraft.indices.contains(i) ? model.marking.rubricDraft[i].max : 0 },
                                                        set: { if model.marking.rubricDraft.indices.contains(i) { model.marking.rubricDraft[i].max = $0; model.marking.rubricEdited = true } }),
                                  format: .number)
                            .frame(width: 60).multilineTextAlignment(.trailing)
                        Button(role: .destructive) { model.marking.rubricDraft.remove(at: i); model.marking.rubricEdited = true } label: {
                            Image(systemName: "minus.circle")
                        }
                        .buttonStyle(.borderless).foregroundStyle(.secondary).help("Remove this section")
                    }
                    .help(section.criteria ?? "")
                }
                HStack {
                    Text("Total").fontWeight(.semibold)
                    Spacer()
                    Text(Fmt.mark(model.marking.rubricDraft.reduce(0) { $0 + $1.max })).monospacedDigit().fontWeight(.semibold)
                }
            }
            HStack(spacing: 10) {
                Button { model.marking.rubricDraft.append(RubricSection(key: "new\(model.marking.rubricDraft.count + 1)", name: "", max: 10)); model.marking.rubricEdited = true } label: {
                    Label("Add Section", systemImage: "plus.circle")
                }
                .buttonStyle(.borderless)
                Spacer()
                Button("Read from Brief") { Task { await model.marking.extractRubric() } }
                    .disabled(detail.running)
                    .help("Read the marking sections and their maximum marks from the brief")
                if detail.rubric.confirmed != true || model.marking.rubricEdited {
                    Button("Confirm Rubric") { Task { await model.marking.saveRubric(confirm: true) } }
                        .buttonStyle(.borderedProminent)
                        .disabled(detail.running || model.marking.rubricDraft.contains { $0.name.trimmingCharacters(in: .whitespaces).isEmpty || $0.max <= 0 })
                }
            }
        } header: {
            Text("Rubric")
        } footer: {
            Text(rubricCaption).font(.caption).foregroundStyle(.secondary)
        }
    }

    private var rubricCaption: String {
        if detail.phase == "rubric" { return "Reading the rubric from the brief…" }
        switch detail.rubric.source {
        case "task": return "Read from the brief. Check the sections and marks, then confirm: every student is marked on the confirmed rubric. Changing it later clears the marks it affects."
        case "general": return "The brief gives no marks per section, so each student gets one overall mark. Add sections if you prefer, then confirm."
        default: return "Confirm the rubric before marking: every student is marked on it."
        }
    }
}

struct SubmissionsSection: View {
    @Environment(AppModel.self) private var model
    let detail: CourseworkDetail

    var body: some View {
        Section {
            if detail.students.isEmpty {
                Text("Add the submissions: a folder exported from your VLE (one folder or file per student), zip files, or the students' files. PDF, Word, notebooks, code and text are read.")
                    .font(.callout).foregroundStyle(.secondary)
            }
            ForEach(detail.students) { s in
                HStack(spacing: 10) {
                    Text(s.code).font(.caption.monospacedDigit()).foregroundStyle(.secondary).frame(width: 34, alignment: .leading)
                        .help("The marker sees this code, not the name")
                    StudentNameField(code: s.code, name: s.name)
                    Spacer()
                    if s.truncated == true {
                        Image(systemName: "text.badge.minus").foregroundStyle(.orange).help("Very long: some files are shortened or left out for marking")
                    }
                    if !(s.unread ?? []).isEmpty {
                        Image(systemName: "doc.badge.ellipsis").foregroundStyle(.orange)
                            .help("Not read as text: " + (s.unread ?? []).joined(separator: ", "))
                    }
                    Text("\((s.files ?? []).count) file\((s.files ?? []).count == 1 ? "" : "s")")
                        .font(.caption).foregroundStyle(.secondary)
                        .help((s.files ?? []).joined(separator: "\n"))
                    Button { model.marking.reveal(s.code) } label: { Image(systemName: "folder") }
                        .buttonStyle(.borderless).help("Show this student's files in Finder")
                    Button(role: .destructive) { Task { await model.marking.removeStudents([s.code]) } } label: { Image(systemName: "minus.circle") }
                        .buttonStyle(.borderless).foregroundStyle(.secondary).help("Remove this submission")
                        .disabled(detail.running)
                }
            }
        } header: {
            HStack {
                Text("Submissions")
                Spacer()
                Button { model.marking.addSubmissions() } label: { Label("Add Submissions…", systemImage: "plus") }
                    .buttonStyle(.borderless).disabled(detail.running)
            }
        } footer: {
            Text("Names, student numbers and email addresses stay on this Mac: each submission is sent for marking with a code such as S01.")
                .font(.caption).foregroundStyle(.secondary)
        }
    }
}

/// A student's name, saved on Return (it is also the name replaced by a code in what the marker sees).
struct StudentNameField: View {
    @Environment(AppModel.self) private var model
    let code: String
    let name: String

    var body: some View {
        let buffer = model.buffer("cw.name.\(code)", Binding(get: { name }, set: { _ in }))
        TextField("Name", text: Binding(get: { buffer.text }, set: { buffer.text = $0 }))
            .textFieldStyle(.plain)
            .onSubmit { commit(buffer.text) }
            .help("Edit the name and press Return")
    }

    private func commit(_ text: String) {
        let t = text.trimmingCharacters(in: .whitespaces)
        if !t.isEmpty && t != name { Task { await model.marking.renameStudent(code, to: t) } }
    }
}

struct MarksTableSection: View {
    @Environment(AppModel.self) private var model
    let detail: CourseworkDetail

    private let nameWidth: CGFloat = 170
    private let markWidth: CGFloat = 64

    var body: some View {
        Section {
            ScrollView(.horizontal) {
                Grid(alignment: .leading, horizontalSpacing: 10, verticalSpacing: 8) {
                    GridRow {
                        Text("Student").frame(width: nameWidth, alignment: .leading)
                        ForEach(detail.sections) { s in
                            Text(detail.hasSections ? "\(s.name)\n/\(Fmt.mark(s.max))" : "Mark\n/\(Fmt.mark(s.max))")
                                .lineLimit(2).frame(width: markWidth, alignment: .trailing).help(s.criteria ?? s.name)
                        }
                        if detail.hasSections {
                            Text("Total\n/\(Fmt.mark(detail.markTotal))").frame(width: markWidth, alignment: .trailing)
                        }
                        Text("Feedback (50 words at most)").frame(minWidth: 320, alignment: .leading)
                        Text("")
                    }
                    .font(.caption.weight(.semibold)).foregroundStyle(.secondary)
                    Divider()
                    ForEach(detail.students) { s in
                        MarkRow(student: s, detail: detail, nameWidth: nameWidth, markWidth: markWidth)
                    }
                }
                .padding(.vertical, 4)
            }
        } header: {
            HStack {
                Text("Marks")
                Spacer()
                if detail.running && detail.phase == "marking" {
                    ProgressView().controlSize(.small)
                } else if !detail.students.isEmpty {
                    Picker("Marking", selection: model.marking.depth) {
                        Text("Light").tag("light")
                        Text("Thorough").tag("thorough")
                    }
                    .pickerStyle(.segmented)
                    .labelsHidden()
                    .fixedSize()
                    .disabled(detail.running)
                    .help("Light (the default) marks each submission with a faster, lighter engine setting, which suits most coursework. Thorough uses the model and effort chosen in Settings, as for an examination.")
                }
                if !detail.running && detail.unmarked > 0 {
                    Button { Task { await model.marking.mark() } } label: {
                        Label(detail.unmarked == detail.students.count ? "Mark All \(detail.unmarked)" : "Mark Remaining \(detail.unmarked)",
                              systemImage: "checkmark.rectangle.stack")
                    }
                    .buttonStyle(.borderedProminent)
                    .disabled(detail.running || detail.rubric.confirmed != true)
                    .help(detail.rubric.confirmed == true ? "Mark every unmarked submission against the rubric" : "Confirm the rubric first")
                }
                Button { Task { await model.marking.export() } } label: { Label("Export Excel…", systemImage: "square.and.arrow.up") }
                    .disabled(detail.running || detail.students.count == detail.unmarked)
            }
        } footer: {
            Text("Each submission is marked on its own against the confirmed rubric (Light marking uses a faster engine setting; choose Thorough for demanding work); then the whole cohort's marks are compared. Edit any mark or feedback; right-click a student to mark them again.")
                .font(.caption).foregroundStyle(.secondary)
        }
    }
}

struct MarkRow: View {
    @Environment(AppModel.self) private var model
    let student: CWStudent
    let detail: CourseworkDetail
    let nameWidth: CGFloat
    let markWidth: CGFloat

    var body: some View {
        let m = model.marking.marks[student.code]
        let flags = (m?.flags ?? []) + (detail.moderation[student.code].map { ["Moderation: " + $0] } ?? [])
            + similar
        GridRow {
            HStack(spacing: 6) {
                stateIcon
                Text(student.name).lineLimit(1)
            }
            .frame(width: nameWidth, alignment: .leading)
            ForEach(detail.sections) { s in
                TextField("–", text: model.marking.markBinding(student.code, s.key))
                    .multilineTextAlignment(.trailing).monospacedDigit()
                    .frame(width: markWidth)
                    .help(m?.reasons?[s.key] ?? "")
            }
            if detail.hasSections {
                Text(m?.total.map { Fmt.mark($0) } ?? "–").monospacedDigit().fontWeight(.semibold)
                    .frame(width: markWidth, alignment: .trailing)
            }
            let words = wordCount(m?.feedback ?? "")
            TextField("Feedback", text: model.marking.feedbackBinding(student.code), axis: .vertical)
                .lineLimit(1...4)
                .frame(minWidth: 320)
                .foregroundStyle(words > 50 ? Color.orange : Color.primary)
                .help(words > 50 ? "\(words) words: keep it to 50" : "")
            Image(systemName: "flag.fill").foregroundStyle(.orange)
                .opacity(flags.isEmpty ? 0 : 1)
                .help(flags.joined(separator: "\n"))
        }
        .contextMenu {
            Button("Mark Again") { Task { await model.marking.mark([student.code]) } }
                .disabled(detail.running || detail.rubric.confirmed != true)
            Button("Show Files in Finder") { model.marking.reveal(student.code) }
        }
    }

    private var similar: [String] {
        detail.similar.compactMap { p in
            let other = p.a == student.code ? p.b : p.b == student.code ? p.a : nil
            guard let other, let name = detail.students.first(where: { $0.code == other })?.name else { return nil }
            return "Very similar to \(name)'s submission (\(Int(p.score * 100))% of passages shared)"
        }
    }

    @ViewBuilder private var stateIcon: some View {
        switch student.state {
        case "running": ProgressView().controlSize(.mini)
        case "done": Image(systemName: m?.edited == true ? "pencil.circle.fill" : "checkmark.circle.fill")
            .foregroundStyle(m?.edited == true ? Color.blue : Color.green)
            .help(m?.edited == true ? "Marked, and edited by you" : "Marked")
        case "error": Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange).help("Could not be marked: mark again, or mark it yourself")
        default: Image(systemName: "circle.dashed").foregroundStyle(.secondary).help("Not marked yet")
        }
    }

    private var m: CWMarks? { model.marking.marks[student.code] }
}

struct FlagsSection: View {
    let detail: CourseworkDetail

    var body: some View {
        let names = Dictionary(uniqueKeysWithValues: detail.students.map { ($0.code, $0.name) })
        let moderation = detail.moderation.sorted { $0.key < $1.key }
        if !detail.similar.isEmpty || !moderation.isEmpty {
            Section {
                ForEach(detail.similar, id: \.self) { p in
                    Label("\(names[p.a] ?? p.a) and \(names[p.b] ?? p.b): very similar submissions (\(Int(p.score * 100))% of passages shared). Look at both before drawing any conclusion.",
                          systemImage: "doc.on.doc")
                }
                ForEach(moderation, id: \.key) { code, note in
                    Label("\(names[code] ?? code): \(note)", systemImage: "scalemass")
                }
            } header: {
                Text("For You to Check")
            } footer: {
                Text("Similar submissions are found on this Mac; moderation notes compare each mark with the rest of the cohort. They are prompts to look, never verdicts, and no mark is changed.")
                    .font(.caption).foregroundStyle(.secondary)
            }
        }
    }
}

// MARK: - New assignment and brief

struct NewCourseworkSheet: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        @Bindable var model = model
        let briefFile = model.marking.newFile
        VStack(alignment: .leading, spacing: 12) {
            Text("New Coursework Marking").font(.headline)
            Text("Give the assignment's brief, with its marking rubric if it has one. Laurea reads the rubric for you to confirm, then marks each submission against it.")
                .font(.callout).foregroundStyle(.secondary)
            TextField("Title", text: $model.marking.newTitle, prompt: Text("e.g. CS2101 Lab 3"))
            HStack {
                Text(briefFile.map { "Brief: \($0.lastPathComponent)" } ?? "Paste the brief below, or choose its file.")
                    .font(.caption).foregroundStyle(.secondary)
                Spacer()
                if briefFile != nil {
                    Button("Remove") { model.marking.newFile = nil }
                }
                Button("Choose File…") {
                    let panel = NSOpenPanel()
                    panel.allowedContentTypes = [.pdf, .plainText, .init(filenameExtension: "md")!, .init(filenameExtension: "docx")!]
                    panel.message = "Choose the assignment brief: a PDF, Word, Markdown or text file"
                    if panel.runModal() == .OK { model.marking.newFile = panel.url }
                }
            }
            TextEditor(text: $model.marking.newBrief)
                .font(.body).frame(minHeight: 200)
                .scrollContentBackground(.hidden).padding(6)
                .background(.background, in: .rect(cornerRadius: 6))
                .overlay(RoundedRectangle(cornerRadius: 6).stroke(.separator))
                .disabled(briefFile != nil)
                .opacity(briefFile != nil ? 0.5 : 1)
            HStack {
                Spacer()
                Button("Cancel", role: .cancel) { dismiss() }.keyboardShortcut(.cancelAction)
                Button("Create") {
                    Task { await model.marking.create(title: model.marking.newTitle, brief: model.marking.newBrief, briefFile: briefFile) }
                }
                .keyboardShortcut(.defaultAction)
                .disabled(model.isSaving || (briefFile == nil && model.marking.newBrief.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty))
            }
        }
        .padding(20)
        .frame(width: 560)
    }
}

struct BriefEditorSheet: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        @Bindable var model = model
        VStack(alignment: .leading, spacing: 12) {
            Text("Edit Brief").font(.headline)
            TextField("Title", text: $model.marking.briefTitleDraft)
            TextEditor(text: $model.marking.briefDraft)
                .font(.body).frame(minHeight: 260)
                .scrollContentBackground(.hidden).padding(6)
                .background(.background, in: .rect(cornerRadius: 6))
                .overlay(RoundedRectangle(cornerRadius: 6).stroke(.separator))
            Text("Submissions marked already keep their marks. Mark them again if the brief's changes matter.")
                .font(.caption).foregroundStyle(.secondary)
            HStack {
                Spacer()
                Button("Cancel", role: .cancel) { dismiss() }.keyboardShortcut(.cancelAction)
                Button("Save") { Task { await model.marking.updateBrief(title: model.marking.briefTitleDraft, brief: model.marking.briefDraft); dismiss() } }
                    .keyboardShortcut(.defaultAction)
                    .disabled(model.marking.briefDraft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
            }
        }
        .padding(20)
        .frame(width: 600)
    }
}

// MARK: - Sidebar

struct CourseworkRow: View {
    let coursework: CourseworkSummary
    @Environment(\.backgroundProminence) private var prominence

    var body: some View {
        let secondary = prominence == .increased ? AnyShapeStyle(Color.white.opacity(0.85)) : AnyShapeStyle(.secondary)
        VStack(alignment: .leading, spacing: 2) {
            Text(coursework.title).font(.headline).lineLimit(1)
            HStack(spacing: 6) {
                if coursework.state == "running" {
                    ProgressView().controlSize(.mini).tint(prominence == .increased ? .white : nil)
                    Text(coursework.progress?.phase ?? "Working…").lineLimit(1)
                } else if coursework.students == 0 {
                    Text("No submissions yet")
                } else {
                    Text("\(coursework.marked) of \(coursework.students) marked")
                    if ["error", "interrupted"].contains(coursework.state) {
                        Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(prominence == .increased ? Color.white : Color.orange)
                    }
                }
                Spacer()
            }
            .font(.caption)
            .foregroundStyle(secondary)
        }
        .padding(.vertical, 3)
    }
}

import AppKit
import SwiftUI

struct SettingsView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        @Bindable var model = model
        let s = $model.settings
        TabView(selection: $model.settingsTab) {
            Form {
                Section("Examiner") {
                    TextField("Name", text: Binding(get: { s.wrappedValue.examiner_name ?? "" }, set: { s.wrappedValue.examiner_name = $0; scheduleSave() }),
                              prompt: Text("Your name, as it should appear on reports"))
                    TextField("Institution", text: Binding(get: { s.wrappedValue.institution ?? "" }, set: { s.wrappedValue.institution = $0; scheduleSave() }),
                              prompt: Text("Your university or institution"))
                    SignatureField()
                }
                filesSection
            }
            .formStyle(.grouped)
            .tabItem { Label("General", systemImage: "gearshape") }
            .tag("general")

            Form {
                MarkingSchemeSection(scheme: Binding(
                    get: { s.wrappedValue.marking_scheme ?? Scheme.defaults },
                    set: { s.wrappedValue.marking_scheme = $0; if Scheme.isValid($0) { scheduleSave() } }))
                GradingScaleSection(scale: Binding(
                    get: { s.wrappedValue.grading_scale ?? s.wrappedValue.grading_presets?.first ?? GradingScale(name: "", bands: []) },
                    set: { s.wrappedValue.grading_scale = $0; if $0.isValid { scheduleSave() } }),
                                    presets: s.wrappedValue.grading_presets ?? [])
                Section {
                    LabeledContent("Summary length") {
                        HStack(spacing: 8) {
                            Text("\(s.wrappedValue.summary_words ?? 350) words").monospacedDigit()
                                .contentTransition(.numericText(value: Double(s.wrappedValue.summary_words ?? 350)))
                                .animation(.default, value: s.wrappedValue.summary_words)
                            Stepper("Summary length", value: Binding(get: { s.wrappedValue.summary_words ?? 350 },
                                                                     set: { s.wrappedValue.summary_words = $0; scheduleSave() }),
                                    in: 50...1000, step: 25)
                                .labelsHidden()
                        }
                    }
                    if (s.wrappedValue.summary_words ?? 350) != 350 {
                        Button("Restore Default (350 words)") { s.wrappedValue.summary_words = 350; scheduleSave() }
                            .buttonStyle(.link)
                    }
                } header: {
                    Text("Report")
                } footer: {
                    Text("The summary aims for close to this length and never exceeds it. Applies to new examinations.")
                        .font(.caption).foregroundStyle(.secondary)
                }
            }
            .formStyle(.grouped)
            .tabItem { Label("Marking", systemImage: "chart.bar.doc.horizontal") }
            .tag("marking")

            Form {
                EngineSection()
            }
            .formStyle(.grouped)
            .tabItem { Label("Engine", systemImage: "cpu") }
            .tag("engine")
        }
        // Fixed size with scrolling forms: tall content never pushes the window off screen.
        .frame(width: 540, height: 620)
        .task { await model.loadSettings(); await model.engine.load() }
    }

    private var filesSection: some View {
        Section("Files") {
            LabeledContent("Examinations") {
                Button("Show in Finder") { NSWorkspace.shared.open(model.backend.examsDir) }.buttonStyle(.link)
            }
            LabeledContent("Examining standards") {
                Button("Show in Finder") { if let url = model.standardsURL { NSWorkspace.shared.activateFileViewerSelecting([url]) } }.buttonStyle(.link)
            }
            LabeledContent("Calibration notes") {
                Button("Open") { model.calibration.openNotes() }.buttonStyle(.link)
            }
            if let u = model.settings.skill_updated {
                LabeledContent("Standards last updated", value: u)
            }
        }
    }

    private func scheduleSave() {
        model.settingsSaveTask?.cancel()
        model.settingsSaveTask = Task {
            try? await Task.sleep(for: .milliseconds(600))
            guard !Task.isCancelled else { return }
            await model.saveSettings()
        }
    }
}

/// Criterion weights. Each weight is that criterion's maximum mark; the criteria and the viva add up to 100.
struct MarkingSchemeSection: View {
    @Binding var scheme: [String: Int]

    static let colors: [String: Color] = ["a": .blue, "b": .indigo, "c": .purple, "d": .pink, "e": .orange, "viva": .teal]

    var total: Int { CRITERIA.reduce(0) { $0 + (scheme[$1.key] ?? 0) } + (scheme["viva"] ?? 0) }

    var body: some View {
        Section {
            SchemeBar(scheme: scheme)
                .padding(.vertical, 4)
            ForEach(CRITERIA, id: \.key) { c in
                row(key: c.key, label: "(\(c.key)) \(c.name)", range: 1...60)
            }
            row(key: "viva", label: "Viva", range: 0...40)
            LabeledContent {
                HStack(spacing: 6) {
                    Image(systemName: total == 100 ? "checkmark.circle.fill" : "exclamationmark.triangle.fill")
                    Text(total == 100 ? "100%" : "\(total)% – must be 100%")
                        .monospacedDigit()
                }
                .foregroundStyle(total == 100 ? Color.green : Color.orange)
                .contentTransition(.numericText(value: Double(total)))
                .animation(.default, value: total)
            } label: {
                Text("Total").fontWeight(.semibold)
            }
            if scheme != Scheme.defaults {
                Button("Restore Default Weights") { scheme = Scheme.defaults }
                    .buttonStyle(.link)
            }
        } header: {
            Text("Marking Scheme")
        } footer: {
            Text("Each weight is that criterion's maximum mark, so the dissertation is marked out of \(100 - (scheme["viva"] ?? 0)) and the viva out of \(scheme["viva"] ?? 0). Changes apply to new examinations; finished reports keep the scheme they were marked with, and your calibration carries over.")
                .font(.caption).foregroundStyle(.secondary)
        }
    }

    private func row(key: String, label: String, range: ClosedRange<Int>) -> some View {
        let value = Binding(get: { scheme[key] ?? 0 }, set: { scheme[key] = min(max($0, range.lowerBound), range.upperBound) })
        return LabeledContent {
            HStack(spacing: 8) {
                Circle().fill(Self.colors[key] ?? .gray).frame(width: 8, height: 8)
                Text("\(value.wrappedValue)%")
                    .monospacedDigit()
                    .frame(minWidth: 40, alignment: .trailing)
                    .contentTransition(.numericText(value: Double(value.wrappedValue)))
                    .animation(.default, value: value.wrappedValue)
                Stepper(label, value: value, in: range).labelsHidden()
            }
        } label: {
            Text(label).lineLimit(1)
        }
    }
}

/// The institution's grading scale. The examiners decide a grade for each criterion, then a mark within its range.
struct GradingScaleSection: View {
    @Binding var scale: GradingScale
    let presets: [GradingScale]

    var body: some View {
        Section {
            Picker("Institution scale", selection: Binding(
                get: { presets.first { $0.bands == scale.bands }?.name ?? "Custom" },
                set: { name in if let p = presets.first(where: { $0.name == name }) { scale = p } })) {
                    ForEach(presets, id: \.name) { Text($0.name).tag($0.name) }
                    if !presets.contains(where: { $0.bands == scale.bands }) { Text("Custom").tag("Custom") }
                }
            ForEach(scale.bands.indices, id: \.self) { i in
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    TextField("Grade", text: Binding(get: { scale.bands[i].grade },
                                                     set: { scale.bands[i].grade = $0; scale.name = "Custom" }))
                        .labelsHidden().frame(width: 92)
                    Group {
                        if i == scale.bands.count - 1 {
                            Text("0")
                        } else {
                            TextField("From", value: Binding(get: { scale.bands[i].min },
                                                             set: { scale.bands[i].min = $0; scale.name = "Custom" }), format: .number)
                                .labelsHidden().multilineTextAlignment(.trailing)
                        }
                    }
                    .monospacedDigit().frame(width: 34, alignment: .trailing)
                    Text("– \(scale.top(i))%").monospacedDigit().foregroundStyle(.secondary).frame(width: 52, alignment: .leading)
                    TextField("Meaning", text: Binding(get: { scale.bands[i].meaning },
                                                       set: { scale.bands[i].meaning = $0; scale.name = "Custom" }),
                              prompt: Text("What this grade means"), axis: .vertical)
                        .labelsHidden()
                    Button(role: .destructive) {
                        scale.bands.remove(at: i); scale.name = "Custom"
                        if let last = scale.bands.indices.last { scale.bands[last].min = 0 }
                    } label: { Image(systemName: "minus.circle") }
                        .buttonStyle(.borderless).foregroundStyle(.secondary)
                        .disabled(scale.bands.count <= 2)
                        .help("Remove this grade")
                }
            }
            Button {
                // Split the lowest band: the new grade sits just above the bottom one.
                let lowTop = scale.top(scale.bands.count - 1)
                scale.bands.insert(GradingScale.Band(grade: "New", min: max(1, lowTop / 2), meaning: ""), at: scale.bands.count - 1)
                scale.name = "Custom"
            } label: { Label("Add Grade", systemImage: "plus.circle") }
                .buttonStyle(.borderless)
                .disabled(scale.bands.count >= 10)
            if !scale.isValid {
                Label("Each grade needs a unique name, and the lower bounds must fall from highest to 0%.", systemImage: "exclamationmark.triangle.fill")
                    .font(.caption).foregroundStyle(.orange)
            }
        } header: {
            Text("Grading Scale")
        } footer: {
            Text("The examiners decide the grade the evidence supports for each criterion, then give a mark within its range. Mark the usual starting grade in its meaning. Laurea shows the grade beside the total; the report gives marks only. Applies to new examinations.")
                .font(.caption).foregroundStyle(.secondary)
        }
    }
}

/// A single proportional bar showing how the 100 marks are shared.
struct SchemeBar: View {
    let scheme: [String: Int]

    var body: some View {
        let keys = CRITERIA.map(\.key) + ["viva"]
        let total = max(1, keys.reduce(0) { $0 + (scheme[$1] ?? 0) })
        GeometryReader { geo in
            HStack(spacing: 2) {
                ForEach(keys, id: \.self) { k in
                    let w = scheme[k] ?? 0
                    if w > 0 {
                        RoundedRectangle(cornerRadius: 3)
                            .fill((MarkingSchemeSection.colors[k] ?? .gray).gradient)
                            .overlay(Text(k == "viva" ? "viva" : k).font(.caption2.weight(.semibold)).foregroundStyle(.white).lineLimit(1).minimumScaleFactor(0.5))
                            .frame(width: max(4, (geo.size.width - CGFloat(keys.count) * 2) * CGFloat(w) / CGFloat(total)))
                    }
                }
            }
            .animation(.spring(duration: 0.35), value: scheme)
        }
        .frame(height: 22)
        .accessibilityLabel("Marking scheme proportions")
    }
}

/// Select which signed-in subscription runs examinations and teaching.
struct EngineSection: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        let active = model.engine.active
        Section {
            ForEach(Engine.allCases) { engine in
                SubscriptionRow(engine: engine, selected: engine == active)
            }
            if model.engine.ready {
                let list = model.engine.models[active.rawValue]?.models ?? []
                let selected = model.settings.model ?? ""
                let availableEfforts = list.first { $0.id == selected }?.efforts ?? []
                let defaults = active.defaultEfforts
                let efforts = [Engine.adaptiveEffort] + (availableEfforts.isEmpty ? defaults : availableEfforts)
                if !list.isEmpty {
                    Picker("Model", selection: Binding(
                        get: { selected },
                        set: { id in Task { await model.engine.choose(active, model: id) } })) {
                            Text("Engine default").tag("")
                            if !selected.isEmpty && !list.contains(where: { $0.id == selected }) {
                                Text(selected).tag(selected)
                            }
                            ForEach(list) { Text($0.name).tag($0.id) }
                        }
                } else if model.engine.loadingModels.contains(active.rawValue) {
                    LabeledContent("Loading models") { ProgressView().controlSize(.small) }
                } else if let error = model.engine.models[active.rawValue]?.error {
                    Text(error).font(.caption).foregroundStyle(.secondary)
                }
                Picker("Thoroughness", selection: Binding(
                    get: { model.settings.effort ?? Engine.defaultEffort },
                    set: { effort in Task { await model.engine.choose(active, effort: effort) } })) {
                        if let current = model.settings.effort, !efforts.contains(current) {
                            Text(Engine.effortLabel(current)).tag(current)
                        }
                        ForEach(efforts, id: \.self) { Text(Engine.effortLabel($0)).tag($0) }
                    }
                if model.settings.effort == Engine.adaptiveEffort {
                    Text("Uses extra reasoning for disputed marks or conflicting evidence.")
                        .font(.caption).foregroundStyle(.secondary)
                }
                Link("\(active.label) data controls", destination: active.dataControlsURL)
            }
            let others = Engine.allCases.filter { $0 != active && model.engine.status?.providers[$0.rawValue]?.signed_in == true }
            Toggle(isOn: model.secondOpinion) {
                Text("Second opinion from another engine")
                Text(others.isEmpty
                     ? "When you are also signed in to another engine, it independently checks the points the panel disagreed on."
                     : "\(others.map(\.label).joined(separator: " or ")) independently checks the points the panel disagreed on, using that subscription.")
            }
        } header: {
            Text("Examination Engine")
        } footer: {
            Text("Reports and teaching use your signed-in subscription and its usage limits. The provider’s training and retention settings apply to the data sent during each run.")
        }
    }
}

private struct SubscriptionRow: View {
    @Environment(AppModel.self) private var model
    let engine: Engine
    let selected: Bool

    var body: some View {
        let status = model.engine.status?.providers[engine.rawValue]
        let signingIn = status?.sign_in?.state == "running"
        let installed = status?.installed == true
        let ready = status?.signed_in == true
        VStack(alignment: .leading, spacing: 5) {
            HStack(spacing: 10) {
                Button {
                    Task { await model.engine.choose(engine) }
                } label: {
                    Label(engine.label, systemImage: selected ? "largecircle.fill.circle" : "circle")
                        .fontWeight(selected ? .semibold : .regular)
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(selected ? .isSelected : [])
                Spacer()
                if status?.installing?.state == "running" || status == nil {
                    ProgressView().controlSize(.small)
                } else if !installed {
                    Button(status?.installing?.state == "error" ? "Retry Install" : "Install \(engine.tool)") {
                        Task { await model.engine.install(engine) }
                    }
                } else if signingIn {
                    ProgressView().controlSize(.small)
                    Button("Cancel") { Task { await model.engine.cancelSignIn(engine) } }
                } else if ready {
                    Menu("Subscription Signed In") {
                        Button("Sign Out") { Task { await model.engine.signOut(engine) } }
                            .disabled(model.anyRunning || model.standards.busy)
                    }
                    .fixedSize()
                } else {
                    Button("Sign In…") { Task { await model.engine.signIn(engine) } }
                }
            }
            if signingIn {
                Text("Finish signing in in your browser.").font(.caption).foregroundStyle(.secondary)
            } else if let failure = status?.sign_in, failure.state == "error" {
                Text(failure.message ?? "Sign-in did not complete.").font(.caption).foregroundStyle(.secondary)
            }
        }
    }
}

import Charts
import SwiftUI

struct CalibrationView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        @Bindable var model = model
        Group {
            if model.calibration.mode == "agreement" { AgreementView() } else { learned }
        }
        .toolbar {
            ToolbarItem(placement: .principal) {
                Picker("View", selection: $model.calibration.mode) {
                    Text("Learned Calibration").tag("learned")
                    Text("Agreement").tag("agreement")
                }
                .pickerStyle(.segmented)
                .labelsHidden()
                .onChange(of: model.calibration.mode) { Task { await model.calibration.load() } }
                .help("What Laurea has learned from your marks, or how your finished work compares with its drafts")
            }
        }
    }

    private var learned: some View {
        @Bindable var model = model
        return Group {
        let cal = model.calibration.info
        Form {
            Section {
                Picker("Level", selection: $model.calibration.scope) {
                    ForEach(Level.allCases) { Text($0.label).tag($0.rawValue) }
                    Text("Papers").tag("paper")
                }
                .pickerStyle(.segmented)
                .onChange(of: model.calibration.scope) { Task { await model.calibration.load() } }
            } footer: {
                Text(model.calibration.scope == "paper"
                     ? "Paper reviews share one calibration across all venues: how far you move the proposed recommendation."
                     : "BSc, MSc and PhD are calibrated separately, because the standard expected at each level differs.")
                    .font(.caption).foregroundStyle(.secondary)
            }
            if model.calibration.scope == "paper" {
                PaperCalibrationSections(info: model.calibration.paper)
            } else {

            Section {
                if let cal, cal.n > 0 {
                    OffsetRows(offsets: cal.offsets, scale: max(3, maxAbs(cal)).rounded(.up))
                    LabeledContent("Total offset", value: "\(Fmt.signed(cal.total, digits: 1)) / \(cal.dissertation_max ?? 90)")
                    if let support = cal.support {
                        DisclosureGroup("Evidence for learned offsets") {
                            ForEach(CRITERIA, id: \.key) { spec in
                                if let item = support[spec.key] {
                                    let summary = item.examples == 0 ? "No eligible examples" : "\(item.agreeing) of \(item.examples) agree"
                                    LabeledContent("(\(spec.key)) \(spec.name)", value: summary)
                                        .font(.caption)
                                        .foregroundStyle(item.ready ? Color.primary : Color.secondary)
                                }
                            }
                        }
                    }
                } else {
                    ContentUnavailableView {
                        Label("Nothing Learned Yet", systemImage: "dial.medium")
                    } description: {
                        Text("Save your marked reports to build a calibration history. An offset needs consistent adjustments across at least three examinations.")
                    }
                    .frame(maxWidth: .infinity)
                }
            } header: {
                Text("Learned Offsets")
            } footer: {
                if let cal, cal.n > 0 {
                    Text("Learned from \(cal.n) included examination\(cal.n == 1 ? "" : "s"). Recent decisions carry more weight. An offset needs at least three agreeing examples and strong agreement overall. The evidence for the current dissertation takes priority.")
                        .font(.caption).foregroundStyle(.secondary)
                }
            }

            if let cal, !cal.entries.isEmpty {
                Section("Your Adjustments") {
                    // One bar per examination, keyed by id so two with the same title never merge; thin bars
                    // when there are many, and never wider than a bar should be when there are few.
                    let barWidth = min(22, max(3, 360 / Double(cal.entries.count)))
                    let top = max(1, cal.entries.map { abs($0.delta) }.max() ?? 1)
                    let hasNegative = cal.entries.contains { $0.delta < 0 }
                    Chart {
                        ForEach(cal.entries) { e in
                            BarMark(x: .value("Examination", e.exam_id), y: .value("Adjustment", e.delta), width: .fixed(barWidth))
                                .foregroundStyle(e.delta >= 0 ? Color.green.gradient : Color.red.gradient)
                                .opacity(e.include == false ? 0.3 : 1)
                        }
                        RuleMark(y: .value("Zero", 0)).foregroundStyle(.secondary).lineStyle(StrokeStyle(lineWidth: 1))
                    }
                    .chartXAxis(.hidden)
                    .chartYScale(domain: (hasNegative ? -top * 1.15 : 0) ... top * 1.15)
                    .chartYAxis { AxisMarks(position: .leading, values: .automatic(desiredCount: hasNegative ? 5 : 3)) }
                    .frame(height: 150)
                    .padding(.top, 8)
                    Text("Your total minus the proposed total, oldest first. Faded bars are not used for learning.")
                        .font(.caption).foregroundStyle(.secondary)

                    ForEach(cal.entries) { e in
                        HStack(alignment: .firstTextBaseline) {
                            VStack(alignment: .leading, spacing: 2) {
                                Text(e.label?.isEmpty == false ? e.label! : e.exam_id).lineLimit(1)
                                Text(e.date + (e.note?.isEmpty == false ? " · " + e.note! : ""))
                                    .font(.caption).foregroundStyle(.secondary).lineLimit(2)
                            }
                            Spacer()
                            Text("\(Fmt.mark(CalEntry.sum(e.proposed))) → \(Fmt.mark(CalEntry.sum(e.final)))")
                                .monospacedDigit().foregroundStyle(.secondary)
                            Text(Fmt.signed(e.delta)).monospacedDigit().frame(width: 36, alignment: .trailing)
                                .foregroundStyle(e.delta > 0 ? Color.green : e.delta < 0 ? Color.red : Color.secondary)
                            Toggle("Use for learning", isOn: Binding(get: { e.include != false },
                                                                    set: { v in Task { await model.calibration.setInclude(e.exam_id, v) } }))
                                .labelsHidden()
                                .toggleStyle(.switch)
                                .controlSize(.small)
                                .help("Use this examination when learning your calibration")
                        }
                    }
                }
            }

            }

            Section {
                Button("Open Calibration Notes") { model.calibration.openNotes() }
                    .buttonStyle(.link)
            } footer: {
                Text("The notes file holds your learned calibration. To add standing rules, use Standards.")
                    .font(.caption).foregroundStyle(.secondary)
            }
        }
        .formStyle(.grouped)
        .navigationTitle("Calibration")
        .navigationSubtitle("How your marks differ from the proposals")
        .task { await model.calibration.load() }
        }
    }

    func maxAbs(_ c: CalibrationInfo) -> Double { c.offsets.values.map(abs).max() ?? 0 }
}

/// The learned offset for each criterion, one row each: the name in its own column, a bar either side of zero, and
/// the value in its own column, so names, bars and numbers never overlap however narrow the window.
struct OffsetRows: View {
    let offsets: [String: Double]
    /// Marks at either end of the bar track.
    let scale: Double
    private static let nameWidth: CGFloat = 230
    private static let valueWidth: CGFloat = 44

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            ForEach(CRITERIA, id: \.key) { c in
                let v = offsets[c.key] ?? 0
                HStack(spacing: 12) {
                    Text("(\(c.key)) \(c.name)")
                        .lineLimit(2)
                        .fixedSize(horizontal: false, vertical: true)
                        .frame(width: Self.nameWidth, alignment: .leading)
                    GeometryReader { geo in
                        let half = geo.size.width / 2
                        let length = half * CGFloat(min(abs(v), scale) / scale)
                        ZStack(alignment: .leading) {
                            Capsule().fill(Color.secondary.opacity(0.12)).frame(height: 4)
                            if v != 0 {
                                RoundedRectangle(cornerRadius: 3)
                                    .fill(v > 0 ? Color.green.gradient : Color.red.gradient)
                                    .frame(width: max(2, length), height: 12)
                                    .offset(x: v > 0 ? half : half - length)
                            }
                            Rectangle().fill(Color.secondary).frame(width: 1, height: 18).offset(x: half)
                        }
                        .frame(height: geo.size.height)
                    }
                    .frame(height: 18)
                    Text(v == 0 ? "0" : Fmt.signed(v, digits: 1))
                        .font(.callout).monospacedDigit()
                        .foregroundStyle(v > 0 ? Color.green : v < 0 ? Color.red : Color.secondary)
                        .frame(width: Self.valueWidth, alignment: .trailing)
                }
                .accessibilityElement(children: .ignore)
                .accessibilityLabel("(\(c.key)) \(c.name): \(v == 0 ? "no offset" : Fmt.signed(v, digits: 1) + " marks")")
            }
            // The scale under the bars, lined up with the bar column.
            HStack(spacing: 12) {
                Text("Marks added to the evidence-based mark").frame(width: Self.nameWidth, alignment: .leading)
                HStack {
                    Text("−\(Fmt.mark(scale))")
                    Spacer()
                    Text("0")
                    Spacer()
                    Text("+\(Fmt.mark(scale))")
                }
                .monospacedDigit()
                Color.clear.frame(width: Self.valueWidth, height: 1)
            }
            .font(.caption).foregroundStyle(.secondary)
        }
        .padding(.vertical, 6)
    }
}

/// One learned tendency for all paper reviews: the share of a venue's scale by which the reviewer moves the proposed
/// recommendation.
struct PaperCalibrationSections: View {
    @Environment(AppModel.self) private var model
    let info: PaperCalibrationInfo?

    var body: some View {
        Section {
            if let info, info.n > 0 {
                LabeledContent("Learned tendency") {
                    Text(info.ready ? "\(info.shift > 0 ? "More favourable" : "Less favourable") by \(Int((abs(info.shift) * 100).rounded()))% of the scale"
                         : "None yet").foregroundStyle(info.ready ? (info.shift > 0 ? Color.green : Color.red) : Color.secondary)
                }
                if info.ready {
                    Text("On a six-option scale, that is about \(Fmt.signed((info.shift * 5).rounded()))  step\(abs((info.shift * 5).rounded()) == 1 ? "" : "s"); on a four-option journal scale, about \(Fmt.signed((info.shift * 3).rounded())).")
                        .font(.caption).foregroundStyle(.secondary)
                }
                LabeledContent("Reviews moved the same way", value: "\(info.agreeing) of \(info.n)")
            } else {
                ContentUnavailableView {
                    Label("Nothing Learned Yet", systemImage: "dial.medium")
                } description: {
                    Text("Save your paper reviews to build a calibration history. A tendency needs at least three reviews in which you moved the recommendation the same way.")
                }
                .frame(maxWidth: .infinity)
            }
        } header: {
            Text("Learned Tendency")
        } footer: {
            Text("Recent decisions carry more weight. Laurea applies the tendency only where the evidence leaves room for it, and never to the scores.")
                .font(.caption).foregroundStyle(.secondary)
        }

        if let info, !info.entries.isEmpty {
            Section("Your Reviews") {
                ForEach(info.entries) { e in
                    HStack(alignment: .firstTextBaseline) {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(e.label?.isEmpty == false ? e.label! : e.exam_id).lineLimit(1)
                            Text([e.date, e.venue_name, e.note].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · "))
                                .font(.caption).foregroundStyle(.secondary).lineLimit(2)
                        }
                        Spacer()
                        Text("\(e.proposed ?? "–") → \(e.final_label ?? "–")").font(.caption).foregroundStyle(.secondary).lineLimit(1)
                        let steps = e.steps ?? 0
                        Text(steps == 0 ? "0" : Fmt.signed(Double(steps))).monospacedDigit().frame(width: 30, alignment: .trailing)
                            .foregroundStyle(steps > 0 ? Color.green : steps < 0 ? Color.red : Color.secondary)
                            .help("Steps more (+) or less (−) favourable than proposed")
                        Toggle("Use for learning", isOn: Binding(get: { e.include != false },
                                                                set: { v in Task { await model.calibration.setInclude(e.exam_id, v) } }))
                            .labelsHidden().toggleStyle(.switch).controlSize(.small)
                    }
                }
            }
        }
    }
}

/// How the examiner's finished reports, reviews and documents compare with Laurea's original drafts.
struct AgreementView: View {
    @Environment(AppModel.self) private var model

    private static let kinds = [("papers", "Paper Reviews"), ("dissertations", "Dissertations"),
                                ("corrections", "Corrections"), ("supervision", "Supervision")]

    var body: some View {
        @Bindable var model = model
        let info = model.calibration.agreement
        Form {
            Section {
                Picker("Kind of work", selection: $model.calibration.agreementKind) {
                    ForEach(Self.kinds, id: \.0) { Text($0.1).tag($0.0) }
                }
                .pickerStyle(.segmented)
                .labelsHidden()
                .onChange(of: model.calibration.agreementKind) { Task { await model.calibration.load() } }
            } footer: {
                Text("Each finished item (one you edited or exported) compared with Laurea's original draft: how you moved the verdict, and what happened to each point. Use it to see which parts of the standards you keep correcting, and whether a change to them helped.")
                    .font(.caption).foregroundStyle(.secondary)
            }
            if let info, info.items > 0 {
                VerdictSection(info: info)
                PointsSection(sections: info.sections.filter { $0.original > 0 || $0.added > 0 })
                if info.topics.contains(where: { $0.original > 0 }) { TopicsSection(topics: info.topics) }
                if !info.moves.isEmpty {
                    Section("Required changes you moved") {
                        ForEach(info.moves) { m in LabeledContent(m.move, value: "\(m.count)") }
                    }
                }
                if info.versions.count > 1 || info.versions.first?.version != "earlier" {
                    VersionsSection(versions: info.versions, kind: info.kind)
                }
                Section("Recent") {
                    ForEach(info.recent) { r in
                        HStack {
                            VStack(alignment: .leading, spacing: 2) {
                                Text(r.title).lineLimit(1)
                                Text(r.verdict).font(.caption).foregroundStyle(.secondary)
                            }
                            Spacer()
                            Text(r.deleted == 0 && r.added == 0 ? "Kept as drafted" : "\(r.deleted) deleted · \(r.added) added")
                                .font(.caption).foregroundStyle(.secondary)
                        }
                        .contentShape(.rect)
                        .onTapGesture { model.requestSelection(.exam(r.id)) }
                    }
                }
            } else {
                ContentUnavailableView {
                    Label("Nothing to Compare Yet", systemImage: "checkmark.circle.badge.questionmark")
                } description: {
                    Text("Finish a few (edit or export them) and this page shows how your final versions compare with Laurea's drafts. About ten make a pattern.")
                }
                .frame(maxWidth: .infinity)
            }
        }
        .formStyle(.grouped)
        .navigationTitle("Calibration")
        .navigationSubtitle("How your finished work compares with Laurea's drafts")
        .task { if model.calibration.agreement == nil { await model.calibration.load() } }
    }
}

private struct VerdictSection: View {
    let info: AgreementInfo

    var body: some View {
        let v = info.verdict
        Section {
            LabeledContent("Finished", value: "\(info.items) (\(info.exported) exported)")
            switch info.kind {
            case "papers":
                LabeledContent("Recommendation changed", value: "\(v.changed) of \(v.n)")
                if let m = v.mean_shift, v.changed > 0 {
                    LabeledContent("On average", value: m == 0 ? "No overall direction"
                                   : "\(Fmt.mark(abs(m))) step\(abs(m) == 1 ? "" : "s") \(m > 0 ? "more" : "less") favourable than Laurea")
                }
            case "dissertations":
                LabeledContent("Total mark changed", value: "\(v.changed) of \(v.n)")
                if let m = v.mean_shift, v.changed > 0 {
                    LabeledContent("On average", value: "\(Fmt.signed(m, digits: 1)) marks (by \(Fmt.mark(v.mean_abs ?? 0)) either way)")
                }
                if let by = v.by_criterion, v.changed > 0 {
                    ForEach(CRITERIA, id: \.key) { c in
                        if let value = by[c.key] ?? nil, value != 0 {
                            LabeledContent("(\(c.key)) \(c.name)", value: Fmt.signed(value, digits: 1)).font(.caption)
                        }
                    }
                }
            case "corrections":
                LabeledContent("Outcome changed", value: "\(v.changed) of \(v.n)")
            default:
                EmptyView()
            }
        } header: {
            Text("Your verdicts")
        }
    }
}

private struct PointsSection: View {
    let sections: [AgreementSection]
    private static let parts: [(String, Color)] = [("Kept", .green), ("Reworded", .blue), ("Moved", .purple), ("Deleted", .orange)]

    var body: some View {
        let widest = max(1, sections.map(\.original).max() ?? 1)
        Section {
            ForEach(sections) { s in
                let values = [s.kept, s.reworded, s.moved ?? 0, s.deleted]
                HStack(spacing: 12) {
                    Text(s.name).lineLimit(2).fixedSize(horizontal: false, vertical: true)
                        .frame(width: 170, alignment: .leading)
                    GeometryReader { geo in
                        HStack(spacing: 1) {
                            ForEach(Array(values.enumerated()), id: \.offset) { i, v in
                                if v > 0 {
                                    Rectangle().fill(Self.parts[i].1.gradient)
                                        .frame(width: geo.size.width * CGFloat(v) / CGFloat(widest))
                                }
                            }
                            Spacer(minLength: 0)
                        }
                        .clipShape(.rect(cornerRadius: 3))
                    }
                    .frame(height: 12)
                    Text(s.added > 0 ? "\(s.original) · +\(s.added) added" : "\(s.original)")
                        .font(.caption).monospacedDigit().foregroundStyle(.secondary).lineLimit(1)
                        .frame(width: 120, alignment: .trailing)
                }
                .accessibilityElement(children: .ignore)
                .accessibilityLabel("\(s.name): \(s.kept) kept, \(s.reworded) reworded, \(s.moved ?? 0) moved, \(s.deleted) deleted, \(s.added) added")
            }
        } header: {
            Text("What happened to Laurea's points")
        } footer: {
            HStack(spacing: 14) {
                ForEach(Self.parts, id: \.0) { name, color in
                    Label { Text(name) } icon: { Circle().fill(color).frame(width: 8, height: 8) }
                }
            }
            .font(.caption).foregroundStyle(.secondary)
        }
    }
}

private struct TopicsSection: View {
    let topics: [AgreementTopic]

    var body: some View {
        Section {
            ForEach(topics.filter { $0.original > 0 }) { t in
                let share = Double(t.deleted) / Double(max(t.original, 1))
                VStack(alignment: .leading, spacing: 4) {
                    HStack {
                        Text(t.topic)
                        Spacer()
                        Text("\(t.deleted) of \(t.original) deleted").font(.caption).monospacedDigit().foregroundStyle(.secondary)
                    }
                    ProgressView(value: share).tint(share >= 0.4 ? .orange : .accentColor)
                }
            }
        } header: {
            Text("Weaknesses and changes you delete most, by topic")
        } footer: {
            Text("Topics are recognised from each point's wording. A topic you often delete is one the standards may be too strict about.")
                .font(.caption).foregroundStyle(.secondary)
        }
    }
}

private struct VersionsSection: View {
    let versions: [AgreementVersion]
    let kind: String

    var body: some View {
        Section {
            ForEach(versions) { v in
                LabeledContent {
                    Text([v.deleted_share.map { "\(Int(($0 * 100).rounded()))% of critical points deleted" },
                          v.mean_shift.map { kind == "dissertations" ? "\(Fmt.signed($0, digits: 1)) marks" : "\(Fmt.signed($0, digits: 1)) steps" }]
                        .compactMap { $0 }.joined(separator: " · "))
                        .font(.caption).monospacedDigit()
                } label: {
                    Text(v.version == "earlier" ? "Before versions were recorded" : "Standards \(v.version), from \(v.first)")
                    Text("\(v.items) finished").font(.caption)
                }
            }
        } header: {
            Text("By version of the standards")
        } footer: {
            Text("A new version starts whenever the app's standards change or you teach them. Fewer deletions and smaller moves after a change mean it helped.")
                .font(.caption).foregroundStyle(.secondary)
        }
    }
}

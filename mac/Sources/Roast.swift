import AppKit
import Observation
import SwiftUI

/// Roast mode, an easter egg. Typing r-o-a-s-t (outside a text field) on a finished dissertation or paper review
/// cooks a fresh, short, savage roast of it, written by the chosen engine, in a dialog with embers rising behind it.
@Observable
@MainActor
final class RoastStore {
    @ObservationIgnored unowned let app: AppModel

    init(app: AppModel) { self.app = app }

    var shown = false
    var examID: String?
    var title = ""
    /// running, done or error.
    var state = "running"
    var text = ""
    var error: String?
    /// Which of the waiting lines is showing, from this roast's shuffled order.
    var quip = 0
    var lines = RoastStore.quips.shuffled()

    @ObservationIgnored private var poll: Task<Void, Never>?
    @ObservationIgnored private var typed = ""
    @ObservationIgnored private var monitor: Any?

    static let code = "roast"
    static let quips = ["Sharpening the knives…",
                        "Reading the abstract with a straight face…",
                        "Counting the buzzwords…",
                        "Checking whether “novel” is doing any work…",
                        "Looking for the baselines…",
                        "Asking Reviewer 2 for pointers…",
                        "Zooming in on Figure 3. Regretting it…",
                        "Warming up the grill…",
                        "Measuring the gap between the abstract and the results…",
                        "Hunting for error bars…",
                        "Locating the hypothesis. Still looking…",
                        "Counting how often “robust” means nothing…",
                        "Rereading the contributions list, slowly…",
                        "Checking whether the future work is just the work…",
                        "Squinting at the axis labels…",
                        "Waiting for the p-value to confess…",
                        "Calling the missing ablation study…",
                        "Preheating to 220 °C…",
                        "Marinating the conclusions…",
                        "Seasoning with the limitations section…",
                        "Polishing the red pen…",
                        "Translating “preliminary results” into English…",
                        "Noticing the test set looks familiar…",
                        "Timing how long the introduction takes to start…",
                        "Admiring the courage of that y-axis…",
                        "Untangling the acronyms…",
                        "Finding the one seed that worked…",
                        "Bracing for the appendix…",
                        "Fact-checking “to the best of our knowledge”…",
                        "Turning the thermostat to “Reviewer 2”…",
                        "Typing “minor revisions” and laughing…",
                        "Sending the novelty claim to forensics…",
                        "Wondering who approved this colour scheme…",
                        "Requesting the code “available upon request”…",
                        "Loading the sarcasm module…",
                        "Charging the flamethrower…",
                        "Counting citations to the author’s own work…",
                        "Looking for the research question in the appendix…",
                        "Asking the supervisor if they read this…",
                        "Converting “significant” into “we didn’t test it”…",
                        "Checking if “state of the art” has a date on it…",
                        "Rounding up the passive voice…"]

    /// Listens for the code in the main window. Letters typed into text fields never count.
    func installTrigger() {
        guard monitor == nil else { return }
        monitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { [weak self] event in
            guard let self else { return event }
            nonisolated(unsafe) let e = event  // key events arrive on the main thread
            return MainActor.assumeIsolated { self.handle(e) }
        }
    }

    private func handle(_ event: NSEvent) -> NSEvent? {
        let responder = event.window?.firstResponder
        let plain = event.modifierFlags.intersection([.command, .control, .option]).isEmpty
        guard plain, !(responder is NSText), event.window?.attachedSheet == nil, !shown,
              let ch = event.charactersIgnoringModifiers?.lowercased(), ch.count == 1 else {
            typed = ""
            return event
        }
        let next = typed + ch
        typed = Self.code.hasPrefix(next) ? next : (Self.code.hasPrefix(ch) ? ch : "")
        guard Self.code.hasPrefix(next) || Self.code.hasPrefix(ch) else { return event }
        if typed == Self.code {
            typed = ""
            Task { await open() }
        }
        // Lists still get the letters for type-to-select; elsewhere they are swallowed, so the code types silently.
        return responder is NSTableView ? event : nil
    }

    func open() async {
        guard case .exam(let id) = app.selection, let d = app.detail, d.id == id, !d.isDocument else { return }
        struct Info: Decodable { let state: String; let unavailable: String? }
        guard let info: Info = try? await app.backend.get("/api/exams/\(id)/roast") else { return }
        // Only for work Laurea has read: an easter egg stays hidden otherwise. Every time, a fresh roast.
        if info.state != "running" && (info.unavailable != nil || d.state != "done") {
            NSSound.beep()
            return
        }
        examID = id
        title = d.title.isEmpty ? (d.status.original_name ?? d.pdf) : d.title
        text = ""
        error = nil
        quip = 0
        lines = Self.quips.shuffled()
        shown = true
        if info.state == "running" { state = "running"; watch() } else { await start() }
    }

    func start() async {
        guard let id = examID else { return }
        state = "running"
        error = nil
        do {
            let _: OK = try await app.backend.send("POST", "/api/exams/\(id)/roast", ["provider": app.engine.active.rawValue])
            watch()
        } catch {
            state = "error"
            self.error = error.localizedDescription
        }
    }

    private func watch() {
        poll?.cancel()
        poll = Task { [weak self] in
            var ticks = 0
            while !Task.isCancelled {
                try? await Task.sleep(for: .seconds(1.5))
                guard let self, let id = self.examID, self.shown else { return }
                ticks += 1
                if ticks % 2 == 0 { self.quip = (self.quip + 1) % Self.quips.count }
                struct Info: Decodable { let state: String; let text: String?; let error: String? }
                guard let info: Info = try? await self.app.backend.get("/api/exams/\(id)/roast") else { continue }
                if info.state == "done" { self.text = info.text ?? ""; self.state = "done"; return }
                if info.state == "error" { self.error = info.error; self.state = "error"; return }
            }
        }
    }

    func close() {
        poll?.cancel()
        shown = false
    }

    func copy() {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(text, forType: .string)
    }
}

struct RoastSheet: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        let roast = model.roast
        VStack(spacing: 0) {
                header(roast)
                Group {
                    switch roast.state {
                    case "done": RoastText(markdown: roast.text)
                    case "error":
                        ContentUnavailableView {
                            Label("The Roast Fell Flat", systemImage: "flame")
                        } description: {
                            Text(roast.error ?? "Try again.")
                        }
                    default:
                        VStack(spacing: 14) {
                            Image(systemName: "flame.fill")
                                .font(.system(size: 54))
                                .foregroundStyle(LinearGradient(colors: [.yellow, .orange, .red], startPoint: .top, endPoint: .bottom))
                                .symbolEffect(.pulse, options: .repeating)
                            Text(roast.lines[roast.quip % roast.lines.count])
                                .font(.title3).foregroundStyle(.secondary)
                                .contentTransition(.opacity)
                                .animation(.easeInOut, value: roast.quip)
                        }
                        .frame(maxWidth: .infinity, maxHeight: .infinity)
                    }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .background(alignment: .bottom) {
                    EmberField(intensity: roast.state == "running" ? 1 : 0.4)
                        .allowsHitTesting(false)
                }
                .clipped()
                Divider()
                HStack {
                    Button("Roast Again") { Task { await roast.start() } }
                        .disabled(roast.state == "running")
                    Button("Copy") { roast.copy() }
                        .disabled(roast.state != "done")
                    Spacer()
                    Button("Done") { roast.close() }
                        .keyboardShortcut(.defaultAction)
                }
                .padding(14)
                .background(.bar)
        }
        .frame(width: 600, height: 660)
        .background(Color(nsColor: .windowBackgroundColor))
        .onExitCommand { roast.close() }
    }

    private func header(_ roast: RoastStore) -> some View {
        HStack(spacing: 12) {
            Image(systemName: "flame.fill")
                .font(.system(size: 28))
                .foregroundStyle(LinearGradient(colors: [.yellow, .orange, .red], startPoint: .top, endPoint: .bottom))
                .symbolEffect(.bounce, value: roast.state)
            VStack(alignment: .leading, spacing: 2) {
                Text("Roast Mode").font(.title2.weight(.heavy))
                Text(roast.title).font(.callout).foregroundStyle(.secondary).lineLimit(1)
            }
            Spacer()
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 14)
    }
}

/// The roast's Markdown: headings, bullets and paragraphs, with inline emphasis.
private struct RoastText: View {
    let markdown: String

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 10) {
                ForEach(Array(markdown.components(separatedBy: "\n").enumerated()), id: \.offset) { _, raw in
                    let line = raw.trimmingCharacters(in: .whitespaces)
                    if line.hasPrefix("# ") {
                        Text(Self.inline(String(line.dropFirst(2))))
                            .font(.title.weight(.heavy))
                            .foregroundStyle(LinearGradient(colors: [.orange, .red], startPoint: .leading, endPoint: .trailing))
                            .padding(.bottom, 2)
                    } else if line.hasPrefix("## ") || line.hasPrefix("### ") {
                        Text(Self.inline(line.drop { $0 == "#" }.trimmingCharacters(in: .whitespaces)))
                            .font(.headline).padding(.top, 8)
                    } else if line.hasPrefix("- ") || line.hasPrefix("* ") {
                        HStack(alignment: .firstTextBaseline, spacing: 8) {
                            Image(systemName: "flame.fill").font(.caption).foregroundStyle(.orange)
                            Text(Self.inline(String(line.dropFirst(2))))
                        }
                    } else if !line.isEmpty {
                        Text(Self.inline(line))
                    }
                }
            }
            .textSelection(.enabled)
            .fixedSize(horizontal: false, vertical: true)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, 24)
            .padding(.top, 12)
            .padding(.bottom, 72)  // the last lines scroll clear of the flames
        }
    }

    static func inline(_ s: String) -> AttributedString {
        (try? AttributedString(markdown: s, options: .init(interpretedSyntax: .inlineOnlyPreservingWhitespace))) ?? AttributedString(s)
    }
}

/// Embers drifting up from a flickering glow along the bottom. Drawn from the clock alone, so it needs no state.
struct EmberField: View {
    /// 1 while the roast is cooking; lower once it is served.
    var intensity: Double

    var body: some View {
        TimelineView(.animation) { timeline in
            let t = timeline.date.timeIntervalSinceReferenceDate
            Canvas { ctx, size in
                let flicker = 0.8 + 0.12 * sin(t * 7.3) + 0.08 * sin(t * 13.1 + 1)
                let glowHeight = size.height * (0.12 + 0.2 * intensity)
                ctx.fill(Path(CGRect(x: 0, y: size.height - glowHeight, width: size.width, height: glowHeight)),
                         with: .linearGradient(Gradient(colors: [Color.orange.opacity(0), Color.orange.opacity(0.25 * intensity * flicker),
                                                                 Color.red.opacity(0.4 * intensity * flicker)]),
                                               startPoint: CGPoint(x: 0, y: size.height - glowHeight),
                                               endPoint: CGPoint(x: 0, y: size.height)))
                // Flame tongues along the bottom: an outer red-orange layer and an inner yellow one, each tongue
                // flickering and swaying at its own pace.
                for (layer, scale, colors) in [(0, 1.0, [Color.yellow.opacity(0.8), Color.orange.opacity(0.75), Color.red.opacity(0)]),
                                               (1, 0.55, [Color.white.opacity(0.7), Color.yellow.opacity(0.85), Color.orange.opacity(0)])] {
                    let tongues = layer == 0 ? 15 : 22
                    for j in 0..<tongues {
                        let p = Double(j) + Double(layer) * 0.37
                        let x = (Double(j) + 0.5) / Double(tongues) * size.width + sin(t * 1.3 + p) * 5
                        let h = (46 + 26 * sin(t * 5.1 + p * 1.7) + 14 * sin(t * 11.3 + p * 0.9)) * scale
                            * (0.3 + 0.9 * intensity)
                        let w = size.width / Double(tongues) * 1.5
                        let sway = sin(t * 3.7 + p * 2.3) * w * 0.25
                        let base = size.height + 2
                        var flame = Path()
                        flame.move(to: CGPoint(x: x - w / 2, y: base))
                        flame.addQuadCurve(to: CGPoint(x: x + sway, y: base - h), control: CGPoint(x: x - w / 2, y: base - h * 0.55))
                        flame.addQuadCurve(to: CGPoint(x: x + w / 2, y: base), control: CGPoint(x: x + w / 2, y: base - h * 0.55))
                        flame.closeSubpath()
                        ctx.fill(flame, with: .linearGradient(Gradient(colors: colors.map { $0.opacity(min(1, 0.35 + 0.65 * intensity)) }),
                                                              startPoint: CGPoint(x: x, y: base), endPoint: CGPoint(x: x + sway, y: base - h)))
                    }
                }
                let count = Int(30 + 60 * intensity)
                for i in 0..<count {
                    let seed = Double(i) * 12.9898
                    let r1 = Self.fract(sin(seed) * 43758.5453)
                    let r2 = Self.fract(sin(seed + 1.7) * 24634.6345)
                    let r3 = Self.fract(sin(seed + 3.1) * 17331.1234)
                    let speed = 0.06 + 0.12 * r2
                    let life = Self.fract(t * speed + r3)  // 0 at the bottom, 1 at the top
                    let x = r1 * size.width + sin(t * (0.8 + r2) + seed) * 18 * life
                    let y = size.height - life * (size.height * (0.45 + 0.5 * r1) * (0.35 + 0.65 * intensity))
                    let radius = (1.6 + 3.4 * r3) * (1 - life * 0.75)
                    let color = life < 0.25 ? Color.yellow : life < 0.6 ? Color.orange : Color.red
                    let alpha = (1 - life) * (0.65 + 0.35 * sin(t * 9 + seed)) * (0.35 + 0.65 * intensity)
                    ctx.fill(Path(ellipseIn: CGRect(x: x - radius, y: y - radius, width: radius * 2, height: radius * 2)),
                             with: .color(color.opacity(max(0, alpha))))
                }
            }
        }
    }

    static func fract(_ x: Double) -> Double { x - x.rounded(.down) }
}

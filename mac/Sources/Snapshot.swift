import AppKit
import SwiftUI

/// Developer aid: DE_SNAPSHOT_DIR=/path makes the app capture its own window in each main state, then quit.
enum Snapshot {
    @MainActor
    static func runIfRequested(_ model: AppModel) {
        guard let dir = ProcessInfo.processInfo.environment["DE_SNAPSHOT_DIR"] else { return }
        if ProcessInfo.processInfo.environment["DE_SNAPSHOT_DARK"] != nil { NSApp.appearance = NSAppearance(named: .darkAqua) }
        Task { @MainActor in
            @MainActor func shot(_ name: String) async {
                try? await Task.sleep(for: .seconds(1.5))
                guard let w = NSApp.windows.first(where: { $0.isVisible && $0.title != "" }),
                      let v = w.contentView?.superview ?? w.contentView,
                      let rep = v.bitmapImageRepForCachingDisplay(in: v.bounds) else { return }
                v.cacheDisplay(in: v.bounds, to: rep)
                try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: dir).appendingPathComponent("\(name).png"))
            }
            try? await Task.sleep(for: .seconds(2))
            await shot("0-welcome")
            if let e = model.exams.first(where: { $0.state == "done" }) {
                await model.select(.exam(e.id)); await shot("2-report")
            }
            if let c = model.marking.list.first {
                await model.select(.coursework(c.id)); await shot("3-coursework")
            }
            model.requestLibrary(.papers); await shot("4-papers")
            model.showNewItem = true
            try? await Task.sleep(for: .seconds(1.5))
            if let sheet = NSApp.windows.compactMap({ $0.attachedSheet }).first,
               let v = sheet.contentView?.superview ?? sheet.contentView, let rep = v.bitmapImageRepForCachingDisplay(in: v.bounds) {
                v.cacheDisplay(in: v.bounds, to: rep)
                try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: dir).appendingPathComponent("5-new.png"))
            }
            model.showNewItem = false
            await model.select(.skill); await shot("8-skill")
            model.calibration.mode = "agreement"
            await model.select(.calibration); await shot("10-agreement")
            model.calibration.agreementKind = "dissertations"; await model.calibration.load(); await shot("10-agreement-dissertations")
            model.calibration.agreementKind = "papers"
            model.calibration.mode = "learned"
            await model.calibration.load(); await shot("11-calibration")
            // The charts again in a narrow window, where long labels and values are most likely to collide.
            if let w = NSApp.windows.first(where: { $0.isVisible && $0.title != "" }) {
                let frame = w.frame
                w.setFrame(NSRect(x: frame.minX, y: frame.minY, width: 900, height: frame.height), display: true)
                await shot("11-calibration-narrow")
                model.calibration.mode = "agreement"; await model.calibration.load(); await shot("10-agreement-narrow")
                model.calibration.mode = "learned"
                w.setFrame(frame, display: true)
            }
            // The left column on its own (a window capture can't draw the sidebar's translucent background).
            let side = NSHostingView(rootView: LibrarySidebar().environment(model).frame(width: 230, height: 420)
                .background(Color(nsColor: .windowBackgroundColor)))
            let sideWin = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 230, height: 420), styleMask: [.titled], backing: .buffered, defer: false)
            sideWin.contentView = side
            sideWin.orderFront(nil)
            try? await Task.sleep(for: .seconds(1.5))
            if let rep = side.bitmapImageRepForCachingDisplay(in: side.bounds) {
                side.cacheDisplay(in: side.bounds, to: rep)
                try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: dir).appendingPathComponent("1-sidebar.png"))
            }
            sideWin.orderOut(nil)
            let host = NSHostingView(rootView: SettingsView().environment(model))
            let win = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 480, height: 900), styleMask: [.titled], backing: .buffered, defer: false)
            win.contentView = host
            win.setContentSize(host.fittingSize)
            win.orderFront(nil)
            try? await Task.sleep(for: .seconds(2))
            if let rep = host.bitmapImageRepForCachingDisplay(in: host.bounds) {
                host.cacheDisplay(in: host.bounds, to: rep)
                try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: dir).appendingPathComponent("9-settings.png"))
            }
            win.orderOut(nil)
            // Roast mode, cooking and served (a made-up roast; no engine is asked).
            model.roast.title = "Robust Widgets: A Novel Framework for Everything"
            for (name, state) in [("12-roast-cooking", "running"), ("12-roast", "done")] {
                model.roast.state = state
                model.roast.text = Snapshot.sampleRoast
                let roastHost = NSHostingView(rootView: RoastSheet().environment(model))
                let roastWin = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 600, height: 660), styleMask: [.titled], backing: .buffered, defer: false)
                roastWin.contentView = roastHost
                roastWin.orderFront(nil)
                try? await Task.sleep(for: .seconds(2))
                if let rep = roastHost.bitmapImageRepForCachingDisplay(in: roastHost.bounds) {
                    roastHost.cacheDisplay(in: roastHost.bounds, to: rep)
                    try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: dir).appendingPathComponent("\(name).png"))
                }
                roastWin.orderOut(nil)
            }
            // Setup Assistant steps (captured from the sheet window)
            await model.engine.load()
            for step in 0..<5 {
                model.setupStep = step
                model.showSetup = true
                try? await Task.sleep(for: .seconds(step == 1 ? 6 : 1.5))
                if let sheet = NSApp.windows.compactMap({ $0.attachedSheet }).first ?? NSApp.windows.first(where: { $0.isSheet }),
                   let v = sheet.contentView?.superview ?? sheet.contentView, let rep = v.bitmapImageRepForCachingDisplay(in: v.bounds) {
                    v.cacheDisplay(in: v.bounds, to: rep)
                    try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: dir).appendingPathComponent("setup-\(step).png"))
                }
            }
            model.showSetup = false
            try? await Task.sleep(for: .seconds(1))
            // Simulated running examination
            let fake = #"{"id":"fake","state":"running","pdf":"Example.pdf","student":"","title":"","status":{"state":"running","original_name":"Example Thesis.pdf","run_kind":"examine","level":"phd","started":"2026-11-25T13:00:00"},"proposed":{},"page_labels":[]}"#
            let prog = #"{"next":0,"state":"running","run_kind":"examine","started":"2026-11-25T13:00:00","fraction":0.44,"phases":[{"key":"extract","label":"Extract text and page numbers","state":"done"},{"key":"map","label":"Map structure, aims and objectives","state":"done"},{"key":"read","label":"Three examiners read the dissertation","state":"done"},{"key":"chair","label":"Chair settles disputed criteria","state":"current"},{"key":"marks","label":"Decide marks and apply calibration","state":"pending"},{"key":"report","label":"Write the report","state":"pending"},{"key":"verify","label":"Verify page references and checks","state":"pending"}]}"#
            model.selection = .exam("fake")
            model.detail = try? JSONDecoder().decode(ExamDetail.self, from: Data(fake.utf8))
            model.progress = try? JSONDecoder().decode(ProgressInfo.self, from: Data(prog.utf8))
            await shot("7-running")
            NSApp.terminate(nil)
        }
    }
}

extension Snapshot {
    static let sampleRoast = """
    # Robust Widgets, Fragile Claims
    The authors promise "a novel framework for everything" (p. 1) and deliver a framework for one dataset, on one seed, on a good day. Let's begin.
    ## The Greatest Hits
    - "State-of-the-art" appears eleven times before the first result (pp. 1–4). Repetition is not evidence, but it is commitment.
    - Table 4 reports a 0.3-point gain to two decimal places with no variance (p. 7). Bold, in every sense.
    - The related work skips the closest prior method entirely (§2), presumably to avoid an awkward family reunion.
    - Figure 3 uses seven shades of blue and no legend (p. 6). It's not a chart, it's a mood.
    - The limitations section is one sentence long (p. 9), which is the most modest thing in the paper.
    ## By the Numbers
    - Seeds run: 1. Seeds claimed robust over: all of them.
    - Ratio of "novel" to novel: about 11 to 1.
    - Baselines from this decade: 0.
    ## Closing Remarks
    Robust Widgets is robust in the way a sandcastle is robust: until the tide comes in. In fairness, the ablation in §5.2 is clean, honest work, and the paper should be built around it.
    """
}

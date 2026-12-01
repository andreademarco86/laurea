import AppKit
import Observation
import SwiftUI

/// Calibration: what Laurea has learned from the examiner's own marks, by level, and for papers.
@Observable
@MainActor
final class CalibrationStore {
    @ObservationIgnored unowned let app: AppModel

    init(app: AppModel) { self.app = app }

    var info: CalibrationInfo?

    /// "bsc", "msc", "phd" or "paper".
    var scope = "msc"
    var paper: PaperCalibrationInfo?

    func load() async {
        if scope == "paper" {
            paper = try? await app.backend.get("/api/calibration?level=paper")
        } else {
            info = try? await app.backend.get("/api/calibration?level=\(scope)")
        }
    }

    func setInclude(_ examID: String, _ include: Bool) async {
        struct Body: Encodable { let include: Bool }
        let _: OK? = try? await app.backend.send("PUT", "/api/calibration/\(examID)", Body(include: include))
        await load()
    }

    func openNotes() {
        NSWorkspace.shared.open(app.backend.calibrationNotes)
    }
}

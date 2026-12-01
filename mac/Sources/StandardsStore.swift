import AppKit
import Observation
import SwiftUI

/// The standards: the conversation that teaches them, and their history of changes.
@Observable
@MainActor
final class StandardsStore {
    @ObservationIgnored unowned let app: AppModel

    init(app: AppModel) { self.app = app }

    /// The kind of work being taught: dissertations, papers, supervision or coursework.
    var scope: Library = .dissertations
    var chat: SkillChat?
    var input = ""
    var history: [SkillRevision] = []
    var sending = false
    @ObservationIgnored private var pollTask: Task<Void, Never>?

    var busy: Bool { sending || (chat?.running ?? false) }

    func loadChat() async {
        if let c: SkillChat = try? await app.backend.get("/api/skill/chat") {
            chat = c
            if c.running { startPolling() }
        }
    }

    func loadHistory() async {
        history = (try? await app.backend.get("/api/skill/history")) ?? []
    }

    func send(_ text: String? = nil) async {
        let msg = (text ?? input).trimmingCharacters(in: .whitespacesAndNewlines)
        guard !msg.isEmpty, !busy else { return }
        sending = true
        defer { sending = false }
        do {
            let body = ["provider": app.engine.active.rawValue, "message": msg, "scope": scope.rawValue]
            let _: OK = try await app.backend.send("POST", "/api/skill/chat", body)
            input = ""
            await loadChat()
            startPolling()
        } catch { app.errorMessage = error.localizedDescription }
    }

    private func startPolling() {
        pollTask?.cancel()
        pollTask = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: .seconds(1.2))
                guard let self, let c: SkillChat = try? await app.backend.get("/api/skill/chat") else { continue }
                chat = c
                if !c.running {
                    await loadHistory()
                    await app.loadSettings()
                    return
                }
            }
        }
    }

    func stop() async { try? await app.backend.post("/api/skill/chat/stop") }

    func newConversation() async {
        try? await app.backend.post("/api/skill/chat/new")
        await loadChat()
    }

    func undo(_ revision: String) async {
        do {
            let _: OK = try await app.backend.send("POST", "/api/skill/undo", ["revision": revision])
            await loadChat()
            await loadHistory()
        } catch { app.errorMessage = error.localizedDescription }
    }
}

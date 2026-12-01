import AppKit
import Observation
import SwiftUI

/// The AI engines (Claude, ChatGPT, Gemini): installing, signing in, and the model and effort chosen.
@Observable
@MainActor
final class EngineStore {
    @ObservationIgnored unowned let app: AppModel

    init(app: AppModel) { self.app = app }

    var status: EnginesInfo?
    var models: [String: ModelsInfo] = [:]
    var loadingModels: Set<String> = []
    private var pollTask: Task<Void, Never>?

    var active: Engine { Engine(rawValue: app.settings.provider ?? "claude") ?? .claude }

    func load() async {
        if let loaded: EnginesInfo = try? await app.backend.get("/api/assistant") {
            for e in Engine.allCases where loaded.providers[e.rawValue]?.signed_in != true {
                models[e.rawValue] = nil
            }
            status = loaded
        }
        await loadModels()
    }

    func loadModels() async {
        let e = active
        guard status?.providers[e.rawValue]?.signed_in == true,
              models[e.rawValue] == nil, !loadingModels.contains(e.rawValue) else { return }
        loadingModels.insert(e.rawValue)
        defer { loadingModels.remove(e.rawValue) }
        if let result: ModelsInfo = try? await app.backend.get("/api/models?provider=\(e.rawValue)"),
           e == active, status?.providers[e.rawValue]?.signed_in == true {
            models[e.rawValue] = result
        }
    }

    func choose(_ e: Engine, model: String? = nil, effort: String? = nil) async {
        let changed = e != active
        let modelID = model ?? (changed ? "" : app.settings.model ?? "")
        var chosenEffort = effort ?? (changed ? Engine.defaultEffort : app.settings.effort ?? Engine.defaultEffort)
        if chosenEffort != Engine.adaptiveEffort,
           let option = models[e.rawValue]?.models.first(where: { $0.id == modelID }),
           !option.efforts.isEmpty, !option.efforts.contains(chosenEffort) {
            chosenEffort = ["medium", "high"].first(where: option.efforts.contains) ?? option.efforts[0]
        }
        struct Body: Encodable { let provider, model, effort: String }
        let choice = Body(provider: e.rawValue, model: modelID, effort: chosenEffort)
        do {
            app.settings = try await app.backend.send("PUT", "/api/settings", choice)
            await loadModels()
        } catch { app.errorMessage = error.localizedDescription }
    }

    func install(_ e: Engine) async {
        await perform("install", for: e)
    }

    func signIn(_ e: Engine) async {
        if active != e { await choose(e) }
        await perform("sign-in", for: e)
    }

    func cancelSignIn(_ e: Engine) async {
        await perform("cancel-sign-in", for: e)
    }

    func signOut(_ e: Engine) async {
        await perform("sign-out", for: e)
    }

    private func perform(_ action: String, for e: Engine) async {
        do {
            try await app.backend.post("/api/engines/\(e.rawValue)/\(action)")
            watch()
        } catch { app.errorMessage = error.localizedDescription }
    }

    private func watch() {
        pollTask?.cancel()
        pollTask = Task { [weak self] in
            for _ in 0..<170 {
                guard let self, !Task.isCancelled else { return }
                await load()
                let busy = status?.providers.values.contains {
                    $0.installing?.state == "running" || $0.sign_in?.state == "running"
                } ?? false
                if !busy { return }
                try? await Task.sleep(for: .seconds(2))
            }
        }
    }


    var ready: Bool {
        status?.providers[active.rawValue]?.signed_in == true
    }
}

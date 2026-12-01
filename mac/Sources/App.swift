import AppKit
import SwiftUI
import UserNotifications

@main
struct LaureaApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var appDelegate
    private let model = AppModel.shared

    var body: some Scene {
        Window("Laurea", id: "main") {
            ContentView()
                .environment(model)
                .frame(minWidth: 940, minHeight: 620)
                .task { await model.boot() }
        }
        .defaultSize(width: 1280, height: 860)
        .commands {
            CommandGroup(replacing: .appInfo) {
                Button("About Laurea") { SystemIntegration.showAbout() }
                Button("Setup Assistant…") { model.openSetup() }
                    .disabled(!model.engineReady)
            }
            CommandGroup(replacing: .newItem) {
                Button("New…") { model.showNewItem = true }
                    .keyboardShortcut("n")
                    .disabled(!model.engineReady)
                Divider()
                ForEach(Library.collections) { lib in
                    Button(lib.menuTitle) { model.newItem(in: lib) }
                        .disabled(!model.engineReady)
                }
            }
            CommandGroup(replacing: .saveItem) {
                Button("Save") { Task { await model.save() } }
                    .keyboardShortcut("s")
                    .disabled(!model.canSave)
                Button(model.isCoursework ? "Export Excel…" : "Export \(model.documentNoun.capitalized)…") {
                    Task { if model.isCoursework { await model.marking.export() } else { await model.exportWord() } }
                }
                .keyboardShortcut("e", modifiers: [.command, .shift])
                .disabled(model.isCoursework ? (model.marking.detail?.running ?? true)
                          : (!model.hasDraft || model.detail?.state == "running"))  // export explains what's missing
                Divider()
                Button("Show in Finder") { if model.isCoursework { model.marking.reveal() } else { model.revealInFinder() } }
                    .disabled(model.detail == nil && model.marking.detail == nil)
                Button("Move to Trash…") { model.confirmDeleteSelected() }
                    .keyboardShortcut(.delete, modifiers: [.command])
                    .disabled(model.isCoursework ? (model.marking.detail?.running ?? true)
                              : (model.detail == nil || model.detail?.state == "running"))
            }
            CommandGroup(before: .sidebar) {
                ForEach(Library.allCases) { lib in
                    Button(lib.title) { model.requestLibrary(lib) }
                        .keyboardShortcut(lib.shortcut)
                }
                Divider()
                Button(model.showPDF ? "Hide PDF" : "Show PDF") { model.showPDF.toggle() }
                    .keyboardShortcut("p", modifiers: [.command, .option])
                    .disabled(model.detail == nil)
                Divider()
            }
            CommandMenu("Assessment") {
                if model.isCoursework {
                    let c = model.marking.detail
                    Button((c?.unmarked ?? 0) == (c?.students.count ?? 0) ? "Mark All" : "Mark Remaining") {
                        Task { await model.marking.mark() }
                    }
                    .keyboardShortcut("r")
                    .disabled(c == nil || c?.running == true || (c?.unmarked ?? 0) == 0 || c?.rubric.confirmed != true)
                    Button("Add Submissions…") { model.marking.addSubmissions() }
                        .disabled(c == nil || c?.running == true)
                } else {
                    Button(model.isReview ? "Review Paper" : model.detail?.isCorrections == true ? "Check Corrections"
                           : model.detail?.isSupervision == true ? "Give Feedback" : "Examine Dissertation") { Task { await model.examine() } }
                        .keyboardShortcut("r")
                        .disabled(model.detail == nil || model.detail?.state == "running" || model.hasDraft)
                    Button("Revise \(model.documentNoun.capitalized)…") { model.showRevise = true }
                        .keyboardShortcut("r", modifiers: [.command, .shift])
                        .disabled(!model.hasDraft || model.detail?.state == "running")
                    Button(model.nextVersionLabel ?? "Add Next Version…") { model.addNextVersion() }
                        .keyboardShortcut("n", modifiers: [.command, .option])
                        .disabled(model.nextVersionLabel == nil || model.detail?.state == "running")
                }
                Divider()
                let kind = model.library.hasItems ? model.library : model.standards.scope
                Button("Edit Standards for \(kind.title)…") { model.openStandards(for: kind) }
                Button("Open Calibration Notes") { model.calibration.openNotes() }
            }
            SidebarCommands()
            InspectorCommands()
        }

        Settings {
            SettingsView()
                .environment(model)
        }
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate, UNUserNotificationCenterDelegate {
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    func applicationDidFinishLaunching(_ notification: Notification) {
        UNUserNotificationCenter.current().delegate = self
    }

    func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent notification: UNNotification,
                                withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void) {
        completionHandler([.banner, .sound])
    }

    @MainActor
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard let model = AppModel.current else { return .terminateNow }
        if model.dirty {
            let a = NSAlert()
            a.messageText = model.isCoursework ? "Save changes to the marks?" : "Save changes to the \(model.documentNoun)?"
            a.informativeText = "Your changes will be lost if you don't save them."
            a.addButton(withTitle: "Save")
            a.addButton(withTitle: "Cancel")
            a.addButton(withTitle: "Don't Save")
            switch a.runModal() {
            case .alertFirstButtonReturn:
                Task { @MainActor in
                    await model.save()
                    if !model.dirty { NSApp.reply(toApplicationShouldTerminate: true) } else { NSApp.reply(toApplicationShouldTerminate: false) }
                }
                return .terminateLater
            case .alertSecondButtonReturn:
                return .terminateCancel
            default:
                break
            }
        }
        if model.anyRunning {
            let a = NSAlert()
            a.alertStyle = .warning
            a.messageText = "An examination or review is still in progress."
            a.informativeText = "Quitting stops it. You can run it again later."
            a.addButton(withTitle: "Cancel")
            a.addButton(withTitle: "Quit Anyway")
            if a.runModal() == .alertFirstButtonReturn { return .terminateCancel }
        }
        return .terminateNow
    }

    func applicationWillTerminate(_ notification: Notification) {
        Backend.shared.stop()
    }
}

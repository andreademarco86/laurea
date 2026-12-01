import AppKit
import SwiftUI

/// Conversation for changing (or asking about) the standards (the skill). Every change is versioned and can be undone.
struct SkillView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        @Bindable var model = model
        let chat = model.standards.chat
        VStack(spacing: 0) {
            ScrollViewReader { proxy in
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 16) {
                        if (chat?.messages ?? []).isEmpty {
                            Intro()
                        }
                        ForEach(chat?.messages ?? []) { m in
                            MessageView(message: m).equatable().id(m.id)
                        }
                        if chat?.running == true || model.standards.sending {
                            HStack(spacing: 8) {
                                ProgressView().controlSize(.small)
                                Text(chat?.status.isEmpty == false ? chat!.status : "Thinking…").foregroundStyle(.secondary)
                            }
                            .padding(.leading, 38)
                            .id("working")
                        }
                        Color.clear.frame(height: 1).id("bottom")
                    }
                    .padding(24)
                    .frame(maxWidth: 780)
                    .frame(maxWidth: .infinity)
                }
                .onChange(of: chat?.messages.count) { proxy.scrollTo("bottom") }
                .onAppear { proxy.scrollTo("bottom") }
            }
            Divider()
            Composer()
        }
        .navigationTitle("Standards")
        .navigationSubtitle(model.standards.scope.standardsSubtitle)
        .toolbar {
            ToolbarItem(placement: .principal) {
                Picker("Kind of work", selection: $model.standards.scope) {
                    ForEach(Library.collections) { Text($0.title).tag($0) }
                }
                .pickerStyle(.segmented)
                .labelsHidden()
                .help("The kind of work you are teaching: your request goes to its standards")
                .disabled(model.standards.busy)
            }
            ToolbarItemGroup(placement: .primaryAction) {
                Menu {
                    if model.standards.history.isEmpty { Text("No changes yet") }
                    ForEach(model.standards.history) { c in
                        Menu("\(c.date)  ·  \(c.scope.flatMap { Library(rawValue: $0)?.title }.map { "\($0): " } ?? "")\(c.message.replacingOccurrences(of: "Skill: ", with: ""))") {
                            Button("Undo This Change") { Task { await model.standards.undo(c.revision) } }
                                .disabled(c.undoable == false)
                        }
                    }
                    Divider()
                    Button("Show in Finder") { if let url = model.standardsURL { NSWorkspace.shared.activateFileViewerSelecting([url]) } }
                } label: {
                    Label("History", systemImage: "clock.arrow.circlepath")
                }
                .help("Every change to your standards, with undo")
                Button { Task { await model.standards.newConversation() } } label: {
                    Label("New Conversation", systemImage: "square.and.pencil")
                }
                .help("Start a fresh conversation (your standards keep their changes)")
                .disabled(model.standards.busy)
            }
        }
    }
}

private struct Intro: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(spacing: 12) {
                Image(systemName: "text.book.closed")
                    .font(.system(size: 30)).foregroundStyle(.tint)
                VStack(alignment: .leading, spacing: 2) {
                    Text("Teach Your Standards").font(.title2.weight(.semibold))
                    Text(model.standards.scope.standardsIntro)
                        .foregroundStyle(.secondary)
                }
            }
            Text("Your selected engine processes teaching messages. Laurea saves validated changes and undo history on this Mac.")
                .font(.callout).foregroundStyle(.secondary)
            VStack(alignment: .leading, spacing: 8) {
                ForEach(model.standards.scope.standardsSuggestions, id: \.self) { s in
                    Button { Task { await model.standards.send(s) } } label: {
                        HStack {
                            Image(systemName: "text.bubble").foregroundStyle(.tint)
                            Text(s).multilineTextAlignment(.leading)
                            Spacer()
                        }
                        .padding(.horizontal, 12).padding(.vertical, 9)
                        .background(.background.secondary, in: .rect(cornerRadius: 9))
                        .contentShape(.rect)
                    }
                    .buttonStyle(.plain)
                    .disabled(model.standards.busy)
                }
            }
        }
        .padding(.bottom, 8)
    }
}

private struct MessageView: View, Equatable {
    let message: SkillMessage

    var body: some View {
        switch message.role {
        case "user":
            HStack {
                Spacer(minLength: 80)
                Text(message.text)
                    .textSelection(.enabled)
                    .padding(.horizontal, 13).padding(.vertical, 9)
                    .foregroundStyle(.white)
                    .background(Color.accentColor, in: .rect(cornerRadius: 14))
            }
        case "system":
            Label(message.text, systemImage: "arrow.uturn.backward.circle")
                .font(.caption).foregroundStyle(.secondary)
                .frame(maxWidth: .infinity)
        default:
            HStack(alignment: .top, spacing: 10) {
                Image(systemName: message.error == true ? "exclamationmark.triangle.fill" : "graduationcap.fill")
                    .foregroundStyle(message.error == true ? Color.orange : Color.accentColor)
                    .frame(width: 28, height: 28)
                    .background(.background.secondary, in: .circle)
                VStack(alignment: .leading, spacing: 10) {
                    if message.text.isEmpty {
                        Text("Working…").foregroundStyle(.secondary)
                    } else {
                        Text(Self.markdown(message.text)).textSelection(.enabled)
                    }
                    if let files = message.files, !files.isEmpty, let revision = message.revision {
                        ChangeCard(files: files, revision: revision, diff: message.diff ?? "")
                    }
                }
                Spacer(minLength: 40)
            }
        }
    }

    static func markdown(_ s: String) -> AttributedString {
        (try? AttributedString(markdown: s, options: .init(interpretedSyntax: .inlineOnlyPreservingWhitespace))) ?? AttributedString(s)
    }
}

private struct ChangeCard: View {
    @Environment(AppModel.self) private var model
    let files: [String]
    let revision: String
    let diff: String
    @SwiftUI.Environment(\.colorScheme) private var scheme

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Label("Updated \(files.map { ($0 as NSString).lastPathComponent }.joined(separator: ", "))", systemImage: "checkmark.seal.fill")
                    .font(.callout).foregroundStyle(.green)
                Spacer()
                Button("Undo") { Task { await model.standards.undo(revision) } }
                    .controlSize(.small)
                    .help("Put your standards back the way they were before this change")
            }
            DisclosureGroup("Show changes") {
                ScrollView([.vertical, .horizontal]) {
                    Text(Self.colored(diff))
                        .font(.system(size: 11, design: .monospaced))
                        .textSelection(.enabled)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(8)
                }
                .frame(maxHeight: 260)
                .background(.background, in: .rect(cornerRadius: 6))
            }
            .font(.callout)
        }
        .padding(12)
        .background(.background.secondary, in: .rect(cornerRadius: 10))
    }

    static func colored(_ diff: String) -> AttributedString {
        var out = AttributedString()
        for raw in diff.split(separator: "\n", omittingEmptySubsequences: false).prefix(600) {
            let line = String(raw)
            if line.hasPrefix("diff --git") || line.hasPrefix("index ") || line.hasPrefix("--- ") || line.hasPrefix("+++ ") {
                if line.hasPrefix("+++ ") {
                    var a = AttributedString("\n" + String(line.dropFirst(4)) + "\n")
                    a.font = .system(size: 11, weight: .bold, design: .monospaced)
                    out += a
                }
                continue
            }
            var a = AttributedString(line + "\n")
            if line.hasPrefix("+") { a.foregroundColor = .green }
            else if line.hasPrefix("-") { a.foregroundColor = .red }
            else if line.hasPrefix("@@") { a.foregroundColor = .secondary }
            out += a
        }
        return out
    }
}

private struct Composer: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        @Bindable var model = model
        HStack(alignment: .bottom, spacing: 10) {
            TextField("Message", text: $model.standards.input,
                      prompt: Text(model.standards.scope.standardsPrompt), axis: .vertical)
                .textFieldStyle(.plain)
                .lineLimit(1...8)
                .padding(.horizontal, 12).padding(.vertical, 9)
                .background(.background, in: .rect(cornerRadius: 10))
                .overlay(RoundedRectangle(cornerRadius: 10).stroke(.separator))
                .disabled(model.standards.busy)
            if model.standards.chat?.running == true {
                Button { Task { await model.standards.stop() } } label: {
                    Image(systemName: "stop.circle.fill").font(.system(size: 26))
                }
                .buttonStyle(.plain).foregroundStyle(.secondary)
                .help("Stop (nothing is changed)")
            } else {
                Button { Task { await model.standards.send() } } label: {
                    Image(systemName: "arrow.up.circle.fill").font(.system(size: 26))
                }
                .buttonStyle(.plain)
                .foregroundStyle(model.standards.input.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? Color.secondary : Color.accentColor)
                .keyboardShortcut(.return, modifiers: .command)
                .disabled(model.standards.input.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || model.standards.busy)
                .help("Send (⌘↩)")
            }
        }
        .padding(14)
        .frame(maxWidth: 820)
        .frame(maxWidth: .infinity)
        .background(.bar)
    }
}

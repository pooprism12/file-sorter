import AppKit
import SorterCore
import SwiftUI

/// everything the interface shows, and the only place that starts and stops the watcher.
@MainActor final class AppModel: ObservableObject {
    @Published private(set) var settings = SorterSettings()
    @Published private(set) var activity: [Activity] = []
    @Published private(set) var running = false
    @Published var notice: String?
    @Published var pending: [Planned]?  // files already there, waiting for a decision
    private var store: Store?
    private var watcher: Watcher?

    var root: URL? {
        settings.root.map {
            URL(fileURLWithPath: $0, isDirectory: true)
        }
    }

    var rules: [Rule] {
        settings.rules
    }

    var blocker: String? {
        if root == nil {
            return "Choose a root folder first"
        }
        return rules.contains(where: \.enabled)
            ? nil : "Register directories with their tailored prefixes to sort"
    }

    init() {
        let custom = ProcessInfo.processInfo.environment["FILESORTER_DATA"]  //separate data folder, for testing
        let support = URL.applicationSupportDirectory
        let folder =
            custom.map { URL(fileURLWithPath: $0) } ?? support.appendingPathComponent("mew")
        if custom == nil, !FileManager.default.fileExists(atPath: folder.path) {
            try? FileManager.default.moveItem(
                at: support.appendingPathComponent("File Sorter"), to: folder)
        }  // its earlier name
        do {
            let s = try Store(folder: folder)
            store = s
            (settings, notice) = s.load()
            activity = s.recent()
        } catch { notice = "Settings can't be saved: \(error.localizedDescription)" }
    }

    // ---- settings
    private func change(_ edit: (inout SorterSettings) -> Void) {
        edit(&settings)
        do { try store?.save(settings) } catch {
            notice = "Settings couldn't be saved: \(error.localizedDescription)"
        }
        if running { if blocker == nil { watcher?.update(rules: rules) } else { stop() } }
    }
    func save(_ rule: Rule) {
        change { s in
            if let i = s.rules.firstIndex(where: { $0.id == rule.id }) {
                s.rules[i] = rule
            } else {
                s.rules.append(rule)
            }
        }
    }
    func remove(_ rule: Rule) { change { $0.rules.removeAll { $0.id == rule.id } } }
    func toggle(_ rule: Rule, _ on: Bool) {
        var r = rule
        r.enabled = on
        save(r)
    }
    func chooseRoot() {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.canCreateDirectories = true
        panel.prompt = "Choose"
        panel.message = "Choose the folder to keep organized"
        panel.directoryURL = root
        guard panel.runModal() == .OK, let url = panel.url else { return }
        stop()
        change { $0.root = url.path }
    }

    // ---- start and stop
    func start() {
        guard !running, blocker == nil, let root else { return }
        do {
            let found = try Organizer(root: root, rules: rules).preview()
            if found.isEmpty { begin([]) } else { pending = found }
        } catch { notice = "Can't read the root folder: \(error.localizedDescription)" }
    }
    func begin(_ leave: [Planned]) {
        pending = nil
        guard let root, !running else { return }
        let organizer = Organizer(root: root, rules: rules)
        organizer.leaveAlone = Set(leave.map(\.id))
        let w = Watcher(
            organizer: organizer,
            onEvents: { [weak self] e in DispatchQueue.main.async { self?.record(e) } },
            onStop: { [weak self] m in
                DispatchQueue.main.async {
                    self?.stop()
                    self?.notice = m
                }
            })
        watcher = w
        running = true
        w.start()
    }
    func stop() {
        watcher?.stop()
        watcher = nil
        running = false
    }

    private func record(_ events: [Activity]) {
        activity = Array((events.reversed() + activity).prefix(200))
        do { try store?.append(events) } catch {
            notice = "The log couldn't be written: \(error.localizedDescription)"
        }
    }
    func showLog() {
        if let store {
            NSWorkspace.shared.activateFileViewerSelecting([
                FileManager.default.fileExists(atPath: store.logFile.path)
                    ? store.logFile : store.folder
            ])
        }
    }
    func showRoot() { if let root { NSWorkspace.shared.open(root) } }
}

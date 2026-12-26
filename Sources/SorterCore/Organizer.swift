import Darwin
import Foundation

public struct Activity: Codable, Identifiable, Equatable, Sendable {
    public enum Kind: String, Codable, Sendable { case detected, moved, skipped, failed }
    public var id = UUID()
    public var date = Date()
    public var kind: Kind
    public var file: String
    public var detail: String
    public init(_ kind: Kind, _ file: String, _ detail: String) {
        self.kind = kind
        self.file = file
        self.detail = detail
    }
}

public struct Planned: Identifiable, Equatable, Sendable {
    public var id: UInt64
    public var file: String
    public var directory: String
}

/// Looks through the root folder and moves what is ready. Has no timers of its own; Watcher decides when to scan.
public final class Organizer {
    public let root: URL
    public var rules: [Rule] {
        didSet {
            if rules != oldValue {
                reported.removeAll()
                failed.removeAll()
            }
        }
    }
    /// Files (by inode) the user chose to leave where they are.
    public var leaveAlone: Set<UInt64> = []
    let settle: TimeInterval
    let clock: () -> Date

    struct Stamp: Equatable { let inode: UInt64, size: Int64, sec: Int, nsec: Int }
    private var seen: [String: (stamp: Stamp, since: Date)] = [:]
    private var failed: [String: Stamp] = [:]
    private var reported: Set<String> = []

    public init(
        root: URL, rules: [Rule], settle: TimeInterval = 3, clock: @escaping () -> Date = Date.init
    ) {
        self.root = root
        self.rules = rules
        self.settle = settle
        self.clock = clock
    }

    /// What a start would move right now.
    public func preview() throws -> [Planned] {
        let files = try files()
        return files.compactMap { name, stamp in
            guard !Self.isTemporary(name), let rule = rules.match(name) else { return nil }
            return Planned(id: stamp.inode, file: name, directory: rule.directory)
        }
    }

    /// One pass. `waiting` is true while a file still has to settle, so the caller should scan again soon.
    public func scan() throws -> (events: [Activity], waiting: Bool) {
        let files = try files()
        let names = Set(files.map(\.0))
        let now = clock()
        var events: [Activity] = []
        var waiting = false
        seen = seen.filter { names.contains($0.key) }
        failed = failed.filter { names.contains($0.key) }
        reported.formIntersection(names)
        func once(_ kind: Activity.Kind, _ name: String, _ detail: String) {
            if reported.insert(name).inserted { events.append(Activity(kind, name, detail)) }
        }

        for (name, stamp) in files {
            guard let rule = rules.match(name) else {
                once(.skipped, name, "No matching prefix")
                continue
            }
            if leaveAlone.contains(stamp.inode) {
                once(.skipped, name, "Left in place, as you chose")
                continue
            }
            if Self.isTemporary(name) {
                once(.skipped, name, "Unfinished or temporary file")
                continue
            }
            if failed[name] == stamp { continue }  // try again only once something changes
            once(.detected, name, "Going to \(rule.directory) once it is finished")
            guard let old = seen[name], old.stamp == stamp else {
                seen[name] = (stamp, now)
                waiting = true
                continue
            }
            if now.timeIntervalSince(old.since) < settle || Self.inUse(name, among: names, at: root)
            {
                waiting = true
                continue
            }
            do {
                let final = try Mover.move(name, from: root, to: rule.directory)
                events.append(
                    Activity(
                        .moved, name,
                        final == name
                            ? "Moved to \(rule.directory)"
                            : "Moved to \(rule.directory) as \(final), because the name was taken"))
                seen[name] = nil
                reported.remove(name)
            } catch {
                events.append(Activity(.failed, name, error.localizedDescription))
                failed[name] = stamp
            }
        }
        return (events, waiting)
    }

    /// Ordinary visible files directly inside the root. Folders, links and hidden files are left out.
    private func files() throws -> [(String, Stamp)] {
        try FileManager.default.contentsOfDirectory(atPath: root.path).sorted().compactMap { name in
            var s = stat()
            guard !name.hasPrefix("."), lstat(root.appendingPathComponent(name).path, &s) == 0,
                s.st_mode & S_IFMT == S_IFREG
            else { return nil }
            return (
                name,
                Stamp(
                    inode: s.st_ino, size: s.st_size, sec: s.st_mtimespec.tv_sec,
                    nsec: s.st_mtimespec.tv_nsec)
            )
        }
    }

    static let temporary: Set<String> = [
        "crdownload", "download", "part", "partial", "opdownload", "aria2", "tmp", "temp", "swp",
    ]
    static func isTemporary(_ name: String) -> Bool {
        name.hasPrefix("~$") || temporary.contains((name as NSString).pathExtension.lowercased())
    }

    static func inUse(_ name: String, among names: Set<String>, at root: URL) -> Bool {
        // Firefox keeps name.part beside it; Office keeps an owner file, sometimes without the first two letters
        if names.contains(name + ".part") || names.contains("~$" + name)
            || names.contains("~$" + name.dropFirst(2))
        {
            return true
        }
        var pids = [pid_t](repeating: 0, count: 64)
        let bytes = proc_listpidspath(
            UInt32(PROC_ALL_PIDS), 0, root.appendingPathComponent(name).path,
            UInt32(PROC_LISTPIDSPATH_EXCLUDE_EVTONLY), &pids,
            Int32(pids.count * MemoryLayout<pid_t>.size))
        return bytes > 0
    }
}

import Foundation

public struct SorterSettings: Codable, Equatable, Sendable {
    public var root: String?
    public var rules: [Rule] = []
    public init(root: String? = nil, rules: [Rule] = []) {
        self.root = root
        self.rules = rules
    }
}

/// settings.json and activity.jsonl (one entry a line) in one folder.
public final class Store {
    public let folder: URL
    public var settingsFile: URL { folder.appendingPathComponent("settings.json") }
    public var logFile: URL { folder.appendingPathComponent("activity.jsonl") }

    public init(folder: URL) throws {
        self.folder = folder
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    }

    /// Settings that can't be read are set aside, never overwritten.
    public func load() -> (SorterSettings, warning: String?) {
        guard FileManager.default.fileExists(atPath: settingsFile.path) else {
            return (SorterSettings(), nil)
        }
        do {
            return (
                try JSONDecoder().decode(SorterSettings.self, from: Data(contentsOf: settingsFile)),
                nil
            )
        } catch {
            let aside = folder.appendingPathComponent(
                "settings.unreadable-\(Int(Date().timeIntervalSince1970)).json")
            try? FileManager.default.moveItem(at: settingsFile, to: aside)
            return (
                SorterSettings(),
                "Your settings couldn't be read. The old file was kept as \(aside.lastPathComponent)."
            )
        }
    }

    public func save(_ settings: SorterSettings) throws {
        let e = JSONEncoder()
        e.outputFormatting = [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]
        try e.encode(settings).write(to: settingsFile, options: .atomic)
    }

    public func append(_ events: [Activity]) throws {
        let e = JSONEncoder()
        e.dateEncodingStrategy = .iso8601
        e.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
        var data = Data()
        for event in events {
            data += try e.encode(event)
            data.append(10)
        }
        if !FileManager.default.fileExists(atPath: logFile.path) {
            try data.write(to: logFile)
            return
        }
        let h = try FileHandle(forWritingTo: logFile)
        defer { try? h.close() }
        try h.seekToEnd()
        try h.write(contentsOf: data)
    }

    /// The latest entries, newest first.
    public func recent(_ count: Int = 200) -> [Activity] {
        guard let data = try? Data(contentsOf: logFile) else { return [] }
        let d = JSONDecoder()
        d.dateDecodingStrategy = .iso8601
        return data.split(separator: 10).suffix(count).reversed().compactMap {
            try? d.decode(Activity.self, from: Data($0))
        }
    }
}

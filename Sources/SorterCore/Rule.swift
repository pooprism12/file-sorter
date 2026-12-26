import Foundation

/// One sorting rule: files whose name starts with `prefix` go into `directory`:
/// a full path such as /Users/me/School/MMAI, or a name such as MMAI for a folder inside the root folder.
public struct Rule: Codable, Identifiable, Equatable, Sendable {
    public var id: UUID
    public var directory: String
    public var prefix: String
    public var enabled: Bool

    public init(id: UUID = UUID(), directory: String, prefix: String, enabled: Bool = true) {
        self.id = id
        self.directory = directory
        self.prefix = prefix
        self.enabled = enabled
    }

    /// Tidies what was typed: outer spaces, ~ for the home folder, a slash at the end.
    public static func clean(_ directory: String) -> String {
        var d = directory.trimmingCharacters(in: .whitespaces)
        if d == "~" || d.hasPrefix("~/") { d = (d as NSString).expandingTildeInPath }
        while d.count > 1, d.hasSuffix("/") { d.removeLast() }
        return d
    }

    /// What is wrong with this rule, in words for the user. nil when it is fine.
    public func problem(among others: [Rule]) -> String? {
        if directory.trimmingCharacters(in: .whitespaces).isEmpty {
            return "Choose a folder or enter its name."
        }
        if prefix.trimmingCharacters(in: .whitespaces).isEmpty { return "Enter a prefix." }
        if directory.hasPrefix("/") {
            let parts = directory.dropFirst().split(
                separator: "/", omittingEmptySubsequences: false)
            if directory.contains("\0") || parts.contains(where: { ["", ".", ".."].contains($0) }) {
                return "That isn't a valid folder path."
            }
        } else {
            if directory.contains(":") || directory.contains("\0") {
                return "A directory name can't contain a colon."
            }
            let parts = directory.split(separator: "/", omittingEmptySubsequences: false)
            if parts.contains(where: { $0.isEmpty || $0.hasPrefix(".") }) {
                return "Choose a folder, or enter a name such as CI&AI."
            }
        }
        if prefix.hasPrefix(".") || prefix.contains("/") || prefix.contains(":") {
            return "A prefix can't start with a dot or contain / or :"
        }
        if let twin = others.first(where: { $0.id != id && $0.prefix == prefix }) {
            return "The prefix \(prefix) is already used for \(twin.directory)."
        }
        return nil
    }
}

extension Array where Element == Rule {
    /// The enabled rule for a filename. When several match, the longest prefix wins.
    public func match(_ name: String) -> Rule? {
        filter { $0.enabled && !$0.prefix.isEmpty && name.hasPrefix($0.prefix) }.max {
            $0.prefix.count < $1.prefix.count
        }
    }
}

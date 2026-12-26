import Darwin
import Foundation

public struct MoveError: LocalizedError, Equatable {
    public let message: String
    public var errorDescription: String? { message }
}

/// Moves one file without ever replacing another.
public enum Mover {
    /// Returns the name the file ended up with.
    public static func move(_ name: String, from root: URL, to directory: String) throws -> String {
        let folder = try prepare(directory, in: root)
        let source = root.appendingPathComponent(name).path
        for n in 1...9999 {
            let candidate = n == 1 ? name : numbered(name, n)
            let code = renameWithoutReplacing(source, folder.appendingPathComponent(candidate).path)
            if code == 0 { return candidate }
            if code != EEXIST { throw MoveError(message: explain(code, directory)) }
        }
        throw MoveError(message: "Too many files with this name are already in \(directory).")
    }

    /// report.pdf -> report (2).pdf
    static func numbered(_ name: String, _ n: Int) -> String {
        let s = name as NSString
        let ext = s.pathExtension
        return ext.isEmpty ? "\(name) (\(n))" : "\(s.deletingPathExtension) (\(n)).\(ext)"
    }

    /// nil when `path` is a folder files can go to, otherwise the reason. A folder given by its full path is never created:
    /// if it is missing, it was probably renamed or its disk isn't connected.
    public static func problem(withFolder path: String, root: URL?) -> String? {
        var folder = stat()
        var top = stat()
        guard stat(path, &folder) == 0 else {
            return errno == ENOENT ? "The folder \(path) doesn't exist." : explain(errno, path)
        }
        guard folder.st_mode & S_IFMT == S_IFDIR else { return "\(path) is not a folder." }
        if let root, stat(root.path, &top) == 0, folder.st_dev == top.st_dev,
            folder.st_ino == top.st_ino
        {
            return "That is the root folder itself. Choose a different folder."
        }
        return nil
    }

    /// Creates a destination inside the root if needed. Links are refused, because they could lead outside the root folder.
    private static func prepare(_ directory: String, in root: URL) throws -> URL {
        if directory.hasPrefix("/") {
            if let problem = problem(withFolder: directory, root: root) {
                throw MoveError(message: problem)
            }
            return URL(fileURLWithPath: directory, isDirectory: true)
        }
        var url = root
        for part in directory.split(separator: "/") {
            guard !part.hasPrefix(".") else {
                throw MoveError(message: "\(directory) is not a valid folder name.")
            }
            url.appendPathComponent(String(part))
            if mkdir(url.path, 0o755) != 0, errno != EEXIST {
                throw MoveError(message: explain(errno, directory))
            }
            var info = stat()
            guard lstat(url.path, &info) == 0 else {
                throw MoveError(message: explain(errno, directory))
            }
            switch info.st_mode & S_IFMT {
            case S_IFDIR: break
            case S_IFLNK: throw MoveError(message: "\(part) is a link, not a real folder.")
            default: throw MoveError(message: "A file named \(part) is in the way of the folder.")
            }
        }
        return url
    }

    /// 0 or an error number. The system refuses in one step if the name is taken, so nothing can slip in between.
    static func renameWithoutReplacing(_ from: String, _ to: String) -> Int32 {
        if renamex_np(from, to, UInt32(RENAME_EXCL)) == 0 { return 0 }
        let code = errno
        guard code == ENOTSUP || code == EINVAL else { return code }
        // Some external drives lack that. Reserve the name with an empty file of our own, then move onto it.
        let fd = open(to, O_CREAT | O_EXCL | O_WRONLY, 0o600)
        guard fd >= 0 else { return errno }
        close(fd)
        if rename(from, to) == 0 { return 0 }
        let failed = errno
        unlink(to)
        return failed
    }

    static func explain(_ code: Int32, _ directory: String) -> String {
        switch code {
        case EACCES, EPERM:
            return
                "macOS denied access. The file may be locked, or mew needs permission in System Settings > Privacy & Security > Files and Folders."
        case ENOENT: return "The file disappeared before it could be moved."
        case ENOSPC: return "The disk is full."
        case EROFS: return "This disk is read-only."
        case EXDEV: return "\(directory) is on a different disk."
        case ENAMETOOLONG: return "The name is too long."
        default: return String(cString: strerror(code)) + "."
        }
    }
}

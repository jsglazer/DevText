import Foundation

/// The recent file list that the editor keeps. The format is defined in `editor/src/devtext/recent.py`.
public enum RecentFiles {
    public struct Entry: Equatable, Sendable {
        public let path: String
        /// The file name, with its folder if another entry has the same name.
        public let title: String
    }

    public static var url: URL {
        FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".config/devtext/recent.json")
    }

    /// The files that still exist, newest first. A missing or damaged list is empty.
    public static func load(from url: URL = url) -> [Entry] {
        guard let data = try? Data(contentsOf: url),
              let paths = try? JSONDecoder().decode([String].self, from: data)
        else { return [] }
        return entries(paths.filter { FileManager.default.fileExists(atPath: $0) })
    }

    /// The document saved last, or the newest recent file if that one is gone. The editor keeps it in its options,
    /// which are defined in `editor/src/devtext/settings.py`.
    public static func lastEdited(in folder: URL = url.deletingLastPathComponent()) -> String? {
        let saved = (try? Data(contentsOf: folder.appendingPathComponent("settings.json")))
            .flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }?["last_edited"] as? String
        if let saved, FileManager.default.fileExists(atPath: saved) { return saved }
        return load(from: folder.appendingPathComponent(url.lastPathComponent)).first?.path
    }

    public static func entries(_ paths: [String]) -> [Entry] {
        let names = paths.map { ($0 as NSString).lastPathComponent }
        return zip(paths, names).map { path, name in
            let isShared = names.filter { $0 == name }.count > 1
            let folder = ((path as NSString).deletingLastPathComponent as NSString).abbreviatingWithTildeInPath
            return Entry(path: path, title: isShared ? "\(name) — \(folder)" : name)
        }
    }
}

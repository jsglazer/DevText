import Foundation

/// What a window shows when it opens.
public enum EditorDocument: Equatable, Sendable {
    case untitled
    case file(String)
    /// The user's stylesheet.
    case styles

    public var arguments: [String] {
        switch self {
        case .untitled: []
        case let .file(path): ["--", path]
        case .styles: ["--styles"]
        }
    }
}

public enum EditorLaunch {
    /// Environment for the bundled editor: the few variables it needs, plus its terminal's abilities.
    public static func environment(from current: [String: String]) -> [String] {
        var values = current.filter { ["HOME", "USER", "LOGNAME", "PATH", "TMPDIR"].contains($0.key) }
        values["LANG"] = "en_US.UTF-8"
        values["TERM"] = "xterm-256color"
        values["COLORTERM"] = "truecolor"
        values["DEVTEXT_HOST"] = "1"
        // Milliseconds to wait before a lone Esc counts as the Esc key.
        values["ESCDELAY"] = "25"
        return values.map { "\($0.key)=\($0.value)" }.sorted()
    }
}

/// Bytes the menus send to the editor. They match the key bindings in `editor/src/devtext`.
public enum EditorKey {
    public static let save: [UInt8] = [0x13] // ctrl+s
    public static let saveAs: [UInt8] = Array("\u{1B}[24~".utf8) // f12
    public static let search: [UInt8] = [0x06] // ctrl+f
    public static let outline: [UInt8] = [0x14] // ctrl+t
    public static let sidebar: [UInt8] = [0x02] // ctrl+b
    public static let palette: [UInt8] = [0x10] // ctrl+p
    public static let quit: [UInt8] = [0x11] // ctrl+q
    public static let undo: [UInt8] = [0x1A] // ctrl+z
    public static let redo: [UInt8] = [0x19] // ctrl+y
    public static let cut: [UInt8] = [0x18] // ctrl+x
    public static let copy: [UInt8] = [0x03] // ctrl+c
    public static let selectAll: [UInt8] = Array("\u{1B}[18~".utf8) // f7
}

public enum FontSize {
    public static let standard = 15.0

    public static func clamp(_ size: Double) -> Double {
        min(48, max(8, size))
    }
}

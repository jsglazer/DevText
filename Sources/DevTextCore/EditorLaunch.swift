import Foundation

/// What a tab shows when it opens.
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
    public static let save = option("s")
    public static let saveAs: [UInt8] = Array("\u{1B}[24~".utf8) // f12
    public static let search = option("f")
    public static let lineNumbers = option("l")
    public static let lineWrap = option("w")
    public static let lineStart: [UInt8] = Array("\u{1B}[H".utf8) // home
    public static let lineEnd: [UInt8] = Array("\u{1B}[F".utf8) // end
    public static let selectToLineStart: [UInt8] = Array("\u{1B}[1;2H".utf8) // shift+home
    public static let selectToLineEnd: [UInt8] = Array("\u{1B}[1;2F".utf8) // shift+end
    public static let documentStart: [UInt8] = Array("\u{1B}[1;9A".utf8) // super+up
    public static let documentEnd: [UInt8] = Array("\u{1B}[1;9B".utf8) // super+down
    public static let selectToDocumentStart: [UInt8] = Array("\u{1B}[1;10A".utf8) // shift+super+up
    public static let selectToDocumentEnd: [UInt8] = Array("\u{1B}[1;10B".utf8) // shift+super+down
    public static let moveLinesUp: [UInt8] = Array("\u{1B}[1;7A".utf8) // alt+ctrl+up
    public static let moveLinesDown: [UInt8] = Array("\u{1B}[1;7B".utf8) // alt+ctrl+down
    public static let outline = option("t")
    public static let recentFiles = option("r")
    public static let refresh: [UInt8] = Array("\u{1B}[114;4u".utf8) // alt+shift+r
    public static let switchList: [UInt8] = Array("\u{1B}[9;5u".utf8) // ctrl+tab
    public static let sidebar = option("b")
    public static let palette = option("p")
    public static let quit = option("q")
    public static let undo: [UInt8] = [0x1A] // ctrl+z
    public static let redo: [UInt8] = [0x19] // ctrl+y
    public static let cut: [UInt8] = [0x18] // ctrl+x
    public static let copy: [UInt8] = [0x03] // ctrl+c
    public static let selectAll: [UInt8] = Array("\u{1B}[18~".utf8) // f7

    /// Option and a letter. The short form, Esc and the letter, can be read as two keys or as a word movement.
    private static func option(_ letter: Unicode.Scalar) -> [UInt8] {
        Array("\u{1B}[\(letter.value);3u".utf8)
    }
}

public enum FontSize {
    public static let standard = 15.0

    public static func clamp(_ size: Double) -> Double {
        min(48, max(8, size))
    }
}

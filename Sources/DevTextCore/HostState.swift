import Foundation

/// An sRGB colour with components from 0 to 1.
public struct PageColor: Equatable, Sendable {
    public let red: Double
    public let green: Double
    public let blue: Double

    public init(red: Double, green: Double, blue: Double) {
        self.red = red
        self.green = green
        self.blue = blue
    }

    /// Parses `#rrggbb`.
    public init?(hex: String) {
        guard hex.count == 7, hex.hasPrefix("#"), let value = UInt32(hex.dropFirst(), radix: 16) else { return nil }
        red = Double((value >> 16) & 0xFF) / 255
        green = Double((value >> 8) & 0xFF) / 255
        blue = Double(value & 0xFF) / 255
    }

    public var isDark: Bool {
        0.2126 * red + 0.7152 * green + 0.0722 * blue < 0.5
    }
}

/// What the editor reports through its terminal title. The format is defined in `editor/src/devtext/host.py`:
/// `DEVTEXT;<unsaved 0|1>;<#rrggbb page colour>;<percent-encoded path>`.
public struct HostState: Equatable, Sendable {
    /// The title that asks the app to show its Open panel.
    public static let openRequest = "DEVTEXT;open"

    /// The file that a title asks the app to open: `DEVTEXT;open;<percent-encoded path>`.
    public static func requestedFile(title: String) -> String? {
        let prefix = openRequest + ";"
        guard title.hasPrefix(prefix),
              let path = String(title.dropFirst(prefix.count)).removingPercentEncoding, path.hasPrefix("/")
        else { return nil }
        return path
    }

    public var isUnsaved: Bool
    public var background: PageColor?
    /// Nil for a document that has never been saved.
    public var path: String?

    public init(isUnsaved: Bool = false, background: PageColor? = nil, path: String? = nil) {
        self.isUnsaved = isUnsaved
        self.background = background
        self.path = path
    }

    /// Returns nil for a title that is not a state report.
    public init?(title: String) {
        let fields = title.split(separator: ";", omittingEmptySubsequences: false)
        guard fields.count == 4, fields[0] == "DEVTEXT", fields[1] == "0" || fields[1] == "1",
              let path = String(fields[3]).removingPercentEncoding
        else { return nil }
        self.init(isUnsaved: fields[1] == "1", background: PageColor(hex: String(fields[2])), path: path.isEmpty ? nil : path)
    }

    /// The full path for the title bar, with the home folder as `~`.
    public var displayPath: String {
        path.map { ($0 as NSString).abbreviatingWithTildeInPath } ?? displayName
    }

    public var displayName: String {
        path.map { URL(fileURLWithPath: $0).lastPathComponent } ?? "Untitled"
    }
}

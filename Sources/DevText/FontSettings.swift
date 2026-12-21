import AppKit
import DevTextCore

/// The editor font, shared by all windows and remembered between launches.
@MainActor
final class FontSettings {
    static let shared = FontSettings()

    private static let familyKey = "FontFamily"
    private static let sizeKey = "FontSize"
    private static let preferred = ["Fira Code", "FiraCode Nerd Font Mono", "SF Mono", "Menlo"]

    var onChange: (() -> Void)?

    var family: String {
        get {
            let saved = UserDefaults.standard.string(forKey: Self.familyKey)
            let candidates = [saved].compactMap(\.self) + Self.preferred
            return candidates.first { Self.font(family: $0, size: 12) != nil } ?? "Menlo"
        }
        set {
            UserDefaults.standard.set(newValue, forKey: Self.familyKey)
            onChange?()
        }
    }

    var size: Double {
        get {
            let saved = UserDefaults.standard.double(forKey: Self.sizeKey)
            return saved == 0 ? FontSize.standard : FontSize.clamp(saved)
        }
        set {
            UserDefaults.standard.set(FontSize.clamp(newValue), forKey: Self.sizeKey)
            onChange?()
        }
    }

    var font: NSFont {
        Self.font(family: family, size: size) ?? .monospacedSystemFont(ofSize: size, weight: .regular)
    }

    /// Installed fixed-width families.
    static var families: [String] {
        let names = NSFontManager.shared.availableFontNames(with: .fixedPitchFontMask) ?? []
        let families = names.compactMap { NSFont(name: $0, size: 12)?.familyName }.filter { !$0.hasPrefix(".") }
        return Set(families).sorted()
    }

    private static func font(family: String, size: Double) -> NSFont? {
        NSFontManager.shared.font(withFamily: family, traits: [], weight: 5, size: size)
    }
}

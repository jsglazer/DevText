import AppKit
import DevStyleKit
import DevTextCore
import Observation

/// Follows the DevStyle profile and saves its CSS for the editors, which check the file for changes. The editor in a
/// terminal uses the last one saved. The font stays with `FontSettings`.
@MainActor
final class StyleBridge {
    let store = DevStyleStore()

    private let file = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent(".config/devtext/theme.css")
    /// Runs when the profile or the Mac's appearance changes.
    var onChange: (() -> Void)?
    private var appearance: NSKeyValueObservation?

    init() {
        observe()
        appearance = NSApp.observe(\.effectiveAppearance) { [weak self] _, _ in
            Task { @MainActor in self?.changed() }
        }
    }

    var theme: DSTheme {
        // The system's own appearance: the windows take the profile's.
        store.theme(for: NSApp.effectiveAppearance.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua ? .dark : .light)
    }

    /// The editor's background.
    var page: PageColor {
        let color = theme.dsColor("editor-bg")
        return PageColor(red: color.red, green: color.green, blue: color.blue)
    }

    func color(_ token: String) -> NSColor {
        let color = theme.dsColor(token)
        return NSColor(srgbRed: color.red, green: color.green, blue: color.blue, alpha: 1)
    }

    func choose(_ id: String) {
        do {
            try store.chooseProfile(id)
        } catch {
            NSAlert(error: error).runModal()
        }
    }

    /// Without the file, the editors use DevText's own colours.
    func save() {
        let css = Data(theme.profile.css.utf8)
        guard css != (try? Data(contentsOf: file)) else { return }
        try? FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
        try? css.write(to: file, options: .atomic)
    }

    private func changed() {
        save()
        onChange?()
    }

    private func observe() {
        withObservationTracking {
            _ = store.light
            _ = store.dark
        } onChange: { [weak self] in
            Task { @MainActor in
                self?.changed()
                self?.observe()
            }
        }
    }
}

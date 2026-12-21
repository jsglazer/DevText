import AppKit
import DevTextCore

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate, NSMenuDelegate {
    private var controllers: [EditorWindowController] = []
    private let fontMenu = NSMenu(title: "Font")
    private let recentMenu = NSMenu(title: "Open Recent")

    func applicationWillFinishLaunching(_: Notification) {
        NSWindow.allowsAutomaticWindowTabbing = false
        fontMenu.delegate = self
        recentMenu.delegate = self
        NSApp.mainMenu = MainMenu.make(fontMenu: fontMenu, recentMenu: recentMenu)
        FontSettings.shared.onChange = { [weak self] in
            self?.controllers.forEach { $0.applyFont() }
        }
    }

    func applicationDidFinishLaunching(_: Notification) {
        NSApp.activate()
    }

    // MARK: Opening

    func applicationOpenUntitledFile(_: NSApplication) -> Bool {
        open(.untitled)
        return true
    }

    func application(_: NSApplication, open urls: [URL]) {
        for url in urls where url.isFileURL {
            open(.file(url.path))
        }
    }

    @objc func newDocument(_: Any?) {
        open(.untitled)
    }

    @objc func openDocument(_: Any?) {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = true
        // Any file can be chosen, because macOS doesn't know every text format. The editor checks the contents.
        guard panel.runModal() == .OK else { return }
        panel.urls.forEach { open(.file($0.path)) }
    }

    @objc func openRecent(_ sender: NSMenuItem) {
        if let path = sender.representedObject as? String { openFile(path) }
    }

    func openFile(_ path: String) {
        open(.file(path))
    }

    @objc func editStyles(_: Any?) {
        open(.styles)
    }

    private func open(_ document: EditorDocument) {
        if case let .file(path) = document, let existing = controllers.first(where: { $0.state.path == path }) {
            existing.window?.makeKeyAndOrderFront(nil)
            return
        }
        guard let editor = Bundle.main.resourceURL?.appendingPathComponent("editor/devtext"),
              FileManager.default.isExecutableFile(atPath: editor.path)
        else {
            let alert = NSAlert()
            alert.messageText = "DevText is damaged"
            alert.informativeText = "The editor inside the app is missing. Install DevText again."
            alert.runModal()
            return
        }
        let controller = EditorWindowController(document: document, editor: editor)
        controller.onClose = { [weak self] closed in
            self?.controllers.removeAll { $0 === closed }
        }
        if let front = controllers.last?.window, let window = controller.window {
            window.setFrame(front.frame.offsetBy(dx: 24, dy: -24), display: false)
        }
        controllers.append(controller)
        controller.showWindow(nil)
    }

    // MARK: Quitting

    func applicationShouldTerminateAfterLastWindowClosed(_: NSApplication) -> Bool {
        true
    }

    func applicationShouldTerminate(_: NSApplication) -> NSApplication.TerminateReply {
        let unsaved = controllers.filter(\.state.isUnsaved)
        if unsaved.isEmpty { return .terminateNow }
        // Each editor asks about its own changes. The app quits when its last window closes.
        unsaved.forEach { $0.requestClose() }
        controllers.filter { !$0.state.isUnsaved }.forEach { $0.window?.close() }
        return .terminateCancel
    }

    // MARK: Menus that change

    @objc func makeTextBigger(_: Any?) { FontSettings.shared.size += 1 }
    @objc func makeTextSmaller(_: Any?) { FontSettings.shared.size -= 1 }
    @objc func resetTextSize(_: Any?) { FontSettings.shared.size = FontSize.standard }

    @objc func chooseFont(_ sender: NSMenuItem) {
        FontSettings.shared.family = sender.title
    }

    func menuNeedsUpdate(_ menu: NSMenu) {
        if menu === recentMenu {
            showRecentFiles()
            return
        }
        guard menu === fontMenu else { return }
        let current = FontSettings.shared.family
        menu.items = FontSettings.families.map { family in
            let item = NSMenuItem(title: family, action: #selector(chooseFont), keyEquivalent: "")
            item.state = family == current ? .on : .off
            return item
        }
    }

    private func showRecentFiles() {
        recentMenu.items = RecentFiles.load().map { file in
            let item = NSMenuItem(title: file.title, action: #selector(openRecent), keyEquivalent: "")
            item.representedObject = file.path
            item.toolTip = file.path
            return item
        }
        if recentMenu.items.isEmpty {
            recentMenu.items = [NSMenuItem(title: "No Recent Files", action: nil, keyEquivalent: "")]
        }
    }
}

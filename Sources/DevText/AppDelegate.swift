import AppKit
import DevStyleKit
import DevTextCore

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate, NSMenuDelegate, NSMenuItemValidation {
    private var controllers: [EditorWindowController] = []
    private lazy var style = StyleBridge()
    private let profileMenu = NSMenu(title: "Style Profile")
    private let fontMenu = NSMenu(title: "Font")
    private let recentMenu = NSMenu(title: "Open Recent")

    func applicationWillFinishLaunching(_: Notification) {
        // The app adds tabs itself. AppKit's own tab menu items would also take Control-Tab from the sidebar.
        NSWindow.allowsAutomaticWindowTabbing = false
        profileMenu.delegate = self
        fontMenu.delegate = self
        recentMenu.delegate = self
        NSApp.mainMenu = MainMenu.make(fontMenu: fontMenu, profileMenu: profileMenu, recentMenu: recentMenu)
        // The editors read the profile when they start.
        style.save()
        style.onChange = { [weak self] in self?.colourTabs() }
        FontSettings.shared.onChange = { [weak self] in
            self?.controllers.forEach { $0.applyFont() }
        }
    }

    func applicationDidFinishLaunching(_: Notification) {
        NSApp.activate()
    }

    // MARK: Opening

    /// Runs when the app starts without a file to open.
    func applicationOpenUntitledFile(_: NSApplication) -> Bool {
        open(RecentFiles.lastEdited().map(EditorDocument.file) ?? .untitled)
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

    /// Opens a document in a new tab of the given window, or of the front one.
    func open(_ document: EditorDocument, in window: NSWindow? = nil) {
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
        let controller = EditorWindowController(document: document, editor: editor, page: style.page)
        controller.onClose = { [weak self] closed in
            self?.controllers.removeAll { $0 === closed }
        }
        controller.onTabChange = { [weak self] in self?.colourTabs() }
        let host = window ?? frontWindow
        controllers.append(controller)
        if let host, let tab = controller.window {
            (host.tabGroup?.windows.last ?? host).addTabbedWindow(tab, ordered: .above)
        }
        controller.showWindow(nil)
    }

    private func colourTabs() {
        // Halfway to the page, because the text on it is white in dark windows and black in light ones.
        let accent = style.color("accent")
        let background = accent.blended(withFraction: 0.5, of: style.color("editor-bg")) ?? accent
        controllers.forEach { $0.colourTab(background: background) }
    }

    /// The editor window nearest the front. Tabs that aren't showing and minimized windows don't count.
    private var frontWindow: NSWindow? {
        NSApp.orderedWindows.first { $0.isVisible && $0.windowController is EditorWindowController }
    }

    /// Windows whose tabs are not in the front window.
    private var otherWindows: [NSWindow] {
        guard let front = frontWindow else { return [] }
        let tabs = front.tabbedWindows ?? [front]
        return controllers.compactMap(\.window).filter { !tabs.contains($0) }
    }

    /// Moves every tab to the front window. AppKit's own command does nothing while automatic tabs are off.
    @objc func mergeWindows(_: Any?) {
        guard let front = frontWindow else { return }
        for window in otherWindows {
            (front.tabGroup?.windows.last ?? front).addTabbedWindow(window, ordered: .above)
        }
        front.makeKeyAndOrderFront(nil)
    }

    func validateMenuItem(_ item: NSMenuItem) -> Bool {
        if item.action == #selector(followSharedStyle) {
            item.state = style.store.followsShared ? .on : .off
            return style.store.canShare
        }
        return item.action != #selector(mergeWindows) || !otherWindows.isEmpty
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

    @objc func chooseProfile(_ sender: NSMenuItem) {
        if let id = sender.representedObject as? String { style.choose(id) }
    }

    @objc func followSharedStyle(_: Any?) {
        style.store.setFollowsShared(!style.store.followsShared)
    }

    func menuNeedsUpdate(_ menu: NSMenu) {
        if menu === profileMenu {
            showProfiles()
            return
        }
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

    private func showProfiles() {
        let showing = style.theme.profile.id
        profileMenu.items = DSSelection.menuProfiles(style.store.profiles).map { profile in
            let item = NSMenuItem(title: profile.name, action: #selector(chooseProfile), keyEquivalent: "")
            item.representedObject = profile.id
            item.state = profile.id == showing ? .on : .off
            return item
        }
        profileMenu.items.append(.separator())
        profileMenu.items.append(
            NSMenuItem(title: "Follow Shared Style", action: #selector(followSharedStyle), keyEquivalent: "")
        )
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

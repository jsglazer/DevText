import AppKit
import DevTextCore
import SwiftTerm

/// One tab with one editor process in an embedded terminal. The editor owns the document and asks about
/// unsaved changes itself; this class only passes on menu commands and shows the state it reports.
@MainActor
final class EditorWindowController: NSWindowController, NSWindowDelegate, LocalProcessTerminalViewDelegate, NSMenuItemValidation {
    private let terminal: LocalProcessTerminalView
    private(set) var state: HostState
    private var isRunning = true
    var onClose: ((EditorWindowController) -> Void)?
    /// Runs when this tab comes to the front or gets another name.
    var onTabChange: (() -> Void)?

    /// `page` is the colour to show until the editor reports its own.
    init(document: EditorDocument, editor: URL, page: PageColor) {
        let frame = NSRect(x: 0, y: 0, width: 1100, height: 720)
        terminal = LocalProcessTerminalView(frame: frame)
        if case let .file(path) = document {
            state = HostState(path: path)
        } else {
            state = HostState()
        }
        let window = NSWindow(
            contentRect: frame,
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered,
            defer: false
        )
        super.init(window: window)

        window.delegate = self
        window.isReleasedWhenClosed = false
        window.isRestorable = false
        window.tabbingMode = .automatic
        window.titlebarAppearsTransparent = true
        window.contentMinSize = NSSize(width: 480, height: 260)
        window.contentView = terminal
        window.center()

        terminal.processDelegate = self
        terminal.font = FontSettings.shared.font
        state.background = page
        showState()

        terminal.startProcess(
            executable: editor.path,
            args: document.arguments,
            environment: EditorLaunch.environment(from: ProcessInfo.processInfo.environment),
            currentDirectory: FileManager.default.homeDirectoryForCurrentUser.path
        )
        window.makeFirstResponder(terminal)
    }

    @available(*, unavailable)
    required init?(coder _: NSCoder) {
        fatalError("EditorWindowController is created in code")
    }

    func applyFont() {
        terminal.font = FontSettings.shared.font
    }

    /// Asks the editor to quit. It shows its own question if there are unsaved changes.
    func requestClose() {
        window?.makeKeyAndOrderFront(nil)
        terminal.send(EditorKey.quit)
    }

    private func showState() {
        guard let window else { return }
        window.title = state.displayPath
        window.tab.title = state.displayName
        onTabChange?()
        window.representedURL = state.path.map { URL(fileURLWithPath: $0) }
        window.isDocumentEdited = state.isUnsaved
        if let page = state.background {
            let color = NSColor(srgbRed: page.red, green: page.green, blue: page.blue, alpha: 1)
            window.backgroundColor = color
            terminal.nativeBackgroundColor = color
            window.appearance = NSAppearance(named: page.isDark ? .darkAqua : .aqua)
        }
    }

    /// Gives the tab that shows in its window a coloured background. macOS chooses the colour of the text itself.
    func colourTab(background: NSColor) {
        guard let window else { return }
        let isShowing = (window.tabGroup?.selectedWindow ?? window) === window
        window.tab.attributedTitle = isShowing ? NSAttributedString(
            string: "  \(state.displayName)  ",
            attributes: [.backgroundColor: background, .font: NSFont.boldSystemFont(ofSize: 11)]
        ) : nil
    }

    // MARK: Window

    func windowDidBecomeMain(_: Notification) {
        onTabChange?()
    }

    func windowShouldClose(_: NSWindow) -> Bool {
        guard isRunning, state.isUnsaved else { return true }
        requestClose()
        return false
    }

    func windowWillClose(_: Notification) {
        if isRunning {
            isRunning = false
            terminal.terminate()
        }
        onClose?(self)
    }

    /// The + button in the tab bar.
    override func newWindowForTab(_: Any?) {
        (NSApp.delegate as? AppDelegate)?.open(.untitled, in: window)
    }

    // MARK: Menu commands

    func validateMenuItem(_ item: NSMenuItem) -> Bool {
        if item.action == #selector(moveToNewWindow) { return (window?.tabbedWindows?.count ?? 1) > 1 }
        return isRunning
    }

    @objc func moveToNewWindow(_ sender: Any?) { window?.moveTabToNewWindow(sender) }

    @objc func saveDocument(_: Any?) { terminal.send(EditorKey.save) }
    @objc func saveDocumentAs(_: Any?) { terminal.send(EditorKey.saveAs) }
    @objc func refreshDocument(_: Any?) { terminal.send(EditorKey.refresh) }
    @objc func undo(_: Any?) { terminal.send(EditorKey.undo) }
    @objc func redo(_: Any?) { terminal.send(EditorKey.redo) }
    @objc func cutText(_: Any?) { terminal.send(EditorKey.cut) }
    @objc func copyText(_: Any?) { terminal.send(EditorKey.copy) }
    @objc func pasteText(_ sender: Any?) { terminal.paste(sender ?? self) }
    @objc func selectAllText(_: Any?) { terminal.send(EditorKey.selectAll) }
    @objc func findText(_: Any?) { terminal.send(EditorKey.search) }
    @objc func showOutline(_: Any?) { terminal.send(EditorKey.outline) }
    @objc func showRecentFiles(_: Any?) { terminal.send(EditorKey.recentFiles) }
    @objc func switchSidebarList(_: Any?) { terminal.send(EditorKey.switchList) }
    @objc func toggleEditorSidebar(_: Any?) { terminal.send(EditorKey.sidebar) }
    @objc func toggleLineNumbers(_: Any?) { terminal.send(EditorKey.lineNumbers) }
    @objc func toggleLineWrap(_: Any?) { terminal.send(EditorKey.lineWrap) }
    @objc func goToLineStart(_: Any?) { terminal.send(EditorKey.lineStart) }
    @objc func goToLineEnd(_: Any?) { terminal.send(EditorKey.lineEnd) }
    @objc func goToDocumentStart(_: Any?) { terminal.send(EditorKey.documentStart) }
    @objc func goToDocumentEnd(_: Any?) { terminal.send(EditorKey.documentEnd) }
    @objc func selectToLineStart(_: Any?) { terminal.send(EditorKey.selectToLineStart) }
    @objc func selectToLineEnd(_: Any?) { terminal.send(EditorKey.selectToLineEnd) }
    @objc func selectToDocumentStart(_: Any?) { terminal.send(EditorKey.selectToDocumentStart) }
    @objc func selectToDocumentEnd(_: Any?) { terminal.send(EditorKey.selectToDocumentEnd) }
    @objc func moveLinesUp(_: Any?) { terminal.send(EditorKey.moveLinesUp) }
    @objc func moveLinesDown(_: Any?) { terminal.send(EditorKey.moveLinesDown) }
    @objc func showPalette(_: Any?) { terminal.send(EditorKey.palette) }

    // MARK: Editor process

    func setTerminalTitle(source _: LocalProcessTerminalView, title: String) {
        if title == HostState.openRequest {
            // The panel blocks, so let the terminal finish reading first.
            DispatchQueue.main.async {
                NSApp.sendAction(#selector(AppDelegate.openDocument), to: nil, from: nil)
            }
            return
        }
        if let path = HostState.requestedFile(title: title) {
            DispatchQueue.main.async {
                (NSApp.delegate as? AppDelegate)?.openFile(path)
            }
            return
        }
        guard isRunning, let reported = HostState(title: title) else { return }
        state = reported
        showState()
    }

    func processTerminated(source _: TerminalView, exitCode: Int32?) {
        guard isRunning else { return }
        isRunning = false
        state.isUnsaved = false
        if exitCode == 0 {
            window?.close()
        } else {
            // Keep the window so that the editor's message can be read.
            showState()
        }
    }

    func processFailedToStart(source _: TerminalView, error _: LocalProcessError) {
        isRunning = false
    }

    func sizeChanged(source _: LocalProcessTerminalView, newCols _: Int, newRows _: Int) {}
    func hostCurrentDirectoryUpdate(source _: TerminalView, directory _: String?) {}
}

import AppKit

@MainActor
enum MainMenu {
    static func make(fontMenu: NSMenu, profileMenu: NSMenu, recentMenu: NSMenu) -> NSMenu {
        let main = NSMenu()
        add("DevText", to: main, [
            item("About DevText", #selector(NSApplication.orderFrontStandardAboutPanel(_:))),
            .separator(),
            item("Edit Styles…", #selector(AppDelegate.editStyles), ","),
            .separator(),
            item("Hide DevText", #selector(NSApplication.hide(_:)), "h"),
            item("Hide Others", #selector(NSApplication.hideOtherApplications(_:)), "h", [.command, .option]),
            item("Show All", #selector(NSApplication.unhideAllApplications(_:))),
            .separator(),
            item("Quit DevText", #selector(NSApplication.terminate(_:)), "q"),
        ])
        add("File", to: main, [
            item("New", #selector(AppDelegate.newDocument), "n"),
            item("Open…", #selector(AppDelegate.openDocument), "o"),
            submenu("Open Recent", recentMenu),
            .separator(),
            item("Close", #selector(NSWindow.performClose(_:)), "w"),
            item("Save", #selector(EditorWindowController.saveDocument), "s"),
            item("Save As…", #selector(EditorWindowController.saveDocumentAs), "s", [.command, .shift]),
            item("Refresh from Disk", #selector(EditorWindowController.refreshDocument), "r", [.command, .shift]),
        ])
        add("Edit", to: main, editItems())
        add("View", to: main, viewItems(fontMenu: fontMenu, profileMenu: profileMenu))
        NSApp.windowsMenu = add("Window", to: main, [
            item("Minimize", #selector(NSWindow.performMiniaturize(_:)), "m"),
            item("Zoom", #selector(NSWindow.performZoom(_:))),
            .separator(),
            item("Show Previous Tab", #selector(NSWindow.selectPreviousTab(_:)), "[", [.command, .shift]),
            item("Show Next Tab", #selector(NSWindow.selectNextTab(_:)), "]", [.command, .shift]),
            item("Merge All Windows", #selector(AppDelegate.mergeWindows)),
        ])
        return main
    }

    private static let upArrow = "\u{F700}", downArrow = "\u{F701}", leftArrow = "\u{F702}", rightArrow = "\u{F703}"

    private static func editItems() -> [NSMenuItem] {
        [
            item("Undo", #selector(EditorWindowController.undo), "z"),
            item("Redo", #selector(EditorWindowController.redo), "z", [.command, .shift]),
            .separator(),
            item("Cut", #selector(EditorWindowController.cutText), "x"),
            item("Copy", #selector(EditorWindowController.copyText), "c"),
            item("Paste", #selector(EditorWindowController.pasteText), "v"),
            item("Select All", #selector(EditorWindowController.selectAllText), "a"),
            .separator(),
            item("Find…", #selector(EditorWindowController.findText), "f"),
            item("Go to Start of Line", #selector(EditorWindowController.goToLineStart), leftArrow),
            item("Go to End of Line", #selector(EditorWindowController.goToLineEnd), rightArrow),
            item("Go to Top", #selector(EditorWindowController.goToDocumentStart), upArrow),
            item("Go to Bottom", #selector(EditorWindowController.goToDocumentEnd), downArrow),
            .separator(),
            item("Select to Start of Line", #selector(EditorWindowController.selectToLineStart), leftArrow, [.command, .shift]),
            item("Select to End of Line", #selector(EditorWindowController.selectToLineEnd), rightArrow, [.command, .shift]),
            item("Select to Top", #selector(EditorWindowController.selectToDocumentStart), upArrow, [.command, .shift]),
            item("Select to Bottom", #selector(EditorWindowController.selectToDocumentEnd), downArrow, [.command, .shift]),
            .separator(),
            item("Move Lines Up", #selector(EditorWindowController.moveLinesUp), upArrow, [.control, .option]),
            item("Move Lines Down", #selector(EditorWindowController.moveLinesDown), downArrow, [.control, .option]),
        ]
    }

    private static func viewItems(fontMenu: NSMenu, profileMenu: NSMenu) -> [NSMenuItem] {
        [
            item("Toggle Sidebar", #selector(EditorWindowController.toggleEditorSidebar), "b"),
            item("Go to Outline", #selector(EditorWindowController.showOutline), "t"),
            item("Go to Recent Files", #selector(EditorWindowController.showRecentFiles), "r"),
            item("Switch Outline and Recent Files", #selector(EditorWindowController.switchSidebarList), "\t", .control),
            item("Toggle Line Numbers", #selector(EditorWindowController.toggleLineNumbers), "l"),
            item("Toggle Line Wrap", #selector(EditorWindowController.toggleLineWrap), "w", [.command, .control]),
            item("Command Palette", #selector(EditorWindowController.showPalette), "p", [.command, .shift]),
            .separator(),
            // The same name as in the menu that macOS shows for a tab.
            item("Move Tab to New Window", #selector(EditorWindowController.moveToNewWindow)),
            .separator(),
            submenu("Style Profile", profileMenu),
            submenu("Font", fontMenu),
            item("Bigger", #selector(AppDelegate.makeTextBigger), "+"),
            item("Smaller", #selector(AppDelegate.makeTextSmaller), "-"),
            item("Standard Size", #selector(AppDelegate.resetTextSize), "0"),
            .separator(),
            item("Enter Full Screen", #selector(NSWindow.toggleFullScreen(_:)), "f", [.command, .control]),
        ]
    }

    @discardableResult
    private static func add(_ title: String, to main: NSMenu, _ items: [NSMenuItem]) -> NSMenu {
        let menu = NSMenu(title: title)
        menu.items = items
        main.addItem(submenu(title, menu))
        return menu
    }

    private static func submenu(_ title: String, _ menu: NSMenu) -> NSMenuItem {
        let holder = NSMenuItem(title: title, action: nil, keyEquivalent: "")
        holder.submenu = menu
        return holder
    }

    private static func item(
        _ title: String, _ action: Selector, _ key: String = "", _ modifiers: NSEvent.ModifierFlags = .command
    ) -> NSMenuItem {
        let item = NSMenuItem(title: title, action: action, keyEquivalent: key)
        item.keyEquivalentModifierMask = modifiers
        return item
    }
}

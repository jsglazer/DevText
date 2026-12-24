import DevTextCore
import Foundation
import Testing

@Test func parsesAStateReport() throws {
    let state = try #require(HostState(title: "DEVTEXT;1;#282a35;/Users/me/a%3B%C3%A9%20b.md"))
    #expect(state.isUnsaved)
    #expect(state.path == "/Users/me/a;é b.md")
    #expect(state.displayName == "a;é b.md")
    #expect(state.background?.isDark == true)
}

@Test func untitledHasNoPath() throws {
    let state = try #require(HostState(title: "DEVTEXT;0;#ffffff;"))
    #expect(state.path == nil)
    #expect(state.displayName == "Untitled")
    #expect(!state.isUnsaved)
    #expect(state.background?.isDark == false)
}

@Test(arguments: ["", "zsh", "DEVTEXT;1;#282a35", "DEVTEXT;2;#282a35;/a", "OTHER;1;#282a35;/a", HostState.openRequest, "DEVTEXT;1;#282a35;/a;b"])
func ignoresOtherTitles(title: String) {
    #expect(HostState(title: title) == nil)
}

@Test(arguments: ["282a35", "#282a3", "#282a3g", ""])
func rejectsBadColours(hex: String) {
    #expect(PageColor(hex: hex) == nil)
}

@Test func argumentsProtectOddFileNames() {
    #expect(EditorDocument.file("-x.md").arguments == ["--", "-x.md"])
    #expect(EditorDocument.untitled.arguments.isEmpty)
}

@Test func environmentIsMinimal() {
    let result = EditorLaunch.environment(from: ["HOME": "/h", "SECRET": "s", "TERM": "dumb"])
    #expect(result.contains("HOME=/h"))
    #expect(result.contains("TERM=xterm-256color"))
    #expect(result.contains("DEVTEXT_HOST=1"))
    #expect(!result.contains { $0.hasPrefix("SECRET") })
}

@Test func menuKeysMatchTheEditor() {
    #expect(EditorKey.save == Array("\u{1B}[115;3u".utf8))
    #expect(EditorKey.lineWrap == Array("\u{1B}[119;3u".utf8))
    #expect(EditorKey.refresh == Array("\u{1B}[114;4u".utf8))
    #expect(EditorKey.sidebar == Array("\u{1B}[98;3u".utf8))
    #expect(EditorKey.selectToDocumentEnd == Array("\u{1B}[1;10B".utf8))
    #expect(EditorKey.quit == Array("\u{1B}[113;3u".utf8))
}

@Test func fontSizeStaysReadable() {
    #expect(FontSize.clamp(2) == 8)
    #expect(FontSize.clamp(100) == 48)
    #expect(FontSize.clamp(15) == 15)
}

@Test func readsAnOpenRequest() {
    #expect(HostState.requestedFile(title: "DEVTEXT;open;/a%3B%C3%A9%20b.md") == "/a;é b.md")
    #expect(HostState.requestedFile(title: HostState.openRequest) == nil)
    #expect(HostState.requestedFile(title: "DEVTEXT;0;#ffffff;/a") == nil)
    #expect(HostState(title: "DEVTEXT;open;/a") == nil)
}

@Test func recentFilesWithTheSameNameShowTheirFolder() {
    let titles = RecentFiles.entries(["/a/note.md", "/b/note.md", "/b/other.txt"]).map(\.title)
    #expect(titles == ["note.md — /a", "note.md — /b", "other.txt"])
}

@Test func recentFilesSkipMissingOnesAndDamage() throws {
    let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    defer { try? FileManager.default.removeItem(at: folder) }
    let list = folder.appendingPathComponent("recent.json")
    #expect(RecentFiles.load(from: list).isEmpty)
    try JSONEncoder().encode([list.path, "/no/such/file"]).write(to: list)
    #expect(RecentFiles.load(from: list).map(\.path) == [list.path])
    try Data("{".utf8).write(to: list)
    #expect(RecentFiles.load(from: list).isEmpty)
}

@Test func startsWithTheLastEditedFile() throws {
    let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    defer { try? FileManager.default.removeItem(at: folder) }
    #expect(RecentFiles.lastEdited(in: folder) == nil)

    let edited = folder.appendingPathComponent("edited.md"), viewed = folder.appendingPathComponent("viewed.md")
    try Data().write(to: edited)
    try Data().write(to: viewed)
    try JSONEncoder().encode([viewed.path, edited.path]).write(to: folder.appendingPathComponent("recent.json"))
    #expect(RecentFiles.lastEdited(in: folder) == viewed.path)
    try JSONEncoder().encode(["last_edited": edited.path]).write(to: folder.appendingPathComponent("settings.json"))
    #expect(RecentFiles.lastEdited(in: folder) == edited.path)
    try FileManager.default.removeItem(at: edited)
    #expect(RecentFiles.lastEdited(in: folder) == viewed.path)
}

@Test func titleBarShowsTheFullPath() {
    #expect(HostState(path: "/a/b/note.md").displayPath == "/a/b/note.md")
    #expect(HostState(path: NSHomeDirectory() + "/Notes/note.md").displayPath == "~/Notes/note.md")
    #expect(HostState().displayPath == "Untitled")
}

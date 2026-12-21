import DevTextCore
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
    #expect(EditorKey.quit == Array("\u{1B}[113;3u".utf8))
}

@Test func fontSizeStaysReadable() {
    #expect(FontSize.clamp(2) == 8)
    #expect(FontSize.clamp(100) == 48)
    #expect(FontSize.clamp(15) == 15)
}

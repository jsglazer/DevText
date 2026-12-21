// Draws the app icon: a heading mark and a text cursor in DevText's colours.
//   swift scripts/make-icon.swift Resources/AppIcon.icns
import AppKit

func color(_ hex: UInt32) -> NSColor {
    NSColor(
        srgbRed: CGFloat((hex >> 16) & 0xFF) / 255, green: CGFloat((hex >> 8) & 0xFF) / 255,
        blue: CGFloat(hex & 0xFF) / 255, alpha: 1
    )
}

func bar(_ rect: NSRect, _ fill: NSColor) {
    fill.setFill()
    NSBezierPath(roundedRect: rect, xRadius: rect.height / 2, yRadius: rect.height / 2).fill()
}

func draw(pixels: Int) throws -> Data {
    guard let bitmap = NSBitmapImageRep(
        bitmapDataPlanes: nil, pixelsWide: pixels, pixelsHigh: pixels, bitsPerSample: 8, samplesPerPixel: 4,
        hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0
    ), let context = NSGraphicsContext(bitmapImageRep: bitmap) else { throw CocoaError(.fileWriteUnknown) }
    NSGraphicsContext.current = context
    context.cgContext.scaleBy(x: CGFloat(pixels) / 1024, y: CGFloat(pixels) / 1024)

    let tile = NSBezierPath(roundedRect: NSRect(x: 100, y: 100, width: 824, height: 824), xRadius: 185, yRadius: 185)
    NSGradient(starting: color(0x181A24), ending: color(0x3A3F55))?.draw(in: tile, angle: 90)

    let font = NSFont.monospacedSystemFont(ofSize: 400, weight: .bold)
    NSAttributedString(string: "#", attributes: [.font: font, .foregroundColor: color(0xF8D2A4)])
        .draw(at: NSPoint(x: 200, y: 400))
    color(0xCEB8F6).setFill()
    NSBezierPath(rect: NSRect(x: 500, y: 490, width: 150, height: 290)).fill()
    bar(NSRect(x: 230, y: 350, width: 560, height: 44), color(0xB1B1B2))
    bar(NSRect(x: 230, y: 250, width: 380, height: 44), color(0x99A1BF))

    guard let png = bitmap.representation(using: .png, properties: [:]) else { throw CocoaError(.fileWriteUnknown) }
    return png
}

let output = CommandLine.arguments[1]
let iconset = FileManager.default.temporaryDirectory.appendingPathComponent("\(UUID().uuidString).iconset")
try FileManager.default.createDirectory(at: iconset, withIntermediateDirectories: true)
for size in [16, 32, 128, 256, 512] {
    try draw(pixels: size).write(to: iconset.appendingPathComponent("icon_\(size)x\(size).png"))
    try draw(pixels: size * 2).write(to: iconset.appendingPathComponent("icon_\(size)x\(size)@2x.png"))
}
let iconutil = try Process.run(URL(fileURLWithPath: "/usr/bin/iconutil"), arguments: ["-c", "icns", iconset.path, "-o", output])
iconutil.waitUntilExit()
exit(iconutil.terminationStatus)

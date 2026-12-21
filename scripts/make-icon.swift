// make-icon.swift: draws the DevText app icon with CoreGraphics, in the style of DevSticky's and DevTex's.
//
//   swift scripts/make-icon.swift Resources/AppIcon.icns
//
// Design: near-black green tile with a faint grid, circuit traces, and a glowing green terminal window holding
// a bright prompt, a block cursor and lines of text. Rounded tile inside the 1024 grid, with a shadow.
import AppKit

guard CommandLine.arguments.count == 2 else {
    FileHandle.standardError.write(Data("usage: swift make-icon.swift <AppIcon.icns>\n".utf8))
    exit(1)
}
let output = CommandLine.arguments[1]
let space = CGColorSpace(name: CGColorSpace.sRGB)!

func color(_ hex: UInt32, _ alpha: CGFloat = 1) -> CGColor {
    CGColor(srgbRed: CGFloat((hex >> 16) & 0xFF) / 255, green: CGFloat((hex >> 8) & 0xFF) / 255, blue: CGFloat(hex & 0xFF) / 255, alpha: alpha)
}
func pt(_ x: CGFloat, _ y: CGFloat) -> CGPoint { CGPoint(x: x, y: y) }

let green: UInt32 = 0x03FC58
let greenDeep: UInt32 = 0x06B845
let top: UInt32 = 0x0A4A22
let bottom: UInt32 = 0x020D06

/// `scale` is pixels per design unit: CoreGraphics shadows ignore the transform, so they scale by hand.
func draw(_ ctx: CGContext, scale: CGFloat) {
    func glow(_ blur: CGFloat, _ c: CGColor) { ctx.setShadow(offset: .zero, blur: blur * scale, color: c) }
    func line(_ points: [CGPoint], _ c: CGColor, _ width: CGFloat) {
        ctx.addLines(between: points)
        ctx.setStrokeColor(c)
        ctx.setLineWidth(width)
        ctx.strokePath()
    }
    // top-left origin, 1024 × 1024 design space
    ctx.translateBy(x: 0, y: 1024)
    ctx.scaleBy(x: 1, y: -1)
    ctx.setLineCap(.round)
    ctx.setLineJoin(.round)

    let tile = CGRect(x: 100, y: 100, width: 824, height: 824)
    let tilePath = CGPath(roundedRect: tile, cornerWidth: 185, cornerHeight: 185, transform: nil)
    ctx.saveGState()
    ctx.setShadow(offset: CGSize(width: 0, height: -12 * scale), blur: 28 * scale, color: color(0x000000, 0.45))
    ctx.addPath(tilePath)
    ctx.setFillColor(color(bottom))
    ctx.fillPath()
    ctx.restoreGState()
    ctx.addPath(tilePath)
    ctx.clip()
    let bg = CGGradient(colorsSpace: space, colors: [color(top), color(bottom)] as CFArray, locations: [0, 1])!
    ctx.drawLinearGradient(bg, start: pt(0, tile.minY), end: pt(0, tile.maxY), options: [])
    let halo = CGGradient(colorsSpace: space, colors: [color(green, 0.30), color(green, 0)] as CFArray, locations: [0, 1])!
    ctx.drawRadialGradient(halo, startCenter: pt(512, 512), startRadius: 0, endCenter: pt(512, 512), endRadius: 450, options: [])

    for g in stride(from: tile.minX, through: tile.maxX, by: 64) {
        line([pt(g, tile.minY), pt(g, tile.maxY)], color(green, 0.07), 2)
        line([pt(tile.minX, g), pt(tile.maxX, g)], color(green, 0.07), 2)
    }

    // circuit traces, ending in nodes
    let traces: [[CGPoint]] = [
        [pt(268, 400), pt(222, 400), pt(186, 364)],
        [pt(268, 520), pt(176, 520)],
        [pt(268, 640), pt(222, 640), pt(186, 676)],
        [pt(756, 460), pt(802, 460), pt(838, 424)],
        [pt(756, 600), pt(848, 600)],
        [pt(430, 740), pt(430, 836)],
        [pt(594, 740), pt(594, 836)]
    ]
    for t in traces {
        line(t, color(greenDeep, 0.9), 11)
        guard let end = t.last else { continue }
        let node = CGRect(x: end.x - 18, y: end.y - 18, width: 36, height: 36)
        ctx.setFillColor(color(bottom))
        ctx.fillEllipse(in: node)
        ctx.setStrokeColor(color(green))
        ctx.setLineWidth(9)
        ctx.strokeEllipse(in: node)
    }

    // the terminal window
    let w = CGRect(x: 268, y: 262, width: 488, height: 478)
    let window = CGPath(roundedRect: w, cornerWidth: 44, cornerHeight: 44, transform: nil)
    ctx.addPath(window)
    ctx.setFillColor(color(0x03170A, 0.96))
    ctx.fillPath()
    ctx.saveGState()
    ctx.addPath(window)
    ctx.clip()
    ctx.setFillColor(color(green, 0.20))
    ctx.fill(CGRect(x: w.minX, y: w.minY, width: w.width, height: 88))
    ctx.restoreGState()
    line([pt(w.minX, w.minY + 88), pt(w.maxX, w.minY + 88)], color(green, 0.8), 9)
    for x in [330, 384, 438] as [CGFloat] {
        ctx.setFillColor(color(green, 0.95))
        ctx.fillEllipse(in: CGRect(x: x - 14, y: w.minY + 31, width: 28, height: 28))
    }
    ctx.saveGState()
    glow(28, color(green, 0.9))
    ctx.addPath(window)
    ctx.setStrokeColor(color(green))
    ctx.setLineWidth(13)
    ctx.strokePath()
    ctx.restoreGState()

    // the prompt
    ctx.saveGState()
    glow(46, color(green, 1))
    line([pt(350, 432), pt(448, 512), pt(350, 592)], color(0xF1FFF5), 46)
    ctx.restoreGState()

    // the block cursor
    ctx.saveGState()
    glow(40, color(green, 1))
    ctx.addPath(CGPath(roundedRect: CGRect(x: 528, y: 420, width: 96, height: 184), cornerWidth: 12, cornerHeight: 12, transform: nil))
    ctx.setFillColor(color(green))
    ctx.fillPath()
    ctx.restoreGState()

    // a line of text
    line([pt(346, 672), pt(560, 672)], color(green, 0.55), 22)
    line([pt(616, 672), pt(678, 672)], color(green, 0.3), 22)
}

func render(_ size: Int) -> Data {
    let ctx = CGContext(
        data: nil, width: size, height: size, bitsPerComponent: 8, bytesPerRow: 0, space: space,
        bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
    )!
    let scale = CGFloat(size) / 1024
    ctx.scaleBy(x: scale, y: scale)
    draw(ctx, scale: scale)
    return NSBitmapImageRep(cgImage: ctx.makeImage()!).representation(using: .png, properties: [:])!
}

let iconset = FileManager.default.temporaryDirectory.appendingPathComponent("\(UUID().uuidString).iconset")
try FileManager.default.createDirectory(at: iconset, withIntermediateDirectories: true)
defer { try? FileManager.default.removeItem(at: iconset) }
for size in [16, 32, 128, 256, 512] {
    try render(size).write(to: iconset.appendingPathComponent("icon_\(size)x\(size).png"))
    try render(size * 2).write(to: iconset.appendingPathComponent("icon_\(size)x\(size)@2x.png"))
}
let iconutil = try Process.run(URL(fileURLWithPath: "/usr/bin/iconutil"), arguments: ["-c", "icns", iconset.path, "-o", output])
iconutil.waitUntilExit()
guard iconutil.terminationStatus == 0 else { fatalError("iconutil failed") }

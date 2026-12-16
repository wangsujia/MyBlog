import AppKit
import CoreGraphics
import Foundation

guard CommandLine.arguments.count >= 2 else {
    fputs("Usage: swift generate_icon.swift <output_png_path>\n", stderr)
    exit(1)
}

let outPath = CommandLine.arguments[1]
let size = 1024
let width = CGFloat(size)
let height = CGFloat(size)

guard let rep = NSBitmapImageRep(
    bitmapDataPlanes: nil,
    pixelsWide: size,
    pixelsHigh: size,
    bitsPerSample: 8,
    samplesPerPixel: 4,
    hasAlpha: true,
    isPlanar: false,
    colorSpaceName: .deviceRGB,
    bytesPerRow: 0,
    bitsPerPixel: 0
) else {
    fputs("Failed to create bitmap representation\n", stderr)
    exit(1)
}

NSGraphicsContext.saveGraphicsState()
guard let ctx = NSGraphicsContext(bitmapImageRep: rep) else {
    fputs("Failed to create graphics context\n", stderr)
    exit(1)
}
NSGraphicsContext.current = ctx
let cg = ctx.cgContext

cg.setAllowsAntialiasing(true)
cg.setShouldAntialias(true)
cg.interpolationQuality = .high

// macOS HIG icon safe area (inset ~100px on 1024x1024)
let inset: CGFloat = 96
let cardRect = CGRect(x: inset, y: inset, width: width - inset * 2, height: height - inset * 2)
let radius: CGFloat = 186
let cardPath = NSBezierPath(roundedRect: cardRect, xRadius: radius, yRadius: radius)

// Soft macOS ambient shadow
cg.saveGState()
let shadow = NSShadow()
shadow.shadowColor = NSColor(calibratedWhite: 0.0, alpha: 0.32)
shadow.shadowOffset = NSSize(width: 0, height: -20)
shadow.shadowBlurRadius = 38
shadow.set()
NSColor(calibratedRed: 0.14, green: 0.14, blue: 0.14, alpha: 1.0).setFill()
cardPath.fill()
cg.restoreGState()

// Clip to squircle for internal fills & details
cg.saveGState()
cardPath.addClip()

// Warm Medium editorial charcoal background gradient
let bgColors = [
    NSColor(calibratedRed: 0.19, green: 0.19, blue: 0.19, alpha: 1.0).cgColor,
    NSColor(calibratedRed: 0.10, green: 0.10, blue: 0.10, alpha: 1.0).cgColor
] as CFArray
let colorSpace = CGColorSpaceCreateDeviceRGB()
if let grad = CGGradient(colorsSpace: colorSpace, colors: bgColors, locations: [0.0, 1.0]) {
    cg.drawLinearGradient(
        grad,
        start: CGPoint(x: width / 2, y: cardRect.maxY),
        end: CGPoint(x: width / 2, y: cardRect.minY),
        options: []
    )
}

// Subtle editorial green radial ambient glow behind bottom accent
let glowColors = [
    NSColor(calibratedRed: 0.10, green: 0.58, blue: 0.09, alpha: 0.22).cgColor,
    NSColor(calibratedRed: 0.10, green: 0.58, blue: 0.09, alpha: 0.0).cgColor
] as CFArray
if let glow = CGGradient(colorsSpace: colorSpace, colors: glowColors, locations: [0.0, 1.0]) {
    cg.drawRadialGradient(
        glow,
        startCenter: CGPoint(x: width / 2, y: cardRect.minY + 190),
        startRadius: 0,
        endCenter: CGPoint(x: width / 2, y: cardRect.minY + 190),
        endRadius: 380,
        options: []
    )
}

// Subtle inner top hairline border for Apple tactile polish
let borderPath = NSBezierPath(roundedRect: cardRect.insetBy(dx: 3, dy: 3), xRadius: radius - 3, yRadius: radius - 3)
borderPath.lineWidth = 4
NSColor(calibratedWhite: 1.0, alpha: 0.11).setStroke()
borderPath.stroke()

// Editorial Serif Monogram "IS" (Charter Bold / Georgia Bold)
let serifFont = NSFont(name: "Charter-Bold", size: 420)
    ?? NSFont(name: "Georgia-Bold", size: 410)
    ?? NSFont.boldSystemFont(ofSize: 400)

let monogram = "IS" as NSString
let attrs: [NSAttributedString.Key: Any] = [
    .font: serifFont,
    .foregroundColor: NSColor(calibratedWhite: 0.98, alpha: 1.0),
    .kern: -14.0
]
let textSize = monogram.size(withAttributes: attrs)
let textOrigin = CGPoint(
    x: (width - textSize.width) / 2.0 - 4.0,
    y: cardRect.midY - textSize.height / 2.0 + 54.0
)
monogram.draw(at: textOrigin, withAttributes: attrs)

// Signature Medium Emerald Green editorial accent rule + nib dot
let green = NSColor(calibratedRed: 0.145, green: 0.65, blue: 0.135, alpha: 1.0)
let barWidth: CGFloat = 290
let barHeight: CGFloat = 24
let barRect = CGRect(
    x: (width - barWidth) / 2.0 - 18,
    y: cardRect.minY + 188,
    width: barWidth,
    height: barHeight
)
let barPath = NSBezierPath(roundedRect: barRect, xRadius: barHeight / 2, yRadius: barHeight / 2)
green.setFill()
barPath.fill()

// Matching editorial period dot to the right of the green bar
let dotSize: CGFloat = 26
let dotRect = CGRect(
    x: barRect.maxX + 22,
    y: barRect.midY - dotSize / 2,
    width: dotSize,
    height: dotSize
)
NSBezierPath(ovalIn: dotRect).fill()

// Subtle caption "WRITE" in understated editorial small caps
let subFont = NSFont.systemFont(ofSize: 42, weight: .semibold)
let subAttrs: [NSAttributedString.Key: Any] = [
    .font: subFont,
    .foregroundColor: NSColor(calibratedWhite: 0.72, alpha: 0.85),
    .kern: 12.0
]
let subText = "BLOG" as NSString
let subSize = subText.size(withAttributes: subAttrs)
subText.draw(
    at: CGPoint(x: (width - subSize.width) / 2.0 + 5, y: cardRect.minY + 104),
    withAttributes: subAttrs
)

cg.restoreGState()
NSGraphicsContext.restoreGraphicsState()

guard let pngData = rep.representation(using: .png, properties: [:]) else {
    fputs("Failed to encode PNG\n", stderr)
    exit(1)
}

do {
    try pngData.write(to: URL(fileURLWithPath: outPath))
    print("Generated icon PNG -> \(outPath)")
} catch {
    fputs("Write error: \(error)\n", stderr)
    exit(1)
}

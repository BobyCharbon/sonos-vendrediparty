// Rend chaque page d'un PDF en PNG (~1240 px de large) pour relire le guide à l'œil.
// Usage : swift tools/guide/pdf2png.swift <fichier.pdf> <dossier>  ->  page-01.png, page-02.png…
import AppKit
import PDFKit

let args = CommandLine.arguments
guard args.count == 3 else {
    FileHandle.standardError.write("Usage : swift pdf2png.swift <fichier.pdf> <dossier>\n".data(using: .utf8)!)
    exit(2)
}
guard let doc = PDFDocument(url: URL(fileURLWithPath: args[1])) else {
    FileHandle.standardError.write("pdf2png : PDF illisible : \(args[1])\n".data(using: .utf8)!)
    exit(1)
}
let dir = URL(fileURLWithPath: args[2], isDirectory: true)
try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)

let width = 1240
for index in 0..<doc.pageCount {
    // shortcut: pages tournées (rotation ≠ 0) non gérées ; les PDF de Chromium n'en ont pas.
    let page = doc.page(at: index)!
    let box = page.bounds(for: .mediaBox)
    let scale = CGFloat(width) / box.width
    let height = Int((box.height * scale).rounded())
    // Bitmap explicite (taille en pixels fixe, fond blanc) : une vignette dépendrait de l'écran et serait transparente.
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: width, pixelsHigh: height, bitsPerSample: 8,
                               samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
                               bytesPerRow: 0, bitsPerPixel: 0)!
    let context = NSGraphicsContext(bitmapImageRep: rep)!.cgContext
    context.setFillColor(CGColor(gray: 1, alpha: 1))
    context.fill(CGRect(x: 0, y: 0, width: width, height: height))
    context.scaleBy(x: scale, y: scale)
    page.draw(with: .mediaBox, to: context)
    let name = String(format: "page-%02d.png", index + 1)
    try rep.representation(using: .png, properties: [:])!.write(to: dir.appendingPathComponent(name))
}
print("pdf2png : \(doc.pageCount) pages -> \(dir.path)")

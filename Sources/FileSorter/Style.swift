import CoreText
import SwiftUI

/// The look: pink pixel art after the dotta-experiments skill. Hard edges, stepped tones, a tiled wall. Change the colours here.
enum Ink {
    static func hex(_ v: UInt32) -> Color {
        Color(
            red: Double(v >> 16 & 255) / 255, green: Double(v >> 8 & 255) / 255,
            blue: Double(v & 255) / 255)
    }
    static let page = hex(0xfff3f8), tile = hex(0xfde3ed), card = hex(0xffffff),
        blush = hex(0xffe3ee), pink = hex(0xf4a7c9), rose = hex(0xc2255c), roseDark = hex(0x861a42),
        edge = hex(0xe88fb5)
    static let text = hex(0x4a1530), dim = hex(0x7d4862), green = hex(0x24704a),
        red = hex(0xb3261e), blue = hex(0x2467a8)
}
/// One art pixel in points. Monocraft is 9 pixels tall, so 13.5, 18 and 27 keep its pixels even on a Retina screen.
let px: CGFloat = 1.5
extension Font {
    static func mono(_ size: CGFloat = 13.5, bold: Bool = false) -> Font {
        .custom(bold ? "Monocraft-Bold" : "Monocraft", fixedSize: size)
    }
    static func registerMonocraft() {
        for n in ["Monocraft-Regular", "Monocraft-Bold"] {
            if let u = Bundle.main.url(forResource: n, withExtension: "ttf") {
                CTFontManagerRegisterFontsForURL(u as CFURL, .process, nil)
            }
        }
    }
}
/// A rectangle with corners cut in steps.
struct Notched: Shape {
    var step = px * 2
    func path(in r: CGRect) -> Path {
        let s = step
        var p = Path()
        p.addRect(CGRect(x: r.minX + 2 * s, y: r.minY, width: r.width - 4 * s, height: r.height))
        p.addRect(
            CGRect(x: r.minX + s, y: r.minY + s, width: r.width - 2 * s, height: r.height - 2 * s))
        p.addRect(CGRect(x: r.minX, y: r.minY + 2 * s, width: r.width, height: r.height - 4 * s))
        return p
    }
}
/// A pixel block: rim, face and a darker lower edge.
struct Block: View {
    var face: Color, rim: Color, shade: Color?, step = px * 2
    var body: some View {
        ZStack {
            Notched(step: step).fill(rim)
            if let shade { Notched(step: step).fill(shade).padding(px) }
            Notched(step: step).fill(face).padding(px).padding(.bottom, shade == nil ? 0 : px * 2)
        }
    }
}
extension View {
    func card() -> some View { background(Block(face: Ink.card, rim: Ink.edge, shade: Ink.tile)) }
}

struct PixelButton: ButtonStyle {
    var main = false, wide = false
    @Environment(\.isEnabled) private var on
    func makeBody(configuration c: Configuration) -> some View {
        let down = c.isPressed
        c.label.font(.mono(wide ? 18 : 13.5, bold: main)).foregroundStyle(main ? .white : Ink.rose)
            .lineLimit(1).fixedSize().frame(maxWidth: wide ? .infinity : nil).padding(
                .horizontal, 13
            ).padding(.top, wide ? 10 : 6).padding(.bottom, wide ? 13 : 9)
            .offset(y: down ? px : 0).background(
                Block(
                    face: main ? (down ? Ink.roseDark : Ink.rose) : (down ? Ink.pink : Ink.blush),
                    rim: main ? Ink.roseDark : Ink.edge, shade: main ? Ink.roseDark : Ink.pink,
                    step: px)
            ).opacity(on ? 1 : 0.5).contentShape(Rectangle())
    }
}
struct PixelSwitch: ToggleStyle {
    func makeBody(configuration c: Configuration) -> some View {
        Button {
            c.isOn.toggle()
        } label: {
            ZStack(alignment: c.isOn ? .trailing : .leading) {
                Block(
                    face: c.isOn ? Ink.rose : Ink.blush, rim: c.isOn ? Ink.roseDark : Ink.edge,
                    shade: nil, step: px)
                Rectangle().fill(c.isOn ? .white : Ink.edge).frame(width: 12, height: 12).padding(
                    4.5)
            }
            .frame(width: 39, height: 21).contentShape(Rectangle())
        }.buttonStyle(.plain).accessibilityRepresentation { Toggle(isOn: c.$isOn) { c.label } }
    }
}
struct PixelField: View {
    let title: String, hint: String, example: String
    var button: String? = nil, action: () -> Void = {}
    @Binding var text: String
    var body: some View {
        VStack(alignment: .leading, spacing: 7) {
            HStack {
                Text(title).font(.mono(bold: true)).foregroundStyle(Ink.text)
                if let button {
                    Spacer()
                    Button(button, action: action).buttonStyle(PixelButton())
                }
            }
            TextField(
                title, text: $text, prompt: Text(example).foregroundStyle(Ink.dim.opacity(0.6))
            ).textFieldStyle(.plain).labelsHidden().font(.mono()).foregroundStyle(Ink.text)
                .autocorrectionDisabled().padding(11).background(
                    Block(face: Ink.page, rim: Ink.edge, shade: nil)
                ).accessibilityLabel(title)
            Text(hint).font(.mono()).foregroundStyle(Ink.dim).fixedSize(
                horizontal: false, vertical: true)
        }
    }
}
/// A picture from Assets, every art pixel `scale` points wide.
struct PixelArt: View {
    let name: String
    var scale = px
    private static var cache: [String: CGImage] = [:]
    private var image: CGImage? {
        if let i = Self.cache[name] { return i }
        let i = Bundle.main.url(forResource: name, withExtension: "png").flatMap {
            NSImage(contentsOf: $0)?.cgImage(forProposedRect: nil, context: nil, hints: nil)
        }
        Self.cache[name] = i
        return i
    }
    var body: some View {
        if let i = image {
            Image(decorative: i, scale: 1).resizable().interpolation(.none).frame(
                width: CGFloat(i.width) * scale, height: CGFloat(i.height) * scale)
        }
    }
}
/// The mascot over its folder. It bobs, a whole pixel at a time, while files are being watched.
struct MascotScene: View {
    let awake: Bool
    @Environment(\.accessibilityReduceMotion) private var still
    var body: some View {
        TimelineView(.animation(minimumInterval: 0.2, paused: !awake || still)) { t in
            let up =
                awake && !still
                ? (sin(t.date.timeIntervalSinceReferenceDate * 2) * 2.5).rounded() * px : 0
            ZStack(alignment: .top) {
                PixelArt(name: "folder").padding(.top, 104)
                PixelArt(name: "mascot-pixel").offset(y: up)
            }
        }.accessibilityHidden(true)
    }
}
struct Wall: View {
    var body: some View {
        Canvas { g, size in
            var lines = Path()
            for x in stride(from: CGFloat(0), to: size.width, by: 45) {
                lines.addRect(CGRect(x: x, y: 0, width: px, height: size.height))
            }
            for y in stride(from: CGFloat(0), to: size.height, by: 45) {
                lines.addRect(CGRect(x: 0, y: y, width: size.width, height: px))
            }
            g.fill(Path(CGRect(origin: .zero, size: size)), with: .color(Ink.page))
            g.fill(lines, with: .color(Ink.tile))
        }.ignoresSafeArea()
    }
}
/// Seven flat tones from light to pink.
struct Bands: View {
    var body: some View {
        VStack(spacing: 0) {
            ForEach(0..<7) { i in
                let k = Double(i) / 6
                Rectangle().fill(
                    Color(red: 1 - 0.043 * k, green: 0.875 - 0.22 * k, blue: 0.925 - 0.137 * k))
            }
        }.ignoresSafeArea()
    }
}

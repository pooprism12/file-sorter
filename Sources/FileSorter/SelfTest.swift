#if DEBUG
    import AppKit

    /// Debug builds only: sends real mouse and key events to the front window and saves pictures of it.
    /// FILESORTER_SCRIPT: steps split by "|": click:x,y  field:index=text  key:return|escape  wait:seconds  size:WxH  hide  where  shot:/path.png
    @MainActor enum SelfTest {
        static func run() {
            guard let script = ProcessInfo.processInfo.environment["FILESORTER_SCRIPT"] else {
                return
            }
            Task {
                try? await Task.sleep(for: .seconds(1.5))
                for step in script.components(separatedBy: "|") {
                    let p = step.split(separator: ":", maxSplits: 1).map(String.init)
                    let arg = p.count > 1 ? p[1] : ""
                    switch p[0] {
                    case "wait": try? await Task.sleep(for: .seconds(Double(arg) ?? 1))
                    case "size":
                        let s = arg.split(separator: "x").compactMap { Double($0) }
                        main?.setContentSize(NSSize(width: s[0], height: s[1]))
                    case "hide":
                        main?.setFrameOrigin(NSPoint(x: -6000, y: -6000))
                        print("origin", main?.frame.origin ?? .zero)  // out of reach of a real mouse
                    case "where":
                        print(
                            "sheet", front?.frame ?? .zero, "attached", main?.attachedSheet != nil)
                    case "shot": shot(arg)
                    case "click":
                        let s = arg.split(separator: ",").compactMap { Double($0) }
                        click(s[0], s[1])
                    case "key": key(arg)
                    case "field":
                        let kv = arg.split(separator: "=", maxSplits: 1).map(String.init)
                        let all = fields()
                        let i = Int(kv[0])!
                        guard all.indices.contains(i), let w = all[i].window else {
                            print("field \(i): NOT FOUND, \(all.count) fields")
                            break
                        }
                        w.makeFirstResponder(all[i])
                        let e = w.firstResponder as? NSTextView
                        e?.selectAll(nil)
                        e?.insertText(kv[1], replacementRange: e!.selectedRange())
                    default: print("unknown step", step)
                    }
                    try? await Task.sleep(for: .seconds(0.7))
                }
                fflush(stdout)
                NSApp.terminate(nil)
            }
        }
        static var main: NSWindow? { NSApp.windows.first { $0.title == "mew" && $0.isVisible } }
        static var front: NSWindow? { main?.attachedSheet ?? main }
        static func fields() -> [NSTextField] {
            func walk(_ v: NSView) -> [NSTextField] {
                ((v as? NSTextField).map { [$0] } ?? []) + v.subviews.flatMap(walk)
            }
            return (front?.contentView.map(walk) ?? []).filter(\.isEditable)
        }
        static func click(_ x: Double, _ y: Double) {
            guard let w = front, let v = w.contentView else { return }
            let at = NSPoint(x: x, y: v.bounds.height - y)
            for (type, pressure) in [
                (NSEvent.EventType.leftMouseDown, Float(1)), (.leftMouseUp, 0),
            ] {
                NSApp.postEvent(
                    NSEvent.mouseEvent(
                        with: type, location: at, modifierFlags: [],
                        timestamp: ProcessInfo.processInfo.systemUptime,
                        windowNumber: w.windowNumber, context: nil, eventNumber: 0, clickCount: 1,
                        pressure: pressure)!, atStart: false)
            }
        }
        static func key(_ name: String) {
            guard let w = front else { return }
            let (c, code): (String, UInt16) = name == "escape" ? ("\u{1b}", 53) : ("\r", 36)
            let e = NSEvent.keyEvent(
                with: .keyDown, location: .zero, modifierFlags: [],
                timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: w.windowNumber,
                context: nil, characters: c, charactersIgnoringModifiers: c, isARepeat: false,
                keyCode: code)!
            if !w.performKeyEquivalent(with: e) { w.sendEvent(e) }
        }
        static func shot(_ path: String) {
            guard let v = front?.contentView,
                let rep = v.bitmapImageRepForCachingDisplay(in: v.bounds)
            else {
                print("no window")
                return
            }
            v.cacheDisplay(in: v.bounds, to: rep)
            try? rep.representation(using: .png, properties: [:])?.write(
                to: URL(fileURLWithPath: path))
            print("shot", (path as NSString).lastPathComponent, v.bounds.size)
        }
    }
#endif

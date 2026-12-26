import AppKit
import SwiftUI

@main struct FileSorterApp: App {
    @NSApplicationDelegateAdaptor(Delegate.self) private var delegate
    @StateObject private var model = AppModel()
    init() { Font.registerMonocraft() }
    var body: some Scene {
        Window("mew", id: "main") { MainView().environmentObject(model) }.defaultSize(
            width: 980, height: 740)
        MenuBarExtra("mew", systemImage: model.running ? "folder.fill.badge.gearshape" : "folder") {
            MenuItems().environmentObject(model)
        }
    }
}
struct MenuItems: View {
    @EnvironmentObject var model: AppModel
    @Environment(\.openWindow) private var openWindow
    private func show() {
        openWindow(id: "main")
        NSApp.activate(ignoringOtherApps: true)
    }
    var body: some View {
        Text(model.running ? "Watching for new files" : "Stopped")
        Button(model.running ? "Stop" : "Start") {
            if model.running {
                model.stop()
            } else {
                show()
                model.start()
            }
        }.disabled(!model.running && model.blocker != nil)
        Divider()
        Button("Open mew", action: show)
        Button("Quit mew") { NSApp.terminate(nil) }
    }
}
final class Delegate: NSObject, NSApplicationDelegate {
    func applicationDidFinishLaunching(_ n: Notification) {
        // an open sheet must not keep the app from quitting
        NotificationCenter.default.addObserver(
            forName: NSWindow.willBeginSheetNotification, object: nil, queue: .main
        ) { n in
            let window = n.object as? NSWindow
            DispatchQueue.main.async {
                window?.attachedSheet?.preventsApplicationTerminationWhenModal = false
            }
        }
        #if DEBUG
            SelfTest.run()
        #endif
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { false }  // sorting goes on from the menu bar
}

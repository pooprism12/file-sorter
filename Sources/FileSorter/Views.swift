import SorterCore
import SwiftUI

struct MainView: View {
    @EnvironmentObject var model: AppModel
    @State private var editing: Rule?
    @State private var removing: Rule?

    var body: some View {
        HStack(spacing: 0) {
            side.frame(width: 250)
            VStack(alignment: .leading, spacing: 18) {
                if let notice = model.notice {
                    HStack { Text(notice).font(.mono()).foregroundStyle(Ink.red).textSelection(.enabled); Spacer(); Button("Dismiss") { model.notice = nil }.buttonStyle(PixelButton()) }.padding(12).card()
                }
                rules.frame(maxHeight: .infinity, alignment: .top)
                activity.frame(maxHeight: .infinity, alignment: .top)
            }.padding(24)
        }
        .frame(minWidth: 820, minHeight: 620).background(Wall()).preferredColorScheme(.light).tint(Ink.rose)
        .sheet(item: $editing) { RuleEditor(rule: $0, isNew: !model.rules.contains($0)) }
        .sheet(item: $removing) { RemoveSheet(rule: $0) }
        .sheet(isPresented: Binding(get: { model.pending != nil }, set: { if !$0 { model.pending = nil } })) { PreviewSheet(files: model.pending ?? []) }
    }

    // ---- left: who, where, go
    private var side: some View {
        VStack(alignment: .leading, spacing: 0) {
            MascotScene(awake: model.running).frame(maxWidth: .infinity)
            Text("mew").font(.mono(27, bold: true)).foregroundStyle(Ink.text).padding(.top, 14)
            HStack(alignment: .firstTextBaseline, spacing: 7) {
                Rectangle().fill(model.running ? Ink.green : Ink.dim).frame(width: 9, height: 9)
                Text(model.running ? "Watching" : model.blocker ?? "Stopped").font(.mono()).foregroundStyle(Ink.text).fixedSize(horizontal: false, vertical: true)
            }.padding(.top, 4)
            Spacer(minLength: 16)
            Text("Root folder").font(.mono(bold: true)).foregroundStyle(Ink.text)
            Text(model.root?.lastPathComponent ?? "None chosen yet").font(.mono(bold: true)).foregroundStyle(Ink.text).lineLimit(1).truncationMode(.middle).padding(.top, 3)
            if let path = model.root?.path { Text((path as NSString).abbreviatingWithTildeInPath).font(.mono()).foregroundStyle(Ink.text.opacity(0.85)).lineLimit(2).truncationMode(.middle).textSelection(.enabled).help(path).padding(.top, 1) }
            HStack { Button(model.root == nil ? "Choose Folder" : "Change") { model.chooseRoot() }; if model.root != nil { Button("Open") { model.showRoot() } } }.buttonStyle(PixelButton()).padding(.top, 10)
            Button(model.running ? "Stop" : "Start") { model.running ? model.stop() : model.start() }.buttonStyle(PixelButton(main: true, wide: true)).disabled(!model.running && model.blocker != nil).padding(.top, 18)
        }
        .padding(22).frame(maxHeight: .infinity).background(Bands())
    }

    // ---- right: rules as cards, then what happened
    private var rules: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack { Text("Registered Directories").font(.mono(18, bold: true)).foregroundStyle(Ink.text); Spacer(); Button("Add Directory") { editing = Rule(directory: "", prefix: "") }.buttonStyle(PixelButton(main: true)) }
            if model.rules.isEmpty { empty("No rules yet. Add a directory and the prefix its files start with.") } else {
                ScrollView { LazyVGrid(columns: [GridItem(.adaptive(minimum: 235), spacing: 12)], spacing: 12) { ForEach(model.rules) { tile($0) } }.padding(1) }
            }
        }
    }

    // ----- rule tile
    private func tile(_ r: Rule) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 10) {
                PixelArt(name: "folder-small", scale: 1).opacity(r.enabled ? 1 : 0.45)
                VStack(alignment: .leading, spacing: 5) {
                    Text(r.directory.folderLabel).font(.mono(bold: true)).foregroundStyle(Ink.text).lineLimit(1).truncationMode(.middle).help(r.directory)
                    Text(r.prefix).font(.mono()).foregroundStyle(Ink.dim).lineLimit(1).truncationMode(.middle).help("Files starting with \(r.prefix)").accessibilityLabel("Prefix \(r.prefix)")
                }
                Spacer(minLength: 4)
                Toggle("Rule for \(r.directory)", isOn: Binding(get: { r.enabled }, set: { model.toggle(r, $0) })).labelsHidden().toggleStyle(PixelSwitch())
            }
            HStack { Button("Edit") { editing = r }.accessibilityLabel("Edit \(r.directory)"); Button("Remove") { removing = r }.accessibilityLabel("Remove \(r.directory)") }.buttonStyle(PixelButton())
        }.padding(12).card()
    }

    // ----- activity section
    private var activity: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack { Text("Sorting Activity").font(.mono(18, bold: true)).foregroundStyle(Ink.text); Spacer(); Button("Show Log") { model.showLog() }.buttonStyle(PixelButton()) }
            if model.activity.isEmpty { empty("Files appear here once sorting has started.") } else {
                ScrollView { LazyVStack(spacing: 0) { ForEach(model.activity) { a in entry(a); if a.id != model.activity.last?.id { Divider().overlay(Ink.edge) } } }.padding(.horizontal, 14).padding(.vertical, 4) }.card()
            }
        }
    }
    
    // ----- activity entry
    private func entry(_ a: Activity) -> some View {
        let color = [Activity.Kind.detected: Ink.blue, .moved: Ink.green, .skipped: Ink.dim, .failed: Ink.red][a.kind]!
        return HStack(alignment: .firstTextBaseline, spacing: 12) {
            Text(a.kind.rawValue.capitalized).font(.mono(bold: true)).foregroundStyle(color).frame(width: 80, alignment: .leading)
            VStack(alignment: .leading, spacing: 1) {
                Text(a.file).font(.mono()).foregroundStyle(Ink.text).lineLimit(1).truncationMode(.middle).help(a.file)
                Text(a.detail).font(.mono()).foregroundStyle(a.kind == .failed ? Ink.red : Ink.dim).fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 4)
            Text(a.date, format: Calendar.current.isDateInToday(a.date) ? .dateTime.hour().minute() : .dateTime.month().day()).font(.mono()).foregroundStyle(Ink.dim)
        }.padding(.vertical, 8).accessibilityElement(children: .combine)
    }
    private func empty(_ words: String) -> some View { Text(words).font(.mono()).foregroundStyle(Ink.dim).frame(maxWidth: .infinity, alignment: .leading).padding(18).card() }
}

/// folder label for full path strings
private extension String {
    /// Only the folder's own name when this is a full path; the whole path shows on hover.
    var folderLabel: String { hasPrefix("/") ? (self as NSString).lastPathComponent : self }
}

/// sheet appearance for modal views
private extension View {
    func sheetLook(_ width: CGFloat) -> some View { padding(24).frame(width: width).background(Ink.card).preferredColorScheme(.light).tint(Ink.rose) }
}

/// add directory window, also used for editing
struct RuleEditor: View {
    @EnvironmentObject var model: AppModel
    @Environment(\.dismiss) private var dismiss
    @State var rule: Rule
    let isNew: Bool
    @State private var problem: String?
    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            Text(isNew ? "Add directory" : "Edit directory").font(.mono(18, bold: true)).foregroundStyle(Ink.text)
            PixelField(title: "Directory", hint: "Where matching files go. A name without a path makes a folder inside the root folder.", example: "/Users/you/School/CI&AI", button: "Choose Folder", action: choose, text: $rule.directory)
            PixelField(title: "Prefix", hint: "Files whose name starts with this are moved. Upper and lower case matter.", example: "CI&AI_", text: $rule.prefix)
            if let problem { Text(problem).font(.mono()).foregroundStyle(Ink.red).fixedSize(horizontal: false, vertical: true) }
            HStack { Spacer(); Button("Cancel") { dismiss() }.buttonStyle(PixelButton()).keyboardShortcut(.cancelAction); Button(isNew ? "Add" : "Save", action: save).buttonStyle(PixelButton(main: true)).keyboardShortcut(.defaultAction) }
        }.sheetLook(520)
    }
    /// opens the folder picker and puts the full path of the chosen folder into the field.
    private func choose() {
        let panel = NSOpenPanel(); panel.canChooseDirectories = true; panel.canChooseFiles = false; panel.canCreateDirectories = true
        panel.prompt = "Choose"; panel.message = "Choose where matching files should go"
        let now = Rule.clean(rule.directory); panel.directoryURL = now.hasPrefix("/") ? URL(fileURLWithPath: now, isDirectory: true) : model.root
        guard panel.runModal() == .OK, let url = panel.url else { return }
        rule.directory = url.path; problem = Mover.problem(withFolder: url.path, root: model.root)
    }
    private func save() {
        var r = rule; r.directory = Rule.clean(r.directory)
        problem = r.problem(among: model.rules) ?? (r.directory.hasPrefix("/") ? Mover.problem(withFolder: r.directory, root: model.root) : nil)
        if problem == nil { model.save(r); dismiss() }
    }
}

/// only a click on Remove removes. Return does nothing here on purpose; Escape cancels.
struct RemoveSheet: View {
    @EnvironmentObject var model: AppModel
    @Environment(\.dismiss) private var dismiss
    let rule: Rule
    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Remove the rule for \(rule.directory.folderLabel)?").font(.mono(18, bold: true)).foregroundStyle(Ink.text).fixedSize(horizontal: false, vertical: true)
            Text("The folder and the files in it stay where they are.").font(.mono()).foregroundStyle(Ink.dim)
            HStack { Spacer(); Button("Cancel") { dismiss() }.buttonStyle(PixelButton()).keyboardShortcut(.cancelAction); Button("Remove Rule") { model.remove(rule); dismiss() }.buttonStyle(PixelButton(main: true)) }.padding(.top, 8)
        }.sheetLook(390)
    }
}

/// shown on Start when matching files are already in the root folder.
struct PreviewSheet: View {
    @EnvironmentObject var model: AppModel
    let files: [Planned]
    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text(files.count == 1 ? "1 file is ready to sort" : "\(files.count) files are ready to sort").font(.mono(18, bold: true)).foregroundStyle(Ink.text)
            ScrollView { LazyVStack(alignment: .leading, spacing: 7) { ForEach(files) { f in HStack { Text(f.file).lineLimit(1).truncationMode(.middle); Spacer(); Text(f.directory.folderLabel).fontWeight(.semibold).foregroundStyle(Ink.rose).lineLimit(1) }.font(.mono()).foregroundStyle(Ink.text) } }.padding(12) }
                .frame(height: min(260, CGFloat(files.count) * 25 + 24)).background(Block(face: Ink.page, rim: Ink.edge, shade: nil))
            Text("New files are sorted from now on either way.").font(.mono()).foregroundStyle(Ink.dim)
            HStack { Button("Cancel") { model.pending = nil }.buttonStyle(PixelButton()).keyboardShortcut(.cancelAction); Spacer(); Button("Leave These") { model.begin(files) }.buttonStyle(PixelButton()); Button("Move and Start") { model.begin([]) }.buttonStyle(PixelButton(main: true)).keyboardShortcut(.defaultAction) }
        }.sheetLook(520)
    }
}

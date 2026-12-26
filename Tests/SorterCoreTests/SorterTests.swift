import XCTest

@testable import SorterCore

final class SorterTests: XCTestCase {
    var root: URL!, now = Date()
    let rules = [
        Rule(directory: "CI&AI", prefix: "CI&AI_"), Rule(directory: "MMAI", prefix: "MMAI_"),
        Rule(directory: "APDS", prefix: "APDS_"),
    ]
    let fm = FileManager.default

    override func setUpWithError() throws {
        root = fm.temporaryDirectory.appendingPathComponent("sorter-\(UUID())")
        try fm.createDirectory(at: root, withIntermediateDirectories: true)
    }
    override func tearDownWithError() throws { try fm.removeItem(at: root) }
    func write(_ name: String, _ text: String = "x") throws {
        try Data(text.utf8).write(to: root.appendingPathComponent(name))
    }
    func read(_ name: String) -> String? {
        try? String(contentsOf: root.appendingPathComponent(name), encoding: .utf8)
    }
    func organizer(_ r: [Rule]? = nil) -> Organizer {
        Organizer(root: root, rules: r ?? rules, clock: { self.now })
    }
    @discardableResult func settle(_ o: Organizer) throws -> [Activity] {
        let a = try o.scan().events
        now += 4
        return a + (try o.scan().events)
    }

    func testYourThreeExamples() throws {
        for f in ["CI&AI_something.pdf", "MMAI_something.docx", "APDS_something.c"] {
            try write(f, f)
        }
        try settle(organizer())
        for (d, f) in [
            ("CI&AI", "CI&AI_something.pdf"), ("MMAI", "MMAI_something.docx"),
            ("APDS", "APDS_something.c"),
        ] {
            XCTAssertEqual(read("\(d)/\(f)"), f)
            XCTAssertNil(read(f))
        }
    }
    func testUnmatchedStaysAndIsReportedOnce() throws {
        try write("holiday.jpg")
        try write("mmai_lower.txt")
        let o = organizer()
        XCTAssertEqual(try settle(o).map(\.kind), [.skipped, .skipped])
        XCTAssertNotNil(read("holiday.jpg"))
        XCTAssertNotNil(read("mmai_lower.txt"))
    }
    func testNeverOverwrites() throws {
        let o = organizer()
        for i in 1...3 {
            try write("MMAI_a.pdf", "\(i)")
            try settle(o)
        }
        XCTAssertEqual(
            [read("MMAI/MMAI_a.pdf"), read("MMAI/MMAI_a (2).pdf"), read("MMAI/MMAI_a (3).pdf")],
            ["1", "2", "3"])
    }
    func testLongestPrefixWinsAndDisabledIsIgnored() throws {
        var r = [Rule(directory: "A", prefix: "MM"), Rule(directory: "B", prefix: "MMAI_")]
        XCTAssertEqual(r.match("MMAI_x")?.directory, "B")
        r[1].enabled = false
        XCTAssertEqual(r.match("MMAI_x")?.directory, "A")
    }
    func testOddNames() throws {
        let names = [
            "CI&AI_$(rm -rf) 'q' \"d\" ;*.txt", "CI&AI_é 日本 🐇.pdf", "CI&AI_noext",
            "CI&AI_-n.tar.gz",
        ]
        for n in names { try write(n, n) }
        try settle(organizer())
        for n in names { XCTAssertEqual(read("CI&AI/" + n), n) }
    }
    func testPartialDownloads() throws {
        for f in ["MMAI_a.pdf.crdownload", "MMAI_b.zip.part", "MMAI_b.zip", "MMAI_c.pdf.download"] {
            try write(f)
        }
        try settle(organizer())
        XCTAssertFalse(fm.fileExists(atPath: root.appendingPathComponent("MMAI").path))
    }
    func testGrowingFileWaits() throws {
        let o = organizer()
        try write("MMAI_big.zip", "1")
        for i in 2...5 {
            _ = try o.scan()
            now += 4
            try write("MMAI_big.zip", String(repeating: "x", count: i))
        }
        XCTAssertTrue(try o.scan().waiting)
        XCTAssertNotNil(read("MMAI_big.zip"))
        now += 4
        _ = try o.scan()
        XCTAssertNotNil(read("MMAI/MMAI_big.zip"))
    }
    func testOpenFileWaits() throws {
        try write("MMAI_open.txt")
        let o = organizer()
        let h = try FileHandle(forUpdating: root.appendingPathComponent("MMAI_open.txt"))
        try settle(o)
        XCTAssertNotNil(read("MMAI_open.txt"))
        try h.close()
        _ = try o.scan()
        XCTAssertNotNil(read("MMAI/MMAI_open.txt"))
    }
    func testFailuresAreClearAndNotRepeated() throws {
        try write("MMAI")
        try write("MMAI_x.txt")
        let o = organizer()
        let e = try settle(o).filter { $0.kind == .failed }
        XCTAssertEqual(e.map(\.detail), ["A file named MMAI is in the way of the folder."])
        XCTAssertTrue(try settle(o).isEmpty)
        XCTAssertNotNil(read("MMAI_x.txt"))
    }
    func testLinkedDestinationIsRefused() throws {
        try fm.createSymbolicLink(
            at: root.appendingPathComponent("MMAI"), withDestinationURL: fm.temporaryDirectory)
        try write("MMAI_x.txt")
        XCTAssertTrue(try settle(organizer()).contains { $0.kind == .failed })
        XCTAssertNotNil(read("MMAI_x.txt"))
    }
    func testFoldersLinksAndSubfoldersAreUntouched() throws {
        try fm.createDirectory(
            at: root.appendingPathComponent("MMAI_folder"), withIntermediateDirectories: true)
        try write("MMAI_folder/MMAI_in.txt")
        try settle(organizer())
        XCTAssertNotNil(read("MMAI_folder/MMAI_in.txt"))
    }
    func testLeaveAlone() throws {
        try write("MMAI_old.txt")
        let o = organizer()
        o.leaveAlone = Set(try o.preview().map(\.id))
        try write("MMAI_new.txt")
        try settle(o)
        XCTAssertNotNil(read("MMAI_old.txt"))
        XCTAssertNotNil(read("MMAI/MMAI_new.txt"))
    }
    func testFullPathOutsideTheRoot() throws {
        let other = fm.temporaryDirectory.appendingPathComponent("other & more-\(UUID())")
        try fm.createDirectory(at: other, withIntermediateDirectories: true)
        defer { try? fm.removeItem(at: other) }
        let r = [Rule(directory: other.path, prefix: "MMAI_")]
        XCTAssertNil(r[0].problem(among: []))
        let o = organizer(r)
        for i in 1...2 {
            try write("MMAI_a.pdf", "\(i)")
            try settle(o)
        }
        XCTAssertEqual(
            try String(contentsOf: other.appendingPathComponent("MMAI_a.pdf"), encoding: .utf8), "1"
        )
        XCTAssertEqual(
            try String(contentsOf: other.appendingPathComponent("MMAI_a (2).pdf"), encoding: .utf8),
            "2")
    }
    func testMissingFullPathAndRootItselfAreRefused() throws {
        for d in [root.path + "/gone", root.path] {
            try write("MMAI_x.txt")
            let e = try settle(organizer([Rule(directory: d, prefix: "MMAI_")]))
            XCTAssertEqual(e.filter { $0.kind == .failed }.count, 1, d)
            XCTAssertEqual(try fm.contentsOfDirectory(atPath: root.path), ["MMAI_x.txt"])
        }
    }
    func testCleanPaths() {
        XCTAssertEqual(Rule.clean(" /a/b/ "), "/a/b")
        XCTAssertEqual(Rule.clean("~/x"), NSHomeDirectory() + "/x")
        XCTAssertEqual(Rule.clean("CI&AI"), "CI&AI")
    }
    func testRuleChecks() {
        for bad in ["", " ", "../x", "/", "/a/../b", "/a//b", "a//b", ".hidden", "a:b"] {
            XCTAssertNotNil(Rule(directory: bad, prefix: "p").problem(among: []), bad)
        }
        XCTAssertNil(Rule(directory: "School/CI&AI", prefix: "CI&AI_").problem(among: []))
        XCTAssertNotNil(Rule(directory: "x", prefix: "MMAI_").problem(among: rules))
    }
    func testStore() throws {
        let s = try Store(folder: root.appendingPathComponent("s"))
        let v = SorterSettings(root: "/a&b", rules: rules)
        try s.save(v)
        XCTAssertEqual(s.load().0, v)
        try s.append([Activity(.moved, "1", "")])
        try s.append([Activity(.failed, "2", "")])
        XCTAssertEqual(s.recent().map(\.file), ["2", "1"])
        try Data("{oops".utf8).write(to: s.settingsFile)
        XCTAssertNotNil(s.load().warning)
        XCTAssertEqual(
            try fm.contentsOfDirectory(atPath: s.folder.path).filter { $0.contains("unreadable") }
                .count, 1)
    }
    func testLiveWatcher() throws {
        let moved = expectation(description: "moved")
        let w = Watcher(
            organizer: Organizer(root: root, rules: rules, settle: 1),
            onEvents: { if $0.contains(where: { $0.kind == .moved }) { moved.fulfill() } },
            onStop: { XCTFail($0) })
        w.start()
        Thread.sleep(forTimeInterval: 1)
        try write("APDS_live.c")
        wait(for: [moved], timeout: 10)
        w.stop()
        XCTAssertNotNil(read("APDS/APDS_live.c"))
        try write("APDS_after.c")
        Thread.sleep(forTimeInterval: 3)
        XCTAssertNotNil(read("APDS_after.c"))
    }
}

"""Checks the file handling.   python -m unittest desktop.test_core"""

import ntpath
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from desktop import core
from desktop.core import Activity, Organizer, Rule, Settings, Store, Watcher

RULES = [Rule("CI&AI", "CI&AI_"), Rule("MMAI", "MMAI_"), Rule("APDS", "APDS_")]


class SorterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "root"
        self.root.mkdir()
        self.now = 0

    def write(self, name, text="x"):
        (self.root / name).write_text(text, encoding="utf-8")

    def read(self, name):
        path = self.root / name
        return path.read_text(encoding="utf-8") if path.is_file() else None

    def organizer(self, rules=None):
        return Organizer(str(self.root), rules or RULES, clock=lambda: self.now)

    def settle(self, organizer):
        first, _ = organizer.scan()
        self.now += 4
        return first + organizer.scan()[0]

    def test_three_examples(self):
        names = {"CI&AI_a.pdf": "CI&AI", "MMAI_a.docx": "MMAI", "APDS_a.c": "APDS"}
        for name in names:
            self.write(name, name)
        self.settle(self.organizer())
        for name, folder in names.items():
            self.assertEqual(self.read(f"{folder}/{name}"), name)
            self.assertIsNone(self.read(name))

    def test_unmatched_stays_and_is_reported_once(self):
        self.write("holiday.jpg")
        self.write("mmai_lower.txt")
        organizer = self.organizer()
        self.assertEqual([e.kind for e in self.settle(organizer)], ["skipped", "skipped"])
        self.assertIsNotNone(self.read("holiday.jpg"))
        self.assertIsNotNone(self.read("mmai_lower.txt"))

    def test_never_overwrites(self):
        organizer = self.organizer()
        for number in "123":
            self.write("MMAI_a.pdf", number)
            self.settle(organizer)
        names = ["MMAI_a.pdf", "MMAI_a (2).pdf", "MMAI_a (3).pdf"]
        self.assertEqual([self.read(f"MMAI/{n}") for n in names], ["1", "2", "3"])

    def test_rename_refuses_a_taken_name(self):
        self.write("a", "new")
        self.write("b", "old")
        with self.assertRaises(FileExistsError):
            core.rename_without_replacing(str(self.root / "a"), str(self.root / "b"))
        self.assertEqual((self.read("a"), self.read("b")), ("new", "old"))

    def test_longest_prefix_wins_and_disabled_is_ignored(self):
        rules = [Rule("A", "MM"), Rule("B", "MMAI_")]
        self.assertEqual(core.match(rules, "MMAI_x").directory, "B")
        rules[1].enabled = False
        self.assertEqual(core.match(rules, "MMAI_x").directory, "A")

    def test_accents_match_in_both_forms(self):
        self.assertIsNotNone(core.match([Rule("A", "\u00e9_")], "e\u0301_x"))

    def test_odd_names(self):
        names = ["CI&AI_$(rm -rf) 'q' ;.txt", "CI&AI_é 日本 🐇.pdf", "CI&AI_noext", "CI&AI_-n.tar.gz"]
        for name in names:
            self.write(name, name)
        self.settle(self.organizer())
        for name in names:
            self.assertEqual(self.read(f"CI&AI/{name}"), name)

    def test_partial_downloads_stay(self):
        for name in ["MMAI_a.pdf.crdownload", "MMAI_b.zip.part", "MMAI_b.zip", "MMAI_c.download"]:
            self.write(name)
        self.settle(self.organizer())
        self.assertFalse((self.root / "MMAI").exists())

    def test_growing_file_waits(self):
        organizer = self.organizer()
        for size in range(1, 5):
            self.write("MMAI_big.zip", "x" * size)
            self.assertTrue(organizer.scan()[1])
            self.now += 4
        self.assertIsNotNone(self.read("MMAI_big.zip"))
        organizer.scan()
        self.assertIsNotNone(self.read("MMAI/MMAI_big.zip"))

    @unittest.skipUnless(core.SYSTEM in ("Windows", "Linux"), "the Mac app has its own check")
    def test_open_file_waits(self):
        self.write("MMAI_open.txt")
        organizer = self.organizer()
        with open(self.root / "MMAI_open.txt", "a"):
            self.settle(organizer)
            self.assertIsNotNone(self.read("MMAI_open.txt"))
        organizer.scan()
        self.assertIsNotNone(self.read("MMAI/MMAI_open.txt"))

    def test_failure_is_clear_and_not_repeated(self):
        self.write("MMAI")
        self.write("MMAI_x.txt")
        organizer = self.organizer()
        failed = [e.detail for e in self.settle(organizer) if e.kind == "failed"]
        self.assertEqual(failed, ["A file named MMAI is in the way of the folder."])
        self.assertEqual(self.settle(organizer), [])
        self.assertIsNotNone(self.read("MMAI_x.txt"))

    def test_linked_destination_is_refused(self):
        try:
            os.symlink(self.temp.name, self.root / "MMAI", target_is_directory=True)
        except OSError:
            self.skipTest("links aren't allowed here")
        self.write("MMAI_x.txt")
        self.assertIn("failed", [e.kind for e in self.settle(self.organizer())])
        self.assertIsNotNone(self.read("MMAI_x.txt"))

    def test_folders_are_untouched(self):
        (self.root / "MMAI_folder").mkdir()
        self.write("MMAI_folder/MMAI_in.txt")
        self.settle(self.organizer())
        self.assertIsNotNone(self.read("MMAI_folder/MMAI_in.txt"))

    def test_leave_alone(self):
        self.write("MMAI_old.txt")
        organizer = self.organizer()
        organizer.leave_alone = {p.id for p in organizer.preview()}
        self.write("MMAI_new.txt")
        self.settle(organizer)
        self.assertIsNotNone(self.read("MMAI_old.txt"))
        self.assertIsNotNone(self.read("MMAI/MMAI_new.txt"))

    def test_full_path_outside_the_root(self):
        other = Path(self.temp.name) / "other & more"
        other.mkdir()
        rules = [Rule(str(other), "MMAI_")]
        self.assertIsNone(rules[0].problem([]))
        self.write("MMAI_a.pdf")
        self.settle(self.organizer(rules))
        self.assertTrue((other / "MMAI_a.pdf").exists())

    def test_missing_full_path_and_root_itself_are_refused(self):
        for directory in (self.root / "gone", self.root):
            self.write("MMAI_x.txt")
            events = self.settle(self.organizer([Rule(str(directory), "MMAI_")]))
            self.assertEqual([e.kind for e in events], ["detected", "failed"])
            self.assertEqual(os.listdir(self.root), ["MMAI_x.txt"])

    def test_rule_checks(self):
        for bad in ["", " ", "../x", "a//b", ".hidden", "a:b"]:
            self.assertIsNotNone(Rule(bad, "p").problem([]), bad)
        self.assertIsNone(Rule("School/CI&AI", "CI&AI_").problem([]))
        self.assertIsNotNone(Rule("x", "MMAI_").problem(RULES))

    def test_windows_rule_checks(self):
        with mock.patch.multiple(core, WINDOWS=True, PATH=ntpath):
            for bad in ["C:x", "NUL", "con.txt", "a?", "a.", "a\\..\\b", "C:\\a\\..\\b"]:
                self.assertIsNotNone(Rule(bad, "p").problem([]), bad)
            for good in ["C:\\Users\\me\\CI&AI", "School\\MMAI", "School/MMAI", "Console"]:
                self.assertIsNone(Rule(good, "p").problem([]), good)
            self.assertIsNotNone(Rule("a", "p*").problem([]))
            self.assertEqual(core.clean_directory(" C:\\a\\ "), "C:\\a")
            self.assertEqual(core.clean_directory("C:\\"), "C:\\")

    def test_store(self):
        store = Store(Path(self.temp.name) / "data")
        settings = Settings("/a&b", list(RULES))
        store.save(settings)
        self.assertEqual(store.load(), (settings, None))
        store.append([Activity("moved", "1", "")])
        store.append([Activity("failed", "2", "")])
        self.assertEqual([e.file for e in store.recent()], ["2", "1"])
        store.settings_file.write_text("{oops")
        self.assertIsNotNone(store.load()[1])
        self.assertEqual(len(list(store.folder.glob("settings.unreadable-*"))), 1)

    def test_live_watcher(self):
        events = []
        watcher = Watcher(Organizer(str(self.root), RULES, settle=0.5), events.extend, self.fail)
        watcher.start()
        self.write("APDS_live.c")
        deadline = time.time() + 15
        while time.time() < deadline and not any(e.kind == "moved" for e in events):
            time.sleep(0.1)
        watcher.stop()
        self.assertIsNotNone(self.read("APDS/APDS_live.c"))
        self.write("APDS_after.c")
        time.sleep(3)
        self.assertIsNotNone(self.read("APDS_after.c"))


if __name__ == "__main__":
    unittest.main()

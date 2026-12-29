"""The part of mew that does the work on Windows and Linux. It has no interface.

It follows Sources/SorterCore, so both versions sort the same way and share one settings format.
"""

import ctypes
import errno
import json
import ntpath
import os
import posixpath
import re
import stat
import threading
import time
import unicodedata
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from check_system import get_system

SYSTEM = get_system()
WINDOWS = SYSTEM == "Windows"
PATH = ntpath if WINDOWS else posixpath

SETTLE_SECONDS = 3  # how long a file must stay unchanged before it is moved
TEMPORARY = {
    ".crdownload", ".download", ".part", ".partial", ".opdownload", ".aria2", ".tmp", ".temp", ".swp",
}
WINDOWS_RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?$", re.IGNORECASE)


# ---------------------------------------------------------------- rules

@dataclass
class Rule:
    """Files whose name starts with `prefix` go into `directory`: a full path, or a name
    for a folder inside the root folder."""

    directory: str
    prefix: str
    enabled: bool = True
    id: str = field(default_factory=lambda: str(uuid.uuid4()).upper())

    def problem(self, others):
        """What is wrong with this rule, in words for the user. None when it is fine."""
        if not self.directory.strip():
            return "Choose a folder or enter its name."
        if not self.prefix.strip():
            return "Enter a prefix."

        if "\0" in self.directory:
            return "That isn't a valid folder path."
        if is_full_path(self.directory):
            if {".", ".."} & set(split_path(self.directory)):
                return "That isn't a valid folder path."
        else:
            parts = split_path(self.directory)
            if any(not part or part.startswith(".") for part in parts):
                return "Choose a folder, or enter a name such as CI&AI."
            if any(not is_valid_name(part) for part in parts):
                return "A directory name can't contain a colon or other special characters."

        if self.prefix.startswith(".") or not has_valid_characters(self.prefix):
            return "A prefix can't start with a dot or contain characters such as / or :"
        for other in others:
            if other.id != self.id and same_text(other.prefix) == same_text(self.prefix):
                return f"The prefix {self.prefix} is already used for {other.directory}."
        return None


def same_text(text):
    """An accented letter can be stored in two ways. This makes both the same."""
    return unicodedata.normalize("NFC", text)


def match(rules, name):
    """The enabled rule for a filename. When several match, the longest prefix wins."""
    name = same_text(name)
    fitting = [r for r in rules if r.enabled and r.prefix and name.startswith(same_text(r.prefix))]
    return max(fitting, key=lambda r: len(same_text(r.prefix)), default=None)


def is_full_path(directory):
    return PATH.isabs(directory)


def split_path(directory):
    return directory.replace("\\", "/").split("/") if WINDOWS else directory.split("/")


def has_valid_characters(text):
    forbidden = '<>:"/\\|?*' if WINDOWS else "/:"
    return not any(c in forbidden or ord(c) < 32 for c in text)


def is_valid_name(name):
    if not has_valid_characters(name):
        return False
    return not (WINDOWS and (name[-1:] in (" ", ".") or WINDOWS_RESERVED.match(name)))


def clean_directory(directory):
    """Tidies what was typed: outer spaces, ~ for the home folder, a slash at the end."""
    directory = directory.strip()
    if directory == "~" or directory.startswith(("~/", "~\\") if WINDOWS else "~/"):
        directory = PATH.expanduser(directory)
    drive, rest = PATH.splitdrive(directory)
    slashes = "/\\" if WINDOWS else "/"
    return drive + (rest.rstrip(slashes) or rest[:1])


# ---------------------------------------------------------------- moving files

class MoveError(Exception):
    """A move that failed, with a message for the user."""


class FileInUse(Exception):
    """Another program has the file open. It is tried again later."""


def folder_problem(path, root):
    """None when files can go to this full path, otherwise the reason. Such a folder is never
    created: if it is missing, it was probably renamed or its disk isn't connected."""
    try:
        info = os.stat(path)
    except FileNotFoundError:
        return f"The folder {path} doesn't exist."
    except OSError as error:
        return explain(error, path)
    if not stat.S_ISDIR(info.st_mode):
        return f"{path} is not a folder."
    if root and os.path.isdir(root) and os.path.samefile(path, root):
        return "That is the root folder itself. Choose a different folder."
    return None


def move(name, root, directory):
    """Moves one file without ever replacing another. Returns the name it ended up with."""
    folder = prepare_folder(directory, root)
    stem, extension = os.path.splitext(name)
    for number in range(1, 10000):
        candidate = name if number == 1 else f"{stem} ({number}){extension}"
        try:
            rename_without_replacing(os.path.join(root, name), os.path.join(folder, candidate))
            return candidate
        except FileExistsError:
            continue
        except OSError as error:
            if getattr(error, "winerror", None) in (32, 33):
                raise FileInUse from error
            raise MoveError(explain(error, directory)) from error
    raise MoveError(f"Too many files with this name are already in {directory}.")


def prepare_folder(directory, root):
    if is_full_path(directory):
        problem = folder_problem(directory, root)
        if problem:
            raise MoveError(problem)
        return directory

    folder = root
    for part in split_path(directory):
        if part.startswith(".") or not part or not is_valid_name(part):
            raise MoveError(f"{directory} is not a valid folder name.")
        folder = os.path.join(folder, part)
        try:
            os.mkdir(folder)
        except FileExistsError:
            pass
        except OSError as error:
            raise MoveError(explain(error, directory)) from error
        info = os.lstat(folder)
        # links are refused, because they could lead outside the root folder
        if is_link(info):
            raise MoveError(f"{part} is a link, not a real folder.")
        if not stat.S_ISDIR(info.st_mode):
            raise MoveError(f"A file named {part} is in the way of the folder.")
    return folder


def is_link(info):
    junction = getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", None)
    return stat.S_ISLNK(info.st_mode) or (
        junction is not None and getattr(info, "st_reparse_tag", 0) == junction
    )


def rename_without_replacing(source, target):
    """Raises FileExistsError if the name is taken. The system checks and moves in one step."""
    if WINDOWS:
        os.rename(source, target)  # on Windows this never replaces a file
        return

    if SYSTEM == "Linux":
        code = linux_rename(os.fsencode(source), os.fsencode(target))
        if code == 0:
            return
        if code not in (errno.EINVAL, errno.ENOSYS, errno.ENOTSUP):
            raise OSError(code, os.strerror(code), source)

    # Some drives lack that. Reserve the name with an empty file of our own, then move onto it.
    os.close(os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    try:
        os.rename(source, target)
    except OSError:
        os.unlink(target)
        raise


def linux_rename(source, target):
    """0 or an error number."""
    here, no_replace = -100, 1
    try:
        renameat2 = ctypes.CDLL(None, use_errno=True).renameat2
    except (AttributeError, OSError):
        return errno.ENOSYS
    renameat2.argtypes = [
        ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint,
    ]
    return 0 if renameat2(here, source, here, target, no_replace) == 0 else ctypes.get_errno()


def explain(error, directory):
    if getattr(error, "winerror", None) == 17 or error.errno == errno.EXDEV:
        return f"{directory} is on a different disk."
    if getattr(error, "winerror", None) == 206 or error.errno == errno.ENAMETOOLONG:
        return "The name is too long."
    return {
        errno.EACCES: "Access was denied. Check that you may change this file and folder.",
        errno.EPERM: "Access was denied. Check that you may change this file and folder.",
        errno.ENOENT: "The file disappeared before it could be moved.",
        errno.ENOSPC: "The disk is full.",
        errno.EROFS: "This disk is read-only.",
    }.get(error.errno, f"{error.strerror or error}.")


# ---------------------------------------------------------------- deciding what is ready

@dataclass
class Activity:
    kind: str  # detected, moved, skipped or failed
    file: str
    detail: str
    id: str = field(default_factory=lambda: str(uuid.uuid4()).upper())
    date: str = field(
        default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    )


@dataclass
class Planned:
    id: int
    file: str
    directory: str


class Organizer:
    """Looks through the root folder and moves what is ready. Watcher decides when."""

    def __init__(self, root, rules, settle=SETTLE_SECONDS, clock=time.monotonic):
        self.root = root
        self.rules = list(rules)
        self.settle = settle
        self.clock = clock
        self.leave_alone = set()  # files the user chose to leave where they are
        self._seen = {}  # name: (stamp, since when it looks like that)
        self._failed = {}  # name: stamp
        self._reported = set()

    def set_rules(self, rules):
        self.rules = list(rules)
        self._reported.clear()
        self._failed.clear()

    def preview(self):
        """What a start would move right now."""
        plan = []
        for name, stamp in self._files():
            rule = match(self.rules, name)
            if rule and not is_temporary(name):
                plan.append(Planned(stamp[0], name, rule.directory))
        return plan

    def scan(self):
        """One pass. Returns what happened, and whether a file still has to settle."""
        files = self._files()
        names = {name for name, _ in files}
        now = self.clock()
        events, waiting = [], False
        open_files = None  # looked up at most once a pass

        self._seen = {n: v for n, v in self._seen.items() if n in names}
        self._failed = {n: v for n, v in self._failed.items() if n in names}
        self._reported &= names

        def once(kind, name, detail):
            if name not in self._reported:
                self._reported.add(name)
                events.append(Activity(kind, name, detail))

        for name, stamp in files:
            rule = match(self.rules, name)
            if rule is None:
                once("skipped", name, "No matching prefix")
                continue
            if stamp[0] in self.leave_alone:
                once("skipped", name, "Left in place, as you chose")
                continue
            if is_temporary(name):
                once("skipped", name, "Unfinished or temporary file")
                continue
            if self._failed.get(name) == stamp:
                continue  # try again only once something changes

            once("detected", name, f"Going to {rule.directory} once it is finished")
            old_stamp, since = self._seen.get(name, (None, now))
            if old_stamp != stamp:
                self._seen[name] = (stamp, now)
                waiting = True
                continue
            if now - since < self.settle or has_companion(name, names):
                waiting = True
                continue
            if open_files is None:
                open_files = linux_open_files() if SYSTEM == "Linux" else set()
            path = os.path.join(self.root, name)
            if os.path.realpath(path) in open_files or (WINDOWS and windows_in_use(path)):
                waiting = True
                continue

            try:
                final = move(name, self.root, rule.directory)
            except FileInUse:
                waiting = True
                continue
            except MoveError as error:
                events.append(Activity("failed", name, str(error)))
                self._failed[name] = stamp
                continue
            detail = f"Moved to {rule.directory}"
            if final != name:
                detail += f" as {final}, because the name was taken"
            events.append(Activity("moved", name, detail))
            self._seen.pop(name, None)
            self._reported.discard(name)
        return events, waiting

    def _files(self):
        """Ordinary visible files directly inside the root, not folders, links or hidden files."""
        files = []
        for name in sorted(os.listdir(self.root)):
            try:
                info = os.lstat(os.path.join(self.root, name))
            except OSError:
                continue  # it disappeared in the meantime
            hidden = name.startswith(".") or getattr(info, "st_file_attributes", 0) & 0x6
            if not hidden and stat.S_ISREG(info.st_mode):
                files.append((name, (info.st_ino, info.st_size, info.st_mtime_ns)))
        return files


def is_temporary(name):
    return name.startswith("~$") or os.path.splitext(name)[1].lower() in TEMPORARY


def has_companion(name, names):
    """Firefox keeps name.part beside a download. Office keeps an owner file, sometimes without
    the first two letters."""
    return bool({name + ".part", "~$" + name, "~$" + name[2:]} & names)


def linux_open_files():
    """The files that your own programs have open."""
    found = set()
    for process in os.scandir("/proc"):
        if not process.name.isdigit():
            continue
        try:
            for descriptor in os.scandir(os.path.join(process.path, "fd")):
                try:
                    found.add(os.readlink(descriptor.path))
                except OSError:
                    pass
        except OSError:
            pass  # someone else's program, or it just ended
    return found


def windows_in_use(path):
    """Asks for the file all to ourselves. Windows says no while another program has it open."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = [
        ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
        ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
    ]
    kernel.CreateFileW.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    read, share_nothing, open_existing = 0x80000000, 0, 3
    handle = kernel.CreateFileW(path, read, share_nothing, None, open_existing, 0, None)
    if handle == ctypes.c_void_p(-1).value:
        return ctypes.get_last_error() in (32, 33)
    kernel.CloseHandle(handle)
    return False


class Watcher:
    """Lets an Organizer look every two seconds, on a thread of its own."""

    def __init__(self, organizer, on_events, on_stop):
        self._organizer = organizer
        self._on_events = on_events
        self._on_stop = on_stop
        self._lock = threading.Lock()
        self._stopping = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        """Returns once any move in progress is finished. Nothing moves afterwards."""
        self._stopping.set()
        self._thread.join()

    def update(self, rules):
        with self._lock:
            self._organizer.set_rules(rules)

    def _run(self):
        while not self._stopping.is_set():
            try:
                with self._lock:
                    events, waiting = self._organizer.scan()
            except Exception as error:
                self._on_stop(f"Sorting stopped: {error}")
                return
            if events:
                self._on_events(events)
            self._stopping.wait(1 if waiting else 2)


# ---------------------------------------------------------------- settings and log

@dataclass
class Settings:
    root: str | None = None
    rules: list = field(default_factory=list)


def data_folder():
    """Where settings and the log are kept. FILESORTER_DATA picks another place, for testing."""
    custom = os.environ.get("FILESORTER_DATA")
    if custom:
        return Path(custom)
    if WINDOWS:
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "mew"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "mew"


class Store:
    """settings.json and activity.jsonl (one entry a line) in one folder."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.settings_file = self.folder / "settings.json"
        self.log_file = self.folder / "activity.jsonl"
        self.folder.mkdir(parents=True, exist_ok=True)

    def load(self):
        """Returns the settings and a warning. Unreadable settings are set aside, not overwritten."""
        if not self.settings_file.exists():
            return Settings(), None
        try:
            data = json.loads(self.settings_file.read_text(encoding="utf-8"))
            root = data.get("root")
            rules = [
                Rule(r["directory"], r["prefix"], r["enabled"], r["id"]) for r in data["rules"]
            ]
            texts = [t for r in rules for t in (r.directory, r.prefix, r.id)]
            if not all(isinstance(t, str) for t in texts + ([] if root is None else [root])):
                raise ValueError("unexpected contents")
            return Settings(root, rules), None
        except (ValueError, KeyError, TypeError, AttributeError):
            aside = self.folder / f"settings.unreadable-{int(time.time())}.json"
            os.replace(self.settings_file, aside)
            return Settings(), f"Your settings couldn't be read. The old file was kept as {aside.name}."

    def save(self, settings):
        data = {"root": settings.root, "rules": [asdict(r) for r in settings.rules]}
        draft = self.settings_file.with_suffix(".new")
        draft.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(draft, self.settings_file)

    def append(self, events):
        with open(self.log_file, "a", encoding="utf-8") as log:
            for event in events:
                log.write(json.dumps(asdict(event), sort_keys=True) + "\n")

    def recent(self, count=200):
        """The latest entries, newest first."""
        if not self.log_file.exists():
            return []
        entries = []
        with open(self.log_file, encoding="utf-8", errors="replace") as log:
            for line in log.readlines()[-count:]:
                try:
                    entries.append(Activity(**json.loads(line)))
                except (ValueError, TypeError):
                    continue
        return entries[::-1]

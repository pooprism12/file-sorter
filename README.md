# mew -- Ver 1

An app for Mac, Windows and Linux that moves files into folders by the start of their name. `TEST_notes.pdf` goes to `TEST/`.

## Installing

### Mac

You need macOS 14 or later, and Xcode.

```
git clone https://github.com/pooprism12/file-sorter.git
cd file-sorter
./build.sh --install
```

Then open **mew** from Applications.

### Windows

You need [Python](https://www.python.org/downloads/) 3.10 or later, and Git.

```
git clone https://github.com/pooprism12/file-sorter.git
cd file-sorter
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python mew.py
```

### Linux

You need Python 3.10 or later, and Git. On Ubuntu and Debian, run `sudo apt install python3-venv libxcb-cursor0` first.

```
git clone https://github.com/pooprism12/file-sorter.git
cd file-sorter
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python mew.py
```

On both, only the last line is needed to open mew again.

## How to use it

1. Open **mew**.
2. Click **Choose Folder** and pick the root folder, the one you want kept tidy. If macOS asks for access, allow it.
3. Click **Add Directory** and fill in both fields:

   | Field | What it is | Example |
   |---|---|---|
   | Directory | Where matching files go. Click **Choose Folder** to pick it, and its full path is filled in. You can also type just a name, such as `TEST`, to use a folder inside the root folder; it is created if needed. | `/Users/you/School/TEST` |
   | Prefix | What the filename starts with. | `TEST_` |

4. Click **Start**. If matching files are already there, mew lists them first:
   - **Move and Start** sorts them, then watches for new files.
   - **Leave These** leaves them alone and only sorts new files.
   - **Cancel** does nothing.
5. Click **Stop** to pause.

Closing the window doesn't stop mew. Use the folder symbol in the menu bar to reopen, stop or quit it. After you quit and reopen mew, click **Start** again. On Windows and Linux, mew has a tray icon instead. If your Linux desktop has no tray, closing the window quits mew.

Each rule has a switch to turn it off, plus **Edit** and **Remove**. Removing a rule never deletes the folder or its files.

### How it decides

- Upper and lower case matter: `test_` is not `TEST_`.
- If several prefixes match, the longest one wins.
- If the name is already taken, the new file becomes `name (2).pdf`. Nothing is overwritten.
- Only files directly inside the root folder are sorted, not files in its subfolders.
- A file is moved once it has stopped changing for about 3 seconds and no app has it open. Unfinished downloads are skipped.
- Files that match no rule stay where they are.
- A folder given by its full path must exist and be on the same disk as the root folder. If you rename or move it, edit the rule.

### If a file doesn't move

Look at **Sorting activity**, which shows skipped and failed files with the reason. **Show Log** shows the log file in Finder. If it says macOS denied access, check System Settings > Privacy & Security > Files and Folders.

## Changing the code

Open this whole folder in your editor. `mew.py` checks the system with `check_system.py` and starts the right version.

### Windows and Linux version (Python)

| To change | Edit |
|---|---|
| Colours, font, button and card shapes | `desktop/style.py` |
| Layout, wording, pop-up windows, what the buttons do | `desktop/app.py` |
| How prefixes match, how files are moved, settings and the log | `desktop/core.py` |

Reopen mew to see your changes. To check the file handling, run this with the Python from `.venv`:

```
python -m unittest desktop.test_core
```

The two versions are separate code. If you change how sorting works in one, change the other too.

### Mac version (Swift)

You need Xcode.

| To change | Edit |
|---|---|
| Colours, font, button and card shapes | `Sources/FileSorter/Style.swift` |
| Layout, wording, pop-up windows | `Sources/FileSorter/Views.swift` |
| Menu bar menu, starting window size | `Sources/FileSorter/App.swift` |
| What the buttons do | `Sources/FileSorter/AppModel.swift` |
| How prefixes match, which names are allowed | `Sources/SorterCore/Rule.swift` |
| How files are moved, duplicate names, error messages | `Sources/SorterCore/Mover.swift` |
| The 3 second wait, which files count as unfinished | `Sources/SorterCore/Organizer.swift` |
| How new files are noticed | `Sources/SorterCore/Watcher.swift` |
| How settings and the log are saved | `Sources/SorterCore/Store.swift` |
| Pictures, font files, app icon | `Assets/` |

`Sources/FileSorter/SelfTest.swift` only drives the app in debug builds. `Tests/` checks the file handling.

Quit mew, then run this in the project folder to see your changes:

```
./build.sh --install
```

It runs the tests, builds mew and moves it to Applications, replacing the old version. Leave out `--install` to only build `build/mew.app`. Add `--skip-tests` when you only changed the look.

Updating keeps your rules and settings, because they are saved outside the app.

To format the code, save your files, then run this. The style is set in `.swift-format`.

```
swift format -i -r Sources Tests
```

Don't edit anything in `.build/` or `build/`; both are generated.

## Where things are saved

One folder holds `settings.json` (root folder and rules) and `activity.jsonl` (the log):

- Mac: `~/Library/Application Support/mew/`
- Windows: `%APPDATA%\mew\`
- Linux: `~/.config/mew/`

## Credits

- Font: [Monocraft](https://github.com/IdreesInc/Monocraft), SIL Open Font License (`Assets/Monocraft-LICENSE.txt`).
- The pixel folder was rendered with the [dotta-experiments](https://github.com/aimrdy/dotta-experiments) engine, which also inspired the look.

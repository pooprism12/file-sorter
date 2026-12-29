"""The window of mew on Windows and Linux. `python mew.py` starts it."""

import math
import os
import sys
from datetime import datetime

from PySide6.QtCore import QLockFile, QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QLineEdit, QMenu, QMessageBox,
    QScrollArea, QSystemTrayIcon, QVBoxLayout, QWidget,
)

from desktop import core
from desktop.style import (
    BLUE, CARD, DIM, EDGE, GREEN, HEADING, PAGE, PINK, RED, ROSE, TEXT, TITLE, Bands, Card,
    Dot, Label, Line, MascotScene, Picture, PixelButton, PixelSwitch, Wall, load_fonts, mono,
    picture, shown,
)

MOST_ENTRIES = 200


def folder_label(directory):
    """Only the folder's own name when this is a full path."""
    return core.PATH.basename(directory) or directory if core.is_full_path(directory) else directory


# ---------------------------------------------------------------- state

class Model(QObject):
    """Everything the window shows, and the only place that starts and stops the watcher."""

    changed = Signal()
    recorded = Signal(list)
    _events = Signal(object)  # these two carry news from the watcher's thread to the window's
    _stopped = Signal(object, str)

    def __init__(self, store):
        super().__init__()
        self.store = store
        self.settings, self.notice = store.load()
        self.watcher = None
        self._events.connect(self._record)
        self._stopped.connect(self._watcher_stopped)

    @property
    def running(self):
        return self.watcher is not None

    @property
    def blocker(self):
        if self.settings.root is None:
            return "Choose a root folder first"
        if not any(rule.enabled for rule in self.settings.rules):
            return "Register directories with their tailored prefixes to sort"
        return None

    def set_notice(self, text):
        self.notice = text
        self.changed.emit()

    def _save(self):
        try:
            self.store.save(self.settings)
        except OSError as error:
            self.notice = f"Settings couldn't be saved: {error}"
        if self.running:
            if self.blocker:
                self.stop()
            else:
                self.watcher.update(self.settings.rules)
        self.changed.emit()

    def set_root(self, folder):
        self.stop()
        self.settings.root = folder
        self._save()

    def save_rule(self, rule):
        rules = self.settings.rules
        for i, old in enumerate(rules):
            if old.id == rule.id:
                rules[i] = rule
                break
        else:
            rules.append(rule)
        self._save()

    def remove_rule(self, rule):
        self.settings.rules = [r for r in self.settings.rules if r.id != rule.id]
        self._save()

    def toggle_rule(self, rule, on):
        rule.enabled = on
        self._save()

    def ready_files(self):
        """The matching files that are already there. None if the folder can't be read."""
        try:
            return core.Organizer(self.settings.root, self.settings.rules).preview()
        except OSError as error:
            self.set_notice(f"Can't read the root folder: {error}")
            return None

    def begin(self, leave=()):
        if self.running or self.blocker:
            return
        organizer = core.Organizer(self.settings.root, self.settings.rules)
        organizer.leave_alone = {planned.id for planned in leave}
        watcher = core.Watcher(
            organizer, self._events.emit, lambda message: self._stopped.emit(watcher, message)
        )
        self.watcher = watcher
        watcher.start()
        self.changed.emit()

    def stop(self):
        if self.watcher:
            self.watcher.stop()
            self.watcher = None
            self.changed.emit()

    def _watcher_stopped(self, watcher, message):
        if watcher is self.watcher:
            self.stop()
            self.set_notice(message)

    def _record(self, events):
        try:
            self.store.append(events)
        except OSError as error:
            self.set_notice(f"The log couldn't be written: {error}")
        self.recorded.emit(events)


# ---------------------------------------------------------------- layout helpers

def column(*items, spacing=0, margins=0):
    return fill(QVBoxLayout(), items, spacing, margins)


def row(*items, spacing=8, margins=0):
    return fill(QHBoxLayout(), items, spacing, margins)


def fill(layout, items, spacing, margins):
    """Items are widgets, layouts, a number for a gap, or None for free space."""
    layout.setSpacing(spacing)
    layout.setContentsMargins(*([margins] * 4 if isinstance(margins, int) else margins))
    for item in items:
        if item is None:
            layout.addStretch(1)
        elif isinstance(item, int):
            layout.addSpacing(item)
        elif isinstance(item, QWidget):
            layout.addWidget(item)
        else:
            layout.addLayout(item)
    return layout


def clear(layout):
    while layout.count():
        widget = layout.takeAt(0).widget()
        if widget:
            widget.hide()
            widget.deleteLater()


def scroller(content):
    area = QScrollArea()
    area.setWidget(content)
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    area.setStyleSheet(f"""
        QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
        QScrollBar:vertical {{ background: transparent; width: 10px; }}
        QScrollBar::handle:vertical {{ background: {PINK}; min-height: 24px; }}
        QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
        QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    """)
    return area


def empty_card(text):
    card = Card()
    card.setLayout(column(Label(text, DIM), margins=18))
    return card


# ---------------------------------------------------------------- pop-up windows

class Popup(QDialog):
    def __init__(self, parent, title, width):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setFixedWidth(width)
        self.setStyleSheet(f"Popup, RuleEditor, RemovePopup, PreviewPopup {{ background: {CARD}; }}")

    def fit(self):
        """As tall as the contents need, with every line of wrapped text counted."""
        self.layout().activate()
        self.setFixedHeight(self.layout().totalHeightForWidth(self.width()))

    def showEvent(self, event):
        self.fit()
        super().showEvent(event)


class RuleEditor(Popup):
    """The Add Directory window, also used for editing."""

    def __init__(self, parent, model, rule=None):
        title = "Edit directory" if rule else "Add directory"
        super().__init__(parent, title, 560)
        self.model = model
        self.rule = rule or core.Rule("", "")
        example = r"C:\Users\you\School\CI&AI" if core.WINDOWS else "/home/you/School/CI&AI"
        self.directory = self._field(self.rule.directory, example, "Directory")
        self.prefix = self._field(self.rule.prefix, "CI&AI_", "Prefix")
        self.problem = Label("", RED)
        self.problem.hide()
        save = PixelButton("Save" if rule else "Add", self.save, main=True)
        save.setDefault(True)
        self.setLayout(column(
            Label(title, size=HEADING, bold=True), 18,
            row(Line("Directory", bold=True), PixelButton("Choose Folder", self.choose)), 7,
            self.directory, 7,
            Label("Where matching files go. A name without a path makes a folder inside the root folder.", DIM), 18,
            Line("Prefix", bold=True), 7,
            self.prefix, 7,
            Label("Files whose name starts with this are moved. Upper and lower case matter.", DIM), 14,
            self.problem, 14,
            row(None, PixelButton("Cancel", self.reject), save),
            margins=24,
        ))

    def _field(self, text, example, name):
        field = QLineEdit(text)
        field.setPlaceholderText(example)
        field.setAccessibleName(name)
        field.setFont(mono())
        field.setStyleSheet(f"""
            QLineEdit {{ background: {PAGE}; color: {TEXT}; placeholder-text-color: #a9839a;
                         border: 2px solid {EDGE}; padding: 9px; selection-background-color: {ROSE}; }}
            QLineEdit:focus {{ border-color: {ROSE}; }}
        """)
        return field

    def _show_problem(self, text):
        self.problem.setText(shown(text or ""))
        self.problem.setVisible(bool(text))
        self.fit()

    def choose(self):
        now = core.clean_directory(self.directory.text())
        start = now if core.is_full_path(now) else self.model.settings.root or ""
        folder = QFileDialog.getExistingDirectory(self, "Choose where matching files should go", start)
        if folder:
            folder = os.path.normpath(folder)
            self.directory.setText(folder)
            self._show_problem(core.folder_problem(folder, self.model.settings.root))

    def save(self):
        directory = core.clean_directory(self.directory.text())
        rule = core.Rule(directory, self.prefix.text(), self.rule.enabled, self.rule.id)
        problem = rule.problem(self.model.settings.rules)
        if not problem and core.is_full_path(directory):
            problem = core.folder_problem(directory, self.model.settings.root)
        if problem:
            self._show_problem(problem)
        else:
            self.model.save_rule(rule)
            self.accept()


class RemovePopup(Popup):
    """Only a click on Remove Rule removes. Return does nothing here on purpose; Escape cancels."""

    def __init__(self, parent, rule):
        super().__init__(parent, "Remove rule", 440)
        self.setLayout(column(
            Label(f"Remove the rule for {folder_label(rule.directory)}?", size=HEADING, bold=True), 12,
            Label("The folder and the files in it stay where they are.", DIM), 20,
            row(None, PixelButton("Cancel", self.reject), PixelButton("Remove Rule", self.accept, main=True)),
            margins=24,
        ))


class PreviewPopup(Popup):
    """Shown on Start when matching files are already in the root folder."""

    def __init__(self, parent, files):
        super().__init__(parent, "Ready to sort", 560)
        self.move_them = True
        count = "1 file is ready to sort" if len(files) == 1 else f"{len(files)} files are ready to sort"
        listing = QWidget()
        rows = [
            row(Line(f.file), Line(folder_label(f.directory), ROSE, bold=True, tip=f.directory)) for f in files
        ]
        for line in rows:
            line.setStretch(0, 3)
            line.setStretch(1, 1)
        listing.setLayout(column(*rows, None, spacing=7, margins=12))
        area = scroller(listing)
        area.setFixedHeight(min(260, len(files) * 27 + 24))
        frame = Card(PAGE, EDGE, None)
        frame.setLayout(column(area, margins=2))
        start = PixelButton("Move and Start", self.accept, main=True)
        start.setDefault(True)
        self.setLayout(column(
            Label(count, size=HEADING, bold=True), 14, frame, 14,
            Label("New files are sorted from now on either way.", DIM), 16,
            row(PixelButton("Cancel", self.reject), None, PixelButton("Leave These", self.leave), start),
            margins=24,
        ))

    def leave(self):
        self.move_them = False
        self.accept()


# ---------------------------------------------------------------- main window

class RuleGrid(QWidget):
    """The rule cards, in as many columns as fit."""

    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 4, 0)
        self.grid.setSpacing(12)
        self.cards = []

    def show_rules(self, rules):
        clear(self.grid)
        self.cards = [self._card(rule) for rule in rules]
        self._arrange()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.cards and self._columns() != self._now:
            self._arrange()

    def _columns(self):
        return max(1, (self.width() + 12) // 247)

    def _arrange(self):
        self._now = self._columns()
        for card in self.cards:
            self.grid.removeWidget(card)
        for i in range(self.grid.columnCount()):
            self.grid.setColumnStretch(i, 1 if i < self._now else 0)
        for i, card in enumerate(self.cards):
            self.grid.addWidget(card, i // self._now, i % self._now, Qt.AlignTop)
        for i in range(self._now):
            self.grid.setColumnStretch(i, 1)
        for i in range(self.grid.rowCount()):
            self.grid.setRowStretch(i, 0)
        self.grid.setRowStretch(self.grid.rowCount(), 1)  # free space goes below the cards

    def _card(self, rule):
        model = self.window_.model
        name = folder_label(rule.directory)
        edit = PixelButton("Edit", lambda: RuleEditor(self.window_, model, rule).exec())
        edit.setAccessibleName(f"Edit {name}")
        remove = PixelButton("Remove", lambda: self.window_.remove(rule))
        remove.setAccessibleName(f"Remove {name}")
        switch = PixelSwitch(f"Rule for {name}", rule.enabled, lambda on: model.toggle_rule(rule, on))
        texts = column(
            Line(name, bold=True, tip=rule.directory),
            Line(rule.prefix, DIM, tip=f"Files starting with {rule.prefix}"),
            spacing=4,
        )
        top = row(Picture("folder-small", 1 if rule.enabled else 0.45), texts, switch, spacing=10)
        top.setStretch(1, 1)
        card = Card()
        card.setLayout(column(top, row(edit, remove, None), spacing=10, margins=12))
        return card


class MainWindow(Wall):
    def __init__(self, model):
        super().__init__()
        self.model = model
        self.tray = None
        self._told_about_tray = False
        self.setWindowTitle("mew")
        self.setMinimumSize(840, 660)
        self.resize(1000, 760)

        side = self._build_side()
        side.setFixedWidth(260)
        self.notice = Label("", RED)
        self.notice_card = Card()
        self.notice_card.setLayout(row(
            self.notice, PixelButton("Dismiss", lambda: model.set_notice(None)), margins=12
        ))
        self.grid = RuleGrid(self)
        self.no_rules = empty_card("No rules yet. Add a directory and the prefix its files start with.")
        self.rule_area = scroller(self.grid)

        self.entries = QVBoxLayout()
        entry_list = QWidget()
        entry_list.setLayout(column(self.entries, None, margins=(14, 4, 10, 4)))
        self.entry_card = Card()
        self.entry_card.setLayout(column(scroller(entry_list), margins=(2, 4, 2, 6)))
        self.no_entries = empty_card("Files appear here once sorting has started.")

        rules = column(
            row(Line("Registered Directories", size=HEADING, bold=True),
                PixelButton("Add Directory", lambda: RuleEditor(self, model).exec(), main=True)),
            self.no_rules, self.rule_area, spacing=12,
        )
        rules.setAlignment(self.no_rules, Qt.AlignTop)
        activity = column(
            row(Line("Sorting Activity", size=HEADING, bold=True), PixelButton("Show Log", self.show_log)),
            self.no_entries, self.entry_card, spacing=12,
        )
        activity.setAlignment(self.no_entries, Qt.AlignTop)
        right = column(self.notice_card, rules, activity, spacing=18, margins=24)
        right.setStretch(1, 1)
        right.setStretch(2, 1)
        everything = row(side, right, spacing=0)
        everything.setStretch(1, 1)
        self.setLayout(everything)

        self.bob = QTimer(self, interval=200, timeout=self._bob)
        self._steps = 0
        model.changed.connect(self.refresh)
        model.recorded.connect(self.add_entries)
        self.add_entries(model.store.recent(MOST_ENTRIES)[::-1])
        self.refresh()

    def _build_side(self):
        self.scene = MascotScene()
        self.dot = Dot()
        self.status = Label()
        self.root_name = Line(bold=True)
        self.root_path = Line()
        self.choose_button = PixelButton("Choose Folder", self.choose_root)
        self.open_button = PixelButton("Open", self.open_root)
        self.start_button = PixelButton("Start", self.start_or_stop, main=True, wide=True)
        status = row(self.dot, self.status)
        status.setAlignment(self.dot, Qt.AlignTop)
        side = Bands()
        side.setLayout(column(
            self.scene, 10, Line("mew", size=TITLE, bold=True), 4, status, None,
            Line("Root folder", bold=True), 3, self.root_name, 1, self.root_path, 10,
            row(self.choose_button, self.open_button, None), 18, self.start_button,
            margins=22,
        ))
        return side

    # ---- showing the state

    def refresh(self):
        model = self.model
        root = model.settings.root
        self.dot.color = GREEN if model.running else DIM
        self.dot.update()
        self.status.setText("Watching" if model.running else model.blocker or "Stopped")
        self.root_name.setText(shown(folder_label(root)) if root else "None chosen yet")
        self.root_name.setToolTip("")
        self.root_path.setText(shown(root or ""))
        self.root_path.setToolTip(Line(tip=root).toolTip() if root else "")
        self.choose_button.setText("Change" if root else "Choose Folder")
        self.choose_button.updateGeometry()
        self.open_button.setVisible(bool(root))
        self.start_button.setText("Stop" if model.running else "Start")
        self.start_button.setEnabled(model.running or not model.blocker)

        self.notice.setText(shown(model.notice or ""))
        self.notice_card.setVisible(bool(model.notice))
        self.no_rules.setVisible(not model.settings.rules)
        self.rule_area.setVisible(bool(model.settings.rules))
        self.grid.show_rules(model.settings.rules)

        if model.running:
            self.bob.start()
        else:
            self.bob.stop()
            self.scene.lift = 0
            self.scene.update()
        if self.tray:
            self.tray_start.setText("Stop" if model.running else "Start")
            self.tray_start.setEnabled(model.running or not model.blocker)
            self.tray.setToolTip("mew: watching" if model.running else "mew: stopped")

    def _bob(self):
        self._steps += 1
        lift = round(math.sin(self._steps * 0.4) * 2.5) * 2
        if lift != self.scene.lift:
            self.scene.lift = lift
            self.scene.update()

    def add_entries(self, events):
        for event in events[-MOST_ENTRIES:]:
            self.entries.insertWidget(0, self._entry(event))
        while self.entries.count() > MOST_ENTRIES:
            self.entries.takeAt(self.entries.count() - 1).widget().deleteLater()
        self.no_entries.setVisible(self.entries.count() == 0)
        self.entry_card.setVisible(self.entries.count() > 0)

    def _entry(self, event):
        color = {"detected": BLUE, "moved": GREEN, "failed": RED}.get(event.kind, DIM)
        kind = Line(event.kind.capitalize(), color, bold=True, fixed=True)
        kind.setFixedWidth(84)
        try:
            when = datetime.fromisoformat(event.date.replace("Z", "+00:00")).astimezone()
            today = when.date() == datetime.now().date()
            date = when.strftime("%H:%M" if today else "%d %b")
        except ValueError:
            date = ""
        detail = Label(event.detail, RED if event.kind == "failed" else DIM)
        line = row(kind, column(Line(event.file), detail, spacing=1), Line(date, DIM, fixed=True), spacing=12)
        line.setContentsMargins(0, 8, 0, 8)
        line.setStretch(1, 1)
        line.setAlignment(kind, Qt.AlignTop)
        line.itemAt(2).setAlignment(Qt.AlignTop)
        widget = QWidget()
        widget.setLayout(line)
        return widget

    # ---- what the buttons do

    def choose_root(self):
        start = self.model.settings.root or ""
        folder = QFileDialog.getExistingDirectory(self, "Choose the folder to keep organized", start)
        if folder:
            self.model.set_root(os.path.normpath(folder))

    def open_root(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.model.settings.root))

    def show_log(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.model.store.folder)))

    def remove(self, rule):
        if RemovePopup(self, rule).exec():
            self.model.remove_rule(rule)

    def start_or_stop(self):
        if self.model.running:
            self.model.stop()
            return
        files = self.model.ready_files()
        if files is None:
            return
        if not files:
            self.model.begin()
            return
        popup = PreviewPopup(self, files)
        if popup.exec():
            self.model.begin([] if popup.move_them else files)

    # ---- tray icon

    def add_tray(self, icon):
        """Lets mew go on sorting after its window is closed, where the desktop has a tray."""
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        menu = QMenu(self)
        self.tray_start = QAction("Start", self, triggered=self._start_from_tray)
        menu.addAction(self.tray_start)
        menu.addSeparator()
        menu.addAction(QAction("Open mew", self, triggered=self.bring_up))
        menu.addAction(QAction("Quit mew", self, triggered=QApplication.quit))
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: self.bring_up() if reason != QSystemTrayIcon.Context else None
        )
        self.tray.show()
        self.refresh()

    def _start_from_tray(self):
        if not self.model.running:
            self.bring_up()
        if not QApplication.activeModalWidget():
            self.start_or_stop()

    def bring_up(self):
        self.showNormal() if self.isMinimized() else self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        if not self.tray:
            QApplication.quit()
        elif not self._told_about_tray:
            self._told_about_tray = True
            self.tray.showMessage("mew is still open", "Use its tray icon to open, stop or quit it.")
        event.accept()


def run():
    app = QApplication(sys.argv[:1])
    app.setApplicationName("mew")
    app.setDesktopFileName("mew")
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    load_fonts()
    icon = QIcon(picture("icon"))
    app.setWindowIcon(icon)

    try:
        store = core.Store(core.data_folder())
        model = Model(store)
    except OSError as error:
        QMessageBox.critical(None, "mew", f"mew can't open its settings folder:\n{error}")
        return 1
    lock = QLockFile(str(store.folder / "mew.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        QMessageBox.information(None, "mew", "mew is already open. Look for it in the tray.")
        return 0

    window = MainWindow(model)
    window.add_tray(icon)
    window.show()
    app.aboutToQuit.connect(model.stop)
    return app.exec()

"""The look of mew on Windows and Linux, after Style.swift. Change the colours here."""

import html
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPainter, QPixmap, QTextLayout, QTextOption
from PySide6.QtWidgets import QCheckBox, QLabel, QPushButton, QSizePolicy, QWidget

ASSETS = Path(__file__).resolve().parent.parent / "Assets"

PAGE, TILE, CARD, BLUSH = "#fff3f8", "#fde3ed", "#ffffff", "#ffe3ee"
PINK, ROSE, ROSE_DARK, EDGE = "#f4a7c9", "#c2255c", "#861a42", "#e88fb5"
TEXT, DIM, GREEN, RED, BLUE = "#4a1530", "#7d4862", "#24704a", "#b3261e", "#2467a8"

PX = 2  # one art pixel
BODY, HEADING, TITLE = 14, 18, 27


def load_fonts():
    for name in ("Monocraft-Regular", "Monocraft-Bold"):
        QFontDatabase.addApplicationFont(str(ASSETS / f"{name}.ttf"))


def mono(size=BODY, bold=False):
    font = QFont("Monocraft")
    font.setPixelSize(size)
    font.setBold(bold)
    return font


def picture(name):
    return QPixmap(str(ASSETS / f"{name}.png"))


def shown(text):
    """Linux allows filenames that aren't valid text. This makes them safe to display."""
    return text.encode("utf-8", "replace").decode("utf-8")


def plain_tip(text):
    """A tooltip that shows the text as it is, even if it looks like HTML."""
    return f"<span>{html.escape(shown(text))}</span>"


# ---------------------------------------------------------------- pixel shapes

def notched(painter, rect, color, step):
    """A rectangle with corners cut in steps."""
    x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
    color = QColor(color)
    painter.fillRect(x + 2 * step, y, w - 4 * step, h, color)
    painter.fillRect(x + step, y + step, w - 2 * step, h - 2 * step, color)
    painter.fillRect(x, y + 2 * step, w, h - 4 * step, color)


def block(painter, rect, face, rim, shade=None, step=PX):
    """A pixel block: rim, face and a darker lower edge."""
    notched(painter, rect, rim, step)
    inner = rect.adjusted(PX, PX, -PX, -PX)
    if shade:
        notched(painter, inner, shade, step)
        inner = inner.adjusted(0, 0, 0, -PX)
    notched(painter, inner, face, step)


class Card(QWidget):
    def __init__(self, face=CARD, rim=EDGE, shade=TILE):
        super().__init__()
        self._colors = face, rim, shade

    def paintEvent(self, event):
        block(QPainter(self), self.rect(), *self._colors, step=2 * PX)


class Wall(QWidget):
    """The tiled background."""

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(PAGE))
        for x in range(0, self.width(), 46):
            painter.fillRect(x, 0, PX, self.height(), QColor(TILE))
        for y in range(0, self.height(), 46):
            painter.fillRect(0, y, self.width(), PX, QColor(TILE))


class Bands(QWidget):
    """Seven flat tones from light to pink."""

    def paintEvent(self, event):
        painter = QPainter(self)
        for i in range(7):
            k = i / 6
            top, bottom = self.height() * i // 7, self.height() * (i + 1) // 7
            color = QColor.fromRgbF(1 - 0.043 * k, 0.875 - 0.22 * k, 0.925 - 0.137 * k)
            painter.fillRect(0, top, self.width(), bottom - top, color)


# ---------------------------------------------------------------- controls

class PixelButton(QPushButton):
    def __init__(self, text, action, main=False, wide=False):
        super().__init__(text)
        self._main, self._wide = main, wide
        self.setFont(mono(HEADING if wide else BODY, bold=main))
        self.setAutoDefault(False)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding if wide else QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.clicked.connect(lambda: action())

    def sizeHint(self):
        metrics = self.fontMetrics()
        return QSize(metrics.horizontalAdvance(self.text()) + 28, metrics.height() + (24 if self._wide else 16))

    minimumSizeHint = sizeHint

    def paintEvent(self, event):
        painter = QPainter(self)
        down = self.isDown()
        if not self.isEnabled():
            painter.setOpacity(0.5)
        if self._main:
            block(painter, self.rect(), ROSE_DARK if down else ROSE, ROSE_DARK, ROSE_DARK)
        else:
            block(painter, self.rect(), PINK if down else BLUSH, EDGE, PINK)
        ink = QColor("white" if self._main else ROSE)
        if self.hasFocus():
            painter.setPen(ink)
            painter.drawRect(self.rect().adjusted(5, 5, -6, -8))
        painter.setPen(ink)
        painter.setFont(self.font())
        painter.drawText(self.rect().adjusted(0, PX if down else 0, 0, -PX), Qt.AlignCenter, self.text())


class PixelSwitch(QCheckBox):
    def __init__(self, name, on, action):
        super().__init__()
        self.setAccessibleName(name)
        self.setChecked(on)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(42, 24)
        self.toggled.connect(action)

    def hitButton(self, position):
        return self.rect().contains(position)

    def paintEvent(self, event):
        painter = QPainter(self)
        on = self.isChecked()
        block(painter, self.rect(), ROSE if on else BLUSH, ROSE_DARK if on or self.hasFocus() else EDGE)
        painter.fillRect(self.width() - 18 if on else 6, 6, 12, 12, QColor("white" if on else EDGE))


class Label(QLabel):
    """Plain text that wraps, inside long words such as paths if it has to."""

    def __init__(self, text="", color=TEXT, size=BODY, bold=False):
        super().__init__()
        self.setTextFormat(Qt.PlainText)
        self.setFont(mono(size, bold))
        self._color = QColor(color)
        policy = QSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.setText(shown(text))

    def _lines(self, width):
        layout = QTextLayout(self.text(), self.font())
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        layout.setTextOption(option)
        layout.beginLayout()
        height = 0
        while (line := layout.createLine()).isValid():
            line.setLineWidth(max(1, width))
            line.setPosition(QPoint(0, height))
            height += self.fontMetrics().height() + 2
        layout.endLayout()
        return layout, height

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._lines(width)[1]

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.text()) + 2, self.fontMetrics().height() + 2)

    def minimumSizeHint(self):
        return QSize(0, self.fontMetrics().height() + 2)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setPen(self._color)
        layout, _ = self._lines(self.width())
        layout.draw(painter, QPoint(0, 0))


class Line(Label):
    """One line. Text that doesn't fit is shortened in the middle, and shows in full on hover."""

    def __init__(self, text="", color=TEXT, size=BODY, bold=False, tip=None, fixed=False):
        super().__init__(text, color, size, bold)
        self.setSizePolicy(QSizePolicy.Fixed if fixed else QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.setToolTip(plain_tip(tip or text))

    def hasHeightForWidth(self):
        return False

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setPen(self._color)
        painter.setFont(self.font())
        text = self.fontMetrics().elidedText(self.text(), Qt.ElideMiddle, self.width())
        painter.drawText(QRect(0, 0, self.width(), self.height()), Qt.AlignLeft | Qt.AlignVCenter, text)


class Dot(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(10, 18)
        self.color = DIM

    def paintEvent(self, event):
        QPainter(self).fillRect(0, 5, 10, 10, QColor(self.color))


class Picture(QWidget):
    def __init__(self, name, opacity=1.0):
        super().__init__()
        self._picture, self._opacity = picture(name), opacity
        self.setFixedSize(self._picture.size())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setOpacity(self._opacity)
        painter.drawPixmap(0, 0, self._picture)


class MascotScene(QWidget):
    """The mascot over its folder. `lift` moves it up or down."""

    SCALE = 1.5

    def __init__(self):
        super().__init__()
        self._mascot, self._folder = picture("mascot-pixel"), picture("folder")
        self.lift = 0
        self.setFixedHeight(272)

    def paintEvent(self, event):
        painter = QPainter(self)
        for image, top in ((self._folder, 110), (self._mascot, 6 + self.lift)):
            width, height = int(image.width() * self.SCALE), int(image.height() * self.SCALE)
            painter.drawPixmap(QRect((self.width() - width) // 2, top, width, height), image)

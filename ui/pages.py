"""Application screens. Each page reads from the Controller and redraws in refresh()."""
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDoubleSpinBox, QFileDialog, QFrame,
                               QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPlainTextEdit,
                               QProgressBar, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from serial_controller import ArduinoSerialController
from ui.controller import BED_H, BED_W
from ui.i18n import tr
from ui.machine_model import PenBotMachineModelWidget

FONTS = ["Standard", "BoldItalic", "Italic", "Wide", "Condensed"]


def card(heading: str = ""):
    frame = QFrame(objectName="Card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(16, 14, 16, 14)
    layout.setSpacing(10)
    if heading:
        layout.addWidget(QLabel(tr(heading), objectName="Heading"))
    return frame, layout


def button(text: str, action, name: str = "") -> QPushButton:
    widget = QPushButton(tr(text), objectName=name)
    widget.clicked.connect(lambda _=False: action())
    return widget


def row(*widgets) -> QHBoxLayout:
    layout = QHBoxLayout()
    for widget in widgets:
        layout.addWidget(widget)
    return layout


def font_controls():
    size = QSpinBox(minimum=10, maximum=36, value=18, suffix=" mm", toolTip=tr("Font size (mm)"))
    style = QComboBox(toolTip=tr("Font style"))
    style.addItems(FONTS)
    return size, style


class Page(QWidget):
    def __init__(self, controller):
        super().__init__()
        self.c = controller
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(12)

    def refresh(self):
        pass


class StatusStrip(QFrame):
    NAMES = ["Arduino Uno", "Machine", "Current job", "Progress"]

    def __init__(self):
        super().__init__(objectName="Card")
        layout = QHBoxLayout(self)
        self.values = []
        for name in self.NAMES:
            column = QVBoxLayout()
            column.addWidget(QLabel(tr(name), objectName="Muted"))
            self.values.append(QLabel(objectName="Heading"))
            column.addWidget(self.values[-1])
            layout.addLayout(column, 1)

    def refresh(self, c):
        texts = [tr("Connected" if c.connected else "Disconnected"), tr("Ready" if c.ready else "Not ready"),
                 c.title or tr("None"), f"{c.progress}%"]
        for label, text in zip(self.values, texts):
            label.setText(label.fontMetrics().elidedText(text, Qt.ElideRight, 220))


class ModelCard(QWidget):
    def __init__(self, controller):
        super().__init__()
        self.c = controller
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.view = PenBotMachineModelWidget()
        layout.addWidget(self.view)
        self.view.btn_replay.clicked.connect(lambda _=False: controller.replay())

    def refresh(self):
        c = self.c
        self.view.show_state(c.x, c.y, c.pen, c.segments, c.title)
        self.view.btn_replay.setEnabled(bool(c.last) and not c.running)


class ManualPanel(QWidget):
    def __init__(self, controller):
        super().__init__()
        self.c = c = controller
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        frame, layout = card("Manual control")
        outer.addWidget(frame)
        self.step = QComboBox()
        self.step.addItems(["1", "5", "10", "25"])
        self.step.setCurrentText("10")
        layout.addLayout(row(QLabel(tr("Step (mm)")), self.step))
        pad = QWidget()
        pad.setLayoutDirection(Qt.LeftToRight)  # X- is always on the left
        grid = QGridLayout(pad)
        grid.setContentsMargins(0, 0, 0, 0)
        step = lambda: float(self.step.currentText())
        for text, r, col, action in (
                ("▲ Y−", 0, 1, lambda: c.move_to(c.x, c.y - step())),
                ("◄ X−", 1, 0, lambda: c.move_to(c.x - step(), c.y)),
                ("Center", 1, 1, lambda: c.move_to(BED_W / 2, BED_H / 2)),
                ("X+ ►", 1, 2, lambda: c.move_to(c.x + step(), c.y)),
                ("▼ Y+", 2, 1, lambda: c.move_to(c.x, c.y + step()))):
            grid.addWidget(button(text, action), r, col)
        layout.addWidget(pad)
        layout.addLayout(row(button("Pen up", lambda: c.set_pen(False)), button("Pen down", lambda: c.set_pen(True))))
        self.x = QDoubleSpinBox(maximum=BED_W, prefix="X: ")
        self.y = QDoubleSpinBox(maximum=BED_H, prefix="Y: ")
        layout.addLayout(row(self.x, self.y, button("Go", lambda: c.move_to(self.x.value(), self.y.value()))))
        layout.addWidget(button("Home", c.home))
        self.position = QLabel(objectName="Muted", alignment=Qt.AlignCenter)
        layout.addWidget(self.position)
        layout.addStretch()

    def refresh(self):
        self.position.setText(f"X {self.c.x:05.1f}   Y {self.c.y:05.1f} mm")


class Dashboard(Page):
    def __init__(self, c):
        super().__init__(c)
        self.strip, self.model, self.manual = StatusStrip(), ModelCard(c), ManualPanel(c)
        self.body.addWidget(self.strip)
        columns = QHBoxLayout()
        left = QVBoxLayout()
        left.addWidget(self.model, 1)
        frame, layout = card("New job")
        self.text = QLineEdit(placeholderText=tr("Type the text to draw…"))
        self.size, self.style = font_controls()
        self.text.returnPressed.connect(self.run_text)
        layout.addLayout(row(self.text, self.size, self.style, button("Run", self.run_text, "Primary")))
        layout.addLayout(row(button("Upload image", self.upload_image), button("Upload .txt file", self.upload_text)))
        left.addWidget(frame)
        columns.addLayout(left, 3)
        columns.addWidget(self.manual, 1)
        self.body.addLayout(columns, 1)

    def run_text(self, text: str = ""):
        text = text or self.text.text().strip()
        if text:
            self.c.generate(text[:40], "text", text=text, size=self.size.value(), style=self.style.currentText())

    def upload_image(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Upload image"), "", "Images (*.png *.jpg *.jpeg *.bmp)")
        if path:
            self.c.generate(Path(path).name, "image", image=path)

    def upload_text(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Upload .txt file"), "", "Text (*.txt)")
        if path:
            self.run_text(Path(path).read_text(encoding="utf-8", errors="ignore").strip())

    def refresh(self):
        self.strip.refresh(self.c)
        self.model.refresh()
        self.manual.refresh()


class Manual(Page):
    def __init__(self, c):
        super().__init__(c)
        self.model, self.manual = ModelCard(c), ManualPanel(c)
        columns = QHBoxLayout()
        columns.addWidget(self.model, 3)
        columns.addWidget(self.manual, 1)
        self.body.addLayout(columns, 1)

    def refresh(self):
        self.model.refresh()
        self.manual.refresh()


class TextPage(Page):
    def __init__(self, c):
        super().__init__(c)
        frame, layout = card("Text writing")
        self.text = QPlainTextEdit(placeholderText=tr("Type the text to draw…"))
        self.size, self.style = font_controls()
        self.align = QComboBox(toolTip=tr("Alignment"))
        for name in ("Left", "Center", "Right"):
            self.align.addItem(tr(name), name)
        self.align.setCurrentIndex(1)
        layout.addWidget(self.text, 1)
        layout.addLayout(row(self.size, self.style, self.align, button("Run", self.run, "Primary")))
        self.model = ModelCard(c)
        columns = QHBoxLayout()
        columns.addWidget(frame, 2)
        columns.addWidget(self.model, 3)
        self.body.addLayout(columns, 1)

    def refresh(self):
        self.model.refresh()

    def run(self):
        text = self.text.toPlainText().strip()
        if text:
            self.c.generate(text[:40], "text", text=text, size=self.size.value(),
                            style=self.style.currentText(), align=self.align.currentData())


class Canvas(QWidget):
    """A4 drawing surface. Strokes are stored in millimetres."""

    def __init__(self, strokes: list):
        super().__init__()
        self.strokes, self.tool, self._start = strokes, "Freehand", None
        self.setMinimumSize(300, 424)
        self.setCursor(Qt.CrossCursor)

    def _sheet(self):
        scale = min(self.width() / BED_W, self.height() / BED_H)
        return scale, (self.width() - BED_W * scale) / 2

    def _mm(self, position):
        scale, left = self._sheet()
        return (max(0.0, min(BED_W, (position.x() - left) / scale)),
                max(0.0, min(BED_H, position.y() / scale)))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._start = self._mm(event.position())
            self.strokes.append([self._start])

    def mouseMoveEvent(self, event):
        if self._start is None:
            return
        end = self._mm(event.position())
        (x0, y0), (x1, y1) = self._start, end
        if self.tool == "Freehand":
            self.strokes[-1].append(end)
        elif self.tool == "Line":
            self.strokes[-1] = [self._start, end]
        elif self.tool == "Rectangle":
            self.strokes[-1] = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
        else:
            path = QPainterPath()
            path.addEllipse(QRectF(QPointF(x0, y0), QPointF(x1, y1)).normalized())
            self.strokes[-1] = [(p.x(), p.y()) for p in (path.pointAtPercent(i / 60) for i in range(61))]
        self.update()

    def mouseReleaseEvent(self, event):
        if self._start is not None and len(self.strokes[-1]) < 2:
            self.strokes.pop()
        self._start = None

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        scale, left = self._sheet()
        painter.setPen(QPen(QColor("#8B98A6"), 1))
        painter.setBrush(QColor("white"))
        painter.drawRect(QRectF(left, 0.5, BED_W * scale - 1, BED_H * scale - 1))
        painter.setPen(QPen(QColor("#1457D9"), 2))
        for stroke in self.strokes:
            painter.drawPolyline([QPointF(left + x * scale, y * scale) for x, y in stroke])

    def points(self) -> list:
        return [(x, y, i > 0) for stroke in self.strokes for i, (x, y) in enumerate(stroke)]


class Drawing(Page):
    def __init__(self, c, strokes):
        super().__init__(c)
        frame, layout = card("Drawing area")
        self.canvas = Canvas(strokes)
        tools = QHBoxLayout()
        for name in ("Freehand", "Line", "Rectangle", "Ellipse"):
            choice = button(name, lambda n=name: setattr(self.canvas, "tool", n))
            choice.setCheckable(True)
            choice.setAutoExclusive(True)
            choice.setChecked(name == "Freehand")
            tools.addWidget(choice)
        tools.addStretch()
        for name, action in (("Undo", self.undo), ("Clear", self.clear), ("Upload image", self.upload)):
            tools.addWidget(button(name, action))
        tools.addWidget(button("Run", lambda: c.start(tr("Drawing area"), self.canvas.points()), "Primary"))
        layout.addLayout(tools)
        self.model = ModelCard(c)
        columns = QHBoxLayout()
        columns.addWidget(self.canvas, 2)
        columns.addWidget(self.model, 3)
        layout.addLayout(columns, 1)
        self.body.addWidget(frame, 1)

    def refresh(self):
        self.model.refresh()

    def undo(self):
        if self.canvas.strokes:
            self.canvas.strokes.pop()
        self.canvas.update()

    def clear(self):
        self.canvas.strokes.clear()
        self.canvas.update()

    def upload(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Upload image"), "", "Images (*.png *.jpg *.jpeg *.bmp)")
        if path:
            self.c.generate(Path(path).name, "image", image=path)


class Jobs(Page):
    def __init__(self, c):
        super().__init__(c)
        self.strip, self.model = StatusStrip(), ModelCard(c)
        frame, layout = card("Run jobs")
        self.bar = QProgressBar()
        self.pause = button("Pause", c.toggle_pause, "Primary")
        self.stop = button("Stop", c.stop)
        self.again = button("Run again", lambda: c.last and c.start(*c.last))
        layout.addWidget(self.bar)
        layout.addLayout(row(self.pause, self.stop, self.again))
        for widget in (self.strip, frame):
            self.body.addWidget(widget)
        self.body.addWidget(self.model, 1)

    def refresh(self):
        self.strip.refresh(self.c)
        self.model.refresh()
        self.bar.setValue(self.c.progress)
        self.pause.setText(tr("Resume" if self.c.paused else "Pause"))
        self.pause.setEnabled(self.c.running)
        self.stop.setEnabled(self.c.running)
        self.again.setEnabled(bool(self.c.last) and not self.c.running)


class History(Page):
    def __init__(self, c):
        super().__init__(c)
        frame, layout = card("Job history")
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([tr(n) for n in ("Time", "Job", "Status", "Points")])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        layout.addWidget(self.table, 1)
        layout.addLayout(row(button("Run again", self.run, "Primary"), button("Delete history", self.clear)))
        self.model = ModelCard(c)
        columns = QHBoxLayout()
        columns.addWidget(frame, 2)
        columns.addWidget(self.model, 3)
        self.body.addLayout(columns, 1)
        self._shown = None

    def run(self):
        index = self.table.currentRow()
        if 0 <= index < len(self.c.history):
            item = self.c.history[index]
            self.c.start(item["title"], item["points"])

    def clear(self):
        self.c.history.clear()
        self.c.save_history()
        self.c.changed.emit()

    def refresh(self):
        self.model.refresh()
        key = (len(self.c.history), id(self.c.history[0]) if self.c.history else 0)
        if key == self._shown:
            return
        self._shown = key
        self.table.setRowCount(len(self.c.history))
        for r, item in enumerate(self.c.history):
            values = (item["time"], item["title"], tr(item["status"]), str(len(item["points"])))
            for col, value in enumerate(values):
                self.table.setItem(r, col, QTableWidgetItem(value))


class SettingsPage(Page):
    def __init__(self, c):
        super().__init__(c)
        frame, layout = card("Settings")
        self.port = QComboBox()
        self.port.addItem(tr("Automatic"), "")
        for name in ArduinoSerialController.list_ports():
            self.port.addItem(name, name)
        self.port.setCurrentIndex(max(0, self.port.findData(c.settings.value("port", ""))))
        self.baud = QComboBox()
        self.baud.addItems(["9600", "57600", "115200", "250000"])
        self.baud.setCurrentText(str(c.settings.value("baud", 115200)))
        self.matlab = QLineEdit(c.settings.value("matlab", "matlab"))
        for name, widget in (("Serial port", self.port), ("Baud rate", self.baud), ("MATLAB command", self.matlab)):
            layout.addWidget(QLabel(tr(name)))
            layout.addWidget(widget)
        layout.addWidget(button("Save", self.save, "Primary"))
        self.body.addWidget(frame)
        self.body.addStretch()

    def save(self):
        for key, value in (("port", self.port.currentData()), ("baud", self.baud.currentText()),
                           ("matlab", self.matlab.text().strip() or "matlab")):
            self.c.settings.setValue(key, value)
        self.c.message.emit("Saved.")


class About(Page):
    def __init__(self, c):
        super().__init__(c)
        frame, layout = card("About")
        text = QLabel(tr("A4 pen plotter controller by The Outliers. Built with Python, PySide6, MATLAB and Arduino Uno."))
        text.setWordWrap(True)
        layout.addWidget(text)
        self.body.addWidget(frame)
        self.body.addStretch()

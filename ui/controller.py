"""Application state: machine position, job execution, Arduino link and history."""
import json
import threading
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, QStandardPaths, QTimer, Signal

from matlab_bridge import MatlabBridge
from serial_controller import ArduinoSerialController

Point = tuple[float, float, bool]
BED_W, BED_H = 210.0, 297.0


class Controller(QObject):
    changed = Signal()
    message = Signal(str)
    _done = Signal(object, object)  # callback, result: delivers thread results to the GUI thread

    def __init__(self):
        super().__init__()
        self.settings = QSettings("The Outliers", "PenBot")
        self.serial = ArduinoSerialController()
        self.x = self.y = 0.0
        self.pen = False
        self.simulation = True
        self.busy = ""  # "", "connecting", "generating"
        self.title, self.points, self.index = "", [], 0
        self.running = self.paused = self._sending = False
        self.segments = []
        self.last = None  # (title, points) of the latest drawing, for replay
        self._done.connect(lambda callback, result: callback(result))
        self.timer = QTimer(self, interval=20)
        self.timer.timeout.connect(self._tick)
        folder = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
        self.history_file = folder / "history.json"
        try:
            self.history = json.loads(self.history_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.history = []

    # ---- state ----
    @property
    def connected(self) -> bool:
        return self.serial.is_connected

    @property
    def ready(self) -> bool:
        return self.connected or self.simulation

    @property
    def progress(self) -> int:
        return round(100 * self.index / len(self.points)) if self.points else 0

    def _background(self, work, callback):
        def run():
            try:
                result = work()
            except Exception as exc:  # reported to the user by the callback
                result = (False, str(exc))
            self._done.emit(callback, result)
        threading.Thread(target=run, daemon=True).start()

    def _can_move(self) -> bool:
        if self.running or self._sending:
            self.message.emit("A job is already running.")
        elif not self.ready:
            self.message.emit("Connect the Arduino or turn simulation on.")
        else:
            return True
        return False

    # ---- connection ----
    def toggle_connection(self):
        if self.connected:
            self.stop()
            self.serial.disconnect()
            self.changed.emit()
            return
        self.busy = "connecting"
        self.serial.baudrate = int(self.settings.value("baud", 115200))
        port = self.settings.value("port", "") or None

        def finished(result):
            self.busy = ""
            if not result[0]:
                self.message.emit("Could not connect. Check the port in Settings.")
            self.changed.emit()

        self.changed.emit()
        self._background(lambda: self.serial.connect(port), finished)

    # ---- manual control ----
    def move_to(self, x: float, y: float):
        if self._can_move():
            self.start("Manual move", [(max(0, min(BED_W, x)), max(0, min(BED_H, y)), self.pen)], record=False)

    def set_pen(self, down: bool):
        if not self._can_move():
            return
        self.pen = down
        if self.connected:
            self._background(lambda: self.serial.set_pen(down), self._check_reply)
        self.changed.emit()

    def home(self):
        if not self._can_move():
            return
        self.x = self.y = 0.0
        self.pen = False
        if self.connected:
            self._background(self.serial.home, self._check_reply)
        self.changed.emit()

    def _check_reply(self, result):
        if not result[0]:
            self.message.emit("The Arduino did not respond.")

    # ---- jobs ----
    def generate(self, title: str, mode: str, text="", image="", size=18.0, style="Standard", align="Center"):
        if self.busy or not self._can_move():
            return
        self.busy = "generating"
        bridge = MatlabBridge(matlab_exe=self.settings.value("matlab", "matlab"))

        def finished(result):
            self.busy = ""
            if result[0] and result[1]:
                self.start(title, aligned(result[1], align) if mode == "text" else result[1])
            else:
                self.message.emit("Path generation failed. Check MATLAB and the input.")
            self.changed.emit()

        self.message.emit("Generating path…")
        self.changed.emit()
        self._background(lambda: bridge.generate_matrix_and_wait(
            mode=mode, text=text, image_path=image, font_size=size, font_style=style), finished)

    def start(self, title: str, points: list, record=True):
        if not points or not self._can_move():
            return
        points = [tuple(p) for p in points]
        self._record, self._source = record, points
        if record:
            self.title, self.last, self.segments = title, (title, points), []
        # on screen, split long moves so that every shape is seen being drawn
        self.points = points if self.connected else densify(points, (self.x, self.y))
        self.index = 0
        self.running, self.paused = True, False
        self.timer.start()
        if record:
            self.message.emit("Job started.")
        self.changed.emit()

    def replay(self):
        """Draw the latest job again without adding a history entry."""
        if self.last and self._can_move():
            self.segments = []
            self.title = self.last[0]
            self.start(*self.last, record=False)

    def _tick(self):
        if self.paused or self._sending:
            return
        if self.index >= len(self.points):
            self._finish("Finished")
            return
        x, y, pen = self.points[self.index]
        if not self.connected:
            self._arrived((True, ""))
            return
        self._sending = True
        self._background(lambda: self.serial.send_command(f"P {x:.2f} {y:.2f} {int(pen)}"), self._arrived)

    def _arrived(self, result):
        self._sending = False
        if not self.running:
            return
        if not result[0]:
            self.message.emit("The Arduino did not respond.")
            self._finish("Stopped")
            return
        x, y, pen = self.points[self.index]
        if pen:
            self.segments.append(((self.x, self.y), (x, y), True))
        self.x, self.y, self.pen = x, y, pen
        self.index += 1
        self.changed.emit()

    def toggle_pause(self):
        if self.running:
            self.paused = not self.paused
            self.changed.emit()

    def stop(self):
        if self.running:
            self._finish("Stopped")

    def emergency_stop(self):
        if self.connected:
            self._background(self.serial.emergency_stop, self._check_reply)
        self.stop()
        self.pen = False
        self.changed.emit()

    def _finish(self, status: str):
        self.running = self.paused = False
        self.timer.stop()
        self.pen = False
        if self.connected and status == "Finished":
            self._background(lambda: self.serial.set_pen(False), self._check_reply)
        if self._record:
            self.history.insert(0, {"time": f"{datetime.now():%Y-%m-%d %H:%M}", "title": self.title,
                                    "status": status, "points": self._source})
            del self.history[50:]
            self.save_history()
            self.message.emit("Job finished." if status == "Finished" else "Job stopped.")
        self.changed.emit()

    def save_history(self):
        self.history_file.parent.mkdir(parents=True, exist_ok=True)
        self.history_file.write_text(json.dumps(self.history), encoding="utf-8")


def densify(points: list, origin: tuple, ticks: int = 500) -> list:
    """Interpolate a path so that drawing it takes roughly the same time (about 10 s) at most."""
    path = [origin] + [p[:2] for p in points]
    length = sum(((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 for a, b in zip(path, path[1:]))
    step = max(3.0, length / ticks)
    result, (px, py) = [], origin
    for x, y, pen in points:
        count = max(1, int(((x - px) ** 2 + (y - py) ** 2) ** 0.5 // step))
        result += [(px + (x - px) * i / count, py + (y - py) * i / count, pen) for i in range(1, count + 1)]
        px, py = x, y
    return result


def aligned(points: list, align: str) -> list:
    """Shift a path horizontally to the left, centre or right of the bed (10 mm margin)."""
    low, high = min(p[0] for p in points), max(p[0] for p in points)
    target = {"Left": 10, "Right": BED_W - 10 - (high - low)}.get(align, (BED_W - (high - low)) / 2)
    return [(x + target - low, y, pen) for x, y, pen in points]

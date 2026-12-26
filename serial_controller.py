from __future__ import annotations

import threading
import time
from typing import Callable

try:
    import serial
    from serial.tools import list_ports
except ImportError:  # pragma: no cover
    serial = None
    list_ports = None


class ArduinoSerialController:
    """Handles COM port connection, manual commands, and wait-for-ok path streaming."""

    def __init__(self, baudrate: int = 115200, timeout_sec: float = 8.0):
        self.baudrate = baudrate
        self.timeout_sec = timeout_sec
        self._ser = None
        self._io_lock = threading.Lock()
        self._cancel_event = threading.Event()
        self._stream_thread: threading.Thread | None = None

    @staticmethod
    def list_ports() -> list[str]:
        if list_ports is None:
            return []
        return [p.device for p in list_ports.comports()]

    @property
    def is_connected(self) -> bool:
        return bool(self._ser is not None and getattr(self._ser, "is_open", False))

    def connect(self, port: str | None = None) -> tuple[bool, str]:
        if serial is None:
            return False, "حزمة pyserial غير مثبتة (نفّذ: pip install pyserial)."

        target_port = port
        if not target_port:
            ports = self.list_ports()
            if not ports:
                return False, "لم يتم العثور على أي منفذ COM."
            target_port = ports[0]

        try:
            self._ser = serial.Serial(target_port, self.baudrate, timeout=self.timeout_sec)
            # انتظار إعادة تشغيل Arduino Uno التلقائية عند فتح المنفذ
            time.sleep(1.8)
            with self._io_lock:
                self._ser.reset_input_buffer()
                self._ser.write(b"CLEAR_STOP\n")
                self._ser.flush()
                self._read_ack(timeout=2.0)
            return True, f"متصل بـ Arduino Uno على {target_port}"
        except Exception as exc:
            self._ser = None
            return False, f"تعذر الاتصال بـ {target_port}: {exc}"

    def disconnect(self) -> None:
        self.stop_streaming()
        with self._io_lock:
            if self._ser is not None:
                try:
                    self._ser.close()
                except Exception:
                    pass
                self._ser = None

    def _read_ack(self, timeout: float | None = None) -> tuple[bool, str]:
        if not self.is_connected:
            return False, "غير متصل"
        deadline = time.monotonic() + (self.timeout_sec if timeout is None else timeout)
        while time.monotonic() < deadline:
            try:
                raw = self._ser.readline()
            except Exception as exc:
                return False, f"خطأ قراءة: {exc}"
            if not raw:
                continue
            line = raw.decode("utf-8", errors="ignore").strip()
            if not line:
                continue
            low = line.lower()
            if low.startswith("ok") or low == "ready":
                return True, line
            if low.startswith("err"):
                return False, line
        return False, "انتهت مهلة انتظار ok من الأردوينو"

    def send_command(self, cmd: str, wait_ack: bool = True) -> tuple[bool, str]:
        if not self.is_connected:
            return False, "Arduino Uno غير متصل"
        payload = (cmd.strip() + "\n").encode("utf-8")
        with self._io_lock:
            try:
                self._ser.write(payload)
                self._ser.flush()
                if not wait_ack:
                    return True, "تم الإرسال"
                return self._read_ack()
            except Exception as exc:
                return False, f"فشل الإرسال: {exc}"

    def move_to(self, x: float, y: float) -> tuple[bool, str]:
        return self.send_command(f"G1 X{x:.2f} Y{y:.2f}")

    def set_pen(self, down: bool) -> tuple[bool, str]:
        return self.send_command("PEN:1" if down else "PEN:0")

    def home(self) -> tuple[bool, str]:
        return self.send_command("HOME")

    def emergency_stop(self) -> tuple[bool, str]:
        self._cancel_event.set()
        return self.send_command("STOP", wait_ack=False)

    def stop_streaming(self) -> None:
        self._cancel_event.set()
        if self._stream_thread and self._stream_thread.is_alive():
            self._stream_thread.join(timeout=1.5)

    def stream_points_async(
        self,
        points: list[tuple[float, float, bool]],
        on_progress: Callable[[int, int, str], None] | None = None,
        on_done: Callable[[bool, str], None] | None = None,
    ) -> None:
        if not self.is_connected:
            if on_done:
                on_done(False, "Arduino Uno غير متصل")
            return

        self.stop_streaming()
        self._cancel_event.clear()

        def _worker() -> None:
            self.send_command("CLEAR_STOP")
            total = len(points)
            for idx, (x, y, pen_down) in enumerate(points, start=1):
                if self._cancel_event.is_set():
                    if on_done:
                        on_done(False, "تم إيقاف البث إلى Arduino Uno.")
                    return
                pen_int = 1 if pen_down else 0
                ok, resp = self.send_command(f"P {x:.2f} {y:.2f} {pen_int}")
                if on_progress:
                    on_progress(idx, total, resp)
                if not ok:
                    if on_done:
                        on_done(False, f"توقف عند النقطة {idx}/{total}: {resp}")
                    return
            self.send_command("PEN:0")
            if on_done:
                on_done(True, f"اكتمل إرسال {total} نقطة إلى Arduino Uno.")

        self._stream_thread = threading.Thread(target=_worker, daemon=True)
        self._stream_thread.start()

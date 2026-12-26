"""
مجسم ثلاثي الأبعاد (3D) متكامل لماكينة PenBot مع تحكم كامل في شكل العرض والزاوية والتكبير،
وضمان عدم قص أو تآكل أي حواف من المجسم وإبعاد المحور تلقائياً بعد الانتهاء لكشف الكتابة.
"""

import math
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
                           QPolygonF)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
)

from ui.i18n import tr


OVERLAY_STYLE = """
QLabel, QSlider { background: transparent; }
QLabel { color: #3B4A59; font-size: 11px; font-weight: 600; }
QLabel#ModelTitle { color: #0E1A25; font-size: 13px; font-weight: 700; }
QLabel#Telemetry { background: #14222F; color: #FFFFFF; border-radius: 8px; padding: 6px 12px;
                   font-family: Consolas, monospace; }
QPushButton { background: #FFFFFF; border: 1px solid #CBD3DC; border-radius: 7px; padding: 5px 11px;
              font-size: 12px; }
QPushButton:hover { border-color: #1457D9; color: #1457D9; }
QPushButton:disabled { color: #9BA8AB; }
"""

# Materials: (base colour, specular strength)
ANODIZED = ("#2A2F35", 0.30)
GROOVE = ("#101316", 0.05)
STEEL = ("#B9C1C8", 0.75)
ALUMINIUM = ("#D5DADF", 0.55)
BELT = ("#17191C", 0.12)
PRINTED = ("#1C2025", 0.18)
GREEN_PART = ("#1FA463", 0.35)
VACUUM = ("#2F8F68", 0.45)
ACRYLIC = ("#CFE5DD", 0.60)
COIL = ("#24479A", 0.50)
ORANGE = ("#E8702A", 0.35)
WHITE = ("#EEF0F2", 0.25)

_LIGHT = (-0.45, 0.35, 0.82)  # world direction towards the key light


def _shade(material, normal, view) -> QColor:
    """Lambert diffuse plus a soft Blinn highlight."""
    base, gloss = QColor(material[0]), material[1]
    ln = math.sqrt(sum(c * c for c in _LIGHT))
    light = [c / ln for c in _LIGHT]
    diffuse = max(0.0, sum(n * l for n, l in zip(normal, light)))
    half = [l + v for l, v in zip(light, view)]
    hn = math.sqrt(sum(c * c for c in half)) or 1.0
    spec = max(0.0, sum(n * c / hn for n, c in zip(normal, half))) ** 24 * gloss
    k = 0.52 + 0.62 * diffuse
    return QColor(*(min(255, int(c * k + 190 * spec))
                    for c in (base.red(), base.green(), base.blue())))


class _Camera:
    """Orbit camera with mild perspective. World: x right, y towards the viewer, z up."""

    DISTANCE = 1300.0

    def __init__(self, yaw_deg, pitch_deg, cx, cy):
        yaw, pitch = math.radians(yaw_deg), math.radians(pitch_deg)
        self.cos_y, self.sin_y = math.cos(yaw), math.sin(yaw)
        self.cos_p, self.sin_p = math.cos(pitch), math.sin(pitch)
        self.cx, self.cy = cx, cy
        self.scale, self.ox, self.oy = 1.0, 0.0, 0.0
        d = self.DISTANCE * self.cos_p
        self.eye = (cx + d * self.sin_y, cy + d * self.cos_y, self.DISTANCE * self.sin_p)

    def project(self, x, y, z):
        """Return (screen x, screen y, depth); a larger depth is nearer."""
        dx, dy = x - self.cx, y - self.cy
        rx = dx * self.cos_y - dy * self.sin_y
        ry = dx * self.sin_y + dy * self.cos_y
        depth = ry * self.cos_p + z * self.sin_p
        k = self.DISTANCE / (self.DISTANCE - depth) * self.scale
        return (self.ox + rx * k, self.oy + (ry * self.sin_p - z * self.cos_p) * k, depth)

    def point(self, x, y, z) -> QPointF:
        u, v, _ = self.project(x, y, z)
        return QPointF(u, v)


class _Mesh:
    """Collects shaded, back-face-culled polygons for depth sorting."""

    def __init__(self, camera):
        self.cam = camera
        self.faces = []  # (depth, polygon, colour)

    def face(self, pts, normal, material, bias=0.0):
        n = len(pts)
        centre = [sum(p[i] for p in pts) / n for i in range(3)]
        view = [e - c for e, c in zip(self.cam.eye, centre)]
        length = math.sqrt(sum(c * c for c in view))
        view = [c / length for c in view]
        if sum(a * b for a, b in zip(normal, view)) <= 0:
            return
        projected = [self.cam.project(*p) for p in pts]
        self.faces.append((sum(p[2] for p in projected) / n + bias,
                           QPolygonF([QPointF(p[0], p[1]) for p in projected]),
                           _shade(material, normal, view)))

    def box(self, x0, y0, z0, x1, y1, z1, material, bias=0.0, step=22.0):
        """Axis-aligned box. Long faces are tiled so that depth sorting stays correct."""
        def cuts(a, b):
            n = max(1, math.ceil((b - a) / step))
            return [a + (b - a) * i / n for i in range(n + 1)]

        xs, ys, zs = cuts(x0, x1), cuts(y0, y1), cuts(z0, z1)
        for a, b in zip(xs, xs[1:]):
            for c, d in zip(ys, ys[1:]):
                self.face([(a, c, z1), (b, c, z1), (b, d, z1), (a, d, z1)], (0, 0, 1), material, bias)
            for c, d in zip(zs, zs[1:]):
                self.face([(a, y1, c), (b, y1, c), (b, y1, d), (a, y1, d)], (0, 1, 0), material, bias)
                self.face([(a, y0, c), (b, y0, c), (b, y0, d), (a, y0, d)], (0, -1, 0), material, bias)
        for a, b in zip(ys, ys[1:]):
            for c, d in zip(zs, zs[1:]):
                self.face([(x1, a, c), (x1, b, c), (x1, b, d), (x1, a, d)], (1, 0, 0), material, bias)
                self.face([(x0, a, c), (x0, b, c), (x0, b, d), (x0, a, d)], (-1, 0, 0), material, bias)

    def cylinder(self, x, y, z0, z1, r, material, bias=0.0, sides=18):
        ring = [(x + r * math.cos(2 * math.pi * i / sides), y + r * math.sin(2 * math.pi * i / sides))
                for i in range(sides)]
        for i in range(sides):
            (ax, ay), (bx, by) = ring[i], ring[(i + 1) % sides]
            a = 2 * math.pi * (i + 0.5) / sides
            self.face([(ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1)],
                      (math.cos(a), math.sin(a), 0), material, bias)
        self.face([(px, py, z1) for px, py in ring], (0, 0, 1), material, bias)

    def screw(self, x, y, z, r=1.8, bias=1.5):
        self.cylinder(x, y, z, z + 1.0, r, STEEL, bias, 8)
        self.cylinder(x, y, z + 1.0, z + 1.2, r * 0.45, GROOVE, bias + 0.3, 6)


class PenBotMachineModelWidget(QFrame):
    """ودجت 3D يعرض الماكينة كاملة مع تحكم في زاوية العرض والتكبير وحركة المحاور."""

    BED_W_MM = 210.0
    BED_H_MM = 297.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.setMinimumHeight(340)

        self._anim_x_mm = 0.0
        self._anim_y_mm = 0.0
        self.pen_down = False
        self.active_job_title = ""

        self._is_connected = False
        self._edu_sim_active = True
        self._path_points: list[tuple[float, float, bool]] = []
        self._drawn_segments: list[tuple[tuple[float, float], tuple[float, float], bool]] = []
        self._step_index = 0

        self._yaw_deg = -30.0
        self._pitch_deg = 40.0
        self._zoom = 1.0
        self._drag_last_pos: QPointF | None = None


        self._static_key = None
        self._background: QPixmap | None = None
        self._static_faces: list = []

        self._build_overlay_controls()
        self.setStyleSheet(OVERLAY_STYLE)

    def _build_overlay_controls(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)

        top_bar = QHBoxLayout()
        top_bar.setSpacing(6)

        self.lbl_model_title = QLabel(tr("PenBot model"))
        self.lbl_model_title.setObjectName("ModelTitle")

        self.btn_view_3d = QPushButton(tr("3D view"))
        self.btn_view_3d.clicked.connect(lambda: self.set_camera_preset("3d"))

        self.btn_view_top = QPushButton(tr("Top"))
        self.btn_view_top.clicked.connect(lambda: self.set_camera_preset("top"))

        self.btn_view_front = QPushButton(tr("Front"))
        self.btn_view_front.clicked.connect(lambda: self.set_camera_preset("front"))

        self.btn_reset_view = QPushButton(tr("Reset view"))
        self.btn_reset_view.clicked.connect(lambda: self.set_camera_preset("reset"))

        top_bar.addWidget(self.lbl_model_title)
        top_bar.addWidget(self.btn_view_3d)
        top_bar.addWidget(self.btn_view_top)
        top_bar.addWidget(self.btn_view_front)
        top_bar.addWidget(self.btn_reset_view)
        top_bar.addStretch()
        layout.addLayout(top_bar)

        cam_bar = QHBoxLayout()
        cam_bar.setSpacing(8)

        lbl_yaw = QLabel(tr("Rotate"))
        self.slider_yaw = QSlider(Qt.Horizontal)
        self.slider_yaw.setRange(-180, 180)
        self.slider_yaw.setValue(int(self._yaw_deg))
        self.slider_yaw.setMaximumWidth(110)
        self.slider_yaw.valueChanged.connect(self._on_yaw_slider)

        lbl_zoom = QLabel(tr("Zoom"))
        self.slider_zoom = QSlider(Qt.Horizontal)
        self.slider_zoom.setRange(70, 130)
        self.slider_zoom.setValue(100)
        self.slider_zoom.setMaximumWidth(95)
        self.slider_zoom.valueChanged.connect(self._on_zoom_slider)

        cam_bar.addWidget(lbl_yaw)
        cam_bar.addWidget(self.slider_yaw)
        cam_bar.addWidget(lbl_zoom)
        cam_bar.addWidget(self.slider_zoom)
        cam_bar.addStretch()
        layout.addLayout(cam_bar)

        layout.addStretch()

        bottom_bar = QHBoxLayout()
        self.lbl_telemetry = QLabel("X: 000.0 mm | Y: 000.0 mm | القلم: مرفوع")
        self.lbl_telemetry.setObjectName("Telemetry")

        self.btn_replay = QPushButton(tr("Replay drawing"))
        self.btn_replay.setEnabled(False)

        bottom_bar.addWidget(self.lbl_telemetry)
        bottom_bar.addStretch()
        bottom_bar.addWidget(self.btn_replay)
        layout.addLayout(bottom_bar)

    def set_camera_preset(self, preset: str):
        if preset in ("3d", "reset"):
            self._yaw_deg = -30.0
            self._pitch_deg = 40.0
            self._zoom = 1.0
        elif preset == "top":
            self._yaw_deg = 0.0
            self._pitch_deg = 89.0
            self._zoom = 1.0
        elif preset == "front":
            self._yaw_deg = 0.0
            self._pitch_deg = 22.0
            self._zoom = 1.0

        self.slider_yaw.blockSignals(True)
        self.slider_zoom.blockSignals(True)
        self.slider_yaw.setValue(int(self._yaw_deg))
        self.slider_zoom.setValue(int(self._zoom * 100))
        self.slider_yaw.blockSignals(False)
        self.slider_zoom.blockSignals(False)
        self.update()

    def _on_yaw_slider(self, val: int):
        self._yaw_deg = float(val)
        self.update()

    def _on_zoom_slider(self, val: int):
        self._zoom = max(0.7, min(1.3, val / 100.0))
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_last_pos = event.position()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_last_pos is not None and (event.buttons() & Qt.LeftButton):
            delta = event.position() - self._drag_last_pos
            self._drag_last_pos = event.position()

            new_yaw = self._yaw_deg + delta.x() * 0.5
            while new_yaw > 180.0:
                new_yaw -= 360.0
            while new_yaw < -180.0:
                new_yaw += 360.0

            self._yaw_deg = new_yaw
            self._pitch_deg = max(18.0, min(89.0, self._pitch_deg + delta.y() * 0.35))

            self.slider_yaw.blockSignals(True)
            self.slider_yaw.setValue(int(self._yaw_deg))
            self.slider_yaw.blockSignals(False)
            self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_last_pos = None
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        delta_y = event.angleDelta().y()
        if delta_y != 0:
            factor = 1.08 if delta_y > 0 else 0.92
            self._zoom = max(0.7, min(1.3, self._zoom * factor))
            self.slider_zoom.blockSignals(True)
            self.slider_zoom.setValue(int(round(self._zoom * 100)))
            self.slider_zoom.blockSignals(False)
            self.update()
        super().wheelEvent(event)

    def show_state(self, x: float, y: float, pen: bool, segments: list, title: str):
        """Draw the machine at the position held by the controller."""
        self._anim_x_mm, self._anim_y_mm, self.pen_down = x, y, pen
        self._drawn_segments = segments
        self.active_job_title = title
        self.lbl_telemetry.setText(f"X {x:05.1f}   Y {y:05.1f} mm   {tr('Pen down' if pen else 'Pen up')}")
        self.update()

    # ---- geometry ----
    # Frame layout around the A4 sheet (mm). Side extrusions run along Y.
    LEFT, RIGHT = -46.0, 256.0
    BACK, FRONT = -52.0, 349.0

    def _side_x(self):
        return (self.LEFT + 10.0, self.RIGHT - 10.0)

    def _build_static(self, mesh: _Mesh):
        left, right, back, front = self.LEFT, self.RIGHT, self.BACK, self.FRONT

        # Front and rear cross extrusions.
        for y in (back + 2.0, front - 20.0):
            mesh.box(left + 20, y, 0, right - 20, y + 18, 18, ANODIZED)
            mesh.box(left + 20, y + 7.5, 18, right - 20, y + 10.5, 18.2, GROOVE, 1.0)

        # Side extrusions, linear rails and belts.
        for x in self._side_x():
            mesh.box(x - 10, back + 18, 0, x + 10, front - 18, 22, ANODIZED)
            for gx in (x - 6.5, x + 6.5):
                mesh.box(gx - 1.2, back + 20, 22, gx + 1.2, front - 20, 22.2, GROOVE, 1.0)
            mesh.box(x - 4.5, back + 24, 22, x + 4.5, front - 24, 28, STEEL, 1.0)
            for i in range(11):
                mesh.screw(x, back + 40 + i * (front - back - 80) / 10, 28, 2.0, 2.0)
            for y in (back + 26, front - 32):
                mesh.box(x - 5.5, y, 28, x + 5.5, y + 6, 34, ORANGE, 2.0)
        for cx in (left + 9, right - 9):
            for x, z in ((cx - 9.5, 36), (cx + 9.5, 29)):
                mesh.box(x - 1, back + 10, z, x + 1, front - 10, z + 5, BELT, 4.0)

        # Corner blocks, idler pulleys and feet.
        for cx in (left + 9, right - 9):
            for cy in (back + 10, front - 10):
                mesh.box(cx - 13, cy - 13, -5, cx + 13, cy + 13, 25, PRINTED)
                mesh.cylinder(cx, cy, 25, 28, 4.5, STEEL, 1.0)
                for z in (28, 35):
                    mesh.cylinder(cx, cy, z, z + 1.5, 10.5, STEEL, 2.0)
                    mesh.cylinder(cx, cy, z + 1.5, z + 5.5, 8.5, BELT, 2.2)
                mesh.cylinder(cx, cy, 41.5, 43, 10.5, STEEL, 3.0)
                mesh.screw(cx, cy, 43, 3.6, 4.0)

        # Stepper motors under the rear corners.
        for cx in (left + 9, right - 9):
            mesh.box(cx - 17, back - 30, -5, cx + 17, back - 3, 24, ("#34393F", 0.5))
            mesh.box(cx - 17.5, back - 30, 4, cx + 17.5, back - 3, 15, ("#15171A", 0.3), 0.5)

        # Electronics enclosure.
        mesh.box(right + 6, 200, -5, right + 44, 268, 19, WHITE)
        mesh.box(right + 14, 212, 19, right + 36, 214, 19.3, GROOVE, 1.0)
        mesh.box(right + 14, 218, 19, right + 36, 220, 19.3, GROOVE, 1.0)
        mesh.cylinder(right + 35, 256, 19, 21, 2.8, ("#35D07F", 0.9), 1.0, 10)

    def _build_moving(self, mesh: _Mesh, x: float, y: float):
        left, right = self.LEFT, self.RIGHT
        lx, rx = self._side_x()
        gy = y - 24.0  # the gantry sits behind the pen

        for sx in (lx, rx):
            mesh.box(sx - 9, gy - 17, 28.5, sx + 9, gy + 17, 36, STEEL, 3.0)
            mesh.box(sx - 12, gy - 15, 36, sx + 12, gy + 15, 40, ALUMINIUM, 4.0)
            for dx in (-7, 7):
                for dy in (-9, 9):
                    mesh.screw(sx + dx, gy + dy, 40, 2.0, 7.0)

        # Gantry beam with its rail on the front face.
        mesh.box(left + 12, gy - 9, 40, right - 12, gy + 7, 58, ANODIZED, 4.0, 18.0)
        mesh.box(left + 14, gy - 2, 58, right - 14, gy + 0.5, 58.2, GROOVE, 9.0, 18.0)
        mesh.box(left + 16, gy + 7, 45, right - 16, gy + 11, 53, STEEL, 5.0, 18.0)
        for ex in (left + 8, right - 12):
            mesh.box(ex, gy - 12, 40, ex + 4, gy + 12, 62, ALUMINIUM, 5.0)
        for dy, z in ((-11.5, 49), (-8.0, 58.5)):
            mesh.box(left + 12, gy + dy, z, right - 12, gy + dy + 1.2, z + 4, BELT, 8.0, 18.0)

        # Carriage and machined pen mount.
        mesh.box(x - 15, gy + 11, 40, x + 15, gy + 16, 62, STEEL, 7.0)
        mesh.box(x - 17, gy + 16, 36, x + 17, gy + 20, 70, ALUMINIUM, 9.0)
        for dx in (-12, 12):
            for z in (42, 63):
                mesh.box(x + dx - 2, gy + 20, z - 2, x + dx + 2, gy + 20.4, z + 2, GROOVE, 12.0)
        lift = 0.0 if self.pen_down else 7.0
        for z in (30 + lift, 52 + lift):
            mesh.box(x - 9, gy + 20, z, x + 9, y + 7, z + 7, GREEN_PART, 11.0)

        # Pen: tip, barrel and cap.
        mesh.cylinder(x, y, 4.6 + lift, 10 + lift, 0.9, STEEL, 13.0, 8)
        mesh.cylinder(x, y, 10 + lift, 18 + lift, 2.4, STEEL, 14.0, 12)
        mesh.cylinder(x, y, 18 + lift, 76 + lift, 4.6, ("#1F2C3A", 0.7), 15.0, 14)
        mesh.cylinder(x, y, 76 + lift, 86 + lift, 5.0, ("#1457D9", 0.6), 16.0, 14)

        # Solenoid: steel yoke around a blue coil.
        sy = gy + 26
        mesh.box(x - 9, sy - 6, 70, x + 9, sy + 6, 73, STEEL, 13.0)
        mesh.box(x - 7, sy - 5, 73, x + 7, sy + 5, 94, COIL, 14.0)
        mesh.box(x - 9, sy - 6, 94, x + 9, sy + 6, 97, STEEL, 15.0)
        mesh.cylinder(x, sy, 97, 102, 2.2, STEEL, 17.0, 10)

    # ---- painting ----
    def _fit_camera(self) -> _Camera:
        """Scale and centre the whole machine between the toolbar and the status row."""
        cam = _Camera(self._yaw_deg, self._pitch_deg, 105.0, 148.5)
        pts = [cam.project(x, y, z)
               for x in (self.LEFT - 8, self.RIGHT + 46)
               for y in (self.BACK - 32, self.FRONT + 6)
               for z in (-5.0, 62.0)]
        us, vs = [p[0] for p in pts], [p[1] for p in pts]
        top, bottom, side = 76.0, 50.0, 16.0
        avail_w = max(160.0, self.width() - 2 * side)
        avail_h = max(140.0, self.height() - top - bottom)
        cam.scale = min(avail_w / (max(us) - min(us)), avail_h / (max(vs) - min(vs))) * self._zoom
        cam.ox = self.width() * 0.5 - 0.5 * (min(us) + max(us)) * cam.scale
        cam.oy = top + avail_h * 0.5 - 0.5 * (min(vs) + max(vs)) * cam.scale
        return cam

    @staticmethod
    def _paint_faces(painter: QPainter, faces: list):
        for _, polygon, colour in faces:
            painter.setPen(QPen(colour, 0.7))  # same colour: hides seams between tiles
            painter.setBrush(colour)
            painter.drawPolygon(polygon)

    def _render_background(self, cam: _Camera) -> QPixmap:
        """Backdrop, soft shadow, vacuum table and paper: everything below the mechanics."""
        ratio = self.devicePixelRatioF()
        pixmap = QPixmap(int(self.width() * ratio), int(self.height() * ratio))
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)

        backdrop = QLinearGradient(0, 0, 0, self.height())
        backdrop.setColorAt(0.0, QColor("#F8FAFB"))
        backdrop.setColorAt(1.0, QColor("#D8DEE5"))
        painter.setPen(Qt.NoPen)
        painter.setBrush(backdrop)
        painter.drawRoundedRect(QRectF(1, 1, self.width() - 2, self.height() - 2), 11, 11)

        def quad(x0, y0, x1, y1, z):
            return QPolygonF([cam.point(x0, y0, z), cam.point(x1, y0, z),
                              cam.point(x1, y1, z), cam.point(x0, y1, z)])

        painter.setBrush(QColor(20, 34, 47, 9))
        for grow in range(2, 22, 3):
            painter.drawPolygon(quad(self.LEFT - grow, self.BACK - grow,
                                     self.RIGHT + grow + 8, self.FRONT + grow + 8, -6))

        # Vacuum table: green base under a clear plate, held by perimeter screws.
        table = _Mesh(cam)
        table.box(-19, -19, -5, 229, 316, 3, VACUUM, step=1000)
        table.box(-17, -17, 3, 227, 314, 4, ACRYLIC, 1.0, 1000)
        table.box(-9, -9, 4, 219, 306, 4.3, VACUUM, 2.0, 1000)
        self._paint_faces(painter, sorted(table.faces, key=lambda f: f[0]))

        screws = _Mesh(cam)
        for i in range(7):
            x = -13 + i * 236 / 6
            screws.screw(x, -13, 4)
            screws.screw(x, 310, 4)
        for i in range(1, 9):
            y = -13 + i * 323 / 9
            screws.screw(-13, y, 4)
            screws.screw(223, y, 4)
        self._paint_faces(painter, sorted(screws.faces, key=lambda f: f[0]))

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(8, 40, 28, 60))
        painter.drawPolygon(quad(1.5, 1.5, self.BED_W_MM + 2.5, self.BED_H_MM + 2.5, 4.4))
        painter.setPen(QPen(QColor("#C9D0D6"), 0.8))
        painter.setBrush(QColor("#FDFDFB"))
        painter.drawPolygon(quad(0, 0, self.BED_W_MM, self.BED_H_MM, 4.6))
        painter.end()
        return pixmap

    def _draw_cables(self, painter: QPainter, cam: _Camera, x: float, y: float):
        gy = y - 24.0
        for offset, colour in ((-3.0, "#C62F32"), (3.0, "#15181B")):
            path = QPainterPath(cam.point(x + offset, gy + 26, 97))
            path.cubicTo(cam.point(x + offset, gy + 18, 165),
                         cam.point(105 + offset, self.BACK - 20, 155),
                         cam.point(105 + offset, self.BACK + 8, 18))
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(colour), max(1.2, 1.8 * cam.scale), Qt.SolidLine, Qt.RoundCap))
            painter.drawPath(path)

    def paintEvent(self, event):
        super().paintEvent(event)
        cam = self._fit_camera()

        # The backdrop and the fixed parts only change with the camera or widget size.
        key = (self.width(), self.height(), self.devicePixelRatioF(),
               self._yaw_deg, self._pitch_deg, self._zoom)
        if key != self._static_key:
            self._static_key = key
            self._background = self._render_background(cam)
            static = _Mesh(cam)
            self._build_static(static)
            self._static_faces = static.faces

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.drawPixmap(0, 0, self._background)

        painter.setPen(QPen(QColor("#12284F"), max(1.1, 0.9 * cam.scale), Qt.SolidLine,
                            Qt.RoundCap, Qt.RoundJoin))
        for (x1, y1), (x2, y2), is_draw in self._drawn_segments:
            if is_draw:
                painter.drawLine(cam.point(x1, y1, 4.7), cam.point(x2, y2, 4.7))

        x = max(0.0, min(self.BED_W_MM, self._anim_x_mm))
        y = max(0.0, min(self.BED_H_MM, self._anim_y_mm))

        # Contact shadow / position marker under the pen.
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(217, 78, 31, 170) if self.pen_down else QColor(20, 34, 47, 60))
        radius = max(2.0, (2.0 if self.pen_down else 4.0) * cam.scale)
        painter.drawEllipse(cam.point(x, y, 4.8), radius, radius * max(0.35, cam.sin_p))

        moving = _Mesh(cam)
        self._build_moving(moving, x, y)
        self._paint_faces(painter, sorted(self._static_faces + moving.faces, key=lambda f: f[0]))
        self._draw_cables(painter, cam, x, y)

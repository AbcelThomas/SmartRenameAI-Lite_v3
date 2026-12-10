"""Custom-painted HUD widgets: wireframe globe, ring gauges, readouts, bar strips."""

import math
import random

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import (
    QBrush, QColor, QFont, QPainter, QPainterPath, QPen, QRadialGradient,
)
from PyQt6.QtWidgets import QLabel, QWidget

from . import theme

RED = QColor(theme.RED)


def _white(alpha: int) -> QColor:
    return QColor(235, 235, 235, alpha)


class GlobeWidget(QWidget):
    """Rotating wireframe Earth with red-lit limb, tick ring and dashed orbit."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)  # pyright: ignore[reportArgumentType]
        self.setMinimumSize(300, 260)
        self._angle = 0.0
        self._speed = 0.35
        self._pulse = 0.0
        self._points = self._make_land()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)

    def set_busy(self, busy: bool) -> None:
        self._speed = 1.6 if busy else 0.35

    @staticmethod
    def _make_land():
        rng = random.Random(7)
        points = []
        for _ in range(46):  # cloud / continent clusters
            lat, lon = math.asin(rng.uniform(-0.85, 0.85)), rng.uniform(-math.pi, math.pi)
            for _ in range(rng.randint(12, 34)):
                points.append((lat + rng.gauss(0, 0.11), lon + rng.gauss(0, 0.16), rng.uniform(0.6, 1.6)))
        return points

    def _tick(self) -> None:
        self._angle = (self._angle + self._speed) % 360
        self._pulse = (self._pulse + 0.08) % (2 * math.pi)
        self.update()

    @staticmethod
    def _project(lat, lon, rot, tilt=0.4):
        lon += rot
        x = math.cos(lat) * math.sin(lon)
        y = math.sin(lat)
        z = math.cos(lat) * math.cos(lon)
        y2 = y * math.cos(tilt) - z * math.sin(tilt)
        z2 = y * math.sin(tilt) + z * math.cos(tilt)
        return x, y2, z2

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        c = QPointF(w / 2, h / 2)
        R = min(w * 0.33, h * 0.41)
        rot = math.radians(self._angle)

        # radial tick ring
        rng = random.Random(3)
        for i in range(200):
            a = i * 2 * math.pi / 200
            length = 3 + rng.choice((0, 0, 2, 4, 7))
            r1, r2 = R * 1.13, R * 1.13 + length
            p.setPen(QPen(_white(110 + rng.randint(0, 100)), 1))
            p.drawLine(QPointF(c.x() + r1 * math.cos(a), c.y() + r1 * math.sin(a)),
                       QPointF(c.x() + r2 * math.cos(a), c.y() + r2 * math.sin(a)))

        # dashed orbit
        p.save()
        p.translate(c)
        p.rotate(-22)
        pen = QPen(_white(130), 1, Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(0, 0), R * 1.85, R * 0.72)
        p.restore()

        # sphere body + red-lit limb
        circle = QPainterPath()
        circle.addEllipse(c, R, R)
        body = QRadialGradient(QPointF(c.x() + R * 0.2, c.y() + R * 0.1), R * 1.1)
        body.setColorAt(0, QColor(46, 46, 48))
        body.setColorAt(1, QColor(6, 6, 6))
        p.fillPath(circle, QBrush(body))
        p.save()
        p.setClipPath(circle)
        glow = QRadialGradient(QPointF(c.x() - R * 0.55, c.y() - R * 0.35), R * 1.0)
        glow.setColorAt(0, QColor(232, 32, 42, 190))
        glow.setColorAt(1, QColor(232, 32, 42, 0))
        p.fillRect(self.rect(), QBrush(glow))

        # wireframe graticule (front hemisphere only)
        p.setPen(QPen(_white(55), 1))
        for lat_deg in range(-80, 81, 20):
            self._polyline(p, c, R, rot,
                           [(math.radians(lat_deg), math.radians(l)) for l in range(-180, 181, 6)])
        for lon_deg in range(-180, 180, 20):
            self._polyline(p, c, R, rot,
                           [(math.radians(l), math.radians(lon_deg)) for l in range(-90, 91, 6)])

        # land / cloud dots
        for lat, lon, size in self._points:
            x, y, z = self._project(lat, lon, rot)
            if z <= 0:
                continue
            sx, sy = c.x() + R * x, c.y() - R * y
            left_lit = x < -0.25
            col = QColor(255, 120, 120, int(70 + 170 * z)) if left_lit else _white(int(40 + 190 * z))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawEllipse(QPointF(sx, sy), size, size)
        p.restore()

        # rims
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(_white(210), 1.6))
        p.drawEllipse(c, R, R)
        p.setPen(QPen(_white(80), 1))
        p.drawEllipse(c, R * 1.06, R * 1.06)

        # callout 1 (red dot upper-left, leader into the globe)
        a = QPointF(c.x() - R * 1.55, c.y() - R * 0.62)
        p.setPen(QPen(_white(150), 1))
        p.drawLine(a, QPointF(c.x() - R * 0.62, c.y() - R * 0.62))
        p.drawLine(QPointF(c.x() - R * 0.62, c.y() - R * 0.62), QPointF(c.x() - R * 0.3, c.y() - R * 0.4))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(RED)
        p.drawEllipse(a, 2.6, 2.6)

        # callout 2 (pulsing marker, leader to lower-right)
        mx, my, mz = self._project(math.radians(8), math.radians(25), rot)
        end = QPointF(c.x() + R * 1.55, c.y() + R * 0.72)
        if mz > 0:
            m = QPointF(c.x() + R * mx, c.y() - R * my)
            p.setPen(QPen(_white(150), 1))
            p.drawLine(m, QPointF(c.x() + R * 0.8, c.y() + R * 0.72))
            p.drawLine(QPointF(c.x() + R * 0.8, c.y() + R * 0.72), end)
            ring = 4 + 3 * (0.5 + 0.5 * math.sin(self._pulse))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(232, 32, 42, 200), 1))
            p.drawEllipse(m, ring, ring)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(RED)
            p.drawEllipse(m, 2.6, 2.6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(RED)
        p.drawEllipse(end, 2.6, 2.6)
        p.end()

    def _polyline(self, p, c, R, rot, coords) -> None:
        last = None
        for lat, lon in coords:
            x, y, z = self._project(lat, lon, rot)
            if z <= 0:
                last = None
                continue
            pt = QPointF(c.x() + R * x, c.y() - R * y)
            if last is not None:
                p.drawLine(last, pt)
            last = pt


class GaugeWidget(QWidget):
    """Thin ring gauge with a big centred number, like the 25/40/60/75 dials."""

    def __init__(self, caption: str, parent: QWidget | None = None):
        super().__init__(parent)  # pyright: ignore[reportArgumentType]
        self.caption, self.value, self.maximum = caption, 0, 1
        self.setFixedSize(92, 104)

    def set_value(self, value: int, maximum: int) -> None:
        self.value, self.maximum = value, max(maximum, 1)
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(8, 6, 76, 76)
        p.setPen(QPen(QColor(90, 90, 94), 1))
        p.drawEllipse(rect.adjusted(5, 5, -5, -5))
        p.setPen(QPen(_white(235), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        fraction = max(0.0, min(1.0, self.value / self.maximum))
        p.drawArc(rect, 90 * 16, int(-fraction * 300 * 16))
        p.setPen(_white(240))
        p.setFont(QFont("Segoe UI", 17, QFont.Weight.Light))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, str(self.value))
        p.setPen(QColor(theme.MUTED))
        p.setFont(QFont("Segoe UI", 7))
        p.drawText(QRectF(0, 84, self.width(), 18), Qt.AlignmentFlag.AlignCenter, self.caption)
        p.end()


class BarStrip(QWidget):
    """Equaliser-style bars; faster and redder while work is running."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)  # pyright: ignore[reportArgumentType]
        self.setFixedHeight(46)
        self._rng = random.Random(11)
        self._levels = [self._rng.random() for _ in range(90)]
        self._busy = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)
        self._timer.start(120)

    def set_busy(self, busy: bool) -> None:
        self._busy = busy

    def _step(self) -> None:
        amount = 0.5 if self._busy else 0.06
        self._levels = [
            max(0.05, min(1.0, v + self._rng.uniform(-amount, amount))) for v in self._levels
        ]
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        n = len(self._levels)
        step = self.width() / n
        for i, v in enumerate(self._levels):
            red = (i * 7) % 11 == 0
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(RED if red else _white(150))
            height = v * (self.height() - 4)
            p.drawRect(QRectF(i * step, self.height() - height, max(1.0, step * 0.45), height))
        p.end()


class SquareStrip(QWidget):
    """Static grid of small squares (decorative, mirrors the reference)."""

    def __init__(self, rows=2, cols=34, parent: QWidget | None = None):
        super().__init__(parent)  # pyright: ignore[reportArgumentType]
        rng = random.Random(5)
        self._cells = [[rng.random() for _ in range(cols)] for _ in range(rows)]
        self.setFixedHeight(rows * 9 + 4)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        rows, cols = len(self._cells), len(self._cells[0])
        size = self.width() / cols
        for r in range(rows):
            for c in range(cols):
                v = self._cells[r][c]
                col = RED if v > 0.9 else _white(int(50 + 170 * v))
                p.fillRect(QRectF(c * size, 2 + r * 9, size - 2, 6), col)
        p.end()


class ReadoutPanel(QLabel):
    """Monospace key/value readout with red markers."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)  # pyright: ignore[reportArgumentType]
        self.setObjectName("readout")
        self.setTextFormat(Qt.TextFormat.RichText)

    def set_lines(self, lines: list[tuple[str, str]]) -> None:
        html = "<br>".join(
            f"<span style='color:{theme.RED}'>&#9632;</span> {k:<10}"
            f"<span style='color:{theme.WHITE}'>{v}</span>" for k, v in lines
        )
        self.setText(f"<span style='white-space:pre'>{html}</span>")


class HudFrame(QWidget):
    """Container drawing thin corner brackets, like the reference panels."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)  # pyright: ignore[reportArgumentType]

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setPen(QPen(QColor(110, 110, 116), 1))
        w, h, L = self.width() - 1, self.height() - 1, 22
        for (x, y, dx, dy) in ((0, 0, 1, 1), (w, 0, -1, 1), (0, h, 1, -1), (w, h, -1, -1)):
            p.drawLine(x, y, x + dx * L, y)
            p.drawLine(x, y, x, y + dy * L)
        p.fillRect(QRectF(0, 0, 5, 5), RED)
        p.end()

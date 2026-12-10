"""
Reusable sci-fi HUD widgets for the Command Centre.
All painting happens on the GUI thread via QTimer/QPainter.
No business logic lives here.
"""
from __future__ import annotations

import math
import random
from typing import Optional

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtProperty
from PyQt6.QtGui import (
    QBrush, QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen,
    QRadialGradient, QConicalGradient, QLinearGradient,
)
from PyQt6.QtWidgets import QFrame, QLabel, QWidget

from . import theme

# ── Convenience colour helpers ────────────────────────────────────────────────

def _c(hex_color: str, alpha: int = 255) -> QColor:
    c = QColor(hex_color)
    c.setAlpha(alpha)
    return c


CYAN      = _c(theme.CYAN)
CYAN_EL   = _c(theme.CYAN_EL)
TEAL      = _c(theme.TEAL_MID)
BG        = _c(theme.BG)
WARN      = _c(theme.WARNING)
CRIT      = _c(theme.CRITICAL)
SUCCESS   = _c(theme.SUCCESS)
TEXT_PRI  = _c(theme.TEXT_PRI)
TEXT_SEC  = _c(theme.TEXT_SEC)


# ── AngularPanel ─────────────────────────────────────────────────────────────

class AngularPanel(QWidget):
    """
    A panel with thin cyan border, cut top-right corner, and optional title.
    Clip + draw are both done in paintEvent so the border is always crisp.
    """

    CUT = 18   # corner cut size in pixels

    def __init__(
        self,
        title: str = "",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._title = title
        self._border_color = QColor(theme.BORDER_MID)
        self._accent_color = QColor(theme.CYAN)

    def set_accent(self, color: QColor) -> None:
        self._accent_color = color
        self.update()

    def _panel_path(self) -> QPainterPath:
        w, h, C = self.width(), self.height(), self.CUT
        path = QPainterPath()
        path.moveTo(0, 0)
        path.lineTo(w - C, 0)
        path.lineTo(w, C)
        path.lineTo(w, h)
        path.lineTo(0, h)
        path.closeSubpath()
        return path

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = self._panel_path()

        # fill
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_c(theme.PANEL))
        p.drawPath(path)

        # border
        p.setPen(QPen(self._border_color, 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)

        # accent cut-corner tick
        w, C = self.width(), self.CUT
        p.setPen(QPen(self._accent_color, 2))
        p.drawLine(QPointF(w - C + 2, 0), QPointF(w, C - 2))

        # title bar
        if self._title:
            p.setPen(self._accent_color)
            font = QFont("Orbitron", 9, QFont.Weight.Bold)
            font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2)
            p.setFont(font)
            p.drawText(QRectF(10, 4, w - C - 12, 20),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       self._title)

        # bottom accent line
        p.setPen(QPen(self._accent_color, 1))
        p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)

        p.end()


# ── StatusLED ────────────────────────────────────────────────────────────────

class StatusLED(QWidget):
    """Small blinking status indicator dot."""

    STATES = {
        "online":     (theme.SUCCESS, True),
        "offline":    (theme.CRITICAL, False),
        "warn":       (theme.WARNING, True),
        "idle":       (theme.TEAL_MID, False),
        "active":     (theme.CYAN, True),
    }

    def __init__(self, state: str = "idle", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(12, 12)
        self._state = state
        self._alpha = 255
        self._rising = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._blink)
        self._timer.start(60)
        self._animations_enabled = True

    def set_state(self, state: str) -> None:
        self._state = state
        self.update()

    def set_animations_enabled(self, enabled: bool) -> None:
        self._animations_enabled = enabled
        self.update()

    def _blink(self) -> None:
        _, blinks = self.STATES.get(self._state, (theme.TEXT_SEC, False))
        if not blinks or not self._animations_enabled:
            self._alpha = 255
            self.update()
            return
        step = 15
        if self._rising:
            self._alpha = min(255, self._alpha + step)
            if self._alpha >= 255:
                self._rising = False
        else:
            self._alpha = max(60, self._alpha - step)
            if self._alpha <= 60:
                self._rising = True
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        hex_color, _ = self.STATES.get(self._state, (theme.TEXT_SEC, False))
        c = _c(hex_color, self._alpha)
        # glow
        glow = _c(hex_color, max(0, self._alpha - 100))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QRectF(1, 1, 10, 10))
        # core
        p.setBrush(c)
        p.drawEllipse(QRectF(2, 2, 8, 8))
        p.end()


# ── RadialAIMonitor ──────────────────────────────────────────────────────────

class RadialAIMonitor(QWidget):
    """
    Circular radial monitor showing AI state.
    Mimics the HOMESTEAD reference: outer arc rings, centre label + percentage.
    """

    STATES = {
        "IDLE":       (theme.TEAL_MID,  0.0),
        "CONNECTING": (theme.WARNING,   0.3),
        "MODEL READY":(theme.SUCCESS,   0.8),
        "ANALYZING":  (theme.CYAN,      0.68),
        "GENERATING": (theme.CYAN_EL,   0.5),
        "COMPLETED":  (theme.SUCCESS,   1.0),
        "WARNING":    (theme.WARNING,   0.4),
        "ERROR":      (theme.CRITICAL,  0.0),
    }

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(200, 200)
        self._state = "IDLE"
        self._progress = 0.0           # 0.0–1.0
        self._rotate_angle = 0.0
        self._tick_pulse = 0.0
        self._animations_enabled = True

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(40)

    def set_state(self, state: str, progress: float = -1.0) -> None:
        self._state = state.upper()
        if progress >= 0:
            self._progress = max(0.0, min(1.0, progress))
        self.update()

    def set_progress(self, value: float) -> None:
        self._progress = max(0.0, min(1.0, value))
        self.update()

    def set_animations_enabled(self, enabled: bool) -> None:
        self._animations_enabled = enabled
        self.update()

    def _tick(self) -> None:
        if self._animations_enabled:
            self._rotate_angle = (self._rotate_angle + 1.5) % 360
            self._tick_pulse = (self._tick_pulse + 0.07) % (2 * math.pi)
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: C901
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        cx, cy = w / 2, h / 2
        R = min(w, h) / 2 - 8

        color_hex, default_prog = self.STATES.get(
            self._state, (theme.TEAL_MID, 0.0)
        )
        color = _c(color_hex)
        progress = self._progress if self._progress > 0 else default_prog

        # ── outer decoration ring (rotating dashes) ───────────────────────────
        p.save()
        p.translate(cx, cy)
        if self._animations_enabled:
            p.rotate(self._rotate_angle)
        pen = QPen(_c(color_hex, 60), 1, Qt.PenStyle.DashLine)
        pen.setDashPattern([3, 7])
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(0, 0), R + 6, R + 6)
        p.restore()

        # ── tick marks ────────────────────────────────────────────────────────
        for i in range(60):
            angle = math.radians(i * 6)
            long_tick = (i % 5 == 0)
            r1 = R + 2
            r2 = R + (8 if long_tick else 4)
            alpha = 180 if long_tick else 80
            p.setPen(QPen(_c(color_hex, alpha), 1.5 if long_tick else 0.8))
            p.drawLine(
                QPointF(cx + r1 * math.cos(angle), cy + r1 * math.sin(angle)),
                QPointF(cx + r2 * math.cos(angle), cy + r2 * math.sin(angle)),
            )

        # ── background circle ─────────────────────────────────────────────────
        p.setPen(Qt.PenStyle.NoPen)
        bg_grad = QRadialGradient(QPointF(cx, cy), R)
        bg_grad.setColorAt(0, _c(theme.TEAL_DARK, 180))
        bg_grad.setColorAt(1, _c(theme.BG, 220))
        p.setBrush(QBrush(bg_grad))
        p.drawEllipse(QPointF(cx, cy), R, R)

        # ── progress arc (the main glowing arc) ───────────────────────────────
        arc_pen = QPen(color, 5, Qt.PenStyle.SolidLine,
                       Qt.PenCapStyle.FlatCap)
        p.setPen(arc_pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(
            QRectF(cx - R + 4, cy - R + 4, (R - 4) * 2, (R - 4) * 2),
            90 * 16,
            int(-progress * 360 * 16),
        )

        # ── inner subtle ring ─────────────────────────────────────────────────
        p.setPen(QPen(_c(color_hex, 40), 1))
        p.drawEllipse(QPointF(cx, cy), R * 0.78, R * 0.78)

        # ── brain / AI icon (simple hex outline) ─────────────────────────────
        pulse = 1 + 0.04 * math.sin(self._tick_pulse) if self._animations_enabled else 1.0
        icon_r = R * 0.28 * pulse
        p.setPen(QPen(_c(color_hex, 160), 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        pts: list[QPointF] = []
        for i in range(6):
            a = math.radians(i * 60 - 30)
            pts.append(QPointF(cx + icon_r * math.cos(a), cy + icon_r * math.sin(a)))
        for i in range(6):
            p.drawLine(pts[i], pts[(i + 1) % 6])
        # inner star
        inner_r = icon_r * 0.55
        for i in range(6):
            p.drawLine(pts[i], QPointF(cx + inner_r * math.cos(math.radians(i * 60 - 30)),
                                       cy + inner_r * math.sin(math.radians(i * 60 - 30))))

        # ── centre state text ─────────────────────────────────────────────────
        state_font = QFont("Orbitron", 9, QFont.Weight.Bold)
        state_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1)
        p.setFont(state_font)
        p.setPen(color)
        p.drawText(QRectF(cx - R * 0.6, cy - 24, R * 1.2, 20),
                   Qt.AlignmentFlag.AlignCenter, self._state)

        # percentage
        pct_font = QFont("Orbitron", 16, QFont.Weight.Bold)
        p.setFont(pct_font)
        p.setPen(_c(color_hex, 220))
        p.drawText(QRectF(cx - R * 0.5, cy - 2, R * 1.0, 28),
                   Qt.AlignmentFlag.AlignCenter,
                   f"{int(progress * 100)}%")

        # ── rim ───────────────────────────────────────────────────────────────
        p.setPen(QPen(_c(color_hex, 180), 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), R, R)

        p.end()


# ── MiniSparkline ─────────────────────────────────────────────────────────────

class MiniSparkline(QWidget):
    """Tiny waveform chart; feeds from an external data list."""

    def __init__(self, color: str = theme.CYAN, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(28)
        self._color = QColor(color)
        self._data: list[float] = []
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate)
        self._timer.start(200)
        self._offset = 0
        self._animations_enabled = True

    def set_data(self, data: list[float]) -> None:
        self._data = list(data)
        self.update()

    def push(self, value: float) -> None:
        self._data.append(value)
        if len(self._data) > 120:
            self._data.pop(0)
        self.update()

    def set_animations_enabled(self, enabled: bool) -> None:
        self._animations_enabled = enabled

    def _animate(self) -> None:
        if self._animations_enabled:
            self._offset = (self._offset + 1) % max(1, len(self._data))
        self.update()

    def paintEvent(self, _event) -> None:
        if not self._data:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        pts = self._data
        n = len(pts)
        if n < 2:
            p.end()
            return
        mn, mx = min(pts), max(pts)
        rng = mx - mn or 1

        path = QPainterPath()
        for i, v in enumerate(pts):
            x = i * w / (n - 1)
            y = h - 2 - (v - mn) / rng * (h - 4)
            if i == 0:
                path.moveTo(x, y)
            else:
                path.lineTo(x, y)

        # fill under
        fill_path = QPainterPath(path)
        fill_path.lineTo(w, h)
        fill_path.lineTo(0, h)
        fill_path.closeSubpath()
        fill_color = QColor(self._color)
        fill_color.setAlpha(25)
        p.fillPath(fill_path, QBrush(fill_color))

        p.setPen(QPen(self._color, 1.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.end()


# ── ScanlineWidget ────────────────────────────────────────────────────────────

class ScanlineWidget(QWidget):
    """Animated horizontal scanning line; purely decorative."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(30)
        self._pos = 0.0
        self._rng = random.Random(42)
        self._noise: list[float] = [self._rng.uniform(0.1, 0.9) for _ in range(200)]
        self._animations_enabled = True
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(40)

    def set_animations_enabled(self, enabled: bool) -> None:
        self._animations_enabled = enabled

    def _tick(self) -> None:
        if self._animations_enabled:
            self._pos = (self._pos + 0.008) % 1.0
            # small perturbations
            idx = int(self._pos * len(self._noise))
            self._noise[idx] = self._rng.uniform(0.1, 0.9)
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        w, h = self.width(), self.height()
        n = len(self._noise)
        step = w / n
        mid = h / 2

        for i, v in enumerate(self._noise):
            x = i * step
            amp = v * (h / 2 - 2)
            # fade based on distance from scan head
            dist = abs(i / n - self._pos)
            if dist > 0.5:
                dist = 1 - dist
            alpha = max(20, int(220 * (1 - dist * 3)))
            p.setPen(QPen(_c(theme.CYAN, alpha), 0.8))
            p.drawLine(QPointF(x, mid - amp), QPointF(x, mid + amp))

        # scan head glow
        hx = self._pos * w
        pen = QPen(_c(theme.CYAN_EL, 200), 2)
        p.setPen(pen)
        p.drawLine(QPointF(hx, 0), QPointF(hx, h))

        p.end()


# ── SegmentedProgressBar ──────────────────────────────────────────────────────

class SegmentedProgressBar(QWidget):
    """Progress shown as discrete filled segments, cyan-coloured."""

    def __init__(
        self,
        segments: int = 20,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setFixedHeight(14)
        self._segments = max(1, segments)
        self._value = 0.0

    def set_value(self, value: float) -> None:
        """value: 0.0 – 1.0"""
        self._value = max(0.0, min(1.0, value))
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        w, h = self.width(), self.height()
        seg_w = (w - self._segments + 1) / self._segments
        filled = int(self._value * self._segments)

        for i in range(self._segments):
            x = i * (seg_w + 1)
            if i < filled:
                grad = QLinearGradient(x, 0, x + seg_w, 0)
                grad.setColorAt(0, _c(theme.TEAL_MID))
                grad.setColorAt(1, _c(theme.CYAN))
                p.fillRect(QRectF(x, 2, seg_w, h - 4), QBrush(grad))
            else:
                p.fillRect(QRectF(x, 2, seg_w, h - 4), _c(theme.BORDER_MID))

        p.end()


# ── MetricBlock ───────────────────────────────────────────────────────────────

class MetricBlock(QWidget):
    """
    Compact metric: large number on top, small label below.
    Optional colour for the value (cyan/warn/ok).
    """

    def __init__(
        self,
        label: str,
        value: str = "—",
        color: str = theme.CYAN_EL,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._label = label
        self._value = value
        self._color = QColor(color)
        self.setMinimumWidth(72)

    def set_value(self, value: str, color: Optional[str] = None) -> None:
        self._value = value
        if color:
            self._color = QColor(color)
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        # border
        p.setPen(QPen(_c(theme.BORDER_MID), 1))
        p.setBrush(_c(theme.PANEL_ALT))
        p.drawRect(0, 0, w - 1, h - 1)

        # value
        v_font = QFont("Orbitron", 16, QFont.Weight.Bold)
        p.setFont(v_font)
        p.setPen(self._color)
        p.drawText(QRectF(4, 4, w - 8, h * 0.6),
                   Qt.AlignmentFlag.AlignCenter, self._value)

        # label
        l_font = QFont("Rajdhani", 8)
        l_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1)
        p.setFont(l_font)
        p.setPen(_c(theme.TEXT_SEC))
        p.drawText(QRectF(4, h * 0.62, w - 8, h * 0.36),
                   Qt.AlignmentFlag.AlignCenter, self._label.upper())

        p.end()


# ── OperationHistoryBar ───────────────────────────────────────────────────────

class OperationHistoryBar(QWidget):
    """Mini bar chart showing recent operations counts."""

    def __init__(self, bars: int = 20, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(50)
        self._bars = bars
        self._data: list[int] = [0] * bars

    def set_data(self, counts: list[int]) -> None:
        self._data = (counts[-self._bars:] if len(counts) >= self._bars
                      else ([0] * (self._bars - len(counts))) + counts)
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        w, h = self.width(), self.height()
        n = len(self._data)
        if n == 0:
            p.end()
            return
        mx = max(max(self._data), 1)
        bw = w / n
        for i, v in enumerate(self._data):
            bar_h = max(2, int((v / mx) * (h - 6)))
            x = i * bw + 1
            grad = QLinearGradient(x, h - bar_h, x, h)
            grad.setColorAt(0, _c(theme.CYAN))
            grad.setColorAt(1, _c(theme.TEAL_MID, 80))
            p.fillRect(QRectF(x, h - bar_h, bw - 2, bar_h), QBrush(grad))
        p.end()

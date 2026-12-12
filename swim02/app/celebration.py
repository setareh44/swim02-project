# -*- coding: utf-8 -*-
"""Floating-hearts celebration overlay (zero assets, pure QPainter).

Short, tasteful micro-animation for emotional moments: a VIP welcome, an
encouragement from the coach, a swimmer's milestone. Hearts rise, sway and
-- the chocolate moment 🍫 -- pop into golden sparkles near the top.

The overlay is click-transparent and deletes itself after ~2.6 s, so it can
never block input or leak: `celebrate(any_widget)` is always safe to call.
"""
from __future__ import annotations

import math
import random
from typing import List, Optional

from PySide6.QtCore import QObject, QEvent, QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

#: palette per occasion: rose / champagne-gold / pearl white
KINDS: dict[str, list[str]] = {
    "hearts": ["#f472a0", "#e8b4c8", "#d9b45c", "#f4eedd"],
    "vip": ["#d9b45c", "#ecd9a8", "#f4eedd", "#f4eedd"],
    "sparkles": ["#22d3ee", "#d9b45c", "#f4eedd"],
}

_DURATION_MS = 2600
_TICK_MS = 32
_COUNT = 34


class _Particle:
    __slots__ = ("x", "y", "vy", "sway", "phase", "size", "life",
                 "decay", "kind", "color", "popped")

    def __init__(self, w: int, h: int, palette: List[str]):
        self.x = random.uniform(0.08 * w, 0.92 * w)
        self.y = random.uniform(0.45 * h, 1.02 * h)
        self.vy = random.uniform(55.0, 150.0)          # px per second, upward
        self.sway = random.uniform(8.0, 30.0)
        self.phase = random.uniform(0.0, 2 * math.pi)
        self.size = random.uniform(7.0, 15.0)
        self.life = 1.0
        self.decay = random.uniform(0.30, 0.45)        # life per second
        roll = random.random()
        self.kind = "heart" if roll < 0.55 else ("star" if roll < 0.8 else "dot")
        self.color = QColor(random.choice(palette))
        self.popped = False


def _heart_path() -> QPainterPath:
    """Unit-box (0..1) heart, filled by the caller at any scale."""
    p = QPainterPath()
    p.moveTo(0.50, 0.88)
    p.cubicTo(0.05, 0.55, 0.08, 0.12, 0.30, 0.12)
    p.cubicTo(0.42, 0.12, 0.48, 0.22, 0.50, 0.32)
    p.cubicTo(0.52, 0.22, 0.58, 0.12, 0.70, 0.12)
    p.cubicTo(0.92, 0.12, 0.95, 0.55, 0.50, 0.88)
    return p


_HEART = _heart_path()
# NOTE: QPolygonF takes QPointF items, NOT plain tuples -- a raw list
# crashes the import on PySide6 with "called with wrong argument types".
_STAR = QPolygonF([QPointF(x, y) for x, y in (
    (0.0, -1.0), (0.18, -0.18), (1.0, 0.0), (0.18, 0.18),
    (0.0, 1.0), (-0.18, 0.18), (-1.0, 0.0), (-0.18, -0.18),
)])


class CelebrationOverlay(QWidget):
    """Click-transparent particle layer; self-destructs when done."""

    def __init__(self, parent: QWidget, kind: str = "hearts"):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setAttribute(Qt.WA_TranslucentBackground)
        palette = KINDS.get(kind, KINDS["hearts"])
        geo = parent.rect()
        self.setGeometry(geo)
        parent.installEventFilter(self)
        self._parts = [_Particle(max(geo.width(), 50), max(geo.height(), 50),
                                 palette)
                       for _ in range(_COUNT)]
        self._palette = palette
        self._elapsed = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(_TICK_MS)
        self.show()
        self.raise_()

    # ------------------------------------------------------------------
    def eventFilter(self, obj, event):                 # noqa: N802 (Qt API)
        if obj is self.parent() and event.type() == QEvent.Resize:
            try:
                self.setGeometry(self.parent().rect())
            except Exception:                          # noqa: BLE001
                pass
        return super().eventFilter(obj, event)

    def _tick(self) -> None:
        dt = _TICK_MS / 1000.0
        self._elapsed += _TICK_MS
        fresh: List[_Particle] = []
        for pt in self._parts:
            pt.life -= pt.decay * dt
            pt.phase += dt * 3.0
            pt.y -= pt.vy * dt
            pt.x += math.sin(pt.phase) * pt.sway * dt
            # the chocolate moment: a fading heart pops into sparkles ✨
            if pt.kind == "heart" and not pt.popped and pt.life < 0.45:
                pt.popped = True
                for _ in range(3):
                    spark = _Particle(50, 50, self._palette)
                    spark.kind = "star"
                    spark.x, spark.y = pt.x, pt.y
                    spark.vy = random.uniform(-30.0, 60.0)
                    spark.size = random.uniform(4.0, 7.0)
                    spark.life = 0.5
                    fresh.append(spark)
        self._parts.extend(fresh)
        self._parts = [p for p in self._parts if p.life > 0.0]
        if self._elapsed >= _DURATION_MS or not self._parts:
            self._timer.stop()
            self.deleteLater()
            return
        self.update()

    def paintEvent(self, event) -> None:               # noqa: N802 (Qt API)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        for pt in self._parts:
            alpha = max(0.0, min(1.0, pt.life * 1.6))
            col = QColor(pt.color)
            col.setAlphaF(alpha)
            painter.save()
            painter.translate(pt.x, pt.y)
            if pt.kind == "heart":
                painter.scale(pt.size, pt.size)
                painter.translate(-0.5, -0.5)
                painter.fillPath(_HEART, col)
                painter.setPen(QPen(QColor(255, 255, 255, int(90 * alpha)), 0.06))
                painter.drawPath(_HEART)
                painter.setPen(Qt.NoPen)
            elif pt.kind == "star":
                painter.scale(pt.size / 2.2, pt.size / 2.2)
                painter.setBrush(col)
                painter.drawPolygon(_STAR)
            else:
                painter.setBrush(col)
                painter.drawEllipse(-pt.size / 4, -pt.size / 4,
                                    pt.size / 2, pt.size / 2)
            painter.restore()
        painter.end()


def celebrate(widget: Optional[QWidget], kind: str = "hearts"):
    """Play a ~2.6 s hearts/sparkles burst over `widget` (never raises)."""
    try:
        if widget is None or kind not in KINDS:
            return None
        overlay = CelebrationOverlay(widget, kind)
        return overlay
    except Exception:                                  # noqa: BLE001
        return None

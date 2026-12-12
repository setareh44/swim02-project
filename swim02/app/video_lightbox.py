# -*- coding: utf-8 -*-
"""Click-to-enlarge lightbox for the analysis video preview.

The lightbox is a passive mirror: it never touches the player's capture,
timer or analysis state -- it only pulls the already-composed display frame
on every `frame_changed` signal. Closing it (Esc / close button) simply
reveals the untouched player underneath, mid-playback or mid-analysis.

Usage (in the analysis page):  VideoLightbox.attach(player)
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QObject, QEvent, Qt
from PySide6.QtGui import QImage, QKeySequence, QPixmap
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPushButton,
                               QSizePolicy, QVBoxLayout)

import cv2

from .theme import C


def _qimage(frame_bgr) -> Optional[QImage]:
    try:
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    except Exception:                                  # noqa: BLE001
        return None
    h, w = rgb.shape[:2]
    if h < 2 or w < 2:
        return None
    return QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888).copy()


class _OpenOnClick(QObject):
    """Opens the lightbox when the player's screen is clicked."""

    def __init__(self, player, parent=None):
        super().__init__(parent)
        self._player = player
        self._open = False

    def eventFilter(self, obj, event):                 # noqa: N802 (Qt API)
        if (event.type() == QEvent.MouseButtonRelease
                and event.button() == Qt.LeftButton
                and not self._open):
            try:
                if self._player.has_media:
                    self._open = True
                    try:
                        VideoLightbox(self._player, obj.window()).exec()
                    finally:
                        self._open = False
            except Exception:                          # noqa: BLE001
                self._open = False
            return True
        return super().eventFilter(obj, event)


class VideoLightbox(QDialog):
    """Large modal mirror of a VideoPlayer. Esc / ✕ returns cleanly."""

    def __init__(self, player, parent=None):
        super().__init__(parent)
        self._player = player
        self._full = False
        self.setWindowTitle("🔍 نمای بزرگ ویدیو — Esc برای بازگشت")
        self.setMinimumSize(900, 640)
        self.resize(1180, 780)
        self.setLayoutDirection(Qt.RightToLeft)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        self.screen = QLabel()
        self.screen.setAlignment(Qt.AlignCenter)
        self.screen.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.screen.setStyleSheet(
            "background:#01050b; border:1px solid %s; border-radius:14px;"
            % C.BORDER_HI)
        root.addWidget(self.screen, 1)

        bar = QHBoxLayout()
        bar.setSpacing(10)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        bar.addWidget(self.status, 1)
        self.btn_full = QPushButton("  ⛶ تمام‌صفحا")
        self.btn_full.setObjectName("gold")
        self.btn_full.setToolTip("تغییر بین تمام‌صفحا و پنجره (F)")
        self.btn_full.setShortcut(QKeySequence("F"))
        self.btn_full.clicked.connect(self._toggle_fullscreen)
        bar.addWidget(self.btn_full)
        btn_close = QPushButton("  بستن (Esc)")
        btn_close.setObjectName("primary")
        btn_close.clicked.connect(self.reject)
        bar.addWidget(btn_close)
        root.addLayout(bar)

        player.frame_changed.connect(self._on_frame)
        self._render()

    # ------------------------------------------------------------------
    @classmethod
    def attach(cls, player) -> _OpenOnClick:
        """Make `player.screen` clickable; returns the filter (keep it alive).

        The caller should hold the returned reference (e.g. as an attribute)
        so the filter is not garbage-collected.
        """
        filt = _OpenOnClick(player, player)
        player.screen.installEventFilter(filt)
        player.screen.setCursor(Qt.PointingHandCursor)
        player.screen.setToolTip("برای نمای بزرگ کلیک کنید 🔍")
        return filt

    # ------------------------------------------------------------------
    def _on_frame(self, _i: int) -> None:
        self._render()

    def _render(self) -> None:
        try:
            frame = self._player.current_display_frame()
        except Exception:                              # noqa: BLE001
            frame = None
        if frame is None:
            self.screen.setText("فریمی برای نمایش نیست.")
            return
        img = _qimage(frame)
        if img is None:
            return
        pm = QPixmap.fromImage(img)
        size = self.screen.size()
        if size.width() > 10 and size.height() > 10:
            pm = pm.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.screen.setPixmap(pm)
        try:
            state = "▶ در حال پخش" if self._player.is_playing else "⏸ متوقف"
            self.status.setText("%s  ·  %s" % (state, self._player.time_text()))
        except Exception:                              # noqa: BLE001
            pass

    def _toggle_fullscreen(self) -> None:
        self._full = not self._full
        if self._full:
            self.showFullScreen()
            self.btn_full.setText("  🗗 خروج از تمام‌صفحا")
        else:
            self.showNormal()
            self.btn_full.setText("  ⛶ تمام‌صفحا")

    def resizeEvent(self, event):                      # noqa: N802 (Qt API)
        self._render()
        super().resizeEvent(event)

    def done(self, code: int) -> None:                 # noqa: N802 (Qt API)
        try:
            self._player.frame_changed.disconnect(self._on_frame)
        except Exception:                              # noqa: BLE001
            pass
        super().done(code)

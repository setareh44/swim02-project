# -*- coding: utf-8 -*-
"""صفحه نمودارهای تعاملی."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QFrame, QGridLayout, QLabel, QScrollArea,
                               QVBoxLayout, QWidget)

from ..charts import build_all


class _ChartCard(QFrame):
    def __init__(self, title: str, chart: QWidget):
        super().__init__()
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 10)
        lay.setSpacing(8)
        h = QLabel(title)
        h.setObjectName("h3")
        lay.addWidget(h)
        chart.setLayoutDirection(Qt.LeftToRight)
        lay.addWidget(chart)


class ChartsPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(30, 24, 30, 24)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        root.addWidget(self.scroll)

        self.content = QWidget()
        self.scroll.setWidget(self.content)
        self.grid = QGridLayout(self.content)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(16)
        self._placeholder()

    def _placeholder(self):
        w = QLabel("پس از تکمیل تحلیل، نمودارها اینجا نمایش داده می‌شوند.")
        w.setObjectName("faint")
        w.setAlignment(Qt.AlignCenter)
        self.grid.addWidget(w, 0, 0, 1, 2)

    def set_results(self, r):
        """نتایج را ذخیره کن؛ ساخت نمودارها به لحظهٔ دیده‌شدن صفحه موکول است.

        چرا موکول؟ ساختن ۱۲ نمودار pyqtgraph چند ثانیه UI را قفل می‌کند و
        دقیقاً همان لحظه‌ای اجرا می‌شد که کارت نتیجه/ویدیو تازه باید نشان
        داده شود. حالا اول نتیجه و ویدیو می‌آید، بعد نمودارها.
        """
        self._results = r
        self._built = False
        if self.isVisible():
            self._build()

    def _build(self):
        r = getattr(self, "_results", None)
        if r is None or getattr(self, "_built", False):
            return
        self._built = True
        while self.grid.count():
            it = self.grid.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        items = build_all(r)
        for i, (title, widget) in enumerate(items):
            self.grid.addWidget(_ChartCard(title, widget), i // 2, i % 2)
        self.grid.setRowStretch(self.grid.rowCount(), 1)

    def showEvent(self, e):                            # noqa: N802 (Qt API)
        super().showEvent(e)
        if getattr(self, "_results", None) is not None and \
                not getattr(self, "_built", False):
            QTimer.singleShot(0, self._build)

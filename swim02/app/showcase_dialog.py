# -*- coding: utf-8 -*-
"""One-click live Demo / Showcase mode (no pool video needed).

Presents the deterministic benchmark swim from demo_data with an animated
race clock, a live stroke-phase badge (FA + EN) and the same chart builders
the analysis pages use. Built only from existing widgets (KpiTile, Pill,
SectionHeader, card) so it always matches the dark ocean theme.
Every chart is embedded defensively: a missing backend degrades to a label,
never to a crash.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QDialog, QGridLayout, QHBoxLayout, QLabel,
                               QPushButton, QScrollArea, QVBoxLayout,
                               QWidget)

from .demo_data import DURATION_S, load_showcase
from .theme import C
from .widgets import KpiTile, Pill, SectionHeader, card

#: (row, col, charts.* builder) for the 2x2 analytics grid
_CHARTS: tuple[tuple[int, int, str], ...] = (
    (0, 0, "chart_speed"),
    (0, 1, "chart_spm"),
    (1, 0, "chart_elbow"),
    (1, 1, "chart_symmetry"),
)

_TICK_MS = 100


class ShowcaseDialog(QDialog):
    """🎬 Live sponsor/federation pitch: benchmark 50 m freestyle."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("🎬 دموی زنده — کرال ۵۰ متر (نمونهٔ معیار)")
        self.setMinimumSize(1060, 760)
        self.setLayoutDirection(Qt.RightToLeft)

        self._demo = load_showcase()
        self._results = self._demo.results_like()
        self._t = 0.0

        root = QVBoxLayout(self)
        root.setSpacing(12)

        # -- header: title + live race clock + live phase badge -------------
        head = QHBoxLayout()
        title = QLabel("🎬 دموی زنده — بدون نیاز به ویدیو")
        title.setObjectName("h2")
        head.addWidget(title)
        head.addStretch(1)
        self._live_v = Pill("– m/s", C.CYAN)
        head.addWidget(self._live_v)
        self._clock = QLabel("00:00.0")
        self._clock.setStyleSheet(
            "font-size:22px; font-weight:800; color:%s;" % C.TEXT)
        head.addWidget(self._clock)
        self._badge = Pill("…", C.TEAL)
        head.addWidget(self._badge)
        root.addLayout(head)

        # -- benchmark KPI tiles ---------------------------------------------
        kpis = QHBoxLayout()
        kpis.setSpacing(10)
        kpis.addWidget(KpiTile("نرخ ضربه (میانگین)", "%.1f" % self._demo.spm_avg,
                               "SPM", "gauge", C.CYAN, "هدف معیار: ۵۸"))
        kpis.addWidget(KpiTile("سرعت میانگین", "%.2f" % self._demo.mean_speed,
                               "m/s", "speed", C.TEAL, "کرال ۵۰ متر"))
        kpis.addWidget(KpiTile("مسافت هر ضربه", "%.2f" % self._demo.dps,
                               "متر", "wave", C.BLUE, "DPS معیار"))
        kpis.addWidget(KpiTile("اسوولف (۲۵م اول/دوم)",
                               "%d / %d" % tuple(self._demo.swolf_laps),
                               "SWOLF", "chart", C.VIOLET, "کمتر = بهتر"))
        root.addLayout(kpis)

        # -- analytics grid inside a scroll area ------------------------------
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        grid = QGridLayout(body)
        grid.setSpacing(10)
        for row, col, builder in _CHARTS:
            self._add_chart(grid, row, col, builder)
        scroll.setWidget(body)
        root.addWidget(scroll, 1)

        # -- footer ------------------------------------------------------------
        foot = QHBoxLayout()
        note = QLabel("اعداد نمایشیِ ثابت برای ارائه به اسپانسر و فدراسیون — "
                      "ساعت مسابقه و نشان فاز ضربه به‌صورت زنده می‌چرخند.")
        note.setObjectName("faint")
        note.setWordWrap(True)
        foot.addWidget(note, 1)
        btn = QPushButton("بستن")
        btn.setObjectName("primary")
        btn.clicked.connect(self.reject)
        foot.addWidget(btn)
        root.addLayout(foot)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(_TICK_MS)
        self._tick()

    # ------------------------------------------------------------------
    def _add_chart(self, grid: QGridLayout, row: int, col: int,
                   builder: str) -> None:
        try:
            from . import charts
            title, widget = getattr(charts, builder)(self._results)
        except Exception as exc:                      # noqa: BLE001 — degrade
            fallback = QLabel("نمودار فعلاً در دسترس نیست (%s)."
                              % type(exc).__name__)
            fallback.setObjectName("muted")
            fallback.setAlignment(Qt.AlignCenter)
            fallback.setMinimumHeight(250)
            grid.addWidget(fallback, row, col)
            return
        box, lay = card()
        lay.addWidget(SectionHeader(title, "chart"))
        lay.addWidget(widget)
        grid.addWidget(box, row, col)

    def _tick(self) -> None:
        self._t = (self._t + _TICK_MS / 1000.0) % DURATION_S
        total_d = int(self._t * 10)
        self._clock.setText("%02d:%02d.%d"
                            % (total_d // 600, (total_d // 10) % 60,
                               total_d % 10))
        ph = self._demo.phase_at(self._t)
        self._badge.setText("🏊 %s — %s" % (ph.fa, ph.en))
        idx = min(int(self._t * self._demo.fps), self._demo.n - 1)
        self._live_v.setText("%.2f m/s" % float(self._demo.velocity[idx]))


def run_showcase(parent=None) -> None:
    """Open the showcase dialog; any failure degrades to a toast, no crash."""
    try:
        dlg = ShowcaseDialog(parent)
    except Exception as exc:                          # noqa: BLE001 — degrade
        try:
            from .toast import notify
            notify(parent, "دموی زنده فعلاً باز نشد (%s)."
                   % type(exc).__name__, "error")
        except Exception:
            pass
        return
    try:
        dlg.exec()
    except Exception:                                 # noqa: BLE001 — degrade
        pass

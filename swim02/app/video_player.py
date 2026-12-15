# -*- coding: utf-8 -*-
"""پخش‌کننده ویدیو با OpenCV + کنترل‌های کامل و قابلیت ترسیم اسکلت تحلیل‌شده."""
from __future__ import annotations

import os
import time

import cv2
import numpy as np
from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QHBoxLayout,
                               QLabel, QPushButton, QSizePolicy, QSlider,
                               QVBoxLayout)

from swim_ai import (BONES, L_EL, L_HIP, L_KN, L_SH, L_WR, NOSE,
                     R_EL, R_HIP, R_KN, R_SH, R_WR, open_video_reader)

from . import icons
from .overlay import draw_skeleton, fit_size
from .theme import C
from .toast import notify

_BGR = {1: (0, 200, 120), 2: (0, 190, 255), 3: (60, 70, 250), 0: (220, 200, 40)}

#: اندازهٔ دکمه‌های پخش و توقف (قطر گویِ آماده، پیکسل)
_PLAY_SIZE = 56
_STOP_SIZE = 44


def _qimage(frame_bgr: np.ndarray) -> QImage:
    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    h, w = rgb.shape[:2]
    return QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888).copy()


class VideoPlayer(QFrame):
    frame_changed = Signal(int)
    playing_changed = Signal(bool)   # True حین پخش؛ پنجره GL را می‌خواباند

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self._cap = None
        self._cap_cleanup = lambda: None
        self._frame = None          # آخرین فریم خوانده‌شده (برای تغییر اندازه)
        self._frame_idx_shown = -1
        self._seeking = False
        self._path = ""
        self._total = 0
        self._fps = 30.0
        self._idx = 0
        self._speed = 1.0
        self._results = None
        self._show_skeleton = False
        self._skeleton_broken = False
        self._playing_sig = False
        self._tick_errors = 0
        self._load_error = ""
        self._render_warned = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(10)

        self.screen = QLabel()
        self.screen.setAlignment(Qt.AlignCenter)
        self.screen.setWordWrap(True)
        self.screen.setMinimumHeight(380)
        self.screen.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.screen.setStyleSheet(
            "background:#02080f; border:1px solid %s; border-radius:12px;" % C.BORDER)
        self._placeholder()
        lay.addWidget(self.screen, 1)

        # ---------- ردیف کنترل ----------
        bar = QHBoxLayout()
        bar.setSpacing(10)
        # کنترل‌های پخش، مثل پخش‌کننده‌های استاندارد: دکمهٔ اصلیِ روشن و گِرد
        # با نماد تیره (بیشترین کنتراست) و کنارش یک دکمهٔ فرعیِ آرام.
        # گویِ براقِ آماده (رینگ فلزی + شیشهٔ بنفش) — تصویر، نه استایل سادهٔ Qt
        self.btn_play = QPushButton()
        self.btn_play.setObjectName("playBtn")
        self.btn_play.setFixedSize(_PLAY_SIZE, _PLAY_SIZE)
        self.btn_play.setIconSize(QSize(_PLAY_SIZE, _PLAY_SIZE))
        self._set_play_icon("play")
        self.btn_play.setToolTip("پخش / توقف (Space)")
        self.btn_play.setCursor(Qt.PointingHandCursor)
        self.btn_play.setEnabled(False)
        self.btn_play.clicked.connect(self.toggle)
        bar.addWidget(self.btn_play, 0, Qt.AlignVCenter)

        self.btn_stop = QPushButton()
        self.btn_stop.setObjectName("stopBtn")
        self.btn_stop.setFixedSize(_STOP_SIZE, _STOP_SIZE)
        self.btn_stop.setIconSize(QSize(_STOP_SIZE, _STOP_SIZE))
        self.btn_stop.setIcon(icons.media_icon("stop"))
        self.btn_stop.setToolTip("توقف و بازگشت به ابتدای ویدیو")
        self.btn_stop.setCursor(Qt.PointingHandCursor)
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self.stop)
        bar.addWidget(self.btn_stop, 0, Qt.AlignVCenter)

        self.slider = QSlider(Qt.Horizontal)
        self.slider.setEnabled(False)
        # valueChanged (نه sliderMoved) تا کلیک روی شیار و کلیدهای جهت هم Seek کنند
        self.slider.valueChanged.connect(self._slider_moved)
        bar.addWidget(self.slider, 1)

        self.lbl_time = QLabel("۰۰:۰۰ / ۰۰:۰۰")
        self.lbl_time.setObjectName("muted")
        self.lbl_time.setMinimumWidth(112)
        self.lbl_time.setAlignment(Qt.AlignCenter)
        self.lbl_time.setStyleSheet(
            "font-family:'Consolas','DejaVu Sans Mono',monospace;"
            "font-size:12px; letter-spacing:0.5px;")
        bar.addWidget(self.lbl_time)

        self.cmb_speed = QComboBox()
        self.cmb_speed.addItems(["۰.۵×", "۱×", "۱.۵×", "۲×"])
        self.cmb_speed.setCurrentIndex(1)
        self.cmb_speed.currentIndexChanged.connect(self._speed_changed)
        bar.addWidget(self.cmb_speed)

        self.chk_skel = QCheckBox("اسکلت")
        self.chk_skel.setEnabled(False)
        self.chk_skel.toggled.connect(self._skeleton_toggled)
        bar.addWidget(self.chk_skel)

        self.cmb_source = QComboBox()
        self.cmb_source.addItem("ویدیوی اصلی", "orig")
        self.cmb_source.addItem("ویدیوی تحلیل‌شده (HUD)", "hud")
        self.cmb_source.model().item(1).setEnabled(False)
        self.cmb_source.currentIndexChanged.connect(self._source_changed)
        bar.addWidget(self.cmb_source)
        lay.addLayout(bar)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._hud_path = ""

    # ------------------------------------------------------------------
    def _placeholder(self):
        pm = icons.pixmap("video", C.FAINT, 64)
        self.screen.setPixmap(pm)

    def _set_play_icon(self, name: str) -> None:
        """گویِ پخش یا مکث را بگذار (هر سه حالت: عادی/هوور/غیرفعال)."""
        self.btn_play.setIcon(icons.media_icon(name))

    def last_error(self) -> str:
        """آخرین خطای نمایشی ویدیو (رشته خالی یعنی بدون خطا)."""
        return self._load_error

    def refresh(self) -> None:
        """بازترسیم فریم با اندازهٔ واقعی ویجت (بعد از چیده‌شدن کامل)."""
        try:
            if self._frame is None:
                return
        except RuntimeError:          # ویجت پیش‌تر حذف شده است
            return
        self._render_current()

    def _dpr(self) -> float:
        """نسبت پیکسل دستگاه (۱ در ۱۰۰٪، ۱٫۵ در ۱۵۰٪ ویندوز). هرگز < ۱."""
        try:
            value = float(self.screen.devicePixelRatioF())
        except (AttributeError, RuntimeError, TypeError):
            return 1.0
        return value if value >= 1.0 else 1.0

    def layout_report(self) -> str:
        """یک خط گزارش چیدمان/مقیاس برای لاگ (برای عیب‌یابی از راه دور)."""
        try:
            s = self.screen.size()
            frame = ("-" if self._frame is None
                     else "%dx%d" % (self._frame.shape[1], self._frame.shape[0]))
            return ("order: player=%dx%d screen=%dx%d dpr=%.2f "
                    "frame=%s minH=%d"
                    % (self.width(), self.height(), s.width(), s.height(),
                       self._dpr(), frame, self.minimumSizeHint().height()))
        except Exception as exc:                           # noqa: BLE001
            return "order: <unavailable %r>" % (exc,)

    def _emit_playing(self, on: bool) -> None:
        """سیگنال تغییر وضعیت پخش؛ فقط وقتی واقعاً عوض شده باشد."""
        on = bool(on)
        if on != self._playing_sig:
            self._playing_sig = on
            self.playing_changed.emit(on)

    def _show_error(self, msg: str) -> None:
        """خطای قابل مشاهده روی صفحه + نوتیف؛ جایگزین سکوتِ صفحهٔ سیاه."""
        self._load_error = msg
        self.screen.setPixmap(QPixmap())
        self.screen.setText("⚠\n" + msg)
        print("[Setargan-Darya] video error: %s" % msg.replace("\n", " "))
        notify(self, msg, "error", 5000)

    def set_media(self, path: str, hud_path: str = "") -> None:
        self._path = path
        self._hud_path = hud_path
        self.cmb_source.model().item(1).setEnabled(bool(hud_path))
        self.cmb_source.setCurrentIndex(0)
        self._open(path)

    def set_results(self, results) -> None:
        self._results = results
        self.chk_skel.setEnabled(results is not None)

    def _release(self) -> None:
        self._timer.stop()
        self._emit_playing(False)
        if self._cap is not None:
            try:
                self._cap_cleanup()
            finally:
                self._cap = None
                self._cap_cleanup = lambda: None
        self._frame = None
        self._frame_idx_shown = -1

    def _open(self, path: str, start: int = 0) -> None:
        self._release()
        try:
            cap, cleanup = open_video_reader(path)
        except IOError:
            self._cap = None
            self._frame = None
            self.btn_play.setEnabled(False)
            self.btn_stop.setEnabled(False)
            self.slider.setEnabled(False)
            self._show_error("ویدیو باز نشد: %s\nاگر فایل جابه‌جا یا حذف شده، "
                             "دوباره انتخابش کنید." % os.path.basename(path))
            return
        self._cap, self._cap_cleanup = cap, cleanup
        self._load_error = ""
        self._render_warned = False
        self._total = int(self._cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
        fps = self._cap.get(cv2.CAP_PROP_FPS)
        self._fps = fps if fps and fps > 0 else 30.0
        self._idx = 0
        self.slider.blockSignals(True)      # جلوگیری از Seek خودکار در میانه بازکردن
        self.slider.setRange(0, self._total - 1)
        self.slider.setValue(0)
        self.slider.blockSignals(False)
        self.slider.setEnabled(True)
        self.btn_play.setEnabled(True)
        self.btn_stop.setEnabled(True)
        self._set_play_icon("play")
        self._show_frame(0 if start <= 0 else start)

    # ------------------------------------------------------------------
    def toggle(self):
        if self._cap is None:
            return
        if self._timer.isActive():
            self.pause()
        else:
            self.play()

    def play(self):
        if self._cap is None:
            return
        if self._idx >= self._total - 1:
            self._seek(0)
        self._timer.start(max(8, int(1000 / (self._fps * self._speed))))
        self._set_play_icon("pause")
        self._emit_playing(True)

    def pause(self):
        self._timer.stop()
        self._set_play_icon("play")
        self._emit_playing(False)

    def stop(self):
        self.pause()
        self._seek(0)

    def _seek(self, frame: int):
        if self._cap is None:
            return
        self._idx = max(0, min(frame, self._total - 1))
        self._cap.set(cv2.CAP_PROP_POS_FRAMES, self._idx)
        self._show_frame(self._idx)

    def _speed_changed(self, i: int):
        self._speed = (0.5, 1.0, 1.5, 2.0)[i]
        if self._timer.isActive():
            self._timer.setInterval(
                max(8, int(1000 / (self._fps * self._speed))))

    def _skeleton_toggled(self, on: bool):
        if on and self._skeleton_broken:
            self._skeleton_broken = False       # کاربر دوباره امتحان می‌کند
        self._show_skeleton = on
        # فقط بازترسیم فریم فعلی؛ خواندن دوباره باعث پرش یک‌فریمی می‌شد
        self._render_current()

    def _source_changed(self, _i: int):
        data = self.cmb_source.currentData()
        hud = data == "hud" and bool(self._hud_path)
        path = self._hud_path if hud else self._path
        # روی ویدیوی HUD اسکلت از قبل رندر شده؛ ترسیم دوباره لازم نیست
        self.chk_skel.setEnabled((not hud) and self._results is not None)
        if self._cap is None:
            return
        self.pause()
        self._open(path)
        self.play()

    def _slider_moved(self, value: int):
        """کلیک/درگ روی نوار زمان -> Seek به همان فریم."""
        if self._seeking or self._cap is None:
            return
        self.pause()
        self._seek(value)

    # ------------------------------------------------------------------
    def _tick(self):
        if self._cap is None:
            return
        t0 = time.monotonic()
        try:
            self._idx += 1
            if self._idx >= self._total:
                self.pause()
                self._idx = self._total - 1
                return
            self._show_frame(self._idx)
        except Exception as exc:                       # noqa: BLE001
            # خطای تکراریِ هر فریم (اسپم تریس‌بک) خودش شبیه هنگ است؛ بعد از
            # چند بار، پخش را نگه می‌داریم و بلند می‌گوییم
            self._tick_errors += 1
            print("[Setargan-Darya] player tick error #%d @frame %d: %r"
                  % (self._tick_errors, self._idx, exc))
            if self._tick_errors >= 5:
                self._tick_errors = 0
                self.pause()
                self._show_error("پخش به‌خاطر خطای تکراری متوقف شد؛ یک فریم "
                                 "عقب/جلو بروید یا ویدیو را دوباره باز کنید.")
            return
        self._tick_errors = 0
        dt = time.monotonic() - t0
        if dt > 0.5:
            wh = ""
            if self._frame is not None and hasattr(self._frame, "shape"):
                h, w = self._frame.shape[:2]
                wh = " %dx%d" % (w, h)
            print("[Setargan-Darya] slow player tick: %.0fms @frame %d/%d%s"
                  % (dt * 1000, self._idx, self._total, wh))

    def _show_frame(self, i: int):
        """خواندن فریم i از ویدیو و نمایش آن."""
        if self._cap is None:
            return
        ok, frame = self._cap.read()
        if not ok or frame is None or getattr(frame, "size", 0) == 0:
            if self._frame is None:
                # حتی یک فریم هم نمایش داده نشده: سکوت نه، خطای واضح
                self._show_error("ویدیو باز شد ولی فریمی نمایش داده نشد.\n"
                                 "احتمالاً کدک آن (مثل H.265) پشتیبانی "
                                 "نمی‌شود؛ نسخهٔ MP4 با کدک H.264 بسازید.")
            self.pause()
            return
        self._frame = frame
        self._frame_idx_shown = i
        self._render_current()
        self.frame_changed.emit(i)

    def _compose_frame(self) -> np.ndarray:
        """فریم جاری با اورلی اسکلت (ممکن است خطا بده؛ صداکننده مهارش می‌کند)."""
        frame = self._frame
        hud_source = self.cmb_source.currentData() == "hud"
        if self._show_skeleton and self._results is not None and not hud_source:
            frame = self._draw_skeleton(frame.copy(), self._frame_idx_shown)
        return frame

    def current_display_frame(self):
        """همینی که الان روی صفحه است (BGR) یا None. هرگز خطا نمی‌دهد."""
        if self._frame is None:
            return None
        try:
            return self._compose_frame()
        except Exception:                              # noqa: BLE001
            return self._frame

    @property
    def has_media(self) -> bool:
        return self._cap is not None

    @property
    def is_playing(self) -> bool:
        return self._timer.isActive()

    def time_text(self) -> str:
        return self.lbl_time.text()

    def _render_current(self):
        """نمایش فریم کش‌شده در اندازه فعلی صفحه (بدون خواندن دوباره ویدیو).

        هرگز خطا بیرون نمی‌دهد: یک فریم خراب نباید on_finished را نیمه‌کاره
        بگذارد و کل کارت نتیجه (ویدیو + شاخص‌ها) را پنهان کند.
        """
        if self._frame is None:
            return
        frame = self._frame
        if self._show_skeleton and self._results is not None:
            try:
                frame = self._compose_frame()
            except Exception as exc:  # noqa: BLE001
                # رسم اسکلت هرگز نباید پخش ویدیو را متوقف کند؛ یک بار خاموش می‌شود
                self._skeleton_broken = True
                self._show_skeleton = False
                self.chk_skel.blockSignals(True)
                self.chk_skel.setChecked(False)
                self.chk_skel.blockSignals(False)
                print("[Setargan-Darya] skeleton overlay disabled: %r" % (exc,))
                frame = self._frame
        try:
            size = self.screen.size()
            big = size.width() > 10 and size.height() > 10
            # ⚠️ مقیاس نمایش ویندوز: روی ۱۲۵٪/۱۵۰٪، پیکس‌مپِ «منطقی» هم تار
            # دیده می‌شد و هم در یک قاب اشتباه می‌نشست. رندر با اندازهٔ فیزیکی
            # + setDevicePixelRatio هم تیز است و هم چیدمان را به‌هم نمی‌زند.
            dpr = self._dpr()
            phys_w = max(1, int(round(size.width() * dpr)))
            phys_h = max(1, int(round(size.height() * dpr)))
            if big:
                # فریم 4K گوشی: اول با cv2 به نزدیک اندازه صفحه می‌آید
                # (سریع)؛ وگرنه SmoothTransformation هر فریم ده‌ها
                # میلی‌ثانیه می‌بلعد و پخش عملاً هنگ می‌کند
                target = fit_size(frame.shape[1], frame.shape[0],
                                  phys_w, phys_h)
                if target is not None:
                    frame = cv2.resize(frame, target,
                                       interpolation=cv2.INTER_AREA)
            pm = QPixmap.fromImage(_qimage(frame))
            pm.setDevicePixelRatio(dpr)
            if big:
                pm = pm.scaled(phys_w, phys_h, Qt.KeepAspectRatio,
                               Qt.SmoothTransformation)
                pm.setDevicePixelRatio(dpr)
            self.screen.setPixmap(pm)
        except Exception as exc:  # noqa: BLE001
            # فقط یک بار خبر بده (این تابع هر فریمِ پخش صدا زده می‌شود)
            if not self._render_warned:
                self._render_warned = True
                print("[Setargan-Darya] frame render failed: %r" % (exc,))
                notify(self, "نمایش این فریم ممکن نشد؛ پخش ادامه دارد.",
                       "warning")
            return
        self._seeking = True
        self.slider.blockSignals(True)
        self.slider.setValue(self._frame_idx_shown)
        self.slider.blockSignals(False)
        self._seeking = False
        self.lbl_time.setText(self._fmt(self._frame_idx_shown) + " / "
                              + self._fmt(max(0, self._total - 1)))

    def _draw_skeleton(self, frame: np.ndarray, i: int) -> np.ndarray:
        """ترسیم اسکلت؛ هندسه و اعتبارسنجی NaN در ``app.overlay`` انجام می‌شود."""
        r = self._results
        if r is None or i < 0 or i >= r.pose.n:
            return frame
        pts = r.pose.img[i]                      # (NJ, 3) x, y, visibility
        st = r.evalr.status

        def code(key: str) -> int:
            arr = st.get(key)
            if arr is None or i >= len(arr):
                return 0
            return int(arr[i])

        status = {
            L_EL: code("elbow_L"), R_EL: code("elbow_R"),
            L_KN: code("knee_L"), R_KN: code("knee_R"),
            L_HIP: code("torso"), R_HIP: code("torso"),
            L_WR: code("sym"), R_WR: code("sym"),
        }
        return draw_skeleton(frame, pts, BONES, status, colors=_BGR,
                             highlights=(NOSE, L_SH, R_SH))

    def _fmt(self, frame: int) -> str:
        sec = frame / max(self._fps, 1e-6)
        return "%02d:%02d" % (sec // 60, sec % 60)

    def resizeEvent(self, e):
        # تغییر اندازه نباید ویدیو را جلو ببرد: فقط فریم کش‌شده بازترسیم می‌شود
        self._render_current()
        super().resizeEvent(e)

    def shutdown(self):
        self._release()

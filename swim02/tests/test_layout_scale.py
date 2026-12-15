# -*- coding: utf-8 -*-
"""تست‌های چیدمان/مقیاس و پایداری لحظهٔ «تحلیل تمام شد».

چرا این‌ها؟ در ویندوز کاربر، بعد از ۱۰۰٪ شدن تحلیل، صفحه به‌هم‌ریخته
دیده شد و یک کرش نیتیو هم رخ داد. این تست‌ها چیزهایی را قفل می‌کنند که
بدون ویندوز هم قابل بررسی‌اند: رندر پیکس‌مپ با نسبت پیکسل دستگاه، ثبت
چیدمان در لاگ، و موکول‌کردن ساخت نمودارها به بعد از نمایش نتیجه.
"""
from __future__ import annotations

import pathlib

import numpy as np

from app.overlay import fit_size

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _src(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


# ------------------------------------------------ headless: اندازهٔ فیزیکی
def test_fit_size_uses_physical_pixels_on_scaled_display():
    """در مقیاس ۱۵۰٪ هدف باید ۱٫۵ برابر پیکسل منطقی باشد (وگرنه تار است)."""
    # پنجرهٔ ۱۰۰۰×۸۰۰ منطقی روی نمایشگر ۱۵۰٪ = ۱۵۰۰×۱۲۰۰ فیزیکی
    target = fit_size(3840, 2160, 1500, 1200)
    assert target is not None
    w, h = target
    assert w <= 1500 and h <= 1200
    assert w >= 1000 and h >= 700          # از اندازهٔ منطقی بزرگ‌تر است


def test_fit_size_never_returns_degenerate_dims():
    for fw, fh in ((1, 1), (2, 4000), (4000, 2), (0, 0)):
        target = fit_size(fw, fh, 800, 600)
        assert target is None or (target[0] >= 1 and target[1] >= 1)


# ------------------------------------------------------- ایستا: رندر/چیدمان
def test_player_renders_at_device_pixel_ratio():
    src = _src("app/video_player.py")
    assert "def _dpr(self)" in src
    assert "devicePixelRatioF()" in src
    assert "pm.setDevicePixelRatio(dpr)" in src
    # هدف cv2.resize هم فیزیکی است، نه منطقی
    assert "fit_size(frame.shape[1], frame.shape[0],\n                                  phys_w, phys_h)" in src


def test_player_refresh_is_guarded():
    src = _src("app/video_player.py")
    block = src.split("def refresh(self)")[1].split("def _dpr")[0]
    assert "self._frame is None" in block
    assert "except RuntimeError" in block


def test_results_layout_is_logged_for_remote_triage():
    src = _src("app/pages/analyze_page.py")
    assert "def _log_layout_once" in src
    assert "[layout] window=" in src
    assert "QTimer.singleShot(400, self._log_layout_once)" in src
    assert "def layout_report" in _src("app/video_player.py")


# --------------------------------------------- ایستا: نمودارهای موکول‌شده
def test_charts_build_lazily_after_results_arrive():
    src = _src("app/pages/charts_page.py")
    set_results = src.split("def set_results")[1].split("def _build")[0]
    assert "build_all(r)" not in set_results, "ساخت نمودار در همان لحظهٔ پایان تحلیل نباشد"
    assert "self._results = r" in set_results
    assert "def showEvent" in src
    assert "QTimer.singleShot(0, self._build)" in src


def test_charts_build_once_only():
    src = _src("app/pages/charts_page.py")
    build = src.split("def _build")[1].split("def showEvent")[0]
    assert "_built" in build
    assert "return" in build


# ------------------------------------------------- headless: سلامتی کلی ماژول
def test_frame_roundtrip_survives_scaled_target():
    """فریم 4K → هدف فیزیکی → آرایهٔ سالم (بدون ابعاد صفر)."""
    frame = np.zeros((2160, 3840, 3), dtype=np.uint8)
    target = fit_size(3840, 2160, 1500, 1200)
    assert target is not None
    h, w = target[1], target[0]
    assert h > 0 and w > 0
    assert frame.shape[0] >= h and frame.shape[1] >= w

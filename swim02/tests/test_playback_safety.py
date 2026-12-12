# -*- coding: utf-8 -*-
"""تست ضد هنگ/کرشِ پخش ویدیو با اسکلت.

headless: ریاضی کوچک‌سازی فریم (fit_size) + ریسایز واقعی با cv2.
ایستا (Qt در این محیط نیست): خوابیدن GL حین پخش، نگهبان تیک، نگهبان هنگ.
"""
from __future__ import annotations

import pathlib

import cv2
import numpy as np

from app.overlay import fit_size

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _src(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


# ------------------------------------------------------- headless: fit_size
def test_fit_size_downscales_4k_to_preview():
    assert fit_size(3840, 2160, 1000, 800) == (1000, 562)


def test_fit_size_downscales_vertical_phone_video():
    assert fit_size(1080, 1920, 1000, 800) == (450, 800)


def test_fit_size_leaves_normal_frames_alone():
    assert fit_size(640, 480, 1000, 800) is None
    assert fit_size(1920, 1080, 1000, 800) is None


def test_fit_size_boundary_and_degenerate():
    assert fit_size(2000, 1000, 1000, 800) is None   # دقیقاً ۲ برابر
    assert fit_size(2001, 100, 1000, 800) == (1000, 49)
    assert fit_size(0, 480, 1000, 800) is None
    assert fit_size(640, 480, 0, 800) is None


def test_fit_size_result_preserves_aspect_and_fits():
    for fw, fh, tw, th in ((3840, 2160, 1000, 800),
                           (1080, 1920, 1000, 800)):
        out = fit_size(fw, fh, tw, th)
        assert out is not None
        nw, nh = out
        assert nw <= tw and nh <= th
        assert abs(nw / nh - fw / fh) < 0.01


def test_downscaled_frame_has_expected_shape():
    frame = np.zeros((2160, 3840, 3), np.uint8)
    target = fit_size(3840, 2160, 1000, 800)
    small = cv2.resize(frame, target, interpolation=cv2.INTER_AREA)
    assert small.shape == (562, 1000, 3)


# -------------------------------------- ایستا: GL حین پخش می‌خوابد
def test_player_emits_playing_changed():
    text = _src("app/video_player.py")
    assert "playing_changed = Signal(bool)" in text
    assert "def _emit_playing" in text
    play = text.split("def play(self):")[1].split("def pause(self):")[0]
    assert "self._emit_playing(True)" in play
    pause = text.split("def pause(self):")[1].split("def stop(self):")[0]
    assert "self._emit_playing(False)" in pause


def test_main_window_sleeps_gl_while_playing():
    text = _src("app/main_window.py")
    assert ("self.analyze.player.playing_changed.connect("
            "self._on_playback_toggled)") in text
    assert "def _on_playback_toggled" in text
    fn = text.split("def _on_playback_toggled")[1].split("def ")[0]
    assert "self.bg.pause()" in fn
    assert "self.bg.resume()" in fn
    assert "isRunning" in fn   # وسط تحلیل، پس‌زمینه خاموش می‌ماند


def test_hidden_page_pauses_playback():
    text = _src("app/pages/analyze_page.py")
    assert "def hideEvent" in text
    fn = text.split("def hideEvent")[1].split("def shutdown")[0]
    assert "self.player.pause()" in fn


# -------------------------------------- ایستا: نگهبان تیک + کوچک‌سازی
def test_tick_has_watchdog_and_error_cap():
    text = _src("app/video_player.py")
    assert "import time" in text
    assert "slow player tick" in text
    assert "_tick_errors >= 5" in text
    assert "خطای تکراری" in text


def test_render_downscales_huge_frames_first():
    text = _src("app/video_player.py")
    assert "fit_size" in text
    assert "cv2.INTER_AREA" in text
    assert "from .overlay import draw_skeleton, fit_size" in text


# -------------------------------------- ایستا: نگهبان هنگ
def test_hang_watchdog_is_installed_and_cancelled():
    diag = _src("app/diagnostics.py")
    assert "def install_hang_watchdog" in diag
    assert "dump_traceback_later" in diag
    assert "def cancel_hang_watchdog" in diag
    assert "cancel_dump_traceback_later" in diag
    main = _src("app/main.py")
    assert "diagnostics.install_hang_watchdog()" in main
    assert "diagnostics.cancel_hang_watchdog" in main
    assert "aboutToQuit" in main

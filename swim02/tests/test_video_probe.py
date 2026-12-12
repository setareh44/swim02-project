# -*- coding: utf-8 -*-
"""تست «ویدیو نمایش داده نمی‌شود»: بررسی فایل + خطاهای بلند فارسی.

بخش headless موتور (probe) را مستقیم اجرا می‌کنیم؛ بخش Qt (صفحه خانه،
پخش‌کننده، کارت خطا) در این محیط اجرا نمی‌شود پس ایستا بررسی می‌شود.
"""
from __future__ import annotations

import os
import pathlib

import cv2
import numpy as np
import pytest

from swim_ai import codec_hint, fourcc_to_str, probe_video

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _src(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def clip():
    path = os.path.join(pytest_cache_dir(), "probe_src.mp4")
    wr = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 25.0,
                         (160, 120))
    for i in range(12):
        fr = np.zeros((120, 160, 3), np.uint8)
        fr[:] = (i * 20 % 256, 40, 180)
        wr.write(fr)
    wr.release()
    assert os.path.isfile(path)
    return path


def pytest_cache_dir() -> str:
    d = os.path.join(os.path.dirname(__file__), "__pycache__", "probe_tmp")
    os.makedirs(d, exist_ok=True)
    return d


# ------------------------------------------------------------------ probe ok
def test_probe_ok_reads_props_and_first_frame(clip):
    p = probe_video(clip)
    assert p.ok is True
    assert p.error_fa == ""
    assert p.fps == pytest.approx(25.0)
    assert p.n_frames == 12
    assert (p.width, p.height) == (160, 120)
    assert len(p.fourcc) == 4
    assert p.first_frame is not None
    assert p.first_frame.shape == (120, 160, 3)


def test_probe_accepts_persian_filename(clip, tmp_path):
    fa = tmp_path / "ویدیوی_تست.mp4"
    fa.write_bytes(pathlib.Path(clip).read_bytes())
    p = probe_video(str(fa))
    assert p.ok is True
    assert p.first_frame is not None


# ------------------------------------------------------------- probe شکست
def test_probe_missing_file_is_loud():
    p = probe_video("/tmp/swim_no_such_video_12345.mp4")
    assert p.ok is False
    assert "کپی" in p.error_fa  # راهنمای کپی از گوشی


@pytest.mark.parametrize("content", [b"\x00\x01garbage-not-video" * 64, b""])
def test_probe_garbage_or_empty_file_is_loud(tmp_path, content):
    f = tmp_path / "broken.mp4"
    f.write_bytes(content)
    p = probe_video(str(f))
    assert p.ok is False
    assert p.first_frame is None
    assert "باز نشد" in p.error_fa


@pytest.mark.parametrize("bad", ["", None])
def test_probe_never_raises_on_bad_input(bad, tmp_path):
    assert probe_video(bad).ok is False
    assert probe_video(str(tmp_path)).ok is False  # پوشه، نه فایل


# ------------------------------------------------------------- fourcc / hint
def test_fourcc_to_str_parses_tags():
    assert fourcc_to_str(cv2.VideoWriter_fourcc(*"avc1")) == "avc1"
    assert fourcc_to_str(cv2.VideoWriter_fourcc(*"mp4v")).lower() == "mp4v"
    assert fourcc_to_str(0.0) == ""
    assert fourcc_to_str(float("nan")) == ""


def test_codec_hint_names_risky_codecs_only():
    assert codec_hint("hvc1") == "H.265 / HEVC"
    assert codec_hint("HVC1") == "H.265 / HEVC"
    assert codec_hint("hev1") == "H.265 / HEVC"
    assert codec_hint("av01") == "AV1"
    assert codec_hint("avc1") == ""
    assert codec_hint("") == ""


class _UnreadableCapture:
    """شبیه‌ساز فایل H.265 گوشی: باز می‌شود ولی فریم نمی‌دهد."""

    TAG = "hvc1"

    def __init__(self, path):
        self._tag = cv2.VideoWriter_fourcc(*self.TAG)

    def isOpened(self):
        return True

    def release(self):
        pass

    def get(self, prop):
        return {
            cv2.CAP_PROP_FOURCC: float(self._tag),
            cv2.CAP_PROP_FRAME_COUNT: 240.0,
            cv2.CAP_PROP_FPS: 30.0,
            cv2.CAP_PROP_FRAME_WIDTH: 1920.0,
            cv2.CAP_PROP_FRAME_HEIGHT: 1080.0,
        }.get(prop, 0.0)

    def read(self):
        return False, None


class _UnknownUnreadableCapture(_UnreadableCapture):
    TAG = "XVID"


def test_probe_decode_failure_names_hevc_codec(tmp_path, monkeypatch):
    f = tmp_path / "phone_video.mp4"
    f.write_bytes(b"\x00" * 64)   # فقط باید isfile باشد؛ خواندن stub است
    monkeypatch.setattr(cv2, "VideoCapture", _UnreadableCapture)
    p = probe_video(str(f))
    assert p.ok is False
    assert p.fourcc == "hvc1"
    assert "H.265" in p.error_fa
    assert "H.264" in p.error_fa  # راه‌حل هم گفته می‌شود


def test_probe_decode_failure_with_unknown_codec_is_generic(tmp_path,
                                                            monkeypatch):
    f = tmp_path / "odd_video.mp4"
    f.write_bytes(b"\x00" * 64)
    monkeypatch.setattr(cv2, "VideoCapture", _UnknownUnreadableCapture)
    p = probe_video(str(f))
    assert p.ok is False
    assert p.fourcc == "XVID"
    assert p.codec_hint == ""
    assert "H.264" in p.error_fa


# ------------------------------------------------- ایستا: صفحه خانه (Qt نیست)
def test_home_probe_failure_blocks_start_and_warns():
    text = _src("app/pages/home_page.py")
    assert "probe = probe_video(path)" in text
    assert "if not probe.ok:" in text
    fail = text.split("if not probe.ok:")[1].split("self.video_path = path")[0]
    assert 'icons.pixmap("warning", C.RED, 48)' in fail
    assert "self.thumb.show()" in fail
    assert "probe.error_fa" in fail
    assert '"error"' in fail
    assert "self.btn_start.setEnabled(False)" in fail


def test_home_unreachable_file_is_loud_not_silent():
    text = _src("app/pages/home_page.py")
    head = text.split("def set_video")[1].split("probe = probe_video")[0]
    assert "notify(self" in head
    assert '"error"' in head


# ---------------------------------------------- ایستا: پخش‌کننده (Qt نیست)
def test_player_errors_are_visible_on_screen():
    text = _src("app/video_player.py")
    assert "def _show_error" in text
    assert "def last_error" in text
    assert "self.screen.setText" in text
    assert "video error:" in text
    assert "notify(self, msg, \"error\", 5000)" in text


def test_player_first_frame_failure_is_loud_not_silent():
    text = _src("app/video_player.py")
    assert "if self._frame is None:" in text
    assert "_show_error(\"ویدیو باز شد ولی فریمی نمایش داده نشد." in text


def test_player_render_never_raises_out():
    text = _src("app/video_player.py")
    assert "_render_warned" in text
    assert "frame render failed" in text


# --------------------------------------------- ایستا: کارت خطا (Qt نیست)
def test_engine_errors_are_translated_to_persian():
    text = _src("app/pages/analyze_page.py")
    assert "def engine_error_fa" in text
    assert "Hich frami az video khande nashod" in text
    assert "Video baz nashod" in text
    assert "fa = engine_error_fa(msg)" in text
    assert "self.err_text.setText(fa)" in text

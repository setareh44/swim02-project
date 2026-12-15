# -*- coding: utf-8 -*-
"""تست مهر نسخه (کدام کد در حال اجراست؟) + بازترسیم بعد از چیدش.

headless: توابع git_* هرگز خطا نمی‌دهند و با/بدون گیت درست رفتار می‌کنند.
ایستا (Qt نیست): بنر ورکر و سیم‌کشی refresh پخش‌کننده.
"""
from __future__ import annotations

import pathlib
import re

from app import diagnostics as D

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _src(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


# ------------------------------------------------------- headless: git مهر
def test_git_head_is_short_sha_or_empty():
    head = D.git_head()
    assert isinstance(head, str)
    assert head == "" or re.fullmatch(r"[0-9a-f]{7,}", head), head


def test_git_helpers_never_raise_without_git(monkeypatch):
    monkeypatch.setenv("PATH", "")
    assert D.git_head() == ""
    assert D.git_dirty() == ""


def test_git_dirty_returns_text():
    assert isinstance(D.git_dirty(), str)


def test_system_info_reports_cwd_and_git_head():
    info = D.system_info()
    assert "cwd         :" in info
    assert "git_head    :" in info


# -------------------------------- ایستا: بنر ورکر + بازترسیم (Qt نیست)
def test_worker_banner_shows_git_commit():
    text = _src("app/pipeline_worker.py")
    assert "from .diagnostics import git_head" in text
    assert "rev = git_head()" in text
    assert '" (%s)" % rev if rev else ""' in text


def test_player_has_refresh_and_finished_uses_it():
    player = _src("app/video_player.py")
    assert "def refresh(self)" in player
    assert "self._render_current()" in player
    page = _src("app/pages/analyze_page.py")
    assert "QTimer" in page.split("from PySide6.QtCore import")[1].split("\n")[0]
    assert "QTimer.singleShot(0, self._after_results_shown)" in page
    assert "self.player.refresh()" in page


def test_system_info_txt_is_not_tracked():
    """گزارش خودکار سیستم باید gitignore باشد، وگرنه هر اجرا مخزن را
    «تغییر‌یافته» می‌کند و pull بعدی روی تغییرات لوکال گیر می‌کند."""
    ignore = _src(".gitignore")
    assert "system_info.txt" in ignore


def test_clean_cache_launcher_exists_and_is_crlf():
    """پاک‌کنندهٔ کش باید باشد، CRLF باشد و واقعاً __pycache__ را حذف کند."""
    for rel in ("clean_cache.bat", "../clean_cache.bat"):
        raw = (ROOT / rel).read_bytes()
        assert raw.startswith(b"@echo off"), rel
        assert raw.count(b"\r\n") == raw.count(b"\n"), rel
    real = (ROOT / "clean_cache.bat").read_text(encoding="utf-8")
    assert "__pycache__" in real and "rd /s /q" in real
    fwd = (ROOT / "../clean_cache.bat").read_text(encoding="utf-8")
    assert "swim02\\clean_cache.bat" in fwd

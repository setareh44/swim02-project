# -*- coding: utf-8 -*-
"""رگرسیون کرش جشن VIP: ساخت چندضلعی ستاره + مهار شدن ایمپورت."""
from __future__ import annotations

import ast
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_star_polygon_uses_qpointf_not_raw_tuples():
    """QPolygonF(list-of-tuples) crashes the import on PySide6 (TypeError)."""
    text = (ROOT / "app" / "celebration.py").read_text(encoding="utf-8")
    assert "QPolygonF([QPointF" in text
    assert "QPointF" in text.split("from PySide6.QtCore import")[1].split(
        "\n")[0]


def _celebration_imports_guarded(rel: str) -> bool:
    tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
    ok = True

    def visit(node, in_try: bool = False) -> None:
        nonlocal ok
        if isinstance(node, ast.Try):
            in_try = True
        if (isinstance(node, ast.ImportFrom) and node.level == 2
                and node.module == "celebration"
                and any(a.name == "celebrate" for a in node.names)
                and not in_try):
            ok = False
        for child in ast.iter_child_nodes(node):
            visit(child, in_try)

    visit(tree)
    return ok


def test_every_celebrate_call_site_is_try_guarded():
    """Confetti must never break VIP toggles, sends or pages."""
    for rel in ("app/pages/coach_page.py", "app/pages/athlete_page.py",
                "app/main_window.py"):
        assert _celebration_imports_guarded(rel), rel


def test_shortcut_uses_qkeysequence():
    text = (ROOT / "app" / "video_lightbox.py").read_text(encoding="utf-8")
    assert 'setShortcut(QKeySequence("F"))' in text


# ------------------------------------------------- live Qt checks (need Qt)
def test_celebration_shapes_live():
    QtGui = pytest.importorskip("PySide6.QtGui")
    from app import celebration as cel
    assert cel._heart_path().elementCount() > 4
    assert isinstance(cel._STAR, QtGui.QPolygonF)
    assert cel._STAR.size() == 8
    assert set(cel.KINDS) == {"hearts", "vip", "sparkles"}
    assert cel.celebrate(None) is None       # never raises, nothing to do
    assert cel.celebrate(None, "nope") is None

# -*- coding: utf-8 -*-
"""تست‌های حالت دموی نمایشی (Showcase): دادهٔ معیار قطعی و بدون Qt."""
from __future__ import annotations

import pathlib

import numpy as np

from app.demo_data import (CYCLE_S, DURATION_S, FPS, N, TURN_T,
                           load_showcase)

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_showcase_is_deterministic():
    a, b = load_showcase(), load_showcase()
    for name in ("velocity", "spm", "swolf", "symmetry", "elbow_l",
                 "elbow_r", "confidence"):
        assert np.array_equal(getattr(a, name), getattr(b, name)), name
    assert a.phases == b.phases
    assert a.swolf_laps == b.swolf_laps


def test_showcase_shapes_and_ranges():
    d = load_showcase()
    assert d.n == N == 1200 and d.fps == FPS == 30.0
    assert d.t[0] == 0.0 and abs(d.t[-1] - (DURATION_S - 1 / FPS)) < 1e-9
    for name in ("velocity", "spm", "stroke_len", "swolf", "symmetry",
                 "elbow_l", "elbow_r", "knee_l", "knee_r", "roll", "pitch",
                 "confidence", "eff_idx"):
        arr = getattr(d, name)
        assert arr.shape == (N,), name
        assert np.all(np.isfinite(arr)), name
    assert d.velocity.min() >= 0.5 and d.velocity.max() <= 3.0
    assert 45.0 <= d.spm.min() and d.spm.max() <= 72.0
    assert 0.0 <= d.confidence.min() and d.confidence.max() <= 1.0
    assert 0.0 <= d.symmetry.min() and d.symmetry.max() <= 100.0


def test_showcase_benchmark_numbers_are_sane():
    d = load_showcase()
    assert 55.0 <= d.spm_avg <= 61.0
    assert 1.2 <= d.dps <= 2.0
    assert 1.3 <= d.mean_speed <= 1.8
    assert all(25 <= s <= 45 for s in d.swolf_laps)
    assert 80.0 <= d.sym_score <= 95.0
    assert 20 <= d.stroke_count <= 40


def test_phases_cover_the_full_demo_clock_without_gaps():
    d = load_showcase()
    assert d.phases[0].t0 == 0.0
    assert abs(d.phases[-1].t1 - DURATION_S) < 1e-6
    for prev, cur in zip(d.phases, d.phases[1:]):
        assert abs(prev.t1 - cur.t0) < 1e-6
    assert d.phase_at(0.0).en == "Streamline Glide"
    assert d.phase_at(TURN_T + 0.1).en == "Turn + Glide"
    assert d.phase_at(DURATION_S + 1.0).en == "Streamline Glide"  # loops
    for ph in d.phases:                       # FA + EN names always shipped
        assert ph.fa.strip() and ph.en.strip()


def test_low_confidence_windows_are_flagged_not_spiky():
    d = load_showcase()
    assert len(d.low_conf) == 2
    for a, b in d.low_conf:
        m = (d.t >= a) & (d.t < b)
        assert d.confidence[m].mean() < 0.7     # the dip is really there
    ok = np.ones(N, bool)
    for a, b in d.low_conf:
        ok &= ~((d.t >= a) & (d.t < b))
    assert d.confidence[ok].mean() > 0.9        # clean everywhere else


def test_splits_are_ordered_and_consistent():
    d = load_showcase()
    assert [s.dist_m for s in d.splits] == [25, 50]
    assert d.splits[0].cum_s < d.splits[1].cum_s < DURATION_S
    for s in d.splits:
        assert 1.2 <= s.v_ms <= 1.8


def test_results_like_matches_the_charts_contract():
    d = load_showcase()
    r = d.results_like()
    assert (r.pose.n, r.pose.fps) == (N, FPS)
    assert r.perf.speed is d.velocity and r.strokes.spm_inst is d.spm
    assert r.bio.elbow["L"] is d.elbow_l and r.bio.elbow["R"] is d.elbow_r
    assert r.sym.series is d.symmetry
    assert r.style_final == "CRAWL"


def test_demo_data_stays_headless():
    text = (ROOT / "app" / "demo_data.py").read_text(encoding="utf-8")
    assert "PySide6" not in text and "pyqtgraph" not in text


def test_showcase_is_wired_into_home_page():
    text = (ROOT / "app" / "pages" / "home_page.py").read_text(encoding="utf-8")
    assert "btn_demo" in text and "run_showcase" in text


def test_showcase_dialog_degrades_instead_of_crashing():
    text = (ROOT / "app" / "showcase_dialog.py").read_text(encoding="utf-8")
    assert "def run_showcase" in text
    assert text.count("except Exception") >= 2

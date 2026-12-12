# -*- coding: utf-8 -*-
"""تست‌های ارتقای دقت: گیت پرش، ساویتزکی-گلای، اجماع فاز و نمره اعتماد."""
from __future__ import annotations

import numpy as np

import swim_ai as S
from synthetic import make_pose, run_pipeline

ST = S.SignalTools


def _runs(codes: np.ndarray) -> list[int]:
    edges = np.flatnonzero(np.diff(np.asarray(codes)) != 0)
    starts = np.r_[0, edges + 1]
    ends = np.r_[edges, len(codes) - 1]
    return [int(e - s + 1) for s, e in zip(starts, ends)]


# ------------------------------------------------------- Savitzky-Golay
def test_savgol_keeps_trends_and_kills_noise():
    rng = np.random.default_rng(11)
    trend = np.linspace(150.0, 170.0, 240)
    noisy = trend + rng.normal(0, 3.0, 240)
    out = ST.savgol(noisy, 13, 2)
    assert out.shape == noisy.shape
    assert abs(out.mean() - trend.mean()) < 0.5        # no bias ...
    assert np.std(out - trend) < np.std(noisy - trend)  # ... less noise


def test_savgol_preserves_peaks_better_than_moving_average():
    x = np.zeros(240)
    x[120] = 40.0                                      # a sharp stroke peak
    sg = ST.savgol(x, 13, 2)
    ma = ST.smooth(x, 13)
    assert sg[120] > ma[120] > 0                       # SG dulls peaks less
    assert abs(np.argmax(sg) - 120) <= 1               # ... where they belong


def test_savgol_is_nan_aware_and_short_safe():
    x = np.arange(240, dtype=float)
    x[10:14] = np.nan
    out = ST.savgol(x, 13, 2)
    assert np.isnan(out[10:14]).all()                  # NaN stays NaN
    assert np.all(np.isfinite(np.delete(out, slice(10, 14))))
    tiny = np.array([1.0, 2.0, 3.0])
    assert np.array_equal(ST.savgol(tiny, 13, 2), tiny)
    assert np.array_equal(ST.savgol(np.full(240, np.nan), 13, 2),
                          np.full(240, np.nan), equal_nan=True)


# ------------------------------------------------------- velocity gate
def test_velocity_gate_kills_teleports_only():
    rng = np.random.default_rng(3)
    walk = np.cumsum(rng.normal(0, 1.5, (240, 4)), axis=0)
    bad = walk.copy()
    bad[50, 1] += 400.0                                # splash teleport
    bad[200, 3] -= 500.0
    out = ST.velocity_gate(bad, tol=60.0)
    assert np.isnan(out[50, 1]) and np.isnan(out[200, 3])
    # the snap-back frame is suspect too (one endpoint must be wrong) and the
    # pipeline's gap-fill bridges both; everything else stays bit-identical.
    assert np.isnan(out[51, 1]) and np.isnan(out[201, 3])
    good = np.ones_like(out, bool)
    good[[50, 51, 200, 201], [1, 1, 3, 3]] = False
    assert np.array_equal(out[good], walk[good])       # the rest untouched


def test_velocity_gate_is_nan_safe_and_1d_friendly():
    x = np.array([0.0, 1.0, np.nan, 3.0, 500.0, 5.0])
    out = ST.velocity_gate(x, tol=60.0)
    assert out.shape == x.shape and np.isnan(out[2])
    assert np.isnan(out[4]) and out[3] == 3.0          # 3->NaN never triggers


# ------------------------------------------------------- phase debounce
def test_debounce_absorbs_single_frame_flicker():
    codes = np.array([1] * 30 + [2] + [1] * 30, dtype=np.int8)
    out = ST.debounce_runs(codes, min_run=7)
    assert (out == 1).all()
    stable = np.array([1] * 30 + [2] * 30, dtype=np.int8)
    assert np.array_equal(ST.debounce_runs(stable, 7), stable)
    leading = np.array([2, 1] + [1] * 30, dtype=np.int8)
    assert (ST.debounce_runs(leading, 7) == 1).all()


# ------------------------------------------------------- pipeline integration
def test_clean_clip_earns_high_reliability():
    r = run_pipeline(make_pose())
    assert 0.0 <= r.confr.reliability <= 100.0
    assert r.confr.reliability > 70.0
    for arm in "LR":
        assert min(_runs(r.phases.codes[arm])) >= 2   # no 1-frame phases


def test_splashy_clip_scores_lower_but_survives():
    pose = make_pose()
    img = pose.img.copy()
    img[::37, S.L_WR, 0] += 400.0                      # teleports ...
    img[10:25, :, 2] = 0.10                            # ... + blind frames
    pose.img = img
    clean = run_pipeline(make_pose()).confr.reliability
    splashy = run_pipeline(pose).confr.reliability
    assert 0.0 <= splashy < clean                      # honest, lower score
    r = run_pipeline(pose)
    assert np.isfinite(r.bio.elbow["L"]).mean() > 0.8  # still mostly usable


def test_reliability_is_exported_to_json(tmp_path):
    import json

    r = run_pipeline(make_pose())
    out = tmp_path / "r.json"
    S.JsonExporter().export(r, str(out))
    data = json.loads(out.read_text(encoding="ascii"))
    rel = data["summary"]["confidence"]["reliability"]
    assert abs(rel - r.confr.reliability) < 0.05

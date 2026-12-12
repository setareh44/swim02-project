# -*- coding: utf-8 -*-
"""Preloaded benchmark telemetry for the one-click Showcase / Demo mode.

Headless-safe on purpose: numpy only, NO Qt imports, so sponsor demos and
unit tests run anywhere. Every series is deterministic (fixed seed): a 50 m
freestyle swim in a 25 m pool (start glide, two lengths, one turn).

Data contract (consumed by showcase_dialog, and later by the bilingual HUD
and the executive PDF report):
    demo = load_showcase() -> ShowcaseData
    demo.t            (n,) seconds at 30 fps
    demo.velocity     (n,) m/s, instantaneous
    demo.spm          (n,) instantaneous stroke rate
    demo.spm_avg, demo.dps, demo.mean_speed, demo.max_speed  (floats)
    demo.stroke_len   (n,) m, per-frame distance per stroke
    demo.swolf        (n,) per-frame SWOLF estimate
    demo.swolf_laps   [lap1, lap2] official per-length SWOLF
    demo.symmetry     (n,) 0..100 left/right pull symmetry
    demo.elbow_l/r, demo.knee_l/r, demo.roll, demo.pitch      (n,) degrees
    demo.confidence   (n,) 0..1 pose confidence
    demo.low_conf     [(t0, t1), ...] flagged occlusion windows (splashes)
    demo.phases       [PhaseMark, ...] full 0..40 s coverage, FA + EN names
    demo.splits       [SplitMark, ...] 25 m / 50 m cumulative splits
    demo.results_like() -> SimpleNamespace shaped like the real analysis
        result object consumed by charts.chart_* builders
        (pose / perf / strokes / bio / sym / style_final).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace

import numpy as np

FPS: float = 30.0
DURATION_S: float = 40.0
N: int = int(FPS * DURATION_S)

SEED: int = 20260704

#: stroke cycle at the benchmark rate (58 SPM)
SPM_TARGET: float = 58.0
CYCLE_S: float = 60.0 / SPM_TARGET

#: start glide, turn push-off, race finish (seconds)
START_GLIDE_S: float = 2.5
TURN_T: float = 16.5
TURN_GLIDE_S: float = 1.5
FINISH_T: float = 33.0

#: stroke phases inside one arm cycle: (fa, en, seconds); sums to CYCLE_S
CYCLE_PHASES: tuple[tuple[str, str, float], ...] = (
    ("گرفتن آب", "Catch", 0.22),
    ("کشش", "Pull", 0.30),
    ("فشار / پایان", "Push / Finish", 0.22),
    ("بازیابی", "Recovery", round(CYCLE_S - 0.74, 4)),
)

#: brief underwater occlusions (splash / refraction): flagged, not spiky
LOW_CONF_WINDOWS: tuple[tuple[float, float], ...] = (
    (9.0, 9.6),
    (24.0, 24.9),
)


@dataclass(frozen=True)
class PhaseMark:
    t0: float
    t1: float
    fa: str
    en: str


@dataclass(frozen=True)
class SplitMark:
    dist_m: int
    cum_s: float
    v_ms: float


@dataclass
class ShowcaseData:
    t: np.ndarray
    velocity: np.ndarray
    spm: np.ndarray
    spm_avg: float
    stroke_len: np.ndarray
    sl_mean: float
    dps: float
    mean_speed: float
    max_speed: float
    swolf: np.ndarray
    swolf_laps: list[int]
    symmetry: np.ndarray
    sym_score: float
    elbow_l: np.ndarray
    elbow_r: np.ndarray
    knee_l: np.ndarray
    knee_r: np.ndarray
    roll: np.ndarray
    pitch: np.ndarray
    confidence: np.ndarray
    low_conf: list[tuple[float, float]]
    phases: list[PhaseMark]
    splits: list[SplitMark]
    stroke_count: int
    eff_idx: np.ndarray = field(repr=False)

    @property
    def fps(self) -> float:
        return FPS

    @property
    def n(self) -> int:
        return int(self.t.size)

    def phase_at(self, t: float) -> PhaseMark:
        """Phase mark active at second t (demo clock loops 0..40)."""
        t = float(t) % DURATION_S
        for ph in self.phases:
            if ph.t0 <= t < ph.t1:
                return ph
        return self.phases[-1]

    def results_like(self) -> SimpleNamespace:
        """Adapter shaped like the real pipeline result for charts.*."""
        return SimpleNamespace(
            pose=SimpleNamespace(n=self.n, fps=self.fps),
            perf=SimpleNamespace(
                speed=self.velocity,
                mean_speed=self.mean_speed,
                max_speed=self.max_speed,
                swolf=self.swolf,
                eff_idx=self.eff_idx,
                stroke_len=self.stroke_len,
                sl_mean=self.sl_mean,
            ),
            strokes=SimpleNamespace(
                spm_inst=self.spm,
                spm_avg=self.spm_avg,
                count=self.stroke_count,
            ),
            bio=SimpleNamespace(
                elbow={"L": self.elbow_l, "R": self.elbow_r},
                knee={"L": self.knee_l, "R": self.knee_r},
                roll=self.roll,
                pitch=self.pitch,
            ),
            sym=SimpleNamespace(series=self.symmetry, score=self.sym_score),
            style_final="CRAWL",
        )


def _cycles(a: float, b: float) -> list[PhaseMark]:
    """Stroke cycles stretched to cover [a, b] with no gaps (demo clock)."""
    span = b - a
    n = max(1, int(round(span / CYCLE_S)))
    scale = span / (n * CYCLE_S)
    out: list[PhaseMark] = []
    cursor = a
    for _ in range(n):
        for fa, en, dur in CYCLE_PHASES:
            d = dur * scale
            out.append(PhaseMark(cursor, cursor + d, fa, en))
            cursor += d
    out[-1] = PhaseMark(out[-1].t0, b, out[-1].fa, out[-1].en)  # no float dust
    return out


def _build_phases() -> list[PhaseMark]:
    turn_end = TURN_T + TURN_GLIDE_S
    return ([PhaseMark(0.0, START_GLIDE_S, "سر خوردن", "Streamline Glide")]
            + _cycles(START_GLIDE_S, TURN_T)
            + [PhaseMark(TURN_T, turn_end,
                          "برگشت + سر خوردن", "Turn + Glide")]
            + _cycles(turn_end, FINISH_T)
            + [PhaseMark(FINISH_T, DURATION_S,
                          "پایان + شنای آرام", "Finish + Easy")])


def load_showcase() -> ShowcaseData:
    """Build the deterministic benchmark swim (pure numpy, no I/O)."""
    rng = np.random.default_rng(SEED)
    t = np.arange(N) / FPS
    w = 2.0 * np.pi * t / CYCLE_S          # stroke-cycle angle

    glide = ((t < START_GLIDE_S)
             | ((t >= TURN_T) & (t < TURN_T + TURN_GLIDE_S))
             | (t >= FINISH_T))

    # -- velocity: base cruise + stroke surge + push-off spikes ---------------
    v = (1.52 + 0.07 * np.sin(w)
         + 0.60 * np.exp(-t / 0.8) * (t < START_GLIDE_S)
         + 0.55 * np.exp(-(t - TURN_T) / 0.7)
         * ((t >= TURN_T) & (t < TURN_T + TURN_GLIDE_S + 1.0)))
    v[t >= FINISH_T] = 1.30 + 0.03 * np.sin(w[t >= FINISH_T])
    v = v + rng.normal(0.0, 0.015, N)
    v = np.clip(v, 0.5, 3.0)

    # -- stroke rate ----------------------------------------------------------
    spm = 58.0 + 2.0 * np.sin(2.0 * np.pi * t / 9.0) + rng.normal(0, 0.7, N)
    spm = np.clip(spm, 45.0, 72.0)
    spm_avg = float(np.mean(spm[(t >= START_GLIDE_S) & (t < FINISH_T)]))

    mean_speed = float(np.mean(v[(t >= START_GLIDE_S) & (t < FINISH_T)]))
    stroke_len = v * 60.0 / spm
    sl_mean = float(np.mean(stroke_len[(t >= START_GLIDE_S) & (t < FINISH_T)]))
    dps = float(mean_speed * 60.0 / spm_avg)

    # -- SWOLF per 25 m length: seconds + strokes ------------------------------
    strokes1 = int(round((TURN_T - START_GLIDE_S) / CYCLE_S))
    strokes2 = int(round((FINISH_T - TURN_T - TURN_GLIDE_S) / CYCLE_S))
    lap1 = int(round((TURN_T - START_GLIDE_S) + strokes1))
    lap2 = int(round((FINISH_T - TURN_T - TURN_GLIDE_S) + strokes2))
    swolf = np.full(N, float(lap1))
    swolf[t >= TURN_T] = float(lap2)
    swolf = swolf + rng.normal(0.0, 0.35, N)

    # -- symmetry L/R ----------------------------------------------------------
    symmetry = (88.0 + 3.0 * np.sin(2.0 * np.pi * t / 11.0 + 1.0)
                + rng.normal(0, 1.4, N))
    symmetry = np.clip(symmetry, 70.0, 99.0)

    # -- joint angles: arms alternate (right leads by half a cycle) ------------
    el_l = 158.0 + 11.0 * np.sin(w) + rng.normal(0, 1.1, N)
    el_r = 158.0 + 11.0 * np.sin(w + np.pi) + rng.normal(0, 1.1, N)
    el_l[glide] = 170.0 + rng.normal(0, 0.8, int(glide.sum()))
    el_r[glide] = 170.0 + rng.normal(0, 0.8, int(glide.sum()))

    kick = 2.0 * np.pi * t / (CYCLE_S / 6.0)      # 6-beat kick
    kn_l = 56.0 + 8.0 * np.sin(kick) + rng.normal(0, 1.0, N)
    kn_r = 56.0 + 8.0 * np.sin(kick + np.pi) + rng.normal(0, 1.0, N)
    kn_l[glide] = 10.0 + rng.normal(0, 0.6, int(glide.sum()))
    kn_r[glide] = 10.0 + rng.normal(0, 0.6, int(glide.sum()))

    roll = 27.0 * np.sin(w + 0.6) + rng.normal(0, 0.9, N)
    roll[glide] = 5.0 + rng.normal(0, 0.5, int(glide.sum()))
    pitch = 2.5 + 1.2 * np.sin(2.0 * w) + rng.normal(0, 0.4, N)
    pitch[glide] = rng.normal(0, 0.4, int(glide.sum()))

    # -- pose confidence with two flagged (not spiky) dips --------------------
    conf = 0.94 + rng.normal(0, 0.015, N)
    for a, b in LOW_CONF_WINDOWS:
        m = (t >= a) & (t < b)
        conf[m] = 0.55 + rng.normal(0, 0.03, int(m.sum()))
    conf = np.clip(conf, 0.0, 0.99)

    eff_idx = np.clip(stroke_len * (symmetry / 100.0) * 20.0, 5.0, 60.0)

    phases = _build_phases()
    stroke_count = sum(1 for p in phases if p.en == "Pull")
    splits = [SplitMark(25, TURN_T, 25.0 / (TURN_T - 0.0)),
              SplitMark(50, FINISH_T, 25.0 / (FINISH_T - TURN_T))]

    return ShowcaseData(
        t=t, velocity=v, spm=spm, spm_avg=spm_avg,
        stroke_len=stroke_len, sl_mean=sl_mean, dps=dps,
        mean_speed=mean_speed, max_speed=float(v.max()),
        swolf=swolf, swolf_laps=[lap1, lap2],
        symmetry=symmetry, sym_score=float(np.mean(symmetry)),
        elbow_l=el_l, elbow_r=el_r, knee_l=kn_l, knee_r=kn_r,
        roll=roll, pitch=pitch, confidence=conf,
        low_conf=list(LOW_CONF_WINDOWS), phases=phases, splits=splits,
        stroke_count=stroke_count, eff_idx=eff_idx,
    )

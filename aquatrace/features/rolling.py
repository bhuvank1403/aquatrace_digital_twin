"""Past-only causal rolling buffers, irregular-grid derivatives, and detrended noise estimators."""

from __future__ import annotations

import math
from collections import deque

import numpy as np


class CausalTimeWindowBuffer:
    """Bounded chronological buffer retaining strictly valid observations inside [t - window_days, t]."""

    def __init__(self, window_days: float) -> None:
        if not math.isfinite(window_days) or window_days <= 0.0:
            raise ValueError(f"window_days must be finite and > 0, got {window_days!r}")
        self.window_days = float(window_days)
        self.reset()

    def reset(self) -> None:
        self._items: deque[tuple[float, float]] = deque()
        self._last_timestamp: float | None = None

    def prune(self, current_time_days: float) -> None:
        cutoff = float(current_time_days) - self.window_days
        while self._items and self._items[0][0] < cutoff - 1e-12:
            self._items.popleft()

    def append(self, timestamp_days: float, value: float) -> None:
        t = float(timestamp_days)
        v = float(value)
        if self._last_timestamp is not None and t <= self._last_timestamp + 1e-12:
            return
        self._last_timestamp = t
        self._items.append((t, v))
        self.prune(t)

    def count(self) -> int:
        return len(self._items)

    def values(self) -> list[float]:
        return [v for _, v in self._items]

    def items(self) -> list[tuple[float, float]]:
        return list(self._items)

    def mean(self) -> float | None:
        if not self._items:
            return None
        return float(np.mean([v for _, v in self._items]))

    def std(self) -> float | None:
        if len(self._items) < 2:
            return None
        return float(np.std([v for _, v in self._items], ddof=1))

    def max_value(self) -> float | None:
        if not self._items:
            return None
        return float(max(v for _, v in self._items))


def time_aware_rate(
    t_prev: float | None,
    v_prev: float | None,
    t_curr: float,
    v_curr: float,
) -> float | None:
    """Backward first derivative dv/dt over elapsed time t_curr - t_prev."""
    if t_prev is None or v_prev is None:
        return None
    dt = float(t_curr) - float(t_prev)
    if dt <= 1e-12:
        return None
    return (float(v_curr) - float(v_prev)) / dt


def irregular_midpoint_acceleration(
    t0: float,
    v0: float,
    t1: float,
    v1: float,
    t2: float,
    v2: float,
) -> float | None:
    """Exact second derivative using midpoint timestamps of successive backward rates."""
    dt1 = float(t1) - float(t0)
    dt2 = float(t2) - float(t1)
    if dt1 <= 1e-12 or dt2 <= 1e-12:
        return None
    r1 = (float(v1) - float(v0)) / dt1
    r2 = (float(v2) - float(v1)) / dt2
    mid1 = 0.5 * (float(t0) + float(t1))
    mid2 = 0.5 * (float(t1) + float(t2))
    mid_dt = mid2 - mid1
    if mid_dt <= 1e-12:
        return None
    return (r2 - r1) / mid_dt


class CausalDetrendedNoiseEstimator:
    """Causal high-frequency sensor noise estimator via irregular-grid second differences.

    Linear hydraulic transients yield identically 0 second differences, preventing
    deterministic drawdown slopes from being double-counted as sensor measurement noise.
    Uses robust MAD scaling (1.4826 * median(|d_norm|)) for >= 5 differences so isolated
    spikes do not arbitrarily explode baseline noise estimates, with RMS fallback for 2..4.
    """

    def __init__(self, window_days: float) -> None:
        if not math.isfinite(window_days) or window_days <= 0.0:
            raise ValueError("window_days must be > 0.")
        self.window_days = float(window_days)
        self.reset()

    def reset(self) -> None:
        self._triples: deque[tuple[float, float]] = deque(maxlen=3)
        self._norm_diffs: deque[tuple[float, float]] = deque()
        self._last_time: float | None = None

    def prune(self, current_time_days: float) -> None:
        cutoff = float(current_time_days) - self.window_days
        while self._norm_diffs and self._norm_diffs[0][0] < cutoff - 1e-12:
            self._norm_diffs.popleft()

    def update(self, timestamp_days: float, value: float | None) -> float | None:
        t = float(timestamp_days)
        if self._last_time is not None and t <= self._last_time + 1e-12:
            return self.estimate()
        self._last_time = t
        self.prune(t)
        if value is None or not math.isfinite(float(value)):
            return self.estimate()

        self._triples.append((t, float(value)))
        if len(self._triples) == 3:
            (t0, y0), (t1, y1), (t2, y2) = self._triples
            h1 = t1 - t0
            h2 = t2 - t1
            if h1 > 1e-12 and h2 > 1e-12:
                r = h2 / h1
                d2 = y2 - (1.0 + r) * y1 + r * y0
                norm_factor = math.sqrt(1.0 + (1.0 + r) ** 2 + r**2)
                self._norm_diffs.append((t2, d2 / norm_factor))
        return self.estimate()

    def estimate(self) -> float | None:
        n = len(self._norm_diffs)
        if n < 2:
            return None
        vals = np.array([abs(d) for _, d in self._norm_diffs], dtype=np.float64)
        if n >= 5:
            # Zero-mean Gaussian normalized second differences have E[|Z|] and median(|Z|)=0.67449*sigma
            return float(np.median(vals) / 0.67448975)
        return float(math.sqrt(float(np.mean(np.square(vals)))))


class CausalPrePumpingBaselineTracker:
    """Strict causal pre-pumping baseline tracker using quiescent zero-flow periods only.

    For `baseline_mode == "configured_initial_head"`, returns the configured prior directly.
    For `baseline_mode == "measured_pre_pumping"`, accumulates ONLY valid, non-stale water-level
    observations collected strictly before active registered pumping begins and inside
    `[0, measured_baseline_window_days]` when all monitored flows are confirmed 0.0 m^3/day.
    """

    def __init__(
        self,
        baseline_mode: str,
        initial_head_m: float,
        measured_window_days: float,
        timestep_days: float,
        stale_limit_days: float,
        min_samples: int = 2,
    ) -> None:
        self.baseline_mode = baseline_mode
        self.initial_head_m = float(initial_head_m)
        self.measured_window_days = float(measured_window_days)
        self.timestep_days = float(timestep_days)
        self.stale_limit_days = float(stale_limit_days)
        max_possible = max(1, int(math.floor(self.measured_window_days / self.timestep_days + 1e-9)) + 1)
        self.required_samples = min(int(min_samples), max_possible)
        self.reset([])

    def reset(self, point_ids: list[str] | tuple[str, ...]) -> None:
        self._samples: dict[str, list[float]] = {p: [] for p in point_ids}
        self._locked: dict[str, float | None] = {p: None for p in point_ids}
        self._pumping_started: dict[str, bool] = {p: False for p in point_ids}
        self._last_wl_t: dict[str, float | None] = {p: None for p in point_ids}
        self._evaluated_insufficient: dict[str, bool] = {p: False for p in point_ids}

    def update(
        self,
        pt_id: str,
        t_days: float,
        wl_status_name: str,
        head_m: float | None,
        all_flows_confirmed_zero: bool,
        any_flow_active: bool,
    ) -> tuple[float | None, bool, str]:
        if self.baseline_mode == "configured_initial_head":
            return self.initial_head_m, True, "configured_initial_head prior"

        if self._locked.get(pt_id) is not None:
            return self._locked[pt_id], True, "locked causal measured_pre_pumping baseline"
        if self._evaluated_insufficient.get(pt_id, False):
            return None, False, "measured_pre_pumping baseline unavailable (insufficient quiescent samples)"

        if any_flow_active:
            self._pumping_started[pt_id] = True

        samples = self._samples.setdefault(pt_id, [])
        if not self._pumping_started.get(pt_id, False) and t_days <= self.measured_window_days + 1e-12:
            if all_flows_confirmed_zero and wl_status_name == "VALID" and head_m is not None:
                prev_t = self._last_wl_t.get(pt_id)
                is_stale = prev_t is not None and (t_days - prev_t) > self.stale_limit_days + 1e-12
                self._last_wl_t[pt_id] = t_days
                if not is_stale:
                    samples.append(float(head_m))
            if len(samples) >= self.required_samples:
                return (
                    float(sum(samples) / len(samples)),
                    True,
                    "accumulating measured_pre_pumping baseline (zero registered flow)",
                )
            return None, False, "insufficient valid quiescent pre-pumping baseline samples"

        # Pre-pumping period ended (either pumping started or window elapsed)
        if len(samples) >= self.required_samples:
            val = float(sum(samples) / len(samples))
            self._locked[pt_id] = val
            return val, True, "locked causal measured_pre_pumping baseline (zero registered flow)"

        self._evaluated_insufficient[pt_id] = True
        return None, False, "measured_pre_pumping baseline unavailable (insufficient quiescent samples)"

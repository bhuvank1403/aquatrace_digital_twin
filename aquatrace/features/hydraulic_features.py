"""Causal hydraulic head, drawdown, slope, acceleration, and detrended noise features."""

from __future__ import annotations

from aquatrace.features.rolling import (
    CausalDetrendedNoiseEstimator,
    CausalTimeWindowBuffer,
    irregular_midpoint_acceleration,
    time_aware_rate,
)
from aquatrace.schemas.telemetry import ChannelStatus


class HydraulicFeatureExtractor:
    """Maintains causal hydraulic history and computes features for one observation point."""

    def __init__(self, point_id: str, window_days: float = 0.25) -> None:
        self.point_id = str(point_id)
        self.window_days = float(window_days)
        self.reset()

    def reset(self) -> None:
        self._head_buf = CausalTimeWindowBuffer(self.window_days)
        self._dd_buf = CausalTimeWindowBuffer(self.window_days)
        self._noise_est = CausalDetrendedNoiseEstimator(self.window_days)
        self._last_valid_points: list[tuple[float, float]] = []

    def update(
        self,
        timestamp_days: float,
        wl_status: ChannelStatus,
        head_m: float | None,
        baseline_head_m: float | None,
    ) -> tuple[dict[str, float | None], dict[str, bool], dict[str, list[str]], int]:
        t = float(timestamp_days)
        self._head_buf.prune(t)
        self._dd_buf.prune(t)
        noise_est = self._noise_est.update(t, head_m if wl_status == ChannelStatus.VALID else None)

        feats: dict[str, float | None] = {
            "observed_head_m": None,
            "drawdown_m": None,
            "head_change_m": None,
            "drawdown_rate_m_per_day": None,
            "drawdown_acceleration_m_per_day2": None,
            "rolling_head_mean_m": self._head_buf.mean(),
            "rolling_head_std_m": self._head_buf.std(),
            "rolling_drawdown_mean_m": self._dd_buf.mean(),
            "max_observed_drawdown_m": self._dd_buf.max_value(),
            "detrended_noise_std_m": noise_est,
        }
        valid: dict[str, bool] = {k: False for k in feats}
        prov: dict[str, list[str]] = {k: [] for k in feats}
        wl_src = f"{self.point_id}:water_level"

        if self._head_buf.mean() is not None:
            valid["rolling_head_mean_m"] = True
            prov["rolling_head_mean_m"] = [wl_src]
        if self._head_buf.std() is not None:
            valid["rolling_head_std_m"] = True
            prov["rolling_head_std_m"] = [wl_src]
        if self._dd_buf.mean() is not None:
            valid["rolling_drawdown_mean_m"] = True
            prov["rolling_drawdown_mean_m"] = [wl_src]
        if self._dd_buf.max_value() is not None:
            valid["max_observed_drawdown_m"] = True
            prov["max_observed_drawdown_m"] = [wl_src]
        if noise_est is not None:
            valid["detrended_noise_std_m"] = True
            prov["detrended_noise_std_m"] = [wl_src]

        if wl_status != ChannelStatus.VALID or head_m is None:
            return feats, valid, prov, self._head_buf.count()

        h = float(head_m)
        self._head_buf.append(t, h)
        feats["observed_head_m"] = h
        valid["observed_head_m"] = True
        prov["observed_head_m"] = [wl_src]

        if baseline_head_m is not None:
            dd = float(baseline_head_m) - h
            self._dd_buf.append(t, dd)
            feats["drawdown_m"] = dd
            valid["drawdown_m"] = True
            prov["drawdown_m"] = [wl_src, "context:baseline_head"]

        # Recompute rolling stats immediately including current sample
        for k, val in (
            ("rolling_head_mean_m", self._head_buf.mean()),
            ("rolling_head_std_m", self._head_buf.std()),
            ("rolling_drawdown_mean_m", self._dd_buf.mean()),
            ("max_observed_drawdown_m", self._dd_buf.max_value()),
        ):
            feats[k] = val
            valid[k] = val is not None
            if val is not None:
                prov[k] = [wl_src]

        if self._last_valid_points:
            prev_t, prev_h = self._last_valid_points[-1]
            feats["head_change_m"] = h - prev_h
            valid["head_change_m"] = True
            prov["head_change_m"] = [wl_src]
            # Drawdown rate = -dH/dt (positive means drawdown increasing)
            d_h_rate = time_aware_rate(prev_t, prev_h, t, h)
            if d_h_rate is not None:
                feats["drawdown_rate_m_per_day"] = -d_h_rate
                valid["drawdown_rate_m_per_day"] = True
                prov["drawdown_rate_m_per_day"] = [wl_src]

        self._last_valid_points.append((t, h))
        if len(self._last_valid_points) > 3:
            self._last_valid_points.pop(0)

        if len(self._last_valid_points) == 3:
            (t0, h0), (t1, h1), (t2, h2) = self._last_valid_points
            h_acc = irregular_midpoint_acceleration(t0, h0, t1, h1, t2, h2)
            if h_acc is not None:
                feats["drawdown_acceleration_m_per_day2"] = -h_acc
                valid["drawdown_acceleration_m_per_day2"] = True
                prov["drawdown_acceleration_m_per_day2"] = [wl_src]

        return feats, valid, prov, self._head_buf.count()

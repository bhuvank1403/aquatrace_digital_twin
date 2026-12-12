"""Episode-based borewell hydraulic fingerprinting (statistical & physical normal envelopes)."""

from __future__ import annotations

import math
from typing import Sequence

import numpy as np

from aquatrace.schemas.detection import BorewellFingerprint, HydraulicResidualFrame
from aquatrace.schemas.simulation import ObservableSimulationContext
from aquatrace.schemas.telemetry import CausalFeatureSet


def _interpolate_curve(times: list[float], values: list[float], grid: np.ndarray) -> np.ndarray | None:
    if len(times) < 2:
        return None
    t_arr = np.asarray(times, dtype=np.float64)
    v_arr = np.asarray(values, dtype=np.float64)
    return np.interp(grid, t_arr, v_arr)


class FingerprintEngine:
    """Learns normal drawdown and recovery trajectories from multiple normal simulation episodes.

    Explicit caveat: Hydraulic fingerprints depend on pumping rate, duration, aquifer priors,
    and sensor placement; they do NOT establish universally unique borewell identity.
    """

    def __init__(self, reference_rate_m3_per_day: float = 180.0, n_grid: int = 25) -> None:
        self.reference_rate_m3_per_day = float(reference_rate_m3_per_day)
        self.n_grid = int(n_grid)
        self.fingerprint: BorewellFingerprint | None = None

    def fit_from_episodes(
        self,
        context: ObservableSimulationContext,
        episodes: Sequence[tuple[list[dict[str, CausalFeatureSet]], list[HydraulicResidualFrame]]],
        target_point_id: str | None = None,
    ) -> BorewellFingerprint:
        if not episodes:
            raise ValueError("At least one complete normal episode is required to build a fingerprint.")
        pt_id = target_point_id or (
            context.piezometers[0].piezometer_id
            if context.piezometers
            else context.monitored_wells[0].well_id
        )
        well_id = context.monitored_wells[0].well_id if context.monitored_wells else pt_id

        grid = np.linspace(0.0, 1.0, self.n_grid, dtype=np.float64)
        dd_curves: list[np.ndarray] = []
        rec_curves: list[np.ndarray] = []

        for feat_frames, res_frames in episodes:
            if not res_frames:
                continue
            max_t = max(r.timestamp_days for r in res_frames) or 1.0
            ts_dd: list[float] = []
            vs_dd: list[float] = []
            ts_rec: list[float] = []
            vs_rec: list[float] = []

            for f_map, r_frame in zip(feat_frames, res_frames):
                pt_r = r_frame.points.get(pt_id)
                pt_f = f_map.get(pt_id)
                if pt_r is None or not pt_r.residual_available or pt_r.observed_drawdown_m is None:
                    continue
                norm_t = pt_r.timestamp_days / max_t
                # Normalize drawdown linearly by reference rate ratio where positive pumping occurred
                if pt_r.expected_drawdown_m is not None and pt_r.expected_drawdown_m > 0.01:
                    scale = max(0.1, pt_r.expected_drawdown_m)
                    ts_dd.append(norm_t)
                    vs_dd.append(pt_r.observed_drawdown_m / scale)
                if pt_f is not None and pt_f.feature_validity.get("recovery_completeness_pct", False):
                    rec_pct = pt_f.features.get("recovery_completeness_pct")
                    if rec_pct is not None:
                        ts_rec.append(norm_t)
                        vs_rec.append(rec_pct / 100.0)

            c_dd = _interpolate_curve(ts_dd, vs_dd, grid)
            if c_dd is not None:
                dd_curves.append(c_dd)
            c_rec = _interpolate_curve(ts_rec, vs_rec, grid)
            if c_rec is not None:
                rec_curves.append(c_rec)

        if dd_curves:
            arr = np.vstack(dd_curves)
            mean_dd = np.mean(arr, axis=0)
            std_dd = np.maximum(0.05, np.std(arr, axis=0, ddof=1) if len(dd_curves) > 1 else np.full_like(mean_dd, 0.1))
        else:
            mean_dd = np.ones(self.n_grid, dtype=np.float64)
            std_dd = np.full(self.n_grid, 0.1, dtype=np.float64)

        if rec_curves:
            arr_r = np.vstack(rec_curves)
            mean_rec = np.mean(arr_r, axis=0)
            std_rec = np.maximum(0.05, np.std(arr_r, axis=0, ddof=1) if len(rec_curves) > 1 else np.full_like(mean_rec, 0.1))
        else:
            mean_rec = np.linspace(0.0, 1.0, self.n_grid, dtype=np.float64)
            std_rec = np.full(self.n_grid, 0.15, dtype=np.float64)

        fp = BorewellFingerprint(
            well_id=well_id,
            reference_rate_m3_per_day=self.reference_rate_m3_per_day,
            elapsed_pumping_grid_days=grid.tolist(),
            mean_drawdown_m=mean_dd.tolist(),
            std_drawdown_m=std_dd.tolist(),
            mean_recovery_fraction=mean_rec.tolist(),
            std_recovery_fraction=std_rec.tolist(),
            episode_count=len(episodes),
            assumptions=[
                "Normalized drawdown ratio s_observed / s_expected across normal simulated episodes.",
                "Rate and duration dependence prevents comparing unscaled raw drawdowns directly.",
                "Hydraulic fingerprints are statistical response bands, NOT universally unique borewell IDs.",
            ],
        )
        self.fingerprint = fp
        return fp

    def score_step(
        self,
        expected_drawdown_m: float | None,
        observed_drawdown_m: float | None,
        progress_fraction: float,
    ) -> float | None:
        """Compute standardized dimensionless fingerprint deviation z-score (None if unavailable)."""
        if self.fingerprint is None:
            return None
        if expected_drawdown_m is None or observed_drawdown_m is None or expected_drawdown_m <= 0.02:
            return None
        grid = np.asarray(self.fingerprint.elapsed_pumping_grid_days, dtype=np.float64)
        means = np.asarray(self.fingerprint.mean_drawdown_m, dtype=np.float64)
        stds = np.asarray(self.fingerprint.std_drawdown_m, dtype=np.float64)
        p = min(1.0, max(0.0, float(progress_fraction)))
        mu = float(np.interp(p, grid, means))
        sigma = max(0.05, float(np.interp(p, grid, stds)))
        ratio = float(observed_drawdown_m) / float(expected_drawdown_m)
        return abs(ratio - mu) / sigma

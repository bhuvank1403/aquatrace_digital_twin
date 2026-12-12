"""Post-pumping recovery assessment and uncertainty-bounded expected forecast."""

from __future__ import annotations

import math

import numpy as np

from aquatrace.hydraulics.superposition import evaluate_points_hydraulics
from aquatrace.schemas.detection import (
    ExpectedResponseStatus,
    PointExpectedResponseAndResidual,
    RecoveryAssessment,
    RecoveryPhase,
)
from aquatrace.schemas.simulation import ObservableSimulationContext
from aquatrace.schemas.telemetry import CausalFeatureSet
from aquatrace.schemas.wells import WellConfig


class RecoveryMonitor:
    """Evaluates causal post-cessation recovery metrics and forward projection bounds."""

    def __init__(self, context: ObservableSimulationContext, min_cessation_dd_m: float = 0.05) -> None:
        if not isinstance(context, ObservableSimulationContext):
            raise TypeError("RecoveryMonitor requires ObservableSimulationContext.")
        self.context = context.model_copy(deep=True)
        self.min_cessation_dd_m = float(min_cessation_dd_m)

    def assess(
        self,
        timestamp_days: float,
        feature_set: CausalFeatureSet | None,
        residual_point: PointExpectedResponseAndResidual | None,
        reconstructed_wells: list[WellConfig],
        forecast_horizon_days: float = 1.5,
    ) -> RecoveryAssessment:
        t = float(timestamp_days)
        pt_id = residual_point.point_id if residual_point is not None else (
            feature_set.point_id if feature_set is not None else "unknown"
        )

        if feature_set is None or residual_point is None:
            return RecoveryAssessment(timestamp_days=t, point_id=pt_id, phase=RecoveryPhase.UNAVAILABLE)

        if residual_point.status in (
            ExpectedResponseStatus.UNAVAILABLE_MISSING_FLOW,
            ExpectedResponseStatus.UNAVAILABLE_FLOW_GAP,
            ExpectedResponseStatus.UNAVAILABLE_MISSING_HEAD,
            ExpectedResponseStatus.UNAVAILABLE_BASELINE,
        ):
            return RecoveryAssessment(timestamp_days=t, point_id=pt_id, phase=RecoveryPhase.UNAVAILABLE)

        elapsed_rec = feature_set.features.get("elapsed_recovery_days")
        rec_rate = feature_set.features.get("recovery_rate_m_per_day")
        rec_pct = feature_set.features.get("recovery_completeness_pct")

        if elapsed_rec is None:
            return RecoveryAssessment(
                timestamp_days=t,
                point_id=pt_id,
                phase=RecoveryPhase.NOT_RECOVERING,
                pre_pumping_baseline_head_m=residual_point.baseline_head_m,
                remaining_drawdown_m=residual_point.observed_drawdown_m,
                expected_remaining_drawdown_m=residual_point.expected_drawdown_m,
                recovery_deviation_m=residual_point.head_residual_m,
            )

        obs_dd = residual_point.observed_drawdown_m
        exp_dd = residual_point.expected_drawdown_m
        res_m = residual_point.head_residual_m
        sigma_r = residual_point.residual_uncertainty_m

        if rec_pct is not None and rec_pct >= 90.0 and (res_m is None or sigma_r is None or res_m < 2.5 * sigma_r):
            phase = RecoveryPhase.RECOVERED
        elif res_m is not None and sigma_r is not None and res_m > 3.0 * sigma_r:
            phase = RecoveryPhase.DISTURBED_RECOVERY
        else:
            phase = RecoveryPhase.ACTIVE_RECOVERY

        # Forward model projection assuming zero future pumping beyond time t
        pt_coords = self._lookup_coords(pt_id)
        f_times: list[float] = []
        f_exp: list[float] = []
        f_low: list[float] = []
        f_hi: list[float] = []
        t50 = t80 = t90 = None
        forecast_ok = False

        if pt_coords is not None and exp_dd is not None and exp_dd >= self.min_cessation_dd_m:
            px, py = pt_coords
            grid_dt = np.linspace(0.0, forecast_horizon_days, 25, dtype=np.float64)
            pt_aq_id = self._lookup_aquifer_id(pt_id)
            aq = self.context.aquifer.as_aquifer_config_for_layer(pt_aq_id)
            default_aq = self.context.aquifer.default_aquifer_id
            well_aq_map = {w.well_id: (w.aquifer_layer_id or default_aq) for w in self.context.monitored_wells}
            aq_wells = [w for w in reconstructed_wells if well_aq_map.get(w.well_id, default_aq) == pt_aq_id]
            aq_fast = aq.model_copy(update={"transmissivity_m2_per_day": aq.transmissivity_m2_per_day * 1.15, "storativity": aq.storativity * 0.85})
            aq_slow = aq.model_copy(update={"transmissivity_m2_per_day": max(1e-6, aq.transmissivity_m2_per_day * 0.85), "storativity": min(0.999, aq.storativity * 1.15)})

            dd0 = exp_dd
            for dt_f in grid_dt:
                tf = t + float(dt_f)
                s_nom = float(evaluate_points_hydraulics(aq_wells, [px], [py], tf, aq)["total_drawdown_m"][0])  # type: ignore[index]
                s_lo = float(evaluate_points_hydraulics(aq_wells, [px], [py], tf, aq_fast)["total_drawdown_m"][0])  # type: ignore[index]
                s_hi = float(evaluate_points_hydraulics(aq_wells, [px], [py], tf, aq_slow)["total_drawdown_m"][0])  # type: ignore[index]
                f_times.append(round(tf, 6))
                f_exp.append(s_nom)
                f_low.append(min(s_nom, s_lo, s_hi))
                f_hi.append(max(s_nom, s_lo, s_hi))
                frac_rec = 1.0 - (s_nom / dd0) if dd0 > 1e-9 else 0.0
                if t50 is None and frac_rec >= 0.50:
                    t50 = float(dt_f)
                if t80 is None and frac_rec >= 0.80:
                    t80 = float(dt_f)
                if t90 is None and frac_rec >= 0.90:
                    t90 = float(dt_f)
            forecast_ok = True

        return RecoveryAssessment(
            timestamp_days=t,
            point_id=pt_id,
            phase=phase,
            pre_pumping_baseline_head_m=residual_point.baseline_head_m,
            remaining_drawdown_m=obs_dd,
            recovery_rate_m_per_day=rec_rate,
            recovery_percentage=rec_pct,
            expected_remaining_drawdown_m=exp_dd,
            recovery_deviation_m=res_m,
            time_to_50pct_days=t50,
            time_to_80pct_days=t80,
            time_to_90pct_days=t90,
            forecast_available=forecast_ok,
            forecast_assumptions=[
                "Assumes zero future registered or external pumping after forecast origin t.",
                "Sensitivity bounds vary T and S by +-15% (synthetic prior envelope).",
                "Short-term potentiometric pressure recovery does NOT measure long-term aquifer recharge.",
            ],
            forecast_times_days=f_times,
            forecast_expected_drawdown_m=f_exp,
            forecast_lower_drawdown_m=f_low,
            forecast_upper_drawdown_m=f_hi,
        )

    def _lookup_aquifer_id(self, point_id: str) -> str:
        default_aq = self.context.aquifer.default_aquifer_id
        for w in self.context.monitored_wells:
            if w.well_id == point_id:
                return w.aquifer_layer_id or default_aq
        for p in self.context.piezometers:
            if p.piezometer_id == point_id:
                return p.aquifer_layer_id or default_aq
        return default_aq

    def _lookup_coords(self, point_id: str) -> tuple[float, float] | None:
        for w in self.context.monitored_wells:
            if w.well_id == point_id:
                return w.x_m, w.y_m
        for p in self.context.piezometers:
            if p.piezometer_id == point_id:
                return p.x_m, p.y_m
        return None

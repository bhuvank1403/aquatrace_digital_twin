"""Layer D physics-based expected hydraulic response, canonical residuals, and uncertainty engine."""

from __future__ import annotations

import math
from typing import Sequence

from aquatrace.detection.uncertainty import propagate_expected_response_uncertainty
from aquatrace.features.pumping_features import DEFAULT_ACTIVE_CURRENT_THRESHOLD_A
from aquatrace.features.rolling import (
    CausalDetrendedNoiseEstimator,
    CausalPrePumpingBaselineTracker,
    CausalTimeWindowBuffer,
    time_aware_rate,
)
from aquatrace.hydraulics.superposition import evaluate_points_hydraulics
from aquatrace.schemas.detection import (
    ExpectedResponseStatus,
    ExpectedResponseUncertaintyConfig,
    HydraulicResidualFrame,
    PointExpectedResponseAndResidual,
)
from aquatrace.schemas.ground_truth import GroundTruthSnapshot, HydraulicFieldSnapshot
from aquatrace.schemas.simulation import (
    ObservableSimulationContext,
    ObservableWellView,
    SimulationConfig,
)
from aquatrace.schemas.telemetry import (
    CausalFeatureSet,
    ChannelStatus,
    ObservableMeasurement,
    TelemetryFrame,
)
from aquatrace.schemas.wells import PumpingStepEvent, WellConfig
from aquatrace.simulation.observable import ObservableDetectionBundle


class _ObservableWellScheduleTracker:
    """Causally reconstructs monitored well pumping events solely from VALID observable flow.

    Invariants:
    - Never converts MISSING / NOT_SAMPLED into 0.0 m^3/day.
    - Preserves unresolved MISSING state across NOT_SAMPLED off-ticks until VALID flow returns.
    - Separates current outage duration from cumulative outage duration monotonically.
    - Applies startup hysteresis (`deadband_abs`) so zero-flow noise jitter does not chatter.
    """

    def __init__(
        self,
        well_view: ObservableWellView,
        deadband_abs_m3_per_day: float,
        deadband_rel: float,
        max_flow_gap_days: float,
    ) -> None:
        self.well_view = well_view
        self.deadband_abs_m3_per_day = float(deadband_abs_m3_per_day)
        self.deadband_rel = float(deadband_rel)
        self.max_flow_gap_days = float(max_flow_gap_days)
        self.reset()

    def reset(self) -> None:
        self.events: list[PumpingStepEvent] = []
        self.latched_rate: float | None = None
        self.last_valid_flow_time: float | None = None
        self.current_flow_missing: bool = False
        self.has_unresolved_missing_flow: bool = False
        self.missing_streak_start_time: float | None = None
        self.current_missing_flow_duration_days: float = 0.0
        self.cumulative_missing_flow_duration_days: float = 0.0
        self._committed_cumulative_missing_days: float = 0.0
        self.bridged_gap_occurred: bool = False
        self.unbridged_gap_occurred: bool = False
        self.flow_history_partial: bool = False

    def update(
        self,
        timestamp_days: float,
        flow_status: ChannelStatus,
        flow_rate_m3_per_day: float | None,
    ) -> None:
        t = float(timestamp_days)

        if flow_status == ChannelStatus.VALID and flow_rate_m3_per_day is not None:
            rate = float(flow_rate_m3_per_day)
            if self.has_unresolved_missing_flow and self.missing_streak_start_time is not None:
                streak_dur = max(0.0, t - self.missing_streak_start_time)
                self._committed_cumulative_missing_days += streak_dur

            if self.last_valid_flow_time is not None:
                gap = t - self.last_valid_flow_time
                if gap > self.max_flow_gap_days + 1e-12:
                    self.unbridged_gap_occurred = True
                    self.flow_history_partial = True
                elif self.has_unresolved_missing_flow:
                    self.bridged_gap_occurred = True
                    self.flow_history_partial = True

            self.current_flow_missing = False
            self.has_unresolved_missing_flow = False
            self.missing_streak_start_time = None
            self.current_missing_flow_duration_days = 0.0
            self.cumulative_missing_flow_duration_days = self._committed_cumulative_missing_days

            emit_event = False
            if self.latched_rate is None:
                emit_event = True
            elif self.latched_rate == 0.0 and rate > self.deadband_abs_m3_per_day:
                emit_event = True
            elif self.latched_rate > 0.0 and rate == 0.0:
                emit_event = True
            else:
                tol = max(self.deadband_abs_m3_per_day, self.deadband_rel * abs(self.latched_rate))
                if abs(rate - self.latched_rate) > tol:
                    emit_event = True

            if emit_event:
                self.events.append(PumpingStepEvent(time_days=t, rate_m3_per_day=rate))
                self.latched_rate = rate
            self.last_valid_flow_time = t
            return

        if flow_status == ChannelStatus.MISSING:
            self.current_flow_missing = True
            self.has_unresolved_missing_flow = True
            self.flow_history_partial = True
            if self.missing_streak_start_time is None:
                self.missing_streak_start_time = (
                    self.last_valid_flow_time if self.last_valid_flow_time is not None else t
                )
            self.current_missing_flow_duration_days = max(0.0, t - self.missing_streak_start_time)
            self.cumulative_missing_flow_duration_days = (
                self._committed_cumulative_missing_days + self.current_missing_flow_duration_days
            )
            if self.last_valid_flow_time is not None and (t - self.last_valid_flow_time) > self.max_flow_gap_days + 1e-12:
                self.unbridged_gap_occurred = True
            return

        # NOT_SAMPLED or NOT_APPLICABLE: keep unresolved MISSING latched without advancing false shutdowns
        if self.has_unresolved_missing_flow and self.missing_streak_start_time is not None:
            self.current_missing_flow_duration_days = max(0.0, t - self.missing_streak_start_time)
            self.cumulative_missing_flow_duration_days = (
                self._committed_cumulative_missing_days + self.current_missing_flow_duration_days
            )
        if self.last_valid_flow_time is not None and (t - self.last_valid_flow_time) > self.max_flow_gap_days + 1e-12:
            self.unbridged_gap_occurred = True

    def to_observable_well_config(self) -> WellConfig:
        return WellConfig(
            well_id=self.well_view.well_id,
            label=self.well_view.label,
            role="registered",
            monitored=True,
            x_m=self.well_view.x_m,
            y_m=self.well_view.y_m,
            effective_radius_m=self.well_view.effective_radius_m,
            reference_elevation_m=self.well_view.reference_elevation_m,
            aquifer_layer_id=self.well_view.aquifer_layer_id,
            screen_top_depth_m=self.well_view.screen_top_depth_m,
            screen_bottom_depth_m=self.well_view.screen_bottom_depth_m,
            water_level_monitored=self.well_view.water_level_monitored,
            schedule=list(self.events),
        )


def _extract_flow(
    meas: ObservableMeasurement | None, feat: CausalFeatureSet | None
) -> tuple[ChannelStatus, float | None]:
    if feat is not None:
        fl_st = feat.coverage_metadata.flow_status
        rate = feat.features.get("registered_pumping_rate_m3_per_day")
        return fl_st, rate
    if meas is None:
        return ChannelStatus.NOT_SAMPLED, None
    fl_st = meas.channel_validity.flow
    return fl_st, (meas.registered_pumping_rate_m3_per_day if fl_st == ChannelStatus.VALID else None)


def _extract_water_level(
    meas: ObservableMeasurement | None, feat: CausalFeatureSet | None
) -> tuple[ChannelStatus, float | None, float | None]:
    detrended = feat.features.get("detrended_noise_std_m") if feat is not None else None
    if feat is not None:
        wl_st = feat.coverage_metadata.water_level_status
        head = feat.features.get("observed_head_m")
        return wl_st, head, detrended
    if meas is None:
        return ChannelStatus.NOT_SAMPLED, None, detrended
    wl_st = meas.channel_validity.water_level
    return wl_st, (meas.measured_head_m if wl_st == ChannelStatus.VALID else None), detrended


def _extract_flow_electrical_conflict(
    meas: ObservableMeasurement | None,
    feat: CausalFeatureSet | None,
    active_current_threshold_a: float,
) -> bool:
    if feat is not None and feat.feature_validity.get("flow_electrical_conflict", False):
        return feat.features.get("flow_electrical_conflict") == 1.0
    if meas is None:
        return False
    elec = meas.electrical_telemetry
    if (
        meas.channel_validity.flow == ChannelStatus.VALID
        and meas.channel_validity.current == ChannelStatus.VALID
        and meas.registered_pumping_rate_m3_per_day is not None
        and elec is not None
        and elec.pump_current_a is not None
    ):
        return (meas.registered_pumping_rate_m3_per_day > 0.0) != (
            elec.pump_current_a >= active_current_threshold_a
        )
    return False


class ExpectedHydraulicResponseEngine:
    """Layer D causal expected-response, residual (R_head = H_expected - H_observed), and uncertainty engine."""

    def __init__(
        self,
        context: ObservableSimulationContext,
        rolling_window_days: float = 0.25,
        rate_change_deadband_abs_m3_per_day: float = 0.5,
        rate_change_deadband_rel: float = 0.01,
        max_flow_gap_days: float | None = None,
        uncertainty_config: ExpectedResponseUncertaintyConfig | None = None,
        active_current_threshold_a: float = DEFAULT_ACTIVE_CURRENT_THRESHOLD_A,
        frozen_repeat_threshold: int = 6,
        stale_measurement_limit_days: float | None = None,
    ) -> None:
        if not isinstance(context, ObservableSimulationContext):
            raise TypeError(
                "ExpectedHydraulicResponseEngine requires ObservableSimulationContext; "
                f"rejected forbidden object {type(context).__name__}."
            )
        self.context = context.model_copy(deep=True)
        # Ensure causal rolling buffers span >= 4 simulation steps so coarse timesteps never starve estimators
        self.rolling_window_days = max(float(rolling_window_days), 4.0 * float(context.timestep_days))
        self.rate_change_deadband_abs_m3_per_day = float(rate_change_deadband_abs_m3_per_day)
        self.rate_change_deadband_rel = float(rate_change_deadband_rel)
        self.max_flow_gap_days = (
            float(max_flow_gap_days)
            if max_flow_gap_days is not None
            else 2.25 * float(context.timestep_days)
        )
        self.uncertainty_config = (
            uncertainty_config.model_copy(deep=True)
            if uncertainty_config is not None
            else ExpectedResponseUncertaintyConfig()
        )
        self.active_current_threshold_a = float(active_current_threshold_a)
        self.frozen_repeat_threshold = int(frozen_repeat_threshold)

        max_pz_int = max([context.timestep_days] + [pz.sampling_interval_days for pz in context.piezometers])
        self.stale_measurement_limit_days = (
            float(stale_measurement_limit_days)
            if stale_measurement_limit_days is not None
            else 2.25 * float(max_pz_int)
        )

        default_aq = self.context.aquifer.default_aquifer_id
        self._well_aquifer: dict[str, str] = {
            w.well_id: w.aquifer_layer_id or default_aq for w in self.context.monitored_wells
        }
        self._point_aquifer: dict[str, str] = {
            **{w.well_id: w.aquifer_layer_id or default_aq for w in self.context.monitored_wells if w.water_level_monitored},
            **{p.piezometer_id: p.aquifer_layer_id or default_aq for p in self.context.piezometers},
        }
        self._points: list[tuple[str, str, float, float]] = [
            *((w.well_id, "monitored_well", w.x_m, w.y_m) for w in self.context.monitored_wells if w.water_level_monitored),
            *((p.piezometer_id, "piezometer", p.x_m, p.y_m) for p in self.context.piezometers),
        ]
        self._well_trackers = {
            w.well_id: _ObservableWellScheduleTracker(
                w,
                deadband_abs_m3_per_day=self.rate_change_deadband_abs_m3_per_day,
                deadband_rel=self.rate_change_deadband_rel,
                max_flow_gap_days=self.max_flow_gap_days,
            )
            for w in self.context.monitored_wells
        }
        self._residual_buffers = {pt_id: CausalTimeWindowBuffer(self.rolling_window_days) for pt_id, _, _, _ in self._points}
        self._noise_estimators = {pt_id: CausalDetrendedNoiseEstimator(self.rolling_window_days) for pt_id, _, _, _ in self._points}
        self._baseline_trackers_by_aq: dict[str, CausalPrePumpingBaselineTracker] = {
            aq.aquifer_id: CausalPrePumpingBaselineTracker(
                baseline_mode=self.context.baseline_mode,
                initial_head_m=aq.initial_head_m,
                measured_window_days=self.context.measured_baseline_window_days,
                timestep_days=self.context.timestep_days,
                stale_limit_days=self.stale_measurement_limit_days,
                min_samples=2,
            )
            for aq in self.context.aquifer.get_solved_aquifers()
        }
        self.reset()

    def reset(self) -> None:
        for tr in self._well_trackers.values():
            tr.reset()
        for buf in self._residual_buffers.values():
            buf.reset()
        for ne in self._noise_estimators.values():
            ne.reset()
        for aq_id, tracker in self._baseline_trackers_by_aq.items():
            aq_pts = [pt_id for pt_id, _, _, _ in self._points if self._point_aquifer[pt_id] == aq_id]
            tracker.reset(aq_pts)
        self._prev_valid_residual: dict[str, tuple[float | None, float | None]] = {
            pt_id: (None, None) for pt_id, _, _, _ in self._points
        }
        self._last_valid_wl_time: dict[str, float | None] = {pt_id: None for pt_id, _, _, _ in self._points}
        self._frozen_repeat_count: dict[str, int] = {pt_id: 0 for pt_id, _, _, _ in self._points}
        self._frozen_last_head: dict[str, float | None] = {pt_id: None for pt_id, _, _, _ in self._points}
        self._frozen_start_exp_head: dict[str, float | None] = {pt_id: None for pt_id, _, _, _ in self._points}
        self._last_vol_cov: dict[str, tuple[str | None, float | None]] = {
            w_id: (None, None) for w_id in self._well_trackers
        }
        self._last_timestamp_days: float | None = None
        self._last_frame: HydraulicResidualFrame | None = None

    def get_reconstructed_well_configs(self) -> list[WellConfig]:
        """Return causally reconstructed monitored WellConfig objects (for Operational 3D Mode)."""
        return [tr.to_observable_well_config() for tr in self._well_trackers.values()]

    def _resolve_baseline(
        self,
        aq_id: str,
        pt_id: str,
        t_days: float,
        wl_st: ChannelStatus,
        obs_head: float | None,
        all_flows_confirmed_zero: bool,
        any_flow_active: bool,
    ) -> float | None:
        val, avail, _ = self._baseline_trackers_by_aq[aq_id].update(
            pt_id=pt_id,
            t_days=t_days,
            wl_status_name=wl_st.value,
            head_m=obs_head,
            all_flows_confirmed_zero=all_flows_confirmed_zero,
            any_flow_active=any_flow_active,
        )
        return val if avail else None

    def evaluate_step(
        self,
        frame: TelemetryFrame,
        features: dict[str, CausalFeatureSet] | None = None,
    ) -> HydraulicResidualFrame:
        if isinstance(frame, (GroundTruthSnapshot, HydraulicFieldSnapshot, SimulationConfig)):
            raise TypeError(f"Forbidden Layer A input passed to ExpectedHydraulicResponseEngine: {type(frame).__name__}")
        if not isinstance(frame, TelemetryFrame):
            raise TypeError(f"Expected TelemetryFrame, got {type(frame).__name__}.")

        t = float(frame.timestamp_days)
        if self._last_timestamp_days is not None and t <= self._last_timestamp_days + 1e-12:
            if abs(t - self._last_timestamp_days) <= 1e-12 and self._last_frame is not None:
                cloned = self._last_frame.model_copy(deep=True)
                for p in cloned.points.values():
                    p.status = ExpectedResponseStatus.IGNORED_DUPLICATE_OR_OUT_OF_ORDER
                    p.expected_available = False
                    p.residual_available = False
                    p.uncertainty_available = False
                return cloned
            return HydraulicResidualFrame(
                timestamp_days=t,
                step_index=frame.step_index,
                points={
                    pt_id: PointExpectedResponseAndResidual(
                        timestamp_days=t,
                        point_id=pt_id,
                        point_kind=kind,  # type: ignore[arg-type]
                        baseline_mode=self.context.baseline_mode,
                        status=ExpectedResponseStatus.IGNORED_DUPLICATE_OR_OUT_OF_ORDER,
                        notes=["Out-of-order telemetry ignored to preserve causality."],
                    )
                    for pt_id, kind, _, _ in self._points
                },
            )

        self._last_timestamp_days = t

        flow_step_states: dict[str, tuple[ChannelStatus, float | None]] = {}
        flow_conflict_by_well: dict[str, bool] = {}
        for w_id, tracker in self._well_trackers.items():
            meas = frame.measurements.get(w_id)
            feat = features.get(w_id) if features is not None else None
            fl_st, fl_rate = _extract_flow(meas, feat)
            flow_step_states[w_id] = (fl_st, fl_rate)
            tracker.update(t, fl_st, fl_rate)
            flow_conflict_by_well[w_id] = _extract_flow_electrical_conflict(
                meas, feat, self.active_current_threshold_a
            )
            if meas is not None and meas.registered_volume_coverage is not None:
                self._last_vol_cov[w_id] = (meas.registered_volume_coverage, meas.registered_volume_coverage_ratio)

        points_out: dict[str, PointExpectedResponseAndResidual] = {}

        for aq_spec in self.context.aquifer.get_solved_aquifers():
            aq_id = aq_spec.aquifer_id
            aq_points = [pt for pt in self._points if self._point_aquifer[pt[0]] == aq_id]
            if not aq_points:
                continue

            aq_well_ids = [w_id for w_id, w_aq in self._well_aquifer.items() if w_aq == aq_id]
            aq_trackers = [self._well_trackers[w_id] for w_id in aq_well_ids]
            any_flow_conflict = any(flow_conflict_by_well[w_id] for w_id in aq_well_ids)

            worst_vol_cov: str | None = None
            min_vol_ratio: float | None = None
            for w_id in aq_well_ids:
                vol_cov, vol_ratio = self._last_vol_cov[w_id]
                if vol_cov is not None:
                    if vol_cov == "unavailable" or (vol_cov == "partial" and worst_vol_cov != "unavailable"):
                        worst_vol_cov = vol_cov
                    elif worst_vol_cov is None:
                        worst_vol_cov = vol_cov
                if vol_ratio is not None:
                    min_vol_ratio = vol_ratio if min_vol_ratio is None else min(min_vol_ratio, vol_ratio)

            any_flow_uninit = any(tr.latched_rate is None for tr in aq_trackers)
            any_flow_unresolved = any(tr.has_unresolved_missing_flow for tr in aq_trackers)
            any_flow_gap = any(tr.unbridged_gap_occurred for tr in aq_trackers)
            any_flow_partial = any(tr.flow_history_partial for tr in aq_trackers)
            max_curr_miss = max([0.0] + [tr.current_missing_flow_duration_days for tr in aq_trackers])
            max_cum_miss = max([0.0] + [tr.cumulative_missing_flow_duration_days for tr in aq_trackers])
            expected_flow_valid = not any_flow_uninit and not any_flow_unresolved and not any_flow_gap

            exp_dd_list: list[float] | None = None
            exp_unc_list: list[float] | None = None
            breakdowns = None
            per_well_contribs: dict[str, list[float]] = {}
            aq_cfg = self.context.aquifer.as_aquifer_config_for_layer(aq_id)

            if expected_flow_valid:
                obs_wells_aq = [tr.to_observable_well_config() for tr in aq_trackers]
                pt_xs = [pt[2] for pt in aq_points]
                pt_ys = [pt[3] for pt in aq_points]
                hyd = evaluate_points_hydraulics(
                    wells=obs_wells_aq,
                    points_x_m=pt_xs,
                    points_y_m=pt_ys,
                    time_days=t,
                    aquifer=aq_cfg,
                    background_trend=None,
                )
                exp_dd_list = [float(v) for v in hyd["total_drawdown_m"]]  # type: ignore[attr-defined]
                per_well_contribs = {
                    w_id: [float(v) for v in arr]
                    for w_id, arr in hyd["well_contributions_m"].items()  # type: ignore[union-attr]
                }
                exp_unc_list, breakdowns = propagate_expected_response_uncertainty(
                    obs_wells=obs_wells_aq,
                    points_x_m=pt_xs,
                    points_y_m=pt_ys,
                    time_days=t,
                    aquifer=aq_cfg,
                    expected_drawdowns_m=exp_dd_list,
                    uncertainty_config=self.uncertainty_config,
                    flow_history_partial=any_flow_partial,
                    current_missing_flow_duration_days=max_curr_miss,
                    cumulative_missing_flow_duration_days=max_cum_miss,
                    registered_volume_coverage=worst_vol_cov,
                    registered_volume_coverage_ratio=min_vol_ratio,
                    flow_electrical_conflict=any_flow_conflict,
                )

            flow_prov = [f"{w_id}:flow" for w_id in aq_well_ids]
            all_flows_confirmed_zero = (
                all(flow_step_states[w_id][0] == ChannelStatus.VALID and flow_step_states[w_id][1] == 0.0 for w_id in aq_well_ids)
                if aq_well_ids
                else True
            )
            any_flow_active = any(
                flow_step_states[w_id][0] == ChannelStatus.VALID
                and flow_step_states[w_id][1] is not None
                and flow_step_states[w_id][1] > 0.0  # type: ignore[operator]
                for w_id in aq_well_ids
            )
            any_pumping_latched = any(tr.latched_rate is not None and tr.latched_rate > 0.0 for tr in aq_trackers)

            for idx, (pt_id, kind, _, _) in enumerate(aq_points):
                meas = frame.measurements.get(pt_id)
                feat = features.get(pt_id) if features is not None else None
                wl_st, obs_head, feat_detrend_noise = _extract_water_level(meas, feat)
                detrend_noise = self._noise_estimators[pt_id].update(t, obs_head if wl_st == ChannelStatus.VALID else None)
                if feat_detrend_noise is not None:
                    detrend_noise = feat_detrend_noise

                baseline_h = self._resolve_baseline(
                    aq_id, pt_id, t, wl_st, obs_head, all_flows_confirmed_zero, any_flow_active
                )
                res_buf = self._residual_buffers[pt_id]
                res_buf.prune(t)

                if not expected_flow_valid:
                    status = (
                        ExpectedResponseStatus.UNAVAILABLE_FLOW_GAP
                        if any_flow_gap
                        else ExpectedResponseStatus.UNAVAILABLE_MISSING_FLOW
                    )
                    points_out[pt_id] = PointExpectedResponseAndResidual(
                        timestamp_days=t,
                        point_id=pt_id,
                        point_kind=kind,  # type: ignore[arg-type]
                        baseline_mode=self.context.baseline_mode,
                        baseline_head_m=baseline_h,
                        observed_head_m=obs_head,
                        observed_drawdown_m=(baseline_h - obs_head) if (baseline_h is not None and obs_head is not None) else None,
                        rolling_residual_mean_m=res_buf.mean(),
                        rolling_residual_std_m=res_buf.std(),
                        status=status,
                        flow_history_partial=any_flow_partial,
                        current_missing_flow_duration_days=max_curr_miss,
                        cumulative_missing_flow_duration_days=max_cum_miss,
                        flow_electrical_conflict_detected=any_flow_conflict,
                        provenance=list(flow_prov),
                        notes=["Expected response unavailable due to missing or unbridged monitored flow telemetry."],
                    )
                    continue

                if baseline_h is None:
                    points_out[pt_id] = PointExpectedResponseAndResidual(
                        timestamp_days=t,
                        point_id=pt_id,
                        point_kind=kind,  # type: ignore[arg-type]
                        baseline_mode=self.context.baseline_mode,
                        baseline_head_m=None,
                        expected_drawdown_m=exp_dd_list[idx] if exp_dd_list is not None else None,
                        observed_head_m=obs_head,
                        status=ExpectedResponseStatus.UNAVAILABLE_BASELINE,
                        expected_available=False,
                        residual_available=False,
                        uncertainty_available=False,
                        notes=["Explicit measured_pre_pumping baseline head is not yet available."],
                    )
                    continue

                assert exp_dd_list is not None and exp_unc_list is not None and breakdowns is not None
                exp_dd = exp_dd_list[idx]
                exp_head = baseline_h - exp_dd
                exp_unc = exp_unc_list[idx]
                bd = breakdowns[idx]
                per_well_pt = {w_id: contribs[idx] for w_id, contribs in per_well_contribs.items()}

                if wl_st != ChannelStatus.VALID or obs_head is None:
                    points_out[pt_id] = PointExpectedResponseAndResidual(
                        timestamp_days=t,
                        point_id=pt_id,
                        point_kind=kind,  # type: ignore[arg-type]
                        baseline_mode=self.context.baseline_mode,
                        baseline_head_m=baseline_h,
                        expected_drawdown_m=exp_dd,
                        expected_head_m=exp_head,
                        per_well_expected_drawdown_m=per_well_pt,
                        expected_head_uncertainty_m=exp_unc,
                        uncertainty_breakdown=bd,
                        status=ExpectedResponseStatus.UNAVAILABLE_MISSING_HEAD,
                        expected_available=True,
                        residual_available=False,
                        uncertainty_available=False,
                        flow_history_partial=any_flow_partial,
                        current_missing_flow_duration_days=max_curr_miss,
                        cumulative_missing_flow_duration_days=max_cum_miss,
                        flow_electrical_conflict_detected=any_flow_conflict,
                        provenance=[f"baseline:{self.context.baseline_mode}", *flow_prov],
                        notes=[f"Water-level channel unavailable ({wl_st.value}); residual withheld."],
                    )
                    continue

                prev_wl_t = self._last_valid_wl_time[pt_id]
                stale = prev_wl_t is not None and (t - prev_wl_t) > self.stale_measurement_limit_days + 1e-12
                self._last_valid_wl_time[pt_id] = t

                prev_h = self._frozen_last_head[pt_id]
                if prev_h is not None and abs(obs_head - prev_h) <= 1e-9:
                    self._frozen_repeat_count[pt_id] += 1
                else:
                    self._frozen_repeat_count[pt_id] = 1
                    self._frozen_start_exp_head[pt_id] = exp_head
                self._frozen_last_head[pt_id] = obs_head

                exp_shift = abs(exp_head - (self._frozen_start_exp_head[pt_id] or exp_head)) >= 0.005
                frozen_suspected = self._frozen_repeat_count[pt_id] >= self.frozen_repeat_threshold and (exp_shift or any_pumping_latched)

                noise_est = detrend_noise if detrend_noise is not None else 0.0
                obs_var = self.uncertainty_config.piezometer_noise_floor_std_m**2 + noise_est**2
                if stale:
                    obs_var += self.uncertainty_config.stale_measurement_penalty_std_m**2
                if frozen_suspected:
                    obs_var += self.uncertainty_config.frozen_sensor_penalty_std_m**2
                obs_unc = math.sqrt(max(0.0, obs_var))
                res_unc = math.hypot(exp_unc, obs_unc)
                bd_full = bd.model_copy(update={"observed_head_std_m": obs_unc})

                obs_dd = baseline_h - obs_head
                r_head = exp_head - obs_head
                dd_residual = obs_dd - exp_dd
                res_buf.append(t, r_head)

                prev_t_r, prev_r = self._prev_valid_residual[pt_id]
                res_rate = time_aware_rate(prev_t_r, prev_r, t, r_head)
                self._prev_valid_residual[pt_id] = (t, r_head)

                degraded = (
                    any_flow_partial
                    or any_flow_conflict
                    or worst_vol_cov in ("partial", "unavailable")
                    or stale
                    or frozen_suspected
                )
                status = ExpectedResponseStatus.PARTIAL_EVIDENCE if degraded else ExpectedResponseStatus.VALID

                notes = [f"Baseline mode: {self.context.baseline_mode}", f"Aquifer: {aq_id}"]
                if stale:
                    notes.append("Stale water-level measurement interval detected.")
                if frozen_suspected:
                    notes.append("Observable constant-reading streak suspected of frozen sensor.")
                if any_flow_conflict:
                    notes.append("Registered flow conflicts with electrical motor current load.")
                if any_flow_partial:
                    notes.append("Observable flow history contains missing/bridged intervals.")

                points_out[pt_id] = PointExpectedResponseAndResidual(
                    timestamp_days=t,
                    point_id=pt_id,
                    point_kind=kind,  # type: ignore[arg-type]
                    baseline_mode=self.context.baseline_mode,
                    baseline_head_m=baseline_h,
                    expected_drawdown_m=exp_dd,
                    expected_head_m=exp_head,
                    per_well_expected_drawdown_m=per_well_pt,
                    observed_head_m=obs_head,
                    observed_drawdown_m=obs_dd,
                    head_residual_m=r_head,
                    drawdown_residual_m=dd_residual,
                    rolling_residual_mean_m=res_buf.mean(),
                    rolling_residual_std_m=res_buf.std(),
                    residual_rate_m_per_day=res_rate,
                    expected_head_uncertainty_m=exp_unc,
                    observed_head_uncertainty_m=obs_unc,
                    residual_uncertainty_m=res_unc,
                    uncertainty_breakdown=bd_full,
                    status=status,
                    expected_available=True,
                    residual_available=True,
                    uncertainty_available=True,
                    flow_history_partial=any_flow_partial,
                    current_missing_flow_duration_days=max_curr_miss,
                    cumulative_missing_flow_duration_days=max_cum_miss,
                    flow_electrical_conflict_detected=any_flow_conflict,
                    observable_frozen_suspected=frozen_suspected,
                    stale_measurement_detected=stale,
                    provenance=[f"baseline:{self.context.baseline_mode}", *flow_prov, f"{pt_id}:water_level"],
                    notes=notes,
                )

        out = HydraulicResidualFrame(timestamp_days=t, step_index=frame.step_index, points=points_out)
        self._last_frame = out.model_copy(deep=True)
        return out

    def evaluate_frames(
        self,
        frames: Sequence[TelemetryFrame],
        feature_frames: Sequence[dict[str, CausalFeatureSet]] | None = None,
    ) -> list[HydraulicResidualFrame]:
        if feature_frames is not None and len(feature_frames) != len(frames):
            raise ValueError("feature_frames length must match frames length.")
        return [
            self.evaluate_step(f, features=(feature_frames[idx] if feature_frames is not None else None))
            for idx, f in enumerate(frames)
        ]

    def evaluate_bundle(
        self,
        bundle: ObservableDetectionBundle,
        feature_frames: Sequence[dict[str, CausalFeatureSet]] | None = None,
    ) -> list[HydraulicResidualFrame]:
        if not isinstance(bundle, ObservableDetectionBundle):
            raise TypeError(f"Expected ObservableDetectionBundle, got {type(bundle).__name__}.")
        return self.evaluate_frames(bundle.telemetry_frames, feature_frames=feature_frames)

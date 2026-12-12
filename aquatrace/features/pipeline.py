"""Strictly causal (<= t) Layer C feature pipeline with hard Layer A rejection guards."""

from __future__ import annotations

from typing import Sequence

from aquatrace.features.hydraulic_features import HydraulicFeatureExtractor
from aquatrace.features.pumping_features import PumpingFeatureExtractor
from aquatrace.features.recovery_features import RecoveryFeatureExtractor
from aquatrace.features.rolling import CausalPrePumpingBaselineTracker
from aquatrace.schemas.ground_truth import GroundTruthSnapshot, HydraulicFieldSnapshot
from aquatrace.schemas.simulation import ObservableSimulationContext, SimulationConfig
from aquatrace.schemas.telemetry import (
    CausalFeatureSet,
    ChannelStatus,
    FeatureCoverageMetadata,
    TelemetryFrame,
)
from aquatrace.simulation.observable import ObservableDetectionBundle


def _assert_observable_context(obj: object) -> None:
    if not isinstance(obj, ObservableSimulationContext):
        raise TypeError(
            "CausalFeaturePipeline accepts strictly ObservableSimulationContext; "
            f"rejected forbidden/invalid object {type(obj).__name__}."
        )


class CausalFeaturePipeline:
    """Converts Layer B TelemetryFrames sequentially into strictly causal Layer C features."""

    def __init__(
        self,
        context: ObservableSimulationContext,
        rolling_window_days: float = 0.25,
    ) -> None:
        _assert_observable_context(context)
        self.context = context.model_copy(deep=True)
        # Ensure causal rolling buffers span >= 4 simulation steps so coarse timesteps never starve estimators
        self.rolling_window_days = max(float(rolling_window_days), 4.0 * float(context.timestep_days))

        default_aq = self.context.aquifer.default_aquifer_id
        self._point_aquifer: dict[str, str] = {
            **{w.well_id: w.aquifer_layer_id or default_aq for w in self.context.monitored_wells},
            **{p.piezometer_id: p.aquifer_layer_id or default_aq for p in self.context.piezometers},
        }
        self._hyd_point_ids: set[str] = {
            *(w.well_id for w in self.context.monitored_wells if w.water_level_monitored),
            *(p.piezometer_id for p in self.context.piezometers),
        }
        self._points: list[tuple[str, str]] = [
            *((w.well_id, "monitored_well") for w in self.context.monitored_wells),
            *((p.piezometer_id, "piezometer") for p in self.context.piezometers),
        ]
        self._hyd_extractors = {
            pt_id: HydraulicFeatureExtractor(pt_id, self.rolling_window_days)
            for pt_id in self._hyd_point_ids
        }
        self._pump_extractors = {
            w.well_id: PumpingFeatureExtractor(w.well_id, self.rolling_window_days)
            for w in self.context.monitored_wells
        }
        self._rec_extractors = {
            pt_id: RecoveryFeatureExtractor(
                pt_id, cessation_head_freshness_days=max(0.05, 3.0 * context.timestep_days)
            )
            for pt_id in self._hyd_point_ids
        }
        max_pz_int = max([context.timestep_days] + [pz.sampling_interval_days for pz in context.piezometers])
        stale_limit = 2.25 * float(max_pz_int)
        self._baseline_trackers_by_aq: dict[str, CausalPrePumpingBaselineTracker] = {
            aq.aquifer_id: CausalPrePumpingBaselineTracker(
                baseline_mode=self.context.baseline_mode,
                initial_head_m=aq.initial_head_m,
                measured_window_days=self.context.measured_baseline_window_days,
                timestep_days=self.context.timestep_days,
                stale_limit_days=stale_limit,
                min_samples=2,
            )
            for aq in self.context.aquifer.get_solved_aquifers()
        }
        self.reset()

    def reset(self) -> None:
        for ex in self._hyd_extractors.values():
            ex.reset()
        for ex in self._pump_extractors.values():
            ex.reset()
        for ex in self._rec_extractors.values():
            ex.reset()
        self._last_timestamp: float | None = None
        self._last_outputs: dict[str, CausalFeatureSet] | None = None
        for aq_id, tracker in self._baseline_trackers_by_aq.items():
            aq_pts = [pt_id for pt_id in self._hyd_point_ids if self._point_aquifer[pt_id] == aq_id]
            tracker.reset(aq_pts)
        self._last_valid_wl_time: dict[str, float | None] = {pt_id: None for pt_id in self._hyd_point_ids}
        self._wl_missing_start: dict[str, float | None] = {pt_id: None for pt_id in self._hyd_point_ids}

    def _resolve_baseline(
        self,
        aq_id: str,
        pt_id: str,
        t_days: float,
        wl_status: ChannelStatus,
        head_m: float | None,
        all_flows_confirmed_zero: bool,
        any_flow_active: bool,
    ) -> tuple[float | None, bool, str]:
        return self._baseline_trackers_by_aq[aq_id].update(
            pt_id=pt_id,
            t_days=t_days,
            wl_status_name=wl_status.value,
            head_m=head_m,
            all_flows_confirmed_zero=all_flows_confirmed_zero,
            any_flow_active=any_flow_active,
        )

    def process_frame(self, frame: TelemetryFrame) -> dict[str, CausalFeatureSet]:
        if isinstance(frame, (GroundTruthSnapshot, HydraulicFieldSnapshot, SimulationConfig)):
            raise TypeError(f"Forbidden Layer A input passed to CausalFeaturePipeline: {type(frame).__name__}")
        if not isinstance(frame, TelemetryFrame):
            raise TypeError(f"Expected TelemetryFrame, got {type(frame).__name__}.")

        t = float(frame.timestamp_days)
        if self._last_timestamp is not None and t <= self._last_timestamp + 1e-12:
            if self._last_outputs is not None:
                return {k: v.model_copy(deep=True) for k, v in self._last_outputs.items()}

        self._last_timestamp = t

        well_flows_by_aq: dict[str, dict[str, tuple[ChannelStatus, float | None]]] = {
            aq.aquifer_id: {} for aq in self.context.aquifer.get_solved_aquifers()
        }
        pump_results: dict[str, tuple[dict[str, float | None], dict[str, bool], dict[str, list[str]]]] = {}
        for w in self.context.monitored_wells:
            w_aq = self._point_aquifer[w.well_id]
            meas = frame.measurements.get(w.well_id)
            if meas is None:
                well_flows_by_aq.setdefault(w_aq, {})[w.well_id] = (ChannelStatus.NOT_SAMPLED, None)
            else:
                well_flows_by_aq.setdefault(w_aq, {})[w.well_id] = (
                    meas.channel_validity.flow,
                    meas.registered_pumping_rate_m3_per_day,
                )
            pump_results[w.well_id] = self._pump_extractors[w.well_id].update(t, meas)

        all_zeros_by_aq: dict[str, bool] = {}
        any_active_by_aq: dict[str, bool] = {}
        for aq_id, wf_map in well_flows_by_aq.items():
            all_zeros_by_aq[aq_id] = (
                all(st == ChannelStatus.VALID and rate == 0.0 for st, rate in wf_map.values())
                if wf_map
                else True
            )
            any_active_by_aq[aq_id] = any(
                st == ChannelStatus.VALID and rate is not None and rate > 0.0 for st, rate in wf_map.values()
            )

        out: dict[str, CausalFeatureSet] = {}
        for pt_id, pt_kind in self._points:
            aq_id = self._point_aquifer[pt_id]
            meas = frame.measurements.get(pt_id)
            wl_monitored = pt_id in self._hyd_point_ids
            if meas is None:
                wl_st = ChannelStatus.NOT_SAMPLED if wl_monitored else ChannelStatus.NOT_APPLICABLE
                fl_st = ChannelStatus.NOT_SAMPLED if pt_kind == "monitored_well" else ChannelStatus.NOT_APPLICABLE
                cur_st = ChannelStatus.NOT_SAMPLED if pt_kind == "monitored_well" else ChannelStatus.NOT_APPLICABLE
                volt_st = ChannelStatus.NOT_SAMPLED if pt_kind == "monitored_well" else ChannelStatus.NOT_APPLICABLE
                head_m = None
            else:
                wl_st = meas.channel_validity.water_level
                fl_st = meas.channel_validity.flow
                cur_st = meas.channel_validity.current
                volt_st = meas.channel_validity.voltage
                head_m = meas.measured_head_m if (wl_monitored and wl_st == ChannelStatus.VALID) else None

            if not wl_monitored:
                merged_f: dict[str, float | None] = {}
                merged_v: dict[str, bool] = {}
                merged_p: dict[str, list[str]] = {}
                freshness: float | None = None
                miss_dur = 0.0
                win_n = 0
                base_h: float | None = None
                base_ok = False
                base_note = "Water-level channel not monitored on pumping well (flow/electrical only)."
            else:
                if wl_st == ChannelStatus.VALID:
                    freshness = (
                        max(0.0, t - self._last_valid_wl_time[pt_id])
                        if self._last_valid_wl_time[pt_id] is not None
                        else 0.0
                    )
                    self._last_valid_wl_time[pt_id] = t
                    self._wl_missing_start[pt_id] = None
                    miss_dur = 0.0
                else:
                    freshness = (
                        max(0.0, t - self._last_valid_wl_time[pt_id])
                        if self._last_valid_wl_time[pt_id] is not None
                        else None
                    )
                    if wl_st == ChannelStatus.MISSING and self._wl_missing_start[pt_id] is None:
                        self._wl_missing_start[pt_id] = t
                    miss_dur = (
                        max(0.0, t - self._wl_missing_start[pt_id])
                        if self._wl_missing_start[pt_id] is not None
                        else 0.0
                    )

                base_h, base_ok, base_note = self._resolve_baseline(
                    aq_id,
                    pt_id,
                    t,
                    wl_st,
                    head_m,
                    all_zeros_by_aq.get(aq_id, True),
                    any_active_by_aq.get(aq_id, False),
                )
                h_f, h_v, h_p, win_n = self._hyd_extractors[pt_id].update(t, wl_st, head_m, base_h)
                r_f, r_v, r_p = self._rec_extractors[pt_id].update(
                    t, well_flows_by_aq.get(aq_id, {}), wl_st, head_m, base_h
                )
                merged_f = {**h_f, **r_f}
                merged_v = {**h_v, **r_v}
                merged_p = {**h_p, **r_p}

            if pt_kind == "monitored_well" and pt_id in pump_results:
                pf, pv, pp = pump_results[pt_id]
                merged_f.update(pf)
                merged_v.update(pv)
                merged_p.update(pp)

            cov = FeatureCoverageMetadata(
                water_level_status=wl_st,
                flow_status=fl_st,
                current_status=cur_st,
                voltage_status=volt_st,
                registered_volume_coverage=meas.registered_volume_coverage if meas is not None else None,
                registered_volume_coverage_ratio=meas.registered_volume_coverage_ratio if meas is not None else None,
                sampling_interval_days=self.context.timestep_days,
                measurement_freshness_days=freshness,
                missing_wl_duration_days=miss_dur,
                warmup_complete=win_n >= 3,
                window_sample_count=win_n,
            )

            out[pt_id] = CausalFeatureSet(
                timestamp_days=t,
                step_index=frame.step_index,
                point_id=pt_id,
                point_kind=pt_kind,  # type: ignore[arg-type]
                baseline_mode=self.context.baseline_mode,
                baseline_head_m=base_h,
                baseline_available=base_ok,
                features=merged_f,
                feature_validity=merged_v,
                provenance=merged_p,
                coverage_metadata=cov,
                notes=[base_note],
            )

        self._last_outputs = {k: v.model_copy(deep=True) for k, v in out.items()}
        return out

    def process_bundle(self, bundle: ObservableDetectionBundle) -> list[dict[str, CausalFeatureSet]]:
        if not isinstance(bundle, ObservableDetectionBundle):
            raise TypeError(f"Expected ObservableDetectionBundle, got {type(bundle).__name__}.")
        return [self.process_frame(frame) for frame in bundle.telemetry_frames]

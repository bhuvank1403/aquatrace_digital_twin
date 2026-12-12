"""Deterministic causal rule-based operational event segmenter (Layers B-D strictly)."""

from __future__ import annotations

from dataclasses import dataclass, field

from aquatrace.schemas.detection import (
    AquiferEventStatusSnapshot,
    AquiferMultiPiezometerResponse,
    DetectionOutput,
    DetectionState,
    ExpectedResponseStatus,
    HydraulicResidualFrame,
    OperationalEventSegment,
    PumpingTransitionMarker,
    RecoveryAssessment,
    RecoveryPhase,
    SegmentedEventState,
)
from aquatrace.schemas.ground_truth import GroundTruthSnapshot, HydraulicFieldSnapshot
from aquatrace.schemas.simulation import ObservableSimulationContext, SimulationConfig
from aquatrace.schemas.telemetry import CausalFeatureSet, ChannelStatus, TelemetryFrame


@dataclass
class _AquiferEventState:
    aquifer_id: str
    well_ids: list[str]
    pz_ids: list[str]
    seq: int = 0
    latched_rates: dict[str, float | None] = field(default_factory=dict)
    any_pumping_ever: bool = False
    ambig_streak: int = 0
    recovered_streak: int = 0
    active_segment: OperationalEventSegment | None = None
    history: list[OperationalEventSegment] = field(default_factory=list)
    transition_markers: list[PumpingTransitionMarker] = field(default_factory=list)
    finalized: bool = False


class OperationalEventSegmenter:
    """Strictly causal deterministic event state machine partitioned per solved aquifer.

    Strict invariants:
    - Consumes ONLY Layers B-D observable objects; rejects Layer A objects with TypeError.
    - Observations or pump events in Aquifer 1 cannot create or alter events in Aquifer 2.
    - Never duplicates events for a single persistent anomaly; updates the active segment in place.
    - Enforces persistence and sensor-quality precedence before emitting extraction warnings.
    """

    def __init__(
        self,
        context: ObservableSimulationContext,
        rate_deadband_abs_m3_per_day: float = 0.5,
        rate_step_rel_tol: float = 0.05,
        ambiguity_z_threshold: float = 1.8,
        ambiguity_persistence_steps: int = 3,
        recovery_completion_steps: int = 3,
    ) -> None:
        if not isinstance(context, ObservableSimulationContext):
            raise TypeError(
                "OperationalEventSegmenter requires ObservableSimulationContext; "
                f"rejected {type(context).__name__}."
            )
        self.context = context.model_copy(deep=True)
        self.rate_deadband_abs = float(rate_deadband_abs_m3_per_day)
        self.rate_step_rel_tol = float(rate_step_rel_tol)
        self.ambiguity_z_threshold = float(ambiguity_z_threshold)
        self.ambiguity_persistence_steps = int(ambiguity_persistence_steps)
        self.recovery_completion_steps = int(recovery_completion_steps)
        self.reset()

    def reset(self) -> None:
        default_aq = self.context.aquifer.default_aquifer_id
        self._last_timestamp: float | None = None
        self._last_snapshots: dict[str, AquiferEventStatusSnapshot] | None = None
        self._states: dict[str, _AquiferEventState] = {}

        for aq in self.context.aquifer.get_solved_aquifers():
            aq_wells = [w.well_id for w in self.context.monitored_wells if (w.aquifer_layer_id or default_aq) == aq.aquifer_id]
            aq_pzs = [p.piezometer_id for p in self.context.piezometers if (p.aquifer_layer_id or default_aq) == aq.aquifer_id]
            self._states[aq.aquifer_id] = _AquiferEventState(
                aquifer_id=aq.aquifer_id,
                well_ids=aq_wells,
                pz_ids=aq_pzs,
                latched_rates={w: None for w in aq_wells},
            )

    def _next_event_id(self, st: _AquiferEventState) -> str:
        st.seq += 1
        return f"EVT-{st.aquifer_id}-{st.seq:04d}"

    def _close_active(
        self,
        st: _AquiferEventState,
        completion_status: str,
        end_time_days: float,
        end_step: int,
        incomplete_recovery: bool = False,
    ) -> OperationalEventSegment | None:
        seg = st.active_segment
        if seg is None:
            return None
        seg.is_active = False
        seg.end_time_days = max(seg.start_time_days, float(end_time_days))
        seg.end_step = max(seg.start_step, int(end_step))
        seg.duration_days = max(0.0, seg.end_time_days - seg.start_time_days)
        seg.completion_status = completion_status  # type: ignore[assignment]
        if incomplete_recovery:
            seg.incomplete_recovery = True
        st.active_segment = None
        return seg

    def _emit_completion_record(
        self,
        st: _AquiferEventState,
        closed_from: OperationalEventSegment,
        t_days: float,
        step_idx: int,
        reason: str,
        incomplete_recovery: bool,
    ) -> None:
        ev = OperationalEventSegment(
            event_id=self._next_event_id(st),
            event_state=SegmentedEventState.EVENT_COMPLETED,
            aquifer_id=st.aquifer_id,
            start_time_days=closed_from.start_time_days,
            end_time_days=float(t_days),
            duration_days=max(0.0, float(t_days) - closed_from.start_time_days),
            start_step=closed_from.start_step,
            end_step=int(step_idx),
            is_active=False,
            completion_status=reason,  # type: ignore[arg-type]
            incomplete_recovery=incomplete_recovery,
            active_registered_wells=list(closed_from.active_registered_wells),
            registered_rates_m3_per_day=dict(closed_from.registered_rates_m3_per_day),
            affected_piezometers=list(closed_from.affected_piezometers),
            unaffected_piezometers=list(closed_from.unaffected_piezometers),
            faulted_or_missing_piezometers=list(closed_from.faulted_or_missing_piezometers),
            peak_residual_m=closed_from.peak_residual_m,
            peak_z_score=closed_from.peak_z_score,
            uncertainty_at_peak_m=closed_from.uncertainty_at_peak_m,
            peak_step_index=closed_from.peak_step_index,
            peak_timestamp_days=closed_from.peak_timestamp_days,
            sensor_quality_status=closed_from.sensor_quality_status,
            evidence_level=closed_from.evidence_level,
            spatial_consistency=closed_from.spatial_consistency,
            explanation=(
                f"Completed {closed_from.event_state.value} event ({closed_from.event_id}) under status '{reason}'."
                + (" Incomplete recovery at closure." if incomplete_recovery else "")
            ),
            limitations=list(closed_from.limitations),
            alternative_explanations=list(closed_from.alternative_explanations),
        )
        st.history.append(ev)

    def _detect_flow_transitions(
        self,
        st: _AquiferEventState,
        t_days: float,
        step_idx: int,
        telemetry_frame: TelemetryFrame,
    ) -> list[PumpingTransitionMarker]:
        markers: list[PumpingTransitionMarker] = []
        raw_rates: dict[str, tuple[ChannelStatus, float | None]] = {}
        for w_id in st.well_ids:
            meas = telemetry_frame.measurements.get(w_id)
            if meas is None:
                raw_rates[w_id] = (ChannelStatus.NOT_SAMPLED, None)
            else:
                raw_rates[w_id] = (meas.channel_validity.flow, meas.registered_pumping_rate_m3_per_day)

        for w_id in st.well_ids:
            fl_st, rate = raw_rates[w_id]
            if fl_st != ChannelStatus.VALID or rate is None:
                continue
            r_val = float(rate)
            prev = st.latched_rates[w_id]

            if prev is None:
                st.latched_rates[w_id] = r_val if r_val > self.rate_deadband_abs else 0.0
                if (st.latched_rates[w_id] or 0.0) > 0.0:
                    st.any_pumping_ever = True
                    active_now = [w for w in st.well_ids if (st.latched_rates[w] or 0.0) > 0.0]
                    markers.append(
                        PumpingTransitionMarker(
                            timestamp_days=t_days,
                            step_index=step_idx,
                            aquifer_id=st.aquifer_id,
                            well_id=w_id,
                            transition_kind="PUMPING_STARTED",
                            previous_rate_m3_per_day=0.0,
                            new_rate_m3_per_day=r_val,
                            partial_aquifer_shutdown=False,
                            active_wells_after=active_now,
                        )
                    )
                continue

            if prev == 0.0 and r_val > self.rate_deadband_abs:
                st.latched_rates[w_id] = r_val
                st.any_pumping_ever = True
                active_now = [w for w in st.well_ids if (st.latched_rates[w] or 0.0) > 0.0]
                markers.append(
                    PumpingTransitionMarker(
                        timestamp_days=t_days,
                        step_index=step_idx,
                        aquifer_id=st.aquifer_id,
                        well_id=w_id,
                        transition_kind="PUMPING_STARTED",
                        previous_rate_m3_per_day=0.0,
                        new_rate_m3_per_day=r_val,
                        partial_aquifer_shutdown=False,
                        active_wells_after=active_now,
                    )
                )
            elif prev > 0.0 and r_val <= self.rate_deadband_abs:
                st.latched_rates[w_id] = 0.0
                active_now = [w for w in st.well_ids if (st.latched_rates[w] or 0.0) > 0.0]
                markers.append(
                    PumpingTransitionMarker(
                        timestamp_days=t_days,
                        step_index=step_idx,
                        aquifer_id=st.aquifer_id,
                        well_id=w_id,
                        transition_kind="PUMPING_STOPPED",
                        previous_rate_m3_per_day=prev,
                        new_rate_m3_per_day=0.0,
                        partial_aquifer_shutdown=len(active_now) > 0,
                        active_wells_after=active_now,
                    )
                )
            elif prev > 0.0 and abs(r_val - prev) > max(1.0, self.rate_step_rel_tol * prev):
                st.latched_rates[w_id] = r_val
                active_now = [w for w in st.well_ids if (st.latched_rates[w] or 0.0) > 0.0]
                markers.append(
                    PumpingTransitionMarker(
                        timestamp_days=t_days,
                        step_index=step_idx,
                        aquifer_id=st.aquifer_id,
                        well_id=w_id,
                        transition_kind="RATE_STEP_CHANGE",
                        previous_rate_m3_per_day=prev,
                        new_rate_m3_per_day=r_val,
                        partial_aquifer_shutdown=False,
                        active_wells_after=active_now,
                    )
                )
        return markers

    def process_step(
        self,
        telemetry_frame: TelemetryFrame,
        feature_map: dict[str, CausalFeatureSet],
        residual_frame: HydraulicResidualFrame,
        detection_map: dict[str, DetectionOutput],
        recovery_map: dict[str, RecoveryAssessment],
        multi_pz_map: dict[str, AquiferMultiPiezometerResponse],
    ) -> dict[str, AquiferEventStatusSnapshot]:
        for obj in (telemetry_frame, residual_frame):
            if isinstance(obj, (GroundTruthSnapshot, HydraulicFieldSnapshot, SimulationConfig)):
                raise TypeError(f"Forbidden Layer A object passed to OperationalEventSegmenter: {type(obj).__name__}")
        if not isinstance(telemetry_frame, TelemetryFrame):
            raise TypeError(f"Expected TelemetryFrame, got {type(telemetry_frame).__name__}.")
        if not isinstance(residual_frame, HydraulicResidualFrame):
            raise TypeError(f"Expected HydraulicResidualFrame, got {type(residual_frame).__name__}.")

        t = float(telemetry_frame.timestamp_days)
        step_idx = int(telemetry_frame.step_index)
        if self._last_timestamp is not None and t <= self._last_timestamp + 1e-12:
            if self._last_snapshots is not None:
                return {k: v.model_copy(deep=True) for k, v in self._last_snapshots.items()}

        self._last_timestamp = t
        snapshots: dict[str, AquiferEventStatusSnapshot] = {}

        for aq_id, st in self._states.items():
            markers = self._detect_flow_transitions(st, t, step_idx, telemetry_frame)
            st.transition_markers.extend(markers)
            active_wells = [w for w in st.well_ids if (st.latched_rates[w] or 0.0) > 0.0]
            reg_rates_snap: dict[str, float | None] = {
                w: (
                    telemetry_frame.measurements[w].registered_pumping_rate_m3_per_day
                    if w in telemetry_frame.measurements
                    else None
                )
                for w in st.well_ids
            }

            # Log discrete milestone records cleanly (without spamming on steady steps)
            for mk in markers:
                if mk.transition_kind in ("PUMPING_STARTED", "PUMPING_STOPPED"):
                    ms_state = (
                        SegmentedEventState.PUMPING_STARTED
                        if mk.transition_kind == "PUMPING_STARTED"
                        else SegmentedEventState.PUMPING_STOPPED
                    )
                    ms_note = (
                        f"Registered well '{mk.well_id}' started pumping ({mk.new_rate_m3_per_day:.1f} m³/day)."
                        if ms_state == SegmentedEventState.PUMPING_STARTED
                        else (
                            f"Registered well '{mk.well_id}' stopped pumping (partial shutdown; "
                            f"{', '.join(mk.active_wells_after)} still active)."
                            if mk.partial_aquifer_shutdown
                            else f"Registered well '{mk.well_id}' stopped pumping (aquifer flows now zero)."
                        )
                    )
                    st.history.append(
                        OperationalEventSegment(
                            event_id=self._next_event_id(st),
                            event_state=ms_state,
                            aquifer_id=aq_id,
                            start_time_days=t,
                            end_time_days=t,
                            duration_days=0.0,
                            start_step=step_idx,
                            end_step=step_idx,
                            is_active=False,
                            completion_status="MILESTONE",
                            active_registered_wells=list(mk.active_wells_after),
                            registered_rates_m3_per_day=reg_rates_snap,
                            transition_markers=[mk],
                            explanation=ms_note,
                        )
                    )

            mpz = multi_pz_map.get(aq_id)
            pz_ids = list(st.pz_ids)
            pz_res_pts = [residual_frame.points[p] for p in pz_ids if p in residual_frame.points]
            pz_dets = [detection_map[p] for p in pz_ids if p in detection_map]
            pz_recs = [recovery_map[p] for p in pz_ids if p in recovery_map]

            # Evaluate flow and piezometer quality strictly for this aquifer
            flow_missing = any(
                (telemetry_frame.measurements[w].channel_validity.flow == ChannelStatus.MISSING if w in telemetry_frame.measurements else False)
                or (rp.status in (ExpectedResponseStatus.UNAVAILABLE_MISSING_FLOW, ExpectedResponseStatus.UNAVAILABLE_FLOW_GAP))
                for w in st.well_ids
                for rp in (pz_res_pts[:1] or [])
            ) or any(
                rp.status in (ExpectedResponseStatus.UNAVAILABLE_MISSING_FLOW, ExpectedResponseStatus.UNAVAILABLE_FLOW_GAP)
                for rp in pz_res_pts
            )
            flow_conflict = any(rp.flow_electrical_conflict_detected for rp in pz_res_pts)
            all_pz_unavail = bool(pz_ids) and all(
                (p not in residual_frame.points)
                or (not residual_frame.points[p].residual_available)
                or (detection_map.get(p) is not None and detection_map[p].state in (DetectionState.SENSOR_FAULT, DetectionState.INSUFFICIENT_EVIDENCE))
                for p in pz_ids
            )
            any_explicit_sensor_fault = any(
                (d.state == DetectionState.SENSOR_FAULT)
                or (telemetry_frame.measurements.get(d.point_id) is not None and telemetry_frame.measurements[d.point_id].channel_validity.water_level == ChannelStatus.MISSING)
                for d in pz_dets
            )

            any_unexplained = any(
                d.state in (DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN, DetectionState.RECOVERY_DEVIATION)
                for d in pz_dets
            )

            valid_zs = [
                (rp.head_residual_m / max(1e-6, rp.residual_uncertainty_m))
                for rp in pz_res_pts
                if rp.residual_available
                and rp.uncertainty_available
                and rp.head_residual_m is not None
                and rp.residual_uncertainty_m is not None
                and not rp.observable_frozen_suspected
            ]
            max_z = max(valid_zs) if valid_zs else None
            any_ml_or_stat = any(
                (d.evidence.method_scores.robust_stat_flagged or d.evidence.method_scores.isolation_forest_flagged)
                for d in pz_dets
            )

            if not any_unexplained and max_z is not None and (max_z >= self.ambiguity_z_threshold or (any_ml_or_stat and max_z >= 1.2)):
                st.ambig_streak += 1
            else:
                st.ambig_streak = 0

            all_flows_zero = len(active_wells) == 0 and all(
                (telemetry_frame.measurements[w].channel_validity.flow == ChannelStatus.VALID)
                if w in telemetry_frame.measurements
                else False
                for w in st.well_ids
            ) if st.well_ids else True
            any_recovering = any(
                rc.phase in (RecoveryPhase.ACTIVE_RECOVERY, RecoveryPhase.DISTURBED_RECOVERY) for rc in pz_recs
            )
            all_recovered = (
                st.any_pumping_ever
                and all_flows_zero
                and bool(pz_recs)
                and any(rc.phase == RecoveryPhase.RECOVERED for rc in pz_recs)
                and all(rc.phase in (RecoveryPhase.RECOVERED, RecoveryPhase.NOT_RECOVERING) for rc in pz_recs)
            )

            if all_recovered and not any_unexplained:
                st.recovered_streak += 1
            else:
                st.recovered_streak = 0

            # Priority decision table for next sustained operational state
            next_state: SegmentedEventState
            if flow_missing or all_pz_unavail:
                next_state = SegmentedEventState.SENSOR_QUALITY_WARNING
            elif any_unexplained:
                next_state = SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION
            elif any_explicit_sensor_fault or flow_conflict:
                next_state = SegmentedEventState.SENSOR_QUALITY_WARNING
            elif st.ambig_streak >= self.ambiguity_persistence_steps:
                next_state = SegmentedEventState.AMBIGUOUS_RESPONSE
            elif all_flows_zero and st.any_pumping_ever and any_recovering and not all_recovered:
                next_state = SegmentedEventState.RECOVERY
            elif st.active_segment is not None and st.active_segment.event_state == SegmentedEventState.RECOVERY and all_flows_zero and not all_recovered:
                # Keep RECOVERY open until RECOVERED threshold met or flow restarts
                next_state = SegmentedEventState.RECOVERY
            elif active_wells:
                next_state = SegmentedEventState.ACTIVE_PUMPING
            else:
                next_state = SegmentedEventState.BASELINE

            # Handle completion of RECOVERY -> EVENT_COMPLETED -> BASELINE
            just_recovered = (
                st.active_segment is not None
                and st.active_segment.event_state == SegmentedEventState.RECOVERY
                and all_recovered
                and st.recovered_streak >= 1
            )
            if just_recovered:
                closed = self._close_active(st, "RECOVERED", t, step_idx, incomplete_recovery=False)
                if closed is not None:
                    self._emit_completion_record(st, closed, t, step_idx, "RECOVERED", incomplete_recovery=False)
                next_state = SegmentedEventState.BASELINE

            # Extract peak metrics for current step on this aquifer
            valid_pts_r = [
                rp
                for rp in pz_res_pts
                if rp.residual_available and rp.uncertainty_available and rp.head_residual_m is not None and rp.residual_uncertainty_m is not None
            ]
            step_peak_rp = max(valid_pts_r, key=lambda rp: (rp.head_residual_m or 0.0) / max(1e-6, rp.residual_uncertainty_m or 1.0)) if valid_pts_r else None
            step_peak_z = (
                (step_peak_rp.head_residual_m / max(1e-6, step_peak_rp.residual_uncertainty_m))  # type: ignore[operator]
                if step_peak_rp is not None
                else None
            )

            quality_str = (
                "MISSING_FLOW"
                if flow_missing
                else (
                    "FLOW_ELECTRICAL_CONFLICT"
                    if flow_conflict
                    else ("SENSOR_FAULT_OR_DROPOUT" if (any_explicit_sensor_fault or all_pz_unavail) else "VALID")
                )
            )
            ev_level = (
                "INSUFFICIENT"
                if next_state == SegmentedEventState.SENSOR_QUALITY_WARNING
                else (
                    "HIGH"
                    if (next_state == SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION and mpz is not None and mpz.spatial_consistency == "COHERENT_MULTI_PZ_EXCESS")
                    else ("LOW" if next_state == SegmentedEventState.AMBIGUOUS_RESPONSE else "MODERATE")
                )
            )
            alt_expl: list[str] = []
            for d in pz_dets:
                for alt in d.evidence.alternative_explanations:
                    if alt not in alt_expl:
                        alt_expl.append(alt)

            explanation = (
                mpz.sensor_vs_aquifer_interpretation
                if mpz is not None and mpz.sensor_vs_aquifer_interpretation
                else f"Operational state {next_state.value} on aquifer '{aq_id}'."
            )

            # Transition or update in place (preventing duplicate segments for a single persistent condition!)
            if st.active_segment is None or st.active_segment.event_state != next_state:
                if st.active_segment is not None:
                    interrupted = bool(
                        st.active_segment.event_state == SegmentedEventState.RECOVERY and bool(active_wells)
                    )
                    prev_closed = self._close_active(
                        st,
                        "INTERRUPTED" if interrupted else "CLOSED",
                        t,
                        step_idx,
                        incomplete_recovery=interrupted,
                    )
                    if (
                        prev_closed is not None
                        and prev_closed.event_state in (
                            SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION,
                            SegmentedEventState.SENSOR_QUALITY_WARNING,
                            SegmentedEventState.AMBIGUOUS_RESPONSE,
                            SegmentedEventState.RECOVERY,
                        )
                        and next_state == SegmentedEventState.BASELINE
                    ):
                        self._emit_completion_record(
                            st,
                            prev_closed,
                            t,
                            step_idx,
                            "INTERRUPTED" if interrupted else "CLOSED",
                            incomplete_recovery=interrupted,
                        )

                new_seg = OperationalEventSegment(
                    event_id=self._next_event_id(st),
                    event_state=next_state,
                    aquifer_id=aq_id,
                    start_time_days=t,
                    end_time_days=t,
                    duration_days=0.0,
                    start_step=step_idx,
                    end_step=step_idx,
                    is_active=True,
                    completion_status="ACTIVE",
                    active_registered_wells=list(active_wells),
                    registered_rates_m3_per_day=reg_rates_snap,
                    transition_markers=list(markers),
                    affected_piezometers=list(mpz.affected_piezometers) if mpz else [],
                    unaffected_piezometers=list(mpz.unaffected_piezometers) if mpz else [],
                    faulted_or_missing_piezometers=list(mpz.faulted_or_missing_piezometers) if mpz else [],
                    peak_residual_m=round(float(step_peak_rp.head_residual_m), 4) if (step_peak_rp and step_peak_rp.head_residual_m is not None) else None,
                    peak_z_score=round(float(step_peak_z), 4) if step_peak_z is not None else None,
                    uncertainty_at_peak_m=round(float(step_peak_rp.residual_uncertainty_m), 4) if (step_peak_rp and step_peak_rp.residual_uncertainty_m is not None) else None,
                    peak_step_index=step_idx if step_peak_rp is not None else None,
                    peak_timestamp_days=t if step_peak_rp is not None else None,
                    sensor_quality_status=quality_str,
                    evidence_level=ev_level,  # type: ignore[arg-type]
                    spatial_consistency=mpz.spatial_consistency if mpz else "INSUFFICIENT_COVERAGE",
                    explanation=explanation,
                    limitations=list(mpz.limitations) if mpz else [],
                    alternative_explanations=alt_expl,
                )
                st.active_segment = new_seg
                st.history.append(new_seg)
            else:
                seg = st.active_segment
                seg.end_time_days = t
                seg.end_step = step_idx
                seg.duration_days = max(0.0, t - seg.start_time_days)
                seg.registered_rates_m3_per_day = reg_rates_snap
                for w_a in active_wells:
                    if w_a not in seg.active_registered_wells:
                        seg.active_registered_wells.append(w_a)
                if markers:
                    seg.transition_markers.extend(markers)
                if mpz is not None:
                    for pz_a in mpz.affected_piezometers:
                        if pz_a not in seg.affected_piezometers:
                            seg.affected_piezometers.append(pz_a)
                    seg.unaffected_piezometers = [p for p in mpz.unaffected_piezometers if p not in seg.affected_piezometers]
                    for pz_f in mpz.faulted_or_missing_piezometers:
                        if pz_f not in seg.faulted_or_missing_piezometers:
                            seg.faulted_or_missing_piezometers.append(pz_f)
                    seg.spatial_consistency = mpz.spatial_consistency
                if step_peak_rp is not None and step_peak_rp.head_residual_m is not None and step_peak_z is not None:
                    if seg.peak_residual_m is None or abs(step_peak_rp.head_residual_m) > abs(seg.peak_residual_m):
                        seg.peak_residual_m = round(float(step_peak_rp.head_residual_m), 4)
                        seg.peak_z_score = round(float(step_peak_z), 4)
                        seg.uncertainty_at_peak_m = round(float(step_peak_rp.residual_uncertainty_m or 0.0), 4)
                        seg.peak_step_index = step_idx
                        seg.peak_timestamp_days = t
                seg.sensor_quality_status = quality_str
                seg.evidence_level = ev_level  # type: ignore[assignment]
                seg.explanation = explanation
                for alt in alt_expl:
                    if alt not in seg.alternative_explanations:
                        seg.alternative_explanations.append(alt)

            snapshots[aq_id] = AquiferEventStatusSnapshot(
                timestamp_days=t,
                step_index=step_idx,
                aquifer_id=aq_id,
                active_state=st.active_segment.event_state,
                active_event_id=st.active_segment.event_id,
                recent_transitions=list(markers),
            )

        self._last_snapshots = {k: v.model_copy(deep=True) for k, v in snapshots.items()}
        return snapshots

    def finalize(self) -> list[OperationalEventSegment]:
        """Close open segments deterministically at simulation completion and emit EVENT_COMPLETED."""
        completed: list[OperationalEventSegment] = []
        for aq_id, st in self._states.items():
            if st.finalized or st.active_segment is None:
                continue
            seg = st.active_segment
            inc_rec = seg.event_state in (
                SegmentedEventState.RECOVERY,
                SegmentedEventState.ACTIVE_PUMPING,
                SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION,
                SegmentedEventState.AMBIGUOUS_RESPONSE,
            )
            closed = self._close_active(st, "SIMULATION_END", seg.end_time_days, seg.end_step, incomplete_recovery=inc_rec)
            if closed is not None:
                self._emit_completion_record(
                    st, closed, closed.end_time_days, closed.end_step, "SIMULATION_END", incomplete_recovery=inc_rec
                )
                completed.append(st.history[-1].model_copy(deep=True))
            st.finalized = True
        return completed

    def get_events(self, aquifer_id: str | None = None, include_milestones: bool = True) -> list[OperationalEventSegment]:
        out: list[OperationalEventSegment] = []
        for aq_id, st in self._states.items():
            if aquifer_id is not None and aq_id != aquifer_id:
                continue
            for ev in st.history:
                if not include_milestones and ev.completion_status == "MILESTONE":
                    continue
                out.append(ev.model_copy(deep=True))
        out.sort(key=lambda e: (e.start_step, e.event_id))
        return out

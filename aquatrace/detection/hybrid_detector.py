"""Hybrid explainable Layer D anomaly detector combining physics residuals, stats, ML & quality."""

from __future__ import annotations

from aquatrace.detection.fingerprinting import FingerprintEngine
from aquatrace.detection.ml_models import AnomalyModelBundle
from aquatrace.schemas.detection import (
    DetectionEvidence,
    DetectionOutput,
    DetectionState,
    ExpectedResponseStatus,
    HydraulicResidualFrame,
    MethodComparisonScores,
    PointExpectedResponseAndResidual,
    RecoveryAssessment,
    RecoveryPhase,
)
from aquatrace.schemas.ground_truth import GroundTruthSnapshot, HydraulicFieldSnapshot
from aquatrace.schemas.simulation import ObservableSimulationContext, SimulationConfig
from aquatrace.schemas.telemetry import CausalFeatureSet


class HybridAnomalyDetector:
    """Transparent, explainable detection engine using strictly Layer B/C/D observable inputs.

    Simulation default rules:
    - Sensor quality / frozen / unavailable states take precedence before anomaly alerts.
    - Prolonged telemetry loss marks `stale_alert=True` and `INSUFFICIENT_EVIDENCE` rather than `NORMAL`.
    - Physics exceedance uses canonical z = head_residual_m / residual_uncertainty_m with persistence.
    - Never outputs 'illegal extraction confirmed' or relies blindly on one ML score.
    """

    def __init__(
        self,
        context: ObservableSimulationContext,
        entry_z_threshold: float = 3.0,
        release_z_threshold: float = 2.2,
        entry_persistence_steps: int = 6,
        release_persistence_steps: int = 4,
        stale_outage_limit_days: float = 0.05,
        anomaly_models: AnomalyModelBundle | None = None,
        fingerprint_engine: FingerprintEngine | None = None,
    ) -> None:
        if not isinstance(context, ObservableSimulationContext):
            raise TypeError(
                "HybridAnomalyDetector requires ObservableSimulationContext; "
                f"rejected {type(context).__name__}."
            )
        self.context = context.model_copy(deep=True)
        self.entry_z_threshold = float(entry_z_threshold)
        self.release_z_threshold = float(release_z_threshold)
        self.entry_persistence_steps = int(entry_persistence_steps)
        self.release_persistence_steps = int(release_persistence_steps)
        self.stale_outage_limit_days = float(stale_outage_limit_days)
        self.anomaly_models = anomaly_models
        self.fingerprint_engine = fingerprint_engine
        self.reset()

    def reset(self) -> None:
        pt_ids = [
            *(w.well_id for w in self.context.monitored_wells if w.water_level_monitored),
            *(p.piezometer_id for p in self.context.piezometers),
        ]
        self._exceed_count: dict[str, int] = {p: 0 for p in pt_ids}
        self._release_count: dict[str, int] = {p: 0 for p in pt_ids}
        self._alert_active: dict[str, bool] = {p: False for p in pt_ids}
        self._alert_onset_t: dict[str, float | None] = {p: None for p in pt_ids}
        self._unavailable_start_t: dict[str, float | None] = {p: None for p in pt_ids}

    def detect_step(
        self,
        point_id: str,
        residual_frame: HydraulicResidualFrame,
        feature_map: dict[str, CausalFeatureSet],
        recovery: RecoveryAssessment | None = None,
    ) -> DetectionOutput:
        if isinstance(residual_frame, (GroundTruthSnapshot, HydraulicFieldSnapshot, SimulationConfig)):
            raise TypeError(f"Forbidden Layer A object passed to detector: {type(residual_frame).__name__}")
        if not isinstance(residual_frame, HydraulicResidualFrame):
            raise TypeError(f"Expected HydraulicResidualFrame, got {type(residual_frame).__name__}.")

        t = float(residual_frame.timestamp_days)
        res_pt: PointExpectedResponseAndResidual | None = residual_frame.points.get(point_id)
        feat_pt: CausalFeatureSet | None = feature_map.get(point_id)
        rec_phase = recovery.phase if recovery is not None else RecoveryPhase.NOT_RECOVERING

        if res_pt is None or not res_pt.residual_available or not res_pt.uncertainty_available:
            if self._unavailable_start_t.get(point_id) is None:
                self._unavailable_start_t[point_id] = t
            outage_dur = t - (self._unavailable_start_t[point_id] or t)
            stale = outage_dur >= self.stale_outage_limit_days
            ev = DetectionEvidence(
                summary="Insufficient valid observable telemetry to evaluate hydraulic consistency.",
                sensor_quality_summary=res_pt.status.value if res_pt is not None else "MISSING",
                uncertainty_notes=["Missing water-level, baseline, or flow evidence withheld from residual testing."],
                alternative_explanations=["Sensor dropout, unsampled interval, or telemetry outage."],
            )
            return DetectionOutput(
                timestamp_days=t,
                step_index=residual_frame.step_index,
                point_id=point_id,
                state=DetectionState.INSUFFICIENT_EVIDENCE,
                recovery_phase=RecoveryPhase.UNAVAILABLE,
                persistence_steps=self._exceed_count.get(point_id, 0),
                stale_alert=stale,
                evidence=ev,
            )

        self._unavailable_start_t[point_id] = None

        # Explicit sensor-fault checks before hydraulic anomaly inference
        if res_pt.observable_frozen_suspected:
            ev = DetectionEvidence(
                summary="Sensor fault suspected: repeated constant water-level values during expected drawdown/pumping.",
                deviating_measurements=[f"{point_id}:water_level"],
                expected_head_m=res_pt.expected_head_m,
                observed_head_m=res_pt.observed_head_m,
                head_residual_m=res_pt.head_residual_m,
                residual_uncertainty_m=res_pt.residual_uncertainty_m,
                sensor_quality_summary="CONSTANT_STREAK / FROZEN_SUSPECTED",
                uncertainty_notes=["Observation uncertainty elevated for frozen-reading streak."],
                alternative_explanations=["Stuck transducer / frozen telemetry register."],
            )
            return DetectionOutput(
                timestamp_days=t,
                step_index=residual_frame.step_index,
                point_id=point_id,
                state=DetectionState.SENSOR_FAULT,
                recovery_phase=rec_phase,
                head_residual_m=res_pt.head_residual_m,
                residual_uncertainty_m=res_pt.residual_uncertainty_m,
                persistence_steps=0,
                evidence=ev,
            )

        assert res_pt.head_residual_m is not None and res_pt.residual_uncertainty_m is not None
        r_head = float(res_pt.head_residual_m)
        sigma_r = max(1e-6, float(res_pt.residual_uncertainty_m))
        phys_z = r_head / sigma_r
        phys_exceed = phys_z >= self.entry_z_threshold

        # Update causal persistence state machine
        if phys_exceed:
            self._exceed_count[point_id] = self._exceed_count.get(point_id, 0) + 1
            self._release_count[point_id] = 0
            if not self._alert_active.get(point_id, False) and self._exceed_count[point_id] >= self.entry_persistence_steps:
                self._alert_active[point_id] = True
                self._alert_onset_t[point_id] = t
        elif phys_z < self.release_z_threshold:
            self._release_count[point_id] = self._release_count.get(point_id, 0) + 1
            if self._alert_active.get(point_id, False) and self._release_count[point_id] >= self.release_persistence_steps:
                self._alert_active[point_id] = False
                self._exceed_count[point_id] = 0
                self._alert_onset_t[point_id] = None
        else:
            self._release_count[point_id] = 0

        if_score = if_flagged = rob_z = rob_flagged = None
        model_ver = None
        if self.anomaly_models is not None:
            if_score, if_flagged, rob_z, rob_flagged = self.anomaly_models.score_step(feat_pt, res_pt)
            model_ver = self.anomaly_models.metadata.model_version

        fp_score = None
        if self.fingerprint_engine is not None:
            prog = min(1.0, max(0.0, t / max(1e-6, self.context.duration_days)))
            fp_score = self.fingerprint_engine.score_step(
                res_pt.expected_drawdown_m, res_pt.observed_drawdown_m, prog
            )

        scores = MethodComparisonScores(
            physics_z_score=round(phys_z, 4),
            physics_exceedance=phys_exceed,
            robust_stat_z_score=round(rob_z, 4) if rob_z is not None else None,
            robust_stat_flagged=rob_flagged,
            isolation_forest_score=round(if_score, 4) if if_score is not None else None,
            isolation_forest_flagged=if_flagged,
            fingerprint_deviation_score=round(fp_score, 4) if fp_score is not None else None,
            model_version=model_ver,
        )

        # Decision hierarchy
        if res_pt.flow_electrical_conflict_detected and not self._alert_active.get(point_id, False):
            state = DetectionState.EQUIPMENT_ANOMALY
            summary = "Flow vs. synthetic motor electrical telemetry disagreement observed on monitored well."
            alt = ["Flow meter blockage/fault", "Electrical transducer fault", "Valve throttling mismatch"]
        elif self._alert_active.get(point_id, False):
            single_pz_note = (
                " Single-piezometer data cannot uniquely distinguish unobserved pumping from sensor drift or regional decline."
                if len(self.context.piezometers) <= 1
                else ""
            )
            if rec_phase in (RecoveryPhase.ACTIVE_RECOVERY, RecoveryPhase.DISTURBED_RECOVERY):
                state = DetectionState.RECOVERY_DEVIATION
                summary = (
                    f"Possible unexplained hydraulic stress during recovery: observed head is {r_head:+.3f} m "
                    f"below model expectation ({phys_z:.1f} sigma_R).{single_pz_note}"
                )
            else:
                state = DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN
                summary = (
                    f"Possible unexplained hydraulic stress: persistent positive head residual R_head = {r_head:+.3f} m "
                    f"({phys_z:.1f}x uncertainty sigma_R = {sigma_r:.3f} m).{single_pz_note}"
                )
            alt = [
                "Unobserved nearby groundwater extraction",
                "Prescribed regional groundwater head decline (non-pumping trend)",
                "Aquifer transmissivity / storativity mismatch relative to priors",
                "Unflagged gradual piezometer sensor drift or bias",
            ]
        elif rec_phase == RecoveryPhase.ACTIVE_RECOVERY:
            state = DetectionState.RECOVERING
            summary = "Post-pumping hydraulic head recovery proceeding consistently with registered cessation."
            alt = []
        else:
            state = DetectionState.NORMAL
            summary = (
                f"Observed hydraulic head agrees with registered pumping expectations within "
                f"uncertainty (R_head = {r_head:+.3f} m, {phys_z:+.2f} sigma_R)."
            )
            alt = []

        pers_dur = (t - (self._alert_onset_t[point_id] or t)) if self._alert_active.get(point_id, False) else 0.0
        ev = DetectionEvidence(
            summary=summary,
            deviating_measurements=[f"{point_id}:water_level"] if state != DetectionState.NORMAL else [],
            expected_head_m=res_pt.expected_head_m,
            observed_head_m=res_pt.observed_head_m,
            head_residual_m=r_head,
            residual_uncertainty_m=sigma_r,
            persistence_steps=self._exceed_count.get(point_id, 0),
            persistence_duration_days=max(0.0, pers_dur),
            sensor_quality_summary=res_pt.status.value,
            method_scores=scores,
            uncertainty_notes=list(res_pt.notes),
            alternative_explanations=alt,
        )

        return DetectionOutput(
            timestamp_days=t,
            step_index=residual_frame.step_index,
            point_id=point_id,
            state=state,
            recovery_phase=rec_phase,
            head_residual_m=r_head,
            residual_uncertainty_m=sigma_r,
            persistence_steps=self._exceed_count.get(point_id, 0),
            stale_alert=False,
            evidence=ev,
        )

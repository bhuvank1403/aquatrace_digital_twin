"""CSV, JSON, and strictly observable operational event report exporters."""

from __future__ import annotations

import json
from typing import Sequence

import pandas as pd

from aquatrace.schemas.detection import (
    DetectionOutput,
    HydraulicResidualFrame,
    OperationalEventReport,
    OperationalEventSegment,
    PiezometerExpectedResponseSummary,
    PiezometerObservedResponseSummary,
    PiezometerResidualUncertaintySummary,
    RegisteredPumpActivitySummary,
)
from aquatrace.schemas.ground_truth import GroundTruthSnapshot, HydraulicFieldSnapshot
from aquatrace.schemas.simulation import ObservableSimulationContext, SimulationConfig
from aquatrace.schemas.telemetry import ChannelStatus, TelemetryFrame

_FORBIDDEN_LAYER_A_TYPES = (GroundTruthSnapshot, HydraulicFieldSnapshot, SimulationConfig)


def _reject_layer_a(obj: object, context_label: str) -> None:
    if isinstance(obj, _FORBIDDEN_LAYER_A_TYPES) or obj.__class__.__name__ == "SimulationSession":
        raise TypeError(
            f"Forbidden Layer A object ({type(obj).__name__}) passed into {context_label}."
        )


def _validate_frame_sequences(
    telemetry_frames: Sequence[TelemetryFrame],
    residual_frames: Sequence[HydraulicResidualFrame],
    detection_frames: Sequence[dict[str, DetectionOutput]],
    context_label: str,
) -> None:
    for tf in telemetry_frames:
        _reject_layer_a(tf, context_label)
        if not isinstance(tf, TelemetryFrame):
            raise TypeError(f"Expected TelemetryFrame in {context_label}, got {type(tf).__name__}.")
    for rf in residual_frames:
        _reject_layer_a(rf, context_label)
        if not isinstance(rf, HydraulicResidualFrame):
            raise TypeError(f"Expected HydraulicResidualFrame in {context_label}, got {type(rf).__name__}.")
    for df in detection_frames:
        _reject_layer_a(df, context_label)
        if not isinstance(df, dict):
            raise TypeError(f"Expected dict[str, DetectionOutput] in {context_label}, got {type(df).__name__}.")
        for det in df.values():
            _reject_layer_a(det, context_label)
            if not isinstance(det, DetectionOutput):
                raise TypeError(f"Expected DetectionOutput in {context_label}, got {type(det).__name__}.")


def _validate_operational_report(report: OperationalEventReport, context_label: str) -> OperationalEventReport:
    _reject_layer_a(report, context_label)
    if not isinstance(report, OperationalEventReport):
        raise TypeError(f"Expected OperationalEventReport, got {type(report).__name__}.")
    # Re-validate unconditionally to defeat model_construct() or post-validation in-place mutation
    return OperationalEventReport.model_validate(report.model_dump(mode="python", warnings=False))


def build_operational_event_report(
    context: ObservableSimulationContext,
    scenario_id: str,
    segment: OperationalEventSegment,
    telemetry_frames: Sequence[TelemetryFrame],
    residual_frames: Sequence[HydraulicResidualFrame],
    detection_frames: Sequence[dict[str, DetectionOutput]],
    generated_at_sim_time_days: float,
) -> OperationalEventReport:
    """Assemble a strictly observable operational report for one event segment (zero Layer A truth)."""
    _reject_layer_a(context, "build_operational_event_report")
    _reject_layer_a(segment, "build_operational_event_report")
    if not isinstance(context, ObservableSimulationContext):
        raise TypeError(f"Expected ObservableSimulationContext, got {type(context).__name__}.")
    if not isinstance(segment, OperationalEventSegment):
        raise TypeError(f"Expected OperationalEventSegment, got {type(segment).__name__}.")

    context = ObservableSimulationContext.model_validate(context.model_dump(mode="python"))
    segment = OperationalEventSegment.model_validate(segment.model_dump(mode="python"))
    _validate_frame_sequences(telemetry_frames, residual_frames, detection_frames, "build_operational_event_report")

    aq_spec = context.aquifer.get_aquifer_spec(segment.aquifer_id)
    default_aq = context.aquifer.default_aquifer_id
    aq_wells = [w for w in context.monitored_wells if (w.aquifer_layer_id or default_aq) == segment.aquifer_id]
    aq_pzs = [p for p in context.piezometers if (p.aquifer_layer_id or default_aq) == segment.aquifer_id]

    slice_pairs = [
        (tf, rf, df)
        for tf, rf, df in zip(telemetry_frames, residual_frames, detection_frames)
        if segment.start_step <= tf.step_index <= segment.end_step
    ]

    reg_activity: list[RegisteredPumpActivitySummary] = []
    for w in aq_wells:
        rates: list[float] = []
        vols: list[float] = []
        cov_statuses: list[str] = []
        for tf, _, _ in slice_pairs:
            m = tf.measurements.get(w.well_id)
            if m is None:
                continue
            if m.channel_validity.flow == ChannelStatus.VALID and m.registered_pumping_rate_m3_per_day is not None:
                rates.append(float(m.registered_pumping_rate_m3_per_day))
            if m.registered_cumulative_volume_m3 is not None:
                vols.append(float(m.registered_cumulative_volume_m3))
            if m.registered_volume_coverage is not None:
                cov_statuses.append(m.registered_volume_coverage)

        start_m = slice_pairs[0][0].measurements.get(w.well_id) if slice_pairs else None
        end_m = slice_pairs[-1][0].measurements.get(w.well_id) if slice_pairs else None
        vol_delta = (vols[-1] - vols[0]) if len(vols) >= 2 else (vols[-1] if vols else None)
        if vol_delta is not None:
            vol_delta = max(0.0, round(vol_delta, 4))
        reg_activity.append(
            RegisteredPumpActivitySummary(
                well_id=w.well_id,
                label=w.label,
                aquifer_layer_id=w.aquifer_layer_id,
                water_level_monitored=w.water_level_monitored,
                start_rate_m3_per_day=start_m.registered_pumping_rate_m3_per_day if start_m else None,
                end_rate_m3_per_day=end_m.registered_pumping_rate_m3_per_day if end_m else None,
                max_rate_m3_per_day=max(rates) if rates else None,
                registered_volume_delta_m3=vol_delta,
                coverage_status=cov_statuses[-1] if cov_statuses else "unavailable",  # type: ignore[arg-type]
            )
        )

    expected_resp: dict[str, PiezometerExpectedResponseSummary] = {}
    observed_resp: dict[str, PiezometerObservedResponseSummary] = {}
    res_unc: dict[str, PiezometerResidualUncertaintySummary] = {}

    peak_step = segment.max_residual_step_index if segment.max_residual_step_index is not None else (
        segment.peak_step_index if segment.peak_step_index is not None else segment.end_step
    )
    for p in aq_pzs:
        ref_rf = next((rf for _, rf, _ in slice_pairs if rf.step_index == peak_step), slice_pairs[-1][1] if slice_pairs else None)
        ref_df = next((df for tf, _, df in slice_pairs if tf.step_index == peak_step), slice_pairs[-1][2] if slice_pairs else None)
        rp = ref_rf.points.get(p.piezometer_id) if ref_rf else None
        det = ref_df.get(p.piezometer_id) if ref_df else None

        expected_resp[p.piezometer_id] = PiezometerExpectedResponseSummary(
            baseline_head_m=rp.baseline_head_m if rp else None,
            expected_head_m=rp.expected_head_m if rp else None,
            expected_drawdown_m=rp.expected_drawdown_m if rp else None,
        )
        observed_resp[p.piezometer_id] = PiezometerObservedResponseSummary(
            observed_head_m=rp.observed_head_m if rp else None,
            observed_drawdown_m=rp.observed_drawdown_m if rp else None,
        )
        phys_z = (
            round(float(rp.head_residual_m) / max(1e-6, float(rp.residual_uncertainty_m)), 4)
            if (rp is not None and rp.head_residual_m is not None and rp.residual_uncertainty_m is not None)
            else None
        )
        res_unc[p.piezometer_id] = PiezometerResidualUncertaintySummary(
            head_residual_m=rp.head_residual_m if rp else None,
            residual_uncertainty_m=rp.residual_uncertainty_m if rp else None,
            physics_z_score=phys_z,
            expected_head_uncertainty_m=rp.expected_head_uncertainty_m if rp else None,
            observed_head_uncertainty_m=rp.observed_head_uncertainty_m if rp else None,
            robust_stat_z_score=det.evidence.method_scores.robust_stat_z_score if det else None,
        )

    limitations = list(segment.limitations)
    default_lim = (
        "Synthetic idealized confined-aquifer digital twin output; unexplained drawdown reflects "
        "deviation from registered pumping expectations rather than legal confirmation or unknown-well localization."
    )
    if default_lim not in limitations:
        limitations.append(default_lim)

    return OperationalEventReport(
        report_id=f"REP-{segment.event_id}",
        event_id=segment.event_id,
        scenario_id=str(scenario_id),
        event_type=segment.event_state,
        classification=segment.event_state.value,
        start_time_days=segment.start_time_days,
        end_time_days=segment.end_time_days,
        duration_days=segment.duration_days,
        completion_status=segment.completion_status,
        resolution_status=segment.resolution_status,
        recovery_status=segment.recovery_status,
        incomplete_recovery=segment.incomplete_recovery,
        generated_at_sim_time_days=float(generated_at_sim_time_days),
        aquifer_id=segment.aquifer_id,
        aquifer_name=aq_spec.name,
        affected_piezometers=list(segment.affected_piezometers),
        unaffected_piezometers=list(segment.unaffected_piezometers),
        faulted_or_missing_piezometers=list(segment.faulted_or_missing_piezometers),
        registered_pump_activity=reg_activity,
        expected_hydraulic_response=expected_resp,
        observed_hydraulic_response=observed_resp,
        residual_and_uncertainty=res_unc,
        max_positive_residual_m=segment.max_positive_residual_m,
        max_residual_piezometer_id=segment.max_residual_piezometer_id,
        max_residual_timestamp_days=segment.max_residual_timestamp_days,
        uncertainty_at_max_residual_m=segment.uncertainty_at_max_residual_m,
        z_score_at_max_residual=segment.z_score_at_max_residual,
        max_z_score=segment.max_z_score,
        max_z_piezometer_id=segment.max_z_piezometer_id,
        max_z_timestamp_days=segment.max_z_timestamp_days,
        residual_at_max_z_m=segment.residual_at_max_z_m,
        uncertainty_at_max_z_m=segment.uncertainty_at_max_z_m,
        sensor_quality_status=segment.sensor_quality_status,
        evidence_level=segment.evidence_level,
        hydraulic_discrepancy_strength=segment.hydraulic_discrepancy_strength,
        cause_attribution=segment.cause_attribution,
        evidence_scope_note=segment.evidence_scope_note,
        spatial_consistency=segment.spatial_consistency,
        explanation=segment.explanation,
        limitations=limitations,
        alternative_explanations=list(segment.alternative_explanations),
    )


def export_operational_event_json(report: OperationalEventReport) -> bytes:
    """Serialize an OperationalEventReport strictly to UTF-8 JSON bytes after provenance re-validation."""
    validated = _validate_operational_report(report, "export_operational_event_json")
    return validated.model_dump_json(indent=2).encode("utf-8")


def export_operational_event_markdown(report: OperationalEventReport) -> bytes:
    """Render a clear, human-readable operational report in UTF-8 Markdown bytes (zero Layer A truth)."""
    r = _validate_operational_report(report, "export_operational_event_markdown")
    lines = [
        f"# AquaTrace Operational Event Report — {r.event_id}",
        "",
        f"- **Scenario:** `{r.scenario_id}` | **Aquifer:** `{r.aquifer_id}` ({r.aquifer_name})",
        f"- **Classification:** `{r.classification}` | **Completion Status:** `{r.completion_status}`",
        f"- **Resolution Status:** `{r.resolution_status}` | **Recovery Status:** `{r.recovery_status}` (Incomplete Recovery: `{r.incomplete_recovery}`)",
        f"- **Window:** `{r.start_time_days:.4f} d` to `{r.end_time_days:.4f} d` (Duration: `{r.duration_days:.4f} d`)",
        f"- **Sensor Quality Status:** `{r.sensor_quality_status}` | **Hydraulic Discrepancy Strength:** `{r.hydraulic_discrepancy_strength}` | **Cause Attribution:** `{r.cause_attribution}`",
        f"- **Spatial Consistency:** `{r.spatial_consistency}`",
        "",
        "## Evidence Scope & Explanation",
        r.explanation,
        "",
        f"> **Evidence Scope:** {r.evidence_scope_note}",
        "",
    ]

    if r.max_positive_residual_m is not None or r.max_z_score is not None:
        lines.append("## Peak Hydraulic Discrepancy Summary")
        if r.max_positive_residual_m is not None:
            t_r = f"{r.max_residual_timestamp_days:.4f} d" if r.max_residual_timestamp_days is not None else "N/A"
            u_r = f"{r.uncertainty_at_max_residual_m:.4f} m" if r.uncertainty_at_max_residual_m is not None else "N/A"
            z_r = f"{r.z_score_at_max_residual:+.4f}" if r.z_score_at_max_residual is not None else "N/A"
            lines.append(
                f"- **Max Positive Residual:** `{r.max_positive_residual_m:+.4f} m` at `{r.max_residual_piezometer_id}` "
                f"(`t = {t_r}`, `sigma_R = {u_r}`, `z = {z_r}`)"
            )
        if r.max_z_score is not None:
            t_z = f"{r.max_z_timestamp_days:.4f} d" if r.max_z_timestamp_days is not None else "N/A"
            r_z = f"{r.residual_at_max_z_m:+.4f} m" if r.residual_at_max_z_m is not None else "N/A"
            u_z = f"{r.uncertainty_at_max_z_m:.4f} m" if r.uncertainty_at_max_z_m is not None else "N/A"
            lines.append(
                f"- **Max Normalized Residual (z):** `{r.max_z_score:+.4f}` at `{r.max_z_piezometer_id}` "
                f"(`t = {t_z}`, `R_head = {r_z}`, `sigma_R = {u_z}`)"
            )
        lines.append("")

    lines.extend([
        "## Piezometer Hydraulic & Residual Summary",
        f"- **Affected Piezometers:** {', '.join(r.affected_piezometers) or 'None'}",
        f"- **Unaffected Piezometers:** {', '.join(r.unaffected_piezometers) or 'None'}",
        f"- **Faulted / Missing:** {', '.join(r.faulted_or_missing_piezometers) or 'None'}",
        "",
        "| Piezometer | Expected Head (m) | Observed Head (m) | Residual R_head (m) | Uncertainty sigma_R (m) | Physics z |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ])
    for pz_id in sorted(r.residual_and_uncertainty):
        ex = r.expected_hydraulic_response.get(pz_id)
        ob = r.observed_hydraulic_response.get(pz_id)
        ru = r.residual_and_uncertainty.get(pz_id)
        eh = f"{ex.expected_head_m:.3f}" if (ex and ex.expected_head_m is not None) else "N/A"
        oh = f"{ob.observed_head_m:.3f}" if (ob and ob.observed_head_m is not None) else "MISSING"
        rh = f"{ru.head_residual_m:+.3f}" if (ru and ru.head_residual_m is not None) else "N/A"
        sr = f"{ru.residual_uncertainty_m:.3f}" if (ru and ru.residual_uncertainty_m is not None) else "N/A"
        pz = f"{ru.physics_z_score:+.2f}" if (ru and ru.physics_z_score is not None) else "N/A"
        lines.append(f"| `{pz_id}` | {eh} | {oh} | {rh} | {sr} | {pz} |")

    lines.extend(["", "## Registered Pump Activity (Observable Only)"])
    for w in r.registered_pump_activity:
        lines.append(
            f"- `{w.well_id}`: start={w.start_rate_m3_per_day}, end={w.end_rate_m3_per_day} m³/d, "
            f"delta_vol={w.registered_volume_delta_m3} m³, coverage=`{w.coverage_status}`"
        )
    if r.alternative_explanations:
        lines.extend(["", "## Alternative Physical Explanations"])
        lines.extend(f"- {alt}" for alt in r.alternative_explanations)
    lines.extend(["", "## Limitations & Disclaimer", *[f"- {lim}" for lim in r.limitations], "", f"> {r.disclaimer}"])
    return "\n".join(lines).encode("utf-8")


def export_operational_event_csv(
    segment: OperationalEventSegment,
    context: ObservableSimulationContext,
    telemetry_frames: Sequence[TelemetryFrame],
    residual_frames: Sequence[HydraulicResidualFrame],
    detection_frames: Sequence[dict[str, DetectionOutput]],
) -> bytes:
    """Export strictly observable time-series rows for one event window (zero Layer A truth)."""
    _reject_layer_a(segment, "export_operational_event_csv")
    _reject_layer_a(context, "export_operational_event_csv")
    if not isinstance(segment, OperationalEventSegment):
        raise TypeError(f"Expected OperationalEventSegment, got {type(segment).__name__}.")
    if not isinstance(context, ObservableSimulationContext):
        raise TypeError(f"Expected ObservableSimulationContext, got {type(context).__name__}.")

    segment = OperationalEventSegment.model_validate(segment.model_dump(mode="python"))
    context = ObservableSimulationContext.model_validate(context.model_dump(mode="python"))
    _validate_frame_sequences(telemetry_frames, residual_frames, detection_frames, "export_operational_event_csv")

    default_aq = context.aquifer.default_aquifer_id
    aq_wells = [w.well_id for w in context.monitored_wells if (w.aquifer_layer_id or default_aq) == segment.aquifer_id]
    aq_pzs = [p.piezometer_id for p in context.piezometers if (p.aquifer_layer_id or default_aq) == segment.aquifer_id]

    rows: list[dict[str, object]] = []
    for tf, rf, df in zip(telemetry_frames, residual_frames, detection_frames):
        if not (segment.start_step <= tf.step_index <= segment.end_step):
            continue
        for pz_id in aq_pzs:
            m = tf.measurements.get(pz_id)
            rp = rf.points.get(pz_id)
            det = df.get(pz_id)
            row: dict[str, object] = {
                "event_id": segment.event_id,
                "aquifer_id": segment.aquifer_id,
                "resolution_status": segment.resolution_status,
                "recovery_status": segment.recovery_status,
                "step_index": tf.step_index,
                "timestamp_days": tf.timestamp_days,
                "piezometer_id": pz_id,
                "observed_head_m": m.measured_head_m if m else None,
                "water_level_status": m.channel_validity.water_level.value if m else "NOT_SAMPLED",
                "expected_head_m": rp.expected_head_m if rp else None,
                "head_residual_m": rp.head_residual_m if rp else None,
                "residual_uncertainty_m": rp.residual_uncertainty_m if rp else None,
                "residual_status": rp.status.value if rp else None,
                "detection_state": det.state.value if det else None,
            }
            for w_id in aq_wells:
                wm = tf.measurements.get(w_id)
                row[f"{w_id}_registered_flow_m3_per_day"] = wm.registered_pumping_rate_m3_per_day if wm else None
                row[f"{w_id}_flow_status"] = wm.channel_validity.flow.value if wm else "NOT_SAMPLED"
            rows.append(row)
    return pd.DataFrame(rows).to_csv(index=False).encode("utf-8")


def export_timeseries_csv(df: pd.DataFrame) -> bytes:
    """Serialize observable (or evaluation) simulation table cleanly to UTF-8 CSV bytes."""
    return df.to_csv(index=False).encode("utf-8")


def export_report_json(
    scenario_id: str,
    baseline_mode: str,
    evaluation_metrics: dict[str, object],
    latest_evidence_summary: dict[str, object],
    disclaimer: str = (
        "Synthetic simulation outputs only. Not empirically calibrated field groundwater data. "
        "Positive head residuals indicate possible unexplained hydraulic stress, not legal proof."
    ),
) -> bytes:
    payload = {
        "scenario_id": scenario_id,
        "baseline_mode": baseline_mode,
        "disclaimer": disclaimer,
        "evaluation_metrics": evaluation_metrics,
        "latest_detection_evidence": latest_evidence_summary,
    }
    return json.dumps(payload, indent=2).encode("utf-8")


def serialize_scenario_json(config: SimulationConfig) -> bytes:
    return config.model_dump_json(indent=2).encode("utf-8")

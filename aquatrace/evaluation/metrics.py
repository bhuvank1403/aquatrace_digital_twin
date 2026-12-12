"""Layer E post-hoc evaluation metrics & method comparisons (NEVER feeds back into Layer D)."""

from __future__ import annotations

import math
from typing import Sequence

import pandas as pd

from aquatrace.schemas.detection import DetectionOutput, DetectionState, HydraulicResidualFrame
from aquatrace.schemas.ground_truth import GroundTruthSnapshot
from aquatrace.schemas.telemetry import TelemetryFrame


def evaluate_detection_run(
    point_id: str,
    detections: Sequence[DetectionOutput],
    ground_truth: Sequence[GroundTruthSnapshot],
) -> dict[str, object]:
    """Compare finished Layer D detection outputs against Layer A ground truth (post-hoc only)."""
    if len(detections) != len(ground_truth):
        raise ValueError("detections and ground_truth lengths must match.")

    anomaly_states = {DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN, DetectionState.RECOVERY_DEVIATION}

    tp = fp = fn = tn = 0
    first_gt_onset: float | None = None
    first_det_onset: float | None = None
    sensor_fault_steps = 0
    insufficient_steps = 0

    for det, gt in zip(detections, ground_truth):
        gt_pos = bool(gt.hidden_extraction_active_any)
        pred_pos = det.state in anomaly_states
        if det.state == DetectionState.SENSOR_FAULT:
            sensor_fault_steps += 1
        if det.state == DetectionState.INSUFFICIENT_EVIDENCE:
            insufficient_steps += 1

        if gt_pos and first_gt_onset is None:
            first_gt_onset = gt.timestamp_days
        if pred_pos and first_det_onset is None:
            first_det_onset = det.timestamp_days

        if gt_pos and pred_pos:
            tp += 1
        elif (not gt_pos) and pred_pos:
            fp += 1
        elif gt_pos and (not pred_pos):
            fn += 1
        else:
            tn += 1

    precision = tp / (tp + fp) if (tp + fp) > 0 else None
    recall = tp / (tp + fn) if (tp + fn) > 0 else None
    f1 = (
        2.0 * precision * recall / (precision + recall)
        if (precision is not None and recall is not None and (precision + recall) > 0.0)
        else None
    )
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    latency_days = (
        max(0.0, first_det_onset - first_gt_onset)
        if (first_gt_onset is not None and first_det_onset is not None)
        else None
    )

    return {
        "point_id": point_id,
        "total_steps": len(detections),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
        "f1_score": f1,
        "false_positive_rate": fpr,
        "ground_truth_onset_days": first_gt_onset,
        "first_detection_days": first_det_onset,
        "detection_latency_days": latency_days,
        "sensor_fault_steps": sensor_fault_steps,
        "insufficient_evidence_steps": insufficient_steps,
    }


def benchmark_methods_dataframe(
    point_id: str,
    detections: Sequence[DetectionOutput],
    ground_truth: Sequence[GroundTruthSnapshot],
) -> pd.DataFrame:
    """Compare Physics residual, Robust Statistical, Isolation Forest, and Hybrid side-by-side."""
    rows: list[dict[str, object]] = []
    methods = (
        ("Physics Residual (|R_head|/sigma_R >= 3)", lambda d: bool(d.evidence.method_scores.physics_exceedance)),
        ("Robust Statistical (MAD/z >= 3)", lambda d: bool(d.evidence.method_scores.robust_stat_flagged)),
        ("Isolation Forest (unsupervised)", lambda d: bool(d.evidence.method_scores.isolation_forest_flagged)),
        (
            "Hybrid (Physics + Persistence + Quality)",
            lambda d: d.state in (DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN, DetectionState.RECOVERY_DEVIATION),
        ),
    )

    for label, pred_fn in methods:
        tp = fp = fn = tn = 0
        for det, gt in zip(detections, ground_truth):
            gt_pos = bool(gt.hidden_extraction_active_any)
            pred = pred_fn(det)
            if gt_pos and pred:
                tp += 1
            elif (not gt_pos) and pred:
                fp += 1
            elif gt_pos and not pred:
                fn += 1
            else:
                tn += 1
        prec = tp / (tp + fp) if (tp + fp) > 0 else math.nan
        rec = tp / (tp + fn) if (tp + fn) > 0 else math.nan
        f1 = (2 * prec * rec / (prec + rec)) if (not math.isnan(prec) and not math.isnan(rec) and (prec + rec) > 0) else math.nan
        fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
        rows.append(
            {
                "Method": label,
                "TP": tp,
                "FP": fp,
                "FN": fn,
                "TN": tn,
                "Precision": round(prec, 4) if not math.isnan(prec) else None,
                "Recall": round(rec, 4) if not math.isnan(rec) else None,
                "F1": round(f1, 4) if not math.isnan(f1) else None,
                "FPR": round(fpr, 4),
            }
        )
    return pd.DataFrame(rows)


def build_timeseries_dataframe(
    point_id: str,
    telemetry_frames: Sequence[TelemetryFrame],
    residual_frames: Sequence[HydraulicResidualFrame],
    detections: Sequence[DetectionOutput],
    ground_truth: Sequence[GroundTruthSnapshot] | None = None,
) -> pd.DataFrame:
    """Build unified observable (and optional Layer E ground-truth) DataFrame for UI/export."""
    records: list[dict[str, object]] = []
    for idx, (tf, rf, det) in enumerate(zip(telemetry_frames, residual_frames, detections)):
        pz_meas = tf.measurements.get(point_id)
        pt_res = rf.points.get(point_id)
        row: dict[str, object] = {
            "step_index": tf.step_index,
            "timestamp_days": tf.timestamp_days,
            "point_id": point_id,
            "observed_head_m": pz_meas.measured_head_m if pz_meas else None,
            "water_level_status": pz_meas.channel_validity.water_level.value if pz_meas else "NOT_SAMPLED",
            "expected_head_m": pt_res.expected_head_m if pt_res else None,
            "expected_drawdown_m": pt_res.expected_drawdown_m if pt_res else None,
            "observed_drawdown_m": pt_res.observed_drawdown_m if pt_res else None,
            "head_residual_m": pt_res.head_residual_m if pt_res else None,
            "residual_uncertainty_m": pt_res.residual_uncertainty_m if pt_res else None,
            "expected_head_uncertainty_m": pt_res.expected_head_uncertainty_m if pt_res else None,
            "observed_head_uncertainty_m": pt_res.observed_head_uncertainty_m if pt_res else None,
            "residual_status": pt_res.status.value if pt_res else None,
            "detection_state": det.state.value,
            "recovery_phase": det.recovery_phase.value,
            "persistence_steps": det.persistence_steps,
            "physics_z_score": det.evidence.method_scores.physics_z_score,
            "isolation_forest_score": det.evidence.method_scores.isolation_forest_score,
            "robust_stat_z_score": det.evidence.method_scores.robust_stat_z_score,
            "fingerprint_deviation": det.evidence.method_scores.fingerprint_deviation_score,
        }
        # Include monitored well registered flows
        for m_id, meas in tf.measurements.items():
            if meas.point_kind == "monitored_well":
                row[f"{m_id}_flow_m3_per_day"] = meas.registered_pumping_rate_m3_per_day
                row[f"{m_id}_volume_m3"] = meas.registered_cumulative_volume_m3
                row[f"{m_id}_coverage"] = meas.registered_volume_coverage
        if ground_truth is not None and idx < len(ground_truth):
            gt = ground_truth[idx]
            row["gt_true_head_m"] = gt.true_heads_m.get(point_id)
            row["gt_true_drawdown_m"] = gt.true_drawdowns_m.get(point_id)
            row["gt_hidden_extraction_active"] = gt.hidden_extraction_active_any
            for w_id, rate in gt.actual_well_rates_m3_per_day.items():
                row[f"gt_{w_id}_actual_rate_m3_per_day"] = rate
        records.append(row)
    return pd.DataFrame(records)

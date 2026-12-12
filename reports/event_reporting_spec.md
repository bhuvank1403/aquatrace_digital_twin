# AQUATRACE — Operational Event Reporting Specification

**Scope:** Stage 0 Correction 9 (Strictly Observable Operational Event Reports Excluding All Hidden Ground Truth)

---

## 1. Operational vs. Layer E Reporting Separation

Inspecting [evaluation/metrics.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/evaluation/metrics.py#L137-L185) and [evaluation/exporter.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/evaluation/exporter.py#L1-L38) shows that existing exports live solely in Tab 6 (`Evaluation and Reporting`) and bundle `GroundTruthSnapshot` (`gt_true_head_m`, `gt_hidden_extraction_active`, `gt_<well>_actual_rate_m3_per_day`) alongside evaluation metrics.

Under the redesigned digital twin:
- **Operational Event Reports (`Layer B–D Strictly`):** Generated per segmented operational event (`OperationalEventSegment`) directly from the **Live Site Control Room (Panel D)**. They represent what a real-world groundwater monitoring agency could legally and technically output from observable gauges alone—containing **ZERO references to Layer A ground truth** (`GroundTruthSnapshot`, unmonitored `borewell_c`, hidden schedules, true volumes $V_{\text{true}}$, or injected fault labels).
- **Post-Hoc Layer E Audit Reports:** Remain strictly inside **Tab 3 (`Post-Hoc Layer E Audit`)** for synthetic validation accuracy, confusion metrics, and educational truth comparison.

---

## 2. Pydantic Contract: `OperationalEventReport` (`extra="forbid"`)

Defined in `aquatrace/schemas/detection.py` with `model_config = ConfigDict(extra="forbid")` so any accidental injection of ground-truth keys raises an immediate `ValidationError`:

| Field Group | Fields | Source Layer | Verification Rule |
| :--- | :--- | :--- | :--- |
| **Header & Scope** | `report_id`, `event_id`, `scenario_id`, `aquifer_id`, `aquifer_name`, `generated_at_sim_time_days`, `baseline_mode`, `scientific_disclaimer` | `ObservableSimulationContext` | Fixed disclaimer: *"Synthetic confined Theis simulation output using observable telemetry only. Does not establish real-world field accuracy, hidden source location, or legal proof of unauthorized extraction."* |
| **Event Lifecycle** | `event_state` (one of 9 `SegmentedEventState` values), `start_time_days`, `end_time_days`, `duration_days`, `completion_status` (`ACTIVE` \| `RECOVERED` \| `INTERRUPTED` \| `SIMULATION_END`), `incomplete_recovery_flag` | `OperationalEventSegmenter` (Layer D) | `end_time_days >= start_time_days` (strictly causal timestamps). |
| **Observable Pumping Summary** | `involved_monitored_wells` (`well_id`, `start_rate_m3d`, `end_rate_m3d`, `registered_volume_delta_m3`, `flow_coverage_status`, `flow_coverage_ratio`, `water_level_monitored`) | `TelemetryFrame` + `ObservableWellView` (Layer B) | **Strictly excludes** `monitored=False` wells (`borewell_c`); never substitutes `0.0` for `MISSING` flow volume. |
| **Piezometer Hydraulic Metrics** | `per_piezometer_summary` (`pz_id`, `aquifer_id`, `min_observed_head_m`, `expected_head_at_min_m`, `peak_head_residual_m`, `uncertainty_at_peak_m`, `peak_z_score`, `dominant_detection_state`, `channel_availability_pct`) | Layer B/C/D per PZ | Only includes dedicated piezometers (or wells with `water_level_monitored=True`). |
| **Evidence & Reasoning** | `method_scores_at_peak` (`physics_z`, `robust_stat_z`, `iforest_score`, `iforest_threshold`, `fingerprint_deviation`), `uncertainty_breakdown_m` (`σ_T, σ_S, σ_Q, σ_H0, σ_struct, σ_cov, σ_obs`), `recovery_summary` (`phase`, `recovery_pct`, `t50/t80/t90`, `incomplete_recovery`), `alternative_explanations` | Layer D (`DetectionOutput`, `RecoveryAssessment`) | Lists competing physical causes (`unobserved extraction`, `prescribed regional decline`, `T/S prior error`, `unflagged sensor drift`). |
| **Time-Series Slice** | `observable_timeseries_columns` (optional CSV companion with strictly Layer B/C/D columns for `[start_t, end_t]`) | `build_timeseries_dataframe(..., ground_truth=None)` | `ground_truth=None` enforced inside exporter function signature. |

---

## 3. Export Formats & Runtime Isolation Enforcement

1. **Supported Export Formats in `aquatrace/evaluation/exporter.py`:**
   - `export_operational_event_json(report: OperationalEventReport) -> bytes`
   - `export_operational_event_markdown(report: OperationalEventReport) -> bytes` (human-readable engineering/audit summary with tables and caveats)
   - `export_operational_event_csv(point_id, segment, telemetry_frames, residual_frames, detections) -> bytes` (`ground_truth` parameter **absent** from function signature!)
2. **Runtime Isolation Guards:**
   - All operational report builder functions verify `not isinstance(obj, (SimulationSession, SimulationConfig, GroundTruthSnapshot, HydraulicFieldSnapshot))` and raise `TypeError` immediately.
   - Automated denylist audit in `pytest`: serialized JSON, Markdown, and CSV bytes produced on `S06` / `S14` **must contain zero occurrences** of `"borewell_c"`, `"well_b"`, `"unmonitored"`, `"gt_"`, `"true_heads"`, `"actual_well_rates"`, or `"illegal extraction"`.

---

## 4. Requirement Classification Table (Event Reporting)

| Requirement | Classification | Target Modules |
| :--- | :--- | :--- |
| Structured JSON / CSV export primitives (`exporter.py`, `metrics.py`) | **Already supported** | `evaluation/exporter.py`, `evaluation/metrics.py` |
| Enforce `ground_truth=None` operational-only CSV button in monitoring view (`P6`) | **Requires modification** | `ui/panels.py` / new `ui/event_panels.py`, `evaluation/exporter.py` |
| `OperationalEventReport` Pydantic schema (`extra="forbid"`) | **Requires new implementation** | `schemas/detection.py` |
| Per-event operational Markdown/JSON/CSV builders with runtime guards | **Requires new implementation** | `evaluation/exporter.py`, `detection/event_segmenter.py` |
| Layer E post-hoc comparison reports (`gt_*` included) | **Already supported** (kept separate) | `evaluation/metrics.py`, Tab 3 Post-Hoc Audit |

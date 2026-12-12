# AquaTrace — Stage 3E & Stage 3F Implementation Report

## 1. Scope & Objective

This phase implemented **Stage 3E (Live Hydraulic & Piezometer Monitoring)** and **Stage 3F (Multi-Piezometer & Hydraulic Fingerprint Intelligence)** on top of the accepted Stage 2.1 backend and Stage 3D.1 UI design system. Stage 3G–3I panels (`Operational Events` timeline, `Evidence Reports` export UI, and final visual polish) remain out of scope for this phase.

## 2. Backend-to-UI Data Source Mapping

| UI Element | Backend Data Source |
|---|---|
| Monitoring Overview KPIs (`render_sensor_monitoring_view`) | `ctrl.telemetry_frames[-1]`, `ctrl.detection_frames[-1]`, `ctrl.observable_context` |
| Aquifer & Piezometer Selectors | `ctrl.observable_context.aquifer.get_solved_aquifers()`, `ctrl.observable_context.piezometers` |
| Individual Piezometer Summary | `TelemetryFrame.measurements[pt_id]`, `HydraulicResidualFrame.points[pt_id]`, `DetectionOutput`, `AquiferMultiPiezometerResponse.per_piezometer[pt_id]` |
| Expected vs Observed Head Chart | `build_timeseries_dataframe(..., ground_truth=None)` (`expected_head_m`, `observed_head_m`, `residual_uncertainty_m`), `_extract_anomaly_intervals`, `_extract_transition_times` |
| Drawdown Comparison Chart | `expected_drawdown_m`, `observed_drawdown_m`, `baseline_head_m`, `baseline_mode` |
| Signed & Standardized Residual Charts | `head_residual_m`, `residual_uncertainty_m`, `DetectionOutput.evidence.method_scores.physics_z_score`, `DetectionOutput.state`, `DetectionOutput.persistence_steps` |
| Registered Extraction Context | `TelemetryFrame.measurements[well_id].registered_pumping_rate_m3_per_day`, `registered_cumulative_volume_m3`, `channel_validity.flow` |
| Multi-Piezometer Aquifer Cards | `ctrl.multi_pz_frames[-1][aq_id]`, `ctrl.event_snapshots[-1][aq_id]`, active `OperationalEventSegment` |
| Operational Spatial Map | `ctrl.observable_context.monitored_wells`, `ctrl.observable_context.piezometers`, `ctrl.residual_frames[-1]`, `ctrl.detection_frames[-1]` |
| ML Status Transparency | `ctrl.ml_status` (`DEFERRED_MULTI_AQUIFER` for multi-aquifer scenarios) |

## 3. Modified and Added Files

- **Modified:**
  - [charts.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/ui/charts.py) — Applied Stage 3D.1 Plotly dark theme (`get_plotly_theme_layout()`), enhanced `build_head_comparison_figure` (`±1σ_R` uncertainty band explicitly labeled *Not a 95% CI*, current time marker, operational pumping transitions, operational anomaly intervals, `connectgaps=False`), enhanced `build_residual_uncertainty_figure`, added `build_drawdown_comparison_figure`, `build_standardized_residual_figure`, `build_multi_pz_head_comparison_figure`, `build_multi_pz_residual_comparison_figure` (separate `m` vs dimensionless `z` axes), and `build_operational_monitoring_map`.
  - [panels.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/ui/panels.py) — Implemented Stage 3E (`render_sensor_monitoring_view`) and Stage 3F (`render_detection_view`), plus operational-only helpers `_extract_anomaly_intervals`, `_extract_transition_times`, and `_spatial_consistency_explanation`.
- **Added:**
  - [test_stage3e_3f_monitoring_and_fingerprints.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/tests/test_stage3e_3f_monitoring_and_fingerprints.py) — 6 dedicated Stage 3E–3F regression, `AppTest`, S13/S14, and truth-isolation tests.
  - [stage3e_3f_implementation_report.md](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/reports/stage3e_3f_implementation_report.md)
  - [stage3e_3f_test_results.md](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/reports/stage3e_3f_test_results.md)

## 4. Scientific Interpretation Safeguards & Truth Isolation

- **Residual Sign Convention:** `R_head = H_expected - H_observed` (positive = observed head lower than expected).
- **Uncertainty Semantics:** `±1σ_R` and `±3σ_R` bands are explicitly labeled as expected-response uncertainty / uncertainty-derived reference bands, never as 95% confidence intervals or illegal-extraction probabilities.
- **Missing Data:** Missing/unsampled measurements remain `None`/`NaN` (`connectgaps=False`) and are never zero-filled or forward-filled.
- **Cause Attribution & ML Deferral:** `cause_attribution` remains `UNDETERMINED` unless supported by independent evidence; `DEFERRED_MULTI_AQUIFER` explicitly informs users that physics-based response, uncertainty, and multi-piezometer evidence are active without ML inference.
- **Layer A Truth Isolation:** Operational charts, maps, cards, and dataframes never receive hidden well IDs, coordinates, rates, schedules, or true hydraulic fields (`ground_truth=None`, `include_truth=False`).

## 5. Known Limitations & Local Launch

- Browser visual inspection via Chrome DevTools was unavailable in this environment (`DevToolsActivePort` not enabled); all Streamlit UI rendering and interactions were verified via `AppTest`.
- **Local Launch Command:**
  ```powershell
  .\.venv\Scripts\python.exe -m streamlit run app.py
  ```

**Final Status:** `STAGE 3E–3F COMPLETE — AWAITING MONITORING REVIEW`

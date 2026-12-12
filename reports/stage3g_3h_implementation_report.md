# AquaTrace — Stage 3G & Stage 3H Implementation Report

## 1. Scope & Objective

This phase implemented **Stage 3G (Operational Event Monitoring & Recovery Monitoring)** and **Stage 3H (Operational Evidence Reporting)** using the accepted Stage 2.1 backend and Stage 3D.1 UI design system. Stage 3I (final polish and full-suite acceptance) and Stage 4 remain out of scope.

## 2. Modified and Added Files

- **Modified:**
  - [charts.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/ui/charts.py) — Added `build_operational_event_timeline_figure()` rendering chronological operational event segments and milestones across aquifers.
  - [panels.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/ui/panels.py) — Implemented `render_operational_events_view()`, `render_recovery_monitoring_view()`, and `render_evidence_reports_view()`, with unique `plotly_chart` keys (`ev_timeline_chart`, `ev_head_chart`, `ev_res_chart`, `rec_mon_recovery_chart`, `det_recovery_chart`).
  - [app.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/app.py) — Replaced Stage 3G/3H placeholders in `Monitoring & Intelligence` sub-tabs with `render_operational_events_view`, `render_recovery_monitoring_view`, and `render_evidence_reports_view`.
- **Added:**
  - [test_stage3g_3h_events_recovery_and_reports.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/tests/test_stage3g_3h_events_recovery_and_reports.py) — 4 dedicated Stage 3G–3H regression, controlled S14 recovery experiment, export isolation, and `AppTest` tests.
  - [stage3g_3h_implementation_report.md](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/reports/stage3g_3h_implementation_report.md)
  - [stage3g_3h_test_results.md](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/reports/stage3g_3h_test_results.md)

## 3. Backend Data Sources & Functional Summary

- **Operational Events (`render_operational_events_view`):** Consumes `ctrl.get_operational_events(include_milestones=True)` and `ctrl.event_snapshots[-1]`. Displays per-aquifer active event state, active/historical event counts, interactive event selector, chronological timeline, separate extrema (`max_positive_residual_m` vs `max_z_score` with separate timestamps and piezometers), `resolution_status`, `recovery_status`, `completion_status`, `cause_attribution`, `alternative_explanations`, and synchronized head/residual charts.
- **Recovery Monitoring (`render_recovery_monitoring_view`):** Consumes `ctrl.recovery_frames[-1][pt_id]` (`RecoveryAssessment`) and aquifer `OperationalEventSegment.recovery_status` / `resolution_status`. Displays `RecoveryPhase`, progress %, remaining drawdown, expected remaining drawdown, recovery deviation, pre-pumping baseline, cessation drawdown, recovery rate, `t50/t80/t90` projections, and `build_recovery_figure`. Explicitly clarifies that simulation termination, observational anomaly resolution during pumping, and hydraulic recovery do not prove sustainability or volume replenishment.
- **Evidence Reports (`render_evidence_reports_view`):** Consumes `ctrl.generate_operational_event_report(event_id)` passively (never calls `finalize()` or advances simulation time). Clearly distinguishes `PROVISIONAL (SIMULATION IN PROGRESS)` vs `FINALIZED AT SIMULATION END`, previews `OperationalEventReport` fields (`registered_pump_activity`, `residual_and_uncertainty`, `evidence_scope_note`, `cause_attribution`, `alternative_explanations`, `limitations`, `disclaimer`), and exports validated `JSON`, `Markdown`, and `CSV` via `export_operational_event_json`, `export_operational_event_markdown`, and `export_operational_event_csv`.

## 4. Known Limitations & Local Launch

- Full 115-test regression suite is intentionally deferred to the Stage 3I acceptance gate per Section 12.
- **Local Launch Command:**
  ```powershell
  .\.venv\Scripts\python.exe -m streamlit run app.py
  ```

**Final Status:** `STAGE 3G–3H IMPLEMENTED — TARGETED VERIFICATION PASSED — AWAITING STAGE 3I FULL ACCEPTANCE`

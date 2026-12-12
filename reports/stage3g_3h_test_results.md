# AquaTrace — Stage 3G & Stage 3H Test Results

## 1. Targeted Verification Results

- **`compileall -q aquatrace tests`:** Exit code `0` (verified after final edit).
- **Stage 3G–3H, `test_streamlit_ui.py` & Stage 3D.1 Suite (`task-898`):**
  - Command: `.\.venv\Scripts\python.exe -m pytest tests/test_stage3g_3h_events_recovery_and_reports.py tests/test_streamlit_ui.py tests/test_stage3d1_design_system.py -v --durations=10`
  - Result: **12 passed** in `43.26s` (`0 failed`, `0 skipped`, exit code `0`).
- **Remaining `AppTest` UI & Lifecycle Tests (`task-902`):**
  - Command: `.\.venv\Scripts\python.exe -m pytest tests/test_stage3e_3f_monitoring_and_fingerprints.py tests/test_stage3c_3d_controls_and_sandbox.py tests/test_stage3_ui_and_3d.py -k "apptest or play_pause or navigation" -v --durations=10`
  - Result: **4 passed, 17 deselected** in `15.72s` (`0 failed`, exit code `0`).
- **Prior Non-UI Stage 3E–3F, 3C–3D, 3B & Isolation Tests (`task-884`):**
  - All 20 non-AppTest tests in `test_stage3e_3f_monitoring_and_fingerprints.py`, `test_stage3c_3d_controls_and_sandbox.py`, `test_stage3_ui_and_3d.py`, and `test_isolation_and_causality.py` passed (`0` failures after fixing the `panels.py` display-only `PiezometerResidualUncertaintySummary` attribute in `task-898`/`task-902`).

## 2. S13, S14 & Controlled Recovery Experiment Evidence

- **S13 (`test_stage3g_3h_s13_and_s14_events_extrema_and_exports`):** Verified zero `POSSIBLE_UNEXPLAINED_EXTRACTION` events and valid `build_operational_event_timeline_figure` generation.
- **S14 (`test_stage3g_3h_s13_and_s14_events_extrema_and_exports`):** Verified 1 deep-aquifer `POSSIBLE_UNEXPLAINED_EXTRACTION` segment affecting `{"pz_1", "pz_3"}` with `cause_attribution == "UNDETERMINED"`, `resolution_status == "TRUNCATED_AT_SIMULATION_END"`, separate `max_positive_residual_m` and `max_z_score` extrema/timestamps, and zero `borewell_c` / `220.0` leakage across JSON, Markdown, and CSV exports.
- **Controlled S14 Sandbox Experiment (`task-860` & `test_stage3g_3h_controlled_s14_sandbox_recovery_experiment_and_passive_provisional_report`):**
  - Baseline + registered pumping (`100` steps) -> hidden `borewell_c` ON (`220.0 m3/d`, `120` steps) -> active `POSSIBLE_UNEXPLAINED_EXTRACTION` segment (`EVT-aq_deep_confined-0006`) -> passive provisional report (`resolution_status == "ACTIVE"`, time unchanged) -> hidden `borewell_c` OFF (`0.0 m3/d`, `150` steps) -> transitions to `CLOSED_SUPERSEDED` -> `AMBIGUOUS_RESPONSE` -> `EVENT_COMPLETED` with `RESOLVED_OBSERVATIONALLY` and `recovery_status == "NOT_APPLICABLE"` -> resumes `ACTIVE_PUMPING`.

## 3. Protected Module, Preset Integrity & Deferred Full Regression

- **Protected Modules (8/8 SHA-256 unchanged)** and **`S01`–`S14` Presets:** Confirmed unmodified via `git status -s` and SHA-256 verification.
- **Deferred Full Regression:** Per Section 12, the complete 115-test regression suite is intentionally deferred to the Stage 3I acceptance gate (last full baseline was `111 passed` prior to adding the 4 Stage 3G–3H tests).

## 4. Manual Interactive Verification Instructions

1. Launch the app: `.\.venv\Scripts\python.exe -m streamlit run app.py`
2. Load **S14** in the sidebar, click **Step (+1)** / **Run +10** / **Run +50** (or **Play**).
3. Inspect **Monitoring & Intelligence -> Operational Events**, **Recovery Monitoring**, and **Evidence Reports** (including JSON/Markdown/CSV downloads).

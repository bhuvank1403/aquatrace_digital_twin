# AquaTrace — Stage 3E & Stage 3F Test Results

## 1. Automated Test Results

- **`compileall -q aquatrace tests`:** Exit code `0`.
- **Targeted Stage 3E–3F, 3D.1, 3C–3D, UI & Isolation Suite (`task-776`):**
  - Command: `.\.venv\Scripts\python.exe -m pytest tests/test_stage3e_3f_monitoring_and_fingerprints.py tests/test_stage3d1_design_system.py tests/test_stage3c_3d_controls_and_sandbox.py tests/test_stage3_ui_and_3d.py tests/test_streamlit_ui.py tests/test_isolation_and_causality.py -v`
  - Result: **32 passed** in `90.48s` (`0 failed`, `0 skipped`, exit code `0`).
- **Full Regression Suite (`task-780`):**
  - Command: `.\.venv\Scripts\python.exe -m pytest -v`
  - Result: **111 passed** in `1783.74s (0:29:43)` (`0 failed`, `0 skipped`, `0 deselected`, exit code `0`).

## 2. Actual S13 & S14 Scenario Verification (`task-781`)

- **S13 (`S13_site_two_aquifer_baseline.json`):**
  - Steps: `577`
  - ML Status: `DEFERRED_MULTI_AQUIFER`
  - Shallow Confined Aquifer (`aq_shallow_confined`): `CONSISTENT_WITH_REGISTERED`, affected=`[]`, max residual=`0.0022 m`, max z=`0.0324`
  - Deep Confined Aquifer (`aq_deep_confined`): `CONSISTENT_WITH_REGISTERED`, affected=`[]`, max residual=`0.0026 m`, max z=`0.093`
  - Operational Anomaly Intervals: `pz_1=[]`, `pz_2=[]`, `pz_3=[]`
- **S14 (`S14_site_hidden_extraction.json`):**
  - Steps: `577`
  - ML Status: `DEFERRED_MULTI_AQUIFER`
  - Shallow Confined Aquifer (`aq_shallow_confined`): `CONSISTENT_WITH_REGISTERED`, affected=`[]`, max residual=`0.0075 m`, max z=`0.1115` (`pz_2=[]`)
  - Deep Confined Aquifer (`aq_deep_confined`): `COHERENT_MULTI_PZ_EXCESS`, affected=`['pz_1', 'pz_3']`, max residual=`1.2693 m`, max z=`10.7282`
  - Operational Anomaly Intervals: `pz_1=[(0.673611111111, 2.0)]`, `pz_2=[]`, `pz_3=[(0.621527777778, 2.0)]`
  - Cause Attribution: `UNDETERMINED`

## 3. Additional Scenario, Isolation & Causality Checks

- **Sensor Dropout (`S07`):** Verified missing-observation gap preservation (`connectgaps=False`), `±1σ_R` uncertainty band labeling (`Not a 95% CI`), and canonical residual sign `R_head = H_expected - H_observed`.
- **Paired Truth Isolation & Future-Data Invariance:** Verified identical operational head figure JSON across divergent future hidden-well interventions (`borewell_c`) and zero mutation of prior emitted frames (`residual_frames[14]`) after advancing subsequent steps.
- **Spatial Map & Explanations:** Verified `build_operational_monitoring_map` renders only registered wells and piezometers (`borewell_c` absent), and `_spatial_consistency_explanation` distinguishes isolated vs. coherent vs. contradictory responses.

## 4. Protected Module & Preset Integrity

All 8 protected modules and `S01`–`S14` scenario presets confirmed unchanged (`git status -s` empty):
- `aquatrace/hydraulics/theis.py`: `973efdf3b689fd822ffb29fb60e3ee2d93fa4c961d077a2924e5412900789674`
- `aquatrace/hydraulics/superposition.py`: `d4a49a4648864fa4e2954a8ff813fe80b00241183c522cf655afd17e5ba45817`
- `aquatrace/hydraulics/field.py`: `b0138b05608af1b93ab8fa8022cf6ca0f5fff4280082afbc16901a92d9019ba3`
- `aquatrace/hydraulics/units.py`: `e75a2a44e04e488b678b67c0b548c299068fd9cb03afa5f2af2b52ed23f9cae6`
- `aquatrace/detection/uncertainty.py`: `46291a7cc7a29c7f0087fbf46f6f374cc0abe1535c19db89db47c56fe98a89c9`
- `aquatrace/sensors/base.py`: `4617b3d33558c185ccbc05cafcdf43bc5ff991dccf74ae39a1900f93956c6287`
- `aquatrace/simulation/clock.py`: `27ab77f9ca09d53126f93e242a4ca5f47b8c533bc573f89c290243e6f0ce6755`
- `aquatrace/simulation/integrator.py`: `670cc2078bb86406fd3900fa4d33cc4016bb125ecf796e610b2e89c9f184b7a4`

# AquaTrace — Stage 3C & Stage 3D Implementation Report

## 1. Scope & Objective

This phase implemented **Stage 3C (Interactive Registered Pumping Controls)** and **Stage 3D (Hidden-Extraction Sandbox)** on top of the accepted Stage 2.1 `DigitalTwinController` and Stage 3A–3B.1 Streamlit + Plotly digital twin. Stages 3E–3I were intentionally **not** implemented in this phase.

## 2. Exact Modified and Added Files

- **Modified:**
  - [state.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/ui/state.py) — Added `get_registered_well_schedule()` (monitored-only guard) and `get_sandbox_hidden_well_states()` (Layer E sandbox-only inspection); enriched `get_registered_pump_states()` with `screen_top_depth_m`, `screen_bottom_depth_m`, `registered_cumulative_volume_m3`, `applied_at_sim_time_days`, `command_pending`, and `operational_status` (`PENDING_COMMAND`, `CONFIRMED_PUMPING`, `CONFIRMED_INACTIVE`, `UNAVAILABLE_TELEMETRY`, `UNINITIALIZED`); added explicit `is_on=True` with `rate_m3_per_day <= 0.0` rejection in `set_hidden_sandbox_well_state()`.
  - [panels.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/ui/panels.py) — Added `render_registered_pumping_controls()` (Stage 3C) and `render_hidden_extraction_sandbox()` (Stage 3D), and passed `pump_states` into `build_aquifer_3d_figure` in `render_3d_view()`.
  - [app.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/app.py) — Wired `render_registered_pumping_controls` into the `Registered Pumping Controls` tab and `render_hidden_extraction_sandbox` into the `Simulation Sandbox & Evaluation` tab.
  - [plot_3d.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/ui/plot_3d.py) — Distinguished 4 registered borewell 3D states (`CONFIRMED PUMPING (ON)`, `QUIESCENT (OFF)`, `PENDING COMMAND`, `UNAVAILABLE TELEMETRY`), moved geological layer labels inside the scene bounds (`textposition="middle left"`), and added physical elevation tick labels with explicit `VE {vertical_exaggeration:.1f}x` disclosure.
- **Added:**
  - [test_stage3c_3d_controls_and_sandbox.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/tests/test_stage3c_3d_controls_and_sandbox.py) — 7 dedicated Stage 3C–3D regression tests.
  - [stage3c_3d_implementation_report.md](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/reports/stage3c_3d_implementation_report.md) — This report.

## 3. Registered Pumping Control Architecture (Stage 3C)

- **Dynamic Well Cards:** Rendered dynamically from `ctrl.get_registered_pump_states()`, supporting 1-well (`S02`), 3-well (`S13`/`S14`: `borewell_a`, `borewell_b`, `borewell_d`), or arbitrary registered configurations.
- **Displayed Telemetry & State:** Well ID, aquifer assignment, screen interval (`m bgl`), requested state/rate, observable operational status (`PENDING_COMMAND` vs. `CONFIRMED_PUMPING` vs. `CONFIRMED_INACTIVE` vs. `UNAVAILABLE_TELEMETRY`), measured registered flow (`m3/d` with labeled `L/min` conversion), cumulative registered volume (`m3`), and telemetry validity.
- **Validation & Runtime Command Semantics:** Uses `ctrl.set_well_pump_state(...)` and `ctrl.get_earliest_effective_command_time_days()`. Rejects negative rates, non-finite rates, explicit `ON` with zero rate, hidden/invalid well IDs, and commands when no future simulation step remains. Displays requested vs. effective command times without retroactively modifying emitted samples.
- **Future Schedule Editor:** Uses `ctrl.apply_runtime_pumping_schedule(...)` and `ctrl.get_registered_well_schedule(...)`. Supports future start time, optional future stop time, rate, and explicit `Replace future schedule` vs. `Append to future schedule` modes while preserving historical schedule entries.

## 4. Hidden-Extraction Sandbox Architecture (Stage 3D)

- **Explicit Sandbox Boundary:** Displayed under `SIMULATION SANDBOX — GROUND TRUTH AND EXPERIMENT CONTROLS` inside the `Simulation Sandbox & Evaluation` tab, strictly separated from operational views.
- **Hidden Source Controls & Preset Interaction:** Uses `ctrl.get_sandbox_hidden_well_states()` and `ctrl.set_hidden_sandbox_well_state(...)`. Displays preset hidden schedule separately from active runtime schedule, supports `Override future preset hidden schedule` toggle, preserves historical events, and shows informative guidance recommending `S14` when a scenario has no configured hidden wells (e.g. `S02`).
- **Sandbox 3D Ground-Truth Visualization:** Renders a separate `mode="simulation_truth"` 3D scene displaying hidden well location, casing, screen interval, active rate, and full simulated hydraulic field.

## 5. Truth-Isolation Evidence

- Operational 3D figures (`mode="operational"`) and registered pumping cards/schedules never access or expose hidden well IDs, coordinates, rates, or truth labels.
- Paired operational invariance test (`test_stage3d_paired_operational_invariance_and_sandbox_3d_separation`) confirms identical operational 3D serialized JSON across divergent future hidden-source interventions while the sandbox truth figure renders `borewell_c` and `[HIDDEN TRUTH ONLY]`.

## 6. Verification Results

- **`compileall -q aquatrace tests`:** Exit code `0`.
- **Targeted Stage 3C–3D, UI & Isolation Suite (`tests/test_stage3c_3d_controls_and_sandbox.py`, `tests/test_stage3_ui_and_3d.py`, `tests/test_streamlit_ui.py`, `tests/test_isolation_and_causality.py`):** `22 passed` in `51.05s` (exit code `0`).
- **Full Regression Suite (`.\.venv\Scripts\python.exe -m pytest -v`):** `101 passed` in `567.87s` (`0 failed`, `0 skipped`, `0 deselected`, exit code `0`).
- **Protected Modules (8/8 SHA-256 unchanged):**
  - `aquatrace/hydraulics/theis.py`: `973efdf3b689fd822ffb29fb60e3ee2d93fa4c961d077a2924e5412900789674`
  - `aquatrace/hydraulics/superposition.py`: `d4a49a4648864fa4e2954a8ff813fe80b00241183c522cf655afd17e5ba45817`
  - `aquatrace/hydraulics/field.py`: `b0138b05608af1b93ab8fa8022cf6ca0f5fff4280082afbc16901a92d9019ba3`
  - `aquatrace/hydraulics/units.py`: `e75a2a44e04e488b678b67c0b548c299068fd9cb03afa5f2af2b52ed23f9cae6`
  - `aquatrace/detection/uncertainty.py`: `46291a7cc7a29c7f0087fbf46f6f374cc0abe1535c19db89db47c56fe98a89c9`
  - `aquatrace/sensors/base.py`: `4617b3d33558c185ccbc05cafcdf43bc5ff991dccf74ae39a1900f93956c6287`
  - `aquatrace/simulation/clock.py`: `27ab77f9ca09d53126f93e242a4ca5f47b8c533bc573f89c290243e6f0ce6755`
  - `aquatrace/simulation/integrator.py`: `670cc2078bb86406fd3900fa4d33cc4016bb125ecf796e610b2e89c9f184b7a4`
- **Scenario Presets (`S01`–`S14`):** Confirmed unmodified via `git status -s`.
- **Browser Verification:** Not re-invoked via Chrome DevTools because `DevToolsActivePort` remote debugging is not enabled on the host Chrome profile; all Streamlit UI interactions were verified via `AppTest` in `test_stage3c_3d_apptest_controls_sandbox_reset_and_passive_rerun`.

## 7. Known Limitations & Local Launch

- Stage 3E–3I views (`Operational Events` timeline, `Evidence Reports` operational downloads, and expanded time-series/fingerprint enhancements) remain out of scope for this phase.
- **Local Launch Command:**
  ```powershell
  .\.venv\Scripts\python.exe -m streamlit run app.py
  ```

**Final Status:** `STAGE 3C–3D COMPLETE — AWAITING INTERACTIVE REVIEW`

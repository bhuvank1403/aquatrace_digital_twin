# AquaTrace — Stage 3 UI Architecture

## 1. Overview

AquaTrace Stage 3 provides a unified, locally executable Streamlit digital twin (`app.py`) backed directly by the accepted Stage 2.1 `DigitalTwinController` and analytical groundwater simulation engine. There is no secondary simulation engine, no fabricated telemetry, and strict Layer A (hidden simulation truth) vs. Layer C/D/E isolation is enforced across all operational UI components.

## 2. Technology Stack

- **Framework:** `streamlit>=1.60,<2.0` (single-session state via `st.session_state["aquatrace_controller"]`)
- **3D & Scientific Visualization:** `plotly>=6.0,<8.0`
- **No external JS/3D migration:** No React, Three.js, Unity, or Unreal dependencies introduced.

## 3. Implemented Stage 3A & 3B Architecture

### 3.1 Application Shell & Navigation (`app.py`, `aquatrace/ui/controls.py`)

- **Persistent Status Header (`render_status_header`):**
  - Displays application title (`AquaTrace Digital Twin`), explicit **SYNTHETIC SIMULATION** disclaimer, active scenario (operational-safe title/description), simulation status (`INITIALIZED (IDLE)`, `ACTIVE (READY)`, `RUNNING`, `PAUSED`, `COMPLETED`), current simulated time (`days`), step progress bar, and confined-aquifer topology count.
- **9-View Tab Navigation (`st.tabs`):**
  1. **Site Overview** (`render_overview_view` + `render_configuration_view`)
  2. **3D Geological Digital Twin** (`render_3d_view`)
  3. **Registered Pumping Controls** *(Planned — Stage 3C placeholder; shows live `get_registered_pump_states()`)*
  4. **Piezometer Monitoring** (`render_sensor_monitoring_view`)
  5. **Hydraulic Fingerprints** (`render_detection_view`)
  6. **Operational Events** *(Planned — Stage 3G placeholder; shows session event count)*
  7. **Recovery Monitoring** *(Live recovery phase and percentage)*
  8. **Evidence Reports** *(Planned — Stage 3H placeholder)*
  9. **Simulation Sandbox & Evaluation** (`render_evaluation_view` — Layer E post-hoc truth comparison)
- **Simulation Lifecycle (`render_sidebar_controls`):**
  - Scenario selector (`S01`–`S14`) with operational-safe catalog (`_OPERATIONAL_SCENARIO_CATALOG`) recommending `S13` (two-aquifer baseline) and `S14` (two-aquifer anomaly) without exposing Layer A hidden-well IDs, coordinates, or rates.
  - Controls: `Play` / `Pause` (bounded non-blocking `@st.fragment(run_every=0.5)` ticker with `steps_per_tick` speed slider), `Step (+1)`, `Run +10`, `Run +50`, `Run All`, `Reset`, `Load Scenario`.
  - Passive UI reruns (tab switching, unit toggles, camera presets) never advance simulation time or mutate event history.

### 3.2 Interactive 3D Geological Digital Twin (`aquatrace/ui/plot_3d.py`, `aquatrace/ui/panels.py`)

- **Coordinate Convention:**
  - `z = (ground_surface_elevation_m - depth_m) * vertical_exaggeration`
  - Hover tooltips explicitly separate elevation (`m`) from depth below ground (`m bgl`).
- **Geological & Aquifer Topology:**
  - Renders ground surface, `geological_strata` plates, and all `solved_aquifers` (supports both 1-aquifer `S01`–`S12` and 2-aquifer `S13`/`S14` topologies without implying vertical hydraulic leakage).
- **Per-Aquifer Potentiometric Surfaces (`DigitalTwinController.get_3d_field(..., aquifer_id=...)`):**
  - Operational mode computes confined potentiometric head `H(x,y,t)` strictly from causally reconstructed registered pumping (`evaluate_operational_hydraulic_field`).
  - Explicitly labeled as confined potentiometric surface (never an unconfined draining water table).
  - Optional Darcy flux (`q = -K*grad(H)`) and average linear pore velocity (`v = q / n_e`) vector overlays.
- **Wells & Piezometers:**
  - Registered wells: casing + highlighted screen interval (`screen_top_depth_m`–`screen_bottom_depth_m`), pumping status, measured/reconstructed flow, and `water_level_monitored` status (`NOT_APPLICABLE (Unmonitored)` when `False`, never fabricating heads).
  - Piezometers: casing, screen interval, observation marker encoded by both symbol and color (`NORMAL`, `POSSIBLE_UNEXPLAINED_DRAWDOWN`, `EQUIPMENT_ANOMALY`, `RECOVERY_DEVIATION`, `SENSOR_FAULT`, `INSUFFICIENT_EVIDENCE`, `RECOVERING`), observed head (or `UNAVAILABLE` when invalid/missing), expected head, and canonical residual `R_head = H_expected - H_observed`.
- **Caching & Camera Preservation:**
  - `_STATIC_GEOMETRY_CACHE` caches static ground/strata/aquifer geometry meshes by geometry signature; dynamic telemetry and potentiometric surfaces are never cached as static.
  - `uirevision` preserves user camera orientation across simulation steps; camera presets (`Default 3D`, `Top-Down`, `Cross-Section`, `Reset Camera`) update `uirevision` cleanly.
- **Strict Truth Isolation:**
  - `build_aquifer_3d_figure(..., mode="operational", truth_config=...)` raises `ValueError` if `truth_config` is passed. Hidden wells render only in `mode="simulation_truth"`.

## 4. Planned Future Stages (Not Implemented in This Phase)

- **Stage 3C — Registered Pumping Controls:** Interactive per-well ON/OFF toggles, rate inputs, future schedule editor, requested vs. confirmed state indicators, and effective command time display backed by `set_well_pump_state` / `schedule_future_well_events`.
- **Stage 3D — Hidden-Extraction Sandbox:** Interactive sandbox controls (`set_hidden_sandbox_well_state`) isolated from operational detection and operational 3D/chart views.
- **Stage 3E — Live Hydraulic Monitoring:** Full multi-channel time-series charts (observed vs. expected head, drawdown, residual + uncertainty bounds, normalized residual, registered flow/volume, recovery progress) from real histories.
- **Stage 3F — Multi-Piezometer Fingerprints:** Per-aquifer spatial consistency, affected/unaffected/unavailable piezometer breakdown, persistence, hydraulic discrepancy strength, and undetermined cause attribution.
- **Stage 3G — Operational Events:** Interactive event timeline, segment table, state-transition viewer, and observational vs. administrative closure inspection.
- **Stage 3H — Evidence Reports:** Operational JSON/Markdown/CSV report preview and download strictly isolated from Layer A ground truth.
- **Stage 3I — Visual Polish & End-to-End Demo Verification:** Final visual refinement, S13/S14 live walkthrough verification, and independent UI audit.

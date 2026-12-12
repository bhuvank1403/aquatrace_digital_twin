# AQUATRACE — Digital Twin Redesign: Architecture & UI Blueprint

**Status:** Design Blueprint Only (Zero source, test, model, configuration, or dataset files modified)  
**Baseline:** Frozen Stage 3 codebase (`39` passing `pytest` tests; validated Theis + superposition physics; five-layer ground-truth isolation; `val_block_bootstrap_q96` ML threshold calibration)  
**Scope:** Synthetic scientific groundwater monitoring site demonstration (strictly confined Theis model; physical hardware excluded)

---

## 1. Repository Audit Findings Driving the Redesign

Direct inspection of the existing source modules reveals why the current interface fails to convey the real-world monitoring concept, even though the underlying simulation/detection core is strong:

1. **Unused Live Pump Control Capability:** [SimulationSession.update_well_rate()](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/simulation/engine.py#L81-L110) already supports appending chronological `PumpingStepEvent` changes at current simulation time `t_now` (with `override_future_events=True`), and `superposition.py` dynamically re-evaluates `compute_pumping_deltas()` each step—yet [controls.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/ui/controls.py) and [state.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/ui/state.py) expose **zero interactive pump ON/OFF controls**.
2. **Siloed 6-Tab Navigation Breaks Cause-and-Effect:** [app.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/app.py#L34-L56) splits 3D geometry, sensor telemetry, residuals/detection, and evaluation across disconnected tabs, preventing a user from toggling a pump and immediately seeing site map status, subsurface head cross-section, piezometer hydrographs, and detection events respond together.
3. **Every Monitored Borewell Currently Assumes Head Monitoring:** [SimulationSession.step()](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/simulation/engine.py#L130-L197) instantiates `MonitoredWellSensorSuite` with an active `water_level` sensor on every `monitored=True` pumping well and evaluates full detection/residuals at every well casing. Realistically, many registered borewells provide **flow + motor electrical telemetry only**, while distributed non-pumping **piezometers** monitor hydraulic head.
4. **Missing Explicit Aquifer Layer & Screen Interval Metadata:** [AquiferConfig](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/schemas/aquifer.py#L11-L54), [WellConfig](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/schemas/wells.py#L66-L103), and [PiezometerConfig](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/schemas/wells.py#L105-L128) lack `aquifer_layer_id`, `screen_top_depth_m`, and `screen_bottom_depth_m`, while [plot_3d.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/ui/plot_3d.py#L67-L95) draws unlabelled vertical casings between fixed decorative plates.
5. **Single-Point Focus in ML/Evaluation & Known UI Presentation Defects:** [generate_varied_normal_episodes()](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/ml_models.py#L130) trains only on `piezometers[0]`, [DigitalTwinController.ensure_ml_and_fingerprints()](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/ui/state.py#L137-L145) fits one fingerprint for `selected_point_id`, and UI inspection found presentation defects across [charts.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/ui/charts.py) and [panels.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/ui/panels.py) (fingerprint clamping mismatch `exp_dd > 0.05` vs `max(0.1, exp_dd)`, `display flow unit` not applied to Plotly flow charts, raw Isolation Forest score lacking threshold context, single-event form editing, and Layer-E-only CSV export).
6. **Site-Wide Cessation Constraint on Recovery Tracking:** [RecoveryFeatureExtractor.update()](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/features/recovery_features.py#L50-L55) enters `_currently_recovering = True` only when `all_valid and all(r == 0.0 for r in valid_flows)`—meaning stopping *one* pump while another registered pump remains active produces exact continuous recovery in `ExpectedHydraulicResponseEngine` via superposition, but does not trigger full-site `RecoveryMonitor` recovery percentages until all registered pumps stop.

---

## 2. Proposed Site Topology, Aquifer Stratigraphy & Well Configuration

### 2.1 Maximum Two-Layer Hydrogeological Model

To communicate vertical site realism **without replacing the validated Theis physics or introducing unsupported leaky/unsaturated PDEs**:

- **Reference Ground Surface Elevation:** `50.0 m` (`depth = 0.0 m`).
- **Layer 1 (`layer_1_overburden`): Upper Confining / Surficial Overburden**
  - Depth interval: **`0.0 – 20.0 m`** (Elevation **`50.0 – 30.0 m`**, thickness `20.0 m`).
  - Modeling mode: **`illustrative_confining`** (**NOT hydraulically solved**; explicitly labelled in every cross-section and 3D figure as impermeable/illustrative cover separating surface infrastructure from the confined production aquifer).
  - *Alternative Extension Note:* If a scenario ever requires two solved zones, a layer schema (`max_length = 2`) may configure `mode = "isolated_confined"` with independent $(T_k, S_k, H_{0,k})$ and **zero vertical cross-layer leakage** (explicitly excluding Hantush–Jacob leaky-aquitard or heterogeneous PDE physics). In the default monitoring site, **1 illustrative confining layer + 1 solved confined aquifer** preserves 100% of existing Phase 1–3 uncertainty and detection semantics.
- **Layer 2 (`layer_2_confined`): Main Productive Confined Aquifer (Theis 1935 + Superposition Solved)**
  - Depth interval: **`20.0 – 45.0 m`** (Elevation **`30.0 – 5.0 m`**, thickness $b = 25.0\text{ m}$).
  - Validated parameters: $T = 120.0\text{ m}^2/\text{day}$, $S = 2.0 \times 10^{-4}$, static initial potentiometric head $H_0 = 45.0\text{ m}$ elevation (`5.0 m` depth below land surface, i.e., `15.0 m` pressurized artesian head above the aquifer roof at `30.0 m` elevation).
  - Land display parcel: **`240 m × 240 m`** (`x ∈ [-120.0, 120.0] m`, `y ∈ [-120.0, 120.0] m`, `49 × 49` grid nodes at `5.0 m` spacing), explicitly documented as a finite display window over an infinite homogeneous isotropic confined aquifer.

### 2.2 Site Borewell & Piezometer Layout (4 Borewells, 3 Piezometers)

All 4 pumping borewells and all 3 piezometers are explicitly connected to **`layer_2_confined`** (`20.0 – 45.0 m` depth), producing genuine multi-well Theis interference across the observation network:

| Entity ID | Display Label | Operational Role & Layer Visibility | `(x, y) m` | Aquifer Connection | Screened Interval (Depth / Elev) | Operational Sensors (`monitored` channels) | Default / Interactive Behavior |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`borewell_a`** | Borewell A | **Registered Extraction** (`monitored=True`, Layer B visible) | `(-50.0, -20.0)` | `layer_2_confined` | `22.0 – 42.0 m` (`28.0 – 8.0 m`) | **Flow + Synthetic Current/Voltage ONLY** (`water_level_monitored=False`) | Scheduled `180 m³/d` at `t=0.10 d` (or live ON/OFF toggle) |
| **`borewell_b`** | Borewell B | **Registered Extraction** (`monitored=True`, Layer B visible) | `(-15.0, +45.0)` | `layer_2_confined` | `24.0 – 43.0 m` (`26.0 – 7.0 m`) | **Flow + Synthetic Current/Voltage ONLY** (`water_level_monitored=False`) | Scheduled `140 m³/d` at `t=0.35 d`, stop `1.10 d` (or live ON/OFF) |
| **`borewell_c`** | Borewell C | **Potentially Unregistered Well** (`monitored=False`, **Layer A Hidden Truth Only**) | `(+55.0, +15.0)` | `layer_2_confined` | `23.0 – 41.0 m` (`27.0 – 9.0 m`) | **None** (zero operational telemetry; hidden from Layers B–D) | Off initially (`0 m³/d`); hidden stress `220 m³/d` at `t=0.60 d` (or sandbox trigger) |
| **`borewell_d`** | Borewell D | **Standby / Additional Registered Well** (`monitored=True`, Layer B visible) | `(+15.0, -55.0)` | `layer_2_confined` | `25.0 – 44.0 m` (`25.0 – 6.0 m`) | **Flow + Synthetic Current/Voltage ONLY** (`water_level_monitored=False`) | Standby `0 m³/d` default; switchable ON (`120 m³/d`) / OFF via UI |
| **`pz_1`** | PZ-1 (West-North) | **Observation Piezometer** (Layer B/C/D) | `(-25.0, +5.0)` | `layer_2_confined` | `28.0 – 34.0 m` (`22.0 – 16.0 m`) | **Water Level** (`noise_std=0.005 m`) | Closest to Borewells A (`35.4 m`) & B (`41.2 m`); `80.6 m` from C |
| **`pz_2`** | PZ-2 (South-Central) | **Observation Piezometer** (Layer B/C/D) | `(+5.0, -15.0)` | `layer_2_confined` | `28.0 – 34.0 m` (`22.0 – 16.0 m`) | **Water Level** (`noise_std=0.005 m`) | Balanced midpoint (`55.2 m` A, `63.2 m` B, `41.2 m` D, `58.3 m` C) |
| **`pz_3`** | PZ-3 (East Boundary) | **Observation Piezometer** (Layer B/C/D) | `(+40.0, +5.0)` | `layer_2_confined` | `28.0 – 34.0 m` (`22.0 – 16.0 m`) | **Water Level** (`noise_std=0.005 m`) | Closest to Borewell C (`18.0 m`); `93.4 m` from A, `68.0 m` from B |

**Scientific Realism Rules Reflected Here:**
- Borewells A, B, and D do **not** measure groundwater head independently (`water_level_monitored=False`), preventing the unrealistic assumption that every pumping well acts as an unperturbed observation well (`ChannelStatus.NOT_APPLICABLE` emitted for well head channels).
- Distributed piezometers (`PZ-1`, `PZ-2`, `PZ-3`) respond asymmetrically based on $r_{ij}$: when Borewell C turns ON in the east sector, `PZ-3` (`r = 18.0 m`) exhibits the earliest and sharpest positive head residual `R_head`, followed sequentially by `PZ-2` (`58.3 m`) and `PZ-1` (`80.6 m`)—illustrating differential spatial response **without claiming coordinate inversion or unique source localization**.

---

## 3. Proposed Application Layout (Unified Control Room)

Replace the current siloed 6-tab layout with a **Unified Live Monitoring Control Room** plus two focused supporting views:

```text
+---------------------------------------------------------------------------------------------------+
| HEADER: AquaTrace Digital Twin | Synthetic Confined-Aquifer Monitor (No Hardware)                 |
| CLOCK STRIP: [Step +1] [Run +10] [Run +50] [Run All] [Pause] [Reset] | t = 0.725d | ML: READY     |
| SITE KPI BAR: Site Event State | Active Reg. Pumps (A:ON B:OFF D:STBY) | Max |R_head| | Alerts      |
+-------------------------------+-------------------------------------------------------------------+
| LEFT CONTROL RAIL             | TOP WORKSPACE TABS:                                               |
|                               |  [1. Live Site Control Room (Default)]                            |
| [Operational Pump Controls]   |  [2. Site Config & Scenarios]   [3. Post-Hoc Layer E Audit]       |
| - Scenario Preset Selector    +-------------------------------------------------------------------+
| - Per-Well Pump Cards:        | ROW 1 — SPATIAL DIGITAL TWIN (Two Columns + View Switch):         |
|   * Borewell A [ON/OFF] Q     |  +-----------------------------+ +------------------------------+ |
|   * Borewell B [ON/OFF] Q     |  | A. Site Overview Plan View  | | B. Subsurface Cross-Section  | |
|   * Borewell D [ON/OFF] Q     |  | - Parcel boundary [-120,120]| | - Ground (50m) & Max 2 Layers| |
| - Focus Piezometer & Flow Unit|  | - Borewell A/B/D + PZ-1..3  | | - Slotted well/PZ screens    | |
| - Cross-Section Transect Pick |  | - Live ON/OFF & alert halo  | | - Operational Expected Head  | |
|                               |  | - Toggle: [2D Plan / 3D Eq] | |   (Optional Layer A Truth*)  | |
| [Layer A Sandbox Drawer] (*)  |  +-----------------------------+ +------------------------------+ |
| (Red-badged Simulation Only)  | ROW 2 — SYNCHRONIZED TIME SERIES (Full Width):                    |
| - Hidden Borewell C [ON/OFF]  |  +--------------------------------------------------------------+ |
| - Hidden Rate Q_C (m³/d)      |  | C. Multi-Piezometer Monitoring (PZ-1, PZ-2, PZ-3)            | |
| - Optional PZ-3 Fault/Drift   |  |  1) Observed vs Expected Head + Pump Start/Stop Markers      | |
| - Truth Overlay Toggle (3D/CS)|  |  2) Residuals R_head ± 3*sigma_R (Zero-centered or Clear Band)| |
|   (NEVER alters Layers B-D!)  |  |  3) Registered Flow Rates (unit-synchronized m³/d or L/min)   | |
|                               |  +--------------------------------------------------------------+ |
|                               | ROW 3 — EVENT MONITORING & REPORTS (Two Columns):                 |
|                               |  +-----------------------------+ +------------------------------+ |
|                               |  | D1. Rule-Based Event Feed   | | D2. Selected Event Reasoning | |
|                               |  | - Timeline Strip (States)   | | - Physics z / Stat z / IF    | |
|                               |  | - Chronological Event Table | | - 1-sigma Breakdown + Alts   | |
|                               |  | - Recovery % & Forecasts    | | - [Export Event Report (MD/  | |
|                               |  +-----------------------------+ |   JSON/CSV) Operational Only]| |
+-------------------------------+----------------------------------+--------------------------------+
```

### Detailed View Contracts (A–D)

- **A. Site Overview (2D Plan View Default + 3D Potentiometric Cutaway Toggle):**
  - Renders site parcel (`-120..120 m`), labeled borewells (`A`, `B`, `D` in Operational Mode; `C (HIDDEN GT)` revealed only when Layer A overlay checkbox is enabled), piezometers (`PZ-1`, `PZ-2`, `PZ-3`), live pump status indicators (`ON` green pulsing ring + active `Q`, `OFF`/`STANDBY` slate ring), piezometer status markers (`NORMAL` green, `SENSOR_QUALITY_WARNING`/`AMBIGUOUS` amber, `POSSIBLE_UNEXPLAINED_DRAWDOWN` red), optional operational head contours $H_{\text{expected}}(x,y,t)$ + Darcy flux arrows $\mathbf{q} = -K\nabla H$, and the active Cross-Section cut line `A–A'`.
  - Clicking **"3D Potentiometric View"** switches or expands Panel A into [plot_3d.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/ui/plot_3d.py) updated with slotted screen cylinders (depth-accurate within Layer 2) and optional `Simulation Ground Truth Mode`.
- **B. Aquifer Cross-Section (2-Layer Subsurface Profile):**
  - Traces a horizontal transect $s_{\text{path}} \in [0, L]$ through chosen site stations (default: `Borewell A → PZ-1 → PZ-2 → PZ-3 → (Borewell C marker if Truth Revealed)`).
  - Draws strictly **two layers**: Layer 1 (`0–20 m` depth, *"Illustrative Confining Overburden — Not Hydraulically Solved"*) and Layer 2 (`20–45 m` depth, *"Solved Confined Aquifer (Theis 1935)"*).
  - Draws vertical well casings, pump motors at intake depth with `ON`/`OFF` badge, slotted screen intervals `[screen_top_depth_m, screen_bottom_depth_m]`, piezometer screens, initial static head $H_0 = 45.0\text{ m}$, live **Operational Expected Potentiometric Profile** $H_{\text{expected}}(s_{\text{path}}, t)$ (evaluated by calling `evaluate_points_hydraulics()` solely on causally reconstructed registered schedules), and live observed piezometer point heads $H_{\text{obs}}$ with $\pm 3\sigma_{\text{obs}}$ error bars. In Truth Reveal mode only, overlays dashed red `True Head Profile (Layer A)` so viewers visually see the hidden drawdown cone below `PZ-3`.
- **C. Time-Series Monitoring (Multi-Piezometer Stack):**
  - Plots `PZ-1`, `PZ-2`, `PZ-3` simultaneously (`Observed Head` solid vs `Expected Head` dashed per point or small-multiples selector).
  - Annotates vertical dashed markers strictly from observable registered flow changes: green `PUMP_ON (Well ID)`, slate `PUMP_OFF (Well ID)`, and shaded intervals for full-site `RECOVERY` and confirmed `POSSIBLE_UNEXPLAINED_EXTRACTION`.
  - Displays `R_head = H_expected - H_observed` with `±3 sigma_R` uncertainty bands clearly labelled `"Consistent when 0 lies inside ±3σ_R band"` (resolving `P5`), synced with unit-aware (`m³/d` or `L/min`) registered flow traces (resolving `P3`).
- **D. Event Monitoring & Event-Based Reporting:**
  - Displays the rule-based event timeline strip, filterable chronological incident table (`event_id`, `state`, `start_t`, `end_t`, `wells_or_piezometers`, `peak_R_head`, `status`), explainable detector evidence card (showing Isolation Forest threshold next to score — resolving `P4`), recovery curves, and one-click **Operational Event Report** download (no Layer A `gt_*` leakage — resolving `P6`).

---

## 4. Component Hierarchy

```text
app.py
├── aquatrace/ui/state.py (DigitalTwinController + st.session_state cache)
├── aquatrace/ui/controls.py
│   ├── SimulationClockStrip
│   ├── OperationalPumpControlPanel (Borewell A, B, D ON/OFF + rate controls)
│   └── LayerASandboxDrawer (Explicitly separated: Borewell C trigger, fault preset, GT reveal)
├── aquatrace/ui/site_views.py (NEW / refactored layout panels)
│   ├── SiteOverviewMap (2D Plotly plan view + 3D toggle wrapper to plot_3d.py)
│   ├── AquiferCrossSection (2-layer depth/elevation transect figure)
│   └── TransectSelector
├── aquatrace/ui/charts.py
│   ├── MultiPiezometerHeadChart (with observable ON/OFF markers & recovery shading)
│   ├── MultiPiezometerResidualChart (sync ±3σ_R + threshold annotations)
│   ├── UnitAwareFlowChart (honoring flow_unit toggle)
│   └── Recovery & Fingerprint Charts (aligned clamping & labels)
├── aquatrace/ui/event_panels.py (NEW)
│   ├── EventTimelinePlot (rule-based state Gantt/strip)
│   ├── EventLogTable & EvidenceInspector
│   └── OperationalEventReportExporter
└── aquatrace/ui/panels.py (Secondary tabs: Site Config & Post-Hoc Layer E Audit)
```

---

## 5. User Interaction Flow & Runtime Pump Control Semantics

1. **Startup / Site Load:** App loads `SITE_01_MONITORING` (`4` borewells, `3` piezometers, `2` layers) at `t = 0.0 d` (`CREATED`), fits `AnomalyModelBundle` & `FingerprintEngine` (safely deferred if short horizon), and renders the site in `BASELINE` state. Passive UI interactions (panning map, hovering cross-section, toggling 2D/3D, changing flow unit `m³/d ↔ L/min`, selecting `PZ-1/2/3`) trigger Streamlit reruns **without advancing `SimulationClock`**.
2. **Normal Registered Pumping (`Step +1` / `Run +10` / Interactive Pump ON):** User runs into `t = 0.10 d` (Borewell A starts `180 m³/d` via schedule or user clicks Borewell B **ON** at `140 m³/d`). Calling `controller.set_well_pump_state("borewell_b", True, 140.0)`:
   - Verifies `"borewell_b"` is an allowed monitored well when called from Operational controls (Sandbox Drawer uses dedicated `set_sandbox_hidden_well_state()`).
   - Calls `SimulationSession.update_well_rate(well_id, rate, override_future_events=True)` (affecting only `[t_now, ∞)` while preserving `[0, t_now)` history bit-identically).
   - Marks simulation note in UI metadata (`manual_override_applied`), keeps `t_now` unchanged until next `Step` / `Run`.
   - Next steps register positive flow on Borewell B → Layer D `_ObservableWellScheduleTracker` emits a step event → `PUMPING_STARTED` transitions to `ACTIVE_PUMPING`; `H_expected` tracks `H_observed` closely on `PZ-1`, `PZ-2`, `PZ-3`.
3. **Pump Shutdown & Recovery:** User clicks **Borewell A OFF** (and B OFF if running) and runs steps. `_ObservableWellScheduleTracker` records cessation step `Q = 0` → `PUMPING_STOPPED` event marker fires on time-series; once all monitored wells confirm zero flow, `RecoveryFeatureExtractor` & `RecoveryMonitor` transition to `RECOVERY`, projecting uncertainty-bounded `t50 / t80 / t90` recovery trajectories.
4. **Introducing Hidden / Unregistered Extraction:** In the explicitly separated **Layer A Sandbox Drawer**, user enables **Borewell C ON (`220 m³/d`)** (or loads the default hidden-event preset `t = 0.60 d`) and clicks `Run +50`:
   - `SimulationSession` adds Borewell C's flow strictly to Layer A true hydraulics (`H_true` drops fastest at east piezometer `PZ-3`, moderately at `PZ-2`, slowest at `PZ-1`).
   - Operational `ExpectedHydraulicResponseEngine` receives zero knowledge of Borewell C → `H_expected` reflects only registered Borewells A/B/D.
   - `PZ-3` breaks above `+3σ_R` first and triggers `POSSIBLE_UNEXPLAINED_EXTRACTION` after `entry_persistence_steps = 6`, followed later by `PZ-2`.
5. **Inspecting Reasoning & Reporting:** User clicks the `POSSIBLE_UNEXPLAINED_EXTRACTION` event in Panel D to inspect `R_head`, uncertainty components (`σ_T, σ_S, σ_Q, σ_H0, σ_struct, σ_obs`), Isolation Forest vs Physics/Robust Stat comparison, **Alternative Physical Explanations**, and downloads the **Event Report** (JSON/Markdown/CSV). Optionally opens Tab 3 (`Post-Hoc Layer E Audit`) or toggles `Simulation Truth Reveal` in Layer A to confirm Borewell C's true cone visually.

---

## 6. Data Flow Between Existing Engine & Redesigned UI

Strict five-layer one-way isolation (`Layer A → B → C → D → E`) is preserved end-to-end:

```text
[Operational Pump ON/OFF UI] ──(monitored well_id only)──┐
[Layer A Sandbox Drawer]    ──(hidden well_c / faults)───┼─► SimulationSession.update_well_rate() & step()
                                                         │
        ┌────────────(Layer A: Private inside Session)───┴──►(Layer B: Deep-Copied Observable Only)
        ▼                                                     ▼
 GroundTruthSnapshot &                            ObservableSimulationContext + TelemetryFrame
 HydraulicFieldSnapshot                           (Monitored flow A/B/D; PZ-1..3 WL; well WL=NOT_APPLICABLE)
        │                                                     │
        │                                                     ▼
        │                                         CausalFeaturePipeline (Layer C, <= t only)
        │                                                     │
        │                                                     ▼
        │                                         ExpectedHydraulicResponseEngine + RecoveryMonitor
        │                                         + HybridAnomalyDetector (Layer D, per PZ-1..3)
        │                                                     │
        │                                                     ▼
        │                                         [NEW] OperationalEventSegmenter (Layer D)
        │                                         - Strictly forbids Layer A types (TypeError)
        │                                         - Segments BASELINE..EVENT_COMPLETED across PZ-1..3
        │                                         - Drives Panel D Timeline & Operational Event Reports
        │                                                     │
        ├───(Displayed ONLY when GT Toggle = ON)──► Site Map / Cross-Section / 3D GT Overlay (UI Read-Only)
        └───(Post-Hoc Only)───────────────────────► Layer E Audit Tab (metrics.py & exporter.py)
```

- **Cross-Section Operational Profile Computation:** Computed via a new helper `evaluate_operational_transect_profile(context, reconstructed_wells, transect_points, time_days)` inside `aquatrace/simulation/observable.py`. It enforces the same `isinstance(context, ObservableSimulationContext)` and `well.well_id in allowed_ids` checks as [evaluate_operational_hydraulic_field()](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/simulation/observable.py#L87-L115), calling [evaluate_points_hydraulics()](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/hydraulics/superposition.py#L131-L159) strictly on `reconstructed_wells`.
- **Cross-Section Layer A Profile:** Computed ONLY when Truth Reveal is active by calling `evaluate_points_hydraulics()` with `session.config.wells` inside Layer A inspection helpers.

---

## 7. Rule-Based Event Segmentation Design & Telemetry Feasibility Assessment

### 7.1 Should an Explainable Rule-Based Event Segmentation Layer Be Introduced?

**Recommendation: YES.** Adding an online, causal `OperationalEventSegmenter` (in a new module `aquatrace/detection/event_segmenter.py`, Layer D) transforms step-by-step enum arrays (`NORMAL`, `POSSIBLE_UNEXPLAINED_DRAWDOWN`, etc.) into human-readable hydraulic incidents with clear start/end timestamps, contributing wells/piezometers, peak residuals, confidence notes, and downloadable per-event reports.

**Hard Isolation Rule:** `OperationalEventSegmenter.process_step()` must accept ONLY `ObservableSimulationContext`, `TelemetryFrame`, `dict[str, CausalFeatureSet]`, `HydraulicResidualFrame`, `dict[str, DetectionOutput]`, and `dict[str, RecoveryAssessment]`, enforcing runtime `TypeError` rejection on `SimulationSession`, `SimulationConfig`, `GroundTruthSnapshot`, and `HydraulicFieldSnapshot`.

### 7.2 Telemetry Feasibility Audit of All 9 Candidate Event States

| Candidate Event State | Operational Telemetry Supportability | Exact Operational Trigger Rule (Layers B–D Only) | When Layer A Ground Truth Would Be Needed (And Operational Caveat) |
| :--- | :--- | :--- | :--- |
| **`BASELINE`** | **Supported by existing telemetry** | All monitored flow channels `VALID` with `latched_rate == 0.0`, no prior active pumping (or after `EVENT_COMPLETED`), all valid piezometers in `DetectionState.NORMAL`. | Cannot operationally distinguish true rest from an unmonitored well already active since `t = 0` under `configured_initial_head` unless drawdown grows. |
| **`PUMPING_STARTED`** | **Supported (registered wells only)** | Any monitored well transitions `latched_rate == 0.0 → rate > deadband_abs` (or increases step-rate) in Layer D schedule tracker / flow channel (`FLOW_ACTIVE`). | Cannot fire for unmonitored **Borewell C** startup (hidden from Layer B); hidden startup belongs strictly to Layer E ground-truth audit. |
| **`ACTIVE_PUMPING`** | **Supported by existing telemetry** | `any(latched_rate > 0.0)` on monitored wells while valid piezometers remain `NORMAL` (no active `POSSIBLE_UNEXPLAINED_DRAWDOWN`, `SENSOR_FAULT`, or `AMBIGUOUS_RESPONSE`). | Reflects registered active pumping only. |
| **`PUMPING_STOPPED`** | **Supported (registered wells only)** | Transition event when a monitored well drops `latched_rate > 0.0 → 0.0`. Can occur per-well while other registered wells continue pumping. | Cannot detect when hidden **Borewell C** shuts down; operational monitoring observes gradual head recovery only. |
| **`RECOVERY`** | **Supported (full-site cessation)** | `RecoveryMonitor.assess()` enters `RecoveryPhase.ACTIVE_RECOVERY` / `DetectionState.RECOVERING` across valid piezometers after all monitored wells confirm zero flow. | Note: Partial single-well shutdown recovery (while another registered well keeps pumping) is tracked visually on `H_expected`, whereas `RecoveryFeatureExtractor` awaits `all_flows == 0.0`. |
| **`POSSIBLE_UNEXPLAINED_EXTRACTION`** | **Supported by existing telemetry (Layer D)** | One or more valid piezometers enter `DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN` or `RECOVERY_DEVIATION` (`R_head / sigma_R >= 3.0` for `>= entry_persistence_steps`), optionally corroborated by `IForest` / `Robust Stat`. | Never confirms hidden **Borewell C** identity, location, or rate—Layer A is strictly excluded. Must always surface `alternative_explanations` (regional trend, $T/S$ prior error, drift). |
| **`SENSOR_QUALITY_WARNING`** | **Supported (observable defects only)** | `ExpectedResponseStatus` in `UNAVAILABLE_MISSING_*`, `UNAVAILABLE_FLOW_GAP`, `PARTIAL_EVIDENCE`, `DetectionState.SENSOR_FAULT` (constant streak), `EQUIPMENT_ANOMALY` (flow/current conflict), or `stale_alert`. | Captures **observable** dropouts, outages, frozen streaks, high detrended noise, and flow/electrical conflicts. Hidden bias/unflagged slow linear drift labels stay strictly in Layer A. |
| **`AMBIGUOUS_RESPONSE`** | **Partially supported — requires new Layer D rule** | Fires when evidence is non-normal yet inconclusive: (a) moderate sustained residual (`1.8 <= z_phys < 3.0` over `>= 6` steps) or `IForest` flagged while `|z_phys| < 3.0`; (b) single-piezometer availability when multiple piezometers are configured; or (c) uniform small residual across all piezometers indistinguishable from `background_trend` / baseline bias. | Resolving whether ambiguity was caused by weak `Borewell C`, mild `-0.05 m/d` drift, or regional head decline requires Layer A post-hoc evaluation (Layer E). |
| **`EVENT_COMPLETED`** | **Supported (clock / recovery closure)** | Deterministic closure when (a) `RecoveryPhase.RECOVERED` holds for release persistence across valid piezometers returning to `BASELINE`, OR (b) `SimulationClock.state == COMPLETED` closes active open segments for reporting. | Determining *"unregistered pump actually stopped"* if Borewell C stops before head recovers back inside `2.2 sigma_R` requires Layer A; operationally the segment closes only once residuals normalize or the run ends. |

---

## 8. Required Code Changes vs. Modules That Must Remain Untouched

### 8.1 Modules That MUST Remain Untouched (Strict Freeze Boundary)

| Module / File | Reason to Keep Untouched |
| :--- | :--- |
| [aquatrace/hydraulics/theis.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/hydraulics/theis.py), [superposition.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/hydraulics/superposition.py), [field.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/hydraulics/field.py), [units.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/hydraulics/units.py) | Validated analytical Theis `exp1`, exact step-change superposition, gradients, Darcy flux vs pore velocity, and SI-day unit conversions (`6.66e-16` quadrature match). |
| [aquatrace/sensors/base.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/sensors/base.py) | Deterministic cross-run seeded RNG noise, bias, drift, spike, frozen, dropout, and off-tick `NOT_SAMPLED` semantics. |
| [aquatrace/simulation/clock.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/simulation/clock.py), [integrator.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/simulation/integrator.py) | Deterministic clock state machine, exact piecewise schedule integration, and gap-aware trapezoidal registered flow coverage. |
| [aquatrace/features/rolling.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/features/rolling.py), [hydraulic_features.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/features/hydraulic_features.py), [pumping_features.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/features/pumping_features.py) | Verified causal rolling statistics, `CausalPrePumpingBaselineTracker`, irregular-grid acceleration, and flow/electrical conflict detection. |
| [aquatrace/detection/uncertainty.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/uncertainty.py), [hybrid_detector.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/hybrid_detector.py) (thresholds/logic) | Verified first-order linearised $\sigma_T, \sigma_S, \sigma_Q, \sigma_{H_0}, \sigma_{\text{struct}}, \sigma_{\text{cov}}, \sigma_{\text{obs}}$ sensitivity propagation and persistence hysteresis. |
| Existing presets `S01`–`S12` (`aquatrace/scenarios/presets/S01..S12*.json`) & existing tests (`tests/test_*.py`) | Backward-compatible Stage 3 acceptance baseline; must continue passing unchanged. |

### 8.2 Targeted Code Additions & Modifications Required

1. **Schemas (`aquatrace/schemas/`):**
   - `aquifer.py`: Add `AquiferLayerSpec` (`layer_id`, `name`, `top_depth_m`, `bottom_depth_m`, `mode: Literal["illustrative_confining", "solved_confined"]`) and optional `layers: list[AquiferLayerSpec]` (`max_length=2`) on `AquiferConfig`, defaulting cleanly so existing `S01`–`S12` presets remain valid without JSON edits.
   - `wells.py` & `simulation.py`: Add `aquifer_layer_id: str = "layer_2_confined"`, `screen_top_depth_m: float | None = None`, `screen_bottom_depth_m: float | None = None`, and `water_level_monitored: bool = True` (default `True` for legacy `S01`–`S12` compatibility; set `False` on pumping wells in new site presets) to `WellConfig` / `ObservableWellView`; add `aquifer_layer_id`, `screen_top_depth_m`, `screen_bottom_depth_m` to `PiezometerConfig` / `ObservablePiezometerView`. Enforce screen bounds inside `SimulationConfig._validate_sim()`.
   - `detection.py`: Add `SegmentedEventState` enum (the 9 candidate states) and `OperationalEventSegment` Pydantic model (`extra="forbid"`).
2. **Sensor & Simulation Wiring (`aquatrace/sensors/channels.py`, `simulation/engine.py`, `simulation/observable.py`):**
   - In `MonitoredWellSensorSuite.sample()`: when `config.water_level_monitored == False`, emit `measured_head_m = None`, `measured_depth_to_water_m = None`, `channel_validity.water_level = ChannelStatus.NOT_APPLICABLE`, and evaluate `quality_flags` strictly from flow/electrical channels (so `flow=VALID` still reads `[VALID]`).
   - In `SimulationSession.step()` & `CausalFeaturePipeline`: skip head-anomaly evaluation for monitored wells with `water_level_monitored == False` while preserving their flow/electrical/power telemetry and pumping schedule reconstruction.
   - In `observable.py`: add `evaluate_operational_transect_profile()` strictly gated on `ObservableSimulationContext` and `monitored_wells` allowlist.
3. **New Event Segmenter & Multi-Piezometer Detection Extensions (`aquatrace/detection/`):**
   - Add `aquatrace/detection/event_segmenter.py`: implement `OperationalEventSegmenter` with runtime Layer A `TypeError` guards and deterministic event segmentation/closing across `PZ-1..PZ-3`.
   - Fix `FingerprintEngine` / `ml_models.py` multi-piezometer compatibility cleanly: either fit per-piezometer `AnomalyModelBundle` / `FingerprintEngine` (or verify `extract_ml_feature_vector()` scaling holds across distributed `PZ-1..PZ-3` without recalibrating accepted single-PZ thresholds). Also align `charts.py` fingerprint ratio scaling (`P1`) and show `iforest_threshold` (`P4`).
4. **New Site Preset JSONs (`aquatrace/scenarios/presets/`):**
   - Add `S13_site_registered_interference.json` (`Borewells A, B, D` + `PZ-1..3`, 2 layers, zero hidden extraction) and `S14_site_hidden_extraction.json` (same site + delayed `Borewell C` hidden extraction).
5. **Controller & Redesigned UI (`aquatrace/ui/` & `app.py`):**
   - `state.py`: Add `set_monitored_well_pump_state(well_id, is_on, rate_m3d)`, `set_sandbox_hidden_well_state(well_id, is_on, rate_m3d)`, `get_transect_profile(...)`, `event_segmenter`, and `event_segments`; include `water_level_monitored` and `aquifer_layer_id` in `_context_signature()`.
   - `controls.py`, `site_views.py` (new), `charts.py`, `event_panels.py` (new), `panels.py`, and `app.py`: Implement unified 3-tab layout (Primary Live Site Control Room + Site Config + Layer E Audit), 2D Site Plan + 2-Layer Cross-Section, synchronized `m³/d`/`L/min` flow plots (`P3`), multi-event config editor (`P2`), operational per-event reports (`P6`), and Stage 3-preserving 3D view.
6. **Documentation Sync (`docs/`, `evaluation/exporter.py`):**
   - Add `export_event_report_json()` / `export_event_report_markdown()` (Layer B–D operational only, strictly omitting Layer A `gt_*` fields) and update architecture docs upon implementation phase approval.

---

## 9. Testing Strategy

1. **Backward-Compatibility Gate (Before & After Every Stage):** All existing Stage 3 tests (`39` passed across `test_hydraulics.py`, `test_sensors_and_simulation.py`, `test_isolation_and_causality.py`, `test_uncertainty_and_detection.py`, `test_streamlit_ui.py`) and presets `S01`–`S12` must remain `100%` passing without weakening tolerances.
2. **Site Schema & Stratigraphy Tests:** Validate 2-layer max limit (`len(layers) <= 2`), reject out-of-layer screen depths (`screen_bottom_depth_m > bottom_depth_m`), verify `water_level_monitored=False` emits `water_level=NOT_APPLICABLE` while `flow=VALID` keeps registered flow integration unaffected.
3. **Interactive Pump Control & Causal Superposition Tests:** Verify mid-run `set_monitored_well_pump_state()` toggles (`A ON → B ON → B OFF → A OFF`) reproduce analytical `theis_drawdown` + temporal superposition recovery continuously (`0.00e+00` residual against offline analytical schedule replay) without altering timestamps `< t_now`.
4. **Cross-Section & Operational Profile Isolation Tests:** Verify `evaluate_operational_transect_profile()` never sees `Borewell C` even after hidden pumping begins, while Layer A cross-section truth profile reveals the east `PZ-3` drawdown depression.
5. **Rule-Based Event Segmenter Tests:** Verify online causal invariance (`mutating t > t_k` yields zero diff at `t <= t_k`), runtime `TypeError` on Layer A objects, `BASELINE → PUMPING_STARTED → ACTIVE_PUMPING → PUMPING_STOPPED → RECOVERY → EVENT_COMPLETED` cycle, `POSSIBLE_UNEXPLAINED_EXTRACTION` firing on `PZ-3` first in `S14`, `AMBIGUOUS_RESPONSE` on weak/sub-threshold stress, and `SENSOR_QUALITY_WARNING` on outages/frozen sensors without false extraction claims.
6. **UI & Operational Event Export (`AppTest` + Real Browser/WebGL):** Verify live pump button clicks in `AppTest`, passive rerun invariance, unit toggle propagation across flow charts (`P3`), multi-piezometer rendering, operational event report zero-`gt_` leak assertions (`"borewell_c" not in report`), plus live Chrome/Playwright WebGL verification of both the 2D cross-section/site map and 3D cutaway.

---

## 10. Risks and Scientific Limitations

1. **Single Solved Layer Constraint vs. 2-Layer Expectation:** Showing two geological layers when only the deeper confined aquifer (`Layer 2`) is hydraulically solved can confuse viewers if Layer 1's `"Illustrative Confining Overburden — Not Solved"` label is overlooked; alternatively, solving two independent confined layers without leakage ignores real aquitard leakage (Hantush–Jacob). Visual labelling must stay explicit.
2. **Spatial Non-Uniqueness Remains Even with 3 Piezometers:** Adding `PZ-1`, `PZ-2`, and `PZ-3` shows **which sector responds first and strongest** (e.g., `PZ-3` nearest hidden `Borewell C`), which vastly improves intuitive understanding, yet 3 sparse piezometers with unknown $T/S$ bounds or regional trends still do **not** establish forensic source coordinates or unique rate attribution.
3. **Partial Recovery vs. Full-Site Recovery:** Turning off one of two active registered pumps induces partial hydraulic recovery via Theis superposition (`H_expected` rises), but `RecoveryFeatureExtractor` currently requires *all* monitored wells to be zero before starting `RecoveryMonitor` metrics. Users turning off only Borewell B while A stays ON will see partial recovery in hydrographs and a `PUMPING_STOPPED (Borewell B)` event marker, not site-wide `RECOVERY %`.
4. **Synthetic Motor Telemetry & Prior Uncertainties:** Electrical current/voltage/power remain coarse synthetic proxies (`synthetic_electrical_truth`), and $\sigma_T, \sigma_S, \sigma_Q, \sigma_{\text{struct}}$ remain synthetic priors.
5. **Single-Piezometer ML Calibration Variance:** Stage 3 established that standalone `IsolationForest` calibrated on `4` validation groups shows high seed variance (`0.0000–0.9332`) on borderline `3–4 sigma_R` signals, and current ML fits on `piezometers[0]` only; multi-piezometer training across `PZ-1..PZ-3` must preserve disjoint episode-group splitting.
6. **Interactive Pump Mutation vs. Pre-Run Episode ML:** Changing aquifer priors triggers controller ML retraining, whereas live ON/OFF toggling keeps the already-trained rate-agnostic normalized `IsolationForest` / `FingerprintEngine` features valid only within the operating rate regime covered during training (`0–340 m³/d`).

---

## 11. Recommendation & Staged Implementation Plan

**Recommendation:** Proceed with the redesign incrementally on top of the frozen Stage 3 physics/isolation engine—introducing a **4-borewell, 3-piezometer, 2-layer site configuration (`Borewells A, B, C, D` + `PZ-1..3`)** inside a **Unified Live Monitoring Control Room** with interactive runtime Pump ON/OFF controls, an **Operational Event Segmenter**, and **per-event operational reporting**, while keeping validated Theis physics, volume integration, uncertainty math, and `S01`–`S12` regression gates intact.

### Staged Implementation Plan

| Stage | Scope | Key Deliverables | Exit Gate |
| :--- | :--- | :--- | :--- |
| **Stage 1 — Site & Sensor Schema Extension** | Add optional 2-layer `AquiferLayerSpec`, well/piezometer screen intervals, and `water_level_monitored` flag; create `S13` / `S14` site presets; support `NOT_APPLICABLE` head on flow-only wells. | Updated `schemas/`, `sensors/channels.py`, `simulation/observable.py` (`evaluate_operational_transect_profile`), `S13` & `S14` JSONs. | All `39` existing tests pass + new schema/layer/sensor unit tests pass. |
| **Stage 2 — Rule-Based Event Segmenter & Multi-PZ Support** | Implement causal `OperationalEventSegmenter` (9 states) with Layer A guards; extend `controller` with runtime `set_monitored_well_pump_state` & `set_sandbox_hidden_well_state`; add operational per-event exporter and multi-PZ fingerprint/evaluation support. | `detection/event_segmenter.py`, `evaluation/exporter.py` event exports, `ui/state.py` pump-control & segmenter wiring. | Strict Layer A isolation, future-data invariance, multi-well runtime pump toggle & event segmentation `pytest` suite passes. |
| **Stage 3 — Unified Control-Room UI, Map & Cross-Section** | Build 2D Site Plan Map + 2-Layer Hydrogeologic Cross-Section; unify Live Site Control Room layout with left pump panel + red-badged Layer A Sandbox Drawer; sync multi-PZ hydrographs, event markers, and incident report downloads; fix presentation defects `P1`–`P6`. | `ui/site_views.py`, `ui/event_panels.py`, updated `controls.py`, `charts.py`, `plot_3d.py`, `panels.py`, `app.py`. | Zero-leak `AppTest` covering live pump ON/OFF, Borewell C injection, `S01`–`S14`, and operational CSV/event reports. |
| **Stage 4 — End-to-End Acceptance & Live Browser/WebGL Audit** | Execute independent read-only audit, full `pytest` regression (`S01`–`S14`), Streamlit `AppTest`, and live Chromium/Playwright DOM + WebGL verification of 2D/3D Plotly views. | Stage 4 acceptance & live browser verification reports. | Complete `pytest` pass + verified WebGL rendering with `0` console errors. |

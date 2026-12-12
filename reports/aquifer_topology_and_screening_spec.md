# AQUATRACE — Aquifer Topology, Stratigraphy & Screening Specification

**Scope:** Stage 0 Corrections 1–5 & 10 (Strata vs Aquifers, Two-Aquifer Decoupling Analysis, Screen Intervals, Opt-Out Well Head Monitoring, Per-Aquifer Expected Head Routing)

---

## 1. Strict Distinction: Geological Strata vs. Hydraulically Solved Aquifers

Previous v1 text risked conflating illustrative confining strata with a "second aquifer." In v2, **geological strata** and **hydraulically solved aquifers** are separate schema and visual concepts:

| Entity Class | Hydrogeologic Meaning | Solved by Theis (`theis.py`)? | Count Rule | Visual Presentation Rule |
| :--- | :--- | :--- | :--- | :--- |
| **Geological Stratum** (`GeologicalStratumSpec`) | Non-aquifer confining aquitard, unsaturated soil overburden, or bedrock base. | **NO.** Zero hydraulic head or flow calculation is performed inside these intervals. | Unrestricted (`0..4` visual layers) | Rendered in 2D Cross-Section / 3D Cutaway with hatched/muted fill and mandatory legend/caption: `"Illustrative Geological Stratum — Not Hydraulically Solved"`. |
| **Hydraulically Solved Aquifer** (`AquiferLayerSpec`) | Confined permeable saturated unit characterized by `(T, S, H0, b)`. | **YES.** Transient drawdown, head, gradients, and uncertainty are computed via `theis.py` + `superposition.py`. | **Maximum `2` solved aquifers** | Rendered in active aquifer band with explicit `(T, S, H0)` callout, slotted screens, and expected/true potentiometric profile lines. |

---

## 2. Two Independent Confined Aquifers Without Modifying Core Physics

### 2.1 Mathematical & Code Feasibility

Inspected core modules ([theis.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/hydraulics/theis.py), [superposition.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/hydraulics/superposition.py), [field.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/hydraulics/field.py)):
- Neither `evaluate_points_hydraulics()` nor `evaluate_spatial_field()` holds hidden state or enforces a global singleton aquifer—both accept arbitrary `(wells, points, aquifer, background_trend)` arguments.
- Therefore, **two hydraulically independent confined aquifers** ($k \in \{1, 2\}$ separated by an impermeable aquitard) can be evaluated **without modifying a single line of `theis.py`, `superposition.py`, or `field.py`**, by filtering wells and piezometers per `aquifer_id`:

$$
s_k(\mathbf{x}, t) = \sum_{j:\, \text{aquifer}(j) = k} \sum_{m:\, \tau_{j,m} < t} \frac{\Delta Q_{j,m}}{4\pi T_k} E_1\!\left(\frac{r_{\text{eff},j}(\mathbf{x})^2 S_k}{4 T_k (t - \tau_{j,m})}\right), \qquad H_k(\mathbf{x}, t) = H_{0,k} + \Delta h_{\text{bg}, k}(t) - s_k(\mathbf{x}, t)
$$

### 2.2 Mandatory Modifications in Downstream Layers (CRITICAL DISCOVERY)

Inspecting [pipeline.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/features/pipeline.py#L125-L132), [recovery_features.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/features/recovery_features.py#L39-L55), and [expected_response.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/expected_response.py#L390-L447) revealed three places that currently pool **all** `monitored_wells` globally and therefore **must be modified** before two solved aquifers can run accurately:

1. **Per-Aquifer Expected Flow Validity (`expected_response.py`):** Currently checks `any(tr.latched_rate is None ...)` and `any(tr.has_unresolved_missing_flow ...)` across *all* monitored wells. Under two aquifers, a missing flow meter on `Borewell D` in Aquifer 1 must NOT mark expected head unavailable for `PZ-1`/`PZ-3` in Aquifer 2. Filter trackers by `w.aquifer_id == pt.aquifer_id`.
2. **Per-Aquifer Baseline Quiescence (`pipeline.py`, `expected_response.py`):** `CausalPrePumpingBaselineTracker` receives `all_flows_confirmed_zero` and `any_flow_active`. If Aquifer 1 pumps while Aquifer 2 is resting, Aquifer 2 piezometers must evaluate `all_flows_confirmed_zero` and `any_flow_active` strictly using monitored wells assigned to Aquifer 2.
3. **Per-Aquifer Recovery Tracking (`recovery_features.py`, `recovery_monitor.py`):** `RecoveryFeatureExtractor.update()` checks `all(r == 0.0 for r in valid_flows)` across all wells. Filtering `all_monitored_flow_states` to the target point's `aquifer_id` keeps recovery onset independent per aquifer.

### 2.3 Explicit Scientific Limitations of Decoupled Two-Aquifer Modeling

1. **Zero Vertical Leakage:** Assumes an infinitely impermeable middle aquitard ($K'_z = 0$). Hantush–Jacob leaky-aquitard drawdown transfer between Aquifer 1 and Aquifer 2 is **NOT modeled**.
2. **Both Solved Layers Must Obey Confined Theis Physics:** Neither aquifer can represent unconfined water-table drainage ($S_y$), unsaturated flow, perched seepage, lateral boundary reflections, or heterogeneous anisotropy. Pressurized initial head $H_{0,k}$ must remain above aquifer roof elevation $z_{\text{top}, k}$ throughout expected drawdown.
3. **Single-Aquifer Well Connectivity Only:** Every pumping well and piezometer must connect to **exactly one** solved `aquifer_id`; multi-aquifer partially penetrating cross-flow boreholes are unsupported.
4. **3D Spatial Field Partitioning:** `HydraulicFieldSnapshot` represents one 2D potentiometric surface grid at a time; in 3D view (`plot_3d.py`), the user selects which solved aquifer's potentiometric surface (`Aquifer 1` or `Aquifer 2`) to inspect, whereas the 2D Cross-Section displays **both** potentiometric profiles concurrently at their true elevations.

---

## 3. Canonical Site Stratigraphy, Borewell & Piezometer Assignments

Ground surface elevation across the `240 m × 240 m` (`[-120, +120] m`) site parcel is fixed at **`50.0 m`** (`depth = 0.0 m`).

### 3.1 Stratigraphic Column (3 Geological Strata + 2 Solved Confined Aquifers)

| Unit ID | Classification | Depth Interval (m) | Elevation Interval (m) | Hydraulic Parameters / Solving Rule |
| :--- | :--- | :--- | :--- | :--- |
| **`stratum_surficial_cap`** | **Geological Stratum (Illustrative)** | `0.0 – 12.0` | `50.0 – 38.0` | **NOT solved.** Upper surficial clay/silt confining unit. |
| **`aq_shallow_confined`** | **Solved Aquifer #1 (Upper Confined)** | `12.0 – 24.0` | `38.0 – 26.0` | **Solved by Theis:** $b_1 = 12.0\text{ m}$, $T_1 = 65.0\text{ m}^2/\text{d}$, $S_1 = 3.5\times 10^{-4}$, $H_{0,1} = 46.5\text{ m}$ (`8.5 m` artesian head above roof). |
| **`stratum_middle_aquitard`** | **Geological Stratum (Illustrative)** | `24.0 – 32.0` | `26.0 – 18.0` | **NOT solved.** Impermeable shale aquitard separating Aquifer #1 & #2 ($K'_z = 0$ assumed). |
| **`aq_deep_confined`** | **Solved Aquifer #2 (Main Deep Confined)** | `32.0 – 57.0` | `18.0 – -7.0` | **Solved by Theis:** $b_2 = 25.0\text{ m}$, $T_2 = 120.0\text{ m}^2/\text{d}$, $S_2 = 2.0\times 10^{-4}$, $H_{0,2} = 42.0\text{ m}$ (`24.0 m` artesian head above roof). |
| **`stratum_bedrock_base`** | **Geological Stratum (Illustrative)** | `57.0 – 65.0` | `-7.0 – -15.0` | **NOT solved.** Lower impermeable basement rock. |

*(Note: Presets requiring 3-point spatial triangulation within a single aquifer simply connect `Borewell D` and `PZ-2` to `aq_deep_confined`, leaving `aq_shallow_confined` unpumped or omitted — using the identical schema.)*

### 3.2 Borewell & Piezometer Topology and Screen Intervals (`S13` / `S14` Site Baseline)

| ID | Type & Role | `(x, y) m` | Aquifer Connection | Screened Interval (Depth m) | Screened Elevation (m) | Casing Head Sensor (`water_level_monitored`) | Operational Telemetry Channels |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`borewell_a`** | Pumping Borewell (`registered`, `monitored=True`) | `(-50.0, -20.0)` | **`aq_deep_confined`** | `35.0 – 54.0` | `15.0 – -4.0` | **`False`** (No downhole transducer) | Flow (`noise_std=0.5 m³/d`), Synthetic Current/Voltage |
| **`borewell_b`** | Pumping Borewell (`registered`, `monitored=True`) | `(-15.0, +45.0)` | **`aq_deep_confined`** | `36.0 – 55.0` | `14.0 – -5.0` | **`False`** (No downhole transducer) | Flow (`noise_std=0.5 m³/d`), Synthetic Current/Voltage |
| **`borewell_c`** | Pumping Borewell (`unmonitored`, **Layer A Hidden**) | `(+55.0, +15.0)` | **`aq_deep_confined`** | `34.0 – 52.0` | `16.0 – -2.0` | **`False`** (Hidden Layer A only) | **None** (zero Layer B telemetry) |
| **`borewell_d`** | Standby / Registered Borewell (`registered`, `monitored=True`) | `(+15.0, -55.0)` | **`aq_shallow_confined`** *(or `aq_deep_confined`)* | `14.0 – 22.0` *(within `aq_shallow`)* | `36.0 – 28.0` | **`False`** (No downhole transducer) | Flow (`noise_std=0.5 m³/d`), Synthetic Current/Voltage |
| **`pz_1`** | Observation Piezometer (West) | `(-25.0, +5.0)` | **`aq_deep_confined`** | `40.0 – 46.0` | `10.0 – 4.0` | **Dedicated PZ Water Level** | Water Level (`noise_std=0.005 m`) |
| **`pz_2`** | Observation Piezometer (South-Central) | `(+5.0, -15.0)` | **`aq_shallow_confined`** *(or `aq_deep_confined`)* | `16.0 – 20.0` *(within `aq_shallow`)* | `34.0 – 30.0` | **Dedicated PZ Water Level** | Water Level (`noise_std=0.005 m`) |
| **`pz_3`** | Observation Piezometer (East) | `(+40.0, +5.0)` | **`aq_deep_confined`** | `40.0 – 46.0` | `10.0 – 4.0` | **Dedicated PZ Water Level** | Water Level (`noise_std=0.005 m`) |

**Radial Geometry Sanity Check (Verified Euclidean Distances):**
- Inside `aq_deep_confined`:
  - `borewell_a (-50,-20)` → `pz_1 (-25,5)`: $r = \sqrt{25^2+25^2} \approx 35.36\text{ m}$; → `pz_3 (40,5)`: $r = \sqrt{90^2+25^2} \approx 93.41\text{ m}$.
  - `borewell_b (-15,45)` → `pz_1 (-25,5)`: $r = \sqrt{10^2+40^2} \approx 41.23\text{ m}$; → `pz_3 (40,5)`: $r = \sqrt{55^2+40^2} \approx 68.01\text{ m}$.
  - Hidden `borewell_c (55,15)` → `pz_3 (40,5)`: $r = \sqrt{15^2+10^2} \approx 18.03\text{ m}$; → `pz_1 (-25,5)`: $r = \sqrt{80^2+10^2} \approx 80.62\text{ m}$.
- Inside `aq_shallow_confined`:
  - `borewell_d (15,-55)` → `pz_2 (5,-15)`: $r = \sqrt{10^2+40^2} \approx 41.23\text{ m}$.
- **Multi-Aquifer Diagnostic Insight:** In `S14`, turning on `borewell_d` produces drawdown at `pz_2` (`16–20 m` depth) with zero crosstalk to `pz_1/pz_3`, while hidden `borewell_c` strikes `pz_3` first (`18.0 m`), reaches `pz_1` later/weaker (`80.6 m`), and leaves `pz_2` untouched! (And in a 1-aquifer interference preset `S13_shared`, placing `borewell_d` & `pz_2` inside `aq_deep_confined` gives 3 piezometers on the same aquifer.)

---

## 4. Schema Extensions & Opt-Out Well Head Monitoring Contract

### 4.1 Opt-Out Well Water-Level Monitoring (`water_level_monitored = False`)

Inspecting [channels.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/sensors/channels.py#L92-L162) and [engine.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/simulation/engine.py#L130-L197):
- Add `water_level_monitored: bool = Field(default=True)` to `WellConfig` and `ObservableWellView` (`default=True` strictly for backward compatibility with `S01`–`S12` JSON presets).
- When `water_level_monitored == False`:
  1. `MonitoredWellSensorSuite.sample()` sets `measured_head_m = None`, `measured_depth_to_water_m = None`, `channel_validity.water_level = ChannelStatus.NOT_APPLICABLE`, and omits `water_level` when computing `quality_flags` (`VALID` if `fl_status == VALID`).
  2. `SimulationSession.step()` does **not** treat the pumping well as an observation piezometer in `self._points` of `CausalFeaturePipeline`, `ExpectedHydraulicResponseEngine`, `RecoveryMonitor`, or `HybridAnomalyDetector`.
  3. `PumpingFeatureExtractor` still tracks `registered_pumping_rate_m3_per_day`, `registered_cumulative_volume_m3`, synthetic electrical readings, and `flow_electrical_conflict`.

### 4.2 Screen Interval & Aquifer Validation Rules

In `SimulationConfig._validate_sim()` (`aquatrace/schemas/simulation.py`):
- When `aquifer.solved_aquifers` (1 or 2 `AquiferLayerSpec` entries) is specified:
  - Enforce `1 <= len(solved_aquifers) <= 2` and non-overlapping depth intervals `[top_depth_m, bottom_depth_m]`.
  - Every `WellConfig.aquifer_layer_id` and `PiezometerConfig.aquifer_layer_id` must reference an existing solved aquifer ID.
  - Every defined screen interval must satisfy `top_depth_m <= screen_top_depth_m < screen_bottom_depth_m <= bottom_depth_m`.
  - Every `PiezometerConfig.observation_depth_m` must lie inside its assigned screen interval `[screen_top_depth_m, screen_bottom_depth_m]` when provided.
- **Backward Compatibility Guarantee:** When `aquifer.solved_aquifers` is `None` (all existing `S01`–`S12` JSONs), the schema synthesizes a single default solved aquifer spanning `[0.0, thickness_m]` with top-level `(T, S, H0, b)` so all `39` existing tests pass unchanged.

---

## 5. Requirement Classification Table (Topology & Physics Routing)

| Requirement | Classification | Target Modules |
| :--- | :--- | :--- |
| Theis transient drawdown & temporal/spatial superposition | **Already supported** | `hydraulics/theis.py`, `superposition.py`, `field.py` |
| Geological strata vs up to 2 hydraulically solved aquifers metadata | **Requires modification** | `schemas/aquifer.py`, `schemas/simulation.py` |
| Explicit well & piezometer `aquifer_layer_id` + screen bounds validation | **Requires modification** | `schemas/wells.py`, `schemas/simulation.py` |
| Opt-out well water-level sensing (`water_level_monitored=False`) | **Requires modification** | `sensors/channels.py`, `simulation/engine.py`, `features/pipeline.py`, `detection/expected_response.py` |
| Per-aquifer `H_expected`, baseline, uncertainty & recovery grouping | **Requires modification** | `simulation/engine.py`, `simulation/observable.py`, `features/pipeline.py`, `features/recovery_features.py`, `detection/expected_response.py`, `detection/recovery_monitor.py` |
| Two-layer cross-section operational profile calculation | **Requires new implementation** | `simulation/observable.py` (`evaluate_operational_transect_profile`), new `ui/site_views.py` |
| Cross-aquifer vertical leakage / unconfined drainage / multi-aquifer screens | **Not scientifically supported** | Deferred (beyond idealized confined Theis engine) |

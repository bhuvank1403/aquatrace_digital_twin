# AQUATRACE Digital Twin — Stage 0: Revised Redesign Architecture (v2)

**Document Status:** Stage 0 Architecture & Specification (Strictly Read-Only — zero code, tests, models, configs, or datasets modified)  
**Supersedes:** [redesign_architecture_and_ui_blueprint.md](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/reports/redesign_architecture_and_ui_blueprint.md)  
**Accepted Physics & Isolation Core:** Frozen Stage 3 codebase (`39` passing `pytest` tests)

---

## 1. Summary of Corrections Applied Over Blueprint v1

| Correction Area | v1 Weakness Identified | Stage 0 v2 Resolution |
| :--- | :--- | :--- |
| **1. Strata vs. Aquifers** | Conflated an illustrative upper confining cover with a "2-layer hydrogeological model." | Strictly distinguishes **illustrative geological strata** (`Surficial Clay Aquitard`, `Middle Shale Aquitard`, `Bedrock`) from **hydraulically solved confined aquifers** (`Aquifer 1` & `Aquifer 2`). Never calls an unsolved overburden an aquifer. |
| **2. Two Confined Aquifers** | Deferred active dual-aquifer routing without proving core physics preservation or cross-aquifer side effects. | Demonstrates `theis.py`, `superposition.py`, and `field.py` work **untouched** for two decoupled non-leaky confined aquifers, while identifying exact fixes required in `CausalFeaturePipeline`, `ExpectedHydraulicResponseEngine`, and `RecoveryMonitor` (which currently pool all monitored wells globally). Documents strict non-leakage & confined limitations. |
| **3. Borewells & Piezometers** | All wells and piezometers shared one aquifer and could auto-enable well water-level sensors. | Assigns explicit `aquifer_id`, `[screen_top_depth_m, screen_bottom_depth_m]`, and `water_level_monitored=False` on pumping wells `A, B, C, D` vs dedicated `PZ-1, PZ-2, PZ-3` observation piezometers. |
| **4. Expected Head Routing** | `ExpectedHydraulicResponseEngine` pooled all `monitored_wells` together. | Specifies per-aquifer routing so each piezometer computes `H_expected` and `UncertaintyBreakdown` strictly from registered pumping wells connected to the **same** `aquifer_id`. |
| **5. Multi-PZ Fingerprints** | `FingerprintEngine` trained on `piezometers[0]` only and `charts.py` had clamping bug `P1`. | Specifies multi-piezometer spatiotemporal & relative-ratio signatures for known pumping events ([multi_piezometer_fingerprint_spec.md](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/reports/multi_piezometer_fingerprint_spec.md)) and formalizes hydraulic equifinality limits. |
| **6. Event Segmentation** | Mentioned alongside `IsolationForest` without sequencing rule-based determinism first. | Establishes deterministic, zero-ML causal `OperationalEventSegmenter` (Layers B–D only) **before** any expanded ML work ([operational_event_segmentation_spec.md](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/reports/operational_event_segmentation_spec.md)). |
| **7. Operational Event Reports** | Sketch-level export notes without schema isolation rules. | Defines formal `OperationalEventReport` contract excluding all Layer A ground-truth fields ([event_reporting_spec.md](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/reports/event_reporting_spec.md)). |

---

## 2. Target System Architecture (Preserving Five-Layer Isolation)

```text
+---------------------------------------------------------------------------------------------------+
|                   STREAMLIT CONTROL ROOM (aquatrace/ui/* & app.py)                                |
|  Tab 1: Live Site Control Room (Plan Map + Stratigraphic Cross-Section + Multi-PZ + Events)      |
|  Tab 2: Site & Scenario Setup  |  Tab 3: Post-Hoc Layer E Audit & Ground-Truth Benchmark         |
+-----------------------+-------------------------------------------------------+-------------------+
                        | Reads B, C, D Only                                    | Layer E Tab Only
                        v                                                       v
+-------------------------------------------------------+      +------------------------------------+
| LAYERS C & D: CAUSAL INFERENCE & SEGMENTATION         |      | LAYER E: POST-HOC AUDIT & EVAL     |
| - CausalFeaturePipeline (per-aquifer flow/baseline)   |      | - metrics.py (Layer D vs Layer A)  |
| - ExpectedHydraulicResponseEngine (aquifer-filtered   |      | - Full Layer E Truth Timeseries    |
|   Theis superposition via Phase 1 hydraulics/)        |      | - Layer A Truth Overlay (UI Toggle)|
| - Propagated UncertaintyBreakdown (uncertainty.py)    |      +-----------------+------------------+
| - RecoveryMonitor & HybridAnomalyDetector             |                        ^
| - [NEW] MultiPiezometerFingerprintEngine (norm bands) |                        |
| - [NEW] OperationalEventSegmenter (9 rule states)     |                        |
| - [NEW] OperationalEventReportExporter (B-D only)     |                        |
+-----------------------+-------------------------------+                        |
                        ^                                                        |
                        | Sanitized Deep Copy (ObservableDetectionBundle)        |
+-----------------------+-------------------------------+------------------------+------------------+
| LAYER B: OBSERVABLE TELEMETRY                         | LAYER A: HIDDEN SIMULATION TRUTH          |
| - PZ-1, PZ-2, PZ-3 water-level telemetry (noisy/fault)| - Hidden Borewell C schedule & coordinates|
| - Borewells A, B, D registered flow + synthetic elec. | - True drawdown/head per solved aquifer   |
| - Pumping well water_level = NOT_APPLICABLE (opt-out) | - Exact piecewise schedule volumes V_true |
| - Independent ChannelValidity & coverage ratios       | - True injected sensor fault labels       |
+-----------------------+-------------------------------+------------------------+------------------+
                        ^                                                        ^
                        +----------------------------+---------------------------+
                                                     |
+----------------------------------------------------+----------------------------------------------+
| CORE SIMULATION CLOCK & VALIDATED THEIS PHYSICS (FROZEN KERNELS)                                  |
| - SimulationClock, integrate_schedule_volume, RegisteredFlowIntegrator, VirtualSensorChannel      |
| - hydraulics/theis.py, superposition.py, field.py, units.py (evaluated independently per aquifer)   |
+---------------------------------------------------------------------------------------------------+
```

---

## 3. Unified UI Layout & Component Map

1. **Primary Workspace (`1. Live Site Control Room`):**
   - **Header & Clock Strip:** Active scenario ID, deterministic clock (`Step +1`, `Run +10`, `Run +50`, `Run All`, `Pause`, `Reset`), simulation timestamp `t (days)`, active aquifer summary.
   - **Left Control Rail:**
     - **Operational Pump Panel (Layer B Safe):** Scenario switcher (`S01`–`S14`), individual **ON/OFF toggles + flow setpoint** for registered `Borewell A`, `Borewell B`, `Borewell D` (invoking `controller.set_monitored_well_pump_state()`), global flow unit toggle (`m³/day` / `L/min` synced across all charts and tables), transect selector.
     - **Layer A Simulation Sandbox Drawer (Red-Badged Simulation Only):** Independent toggle for hidden `Borewell C` ON/OFF + rate, optional sensor fault/drift injection, and **Layer A Truth Reveal** toggle for the 2D/3D/cross-section visual overlays (zero side effects on Layer C/D outputs).
   - **Row 1 — Spatial Monitoring Views:**
     - **Panel A (`SiteOverviewMap` / 3D Toggle):** `240 m × 240 m` parcel boundary, borewell locations (`A, B, D`; `C` hidden unless Truth Reveal active), pump ON/OFF badges, piezometers (`PZ-1, PZ-2, PZ-3`) color-coded by detection/quality state, optional head contours & Darcy vectors, cross-section line `A–A'`, and toggle to interactive 3D potentiometric view ([plot_3d.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/ui/plot_3d.py)).
     - **Panel B (`AquiferCrossSection`):** Depth/elevation transect cleanly separating **geological strata** (surficial confining aquitard, middle impermeable aquitard, bedrock — hatched `"Illustrative Lithology — Not Hydraulically Solved"`) from up to **two solved confined aquifers** (`Aquifer 1` & `Aquifer 2`), displaying slotted well/piezometer screens, pump intake status badges, operational expected potentiometric profiles $H_{\text{expected}, k}(s, t)$ per aquifer, observed piezometer head markers with $\pm 3\sigma_{\text{obs}}$, and optional Layer A true head curves.
   - **Row 2 — Multi-Piezometer Time-Series (`Panel C`):**
     - Synchronized stack plotting **`PZ-1`, `PZ-2`, `PZ-3`** observed vs expected heads, observable `PUMP_ON` / `PUMP_OFF` vertical markers, recovery interval shading, canonical residuals $R_{\text{head}} = H_{\text{expected}} - H_{\text{observed}}$ with clearly worded `±3σ_R` bands (`0 inside band = consistent`), and unit-aware registered pumping flow rates.
   - **Row 3 — Rule-Based Event Timeline & Reports (`Panel D`):**
     - Causal state-machine event strip (`BASELINE`, `PUMPING_STARTED`, `ACTIVE_PUMPING`, `PUMPING_STOPPED`, `RECOVERY`, `POSSIBLE_UNEXPLAINED_EXTRACTION`, `SENSOR_QUALITY_WARNING`, `AMBIGUOUS_RESPONSE`, `EVENT_COMPLETED`), clickable incident log, explainable detector evidence card (showing parallel scores, uncertainty breakdown, and `alternative_explanations`), recovery forecasts, and **Operational Event Report** download (JSON / Markdown / CSV with zero `gt_*` leakage).
2. **Supporting Tab 2 (`Site Config & Scenarios`):** Full multi-event schedule editor (`P2` fix), aquifer & screen parameter configuration, sensor quality settings.
3. **Supporting Tab 3 (`Post-Hoc Layer E Audit`):** Layer A vs Layer D confusion metrics, multi-method benchmark table, and privileged simulation exports.

---

## 4. Capability Classification Summary (Full Register in Deliverable 6)

| Capability | Classification | Affected Layer / Module |
| :--- | :--- | :--- |
| Analytical Theis transient drawdown & temporal superposition | **Already supported** | `aquatrace/hydraulics/theis.py`, `superposition.py`, `field.py` (untouched) |
| Live mid-run pump rate update (`update_well_rate`) | **Already supported** | `aquatrace/simulation/engine.py` (untouched; wrapped by `ui/state.py`) |
| Independent `NOT_APPLICABLE` water-level status vs flow | **Requires modification** | `sensors/channels.py`, `schemas/wells.py`, `pipeline.py`, `expected_response.py` |
| Explicit strata vs up to 2 decoupled confined aquifers & screen bounds | **Requires modification** | `schemas/aquifer.py`, `wells.py`, `simulation.py`, `engine.py`, `observable.py` |
| Per-aquifer expected head, baseline & recovery isolation | **Requires modification** | `features/pipeline.py`, `features/recovery_features.py`, `detection/expected_response.py`, `recovery_monitor.py` |
| Partial shutdown unloading vs full-aquifer recovery semantics | **Requires modification** | `features/recovery_features.py`, `detection/recovery_monitor.py` |
| Causal rule-based `OperationalEventSegmenter` (9 states) | **Requires new implementation** | New `aquatrace/detection/event_segmenter.py` + `schemas/detection.py` |
| Multi-piezometer known-event fingerprint bands & ratio signatures | **Requires modification** | `aquatrace/detection/fingerprinting.py`, `ui/charts.py` |
| Operational-only `OperationalEventReport` exporter | **Requires new implementation** | `aquatrace/evaluation/exporter.py`, `schemas/detection.py`, `ui/event_panels.py` |
| Unified Control Room UI (Plan Map + Cross-Section + Multi-PZ) | **Requires new implementation** | `ui/site_views.py`, `ui/event_panels.py`, updated `ui/controls.py`, `charts.py`, `panels.py`, `app.py` |
| Cross-aquifer vertical leakage (Hantush–Jacob) & unconfined drainage | **Not scientifically supported** | Deferred (`aquatrace/hydraulics/` confined Theis only) |
| Unique localization / flow-rate inversion of hidden well from sparse PZs | **Not scientifically supported** | Deferred (explicitly out of scope in SRS §1.3) |

---

## 5. Clear Stage 0 Recommendation

**GO FOR STAGED IMPLEMENTATION (WITH EXPLICIT DEFERRALS):** The redesigned 4-borewell, 3-piezometer, max-2-aquifer monitoring site can be implemented cleanly **without modifying `theis.py`, `superposition.py`, `field.py`, `uncertainty.py`, `sensors/base.py`, `clock.py`, `integrator.py`, or presets `S01`–`S12`**, provided Stage 1/2 apply the required per-aquifer routing, opt-out well head monitoring, causal rule-based event segmenter, and operational-only event report guardrails specified in Deliverables 2–6. Cross-aquifer leakage, unconfined flow, multi-PZ ML threshold re-calibration, and unknown-well coordinate inversion **must be deferred**.

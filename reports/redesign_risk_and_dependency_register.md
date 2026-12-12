# AQUATRACE — Stage 0 Redesign Risk & Dependency Register

**Scope:** Module-by-Module Impact Matrix, Requirement Classifications, Dependency Chain, Scientific/Engineering Risks, Deferred Scope, and Stage 0 Go/No-Go Recommendation

---

## 1. Master Requirement Classification Register

| # | Redesign Requirement | Classification | Target Modules & Exact Change | Required Verification / Tests |
| :--- | :--- | :--- | :--- | :--- |
| **R1** | Analytical Theis transient head, drawdown, gradients & superposition | **Already supported** | **UNTOUCHED:** `hydraulics/theis.py`, `superposition.py`, `field.py`, `units.py` | Existing `test_hydraulics.py` regression + analytical `quad` match (`<= 1e-11`) |
| **R2** | Deterministic clock, exact Layer A vs gap-aware Layer B flow integration | **Already supported** | **UNTOUCHED:** `simulation/clock.py`, `integrator.py`, `sensors/base.py` | Existing `test_sensors_and_simulation.py` + reset replay tests |
| **R3** | Runtime Pump ON/OFF schedule modification (`update_well_rate`) | **Already supported** (backend) / **Requires modification** (UI & controller) | `simulation/engine.py` untouched; add `set_monitored_well_pump_state()` & `set_sandbox_hidden_well_state()` in `ui/state.py` | Mid-run toggle tests verifying `0.00e+00` superposition accuracy & immutable history `< t_now` |
| **R4** | Distinguish geological strata from max `2` hydraulically solved confined aquifers | **Requires modification** | `schemas/aquifer.py`, `schemas/simulation.py`, `ui/site_views.py`, `ui/plot_3d.py` | Schema rejection of `> 2` solved aquifers or overlapping depths; legacy `S01`–`S12` default backward compat |
| **R5** | Explicit well & piezometer aquifer connection + screen intervals | **Requires modification** | `schemas/wells.py`, `schemas/simulation.py` | Validation rejecting screen intervals outside assigned aquifer bounds |
| **R6** | Opt-out well water-level sensing (`water_level_monitored=False`) | **Requires modification** | `sensors/channels.py`, `schemas/wells.py`, `simulation/engine.py`, `features/pipeline.py`, `detection/expected_response.py` | Verify `NOT_APPLICABLE` WL status on flow-only wells while `flow=VALID` remains functional |
| **R7** | Per-aquifer `H_expected`, baseline & uncertainty routing across PZ-1..3 | **Requires modification** | `simulation/engine.py`, `features/pipeline.py`, `features/recovery_features.py`, `detection/expected_response.py`, `detection/recovery_monitor.py` | Two-aquifer isolation test: pumping Aquifer 1 leaves Aquifer 2 `H_expected` & `baseline` untouched |
| **R8** | Partial pump shutdown vs full-aquifer recovery semantics | **Requires modification** | `features/recovery_features.py`, `detection/recovery_monitor.py`, `detection/event_segmenter.py` | Stopping `borewell_b` while `borewell_a` stays ON yields continuous `H_expected` rise & `PUMPING_STOPPED`, not false `RECOVERY %` |
| **R9** | Causal rule-based `OperationalEventSegmenter` (all 9 states) | **Requires new implementation** | New `detection/event_segmenter.py`, `schemas/detection.py`, `ui/state.py` | Causal invariance (`t > t_k` mutation zero diff), `TypeError` on Layer A inputs, all 9 state transitions + outage abstention |
| **R10** | Multi-piezometer known-event fingerprint normalization & `P1` fix | **Requires modification** | `detection/fingerprinting.py`, `schemas/detection.py`, `ui/charts.py` | Clamping consistency test (`max(0.1, exp_dd)`) + multi-PZ ratio array parity without source ID claim |
| **R11** | Strictly observable `OperationalEventReport` exports (JSON/MD/CSV) | **Requires new implementation** | `evaluation/exporter.py`, `schemas/detection.py`, `ui/event_panels.py` | Byte-level denylist test verifying zero `"borewell_c"`, `"gt_"`, `"true_heads"`, `"unmonitored"` in operational exports |
| **R12** | Unified Control Room UI (Plan Map + 2-Layer Cross-Section + Multi-PZ + `P1–P6` fixes) | **Requires new implementation** | New `ui/site_views.py`, `ui/event_panels.py`; refactor `ui/controls.py`, `charts.py`, `panels.py`, `app.py`; `simulation/observable.py` transect helper | `AppTest` flow tests (live pump toggles, unit sync `P3`, `IF` threshold delta `P4`, recovery `None` safety, `S01`–`S14`) + live browser/WebGL check |
| **R13** | Two-aquifer vertical leakage (Hantush–Jacob) & unconfined water-table drainage | **Not scientifically supported** | Deferred (`hydraulics/` uses confined non-leaky Theis only) | Explicit disclaimer in docs & UI cross-section |
| **R14** | Inversion/identification of hidden source coordinates or rate from sparse PZs | **Not scientifically supported** | Deferred / Excluded (SRS §1.3; hydraulic equifinality) | UI & report assertion checks prohibiting source-ID / illegal-extraction claims |
| **R15** | Multi-PZ re-calibrated `IsolationForest` across multiple aquifers/rates | **Not scientifically supported** *(under current single-PZ bundle)* | Deferred past Stage 2 (rule-based segmentation precedes new ML training) | Explicit ML deferral badge when active PZ/aquifer mismatches single-PZ calibration scope |

---

## 2. Module Dependency & Freeze Impact Matrix

### 2.1 Frozen Modules (Zero Modifications Permitted)
- `aquatrace/hydraulics/*` (`theis.py`, `superposition.py`, `field.py`, `units.py`)
- `aquatrace/sensors/base.py`
- `aquatrace/simulation/clock.py`, `integrator.py`
- `aquatrace/features/rolling.py`, `hydraulic_features.py`, `pumping_features.py`
- `aquatrace/detection/uncertainty.py`, `hybrid_detector.py` (core hysteresis & z-score logic), `ml_models.py` (thresholds frozen)
- Existing presets `S01`–`S12` (`aquatrace/scenarios/presets/S01..S12*.json`) & existing `tests/test_*.py`

### 2.2 Modules Requiring Coordinated Changes (Ordered by Dependency)
1. **Tier 1 (Data Contracts):** `schemas/aquifer.py` → `schemas/wells.py` → `schemas/simulation.py` → `schemas/detection.py`
2. **Tier 2 (Observable & Feature Layer):** `sensors/channels.py` → `simulation/engine.py` + `simulation/observable.py` → `features/pipeline.py` + `features/recovery_features.py`
3. **Tier 3 (Detection, Fingerprints & Reporting):** `detection/expected_response.py` + `detection/recovery_monitor.py` + `detection/fingerprinting.py` → `detection/event_segmenter.py` → `evaluation/exporter.py`
4. **Tier 4 (Presets & UI Control Room):** `scenarios/presets/S13_*.json`, `S14_*.json` → `ui/state.py` → `ui/site_views.py`, `ui/event_panels.py`, `ui/charts.py`, `ui/controls.py`, `ui/plot_3d.py`, `ui/panels.py`, `app.py`

---

## 3. Top Scientific & Engineering Risks

| Risk | Severity | Mechanism | Concrete Mitigation |
| :--- | :--- | :--- | :--- |
| **Cross-Aquifer Baseline/Recovery Contamination** | **High** | Current `pipeline.py` & `recovery_features.py` evaluate `all_flows_confirmed_zero` across all wells globally; pumping Aquifer 1 would falsely block Aquifer 2 `measured_pre_pumping` & `RECOVERY`. | Partition flow checks & recovery triggers strictly by `aquifer_layer_id` in Stage 1. |
| **Accidental Stratum Mislabeling** | **High** | Presenting an unsolved surficial clay layer or middle aquitard as a "2nd aquifer" misleads stakeholders on groundwater physics. | Enforce separate `GeologicalStratumSpec` (`illustrative`) vs `AquiferLayerSpec` (`solved_confined`) schemas and figure legends. |
| **Unbounded Future Override Leakage on Reset** | **Medium** | Runtime `update_well_rate()` mutates `_active_config.wells`; if controller misses `_initial_config` separation or `_ml_trained_for_signature`, reset or cross-run comparisons break. | Confirm `SimulationSession.reset()` restores `_initial_config` (already true in `engine.py:39`), and keep operational vs Layer A sandbox mutators separated. |
| **Single-PZ ML Calibration Mismatch** | **Medium** | `ml_models.py` fits on `piezometers[0]` only; querying `IsolationForest` blindly on `PZ-2` (Aquifer 1) when $T_1 \ne T_2$ could mis-scale raw `drawdown_m` features. | Require rule-based segmentation first; restrict `IsolationForest` scoring to matched aquifer/calibration or mark ML `UNAVAILABLE_MULTI_AQUIFER` cleanly. |
| **Browser/WebGL Verification Gap** | **Medium** | Live Chrome/Playwright WebGL verification was unavailable in Stage 3/Phase 4 (`playwright` absent). | Keep 2D Plan/Cross-Section (`Plotly Scatter/Heatmap`) + `AppTest` tested, and gate final acceptance on live Chromium/WebGL run. |

---

## 4. Clear Stage 0 Recommendation & Deferred Items

**Recommendation:** **APPROVE TRANSITION TO INCREMENTAL STAGE 1 IMPLEMENTATION** — yes, the complete redesigned 4-borewell, max-2-confined-aquifer, 3-piezometer monitoring site (with live Pump ON/OFF controls, cross-section visualization, multi-piezometer fingerprints, causal rule-based event segmentation, and operational-only event reports) **CAN be implemented cleanly while preserving 100% of the validated `theis.py`, `superposition.py`, `field.py`, `uncertainty.py`, and Stage 3 isolation core.**

### Explicitly Deferred Beyond This Redesign Cycle
1. **Cross-Aquifer Leaky Aquitard Physics (`Hantush–Jacob`) & Unconfined Drainage (`Neuman`)** — Not supported by `theis.py`.
2. **Multi-Aquifer / Multi-Piezometer `IsolationForest` Retraining & Validation** — Deferred until deterministic rule-based event segmentation (`OperationalEventSegmenter`) completes verification; existing single-PZ calibrated `IsolationForest` stays frozen for single-aquifer compatible runs.
3. **Inverse Source Localization / Hidden Pumping Rate Estimation** — Permanently deferred / excluded under SRS §1.3 due to confined-aquifer equifinality on sparse piezometers.
4. **Live Hardware / ESP32 / Real Field Calibration** — Explicitly out of scope.

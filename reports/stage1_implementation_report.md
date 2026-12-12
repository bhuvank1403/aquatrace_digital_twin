# AQUATRACE — Stage 1 Implementation Report

**Stage:** Stage 1 — Site Topology, Two-Aquifer Layering, Screening & Opt-Out Well Monitoring  
**Architecture Basis:** [redesign_architecture_v2.md](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/reports/redesign_architecture_v2.md), [aquifer_topology_and_screening_spec.md](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/reports/aquifer_topology_and_screening_spec.md), [redesign_risk_and_dependency_register.md](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/reports/redesign_risk_and_dependency_register.md)  
**Verification Status:** Complete (`49 passed, 0 failed, 0 skipped` in `pytest`; pending independent read-only audit before Stage 2 authorization)

---

## 1. Strictly Untouched Protected Modules (Verified via SHA-256)

Every protected module specified in the Stage 1 boundary remained **byte-for-byte identical** to the frozen Stage 3 baseline:

| Protected Module | Status | Verified SHA-256 Prefix |
| :--- | :--- | :--- |
| [aquatrace/hydraulics/theis.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/hydraulics/theis.py) | `UNCHANGED=True` | `cb406da524e455a8` |
| [aquatrace/hydraulics/superposition.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/hydraulics/superposition.py) | `UNCHANGED=True` | `3b7c3f21c3decbfa` |
| [aquatrace/hydraulics/field.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/hydraulics/field.py) | `UNCHANGED=True` | `e8ad8c6277bdc90d` |
| [aquatrace/hydraulics/units.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/hydraulics/units.py) | `UNCHANGED=True` | `7b2d743cff54fd18` |
| [aquatrace/detection/uncertainty.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/uncertainty.py) | `UNCHANGED=True` | `63060edd75ebc169` |
| [aquatrace/sensors/base.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/sensors/base.py) | `UNCHANGED=True` | `31d67ecaddd2c3ad` |
| [aquatrace/simulation/clock.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/simulation/clock.py) | `UNCHANGED=True` | `56dbb60d46d1af95` |
| [aquatrace/simulation/integrator.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/simulation/integrator.py) | `UNCHANGED=True` | `ee6110eff8edd216` |

Existing presets `S01`–`S12` (`aquatrace/scenarios/presets/S01..S12*.json`), UI modules (`aquatrace/ui/*`, `app.py`), ML module (`ml_models.py`), fingerprinting (`fingerprinting.py`), and exporter (`exporter.py`) also remained completely untouched.

---

## 2. Files Modified or Created in Stage 1

### Modified Files (`13`)
1. [aquatrace/schemas/aquifer.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/schemas/aquifer.py) — Added `GeologicalStratumSpec` (`is_hydraulically_solved=False`), `AquiferLayerSpec` (`is_hydraulically_solved=True`), and `AquiferConfig.solved_aquifers` (`max_length=2`), `geological_strata`, non-overlap validators, `get_solved_aquifers()`, and `as_aquifer_config_for_layer()`.
2. [aquatrace/schemas/wells.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/schemas/wells.py) — Added `aquifer_layer_id`, `screen_top_depth_m`, `screen_bottom_depth_m` to `WellConfig` & `PiezometerConfig`, plus `water_level_monitored: bool = True` on `WellConfig` and screen/observation-depth validators.
3. [aquatrace/schemas/simulation.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/schemas/simulation.py) — Extended `SimulationConfig._validate_sim()` to reject unknown `aquifer_layer_id` references and out-of-range screen intervals; added topology/opt-out metadata to `ObservableWellView` and `ObservablePiezometerView`.
4. [aquatrace/schemas/ground_truth.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/schemas/ground_truth.py) — Added `aquifer_id: str = "aq_primary"` to `HydraulicFieldSnapshot`.
5. [aquatrace/schemas/__init__.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/schemas/__init__.py) — Exported `AquiferLayerSpec` and `GeologicalStratumSpec`.
6. [aquatrace/sensors/channels.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/sensors/channels.py) — Updated `MonitoredWellSensorSuite.sample()` so `water_level_monitored=False` emits `ChannelStatus.NOT_APPLICABLE`, `measured_head_m=None`, `measured_depth_to_water_m=None`, and evaluates `quality_flags` strictly from flow/active channels.
7. [aquatrace/simulation/observable.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/simulation/observable.py) — Propagated aquifer layer ID, screen depths, and `water_level_monitored` in `build_observable_context()` (still stripping hidden wells/schedules/faults); routed `evaluate_operational_hydraulic_field()` by `aquifer_id`.
8. [aquatrace/simulation/engine.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/simulation/engine.py) — Updated `SimulationSession` to evaluate decoupled solved confined aquifers independently per `aquifer_id` via unchanged Phase 1 kernels, storing per-aquifer fields in `get_hydraulic_field(step_index, aquifer_id=...)`.
9. [aquatrace/features/pipeline.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/features/pipeline.py) — Skips head/recovery feature extractors when a well has `water_level_monitored=False` while keeping flow/electrical features; partitions monitored well flows and `CausalPrePumpingBaselineTracker` per `aquifer_layer_id`.
10. [aquatrace/detection/expected_response.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/expected_response.py) — Excludes `water_level_monitored=False` wells from residual targets, preserves `aquifer_layer_id` in reconstructed wells, and partitions flow validity, expected drawdown, baseline trackers, and uncertainty propagation strictly per `aquifer_layer_id`.
11. [aquatrace/detection/recovery_monitor.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/recovery_monitor.py) — Filtered recovery forecast pumping history and `(T, S, H0, b)` priors per point's assigned `aquifer_layer_id`.
12. [aquatrace/detection/hybrid_detector.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/hybrid_detector.py) — Restricted detector state initialization to piezometers and `water_level_monitored=True` wells.
13. [tests/test_sensors_and_simulation.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/tests/test_sensors_and_simulation.py) — Updated preset inventory test at line `105` from `len(ids) == 12` to `len(ids) >= 12` with explicit checks for `S01`–`S14`.

### Newly Created Files (`3`)
1. [S13_site_two_aquifer_baseline.json](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/scenarios/presets/S13_site_two_aquifer_baseline.json) — Approved two-aquifer, 4-borewell (`borewell_a, borewell_b, borewell_c [hidden/idle], borewell_d`), 3-piezometer (`pz_1, pz_2, pz_3`), 3-geological-stratum registered monitoring baseline (`zero_cutoff=2.0` on flow channels to suppress quiescent Gaussian zero-flow noise triggers).
2. [S14_site_hidden_extraction.json](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/scenarios/presets/S14_site_hidden_extraction.json) — Matching site with hidden `borewell_c` extracting `220.0 m³/day` in `aq_deep_confined` starting at `t = 0.60 d`.
3. [test_site_topology_and_stage1.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/tests/test_site_topology_and_stage1.py) — Complete Stage 1 test suite covering all 9 required test items.

---

## 3. Backward Compatibility Mechanism

- All legacy presets `S01`–`S12` omit `solved_aquifers`, `geological_strata`, `aquifer_layer_id`, `screen_*`, and `water_level_monitored`.
- Schema defaults (`default_aquifer_id="aq_primary"`, `water_level_monitored=True`, `solved_aquifers=[]`) synthesize a single solved confined aquifer matching `(transmissivity_m2_per_day, storativity, initial_head_m, thickness_m)` whenever `solved_aquifers` is empty, guaranteeing identical physics, sensor outputs, and `S06` benchmark numbers.

---

## 4. Explicitly Deferred Work (Out of Stage 1 Scope)

- **Stage 2 Targets:** Causal rule-based `OperationalEventSegmenter` (9 states), `OperationalEventReport` operational-only exports, multi-piezometer fingerprint ratio curves (`P1` fix), and runtime controller pump ON/OFF helpers.
- **Stage 3 Targets:** Unified Streamlit Control Room UI (`SiteOverviewMap`, 2-layer `AquiferCrossSection`, synchronized multi-PZ time-series, per-event report UI, fixes `P1`–`P6`).
- **Scientifically Deferred:** Cross-aquifer vertical leakage (`Hantush–Jacob`), unconfined drainage (`Neuman`), multi-aquifer screens, multi-PZ `IsolationForest` recalibration, and unknown-source coordinate/rate inversion.

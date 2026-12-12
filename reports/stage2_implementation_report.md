# AQUATRACE — Stage 2 Implementation Report

**Stage:** Stage 2 — Multi-Piezometer Fingerprinting, Causal Operational Event Segmentation, Runtime Pump Controls, Controller Integration & Operational Event Reporting  
**Repository Commit:** `43a35e3feefab1de9382dbf26d37501e6675ed76` (`stage-2 mid`)  
**Verification Status:** Stage 2 implementation, regression, and self-authored verification complete (`58 passed` in `pytest`, `compileall` exit `0`); **awaiting independent read-only audit** (self-authored tests and checks in this report are NOT independent verification).

---

## 1. Verification Maturity Distinction

| Category | Scope Covered | Status |
| :--- | :--- | :--- |
| **Implemented** | Event/fingerprint/report schemas ([detection.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/schemas/detection.py)), runtime pump & schedule APIs ([engine.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/simulation/engine.py)), multi-PZ fingerprint assessor ([multi_pz_fingerprint.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/multi_pz_fingerprint.py)), per-aquifer event segmenter ([event_segmenter.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/event_segmenter.py)), operational exporters ([exporter.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/evaluation/exporter.py)), controller context-signature expansion, multi-aquifer ML deferral & runtime integration ([state.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/ui/state.py)) | Complete |
| **Tested (Self-Authored / Local Regression)** | `compileall -q aquatrace` (`0`), targeted Stage 2 suite (`9 passed`), relevant existing suites (`43 passed`), full `pytest -v` (`58 passed`), `S13`/`S14` event reproduction, adversarial operational leakage probe, controller/runtime behavior probe, LF-normalized SHA-256 check on 8 frozen modules | Complete |
| **Independently Verified** | Stage 1 foundation only (via prior [stage1_independent_audit.md](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/reports/stage1_independent_audit.md)) | Stage 1 only |
| **Not Yet Verified** | Independent read-only audit of Stage 2 implementation, Stage 3 unified UI panels (`P1`–`P6` visual control room), empirical field validation | Pending |

---

## 2. Implemented Architecture

Stage 2 operates strictly on the causal Layer B → Layer C → Layer D → Operational Reporting boundary established in Phase 1 and extended to two decoupled confined aquifers in Stage 1:

```text
Layer A (Privileged, SimulationSession)
  └─ update_well_rate() / schedule_future_well_events() mutate _active_config.wells[w].schedule at >= t_now
  └─ step() -> emits TelemetryFrame (Layer B) + GroundTruthSnapshot (discarded from operational pipeline)
       │
       ▼
Layer B/C/D (Strictly Observable)
  ├─ CausalFeaturePipeline -> CausalFeatureSet per monitored point
  ├─ ExpectedHydraulicResponseEngine -> HydraulicResidualFrame (per-aquifer Theis superposition)
  ├─ RecoveryMonitor + HybridAnomalyDetector -> RecoveryAssessment + DetectionOutput per valid point
  ├─ MultiPiezometerFingerprintAssessor -> dict[aquifer_id, AquiferMultiPiezometerResponse]
  └─ OperationalEventSegmenter -> dict[aquifer_id, AquiferEventStatusSnapshot] + OperationalEventSegment history
       │
       ▼
Operational Event Reporting (Layer B-D Strictly) vs Layer E Post-Hoc Audit (Separate)
  ├─ build_operational_event_report() -> OperationalEventReport -> JSON / Markdown / CSV (zero Layer A truth)
  └─ compute_post_hoc_evaluation() -> Layer E ground-truth benchmark (strictly separate, on-demand)
```

---

## 3. Modified and Added Files (Stage 2 Scope)

### Added Files (`3` code/test + `2` Stage 2 deliverable reports)
1. [multi_pz_fingerprint.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/multi_pz_fingerprint.py) — Implements `MultiPiezometerFingerprintAssessor` (`evaluate_step()`), computing per-piezometer compliance ratios, 3-sigma exceedance flags, spatial cosine similarity (`np.dot(v_obs, v_exp) / (n_obs * n_exp)`), and 6-class `SpatialConsistencyKind` classification per solved aquifer.
2. [event_segmenter.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/event_segmenter.py) — Implements `OperationalEventSegmenter` (`process_step()`, `finalize()`, `get_events()`, `reset()`), a causal per-aquifer deterministic state machine with in-place segment updating, milestone emission, and end-of-run finalization.
3. [test_stage2_event_engine_and_controls.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/tests/test_stage2_event_engine_and_controls.py) — Self-authored Stage 2 unit and integration suite (`9` tests covering lifecycle, schedules, simultaneous/isolated aquifers, `S13`/`S14`, sensor faults/dropouts, report truth isolation, cache invalidation, and causal future-data invariance).
4. [stage2_implementation_report.md](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/reports/stage2_implementation_report.md) — This Stage 2 implementation report.
5. [stage2_test_results.md](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/reports/stage2_test_results.md) — Stage 2 regression, numerical reproduction, leakage audit, and hash verification results.

### Modified Files (`7` Stage 2-touched modules)
1. [detection.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/schemas/detection.py) — Added `SegmentedEventState`, `PumpingTransitionMarker`, `PiezometerFingerprintAssessment`, `SpatialConsistencyKind`, `AquiferMultiPiezometerResponse`, `OperationalEventSegment`, `AquiferEventStatusSnapshot`, and `OperationalEventReport` (`extra="forbid"`).
2. [__init__.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/schemas/__init__.py) — Re-exported Stage 2 Pydantic schemas.
3. [__init__.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/__init__.py) — Exported `MultiPiezometerFingerprintAssessor` and `OperationalEventSegmenter`.
4. [exporter.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/evaluation/exporter.py) — Added `_reject_layer_a()`, `build_operational_event_report()`, `export_operational_event_json()`, `export_operational_event_markdown()`, and `export_operational_event_csv()`.
5. [__init__.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/evaluation/__init__.py) — Exported the operational event report builder and JSON/Markdown/CSV exporters.
6. [engine.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/simulation/engine.py) — Added `update_well_rate()` and `schedule_future_well_events()` for strictly causal (`time_days >= t_now`) runtime schedule updates (in addition to Stage 1 per-aquifer stepping).
7. [state.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/ui/state.py) — Expanded `_context_signature()` to hash `solved_aquifers`, `geological_strata`, well/piezometer `aquifer_layer_id`, screen depths, and `water_level_monitored`; added `DEFERRED_MULTI_AQUIFER` ML deferral when `len(get_solved_aquifers()) > 1`; integrated `MultiPiezometerFingerprintAssessor`, `OperationalEventSegmenter`, runtime pump controls (`set_well_pump_state()`, `apply_runtime_pumping_schedule()`, `set_hidden_sandbox_well_state()`, `get_registered_pump_states()`), and `generate_operational_event_report()`.

*Note: All 8 protected core hydraulic/sensor/simulation/uncertainty modules (`theis.py`, `superposition.py`, `field.py`, `units.py`, `uncertainty.py`, `base.py`, `clock.py`, `integrator.py`) remained unmodified in git (`git diff 70a338d..HEAD` empty; LF-normalized SHA-256 matches Stage 1 audit).*

---

## 4. Event State-Machine Behavior

`OperationalEventSegmenter` ([event_segmenter.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/event_segmenter.py)) maintains independent `_AquiferEventState` machines keyed by each solved `aquifer_id`:

- **Nine `SegmentedEventState` Values:**
  - Sustained interval segments: `BASELINE`, `ACTIVE_PUMPING`, `RECOVERY`, `AMBIGUOUS_RESPONSE`, `POSSIBLE_UNEXPLAINED_EXTRACTION`, `SENSOR_QUALITY_WARNING`.
  - Discrete zero-duration milestone records (`completion_status="MILESTONE"`): `PUMPING_STARTED`, `PUMPING_STOPPED`.
  - Lifecycle closure records: `EVENT_COMPLETED` (emitted on recovery completion to `BASELINE`, anomalous/warning closure to `BASELINE`, or `finalize()` at simulation end).
- **Flow Transition Detection (`_detect_flow_transitions`):**
  - Uses `rate_deadband_abs_m3_per_day = 0.5` and `rate_step_rel_tol = 0.05` (with `1.0 m³/d` floor) on valid Layer B flow telemetry.
  - Tracks per-well `latched_rates` per aquifer so stopping one well while another remains active sets `partial_aquifer_shutdown=True` and keeps the aquifer in `ACTIVE_PUMPING` rather than prematurely entering `RECOVERY`.
- **Priority Precedence Table (`process_step`):**
  1. `SENSOR_QUALITY_WARNING` if aquifer flow is missing (`MISSING_FLOW`) or all piezometers in that aquifer are unavailable/faulted.
  2. `POSSIBLE_UNEXPLAINED_EXTRACTION` if any piezometer in that aquifer has `DetectionState` in `{POSSIBLE_UNEXPLAINED_DRAWDOWN, RECOVERY_DEVIATION}`.
  3. `SENSOR_QUALITY_WARNING` if any explicit piezometer `SENSOR_FAULT` or `flow_electrical_conflict_detected` is present.
  4. `AMBIGUOUS_RESPONSE` after `ambiguity_persistence_steps = 3` consecutive steps with `max_z >= 1.8` (or `>= 1.2` with statistical/ML flag) without full exceedance.
  5. `RECOVERY` when all aquifer flows are zero after prior pumping (`any_pumping_ever=True`) and at least one piezometer is in `ACTIVE_RECOVERY` or `DISTURBED_RECOVERY` (staying open until `RECOVERED` criteria or pumping restart).
  6. `ACTIVE_PUMPING` when at least one registered well in the aquifer is pumping.
  7. `BASELINE` otherwise.
- **Duplicate Suppression & Boundary Guards:**
  - While `active_segment.event_state == next_state`, the active segment is updated in place (`end_time_days`, `end_step`, `duration_days`, `peak_residual_m`, `peak_z_score`, `affected_piezometers`, `unaffected_piezometers`, `faulted_or_missing_piezometers`), preventing duplicate alerts across hundreds of continuous anomalous steps.
  - Duplicate or non-advancing timestamps (`t <= _last_timestamp + 1e-12`) return deep copies of `_last_snapshots` without advancing state.
  - `finalize()` closes any open segment under `completion_status="SIMULATION_END"` (setting `incomplete_recovery=True` for `RECOVERY`, `ACTIVE_PUMPING`, `POSSIBLE_UNEXPLAINED_EXTRACTION`, `AMBIGUOUS_RESPONSE`) and emits `EVENT_COMPLETED`.

---

## 5. Multi-Piezometer Assessment

`MultiPiezometerFingerprintAssessor` ([multi_pz_fingerprint.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/multi_pz_fingerprint.py)) evaluates each solved aquifer independently:

- Rejects `GroundTruthSnapshot`, `HydraulicFieldSnapshot`, `SimulationConfig`, and non-`ObservableSimulationContext` / non-`TelemetryFrame` / non-`HydraulicResidualFrame` inputs with `TypeError`.
- Partitions piezometers per aquifer into `valid_piezometers`, `affected_piezometers` (`is_persisting_anomaly` or `physics_z_score >= 3.0`), `unaffected_piezometers`, and `faulted_or_missing_piezometers`.
- Computes `normalized_compliance_ratio = observed_drawdown_m / max(0.10, expected_drawdown_m)` when `expected_drawdown_m > 0.05`, and `spatial_cosine_similarity` when at least 2 valid piezometers have vector norms `> 0.05`.
- Classifies `spatial_consistency` into one of 6 categories:
  - `INSUFFICIENT_COVERAGE` (no valid piezometers and no explicit faults),
  - `FAULT_DOMINATED` (explicit WL/flow fault or faulted piezometers without exceeded anomalies),
  - `SPATIALLY_UNIFORM_OFFSET` (`>= 2` affected piezometers with `min(valid_residuals) > 0` and residual spread `<= max(0.05, 1.5 * max(valid_sigmas))`),
  - `COHERENT_MULTI_PZ_EXCESS` (`>= 2` affected piezometers with spatially differentiated positive residuals),
  - `SINGLE_PZ_ISOLATED_ANOMALY` (exactly `1` affected piezometer),
  - `CONSISTENT_WITH_REGISTERED` (all valid piezometers within uncertainty bounds).

---

## 6. Runtime Pump Controls

- **Layer A Simulation Engine (`SimulationSession` in [engine.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/simulation/engine.py)):**
  - `update_well_rate(well_id, new_rate_m3_per_day, override_future_events=False)` enforces `new_rate >= 0`, computes `t_now = max(0.0, clock.current_time_days)`, refuses to silently overwrite existing future schedule entries (`time_days > t_now + 1e-12`) unless `override_future_events=True`, preserves past events (`time_days <= t_now - 1e-12`), and appends a `PumpingStepEvent` at `t_now`.
  - `schedule_future_well_events(well_id, future_events, replace_future=True)` rejects events with `time_days < t_now - 1e-12`, rejects conflicting future events if `replace_future=False`, merges/sorts events, and deduplicates exact timestamp collisions (`abs(t1 - t2) <= 1e-12`, keeping the latest event in sorted order).
- **Controller Wrappers (`DigitalTwinController` in [state.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/ui/state.py)):**
  - `set_well_pump_state()` and `apply_runtime_pumping_schedule()` restrict control strictly to `observable_context.monitored_wells` (raising `ValueError` for hidden wells such as `borewell_c`), validate finite rates in `[0.0, max_rate_m3_per_day]`, and track `_ui_pump_overrides` and `_last_nonzero_pump_rate`.
  - `set_hidden_sandbox_well_state()` provides an explicitly separated Layer A sandbox control for unmonitored wells only (rejecting monitored wells with `ValueError`).
  - `get_registered_pump_states()` returns strictly observable per-well operational status without touching Layer A.

---

## 7. Controller Integration

- **Context-Signature Expansion (`_context_signature` in [state.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/ui/state.py)):** Now hashes `solved_aquifers` (IDs, depths, T, S, H0, porosity), `geological_strata` (IDs, depths), and per-well/piezometer `aquifer_layer_id`, `screen_top_depth_m`, `screen_bottom_depth_m`, `water_level_monitored`, and `flow_sampling_interval_days` in addition to global parameters and `random_seed`.
- **Multi-Aquifer ML Deferral (`ensure_ml_and_fingerprints`):** When `len(observable_context.aquifer.get_solved_aquifers()) > 1`, ML training and per-well fingerprinting are explicitly skipped (`anomaly_models=None`, `detector.anomaly_models=None`, `detector.fingerprint_engine=None`, `ml_status="DEFERRED_MULTI_AQUIFER"`), preventing cross-aquifer normal-episode contamination identified in the Stage 1 audit.
- **Step Loop & Lifecycle (`step_once`, `reset`, `load_new_config`):**
  - `step_once()` discards `GroundTruthSnapshot`, syncs `_ui_pump_overrides` once `tf.timestamp_days > applied_at_sim_time_days + 1e-12`, propagates `feats -> res -> rec_map/det_map -> mpz_map -> ev_snaps`, and automatically calls `event_segmenter.finalize()` when `not session.clock.has_next()`.
  - `reset()` resets `session`, `feature_pipeline`, `residual_engine`, `detector`, and `event_segmenter`, and clears all frame/snapshot/override lists so zero stale event state persists across resets.

---

## 8. Operational Reporting and Truth Isolation

- **Report Builder & Exporters ([exporter.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/evaluation/exporter.py)):**
  - `build_operational_event_report()` validates `ObservableSimulationContext` and `OperationalEventSegment` via `_reject_layer_a()`, computes registered pump activity solely from `observable_context.monitored_wells` and `telemetry_frames`, computes hydraulic summaries from `residual_frames` and `detection_frames` at `peak_step_index` (or segment end), and attaches standard uncertainty limitations and non-legal disclaimer.
  - `export_operational_event_json()`, `export_operational_event_markdown()`, and `export_operational_event_csv()` emit strictly observable payloads; `export_operational_event_csv` has no `ground_truth` parameter in its signature.
  - Layer E post-hoc evaluation (`compute_post_hoc_evaluation()`, `evaluate_detection_run()`, `benchmark_methods_dataframe()`) remains completely separated from `OperationalEventReport` and its exporters.

---

## 9. `S13` and `S14` Observed Behavior

- **`S13` (`577` steps, `t_end = 2.0 d`, `ml_status = DEFERRED_MULTI_AQUIFER`):**
  - Produces `12` total event records (`7` non-milestone segments, `5` milestones).
  - `aq_deep_confined` transitions cleanly through `BASELINE` (`0.0000–0.1007 d`) → `PUMPING_STARTED` (`borewell_a` at `0.1007 d`, `borewell_b` at `0.3507 d`) → `ACTIVE_PUMPING` (`0.1007–1.2014 d`, `peak_R=0.045 m`, `peak_z=2.0858`) → `PUMPING_STOPPED` (`1.2014 d`, both wells) → `RECOVERY` (`1.2014–2.0000 d`, `SIMULATION_END`, `incomplete_recovery=True`) → `EVENT_COMPLETED`.
  - `aq_shallow_confined` independently transitions through `BASELINE` (`0.0000–0.2014 d`) → `PUMPING_STARTED` (`borewell_d` at `0.2014 d`) → `ACTIVE_PUMPING` (`0.2014–2.0000 d`, `peak_R=0.0215 m`, `peak_z=0.9198`) → `EVENT_COMPLETED`.
  - **Zero** false `POSSIBLE_UNEXPLAINED_EXTRACTION`, `AMBIGUOUS_RESPONSE`, or `SENSOR_QUALITY_WARNING` events.
- **`S14` (`577` steps, `t_end = 2.0 d`, hidden `borewell_c` at `220 m³/d` from `t = 0.60 d` in `aq_deep_confined`, `ml_status = DEFERRED_MULTI_AQUIFER`):**
  - Produces `11` total event records (`8` non-milestone segments, `3` milestones).
  - First affected piezometer is `pz_3` (`multi_pz` at step `174`, `t = 0.604167 d`; detector `POSSIBLE_UNEXPLAINED_DRAWDOWN` at step `179`, `t = 0.621528 d`, `R = 0.6623 m`), followed by `pz_1` (`multi_pz` at step `189`, `t = 0.656250 d`; detector at step `194`, `t = 0.673611 d`, `R = 0.4024 m`).
  - `aq_deep_confined` transitions `ACTIVE_PUMPING` → brief `AMBIGUOUS_RESPONSE` (`0.6076–0.6215 d`, `SINGLE_PZ_ISOLATED_ANOMALY`) → exactly **one** persistent `POSSIBLE_UNEXPLAINED_EXTRACTION` segment (`0.621528–2.000000 d`, `steps 179–576`, `affected=['pz_3', 'pz_1']`, `unaffected=[]`, `peak_R=1.2707 m`, `peak_z=10.7439`, `uncertainty_at_peak=0.1183 m`, `spatial_consistency=COHERENT_MULTI_PZ_EXCESS`, `evidence_level=HIGH`).
  - `aq_shallow_confined` (`pz_2`) remains completely isolated in `ACTIVE_PUMPING` (`CONSISTENT_WITH_REGISTERED`, `pz_2` `NORMAL`, `R=0.0075 m`, `z=0.1115`).
  - Operational events and reports contain **zero** references to `borewell_c`, `220.0`, `(55.0, 15.0)`, `gt_*`, or Layer A labels.

---

## 10. Deferred Features

- **Stage 3 Unified Control Room UI (`app.py`, `aquatrace/ui/panels.py`, etc.):** Interactive site map, 2-layer cross-section, synchronized multi-PZ time-series viewer, and UI event report viewer/exporter (`P1`–`P6`) remain deferred to Stage 3.
- **Multi-Aquifer ML Training & Per-Aquifer Fingerprinting:** Unsupervised `IsolationForest` and `FingerprintEngine` remain explicitly deferred (`DEFERRED_MULTI_AQUIFER`) when `len(solved_aquifers) > 1`.
- **Physical & Inverse Extensions:** Vertical aquitard leakage (`Hantush–Jacob`), unconfined drainage (`Neuman`), multi-aquifer well screens, and unknown-well coordinate/flow inversion remain excluded/deferred.

---

## 11. Known Scientific and Engineering Limitations

1. **Equifinality of Unexplained Drawdown:** `MultiPiezometerFingerprintAssessor` and `OperationalEventSegmenter` cannot uniquely distinguish an unregistered extraction well from unmodeled boundary/regional head decline or prior `(T, S)` mis-specification without additional hydrogeological constraints.
2. **Idealized Confined Theis & Zero-Leakage Assumptions:** Expected responses assume infinite homogeneous confined aquifers with zero cross-aquifer leakage across illustrative aquitard strata.
3. **`OperationalEventReport.registered_pump_activity` Dict Typing:** In [detection.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/schemas/detection.py#L380), `registered_pump_activity` is typed as `list[dict[str, object]]` rather than a dedicated `BaseModel` with `ConfigDict(extra="forbid")`. While `build_operational_event_report()` only populates safe observable keys, direct manual `OperationalEventReport.model_validate()` calls can accept unexpected nested keys inside `registered_pump_activity` entries.
4. **`export_operational_event_csv` Frame-Type Guard Scope:** `export_operational_event_csv()` validates `context` via `_reject_layer_a()`, and relies on attribute structure (`tf.step_index`, `tf.measurements`, `rp.expected_head_m`, `det.state`) for frame sequences rather than explicit `isinstance` checks on `segment` or frame items.
5. **Runtime Schedule Persistence Across `reset()`:** `SimulationSession.reset()` restores `_initial_config`, clearing runtime pump overrides applied via `update_well_rate()` or `schedule_future_well_events()`, which is intentional for scenario reset determinism.
6. **Windows Line-Ending Raw Hash Difference:** On Windows git checkout (`core.autocrlf=true`), working-tree files have CRLF endings; byte-for-byte integrity against Stage 1 Linux/LF SHA-256 audit hashes holds after LF normalization (`\r\n` → `\n`) and in git blob objects (`git cat-file`), while raw on-disk CRLF hashes differ.

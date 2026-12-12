# AQUATRACE — Stage 2.1 Defect Correction Report

**Stage:** Stage 2.1 — Defect Correction and Operational Hardening  
**Basis:** Remediation of all six defects (`D-01`–`D-06`) identified in [stage2_independent_audit.md](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/reports/stage2_independent_audit.md)  
**Verification Status:** **`STAGE 2.1 CORRECTIONS COMPLETE — AWAITING INDEPENDENT RE-AUDIT`** (`compileall` exit `0`; `37/37` targeted Stage 2 + Stage 2.1 tests passed; `86/86` full `pytest` suite passed; self-authored verification is NOT an independent re-audit).

---

## 1. Executive Summary

All six defects (`D-01`–`D-03` `HIGH`, `D-04`–`D-06` `MEDIUM`) identified by the independent Stage 2 audit have been fixed without modifying any of the `8` protected core modules, without altering scenario presets `S01`–`S14`, and without introducing Stage 3 UI or prohibited inverse/ML scope.

| Defect ID | Severity | Summary of Fix | Status |
| :--- | :---: | :--- | :--- |
| **`D-01`** | **HIGH** | Separated administrative `SIMULATION_END` truncation from physical `EVENT_COMPLETED`; added `resolution_status` and `recovery_status`; restricted `incomplete_recovery=True` strictly to started/unresolved `RECOVERY`. | **FIXED AND VERIFIED** |
| **`D-02`** | **HIGH** | Added causal per-well transition confirmation in `OperationalEventSegmenter` (electrical corroboration or multi-step persistence for low-rate/shutdown; conflict rejection on `flow_electrical_conflict`), eliminating false `S02`–`S10` baseline pumping/recovery transitions while preserving genuine `SENSOR_QUALITY_WARNING`s. | **FIXED AND VERIFIED** |
| **`D-03`** | **HIGH** | Replaced permissive `list[dict[str, object]]` and `dict[str, dict[str, float \| None]]` in `OperationalEventReport` with strict `extra="forbid"` Pydantic submodels (`RegisteredPumpActivitySummary`, etc.) + identifier validation + unconditional re-validation in JSON/Markdown/CSV exporters. | **FIXED AND VERIFIED** |
| **`D-04`** | **MEDIUM** | Exposed `get_earliest_effective_command_time_days()`, anchored `update_well_rate()` to the earliest un-emitted step, rejected `schedule_future_well_events()` at `<= t_now` after step emission, enabled `replace_future=False` append, and rejected explicit `is_on=True, rate=0.0`. | **FIXED AND VERIFIED** |
| **`D-05`** | **MEDIUM** | Added `CONTRADICTORY_MULTI_PZ_RESPONSE` in `MultiPiezometerFingerprintAssessor`; routed uncorroborated single-PZ anomalies on `>= 2` valid-PZ aquifers to `AMBIGUOUS_RESPONSE` (retaining local detection when `<= 1` valid PZ); emitted `RESOLVED_OBSERVATIONALLY` `EVENT_COMPLETED` when resolving to either `BASELINE` or `ACTIVE_PUMPING`; separated max-residual vs max-z statistics. | **FIXED AND VERIFIED** |
| **`D-06`** | **MEDIUM** | Added `hydraulic_discrepancy_strength`, `cause_attribution` (`"UNDETERMINED"` for unexplained/ambiguous states), explicit `evidence_scope_note`, and standardized 6-item `alternative_explanations`; added `tests/test_stage2_defect_regression.py` (`28` tests). | **FIXED AND VERIFIED** |

---

## 2. Exact Source & Test Modifications

### Modified Source Files (`7`)
1. [detection.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/schemas/detection.py) — Added `CONTRADICTORY_MULTI_PZ_RESPONSE`, `EventResolutionStatus`, `EventRecoveryStatus`, `CauseAttributionKind`, `RegisteredPumpActivitySummary`, `PiezometerExpectedResponseSummary`, `PiezometerObservedResponseSummary`, `PiezometerResidualUncertaintySummary`, distinct max-residual/max-z fields, evidence-scope fields, and `@model_validator` Layer A identifier/finite checks.
2. [__init__.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/schemas/__init__.py) — Re-exported new Stage 2.1 typed schemas.
3. [multi_pz_fingerprint.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/multi_pz_fingerprint.py) — Added `CONTRADICTORY_MULTI_PZ_RESPONSE` detection when `>= 2` valid piezometers exhibit positive exceedance alongside strong negative residuals (`z <= -2.5` and `R <= -0.10 m`).
4. [event_segmenter.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/event_segmenter.py) — Implemented `D-01`, `D-02`, `D-05`, and `D-06` fixes across `_detect_flow_transitions()`, `_update_peak_metrics()`, `process_step()`, and `finalize()`.
5. [exporter.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/evaluation/exporter.py) — Hardened `_validate_operational_report()`, `_validate_frame_sequences()`, `build_operational_event_report()`, `export_operational_event_json()`, `export_operational_event_markdown()`, and `export_operational_event_csv()` against `model_construct`, in-place mutations, and nested Layer A contamination.
6. [engine.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/simulation/engine.py) — Added `get_earliest_effective_command_time_days()`, updated `update_well_rate()` to schedule at `t_eff` (preserving emitted history), enforced `time_days > t_now` when step emitted in `schedule_future_well_events()`, and implemented `replace_future=False` append semantics.
7. [state.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/ui/state.py) — Exposed `get_earliest_effective_command_time_days()`, rejected explicit `is_on=True, rate_m3_per_day=0.0` and `is_on=False, rate > 0`, added `replace_future` passthrough to `apply_runtime_pumping_schedule()`, and aligned `_ui_pump_overrides` sync with `t >= applied_at_sim_time_days`.

### Test Files (`1` added, `1` updated for strict schema)
1. [test_stage2_defect_regression.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/tests/test_stage2_defect_regression.py) — Added `28` dedicated defect regression tests covering `D-01`–`D-06`.
2. [test_stage2_event_engine_and_controls.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/tests/test_stage2_event_engine_and_controls.py#L258) — Updated `w["well_id"]` to `w.well_id` on line `258` because `OperationalEventReport.registered_pump_activity` now enforces typed `RegisteredPumpActivitySummary` instead of `dict[str, object]` (`D-03`).

---

## 3. Root Cause, Pre/Post Behavior & Justification (`D-01`–`D-06`)

### `D-01` — Event Closure & Recovery Semantics (`HIGH`)
- **Root Cause:** `OperationalEventSegmenter.finalize()` emitted `EVENT_COMPLETED` for any open segment at `SIMULATION_END` and set `incomplete_recovery=True` for `ACTIVE_PUMPING`, `POSSIBLE_UNEXPLAINED_EXTRACTION`, and `AMBIGUOUS_RESPONSE`.
- **Pre-Correction:** `S13` emitted `EVT-aq_shallow_confined-0004 (EVENT_COMPLETED, SIMULATION_END, incomplete_recovery=True)` while `borewell_d` was still pumping, and `EVT-aq_deep_confined-0008 (EVENT_COMPLETED, SIMULATION_END, incomplete_recovery=True)`.
- **Post-Correction:** `finalize()` administratively closes open segments with `completion_status="SIMULATION_END"` and `resolution_status="TRUNCATED_AT_SIMULATION_END"` without emitting `EVENT_COMPLETED`; `recovery_status` is `"NOT_STARTED"` for `ACTIVE_PUMPING` (`incomplete_recovery=False`), `"UNRESOLVED_AT_SIMULATION_END"` for `RECOVERY` (`incomplete_recovery=True`), and `"NOT_APPLICABLE"` otherwise (`incomplete_recovery=False`). `finalize()` remains idempotent (`[]` on repeat calls).

### `D-02` — Noise-Resistant Pumping Transition Detection (`HIGH`)
- **Root Cause:** `_detect_flow_transitions()` latched `any_pumping_ever=True` and emitted `PUMPING_STARTED`/`PUMPING_STOPPED` on single-step Gaussian noise draws (`1.0–1.8 m³/d > rate_deadband_abs=0.5 m³/d`) in `S02`–`S10` (`zero_cutoff=1.0`) despite motor current `< 1.5 A`.
- **Pre-Correction:** `S02` emitted `3` starts, `2` stops, `2` recoveries; `S03` emitted `13` starts, `13` stops, `13` recoveries; `S05` emitted `20` starts, `19` stops, `3` recoveries; `S06` emitted `2` starts, `1` stop, `1` recovery.
- **Post-Correction Criteria:**
  - Startup requires: (a) electrical corroboration (`cur_valid and cur_on`) with `rate > deadband`, OR (b) high-confidence flow (`rate >= 10.0 m³/d`) when electrical is unavailable, OR (c) `low_flow_confirm_steps = 3` consecutive valid samples `> deadband` in flow-only mode (emitting explicit `UNCONFIRMED_LOW_FLOW` / `AMBIGUOUS_RESPONSE` while pending).
  - Flow `> deadband` with `cur_valid and not cur_on` never latches pumping and signals `FLOW_ELECTRICAL_CONFLICT` (`SENSOR_QUALITY_WARNING`).
  - Shutdown requires `not cur_on` (when current valid) or `rate == 0.0` or `shutdown_confirm_steps = 2`.
- **Post-Correction:** `S02`–`S10` match exact true preset start/stop counts (`S02: 1/0`, `S03: 1/1`, `S04: 2/0`, `S05: 3/2`, `S06: 1/0`, `S07: 2/2`, `S08: 1/0`, `S09: 1/0`, `S10: 1/0`) with zero false recoveries before real pumping while preserving legitimate `SENSOR_QUALITY_WARNING`s.

### `D-03` — Structural Operational Report Truth Isolation (`HIGH`)
- **Root Cause:** `OperationalEventReport.registered_pump_activity` was typed `list[dict[str, object]]`, and hydraulic summary dicts were untyped `dict[str, dict[str, float | None]]`; exporters did not re-validate `model_construct` or mutated instances.
- **Pre-Correction:** Manual `OperationalEventReport.model_validate` accepted `{"well_id": "SENTINEL_W", "gt_nested": {"x": "SENTINEL_VAL"}}`, JSON leaked `"SENTINEL_VAL"`, and Markdown raised `KeyError('start_rate_m3_per_day')`.
- **Post-Correction:** All nested report structures use `ConfigDict(extra="forbid")` submodels; exporters re-validate via `model_validate(model_dump(..., warnings=False))` and validate frame sequences against Layer A types. Note: free-text fields (`explanation`, `limitations`) rely on trusted Layer B–D provenance; keyword filtering alone is not claimed to prove arbitrary free text truth-free.

### `D-04` — Runtime Pumping Boundary Consistency (`MEDIUM`)
- **Root Cause:** `update_well_rate()` stamped `time_days = t_now` after step `t_now` telemetry had already been sampled, causing a 1-step Layer B flow lag and `12.0 m³` registered volume divergence vs preconfigured schedules; `set_well_pump_state(..., is_on=True, rate=0.0)` fell back to `150.0 m³/d`.
- **Pre-Correction:** `rv_diff = 12.0 m³`; `set_well_pump_state("borewell_a", True, 0.0)` returned `target_rate_m3_per_day = 150.0`.
- **Post-Correction:** `get_earliest_effective_command_time_days()` returns `0.0` before step 0 and `t_next = (step_index + 1) * dt` after step emission; runtime toggles match preconfigured schedules at identical effective transition times to `0.000e+00` in head, true volume, and registered volume (`abs <= 1e-12`). Explicit `is_on=True, rate=0.0` raises `ValueError`; omitted `rate=None` resumes `_last_nonzero_pump_rate`.

### `D-05` — Spatial Interpretation, Resolution & Peak Statistics (`MEDIUM`)
- **Root Cause:** Single-PZ anomalies on `>= 2` valid-PZ aquifers escalated to `POSSIBLE_UNEXPLAINED_EXTRACTION`; resolution to `ACTIVE_PUMPING` omitted `EVENT_COMPLETED`; `peak_z_score` mixed z-at-peak-residual with max-z semantics.
- **Pre-Correction:** `-0.6 m/d` drift on `pz_3` produced `POSSIBLE_UNEXPLAINED_EXTRACTION`; `S14` reported `peak_z_score=10.7439` while true max z was `10.9174`.
- **Post-Correction:** `CONTRADICTORY_MULTI_PZ_RESPONSE` added; uncorroborated single-PZ anomalies on `>= 2` valid-PZ aquifers route to `AMBIGUOUS_RESPONSE` (`LOW`) while `<= 1` valid PZ retains local `MODERATE` detection; resolution to either `BASELINE` or `ACTIVE_PUMPING` emits `EVENT_COMPLETED (RESOLVED_OBSERVATIONALLY)`; max-positive-residual and max-z samples are stored in separate, explicitly named fields (`max_positive_residual_m` / `z_score_at_max_residual` vs `max_z_score` / `residual_at_max_z_m`).

### `D-06` — Evidence Terminology & Scientific Confounding (`MEDIUM`)
- **Root Cause:** `evidence_level="HIGH"` on `T` mismatch (`75` vs `120 m²/d`) could be misread as extraction probability.
- **Post-Correction:** Added `hydraulic_discrepancy_strength`, `cause_attribution="UNDETERMINED"`, `evidence_scope_note`, and standardized 6-item `alternative_explanations` explicitly clarifying non-uniqueness.

---

## 4. Intentional Semantic Changes & Remaining Limitations

- **Intentional Semantic Changes:**
  - `S13` total events changed from `12` to `10` and `S14` from `11` to `9` because defective `SIMULATION_END` `EVENT_COMPLETED` records were removed (`D-01`).
  - `S14` `POSSIBLE_UNEXPLAINED_EXTRACTION` starts at `t = 0.6562 d` (after `AMBIGUOUS_RESPONSE` `0.6076–0.6562 d`) once `pz_1` corroborates `pz_3` (`D-05`).
  - `S02`–`S10` event counts no longer include false baseline pumping starts/stops/recoveries (`D-02`).
- **Remaining Scientific Limitations:** Hydraulic equifinality across sparse piezometers, idealized confined non-leaky Theis assumptions, multi-aquifer ML deferral (`DEFERRED_MULTI_AQUIFER`), and synthetic uncalibrated domain remain unchanged.

---

## 5. Gate Status

**`STAGE 2.1 CORRECTIONS COMPLETE — AWAITING INDEPENDENT RE-AUDIT`**

# AQUATRACE — Stage 2 Test, Regression & Evidence Capture Results

**Repository Commit:** `43a35e3feefab1de9382dbf26d37501e6675ed76` (`stage-2 mid`)  
**Scope:** Stage 2 completion, full regression, numerical reproduction (`S13`/`S14`), operational report leakage audit, controller/runtime verification, and frozen module integrity check.  
**Audit Note:** All test runs and verification scripts below were executed directly in this session; self-authored tests and local probes do **not** constitute an independent audit.

---

## 1. Verification Status Matrix

| Item | Classification | Outcome / Evidence |
| :--- | :--- | :--- |
| `compileall -q aquatrace` | **Tested** | Exit code `0` |
| Targeted Stage 2 suite (`test_stage2_event_engine_and_controls.py`) | **Tested** (self-authored tests) | `9 passed in 44.15s`, exit code `0` |
| Relevant existing suites (5 files) | **Tested** | `43 passed in 246.47s (0:04:06)`, exit code `0` |
| Full `pytest -v` regression suite | **Tested** | `58 passed in 311.08s (0:05:11)`, `0 failed`, `0 skipped`, `0 deselected`, exit code `0` |
| `S13` / `S14` event & metric reproduction | **Tested** | Verified directly from `S13_site_two_aquifer_baseline.json` and `S14_site_hidden_extraction.json` |
| Operational report leakage audit (JSON/MD/CSV + adversarial) | **Tested** | Zero Layer A leaks in generated reports; 1 schema-tightening finding documented (`registered_pump_activity`) |
| Controller & runtime behavior checks | **Tested** | Verified pump toggles, schedules, replacements, duplicate timestamps, multi-pump routing, reset, and all 5 cache-invalidation dimensions |
| Frozen module SHA-256 verification (8 files) | **Tested** | `git diff 70a338d..HEAD` empty; LF-normalized & git-blob SHA-256 match Stage 1 audit `8/8` |
| Independent Stage 2 audit | **Not Yet Verified** | Pending independent read-only audit |

---

## 2. `compileall` & Test Suite Execution

### 2.1 Bytecode Compilation
```powershell
.\.venv\Scripts\python.exe -m compileall -q aquatrace
```
- **Exit code:** `0`

### 2.2 Stage 2 Targeted Tests
```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_stage2_event_engine_and_controls.py -v
```
- **Exit code:** `0`
- **Result:** `9 passed in 44.15s` (`0 failed`, `0 skipped`, `0 deselected`).
- **Passed tests:**
  1. `test_01_02_03_05_startup_continuous_shutdown_recovery_and_completion`
  2. `test_04_intermittent_pumping_and_runtime_schedule`
  3. `test_06_07_simultaneous_pumping_and_independent_aquifer_isolation`
  4. `test_08_12_13_s14_persistent_hidden_drawdown_prevents_duplicates`
  5. `test_09_isolated_piezometer_sensor_anomaly_distinguished_from_aquifer_stress`
  6. `test_10_and_11_sensor_dropout_and_invalid_flow_telemetry`
  7. `test_15_operational_report_excludes_all_layer_a_truth_and_rejects_layer_a_inputs`
  8. `test_16_controller_cache_invalidation_on_aquifer_and_wl_config_changes`
  9. `test_stage2_causal_future_invariance_for_segmenter_and_multi_pz`

### 2.3 Relevant Existing Test Suites
```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_sensors_and_simulation.py tests/test_site_topology_and_stage1.py tests/test_uncertainty_and_detection.py tests/test_streamlit_ui.py tests/test_isolation_and_causality.py -v
```
- **Exit code:** `0`
- **Result:** `43 passed in 246.47s (0:04:06)` (`0 failed`, `0 skipped`, `0 deselected`).

### 2.4 Full Regression Suite
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
- **Exit code:** `0`
- **Result:** `58 passed in 311.08s (0:05:11)` (`0 failed`, `0 skipped`, `0 deselected`).

| Test File | Passed / Collected | Scope |
| :--- | :---: | :--- |
| [test_hydraulics.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/tests/test_hydraulics.py) | `6 / 6` | Theis analytical parity, superposition, gradients, unit conversions |
| [test_isolation_and_causality.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/tests/test_isolation_and_causality.py) | `3 / 3` | Layer A guards, operational 3D isolation, causal future invariance |
| [test_sensors_and_simulation.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/tests/test_sensors_and_simulation.py) | `4 / 4` | Flow integration, virtual sensor validity/faults, clock & `S01`–`S14` loader |
| [test_site_topology_and_stage1.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/tests/test_site_topology_and_stage1.py) | `8 / 8` | Two-aquifer isolation, strata/screens, opt-out well WL, `S01`–`S12` compat, `S14` parity |
| [test_stage2_event_engine_and_controls.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/tests/test_stage2_event_engine_and_controls.py) | `9 / 9` | Stage 2 event segmenter, multi-PZ assessor, runtime controls, reports, caching |
| [test_streamlit_ui.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/tests/test_streamlit_ui.py) | `4 / 4` | Headless `AppTest` passive rerun, stepping/reset, recovery UI, coarse timestep |
| [test_uncertainty_and_detection.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/tests/test_uncertainty_and_detection.py) | `24 / 24` | Uncertainty, causal baselines, `S01`–`S14` end-to-end safety, ML splits & controller |

---

## 3. `S13` and `S14` Numerical Observations

Executed directly against [S13_site_two_aquifer_baseline.json](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/scenarios/presets/S13_site_two_aquifer_baseline.json) and [S14_site_hidden_extraction.json](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/scenarios/presets/S14_site_hidden_extraction.json) via `DigitalTwinController.run_complete()`.

### 3.1 `S13` — Two-Aquifer Registered Baseline (`seed = 113`)
- **Simulation Steps:** `577` (`telemetry_frames = 577`, `dt = 0.003472 d`, `t_end = 2.0 d`)
- **ML Status:** `DEFERRED_MULTI_AQUIFER`
- **Operational Events:** `12` total (`7` non-milestone segments, `5` discrete milestones)

| Event ID | Aquifer | State | Window (`d`) | Steps | Affected / Unaffected PZs | Peak `R` (`m`) / Peak `z` / `sigma_R` (`m`) | Sensor Quality | Consistency | Completion Status |
| :--- | :--- | :--- | :--- | :---: | :--- | :---: | :--- | :--- | :--- |
| `EVT-aq_deep_confined-0001` | `aq_deep_confined` | `BASELINE` | `0.0000–0.1007` | `0–29` | `[]` / `pz_1, pz_3` | `+0.0110` / `+0.5133` / `0.0214` | `VALID` | `CONSISTENT_WITH_REGISTERED` | `CLOSED` |
| `EVT-aq_shallow_confined-0001` | `aq_shallow_confined` | `BASELINE` | `0.0000–0.2014` | `0–58` | `[]` / `pz_2` | `-0.0130` / `-0.5870` / `0.0221` | `VALID` | `CONSISTENT_WITH_REGISTERED` | `CLOSED` |
| `EVT-aq_deep_confined-0002` | `aq_deep_confined` | `PUMPING_STARTED` | `0.1007–0.1007` | `29–29` | `[]` / `[]` | `None` | `VALID` | `INSUFFICIENT_COVERAGE` | `MILESTONE` |
| `EVT-aq_deep_confined-0003` | `aq_deep_confined` | `ACTIVE_PUMPING` | `0.1007–1.2014` | `29–346` | `[]` / `pz_1, pz_3` | `+0.0450` / `+2.0858` / `0.0216` | `VALID` | `CONSISTENT_WITH_REGISTERED` | `CLOSED` |
| `EVT-aq_shallow_confined-0002` | `aq_shallow_confined` | `PUMPING_STARTED` | `0.2014–0.2014` | `58–58` | `[]` / `[]` | `None` | `VALID` | `INSUFFICIENT_COVERAGE` | `MILESTONE` |
| `EVT-aq_shallow_confined-0003` | `aq_shallow_confined` | `ACTIVE_PUMPING` | `0.2014–2.0000` | `58–576` | `[]` / `pz_2` | `+0.0215` / `+0.9198` / `0.0233` | `VALID` | `CONSISTENT_WITH_REGISTERED` | `SIMULATION_END` (`inc_rec=True`) |
| `EVT-aq_shallow_confined-0004` | `aq_shallow_confined` | `EVENT_COMPLETED` | `0.2014–2.0000` | `58–576` | `[]` / `pz_2` | `+0.0215` / `+0.9198` / `0.0233` | `VALID` | `CONSISTENT_WITH_REGISTERED` | `SIMULATION_END` (`inc_rec=True`) |
| `EVT-aq_deep_confined-0004` | `aq_deep_confined` | `PUMPING_STARTED` | `0.3507–0.3507` | `101–101` | `[]` / `[]` | `None` | `VALID` | `INSUFFICIENT_COVERAGE` | `MILESTONE` |
| `EVT-aq_deep_confined-0005` | `aq_deep_confined` | `PUMPING_STOPPED` | `1.2014–1.2014` | `346–346` | `[]` / `[]` | `None` | `VALID` | `INSUFFICIENT_COVERAGE` | `MILESTONE` |
| `EVT-aq_deep_confined-0006` | `aq_deep_confined` | `PUMPING_STOPPED` | `1.2014–1.2014` | `346–346` | `[]` / `[]` | `None` | `VALID` | `INSUFFICIENT_COVERAGE` | `MILESTONE` |
| `EVT-aq_deep_confined-0007` | `aq_deep_confined` | `RECOVERY` | `1.2014–2.0000` | `346–576` | `[]` / `pz_1, pz_3` | `-0.0312` / `-0.2844` / `0.1095` | `VALID` | `CONSISTENT_WITH_REGISTERED` | `SIMULATION_END` (`inc_rec=True`) |
| `EVT-aq_deep_confined-0008` | `aq_deep_confined` | `EVENT_COMPLETED` | `1.2014–2.0000` | `346–576` | `[]` / `pz_1, pz_3` | `-0.0312` / `-0.2844` / `0.1095` | `VALID` | `CONSISTENT_WITH_REGISTERED` | `SIMULATION_END` (`inc_rec=True`) |

- **S13 Final Step (`t = 2.0 d`) Piezometers & Fingerprints:**
  - `aq_deep_confined`: `CONSISTENT_WITH_REGISTERED`, `cos = 1.0`, `mean_R = 0.0018 m`, `max_R = 0.0026 m`, `max_z = 0.0930`; `pz_1` (`obs=41.827`, `exp=41.829622`, `R=+0.002622 m`, `sigma_R=0.028210 m`, `RECOVERING`/`ACTIVE_RECOVERY`), `pz_3` (`obs=41.829`, `exp=41.829964`, `R=+0.000964 m`, `sigma_R=0.028069 m`, `RECOVERING`/`ACTIVE_RECOVERY`).
  - `aq_shallow_confined`: `CONSISTENT_WITH_REGISTERED`, `cos = None`, `mean_R = 0.0022 m`, `max_R = 0.0022 m`, `max_z = 0.0324`; `pz_2` (`obs=45.825`, `exp=45.827177`, `R=+0.002177 m`, `sigma_R=0.067106 m`, `NORMAL`/`NOT_RECOVERING`).
- **False Positive Check:** Zero `POSSIBLE_UNEXPLAINED_EXTRACTION`, `AMBIGUOUS_RESPONSE`, or `SENSOR_QUALITY_WARNING` events emitted.

### 3.2 `S14` — Two-Aquifer Registered + Hidden Extraction (`seed = 114`)
- **Simulation Steps:** `577` (`telemetry_frames = 577`, `dt = 0.003472 d`, `t_end = 2.0 d`)
- **ML Status:** `DEFERRED_MULTI_AQUIFER`
- **Operational Events:** `11` total (`8` non-milestone segments, `3` discrete milestones)

| Event ID | Aquifer | State | Window (`d`) | Steps | Affected / Unaffected PZs | Peak `R` (`m`) / Peak `z` / `sigma_R` (`m`) | Sensor Quality | Consistency | Completion Status |
| :--- | :--- | :--- | :--- | :---: | :--- | :---: | :--- | :--- | :--- |
| `EVT-aq_deep_confined-0001` | `aq_deep_confined` | `BASELINE` | `0.0000–0.1007` | `0–29` | `[]` / `pz_1, pz_3` | `+0.0130` / `+0.6128` / `0.0212` | `VALID` | `CONSISTENT_WITH_REGISTERED` | `CLOSED` |
| `EVT-aq_shallow_confined-0001` | `aq_shallow_confined` | `BASELINE` | `0.0000–0.2014` | `0–58` | `[]` / `pz_2` | `-0.0130` / `-0.5772` / `0.0225` | `VALID` | `CONSISTENT_WITH_REGISTERED` | `CLOSED` |
| `EVT-aq_deep_confined-0002` | `aq_deep_confined` | `PUMPING_STARTED` | `0.1007–0.1007` | `29–29` | `[]` / `[]` | `None` | `VALID` | `INSUFFICIENT_COVERAGE` | `MILESTONE` |
| `EVT-aq_deep_confined-0003` | `aq_deep_confined` | `ACTIVE_PUMPING` | `0.1007–0.6076` | `29–175` | `pz_3` / `pz_1` | `+0.4224` / `+4.8985` / `0.0862` | `VALID` | `SINGLE_PZ_ISOLATED_ANOMALY` | `CLOSED` |
| `EVT-aq_shallow_confined-0002` | `aq_shallow_confined` | `PUMPING_STARTED` | `0.2014–0.2014` | `58–58` | `[]` / `[]` | `None` | `VALID` | `INSUFFICIENT_COVERAGE` | `MILESTONE` |
| `EVT-aq_shallow_confined-0003` | `aq_shallow_confined` | `ACTIVE_PUMPING` | `0.2014–2.0000` | `58–576` | `[]` / `pz_2` | `+0.0235` / `+1.0070` / `0.0233` | `VALID` | `CONSISTENT_WITH_REGISTERED` | `SIMULATION_END` (`inc_rec=True`) |
| `EVT-aq_shallow_confined-0004` | `aq_shallow_confined` | `EVENT_COMPLETED` | `0.2014–2.0000` | `58–576` | `[]` / `pz_2` | `+0.0235` / `+1.0070` / `0.0233` | `VALID` | `CONSISTENT_WITH_REGISTERED` | `SIMULATION_END` (`inc_rec=True`) |
| `EVT-aq_deep_confined-0004` | `aq_deep_confined` | `PUMPING_STARTED` | `0.3507–0.3507` | `101–101` | `[]` / `[]` | `None` | `VALID` | `INSUFFICIENT_COVERAGE` | `MILESTONE` |
| `EVT-aq_deep_confined-0005` | `aq_deep_confined` | `AMBIGUOUS_RESPONSE` | `0.6076–0.6215` | `175–179` | `pz_3` / `pz_1` | `+0.6303` / `+7.2448` / `0.0870` | `VALID` | `SINGLE_PZ_ISOLATED_ANOMALY` | `CLOSED` (`LOW`) |
| `EVT-aq_deep_confined-0006` | `aq_deep_confined` | `POSSIBLE_UNEXPLAINED_EXTRACTION` | `0.6215–2.0000` | `179–576` | `pz_3, pz_1` / `[]` | `+1.2707` / `+10.7439` / `0.1183` | `VALID` | `COHERENT_MULTI_PZ_EXCESS` | `SIMULATION_END` (`inc_rec=True`, `HIGH`) |
| `EVT-aq_deep_confined-0007` | `aq_deep_confined` | `EVENT_COMPLETED` | `0.6215–2.0000` | `179–576` | `pz_3, pz_1` / `[]` | `+1.2707` / `+10.7439` / `0.1183` | `VALID` | `COHERENT_MULTI_PZ_EXCESS` | `SIMULATION_END` (`inc_rec=True`, `HIGH`) |

- **First Affected Piezometer & Onset:**
  - `MultiPiezometerFingerprintAssessor`: **`pz_3`** first affected at step `174` (`t = 0.604167 d`, `SINGLE_PZ_ISOLATED_ANOMALY`); **`pz_1`** joins at step `189` (`t = 0.656250 d`, `COHERENT_MULTI_PZ_EXCESS`).
  - `HybridAnomalyDetector` (`POSSIBLE_UNEXPLAINED_DRAWDOWN`): **`pz_3`** at step `179` (`t = 0.621528 d`, `R = 0.662314 m`, `sigma_R = 0.087186 m`); **`pz_1`** at step `194` (`t = 0.673611 d`, `R = 0.402352 m`, `sigma_R = 0.121416 m`).
- **Unaffected Piezometers:** **`pz_2`** (`aq_shallow_confined`) remained `NORMAL` throughout (`R = +0.007472 m`, `sigma_R = 0.067011 m`, `z = +0.1115` at `t = 2.0 d`).
- **S14 Final Step (`t = 2.0 d`) Residuals & Fingerprints:**
  - `aq_deep_confined`: `COHERENT_MULTI_PZ_EXCESS`, `cos = 0.9909`, `mean_R = 1.0556 m`, `max_R = 1.2693 m`, `max_z = 10.7282`; `pz_1` (`obs=39.583`, `exp=40.425012`, `R=+0.842012 m`, `sigma_R=0.151030 m`, `z=+5.5751`), `pz_3` (`obs=39.480`, `exp=40.749266`, `R=+1.269266 m`, `sigma_R=0.118311 m`, `z=+10.7282`).
  - `aq_shallow_confined`: `CONSISTENT_WITH_REGISTERED`, `cos = None`, `mean_R = 0.0075 m`, `max_R = 0.0075 m`, `max_z = 0.1115`; `pz_2` (`obs=45.821`, `exp=45.828472`).
- **Hidden-Source Isolation in S14 Events:** Serializing all `11` event objects yielded `False` for `borewell_c`, `220`, `55.0`, `15.0`, `gt_`, `unmonitored`, `unregistered deep`, and `illegal extraction`.

---

## 4. Operational Report Leakage Audit

Tested generated reports (`JSON` 3,527 bytes, `Markdown` 2,112 bytes, `CSV` 1,487 bytes) on an adversarial scenario (`ADV_LEAK_AUDIT`) containing hidden well `secret_hidden_well_99` (`label="Secret Hidden Well Coordinate Leak Trap"`, coords `(77.77, -88.88)`, rate `333.33 m³/d`), injected drift `-0.25 m/d`, and `ground_truth_labels.expected_behavior="SECRET_GT_BEHAVIOR_TRAP"`:

| Audit Check | Result | Evidence |
| :--- | :---: | :--- |
| Generated JSON / Markdown / CSV token scan | **PASS (`0` leaks)** | None of `secret_hidden_well_99`, `secret hidden well`, `77.77`, `-88.88`, `333.33`, `secret_gt_behavior_trap`, `hidden_well_secret_x`, `gt_`, `true_heads`, `actual_well_rates`, `true_sensor_faults`, `injected`, `drift_per_day`, `-0.25`, `ground_truth_labels`, or `unmonitored` appeared in JSON, MD, or CSV exports. |
| Extra top-level `gt_*` fields on `OperationalEventSegment` & `OperationalEventReport` | **PASS (Rejected)** | `ValidationError` (`extra_forbidden`). |
| Unexpected nested objects in `expected_hydraulic_response` | **PASS (Rejected)** | `ValidationError` (`float_type`). |
| Nested `gt_*` inside `OperationalEventReport.registered_pump_activity` on manual `model_validate()` | **FINDING (Not Rejected)** | `registered_pump_activity` is typed `list[dict[str, object]]`, so manual `model_validate()` with `[{"well_id": "w1", "gt_nested": {"secret": 123}}]` is accepted. `build_operational_event_report()` itself only writes fixed observable keys. |
| Layer A / wrong-type rejection (`SimulationSession`, `SimulationConfig`, `GroundTruthSnapshot`, `HydraulicFieldSnapshot`) | **PASS (`24 / 24` `TypeError`)** | All 4 forbidden objects raised `TypeError` across `export_operational_event_json`, `export_operational_event_markdown`, `export_operational_event_csv`, `build_operational_event_report`, `MultiPiezometerFingerprintAssessor`, and `OperationalEventSegmenter`. |
| Layer E separation | **PASS** | `compute_post_hoc_evaluation()` and `evaluate_detection_run()` remain strictly separate from `OperationalEventReport` and operational exporters. |

---

## 5. Controller and Runtime Behavior Verification

| Runtime / Controller Check | Result | Observed Evidence |
| :--- | :---: | :--- |
| Pump ON/OFF state changes (`set_well_pump_state`) | **PASS** | `borewell_a` toggled ON (`180.0 m³/d`) at `t=0.10 d` without advancing clock; telemetry at `t=0.20 d` reflected `latest_measured_flow_m3_per_day = 180.0`. |
| Future schedule insertion (`apply_runtime_pumping_schedule`) | **PASS** | Inserted `[0.35 d: 210.0, 0.70 d: 0.0]` preserving past `0.10 d` event (`3` entries). |
| Replacement of future schedules & past-time guard | **PASS** | `replace_future=True` replaced `>= 0.35 d` entries; `replace_future=False` raised `ValueError`; past timestamp `0.05 d < t_now (0.20 d)` raised `ValueError`. |
| Duplicate-timestamp boundary | **PASS** | Duplicate `0.30 d` schedule entries (`150.0`, `240.0`) deduplicated to last (`240.0`); `OperationalEventSegmenter.process_step()` returned identical snapshot at duplicate timestamp without creating duplicate state. |
| Simultaneous pumps & independent aquifer routing | **PASS** | `borewell_a` + `borewell_b` in `aq_deep_confined` and `borewell_d` in `aq_shallow_confined` stepped cleanly in parallel independent `ACTIVE_PUMPING` states. |
| Event finalization (`run_complete` -> `finalize`) | **PASS** | Both aquifers emitted `EVENT_COMPLETED` (`deep_events=6`, `shallow_events=4`) cleanly. |
| Reset stale-state check (`ctrl.reset()`) | **PASS** | Cleared `telemetry_frames`, `event_snapshots`, and `get_operational_events()` (`len == 0`); stepping resumed in `BASELINE`. |
| Cache invalidation (`_context_signature`) | **PASS** | Verified signature changes and ML cache invalidation across all 5 dimensions: `solved_aquifers`, `geological_strata`, well `aquifer_layer_id`, screen depths, and `water_level_monitored`. |
| Multi-aquifer ML deferral | **PASS** | Two-aquifer `S13` yielded `ml_status == "DEFERRED_MULTI_AQUIFER"`, `anomaly_models is None`, `detector.anomaly_models is None`, `detector.fingerprint_engine is None`. |

---

## 6. Frozen Module SHA-256 Verification

Verified all 8 protected modules against the Stage 1 audit hashes in [stage1_independent_audit.md](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/reports/stage1_independent_audit.md) and `git diff 70a338d..HEAD`:

| Protected Module | LF-Normalized & Git-Blob SHA-256 | Matches Stage 1 Audit | On-Disk Raw SHA-256 (Windows CRLF Checkout) | `git diff 70a338d..HEAD` |
| :--- | :--- | :---: | :--- | :--- |
| [theis.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/hydraulics/theis.py) | `cb406da524e455a8f867d88d6045b624e58cc38e0db96a0296ed2beff90125ce` | **Yes** | `973efdf3b689fd822ffb29fb60e3ee2d93fa4c961d077a2924e5412900789674` | Empty |
| [superposition.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/hydraulics/superposition.py) | `3b7c3f21c3decbfaff535264573e1ac494af93103d87d083ddd955a2292d322a` | **Yes** | `d4a49a4648864fa4e2954a8ff813fe80b00241183c522cf655afd17e5ba45817` | Empty |
| [field.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/hydraulics/field.py) | `e8ad8c6277bdc90d8d197253ddaaa6b8f302e50ae747a4f263add79c1b90c063` | **Yes** | `b0138b05608af1b93ab8fa8022cf6ca0f5fff4280082afbc16901a92d9019ba3` | Empty |
| [units.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/hydraulics/units.py) | `7b2d743cff54fd186723ace86d5cdf8cb7649feb74b380cc1b8b26aa1145da33` | **Yes** | `e75a2a44e04e488b678b67c0b548c299068fd9cb03afa5f2af2b52ed23f9cae6` | Empty |
| [uncertainty.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/uncertainty.py) | `63060edd75ebc169559db806bee917d36b8b13acd6d863698f257358a6d71184` | **Yes** | `46291a7cc7a29c7f0087fbf46f6f374cc0abe1535c19db89db47c56fe98a89c9` | Empty |
| [base.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/sensors/base.py) | `31d67ecaddd2c3ad1476a4bf8babf76caa1fabae542610e85ba52e7313e84bbd` | **Yes** | `4617b3d33558c185ccbc05cafcdf43bc5ff991dccf74ae39a1900f93956c6287` | Empty |
| [clock.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/simulation/clock.py) | `56dbb60d46d1af9500c1d791040090b658451d4e52deb87496516decebc23675` | **Yes** | `27ab77f9ca09d53126f93e242a4ca5f47b8c533bc573f89c290243e6f0ce6755` | Empty |
| [integrator.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/simulation/integrator.py) | `ee6110eff8edd216945f0daca280a1d93ba5342654f75a48b6141755fd77a089` | **Yes** | `670cc2078bb86406fd3900fa4d33cc4016bb125ecf796e610b2e89c9f184b7a4` | Empty |

---

## 7. Unresolved Limitations & Open Items

1. **No Independent Stage 2 Audit Yet:** All checks here were executed during Stage 2 completion; independent read-only audit has not yet been performed.
2. **Schema Tightening Opportunity:** `OperationalEventReport.registered_pump_activity` uses `list[dict[str, object]]`, allowing arbitrary keys on direct `model_validate()` calls (mitigated in practice by `build_operational_event_report()`).
3. **Stage 3 UI Pending:** Stage 3 visual Control Room integration (`app.py`, `aquatrace/ui/`) is intentionally out of scope for Stage 2.

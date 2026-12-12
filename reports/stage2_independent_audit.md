# AQUATRACE — Stage 2 Independent Read-Only Audit Report

**Overall Verdict:** **`REJECT STAGE 2`**  
**Audit Mode:** Strictly Read-Only (zero edits to source, tests, presets, configs, datasets, model artifacts, UI, dependencies, or prior reports; only `reports/stage2_independent_audit.md` created; bytecode and pytest caches redirected outside repository)  
**Repository Commit Audited:** `43a35e3feefab1de9382dbf26d37501e6675ed76` (`stage-2 mid`)  
**Basis:** Direct source inspection + independent Python probes (`audit_probe_1.py`, `audit_probe_2.py`, `audit_probe_3.py` outside repo) + independent `compileall` and full `pytest` execution.

---

## 1. Executive Verdict — **`REJECT STAGE 2`**

Stage 2 implements substantial, well-structured causal foundations across multi-piezometer fingerprinting, per-aquifer event segmentation, runtime pumping controls, controller context-signature invalidation, multi-aquifer ML deferral (`DEFERRED_MULTI_AQUIFER`), and operational reporting—and passes all `58` existing tests. However, independent read-only probing uncovered **three `HIGH`-severity defects** that directly compromise event closure/recovery semantics (`D-01`), event segmentation correctness on legacy presets `S02`–`S10` (`D-02`), and structural operational-report truth isolation (`D-03`), alongside **three `MEDIUM`-severity defects** (`D-04`–`D-06`):

| Audit Section | Verdict | Key Finding |
| :--- | :--- | :--- |
| 2. Repository Integrity | **PASS** | `100` pre-audit files unchanged (`changed=[]`); `8/8` protected modules match Stage 1 LF/git-blob SHA-256 (`git diff 70a338d..HEAD` empty). |
| 3. Independent `compileall` & `pytest` | **PASS** | `compileall` exit `0`; `pytest -v` **`58 passed in 290.20s (0:04:50)`**, `0` failed, `0` skipped, `0` deselected, exit `0`. |
| 4. Event State-Machine & Transition Matrix | **FAIL** | State transitions work cleanly on zero-noise/S13/S14 inputs, but `S02`–`S10` emit false `PUMPING_STARTED`/`PUMPING_STOPPED`/`SENSOR_QUALITY_WARNING`/`RECOVERY` cycles from quiescent Gaussian chatter (`D-02`), plus single-PZ drift escalation & asymmetric closure (`D-05`). |
| 5. Event Closure & Recovery Semantics | **FAIL** | `finalize()` emits `EVENT_COMPLETED` (`"Completed ACTIVE_PUMPING..."` / `"Completed POSSIBLE_UNEXPLAINED_EXTRACTION..."`) with `incomplete_recovery=True` at `SIMULATION_END` even when pumping or unexplained extraction is still active and recovery never started (`D-01`). |
| 6. Multi-Piezometer Fingerprint Audit | **PASS WITH LIMITATIONS** | Sign convention (`H_exp - H_obs`), uncertainty normalization, aquifer routing, invalid-channel exclusion, and 6-class spatial consistency verified across Cases `7A`–`7J`; single-PZ drift (`7E`) is isolated in `MultiPiezometerFingerprintAssessor` (`SINGLE_PZ_ISOLATED_ANOMALY`), though segmenter still escalates it (`D-05`). |
| 7. Evidence-Level Scientific Assessment | **PASS WITH LIMITATIONS** | `evidence_level` (`HIGH`/`MODERATE`/`LOW`/`INSUFFICIENT`) is a deterministic rule tier, not a calibrated probability; `T` mismatch (`75` vs `120 m²/d`) triggers `POSSIBLE_UNEXPLAINED_EXTRACTION` + `COHERENT_MULTI_PZ_EXCESS` + `HIGH`, though `alternative_explanations` lists `T/S` mismatch (`D-06`). |
| 8. Adversarial Ground-Truth Leakage Audit | **FAIL** | Live controller + `build_operational_event_report()` path leaks `0` tokens and enforces paired Layer A invariance, **but** `OperationalEventReport.registered_pump_activity` (`list[dict[str, object]]`) accepts nested `gt_*` dicts/lists on `model_validate()` and serializes them via `export_operational_event_json()`, while `export_operational_event_markdown()` raises `KeyError` on partial dicts (`D-03`). |
| 9. Runtime Pump Controls Audit | **PASS WITH LIMITATIONS** | Exact hydraulic parity (`0.000e+00` head & true volume diff) when scheduled before step; `t_now` post-step toggles lag 1 step in Layer B flow/integrated volume (`12.0 m³` diff vs preconfigured), and `is_on=True, rate=0.0` silently falls back to `150.0 m³/d` (`D-04`). |
| 10. Controller Lifecycle & Cache Audit | **PASS** | Context signature invalidates across all tested dimensions (`solved_aquifers`, `strata`, `aquifer_layer_id`, screen depths, `water_level_monitored`, `T`, sensor sampling, geometry, `dt`); `reset()` clears all histories/schedules; passive getters are idempotent; `S02 -> S13` cleanly sets `DEFERRED_MULTI_AQUIFER`. |
| 11. `S13` / `S14` Numerical Reproduction | **PASS WITH LIMITATIONS** | All `S13` (`577` steps, `12` events) and `S14` (`577` steps, `11` events, `pz_3` onset `0.621528 d`, `pz_1` `0.673611 d`, `peak_R=+1.2707 m`, `peak_z=+10.7439`) values reproduced; however `S13` `aq_shallow` and `S14` `aq_deep` exhibit `D-01` `EVENT_COMPLETED` truncation wording, and `S14` `peak_z=10.7439` reflects z at peak residual (`step 575`) rather than max z (`10.9174` at `step 362`). |
| 12. Legacy `S01`–`S12` Regression | **FAIL** | Point-level hydraulics, residuals, detection `Recall`/`FPR`, and single-PZ `IsolationForest` match Stage 1 frozen values, **but** `S02`–`S10` operational event histories suffer severe false segmentation (`D-02`: up to `37` segments on `S05`, `28` on `S03`). |
| 13. Test Coverage Audit | **PASS WITH LIMITATIONS** | `test_stage2_event_engine_and_controls.py` passes `9/9` but uses zero-noise configs in Tests 1–7 and omits `S02`–`S10` event checks, nested `registered_pump_activity` leakage, `SIMULATION_END` `incomplete_recovery` semantics, and schedule/reset edge cases (`D-06`). |
| 16. Stage 3 Readiness | **FAIL** | Stage 3 must NOT begin until `D-01`, `D-02`, and `D-03` are fixed and independently re-audited. |

---

## 2. Repository Integrity Evidence — **`PASS`**

- **Git Commit:** `43a35e3feefab1de9382dbf26d37501e6675ed76` (`stage-2 mid`, parent `70a338d phase-1 old version`).
- **Pre-Audit `git status --short`:** `?? reports/stage2_implementation_report.md`, `?? reports/stage2_test_results.md`.
- **Stage 2 Added Files (`3` code/test + `2` Stage 2 reports):** [multi_pz_fingerprint.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/multi_pz_fingerprint.py), [event_segmenter.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/event_segmenter.py), [test_stage2_event_engine_and_controls.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/tests/test_stage2_event_engine_and_controls.py), [stage2_implementation_report.md](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/reports/stage2_implementation_report.md), [stage2_test_results.md](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/reports/stage2_test_results.md).
- **Stage 2 Modified Files (`7`):** [detection.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/schemas/detection.py), [schemas/__init__.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/schemas/__init__.py), [detection/__init__.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/__init__.py), [exporter.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/evaluation/exporter.py), [evaluation/__init__.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/evaluation/__init__.py), [engine.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/simulation/engine.py), [state.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/ui/state.py).
- **Pre- vs Post-Audit Repository Snapshot (`100` files: `98` tracked + `2` pre-existing untracked):**
  - Before writing this audit report: `changed = []`, `removed = []`, `added = []`.
  - After writing [stage2_independent_audit.md](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/reports/stage2_independent_audit.md): `changed = []`, `removed = []`, `added = ['reports/stage2_independent_audit.md']`.
- **Protected Modules Integrity (`8 / 8` Verified):** On Windows (`core.autocrlf=true`), working-tree raw bytes use CRLF, so raw on-disk SHA-256 differs from LF hashes; **LF-normalized SHA-256 and `git cat-file -p HEAD:<file>` blob SHA-256 match [stage1_independent_audit.md](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/reports/stage1_independent_audit.md) identically for all 8 files**, and `git diff 70a338d..HEAD` is empty:

| Protected Module | Raw On-Disk SHA-256 (CRLF Checkout) | LF-Normalized & Git-Blob SHA-256 | Matches Stage 1 LF Hash |
| :--- | :--- | :--- | :---: |
| [theis.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/hydraulics/theis.py) | `973efdf3b689fd822ffb29fb60e3ee2d93fa4c961d077a2924e5412900789674` | `cb406da524e455a8f867d88d6045b624e58cc38e0db96a0296ed2beff90125ce` | **Yes** |
| [superposition.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/hydraulics/superposition.py) | `d4a49a4648864fa4e2954a8ff813fe80b00241183c522cf655afd17e5ba45817` | `3b7c3f21c3decbfaff535264573e1ac494af93103d87d083ddd955a2292d322a` | **Yes** |
| [field.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/hydraulics/field.py) | `b0138b05608af1b93ab8fa8022cf6ca0f5fff4280082afbc16901a92d9019ba3` | `e8ad8c6277bdc90d8d197253ddaaa6b8f302e50ae747a4f263add79c1b90c063` | **Yes** |
| [units.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/hydraulics/units.py) | `e75a2a44e04e488b678b67c0b548c299068fd9cb03afa5f2af2b52ed23f9cae6` | `7b2d743cff54fd186723ace86d5cdf8cb7649feb74b380cc1b8b26aa1145da33` | **Yes** |
| [uncertainty.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/uncertainty.py) | `46291a7cc7a29c7f0087fbf46f6f374cc0abe1535c19db89db47c56fe98a89c9` | `63060edd75ebc169559db806bee917d36b8b13acd6d863698f257358a6d71184` | **Yes** |
| [base.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/sensors/base.py) | `4617b3d33558c185ccbc05cafcdf43bc5ff991dccf74ae39a1900f93956c6287` | `31d67ecaddd2c3ad1476a4bf8babf76caa1fabae542610e85ba52e7313e84bbd` | **Yes** |
| [clock.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/simulation/clock.py) | `27ab77f9ca09d53126f93e242a4ca5f47b8c533bc573f89c290243e6f0ce6755` | `56dbb60d46d1af9500c1d791040090b658451d4e52deb87496516decebc23675` | **Yes** |
| [integrator.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/simulation/integrator.py) | `670cc2078bb86406fd3900fa4d33cc4016bb125ecf796e610b2e89c9f184b7a4` | `ee6110eff8edd216945f0daca280a1d93ba5342654f75a48b6141755fd77a089` | **Yes** |

---

## 3. Independently Executed Test Results — **`PASS`**

- **Environment:** Python `3.14.0`, `pytest-9.2.0`, `pluggy-1.7.0`, `anyio-4.16.0` (`.venv\Scripts\python.exe` on `win32`).
- **`compileall` (bytecode redirected via `PYTHONPYCACHEPREFIX` outside repo):**
  ```powershell
  $env:PYTHONDONTWRITEBYTECODE="1"; $env:PYTHONPYCACHEPREFIX="<scratch>\pycache"
  .\.venv\Scripts\python.exe -m compileall -q aquatrace tests
  ```
  - **Exit code:** `0`
- **Full `pytest` (bytecode disabled via `-B`, cache redirected via `-o cache_dir=...` outside repo):**
  ```powershell
  .\.venv\Scripts\python.exe -B -m pytest -v -o cache_dir="<scratch>\pytest_cache"
  ```
  - **Exit code:** `0`
  - **Counts:** **`58 passed`**, `0 failed`, `0 skipped`, `0 deselected` in **`290.20s (0:04:50)`**.

---

## 4. Event State-Machine & Transition Matrix — **`FAIL`**

Inspected [event_segmenter.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/event_segmenter.py) (`620` lines) and executed independent probes `A`–`P`.

### 4.1 Independent Transition Matrix (All 9 `SegmentedEventState` Values)

| Previous State | Resulting State | Triggering Condition & Persistence | Timestamp & Closure Semantics |
| :--- | :--- | :--- | :--- |
| `(init)` | `BASELINE` | `all_flows_zero` (`latched_rates <= 0.5`), no faults, no ambiguity, no anomaly (`step 0`). | Opens `EVT-<aq>-0001` (`ACTIVE`) at `t = 0.0`. |
| `(any)` / `ACTIVE_PUMPING` | `PUMPING_STARTED` (`MILESTONE`) | Valid flow step `prev == 0` (or `None`) → `rate > 0.5 m³/d`. | Zero-duration milestone (`start=end=t`, `is_active=False`, `completion_status="MILESTONE"`). Does not close parent `ACTIVE_PUMPING` on 2nd pump start. |
| `BASELINE` / `RECOVERY` | `ACTIVE_PUMPING` | `active_wells` non-empty, no fault/ambiguity/unexplained stress. | Closes `BASELINE` (`CLOSED`) or `RECOVERY` (`INTERRUPTED`, `incomplete_recovery=True`); opens `ACTIVE_PUMPING` at `t`. |
| `ACTIVE_PUMPING` | `PUMPING_STOPPED` (`MILESTONE`) | Valid flow step `prev > 0` → `rate <= 0.5 m³/d`. | Zero-duration milestone; sets `partial_aquifer_shutdown=True` if another well in the aquifer remains `> 0`. |
| `ACTIVE_PUMPING` | `RECOVERY` | `all_flows_zero`, `any_pumping_ever=True`, `any_recovering` (`ACTIVE_RECOVERY`/`DISTURBED_RECOVERY`), `not all_recovered`. | Closes `ACTIVE_PUMPING` (`CLOSED`); opens `RECOVERY` at cessation step `t`. |
| `RECOVERY` | `EVENT_COMPLETED` → `BASELINE` | `all_recovered=True` (`>= 1` `RECOVERED`, others `RECOVERED`/`NOT_RECOVERING`, `all_flows_zero`) for `>= 1` step. | Closes `RECOVERY` (`RECOVERED`, `incomplete_recovery=False`); emits `EVENT_COMPLETED` (`RECOVERED`), opens `BASELINE` at `t`. |
| `BASELINE` / `ACTIVE_PUMPING` / `RECOVERY` | `AMBIGUOUS_RESPONSE` | `not any_unexplained` and (`max_z >= 1.8` or (`any_ml_or_stat` and `max_z >= 1.2`)) for `ambiguity_persistence_steps = 3` consecutive steps. | Closes prior segment (`CLOSED`); opens `AMBIGUOUS_RESPONSE` at 3rd consecutive step `t`. (Drops immediately with zero release hysteresis if `max_z < 1.8`.) |
| `(any non-outage)` | `POSSIBLE_UNEXPLAINED_EXTRACTION` | `any_unexplained=True` (any PZ in aquifer has `DetectionState` in `{POSSIBLE_UNEXPLAINED_DRAWDOWN, RECOVERY_DEVIATION}`) and not (`flow_missing` or `all_pz_unavail`). | Closes prior segment (`CLOSED`); opens `POSSIBLE_UNEXPLAINED_EXTRACTION`; updated in place on sustained steps (no duplicates). |
| `(any)` | `SENSOR_QUALITY_WARNING` | `flow_missing` (`ChannelStatus.MISSING` or `UNAVAILABLE_MISSING_FLOW`/`FLOW_GAP`), `all_pz_unavail`, OR (`not any_unexplained` and (`any_explicit_sensor_fault` or `flow_conflict`)). | Closes prior segment (`CLOSED`); opens `SENSOR_QUALITY_WARNING`. Restores back to `ACTIVE_PUMPING`/`RECOVERY`/`POSSIBLE_UNEXPLAINED_EXTRACTION`/`BASELINE` when quality returns. |
| `POSSIBLE_UNEXPLAINED_EXTRACTION` / `SENSOR_QUALITY_WARNING` / `AMBIGUOUS_RESPONSE` / `RECOVERY` | `EVENT_COMPLETED` → `BASELINE` | Transition **strictly to `BASELINE`** (`next_state == BASELINE` on lines `492–509`). | Emits `EVENT_COMPLETED` (`CLOSED`/`INTERRUPTED`). **Note:** Transitioning to `ACTIVE_PUMPING` does *not* emit `EVENT_COMPLETED` (`D-05`). |
| `(any active_segment)` | `EVENT_COMPLETED` (via `finalize()`) | `finalize()` called at simulation end (`!clock.has_next()`). | Closes open segment under `SIMULATION_END`; emits `EVENT_COMPLETED` (`D-01`). Subsequent `finalize()` calls return `[]`. |

### 4.2 Independent Probe Outcomes (`A`–`P`)

- **Probes `A`–`H`, `J`, `K`, `L1`, `L2`, `M`, `N`, `O`, `P` (Zero-Noise Synthetic):** Passed structurally: unique monotonic IDs (`EVT-<aq>-0001..`), persistent anomalies merged into 1 `POSSIBLE_UNEXPLAINED_EXTRACTION` segment (`H`, `J`), two separated episodes produced two distinct segments (`J`: `0.350–1.350 d` and `2.650–4.500 d`), single-PZ dropout during `2`-PZ excess kept `POSSIBLE_UNEXPLAINED_EXTRACTION` (`L1`), all-PZ dropout switched to `SENSOR_QUALITY_WARNING` and restored cleanly (`L2`), missing baseline emitted `SENSOR_QUALITY_WARNING` (`N`), repeated `finalize()` returned `[]` (`O`), and `reset()` + `load_new_config()` cleared all prior event state (`P`).
- **Observed Failures / Deficiencies:**
  1. **Quiescent Noise False Transitions (`D-02`):** On `S02`–`S10` (`noise_std=0.5`, `zero_cutoff=1.0`), quiescent zero-flow Gaussian spikes (`1.0–1.8 m³/d > rate_deadband_abs=0.5`) trigger false `PUMPING_STARTED` → `SENSOR_QUALITY_WARNING` (`FLOW_ELECTRICAL_CONFLICT`) → `PUMPING_STOPPED` → `RECOVERY` loops during baseline.
  2. **Asymmetric Closure (`I1` vs `I2`, `D-05`):** Temporary unexplained drawdown resolving to `BASELINE` (`I1`) emits `EVENT_COMPLETED`, whereas resolving to `ACTIVE_PUMPING` (`I2`) does not.
  3. **Single-PZ Drift Escalation (`7E`, `D-05`):** Single-PZ gradual drift (`-0.6 m/d`) escalates to `POSSIBLE_UNEXPLAINED_EXTRACTION` instead of staying `AMBIGUOUS_RESPONSE`.

---

## 5. Event Closure and Recovery Audit — **`FAIL`**

Tested all 6 simulation termination conditions directly against `finalize()` (`event_segmenter.py:588-608`):

| Termination Scenario | Observed Closed Segment | Observed `EVENT_COMPLETED` Record | Audit Assessment |
| :--- | :--- | :--- | :--- |
| **1. Registered pump still active (`C1`, `S13 aq_shallow`)** | `ACTIVE_PUMPING` (`SIMULATION_END`, `incomplete_recovery=True`) | `EVENT_COMPLETED` (`SIMULATION_END`, `incomplete_recovery=True`, `"Completed ACTIVE_PUMPING event ... Incomplete recovery at closure."`) | **FAIL (`D-01`):** Recovery never started; pumping did not stop; calling it `EVENT_COMPLETED` with `incomplete_recovery=True` is factually false. |
| **2. Recovery ongoing (`D`, `S13 aq_deep`)** | `RECOVERY` (`SIMULATION_END`, `incomplete_recovery=True`) | `EVENT_COMPLETED` (`SIMULATION_END`, `incomplete_recovery=True`, `"Completed RECOVERY event ... Incomplete recovery at closure."`) | **FAIL (`D-01`):** `incomplete_recovery=True` is accurate, but `event_state=EVENT_COMPLETED` conflates simulation-end truncation with recovery completion. |
| **3. Recovery completed (`A/B/C`)** | `RECOVERY` (`RECOVERED`, `inc_rec=False`), then `BASELINE` (`SIMULATION_END`, `inc_rec=False`) | `EVENT_COMPLETED` (`RECOVERED`) + trailing `EVENT_COMPLETED` (`SIMULATION_END` for `BASELINE`) | **PASS WITH LIMITATIONS:** Recovery closure is accurate (`RECOVERED`); emitting `EVENT_COMPLETED` for `BASELINE` at `SIMULATION_END` is unnecessary noise. |
| **4. Unexplained extraction active (`H`, `S14 aq_deep`)** | `POSSIBLE_UNEXPLAINED_EXTRACTION` (`SIMULATION_END`, `incomplete_recovery=True`) | `EVENT_COMPLETED` (`SIMULATION_END`, `incomplete_recovery=True`, `"Completed POSSIBLE_UNEXPLAINED_EXTRACTION event ... Incomplete recovery at closure."`) | **FAIL (`D-01`):** Suspected extraction has NOT ceased and recovery has NOT begun; `EVENT_COMPLETED` + `incomplete_recovery=True` misleads operators. |
| **5. Sensor data unavailable (`C5`)** | `SENSOR_QUALITY_WARNING` (`SIMULATION_END`, `incomplete_recovery=False`) | `EVENT_COMPLETED` (`SIMULATION_END`, `incomplete_recovery=False`, `"Completed SENSOR_QUALITY_WARNING event ..."`) | **FAIL (`D-01`):** Outage remained unresolved at simulation end, yet marked `EVENT_COMPLETED`. |
| **6. Ambiguous response unresolved (`C6B`)** | `AMBIGUOUS_RESPONSE` (`SIMULATION_END`, `incomplete_recovery=True`) | `EVENT_COMPLETED` (`SIMULATION_END`, `incomplete_recovery=True`, `"Completed AMBIGUOUS_RESPONSE event ... Incomplete recovery at closure."`) | **FAIL (`D-01`):** Ambiguity remained unresolved and recovery never occurred, yet marked `EVENT_COMPLETED` with `incomplete_recovery=True`. |

---

## 6. Multi-Piezometer Fingerprint Audit — **`PASS WITH LIMITATIONS`**

Inspected [multi_pz_fingerprint.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/multi_pz_fingerprint.py) (`241` lines):
- **Sign & Normalization:** `phys_z = r_head / max(1e-6, sigma_r)` (`r_head = expected_head_m - observed_head_m`); compliance ratio `obs_dd / max(0.10, exp_dd)` when `exp_dd > 0.05`; cosine similarity computed only when `>= 2` valid piezometers have vector norms `> 0.05`.
- **Independent Cases `7A`–`7J`:**
  - `7A` (consistent): `CONSISTENT_WITH_REGISTERED`, `aff=[]`, `unaff=['pz_1', 'pz_3']`, `cos=1.0`.
  - `7B` (one PZ large positive): `SINGLE_PZ_ISOLATED_ANOMALY`, `aff=['pz_3']`, `unaff=['pz_1']`, `cos=0.9247`.
  - `7C` (two PZ coherent positive): `COHERENT_MULTI_PZ_EXCESS`, `aff=['pz_1', 'pz_3']`, `cos=0.9751`.
  - `7D` (contradictory `pz_1=-0.8 m` vs `pz_3=+1.0 m`): `SINGLE_PZ_ISOLATED_ANOMALY`, `aff=['pz_3']`, `unaff=['pz_1']`, `cos=0.5427`.
  - `7D2` (uniform positive shift `+0.51`, `+0.53 m`): `SPATIALLY_UNIFORM_OFFSET` (`spread=0.02 <= sig_floor=0.075`).
  - `7E` (real sim `pz_3` drift `-0.6 m/d`): `MultiPiezometerFingerprintAssessor` outputs `SINGLE_PZ_ISOLATED_ANOMALY` (does not misclassify as coherent multi-PZ extraction); limitation is in downstream `OperationalEventSegmenter` (`D-05`).
  - `7F` (1 PZ dropout during normal): `FAULT_DOMINATED`, `unaff=['pz_1']`, `fault=['pz_3']`, `cos=None`.
  - `7G` (only 1 valid PZ left, exceeding): `SINGLE_PZ_ISOLATED_ANOMALY`, `aff=['pz_3']`, `fault=['pz_1']`, `cos=None`.
  - `7H` (shallow `pz_2` isolated): `CONSISTENT_WITH_REGISTERED` across all deep-aquifer perturbations.
  - `7I` (all baselines `UNAVAILABLE_BASELINE`): `FAULT_DOMINATED`, `valid=[]`, `fault=['pz_1', 'pz_3']`.
  - `7J` (registered pump start/stop during unexplained extraction): `POSSIBLE_UNEXPLAINED_EXTRACTION` stays intact while `PUMPING_STARTED`/`PUMPING_STOPPED` milestones log cleanly.

---

## 7. Evidence-Level Scientific Assessment — **`PASS WITH LIMITATIONS`**

- **Nature of `evidence_level` (`event_segmenter.py:458-466`):** Strictly a **deterministic 4-tier rule** (`INSUFFICIENT` for `SENSOR_QUALITY_WARNING`, `HIGH` for `POSSIBLE_UNEXPLAINED_EXTRACTION` + `COHERENT_MULTI_PZ_EXCESS`, `LOW` for `AMBIGUOUS_RESPONSE`, `MODERATE` for everything else). It is **not** a calibrated statistical probability of unauthorized extraction.
- **Confounding Probes (Independent Truth vs Prior Context):**
  - `T` mismatch (`75` true vs `120 m²/d` prior): `POSSIBLE_UNEXPLAINED_EXTRACTION`, `COHERENT_MULTI_PZ_EXCESS`, **`evidence_level = HIGH`**, `peak_z = 4.9976`.
  - `S` mismatch (`5e-5` true vs `2e-4` prior): `POSSIBLE_UNEXPLAINED_EXTRACTION`, `SINGLE_PZ_ISOLATED_ANOMALY`, `MODERATE`, `peak_z = 2.8023`.
  - `H0` error (`-0.4 m`) & Coherent PZ bias (`-0.4 m`): `POSSIBLE_UNEXPLAINED_EXTRACTION`, `SPATIALLY_UNIFORM_OFFSET`, `MODERATE`, `peak_z = 6.5723`.
  - Flow sensor bias (`-60 m³/d`): `AMBIGUOUS_RESPONSE` (`COHERENT_MULTI_PZ_EXCESS`) → `POSSIBLE_UNEXPLAINED_EXTRACTION` (`SPATIALLY_UNIFORM_OFFSET`, `MODERATE`, `peak_z = 4.8663`).
  - Unmodeled linear decline (`-0.5 m/d`): `POSSIBLE_UNEXPLAINED_EXTRACTION`, `SPATIALLY_UNIFORM_OFFSET`, `MODERATE`, `peak_z = 9.8580`.
- **Communication of Uncertainty:** Reports and segments always attach `limitations` (equifinality & idealized confined Theis disclaimer) and `alternative_explanations` (listing unobserved extraction, regional trend, `T/S` mismatch, and unflagged drift). Still, `evidence_level = "HIGH"` on `T` mismatch (`D-06`) shows why UI/reports must label this strictly as *multi-piezometer corroboration tier*, never probability of illegal extraction.

---

## 8. Ground-Truth Leakage Audit — **`FAIL`**

Inspected [detection.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/schemas/detection.py), [exporter.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/evaluation/exporter.py), and executed sentinel probes (`SENTINEL_HIDDEN_WELL_XYZ987`, `SENTINEL_RATE_918273`, `SENTINEL_COORD_445566`, `SENTINEL_GT_LABEL_112233`, `SENTINEL_FAULT_778899`, `gt_secret_nested_key`):

| Path / Enforcement Layer | Mechanism & Scope | Observed Result |
| :--- | :--- | :--- |
| **Structural Schema Rejection** | `ConfigDict(extra="forbid")` on `OperationalEventSegment`, `OperationalEventReport`, and typed `dict[str, dict[str, float | None]]` hydraulic dicts. | **Partial:** Top-level extra `gt_*` rejected (`extra_forbidden`); nested dict in `expected_hydraulic_response` rejected (`float_type`); **HOWEVER `registered_pump_activity: list[dict[str, object]]` ACCEPTED nested `gt_*` dict & nested list (`D-03`).** |
| **Runtime Type Rejection** | `_reject_layer_a()` in `exporter.py`, `MultiPiezometerFingerprintAssessor`, `OperationalEventSegmenter`. | **PASS (`24/24`):** `SimulationSession`, `SimulationConfig`, `GroundTruthSnapshot`, `HydraulicFieldSnapshot` all raise `TypeError` (`csv` checks `context`, not `segment`/frames). |
| **Trusted Builder Sanitization** | `DigitalTwinController` → `build_operational_event_report()` | **PASS:** Generates `0` sentinel/Layer A leaks across JSON, Markdown, and CSV. |
| **Exporter-Level Enforcement** | `export_operational_event_json()`, `_markdown()`, `_csv()` | **FAIL (`D-03`):** `export_operational_event_json()` serializes contaminated `registered_pump_activity` dicts/lists (`gt_secret_nested_key`, sentinels) verbatim; `export_operational_event_markdown()` raises `KeyError: 'start_rate_m3_per_day'` on partial `registered_pump_activity` dicts and serializes `well_id`/`explanation`/`classification` without sanitization; `export_operational_event_csv()` serializes `segment.event_id` verbatim. |
| **Paired Layer A Invariance** | Two identical configs with altered idle hidden well ID (`SENTINEL_HIDDEN_WELL_XYZ987`), coords `(99.123, -88.456)`, `name`, `description`, `ground_truth_labels`. | **PASS:** `events_identical=True`, `mpz_identical=True`. |

---

## 9. Runtime Pump Control Audit — **`PASS WITH LIMITATIONS`**

Inspected [engine.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/simulation/engine.py#L89-L159) and [state.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/ui/state.py#L276-L392):
- **Parity vs Preconfigured Schedule:**
  - Scheduling **strictly before** target step (`time_days > t_now`): `max_head_diff = 0.000e+00`, `max_reg_vol_diff = 0.000e+00`.
  - Applying at exact post-step `t_now` (`t=0.10 d`, `t=0.30 d`): `max_head_diff = 0.000e+00`, `max_true_vol_diff = 0.000e+00`, **but `max_reg_vol_diff = 12.0 m³` (`D-04`)** because step `t_now` was already sampled at the previous rate before the toggle mutated `schedule[t_now]`.
- **Guards & Boundary Checks:** Negative (`-10.0`), `NaN`, `inf`, unknown well, hidden `borewell_c` on operational API, monitored `borewell_a` on sandbox API, past timestamps (`0.05 < 0.15`), and `replace_future=False` with existing future events all raised `ValueError`. Out-of-order + duplicate timestamps (`0.30 d` twice) sorted and deduplicated cleanly (last wins). Repeated `update_well_rate` at exact `t_now=0.10 d` cleanly replaced `0.10` (`t_now - 1e-12` boundary works). Sub-step rapid ON/OFF/ON (`0.11, 0.12, 0.13 d` inside `dt=0.05 d`) preserved exact analytical true volume (`8.000000 m³` vs trapezoidal sampled `7.5 m³`). Hidden sandbox controls never appeared in `get_registered_pump_states()`.
- **Quirk (`D-04`):** `set_well_pump_state("borewell_a", is_on=True, rate_m3_per_day=0.0)` silently ignores `0.0` and substitutes `_last_nonzero_pump_rate` (`150.0 m³/d`).

---

## 10. Controller Lifecycle and Cache Audit — **`PASS`**

- **Context Signature Invalidation:** Verified signature change + `ml_status="UNINITIALIZED"` + `anomaly_models is None` across `solved_aquifers`, `geological_strata`, well `aquifer_layer_id`, screen depths, `water_level_monitored`, `transmissivity_m2_per_day`, `flow_sensor.sampling_interval_days`, `well.x_m`, and `timestep_days`.
- **Multi-Aquifer ML Deferral:** Transitioning from trained single-aquifer `S02` (`READY`) to two-aquifer `S13` yielded `ml_status="DEFERRED_MULTI_AQUIFER"`, `anomaly_models=None`, `detector.anomaly_models=None`, `detector.fingerprint_engine=None`.
- **Reset & Rerun Idempotency:** `ctrl.reset()` restored `clock_t=0.0`, `active_sched_len=0`, and cleared `telemetry_frames`, `recovery_frames`, `multi_pz_frames`, `detection_frames`, `operational_field_cache`, and `event_segmenter` (`events=0`). Repeated passive calls (`get_registered_pump_states`, `get_operational_events`, `get_3d_field`) did not advance time or alter event counts.

---

## 11. `S13` and `S14` Numerical Reproduction — **`PASS WITH LIMITATIONS`**

- **`S13` (`577` steps, `t_end = 2.0 d`, `ml_status = DEFERRED_MULTI_AQUIFER`):**
  - `12` total event records (`7` non-milestone segments, `5` milestones). Zero `POSSIBLE_UNEXPLAINED_EXTRACTION`, `AMBIGUOUS_RESPONSE`, or `SENSOR_QUALITY_WARNING` events.
  - Final step: `aq_deep_confined` `CONSISTENT_WITH_REGISTERED` (`cos=1.0`, `pz_1` `R=+0.002622 m`, `sigma_R=0.028210 m`; `pz_3` `R=+0.000964 m`, `sigma_R=0.028069 m`); `aq_shallow_confined` `CONSISTENT_WITH_REGISTERED` (`pz_2` `R=+0.002177 m`, `sigma_R=0.067106 m`).
  - Limitation (`D-01`): `EVT-aq_shallow_confined-0004` (`EVENT_COMPLETED`) closes `ACTIVE_PUMPING` with `incomplete_recovery=True` while `borewell_d` is still pumping.
- **`S14` (`577` steps, `t_end = 2.0 d`, `ml_status = DEFERRED_MULTI_AQUIFER`):**
  - `11` total event records (`8` non-milestone segments, `3` milestones).
  - First detector onset: `pz_3` at step `179` (`t = 0.621528 d`, `R=+0.662314 m`, `sigma_R=0.087186 m`), `pz_1` at step `194` (`t = 0.673611 d`, `R=+0.402352 m`, `sigma_R=0.121416 m`).
  - One persistent deep-aquifer `POSSIBLE_UNEXPLAINED_EXTRACTION` segment (`0.621528–2.000000 d`, `COHERENT_MULTI_PZ_EXCESS`, `evidence_level=HIGH`, `affected=['pz_3', 'pz_1']`, `unaffected=[]`). Shallow `pz_2` remained `NORMAL` (`R=+0.007472 m`, `z=+0.1115`).
  - **Peak Consistency Check:** Segment stores `peak_residual_m=1.2707`, `uncertainty_at_peak_m=0.1183`, `peak_z_score=10.7439`, all consistently from `pz_3` at `peak_step=575` (`t=1.996528 d`: `R=1.270676`, `sigma=0.118270`, `z=10.743855`). Note that the maximum `z` across the entire segment was `10.9174` (`pz_3`, `step 362`, `R=1.167071`), so `peak_z_score` denotes *z at peak residual* (`D-05`).
  - Zero hidden-source identifiers/coordinates/rates appeared in operational events or reports.

---

## 12. Legacy `S01`–`S12` Regression — **`FAIL`**

All `12` legacy presets ran to completion with `READY` single-aquifer `IsolationForest` models and matched Stage 1 end-step residuals, `Recall`, `FPR`, fault steps (`S10`: `198`), and insufficient-evidence steps (`S11`: `86`)—e.g. `S06` (`R=+1.2692 m`, `sig=0.0862 m`, `Rec=0.9851`, `FPR=0.0`, `onset=0.621528 d`).

**Critical Regression in Operational Event Segmentation (`D-02`):** Scenarios `S02`–`S10` emitted spurious `PUMPING_STARTED` (`1.0–1.8 m³/d`), `SENSOR_QUALITY_WARNING` (`FLOW_ELECTRICAL_CONFLICT`), `PUMPING_STOPPED`, and `RECOVERY` segments during zero-flow baseline periods (`S02`: `7` segments, `S03`: `28` segments, `S05`: `37` segments, `S06`: `7` segments including spurious pre-pumping `SENSOR_QUALITY_WARNING` and `RECOVERY` at `t=0.0660–0.1007 d`).

---

## 13. Requirement-to-Test Traceability Matrix

| Stage 2 Requirement | Existing Test Coverage (`test_stage2_event_engine_and_controls.py`) | Independent Audit Gap / Finding |
| :--- | :--- | :--- |
| Startup/continuous/shutdown/recovery (`A`–`C`) | `test_01_02_03_05_...` (zero-noise synthetic) | Does not test noisy baseline chatter (`D-02`) or `incomplete_recovery` on `SIMULATION_END` (`D-01`). |
| Intermittent pumping & runtime schedules (`E`, `Sec 10`) | `test_04_intermittent_pumping_and_runtime_schedule` | Misses `INTERRUPTED` recovery assertion, `RATE_STEP_CHANGE`, `past_time`/`NaN`/`duplicate` guards, and `t_now` flow lag (`D-04`). |
| Simultaneous pumps & aquifer isolation (`F`, `G`, `Sec 14`) | `test_06_07_simultaneous_pumping_and_independent_aquifer_isolation` | Only asserts shallow `BASELINE` prior to `borewell_d`; does not verify bit-identical deep outputs. |
| `S13`/`S14` persistent anomaly & non-duplication | `test_08_12_13_s14_persistent_hidden_drawdown_prevents_duplicates` | Misses `S13` false-warning check, `S14` `EVENT_COMPLETED` `incomplete_recovery` check (`D-01`), and `S02`–`S10` event checks (`D-02`). |
| Isolated sensor fault vs aquifer stress (`7E`, `7D`, `K`–`M`) | `test_09_isolated_piezometer_sensor_anomaly...`, `test_10_and_11...` | Only tests frozen WL & dropout; misses single-PZ drift (`D-05`), contradictory residuals, restoration (`M`), and missing baseline (`N`). |
| Operational report truth isolation (`Sec 8`) | `test_15_operational_report_excludes_all_layer_a_truth...` | Tests only trusted builder denylist; misses adversarial `registered_pump_activity` nested `gt_*` bypass (`D-03`) and paired invariance. |
| Controller cache invalidation & multi-PZ ML deferral (`Sec 10`) | `test_16_controller_cache_invalidation_...` | Covers `water_level_monitored`, `S13`, `T`, hidden control; misses `geological_strata`, `aquifer_layer_id`, screen depths, and `reset()`. |
| Causal future-data invariance (`Sec 14`) | `test_stage2_causal_future_invariance_...` | Strong direct test; independently re-verified via simulation schedule perturbation. |

---

## 14. Defect Register

| Defect ID | Severity | File & Line References | Reproduction / Actual Behavior | Expected Behavior | Scientific / Operational Impact | Recommended Minimal Correction |
| :--- | :---: | :--- | :--- | :--- | :--- | :--- |
| **`D-01`** | **HIGH** | [event_segmenter.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/event_segmenter.py#L588-L608), [detection.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/schemas/detection.py#L231) | `finalize()` closes active `ACTIVE_PUMPING` (`S13 aq_shallow`), `POSSIBLE_UNEXPLAINED_EXTRACTION` (`S14 aq_deep`), `AMBIGUOUS_RESPONSE`, and `SENSOR_QUALITY_WARNING` at simulation end by emitting `EVENT_COMPLETED` with `"Completed <STATE> event ..."` and setting `incomplete_recovery=True` even when recovery never began. | Administrative truncation at simulation end must not be labeled `EVENT_COMPLETED`, and `incomplete_recovery=True` must apply only when recovery started (`RECOVERY`) or remained unresolved post-pumping. | Misleads operators/auditors into believing active pumping stopped, anomalies resolved, or recovery failed when simulation merely reached `duration_days`. | Replace `SIMULATION_END` `EVENT_COMPLETED` emission with a truncation marker or keep closed segment status `SIMULATION_END` (`ongoing_at_sim_end=True`); restrict `incomplete_recovery=True` to `RECOVERY`. |
| **`D-02`** | **HIGH** | [event_segmenter.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/event_segmenter.py#L66), [L173-L249](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/event_segmenter.py#L173-L249) | On `S02`–`S10` (`noise_std=0.5`, `zero_cutoff=1.0`), quiescent zero-flow Gaussian spikes (`1.0–1.8 m³/d > 0.5`) latch `any_pumping_ever=True`, emitting spurious `PUMPING_STARTED`, `SENSOR_QUALITY_WARNING` (`FLOW_ELECTRICAL_CONFLICT`), `PUMPING_STOPPED`, and `RECOVERY` segments (`37` segs in `S05`, `28` in `S03`). | Single-step flow noise spikes accompanied by `flow_electrical_conflict_detected` (or `< 2–3` step persistence) must not latch `any_pumping_ever=True` or emit `PUMPING_STARTED`/`RECOVERY`. | Corrupts operational event timelines across `9` of `12` legacy presets before registered pumping even begins. | Gate flow startup/shutdown latching on multi-step persistence or absence of single-step `flow_electrical_conflict_detected` near deadband. |
| **`D-03`** | **HIGH** | [detection.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/schemas/detection.py#L380), [exporter.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/evaluation/exporter.py#L164-L260) | `OperationalEventReport.registered_pump_activity` (`list[dict[str, object]]`) accepts nested `gt_*` dicts/lists on `model_validate()`, which `export_operational_event_json()` serializes verbatim; `export_operational_event_markdown()` raises `KeyError` on partial dicts; `export_operational_event_csv()` lacks `_reject_layer_a` on `segment`/frames and exports unvalidated `event_id`. | `registered_pump_activity` must use a strict `extra="forbid"` Pydantic model; exporters must handle/reject invalid or `gt_*`-contaminated structures defensively. | Structural truth-isolation bypass if an `OperationalEventReport` is manually assembled or deserialized with Layer A keys; crash hazard in Markdown exporter. | Replace `list[dict[str, object]]` with a typed `RegisteredPumpActivitySummary` (`extra="forbid"`), use safe `.get()` in Markdown, and guard `segment`/frames in CSV exporter. |
| **`D-04`** | **MEDIUM** | [engine.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/simulation/engine.py#L89-L159), [state.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/ui/state.py#L276-L335) | Calling `set_well_pump_state()` or `apply_runtime_pumping_schedule()` at post-step `t_now` stamps `time_days=t_now` after step `t_now` telemetry was already sampled, causing `12.0 m³` cumulative registered volume lag vs preconfigured schedule (`0.0` lag if scheduled before `t_now`). Also `is_on=True, rate=0.0` falls back to `150.0 m³/d`. | Document or align post-step runtime toggle effective timestamp (`t_now + dt`) and reject `is_on=True` with `rate=0.0`. | Minor registered volume divergence on mid-step runtime toggles and surprising fallback on `rate=0.0` with `is_on=True`. | Reject `rate == 0.0` when `is_on=True`, and document/offset `update_well_rate` to next interval cleanly. |
| **`D-05`** | **MEDIUM** | [event_segmenter.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/event_segmenter.py#L356-L359), [L492-L509](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/event_segmenter.py#L492-L509), [L562-L568](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/event_segmenter.py#L562-L568) | (a) Single-PZ drift (`7E`) escalates to `POSSIBLE_UNEXPLAINED_EXTRACTION` instead of `AMBIGUOUS_RESPONSE` (`operational_event_segmentation_spec.md` §2); (b) closing anomaly to `ACTIVE_PUMPING` omits `EVENT_COMPLETED`; (c) `peak_z_score` (`10.7439` in `S14`) tracks z at peak residual rather than max z (`10.9174`). | Align single-PZ escalation with spec, emit symmetric completion records, and distinguish `z_at_peak_residual` vs `max_z_score`. | Single-PZ sensor drift produces extraction alerts; inconsistent closure records; potential ambiguity in `peak_z_score`. | Clarify `peak_z_score` semantics, emit closure consistently, and decide/align single-PZ multi-PZ policy. |
| **`D-06`** | **MEDIUM** | [event_segmenter.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/detection/event_segmenter.py#L458-L466), [test_stage2_event_engine_and_controls.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/tests/test_stage2_event_engine_and_controls.py) | `evidence_level="HIGH"` is triggered deterministically by `T` mismatch (`75` vs `120 m²/d`); Stage 2 tests use zero-noise baselines in Tests 1–7 and miss `D-01`–`D-05` coverage. | Clarify `evidence_level` as deterministic corroboration tier and add noisy-preset & adversarial report tests. | Risk of misinterpreting deterministic rule tier as probability; regressions in `S02`–`S10` went untested. | Document `evidence_level` as corroboration tier and expand test suite after `D-01`–`D-05` fixes. |

---

## 15. Remaining Scientific Limitations

1. **Hydraulic Equifinality:** Sparse piezometer networks cannot uniquely invert unknown well locations or hidden extraction rates; coherent multi-piezometer excess drawdown remains physically indistinguishable from `T`/`S` prior errors (`8_T_mismatch`) or regional stress changes.
2. **Idealized Confined Non-Leaky Theis Model:** Assumes infinite homogeneous confined aquifers with zero vertical aquitard leakage (`Hantush–Jacob`) and no unconfined drainage (`Neuman`).
3. **Multi-Aquifer ML Deferral:** `IsolationForest` and `FingerprintEngine` remain safely disabled (`DEFERRED_MULTI_AQUIFER`) whenever `len(solved_aquifers) > 1`.
4. **Synthetic Uncalibrated Domain:** All telemetry, electrical conflict checks, and uncertainty priors remain synthetic and do not represent calibrated field groundwater monitoring.

---

## 16. Stage 3 Readiness Decision

**Decision:** **`REJECT STAGE 2` — DO NOT BEGIN STAGE 3.**  
Stage 2 has strong architectural foundations and `58/58` passing tests, but **remediation and independent re-audit of `D-01`, `D-02`, and `D-03` (and resolution/documentation of `D-04`–`D-06`) are mandatory before authorizing Stage 3.**

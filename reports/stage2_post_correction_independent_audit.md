# AQUATRACE — Stage 2.2 Independent Post-Correction Audit Report

**Overall Verdict:** **`ACCEPT STAGE 2 WITH DOCUMENTED LIMITATIONS — READY FOR STAGE 3`**  
**Audit Mode:** Strictly Read-Only (zero edits to source, tests, presets, configs, existing reports, UI, or dependencies; only `reports/stage2_post_correction_independent_audit.md` created; temporary probes, bytecode, and pytest caches redirected outside repository)  
**Basis:** Direct source & diff inspection + independent Python probes (`stage22_probe_d01_d02_d03.py`, `stage22_probe_d04_d05_d06_s13_s14_s3.py`) + independent `compileall` and full `86`-test `pytest` execution.

---

## 1. Executive Verdict

**`ACCEPT STAGE 2 WITH DOCUMENTED LIMITATIONS — READY FOR STAGE 3`**

All six defects (`D-01`–`D-06`) identified in [stage2_independent_audit.md](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/reports/stage2_independent_audit.md) are **`FIX VERIFIED`**. No critical or high-severity operational defects remain unresolved. Stage 2 backend contracts, event segmentation, runtime pump controls, multi-piezometer fingerprinting, operational reporting, and controller APIs are ready for Stage 3 UI development within the documented scientific scope limitations.

---

## 2. Repository Integrity

- **Commit:** `43a35e3feefab1de9382dbf26d37501e6675ed76` (`stage-2 mid`) + Stage 2.1 working-tree corrections.
- **Scope Verification:** `git diff --stat HEAD` shows `8` modified files (`aquatrace/detection/event_segmenter.py`, `aquatrace/detection/multi_pz_fingerprint.py`, `aquatrace/evaluation/exporter.py`, `aquatrace/schemas/__init__.py`, `aquatrace/schemas/detection.py`, `aquatrace/simulation/engine.py`, `aquatrace/ui/state.py`, and `tests/test_stage2_event_engine_and_controls.py` line `258`: `w["well_id"]` → `w.well_id` for strict `RegisteredPumpActivitySummary` attribute access without weakening the assertion).
- **Presets & Untouched Modules:** `git diff HEAD -- aquatrace/scenarios/presets/` is empty (`S01`–`S14` unchanged).
- **Pre- vs Post-Audit Hashes (`104` pre-audit files):** `changed = []`, `removed = []`, `added = ['reports/stage2_post_correction_independent_audit.md']`.

---

## 3. `D-01` through `D-06` Independent Verification Matrix

| Defect | Original Severity | Audit Verdict | Independent Verification Summary |
| :--- | :---: | :--- | :--- |
| **`D-01`** | **HIGH** | **`FIX VERIFIED`** | `0` false `EVENT_COMPLETED` at `SIMULATION_END` across all 7 termination cases; `TRUNCATED_AT_SIMULATION_END` and `recovery_status` (`NOT_STARTED`, `UNRESOLVED_AT_SIMULATION_END`, `NOT_APPLICABLE`) verified; `incomplete_recovery=True` only when recovery started; `finalize()` idempotent; observational resolution wording explicitly non-attributing. |
| **`D-02`** | **HIGH** | **`FIX VERIFIED`** | `0` false pumping/recovery transitions across `8` quiescent seeds (`101..505, 777, 888, 999`); `S02`–`S10` match true preset start/stop counts (`S02: 1/0`, `S03: 1/1`, `S04: 2/0`, `S05: 3/2`, `S06: 1/0`, `S07: 2/2`, `S08: 1/0`, `S09: 1/0`, `S10: 1/0`) while preserving legitimate `SENSOR_QUALITY_WARNING`s. |
| **`D-03`** | **HIGH** | **`FIX VERIFIED`** | Strict `extra="forbid"` nested models + unconditional exporter re-validation reject `model_copy(update=...)`, incomplete `model_construct()`, mutated instances, nested `gt_*`, and contaminated frame sequences (`ValidationError`/`ValueError`/`TypeError`); paired invariance `True`; trusted builder free-text provenance `0` leaks. |
| **`D-04`** | **MEDIUM** | **`FIX VERIFIED`** | `get_earliest_effective_command_time_days()` verified; `0.000e+00` parity in head, true volume, registered volume, and expected head vs equivalent preconfigured schedules; explicit `is_on=True, rate=0.0` and final-step commands raise `ValueError`. |
| **`D-05`** | **MEDIUM** | **`FIX VERIFIED`** | Isolated `-0.6 m/d` drift and `CONTRADICTORY_MULTI_PZ_RESPONSE` route to `AMBIGUOUS_RESPONSE`; `1` valid PZ retains `MODERATE` local detection; observational resolution during pumping emits `RESOLVED_OBSERVATIONALLY` + resumes `ACTIVE_PUMPING`; `S14` max residual (`step 575`, `1.2707 m`, `z=10.7439`) and max `z` (`step 362`, `10.9174`, `r=1.1671 m`) independently verified from raw frames. |
| **`D-06`** | **MEDIUM** | **`FIX VERIFIED`** | `hydraulic_discrepancy_strength`, `cause_attribution="UNDETERMINED"`, `evidence_scope_note`, and 6+ `alternative_explanations` verified across all `7` confounding probes (`T`, `S`, `H0`, flow bias, isolated/coherent PZ bias, hidden extraction). |

---

## 4. Original Defect Reproduction & Corrected Behavior

- **`D-01`:** Previously `S13` emitted `EVENT_COMPLETED` (`SIMULATION_END`, `incomplete_recovery=True`) for active `borewell_d` and `RECOVERY`. Now `1_active_pumping` closes as `(ACTIVE_PUMPING, comp=SIMULATION_END, res=TRUNCATED_AT_SIMULATION_END, rec=NOT_STARTED, inc_rec=False)` and `2_ongoing_recovery` closes as `(RECOVERY, comp=SIMULATION_END, res=TRUNCATED_AT_SIMULATION_END, rec=UNRESOLVED_AT_SIMULATION_END, inc_rec=True)` with `ec_at_sim_end=False`.
- **`D-02`:** Previously `S03`/`S05` emitted `13`/`20` false pumping starts. Now only confirmed startups/shutdowns emit milestones.
- **`D-03`:** Previously `registered_pump_activity` accepted `gt_nested` dicts and Markdown raised `KeyError`. Now rejected structurally and at export time.
- **`D-04`:** Previously `t_now` toggles lagged `12.0 m³` in registered volume and `rate=0.0` fell back to `150.0 m³/d`. Now `0.000e+00` parity and `ValueError` on `is_on=True, rate=0.0`.
- **`D-05`:** Previously `-0.6 m/d` drift triggered `POSSIBLE_UNEXPLAINED_EXTRACTION` and `peak_z_score=10.7439` hid `10.9174`. Now separated and routed cleanly.
- **`D-06`:** Previously `HIGH` lacked explicit non-attribution scope metadata. Now `cause_attribution="UNDETERMINED"` and `evidence_scope_note` are mandatory.

---

## 5. Adversarial Truth-Isolation Results

- `model_copy(update={"report_id": "REP-gt_sentinel_999"})` rejected by both JSON and Markdown exporters (`ValueError`).
- Incomplete `OperationalEventReport.model_construct(report_id="R1", event_id="E1")` rejected by both JSON and Markdown exporters (`ValidationError`).
- Contaminated frame sequences (`GroundTruthSnapshot`, `HydraulicFieldSnapshot`, `"bad"` str) rejected by `export_operational_event_csv()` (`TypeError`).
- Trusted builder free-text provenance probe (`SENTINEL_FREE_TEXT_WELL_77`, `SENTINEL_FREE_TEXT_LABEL_88`, `SENTINEL_GT_FREE_TEXT_99`) produced `0` leaks across JSON, Markdown, and CSV.
- *Scope Note:* Free-text fields rely on trusted Layer B–D provenance rather than claiming arbitrary free text is provably truth-free via keyword filtering alone.

---

## 6. Noise-Resistance & Transition-Confirmation Results

- `8` quiescent seeds (`101..505, 777, 888, 999`) on `S02` noise (`noise_std=0.5`, `zero_cutoff=1.0`): `0` false pumping/recovery events.
- Rapid intermittent pumping (`[0.10, 0.25, 0.45, 0.65 d]`): `starts=[0.1, 0.45]`, `stops=[0.25, 0.65]`.
- Stale/frozen WL during active pumping: `['BASELINE', 'ACTIVE_PUMPING', 'SENSOR_QUALITY_WARNING']` (no false unexplained extraction).

---

## 7. Runtime Hydraulic and Volume Parity

- Independent Probe B (`RT` vs `PRE` across `borewell_a` startup at `0.15 d`, shutdown at `0.35 d`, and `borewell_d` startup at `0.35 d`):
  - `max_head = 0.000e+00 m`
  - `max_true_vol = 0.000e+00 m³`
  - `max_reg_vol = 0.000e+00 m³`
  - `max_exp_head = 0.000e+00 m`
- Command at final simulation step rejected with `ValueError: Simulation clock has completed; no future simulation steps remain.`

---

## 8. `S13` and `S14` Numerical Reproduction

- **`S13` (`577` steps, `ml_status = DEFERRED_MULTI_AQUIFER`, `10` events):**
  - `aq_deep_confined`: `BASELINE (0.0000–0.1007)` → `PUMPING_STARTED (0.1007)` → `ACTIVE_PUMPING (0.1007–1.2014)` → `PUMPING_STARTED (0.3507)` → `PUMPING_STOPPED x2 (1.2014)` → `RECOVERY (1.2014–2.0000, comp=SIMULATION_END, res=TRUNCATED_AT_SIMULATION_END, rec=UNRESOLVED_AT_SIMULATION_END, inc=True)`.
  - `aq_shallow_confined`: `BASELINE (0.0000–0.2014)` → `PUMPING_STARTED (0.2014)` → `ACTIVE_PUMPING (0.2014–2.0000, comp=SIMULATION_END, res=TRUNCATED_AT_SIMULATION_END, rec=NOT_STARTED, inc=False)`.
  - Zero false unexplained-extraction events and zero false `EVENT_COMPLETED` milestones.
- **`S14` (`577` steps, `ml_status = DEFERRED_MULTI_AQUIFER`, `9` events):**
  - `aq_deep_confined`: `ACTIVE_PUMPING` → `AMBIGUOUS_RESPONSE (0.6076–0.6562 d)` (while only `pz_3` exceeded; detector onset `0.621528 d`) → single `POSSIBLE_UNEXPLAINED_EXTRACTION (0.6562–2.0000 d, comp=SIMULATION_END, res=TRUNCATED_AT_SIMULATION_END, rec=NOT_APPLICABLE, inc=False)` once `pz_1` corroborated (detector onset `0.673611 d`).
  - Raw frame verification: `max_R` at `(step=575, t=1.996528 d, pz_3, R=1.270676 m, sigma=0.118270 m, z=10.743855)` matches segment `(1.2707, z_at_r=10.7439)`; `max_Z` at `(step=362, t=1.256944 d, pz_3, R=1.167071 m, sigma=0.106900 m, z=10.917376)` matches segment `(10.9174, r_at_z=1.1671)`.
  - Shallow `pz_2` unaffected; zero hidden-source truth in operational reports.

---

## 9. `S01`–`S12` Regression

All `12` legacy presets passed `test_all_twelve_scenarios_end_to_end_safety[S01..S12]` and `test_d02_legacy_s02_to_s10_exact_confirmed_transitions[S02..S10]`, preserving Stage 1 hydraulics, residual sign, `IsolationForest` single-aquifer compatibility, and registered volumes while eliminating `D-02` baseline pumping chatter.

---

## 10. Causality and Aquifer Isolation

Verified in `test_stage2_event_engine_and_controls.py`, `test_site_topology_and_stage1.py`, `test_isolation_and_causality.py`, and independent Probe B: future-data invariance, shallow/deep hydraulic/baseline/recovery/event isolation, controller cache invalidation & reset cleanup, passive getter idempotency, and repeated `finalize()` idempotency all pass.

---

## 11. Scientific Confounding and Evidence Interpretation

Confirmed across all `7` confounding probes (`T`, `S`, `H0`, flow bias, isolated/coherent PZ bias, hidden extraction) that `cause_attribution="UNDETERMINED"`, `evidence_scope_note` explicitly disclaims probability/attribution, and `>= 6` alternative physical explanations are attached.

---

## 12. Independent `pytest` and `compileall` Results

- **`compileall` (bytecode redirected outside repo via `PYTHONPYCACHEPREFIX`):**
  `.\.venv\Scripts\python.exe -m compileall -q aquatrace tests` → **`COMPILEALL_EXIT=0`**.
- **Full `pytest` (cache redirected outside repo via `-o cache_dir=...`, `-B`):**
  `.\.venv\Scripts\python.exe -B -m pytest -v -o cache_dir="<scratch>\pytest_cache"` → **`86 passed in 603.08s (0:10:03)`**, `0` failed, `0` skipped, `0` deselected, **`PYTEST_EXIT=0`**.
- **Test Quality Review:** All `28` tests in [test_stage2_defect_regression.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/tests/test_stage2_defect_regression.py) assert meaningful scientific, causal, and structural invariants (not mere smoke execution).

---

## 13. Protected Module Hash Verification

All `8` protected modules match Stage 1 and Stage 2 audit LF-normalized and git-blob SHA-256 hashes identically (`git diff HEAD` empty; raw on-disk hashes reflect Windows CRLF checkout):

| Protected Module | Raw On-Disk SHA-256 (CRLF) | LF-Normalized & Git-Blob SHA-256 | Matches Audit |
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

## 14. Stage 3 Backend Interface Readiness

Read-only inspection and live execution of [DigitalTwinController](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/ui/state.py) confirm all Stage 3 UI interfaces are present, consistent, and passive-read idempotent (`reset()`, `step_once()`, `step_n()`, `run_complete()`, `set_well_pump_state()`, `get_earliest_effective_command_time_days()`, `apply_runtime_pumping_schedule()`, `get_registered_pump_states()`, `event_snapshots`, `multi_pz_frames`, `residual_frames`, `recovery_frames`, `get_operational_events()`, `generate_operational_event_report()`, `export_operational_event_json/markdown/csv()`, and separate `get_3d_field(..., "simulation_truth")` / `set_hidden_sandbox_well_state()` / `compute_post_hoc_evaluation()`). No backend redesign is required for Stage 3.

---

## 15. Remaining Defects and Documented Limitations

- **Remaining Open Defects:** None (`0` critical, `0` high, `0` medium).
- **Documented Scientific & Scope Limitations:** Two independent confined aquifers (no vertical leakage, no unconfined drainage), no multi-aquifer ML validation (`DEFERRED_MULTI_AQUIFER`), no unique hidden-source localization or extraction-rate inversion, no calibrated probability of unauthorized extraction, no field validation, and no physical hardware integration.

---

## 16. Final Acceptance Decision

**`ACCEPT STAGE 2 WITH DOCUMENTED LIMITATIONS — READY FOR STAGE 3`**

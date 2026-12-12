# AQUATRACE — Stage 2.1 Defect Regression & Verification Results

**Verification Environment:** Python `3.14.0`, `pytest-9.2.0`, `pluggy-1.7.0`, `anyio-4.16.0` (`.venv\Scripts\python.exe`, `win32`)  
**Status:** **`STAGE 2.1 CORRECTIONS COMPLETE — AWAITING INDEPENDENT RE-AUDIT`** (Self-executed regression; independent re-audit pending).

---

## 1. Defect-to-Test Traceability Matrix

| Defect | Pre-Correction Reproduction | Regression Test(s) in [test_stage2_defect_regression.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/tests/test_stage2_defect_regression.py) | Post-Correction Evidence | Status |
| :--- | :--- | :--- | :--- | :---: |
| **`D-01`** | `S13` emitted `EVENT_COMPLETED` (`SIMULATION_END`, `inc_rec=True`) for active `borewell_d` and `RECOVERY`. | `test_d01_simulation_end_during_active_pumping_not_completed_and_exports_clean`, `test_d01_simulation_end_during_ongoing_recovery_vs_completed_recovery`, `test_d01_simulation_end_during_unexplained_ambiguous_dropout_restart_and_repeat_finalize` | `0` `EVENT_COMPLETED` at `SIMULATION_END`; `recovery_status="NOT_STARTED"` (`inc_rec=False`) for active pumping, `"UNRESOLVED_AT_SIMULATION_END"` (`inc_rec=True`) for ongoing recovery; `finalize()` idempotent (`[]`). | **FIXED AND VERIFIED** |
| **`D-02`** | `S02`–`S10` emitted false starts/stops/recoveries (`S03`: 13 starts/stops/recoveries, `S05`: 20 starts / 19 stops). | `test_d02_quiescent_gaussian_noise_zero_false_pumping_transitions[101..505]`, `test_d02_bias_drift_low_rate_flow_only_missing_stale_and_multi_aquifer`, `test_d02_legacy_s02_to_s10_exact_confirmed_transitions[S02..S10]` | `0` false starts/stops across 5 quiescent seeds (`101..505`), positive bias, and slow drift; exact start/stop counts on `S02`–`S10`; genuine low-rate (`3.5` / `4.0 m³/d`) confirmed; flow/electrical warnings preserved. | **FIXED AND VERIFIED** |
| **`D-03`** | Nested `gt_nested` accepted in `registered_pump_activity`, leaked via JSON, `KeyError` in Markdown. | `test_d03_strict_report_schema_rejects_nested_gt_and_exporters_enforce_provenance` | `ValidationError` on nested `gt_*`, dicts, lists, invalid types, and `expected/observed/residual` extras; `ValueError`/`ValidationError`/`TypeError` on mutated/`model_construct`/Layer A inputs; paired invariance `True`. | **FIXED AND VERIFIED** |
| **`D-04`** | `rv_diff = 12.0 m³` vs preconfigured schedule; `is_on=True, rate=0.0` silently returned `150.0 m³/d`. | `test_d04_runtime_command_boundary_volume_parity_append_and_zero_rate_policy` | `0.000e+00` (`abs <= 1e-12`) parity in head, true volume, and registered volume vs preconfigured schedule at `0.15 d` / `0.35 d`; `t <= t_now` rejected; `replace_future=False` append verified; `rate=0.0` rejected. | **FIXED AND VERIFIED** |
| **`D-05`** | `-0.6 m/d` drift classified `POSSIBLE_UNEXPLAINED_EXTRACTION`; `S14` `peak_z_score=10.7439` vs `max_z=10.9174`. | `test_d05_isolated_drift_contradictory_one_pz_unavail_resolution_episodes_and_peaks` | Drift & contradictory residuals route to `AMBIGUOUS_RESPONSE`; `1` valid PZ retains `MODERATE`; resolution during pumping emits `RESOLVED_OBSERVATIONALLY` + resumes `ACTIVE_PUMPING`; `S14` `max_positive_residual_m=1.2707` (`step 575`) vs `max_z_score=10.9174` (`step 362`). | **FIXED AND VERIFIED** |
| **`D-06`** | `T` mismatch (`75` vs `120`) yielded `HIGH` without scope/attribution metadata. | `test_d06_confounding_causes_and_undetermined_attribution[7 cases]` | All 7 confounding probes yield `cause_attribution="UNDETERMINED"`, `evidence_scope_note`, and `>= 6` `alternative_explanations`. | **FIXED AND VERIFIED** |

---

## 2. Targeted, `compileall`, and Full `pytest` Execution

| Command | Exit Code | Counts & Runtime |
| :--- | :---: | :--- |
| `.\.venv\Scripts\python.exe -m compileall -q aquatrace tests` | `0` | Passed (0 errors) |
| `.\.venv\Scripts\python.exe -m pytest tests/test_stage2_defect_regression.py tests/test_stage2_event_engine_and_controls.py -v` | `0` | **`37 passed`**, `0` failed, `0` skipped, `0` deselected in **`346.24s (0:05:46)`** |
| `.\.venv\Scripts\python.exe -m pytest -v` | `0` | **`86 passed`**, `0` failed, `0` skipped, `0` deselected in **`585.77s (0:09:45)`** |

---

## 3. `S01`–`S14` Scenario Comparison (Pre- vs Post-Correction)

| Scenario | Pre-Correction Confirmed vs False Pumping | Post-Correction Event Counts |
| :--- | :--- | :--- |
| `S01` | `BASELINE: 1` | `total=1`: `BASELINE: 1` |
| `S02` | `PUMPING_STARTED: 3`, `PUMPING_STOPPED: 2`, `RECOVERY: 2` | `total=9`: `BASELINE: 3`, `SENSOR_QUALITY_WARNING: 2`, `EVENT_COMPLETED: 2`, `PUMPING_STARTED: 1`, `ACTIVE_PUMPING: 1` |
| `S03` | `PUMPING_STARTED: 13`, `PUMPING_STOPPED: 13`, `RECOVERY: 13` | `total=41`: `BASELINE: 2`, `SENSOR_QUALITY_WARNING: 12`, `EVENT_COMPLETED: 12`, `PUMPING_STARTED: 1`, `ACTIVE_PUMPING: 1`, `PUMPING_STOPPED: 1`, `RECOVERY: 12` |
| `S04` | False `PUMPING_STARTED`/`PUMPING_STOPPED` chatter | `total=13`: `BASELINE: 1`, `PUMPING_STARTED: 2`, `ACTIVE_PUMPING: 4`, `SENSOR_QUALITY_WARNING: 3`, `EVENT_COMPLETED: 3` |
| `S05` | `PUMPING_STARTED: 20`, `PUMPING_STOPPED: 19`, `RECOVERY: 3` | `total=58`: `BASELINE: 4`, `SENSOR_QUALITY_WARNING: 17`, `EVENT_COMPLETED: 17`, `PUMPING_STARTED: 3`, `ACTIVE_PUMPING: 15`, `PUMPING_STOPPED: 2` |
| `S06` | `PUMPING_STARTED: 2`, `PUMPING_STOPPED: 1`, `RECOVERY: 1` | `total=8`: `BASELINE: 2`, `SENSOR_QUALITY_WARNING: 1`, `EVENT_COMPLETED: 1`, `PUMPING_STARTED: 1`, `ACTIVE_PUMPING: 1`, `AMBIGUOUS_RESPONSE: 1`, `POSSIBLE_UNEXPLAINED_EXTRACTION: 1` |
| `S07` | False start/stop chatter | `total=21`: `BASELINE: 4`, `SENSOR_QUALITY_WARNING: 4`, `EVENT_COMPLETED: 4`, `PUMPING_STARTED: 2`, `ACTIVE_PUMPING: 2`, `PUMPING_STOPPED: 2`, `RECOVERY: 3` |
| `S08` | False start/stop chatter | `total=6`: `BASELINE: 2`, `SENSOR_QUALITY_WARNING: 1`, `EVENT_COMPLETED: 1`, `PUMPING_STARTED: 1`, `ACTIVE_PUMPING: 1` |
| `S09` | False start/stop chatter | `total=10`: `BASELINE: 1`, `SENSOR_QUALITY_WARNING: 1`, `EVENT_COMPLETED: 2`, `PUMPING_STARTED: 1`, `ACTIVE_PUMPING: 2`, `AMBIGUOUS_RESPONSE: 2`, `POSSIBLE_UNEXPLAINED_EXTRACTION: 1` |
| `S10` | False start/stop chatter | `total=9`: `BASELINE: 2`, `SENSOR_QUALITY_WARNING: 2`, `EVENT_COMPLETED: 2`, `PUMPING_STARTED: 1`, `ACTIVE_PUMPING: 2` |
| `S11` | `SENSOR_QUALITY_WARNING: 1` (`MISSING_FLOW`) | `total=6`: `BASELINE: 1`, `PUMPING_STARTED: 1`, `ACTIVE_PUMPING: 2`, `SENSOR_QUALITY_WARNING: 1`, `EVENT_COMPLETED: 1` |
| `S12` | `BASELINE`, `AMBIGUOUS_RESPONSE`, `POSSIBLE_UNEXPLAINED_EXTRACTION` | `total=6`: `BASELINE: 2`, `AMBIGUOUS_RESPONSE: 2`, `EVENT_COMPLETED: 1`, `POSSIBLE_UNEXPLAINED_EXTRACTION: 1` |
| `S13` | `12` events (2 false `SIMULATION_END` `EVENT_COMPLETED`) | `total=10`: `BASELINE: 2`, `PUMPING_STARTED: 3`, `ACTIVE_PUMPING: 2`, `PUMPING_STOPPED: 2`, `RECOVERY: 1`; `aq_shallow` `ACTIVE_PUMPING` (`NOT_STARTED`, `inc_rec=False`), `aq_deep` `RECOVERY` (`UNRESOLVED_AT_SIMULATION_END`, `inc_rec=True`); `DEFERRED_MULTI_AQUIFER` |
| `S14` | `11` events (2 false `SIMULATION_END` `EVENT_COMPLETED`) | `total=9`: `BASELINE: 2`, `PUMPING_STARTED: 3`, `ACTIVE_PUMPING: 2`, `AMBIGUOUS_RESPONSE: 1` (`0.6076–0.6562 d`), `POSSIBLE_UNEXPLAINED_EXTRACTION: 1` (`0.6562–2.0000 d`, `maxR=1.2707 m`, `maxZ=10.9174`, `TRUNCATED_AT_SIMULATION_END`, `inc_rec=False`); `pz_2` unaffected; `DEFERRED_MULTI_AQUIFER` |

---

## 4. Noise Sensitivity, Leakage, Runtime Parity, Confounding & Causality Summary

- **Noise Sensitivity (`5` seeds: `101, 202, 303, 404, 505`):** `0` false `PUMPING_STARTED`, `PUMPING_STOPPED`, `ACTIVE_PUMPING`, or `RECOVERY` events on quiescent `S02` flow noise (`noise_std=0.5`, `zero_cutoff=1.0`).
- **Adversarial Leakage (`test_d03`):** `0` leaks; nested `gt_*` dicts/lists, invalid types, `model_construct`, mutated instances, and Layer A frame sequences all rejected with `ValidationError`/`ValueError`/`TypeError`; paired ground-truth invariance `True`.
- **Runtime Schedule & Volume Parity (`test_d04`):** `0.000e+00` (`abs <= 1e-12`) difference in true head, true volume, and registered cumulative volume vs preconfigured schedule at identical effective transition times (`0.15 d`, `0.35 d`).
- **Confounding Probes (`test_d06`):** All `7` cases (`T_mismatch`, `S_mismatch`, `H0_mismatch`, `flow_bias`, `isolated_pz_bias`, `coherent_pz_bias`, `hidden_extraction`) yield `cause_attribution="UNDETERMINED"` and `>= 6` alternative explanations.
- **Causality & Isolation Probes:** Verified future-data invariance (`<= 0.50 d`), shallow/deep aquifer isolation (bit-identical deep events, fingerprints, and recovery), `finalize()` idempotency, `reset()` cleanup, and `DEFERRED_MULTI_AQUIFER`.

---

## 5. Protected Module Hash Verification

All `8` protected modules remain **unchanged** (`git diff HEAD` empty; LF-normalized and git-blob SHA-256 match Stage 1 & Stage 2 audit hashes `8/8`; raw on-disk hashes reflect Windows CRLF checkout):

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

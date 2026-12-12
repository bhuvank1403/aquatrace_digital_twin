# AquaTrace Digital Twin — Independent Targeted Remediation Audit

**Audit Type:** Strictly Read-Only Independent Verification  
**Scope:** Independent audit of targeted Fix 1 (`DigitalTwinController._context_signature()`) and Fix 2 (`IsolationForest` validation threshold calibration), plus test quality and complete regression verification.  
**Pre-Audit vs. Post-Audit Repository Hashes:** `76` tracked files before, `76` identical before report creation (`ADDED=[]`, `REMOVED=[]`, `CHANGED=[]`).

---

## 1. Executive Verdicts

| Audit Area | Verdict | Summary |
| :--- | :--- | :--- |
| **Fix 1 — Controller Context Invalidation** | **PASS** | All 9 context-transition checks pass. Deferred short runs transition cleanly to `READY` on longer duration, reverse transitions drop stale models, `ml_status` resets until fitting succeeds, and unchanged contexts reuse the fitted bundle (`gen_calls=1`). |
| **Fix 2 — Isolation Forest Threshold Calibration** | **PASS WITH LIMITATIONS** | Zero group overlap, strict train-only `StandardScaler`, validation-only threshold calibration, exact seed determinism, and `Default S06` standalone IForest recall improved to `0.9975–1.0000` across all 5 seeds. **Limitations:** (1) bootstrap resamples individual `EpisodeArtifact`s (`8` episodes) rather than `group_id` clusters (`4` groups); (2) `4` independent validation groups are statistically insufficient to justify broad tail stability (`Moderate S06` IForest recall still swings `0.0000–0.9332`, `std=0.4439`). |
| **Final Regression & Build Verification** | **PASS** | `compileall` exit code `0`; `pytest -v` **39 passed in 472.81s**, exit code `0`, `0` skipped. |
| **Stage 3 Acceptance Readiness** | **READY WITH EXPLICIT ML CAVEAT** | Ready for a fresh Stage 3 acceptance test; do **not** declare deployment readiness yet. Stage 3 evaluation must account for borderline `3–4 sigma_R` standalone IForest variance and single-piezometer drift/extraction non-identifiability. |

---

## 2. Exact Files & Functions Inspected

- [aquatrace/ui/state.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/ui/state.py): `DigitalTwinController._context_signature()` (`L67-L98`), `ensure_ml_and_fingerprints()` (`L100-L145`), `_init_run()` (`L147-L184`), `load_new_config()` (`L186-L187`), `reset()` (`L189-L200`).
- [aquatrace/detection/ml_models.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/ml_models.py): `generate_varied_normal_episodes()` (`L112-L246`), `split_episodes_train_val_test()` (`L270-L296`), `_collect_episode_vectors()` (`L299-L314`), `AnomalyModelBundle.try_fit_on_training_episodes()` (`L331-L350`), `AnomalyModelBundle.fit_on_training_episodes()` (`L353-L437`), `score_step()` (`L439-L458`).
- [aquatrace/simulation/observable.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/simulation/observable.py): `build_observable_context()` (`L33-L65`).
- [aquatrace/schemas/wells.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/schemas/wells.py): `PiezometerConfig` (`L105-L128`).
- [tests/test_uncertainty_and_detection.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/tests/test_uncertainty_and_detection.py): `test_controller_context_signature_retries_ml_across_duration_and_switch_transitions()` (`L364-L404`), `test_iforest_validation_block_bootstrap_threshold_stability_and_s06_sensitivity()` (`L407-L445`).

---

## 3. Fix 1 — Independent Controller Context Invalidation Matrix

Independently executed via inline Python verification against [state.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/ui/state.py):

| # | Test Case | Independent Observed Output | Status |
| :--- | :--- | :--- | :--- |
| 1 | Short duration (`0.10 d`) -> Long duration (`3.0 d`) | Initial: `(DEFERRED=True, models=None)`; pre-step reload: `(status=='UNINITIALIZED', models=None)`; after `step_once()`: `(READY=True, models!=None)` | **PASS** |
| 2 | Long duration (`3.0 d`) -> Short duration (`0.10 d`) | Reload resets `status=='UNINITIALIZED'`, `models=None`; after `step_once()`: `(DEFERRED=True, models=None)` | **PASS** |
| 3 | Timestep change (`0.05 d` -> `0.005 d`) | `sig_changed=True`, `status_reset=True` | **PASS** |
| 4 | Scenario change (`S02` -> `S06`) | `ver_changed=True` (`READY iforest-a15eaed9`) | **PASS** |
| 5 | Random seed change (`42` -> `99`) | `sig_changed=True`, `status_reset=True` | **PASS** |
| 6 | Aquifer changes (`T=140`, `S=0.0003`, `thickness=35`) | `sig_changed=True`, `reset=True` for all 3 fields | **PASS** |
| 7 | Well sampling interval (`well.flow_sensor.sampling_interval_days=0.02`) | `sig_changed=True`, `reset=True` | **PASS** |
| 8 | Piezometer sampling interval (`pz.sampling_interval_days=0.02`) | `sig_changed=True`, `reset=True` (see note below for `pz.faults.sampling_interval_days`) | **PASS** |
| 9 | Repeated init / `load_new_config` / `reset` with unchanged context | `generate_varied_normal_episodes` spy call count = `1`; `m1 is m2 is m3 == True` | **PASS** |

- **Layer-Isolation Clarifying Observation (Non-Defect):** Modifying `PiezometerConfig.faults.sampling_interval_days` directly yields `sig_changed=False` because [observable.py:60-62](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/simulation/observable.py#L60-L62) intentionally strips `faults` from `ObservablePiezometerView` and reads top-level `PiezometerConfig.sampling_interval_days`. Changing `PiezometerConfig.sampling_interval_days` invalidates `_context_signature()` cleanly.

---

## 4. Fix 2 — Calibration Pipeline Audit & Statistical Assessment

### 4.1 Code-Path & Leakage Verification
Executed independently on `S06` (`base_seed=911`, `seed=11`):
- **Group Counts & Isolation:** `train` = **`8` groups (`16` episodes, `1,248` samples)**, `val` = **`4` groups (`8` episodes)** (`['norm_group_11', 'norm_group_12', 'norm_group_5', 'norm_group_8']`), `test` = **`3` groups (`6` episodes)**. Group overlaps: `False` (`train ∩ val`), `False` (`val ∩ test`), `False` (`train ∩ test`).
- **Train-Only Scaling:** `max|scaler.mean_ - mean(train)| = 0.0`. Mutating `val` residual values left `scaler.mean_` identical (`diff = 0.0`) while altering `iforest_threshold` (`thresh_reacts_to_val = True`).
- **Test-Set Isolation:** `fit_on_training_episodes()` accepts only `train_episodes` and `val_episodes` (`te` never passed; `thresh_diff = 0.0`).
- **Seed Determinism:** Repeated calls with identical `seed=11` produced identical `MLModelMetadata` dictionaries (`True`).
- **Metadata Accuracy:** Reports `n_val_episodes = 8`, `val_group_ids` (`4` groups), and `threshold_calibration_method = 'val_block_bootstrap_q96'`.

### 4.2 Confirmed Resampling-Unit Discrepancy (Low/Medium Defect)
- **Observation:** In [ml_models.py:385-406](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/ml_models.py#L385-L406), `val_ep_score_lists` appends **one array per `EpisodeArtifact`** (`n_ve = 8`), so `rng_cal.integers(0, n_ve, size=n_ve)` resamples **individual episodes (`8` blocks)** rather than **independent `group_id` clusters (`4` blocks)**.
- **Independent Numerical Proof (`seed=11`):**
  - Implementation `iforest_threshold`: **`-0.057726`**
  - Independent **episode-level** bootstrap (`8` episodes): median **`-0.057726`** (`std=0.014862`) — exact match.
  - Independent **`group_id`-level** bootstrap (`4` groups): median **`-0.053954`** (`std=0.016322`) — differs by `0.003772`.
- While episodes inside `generate_varied_normal_episodes()` use independent `ep_seed` offsets, any caller passing genuinely correlated episodes under a shared `group_id` would underestimate cluster variance under episode-level resampling.

### 4.3 Critical Statistical Question: Are 4 Independent Validation Groups Sufficient?
**No.** Having only **`4` independent validation groups** (`val_group_ids`) is **statistically insufficient** to establish robust upper-tail (`q = 0.96`) threshold stability, even though bootstrap resampling makes the quantile look smooth conditional on a fixed split:
1. **Bootstrap Smoothness Is Conditional Only:** Block-bootstrapping 4 groups (or 8 episodes) reduces Monte Carlo resampling jitter *within* those 4 groups, but cannot create out-of-sample tail information absent from them. Cross-seed sampling variance of `iforest_threshold` across `11, 22, 33, 42, 106` remains substantial (`[-0.05858, +0.00573]`, **`std = 0.02358`**).
2. **Real-World Behavioral Impact:** That remaining `0.064` threshold range barely affects strong `Default S06` (`Q=240`), yet still drives standalone `IsolationForest` recall on borderline `Moderate S06` (`Q=80`) from **`0.0000` (`seed=22`)** and **`0.0074` (`seed=33`)** up to **`0.9332` (`seed=11`)**, and on `-0.20 m/d` gradual decline from **`0.0000` (`seed=22`)** to **`0.6412` (`seed=42`)**.
3. **Recommended Minimum:** For a `4%` upper-tail (`q = 0.96`) quantile estimated over cluster-level blocks, a defensible minimum is **at least `12` independent validation groups** (and **ideally `15–20+` groups**), paired with resampling strictly at the `group_id` cluster level.

---

## 5. Independently Reproduced Detection & Generalization Metrics

### 5.1 `S06` Per-Seed Performance (`seeds = 11, 22, 33, 42, 106`, `t_onset = 0.60 d`)

#### Default `S06` — `(30, 15), Q = 240 m^3/day`

| Seed | Threshold | IForest (Prec / Rec / FPR / Lat) | Hybrid (Prec / Rec / FPR / Lat) |
| :--- | :--- | :--- | :--- |
| `11` | `-0.05773` | `1.0000 / 0.9975 / 0.0000 / 0.0035 d` | `1.0000 / 0.9851 / 0.0000 / 0.0208 d` |
| `22` | `+0.00573` | `1.0000 / 0.9975 / 0.0000 / 0.0035 d` | `1.0000 / 0.9851 / 0.0000 / 0.0208 d` |
| `33` | `-0.04399` | `1.0000 / 1.0000 / 0.0000 / 0.0000 d` | `1.0000 / 0.9851 / 0.0000 / 0.0208 d` |
| `42` | `-0.04372` | `1.0000 / 1.0000 / 0.0000 / 0.0000 d` | `1.0000 / 0.9851 / 0.0000 / 0.0208 d` |
| `106` | `-0.05858` | `1.0000 / 1.0000 / 0.0000 / 0.0000 d` | `1.0000 / 0.9851 / 0.0000 / 0.0208 d` |
| **Summary** | `mean=-0.03966, std=0.02358` | **Rec `0.9990` `[0.9975..1.0000], std=0.0012`**, Prec `1.0000`, FPR `0.0000`, Lat `0.0014 d` | **Rec `0.9851` `[0.9851..0.9851], std=0.0000`**, Prec `1.0000`, FPR `0.0000`, Lat `0.0208 d` |

#### Moderate `S06` — `(60, 50), Q = 80 m^3/day`

| Seed | Threshold | IForest (Prec / Rec / FPR / Lat) | Hybrid (Prec / Rec / FPR / Lat) |
| :--- | :--- | :--- | :--- |
| `11` | `-0.05773` | `1.0000 / 0.9332 / 0.0000 / 0.0938 d` | `1.0000 / 0.8317 / 0.0000 / 0.2361 d` |
| `22` | `+0.00573` | `NaN / 0.0000 / 0.0000 / NaN` | `1.0000 / 0.8094 / 0.0000 / 0.2674 d` |
| `33` | `-0.04399` | `1.0000 / 0.0074 / 0.0000 / 0.3368 d` | `1.0000 / 0.7946 / 0.0000 / 0.2882 d` |
| `42` | `-0.04372` | `1.0000 / 0.9084 / 0.0000 / 0.1285 d` | `1.0000 / 0.8193 / 0.0000 / 0.2535 d` |
| `106` | `-0.05858` | `1.0000 / 0.8861 / 0.0000 / 0.1597 d` | `1.0000 / 0.8292 / 0.0000 / 0.2396 d` |
| **Summary** | `mean=-0.03966, std=0.02358` | **Rec `0.5470` `[0.0000..0.9332], std=0.4439`**, Prec `1.0000`, FPR `0.0000`, Lat `0.1797 d` | **Rec `0.8168` `[0.7946..0.8317], std=0.0136`**, Prec `1.0000`, FPR `0.0000`, Lat `0.2569 d` |

#### Weak `S06` — `(80, 80), Q = 40 m^3/day`

| Seed | IForest (Prec / Rec / FPR / Lat) | Hybrid (Prec / Rec / FPR / Lat) |
| :--- | :--- | :--- |
| `11, 22, 33, 42` | `NaN / 0.0000 / 0.0000 / NaN` | `NaN / 0.0000 / 0.0000 / NaN` |
| `106` | `1.0000 / 0.0025 / 0.0000 / 1.3333 d` | `NaN / 0.0000 / 0.0000 / NaN` |
| **Summary** | Rec `0.0005` `[0.0000..0.0025], std=0.0010`, FPR `0.0000` | Rec `0.0000`, FPR `0.0000` (signal below configured uncertainty floor) |

### 5.2 Noise, Drift & Background-Trend Scenarios (`S02` base, seeds `11, 22, 33, 42, 106`)

| Condition | Standalone IForest (`11, 22, 33, 42, 106`) | IForest Mean / Min / Max / Std | Hybrid (`11, 22, 33, 42, 106`) | Hybrid Mean / Max |
| :--- | :--- | :--- | :--- | :--- |
| `Noise_0.025m` | `[0.0035, 0.0, 0.0, 0.0, 0.0]` | `0.0007 / 0.0000 / 0.0035 / 0.0014` | `[0.0, 0.0, 0.0, 0.0, 0.0]` | `0.0000 / 0.0000` |
| `Noise_0.050m` | `[0.0139, 0.0, 0.0035, 0.0035, 0.0]` | `0.0042 / 0.0000 / 0.0139 / 0.0051` | `[0.0, 0.0, 0.0, 0.0, 0.0]` | `0.0000 / 0.0000` |
| `Mild_drift_-0.04m/d` | `[0.0, 0.0, 0.0, 0.0, 0.0]` | `0.0000 / 0.0000 / 0.0000 / 0.0000` | `[0.0, 0.0, 0.0, 0.0, 0.0]` | `0.0000 / 0.0000` |
| `Mild_drift_-0.05m/d` | `[0.0, 0.0, 0.0, 0.0, 0.0]` | `0.0000 / 0.0000 / 0.0000 / 0.0000` | `[0.0, 0.0, 0.0, 0.0, 0.0]` | `0.0000 / 0.0000` |
| `Strong_drift_-0.20m/d` | `[0.6049, 0.0, 0.0173, 0.6412, 0.5598]` | `0.3646 / 0.0000 / 0.6412 / 0.2919` | `[0.4159, 0.4281, 0.4194, 0.4107, 0.4159]` | `0.4180 / 0.4281` |
| `Bg_trend_-0.20m/d` | `[0.6049, 0.0, 0.0173, 0.6412, 0.5598]` | `0.3646 / 0.0000 / 0.6412 / 0.2919` | `[0.4159, 0.4281, 0.4194, 0.4107, 0.4159]` | `0.4180 / 0.4281` |

**Physical Non-Identifiability Note:** Strong sensor drift (`-0.20 m/d`) and unmodeled regional background decline (`-0.20 m/d`) produce bit-for-bit identical residual exceedance trajectories on a single piezometer (`Hybrid` `0.4107–0.4281`). Detector outputs flag *possible unexplained hydraulic stress* alongside explicit alternative explanations (sensor drift, regional decline, prior mismatch, or unobserved extraction), never illegal-extraction proof.

---

## 6. Test-Quality Review ([tests/test_uncertainty_and_detection.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/tests/test_uncertainty_and_detection.py))

1. **`test_controller_context_signature_retries_ml_across_duration_and_switch_transitions` (`L364-L404`):**
   - **Verified:** Tests observable behavior (`short->long`, `long->short`, `S06` switch, `reset()`) and verifies `ml_status` transitions cleanly between `DEFERRED_INSUFFICIENT_SAMPLES`, `UNINITIALIZED`, and `READY`.
   - **Missing Assertions / Gaps:** Does not test unchanged-context non-retraining (spy/call-count assertion), nor invalidation under changes to `timestep_days`, `aquifer` parameters, `random_seed`, or well/piezometer sampling intervals; inspects private `_context_signature()` directly.
2. **`test_iforest_validation_block_bootstrap_threshold_stability_and_s06_sensitivity` (`L407-L445`):**
   - **Verified:** Checks group disjointness, determinism across identical seeds, `threshold_calibration_method`, and observable `S06` recall/FPR across `(11, 33, 106)`.
   - **Missing Assertions / Gaps:** Ties assertion to implementation constant `n_val_episodes == 8` rather than minimum group count (`val_group_ids`); omits explicit `StandardScaler` train-only / test-exclusion invariance checks (mutating `val`/`te` to verify `scaler.mean_` and `iforest_threshold` isolation); omits seeds `22` & `42` and `Moderate`/`Weak S06` coverage.

---

## 7. Complete Verification Suite Output

- `.\.venv\Scripts\python.exe -m compileall -q aquatrace tests` -> **`COMPILEALL_EXIT=0`**
- `.\.venv\Scripts\python.exe -m pytest -v` -> **`PYTEST_EXIT=0`**, **`39 passed in 472.81s (0:07:52)`**, `0` failed, `0` skipped.

---

## 8. Readiness Recommendation

The codebase is **ready for a fresh Stage 3 acceptance test** (subject to explicit acceptance of the documented limitation that standalone `IsolationForest` remains seed-sensitive on borderline `3–4 sigma_R` `Moderate S06` signals until validation groups are expanded from `4` to `>= 12` and resampled strictly at `group_id` level). Do **not** declare deployment readiness prior to Stage 3 acceptance sign-off.

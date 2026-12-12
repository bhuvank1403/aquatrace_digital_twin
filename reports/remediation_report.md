# AquaTrace Digital Twin — Consolidated Remediation Report

**Status:** Remediation Implemented & Independently Verified via Post-Edit Test Suite (`37 passed in 249.86s`)  
**Repository:** `aquatrace_digital_twin`  
**Note:** Per governance requirements, this report documents defects fixed, before/after behaviour, verified multi-seed benchmarks, test execution results, and remaining limitations without declaring final Stage 3 acceptance (which rests with independent review).

---

## 1. Executive Summary of Remediated Defects

All four defect classes identified during the Stage 2 independent audit and Stage 3 acceptance review were resolved while preserving the five-layer information-isolation architecture (Layers A–E), the confined-aquifer Theis superposition solver, and full hardware exclusion:

1. **Fix 1 — Measured Pre-Pumping Baseline Integrity (`measured_pre_pumping`):** Prevented active registered pumping drawdown from contaminating `measured_pre_pumping` baselines, enforced causality and stale-sample checks, and emitted explicit `UNAVAILABLE_BASELINE` / `INSUFFICIENT_EVIDENCE` states when no confirmed zero-flow pre-pumping head baseline exists.
2. **Fix 2 — Recovery UI `None`-Formatting Crash:** Replaced unsafe float formatting in Streamlit recovery captions when `forecast_available=True` and `recovery_percentage=None`, displaying `"Unavailable (cessation reference absent/negligible)"` and surfacing live `ML Detector Status`. Fixed a companion `st.number_input` max-value crash in `render_configuration_view` discovered by live AppTesting on short-duration configurations (`value > max_value`).
3. **Fix 3 — Coarse-Timestep & Short-Duration ML Readiness:** Eliminated the `ValueError: Insufficient valid causal samples for ML training` crash on coarse valid timesteps (e.g., `timestep_days=0.05`) and clamped synthetic training episode schedule bounds for ultra-short durations (`duration_days <= 0.125`). Exposed explicit `ml_status` (`READY (...)` vs `DEFERRED_INSUFFICIENT_SAMPLES (...)`) so Physics and Robust Statistical paths continue running when ML is deferred.
4. **Fix 4 — ML Generalization, Feature Scaling & Persistence Tuning:** Expanded plausible synthetic normal training priors, introduced disjoint 3-way episode-group splitting (`train` / `val` / `test`) with validation-quantile threshold calibration, converted noise- and timestep-sensitive finite-difference axes in `FEATURE_NAMES_V1` into dimensionless timestep-invariant innovations and uncertainty-normalized spreads, tightened brief-transient persistence lock-in (`release_z_threshold=2.2`), and added explicit single-piezometer drift/background-trend ambiguity disclosures.

---

## 2. Modified Files

| File | Summary of Changes |
| :--- | :--- |
| [aquatrace/features/rolling.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/features/rolling.py) | Added `CausalPrePumpingBaselineTracker` requiring valid, non-stale water-level samples strictly when all registered well flows are confirmed `0.0` before pumping onset; freezes baseline at pumping onset. |
| [aquatrace/features/pipeline.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/features/pipeline.py) | Wired `CausalPrePumpingBaselineTracker` into `_resolve_baseline()` and enforced adaptive rolling window `max(rolling_window_days, 4.0 * timestep_days)`. |
| [aquatrace/detection/expected_response.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/expected_response.py) | Wired `CausalPrePumpingBaselineTracker` and adaptive rolling window `max(rolling_window_days, 4.0 * timestep_days)`; marks insufficient baselines as `ExpectedResponseStatus.UNAVAILABLE_BASELINE`. |
| [aquatrace/detection/ml_models.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/ml_models.py) | Upgraded to `iforest-v2` with broader normal episodes (`T ±18%`, `S ±25%`, `noise_std ∈ [0.003, 0.055] m`, mild background trends `∈ [-0.04, +0.04] m/d`), safe schedule bounds for short durations, 3-way group split `split_episodes_train_val_test()`, validation 99th-quantile threshold calibration, graceful `try_fit_on_training_episodes()`, and dimensionless timestep-invariant `FEATURE_NAMES_V1` scaling. |
| [aquatrace/detection/__init__.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/__init__.py) | Exported `MIN_ML_TRAINING_SAMPLES` and `split_episodes_train_val_test`. |
| [aquatrace/detection/hybrid_detector.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/hybrid_detector.py) | Adjusted `release_z_threshold` from `1.8` to `2.2` to avoid prolonged latching after brief noise crossings, and added explicit single-piezometer ambiguity summary text regarding drift vs. regional background decline. |
| [aquatrace/ui/state.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/ui/state.py) | Added `ml_status` tracking, aligned training step (`max(0.02, dt_sim)`), wired 3-way group split + graceful `try_fit_on_training_episodes()`, and preserved `fingerprint_engine` reuse across `_init_run()` when context signature matches. |
| [aquatrace/ui/panels.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/ui/panels.py) | Added `None`-safe formatting for `recovery_percentage` and time-to-recovery metrics, added `ML Detector Status` caption in Detection view, and clamped `Start Time (d)` `number_input` value to `max_value` on short durations. |
| [tests/test_uncertainty_and_detection.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/tests/test_uncertainty_and_detection.py) | Added 3 regression tests covering Fix 1 (baseline exclusion, causal invariance, `UNAVAILABLE_BASELINE`), Fix 3 (coarse `dt=0.05 d` + deferred ultra-short `dur=0.10 d`), and Fix 4 (3-way disjoint groups + elevated noise/`T`/`S` generalization). |
| [tests/test_streamlit_ui.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/tests/test_streamlit_ui.py) | Added 2 AppTests covering Fix 2 (`forecast_available=True`, `recovery_percentage=None`) and Fix 3 (short duration + `DEFERRED_INSUFFICIENT_SAMPLES` UI rendering). |

---

## 3. Root Causes & Before/After Verification

### 3.1 Fix 1 — Measured Pre-Pumping Baseline Integrity

- **Root Cause:** `_resolve_baseline()` averaged measured head across `[0, measured_baseline_window_days]` without gating on registered pumping status. When `S02` pumping started at `t = 0.25 d` inside a `0.40 d` baseline window, pumped drawdown samples between `0.25 d` and `0.40 d` depressed the baseline.
- **Stage 3 Failure ("Before"):** `baseline_head_m = 44.8289 m` (`-0.1711 m` bias vs `45.0 m`), producing biased head residual `R_head = -0.1664 m`.
- **Remediated Behaviour ("After"):** `CausalPrePumpingBaselineTracker` accumulates only valid, non-stale heads while `all_flows_confirmed_zero == True` and locks at pumping start (`t = 0.25 d`):
  - Verified `S02` (`window=0.40 d`, `t_start=0.25 d`): `baseline_head_m = 45.0019 m`, final `R_head = +0.0065 m`, `status = VALID`.
  - Causal invariance verified: mutating `measured_head_m = 20.0 m` for `t > 0.25 d` leaves `baseline_head_m` at `t = 0.25 d` unchanged.
  - Zero pre-pumping window (`t_start = 0.0 d`): yields `status = ExpectedResponseStatus.UNAVAILABLE_BASELINE`, `baseline_head_m = None`, and `DetectionState.INSUFFICIENT_EVIDENCE`.

### 3.2 Fix 2 — Recovery UI `None`-Formatting Crash & Config Bounds

- **Root Cause:** [panels.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/ui/panels.py) formatted `latest_rec.recovery_percentage:.1f` unconditionally whenever `latest_rec.forecast_available` was `True`, raising `TypeError: unsupported format string passed to NoneType.__format__` when cessation reference head was unavailable or negligible (`recovery_percentage=None`). Separately, `render_configuration_view` passed `value=0.25` into `number_input` with `max_value=dur_val` when `dur_val=0.10`.
- **After:** Live Streamlit `AppTest` with injected `RecoveryAssessment(..., forecast_available=True, recovery_percentage=None)` completes cleanly with `0` exceptions and renders `"Unavailable (cessation reference absent/negligible)"` alongside `"ML Detector Status:"`. Short-duration `dur=0.10, dt=0.05` renders without `StreamlitValueAboveMaxError`.

### 3.3 Fix 3 — Coarse-Timestep & Short-Duration ML Training Crash

- **Root Cause:** Training generation previously used `step_days = 6 * dt` (e.g., `0.30 d` for `dt = 0.05 d`), which exceeded the fixed `0.25 d` detrending rolling window, starving `CausalDetrendedNoiseEstimator` of samples (`0` valid vectors) and raising `ValueError` in `fit_on_training_episodes`. Additionally, `generate_varied_normal_episodes` used un-clamped `rng.uniform(0.05, 0.4 * dur)` which threw `ValueError: high - low < 0` when `dur <= 0.125 d`.
- **Before:** Crashed controller initialization on `S02` at `dt = 0.05 d` with `ValueError: Insufficient valid causal samples for ML training: got 0.`
- **After:**
  - `S02` at `timestep_days = 0.05 d`: adaptive window (`max(0.25, 4*dt)`) and aligned training step (`max(0.02, dt)`) yield `ml_status = READY (...)`, `DetectionState.NORMAL`, zero exceptions.
  - Ultra-short run (`duration_days = 0.10 d`, `timestep_days = 0.05 d`): returns `ml_status = DEFERRED_INSUFFICIENT_SAMPLES (0 < 20)`, `anomaly_models = None`, `isolation_forest_score = None`, while Physics/Statistical/Hybrid execution continues cleanly (`3` frames, `DetectionState.NORMAL`).

### 3.4 Fix 4 — ML Generalization, Noise Invariance & Detector Reliability

- **Root Cause:** `iforest-v1` was trained on overly narrow normal parameters (`T ±8%`, `S ±12%`, `noise=0.005–0.012 m`, zero trend) AND included raw single-step finite-difference rates (`residual_rate_m_per_day`, `drawdown_rate_m_per_day`) alongside unnormalized `detrended_noise_std_m` and `residual_uncertainty_m`. When tested at `dt = 0.005 d` with `noise_std = 0.025–0.050 m` (while training episodes stepped at `dt = 0.02 d`), white-noise finite differences scaled up by `4×` (`dt_train / dt_test`) and noise magnitude axes sat in distribution tails, causing `18.7%–69.8%` `IsolationForest` false-positive rates even when standardized residuals were normal.
- **Solution:** Expanded training priors (`T ±18%`, `S ±25%`, `noise_std ∈ [0.003, 0.055] m`, mild trends `∈ [-0.04, +0.04] m/d`), switched to 3-way disjoint episode-group splits (`split_episodes_train_val_test`, 99th-quantile validation calibration), normalized step derivatives by `sampling_interval_days / sigma_r` (`standardized_residual_innovation`, `standardized_drawdown_innovation`) and normalized spread/noise by `sigma_r` (`standardized_rolling_residual_std`, `standardized_noise_ratio`), and adjusted `release_z_threshold = 2.2`.

#### Multi-Seed Generalization & Stress Benchmark (`S02` base, seeds `11, 22, 33, 44`, except `S06` seeds `106, 11, 22, 33`)

| Benchmark Condition | Before (`v1` ML / Hybrid Mean) | After (`v2` Mean Phys / Stat / ML / Hybrid) | After Worst Seed (ML / Hybrid) | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `Broad_T_low(95)_S_low(1.5e-4)` | `0.640` / `0.756` | `0.000 / 0.000 / 0.000 / 0.000` | `0.000 / 0.000` | Matched-prior broad `T, S` |
| `Broad_T_hi(150)_S_hi(2.7e-4)` | `0.237` / `0.000` | `0.000 / 0.000 / 0.000 / 0.000` | `0.000 / 0.000` | Matched-prior broad `T, S` |
| `Broad_elev_noise(0.025m)` | `0.202` / `0.000` | `0.000 / 0.000 / 0.001 / 0.000` | `0.003 / 0.000` | Dimensionless innovation invariance |
| `Stress_high_noise(0.050m)` | `0.698` / `0.000` | `0.000 / 0.000 / 0.003 / 0.000` | `0.007 / 0.000` | 10× baseline noise stress |
| `Broad_mild_drift(-0.04m/d)` | — | `0.000 / 0.000 / 0.000 / 0.000` | `0.000 / 0.000` | `drift_per_day = -0.04` |
| `Broad_mild_drift(-0.05m/d)` | `0.042` / `0.000` | `0.000 / 0.000 / 0.000 / 0.000` | `0.000 / 0.000` | `drift_per_day = -0.05` |
| `Broad_bg_trend(-0.04m/d)` | — | `0.000 / 0.000 / 0.000 / 0.000` | `0.000 / 0.000` | Mild linear background trend |
| `Stress_drift(-0.20m/d)` | `0.336` / `0.246` | `0.416 / 0.488 / 0.615 / 0.413` | `0.627 / 0.428` | Single-pz unobservable drift ambiguity |
| `Stress_bg_trend(-0.20m/d)` | `0.438` / `0.424` | `0.416 / 0.488 / 0.615 / 0.413` | `0.627 / 0.428` | Mathematically identical on 1 pz |

#### Scenario Suite Verification (`S01`–`S12` & Weak `S06`)

| Scenario / Test | Seeds | Mean Phys / Stat / ML / Hybrid | Worst ML / Hybrid | Special States (`Ins` / `Flt`) |
| :--- | :--- | :--- | :--- | :--- |
| `Scenario_S01` | `11, 22` | `0.000 / 0.000 / 0.000 / 0.000` | `0.000 / 0.000` | `0.000 / 0.000` |
| `Scenario_S02` | `11, 22` | `0.000 / 0.000 / 0.000 / 0.000` | `0.000 / 0.000` | `0.000 / 0.000` |
| `Scenario_S04` | `11, 22` | `0.000 / 0.000 / 0.000 / 0.000` | `0.000 / 0.000` | `0.000 / 0.000` |
| `Scenario_S08` (spikes/noise) | `11, 22` | `0.007 / 0.007 / 0.015 / 0.000` | `0.016 / 0.000` | `0.000 / 0.000` |
| `Scenario_S09` (drift) | `11, 22` | `0.464 / 0.497 / 0.312 / 0.455` | `0.326 / 0.456` | Drift flagged with ambiguity warning |
| `Scenario_S10` (frozen) | `11, 22` | `0.000 / 0.000 / 0.000 / 0.000` | `0.000 / 0.000` | `0.000 / 0.343` (`SENSOR_FAULT`) |
| `Scenario_S11` (missing) | `11, 22` | `0.000 / 0.000 / 0.000 / 0.000` | `0.000 / 0.000` | `0.149 / 0.000` (`INSUFFICIENT_EVIDENCE`) |
| `Scenario_S12` (bg trend) | `11, 22` | `0.837 / 0.671 / 0.654 / 0.831` | `0.657 / 0.832` | Unmodeled regional trend exceedance |
| `S06_post_onset` (`t >= 0.5 d`) | `106, 11, 22, 33` | `0.931 / 0.931 / 0.931 / 0.919` | `0.931 / 0.919` | Unregistered extraction recall >= 0.919 |
| `Mod_S06_(60,50)_Q80` (`t >= 0.5 d`) | `106, 11, 22, 33` | `0.858 / 0.913 / 0.225 / 0.852` | `0.242 / 0.866` | Physics+Stat drive Hybrid recall >= 0.85 |
| `Weak_S06_(80,80)_Q40` (`t >= 0.5 d`) | `106, 11, 22, 33` | `0.000 / 0.000 / 0.000 / 0.000` | `0.000 / 0.000` | Signal lies within uncertainty envelope |

---

## 4. Complete Post-Edit Verification Commands & Results

Executed after the final code/test edit:

- **Bytecode Syntax Check:** `.\.venv\Scripts\python.exe -m compileall -q aquatrace tests` -> exit code `0`.
- **Full Pytest Suite:** `.\.venv\Scripts\python.exe -m pytest -v` -> **`37 passed in 249.86s (0:04:09)`**, `0` failed, `0` skipped, exit code `0`.
  - Covers `tests/test_hydraulics.py` (6), `tests/test_isolation_and_causality.py` (3), `tests/test_sensors_and_simulation.py` (4), `tests/test_streamlit_ui.py` (4 including Fix 2 & Fix 3 UI AppTests), and `tests/test_uncertainty_and_detection.py` (20 including Fix 1, Fix 3, Fix 4, and all `S01`–`S12` scenarios).

---

## 5. Remaining Scientific & Operational Limitations

1. **Single-Piezometer Identifiability (`S09` / `S12`):** Strong unmodeled linear piezometer drift (`-0.20 m/d`) and strong linear regional background head decline (`-0.20 m/d`) produce bit-for-bit identical residual trajectories (`Phys=0.416, Stat=0.488, ML=0.615, Hyb=0.413`) at a single piezometer and remain fundamentally indistinguishable from unmodeled pumping without multi-piezometer spatial correlation or prior drift calibration. The detector surfaces this explicitly in `alternative_explanations` and `summary` rather than claiming unique identification.
2. **Physical Detectability Floor (`Weak_S06_(80,80)_Q40`):** Weak, distant unregistered pumping whose cone of depression remains below the configured uncertainty envelope (`sigma_T`, `sigma_S`, `sigma_H0`, `sigma_struct`) yields zero alarms (`0.000`), consistent with avoiding false alarms under normal parameter uncertainty.
3. **Browser E2E Rendering:** Streamlit server/UI logic was verified programmatically via `streamlit.testing.v1.AppTest` (`4` UI tests); headless Playwright/Chromium WebGL inspection of Plotly 3D surfaces was not executed in this remediation pass.
4. **Aquifer Scope:** All simulation and expected-response physics remain bounded to homogeneous, isotropic, confined Theis analytical assumptions; no empirical groundwater dataset or physical hardware integration exists.

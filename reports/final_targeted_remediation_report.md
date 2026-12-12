# AquaTrace Digital Twin — Final Targeted Remediation Report

**Repository:** `aquatrace_digital_twin`  
**Scope:** Strictly targeted fixes for the two defects identified in [post_remediation_independent_audit.md](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/reports/post_remediation_independent_audit.md), without modifying physics, baseline integrity, recovery UI, or five-layer isolation architecture.  
**Post-Edit Test Suite:** `.\.venv\Scripts\python.exe -m pytest -v` — **39 passed in 479.99s (0:07:59)**, `0` failed, `0` skipped.

---

## 1. Root Causes & Changes Implemented

### 1.1 Fix 1 — Controller Context Signature & ML Readiness Reset ([aquatrace/ui/state.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/ui/state.py))

- **Root Cause:** `DigitalTwinController._context_signature()` previously included only `(transmissivity, storativity, initial_head_m, baseline_mode, monitored_wells (id, x, y), piezometers (id, x, y))`, omitting `duration_days`, `timestep_days`, `measured_baseline_window_days`, `aquifer.thickness_m`, `aquifer.effective_porosity`, `random_seed`, well radii / sampling intervals, and piezometer sampling intervals. Because `ensure_ml_and_fingerprints()` early-returned whenever `_ml_trained_for_signature == sig and ml_status != "UNINITIALIZED"`, transitioning the same controller from a short deferred run (`duration_days=0.10, timestep_days=0.05` -> `DEFERRED_INSUFFICIENT_SAMPLES`) to a longer valid configuration (`duration_days=3.0`) left `ml_status` permanently locked at `DEFERRED_INSUFFICIENT_SAMPLES` and `anomaly_models=None`. Conversely, `_init_run()` did not reset `self.ml_status = "UNINITIALIZED"` / `self.anomaly_models = None` when `!reuse_ml`.
- **Implementation:**
  - Expanded `_context_signature()` to include `transmissivity_m2_per_day`, `storativity`, `initial_head_m`, `thickness_m`, `effective_porosity`, `duration_days`, `timestep_days`, `baseline_mode`, `measured_baseline_window_days`, `self.config.random_seed`, monitored well `(well_id, x_m, y_m, effective_radius_m, flow_sampling_interval_days)`, and piezometer `(piezometer_id, x_m, y_m, sampling_interval_days)`.
  - Reset `self.anomaly_models = None` and `self.ml_status = "UNINITIALIZED"` inside `_init_run()` whenever `!reuse_ml`, ensuring `ml_status` is never marked `READY` unless `AnomalyModelBundle.try_fit_on_training_episodes()` returns a fitted model bundle.
  - Updated episode budget passed in `ensure_ml_and_fingerprints()` to `n_episodes=30` and `train_step_days = max(0.025, dt_sim)`.

### 1.2 Fix 2 — Isolation Forest Validation Threshold Stabilization ([aquatrace/detection/ml_models.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/ml_models.py))

- **Root Cause:** Threshold calibration previously drew `n_episodes=15` (only `5` groups -> `9` train / `3` validation / `3` test episodes) using unstratified random draws and took a single empirical `np.quantile(val_scores, 0.99)` over ~`240–300` temporally autocorrelated points from just `3` validation episodes (`1` group). When one validation episode happened to draw an edge combination of `T/S` uncertainty, noise, or background trend not well covered in the `9` train episodes, `iforest_threshold` swung across `[-0.05545, +0.07207]` across seeds, collapsing standalone `IsolationForest` recall on Default `S06` (`Q=240`) from `1.0000` (`seed=11`) down to `0.3441` (`seed=106`), `0.1881` (`seed=42`), and `0.1609` (`seed=33`), and `0.0000` on Moderate `S06` (`Q=80`).
- **Implementation & Statistical Basis:**
  - **Stratified, Group-Balanced Normal Episode Pool (`n_episodes=30`, `group_size=2` -> `15` independent groups):** Balanced pumping rates, noise bands (`0.003–0.055 m`), `T ±18%`, `S ±25%`, and mild linear trends (`[-0.035, +0.035] m/d`) across permuted groups so no single group concentrates all boundary stress cases while keeping complete episode-group isolation (`split_episodes_train_val_test` yields **`16` training episodes (`8` groups), `8` independent validation episodes (`4` groups, `~648` vectors), and `6` held-out test episodes (`3` groups)**).
  - **Forest Stabilization:** Increased `IsolationForest` ensemble size to `n_estimators=250` with `max_samples=min(512, len(x_train))`.
  - **Episode-Level Block-Bootstrap Quantile Calibration (`val_block_bootstrap_q96`):** Computed exclusively on held-out `val_episodes` (zero test or ground-truth data). Resamples whole validation episodes `B=200` times deterministically (`default_rng(seed + 17)`) to respect intra-episode temporal autocorrelation and takes the median of the `96th` percentile (`q=0.96`), estimating the `~4%` empirical false-positive tail without allowing a single validation episode's startup outlier to inflate the threshold. Documented via `MLModelMetadata.threshold_calibration_method`.

---

## 2. Files Changed

| File | Scope of Change |
| :--- | :--- |
| [aquatrace/ui/state.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/ui/state.py) | Expanded `_context_signature()`, reset `anomaly_models`/`ml_status` on non-reusable context transitions in `_init_run()`, and passed `n_episodes=30, step_days=max(0.025, dt_sim)`. |
| [aquatrace/detection/ml_models.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/ml_models.py) | Stratified `generate_varied_normal_episodes(n_episodes=30)` across `15` two-episode groups, updated `split_episodes_train_val_test()` (`4` val groups / `8` val episodes), increased `IsolationForest` to `250` trees / `512` samples, implemented deterministic `val_block_bootstrap_q96` calibration on `val_episodes`, and added `threshold_calibration_method` metadata. |
| [tests/test_uncertainty_and_detection.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/tests/test_uncertainty_and_detection.py) | Added `test_controller_context_signature_retries_ml_across_duration_and_switch_transitions` (Fix 1) and `test_iforest_validation_block_bootstrap_threshold_stability_and_s06_sensitivity` (Fix 2). |

---

## 3. Regression Tests Added

1. `test_controller_context_signature_retries_ml_across_duration_and_switch_transitions` ([tests/test_uncertainty_and_detection.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/tests/test_uncertainty_and_detection.py#L364-L404)):
   - Initializes controller with `S02`, `duration_days=0.10`, `timestep_days=0.05` -> asserts `DEFERRED_INSUFFICIENT_SAMPLES`, `anomaly_models is None`, not `READY`.
   - Transitions same controller to `duration_days=3.0` -> asserts signature changes, `ml_status` resets to `UNINITIALIZED` before stepping, retries ML on `step_once()`, and reaches `READY`.
   - Reverses transition back to `duration_days=0.10` -> confirms deferred status (`anomaly_models is None`) without reusing stale `READY` model.
   - Switches to `S06`, verifies distinct `model_version`, runs 5 steps, calls `reset()`, and confirms exact deterministic replay.
2. `test_iforest_validation_block_bootstrap_threshold_stability_and_s06_sensitivity` ([tests/test_uncertainty_and_detection.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/tests/test_uncertainty_and_detection.py#L407-L444)):
   - Verifies `n_val_episodes == 8`, disjoint `group_id` splits across train/val/test, deterministic equality of repeated fits, `threshold_calibration_method == "val_block_bootstrap_q96"`, and on `S06` across seeds `(11, 33, 106)` asserts standalone `IForest` recall `>= 0.90`, `IForest` FPR `== 0.0`, and `Hybrid` recall `>= 0.95`.

---

## 4. Before / After Quantitative Verification Results

### 4.1 Threshold Stability & `S06` Multi-Seed Evaluation (`seeds = 11, 22, 33, 42, 106`, `t_onset = 0.60 d`)

- **Validation Episodes (`n_val`):** Increased from `3` (`1` group) to **`8` (`4` independent groups)** per fit.
- **Per-Seed Threshold (`val_block_bootstrap_q96`):**
  - `seed=11`: `-0.05773` (was `-0.05545`)
  - `seed=22`: `+0.00573` (was `+0.07207`)
  - `seed=33`: `-0.04399` (was `+0.05460`)
  - `seed=42`: `-0.04372` (was `+0.04440`)
  - `seed=106`: `-0.05858` (was `+0.05904`)
- **Threshold Range & Spread:** Reduced from `[-0.05545, +0.07207]` (range `0.12752`) to **`[-0.05858, +0.00573]` (range `0.06431`, std `0.02358`)**.

#### Standalone `IsolationForest` & `Hybrid` Comparison Across `S06` Variants

| Scenario (`seeds = 11, 22, 33, 42, 106`) | Before IForest Rec (Min) | After IForest Prec / Rec (Min) / FPR / Lat | After Hybrid Prec / Rec (Min) / FPR / Lat |
| :--- | :--- | :--- | :--- |
| **Default `S06` `(30,15) Q=240`** | `0.1609–1.0000` (mean `0.3608` across `106,11,22,33`) | `1.0000` / **`0.9990` (`0.9975`)** / `0.0000` / `0.0014 d` | `1.0000` / **`0.9851` (`0.9851`)** / `0.0000` / `0.0208 d` |
| **Moderate `S06` `(60,50) Q=80`** | `0.0000` (`0.0000`) | `1.0000` / **`0.5470` (`0.0000`)** / `0.0000` / `0.1797 d` | `1.0000` / **`0.8168` (`0.7946`)** / `0.0000` / `0.2569 d` |
| **Weak `S06` `(80,80) Q=40`** | `0.0000` (`0.0000`) | `1.0000` / `0.0005` (`0.0000`) / `0.0000` / `1.3333 d` | `N/A` / `0.0000` (`0.0000`) / `0.0000` / `N/A` |

- Note on Moderate `S06`: Standalone `IsolationForest` scored `0.933, 0.908, 0.886` recall on seeds `11, 42, 106` and `0.000 / 0.007` on seeds `22 / 33` (zero false positives on all 5 seeds), while Hybrid detection remained consistent at `0.7946–0.8320` across all 5 seeds. Weak `S06` remains within the physical uncertainty envelope (`0.0000` Hybrid alarms).

### 4.2 High-Noise, Drift & Background-Trend Generalization (`S02` base, seeds `11, 22, 33, 42`)

| Condition | Mean (Phys / Stat / ML / Hybrid) | Worst Seed (ML / Hybrid) | Notes |
| :--- | :--- | :--- | :--- |
| `Noise_0.025m` | `0.0000 / 0.0000 / 0.0009 / 0.0000` | `0.0035 / 0.0000` | Innovation/noise normalization preserved |
| `Noise_0.050m` | `0.0004 / 0.0000 / 0.0052 / 0.0000` | `0.0139 / 0.0000` | Zero Hybrid false positives across all seeds |
| `Mild_drift_-0.04m/d` | `0.0000 / 0.0000 / 0.0000 / 0.0000` | `0.0000 / 0.0000` | Zero false alarms |
| `Mild_drift_-0.05m/d` | `0.0000 / 0.0000 / 0.0000 / 0.0000` | `0.0000 / 0.0000` | Zero false alarms |
| `Strong_drift_-0.20m/d` | `0.4211 / 0.4064 / 0.3159 / 0.4185` | `0.6412 / 0.4281` | Single-piezometer ambiguity disclosed |
| `Bg_trend_-0.20m/d` | `0.4211 / 0.4064 / 0.3159 / 0.4185` | `0.6412 / 0.4281` | Identical response on 1 piezometer |

---

## 5. Complete Verification Suite Results

Executed after the final code and test edits:

- **Syntax / Bytecode Compilation:** `.\.venv\Scripts\python.exe -m compileall -q aquatrace tests` -> exit code `0`.
- **Full Pytest Suite:** `.\.venv\Scripts\python.exe -m pytest -v` -> **`39 passed in 479.99s (0:07:59)`**, `0` failed, `0` skipped:
  - `tests/test_hydraulics.py` (6 passed)
  - `tests/test_isolation_and_causality.py` (3 passed — includes future-data causality & 5-layer isolation)
  - `tests/test_sensors_and_simulation.py` (4 passed)
  - `tests/test_streamlit_ui.py` (4 passed)
  - `tests/test_uncertainty_and_detection.py` (22 passed — includes `S01`–`S12` safety, Fix 1–4 regression tests, and both new targeted remediation tests)

---

## 6. Remaining Limitations & Next Step Recommendation

1. **Moderate Borderline `S06` (`Q=80` at `(60,50)`) Standalone ML Variance:** While Default `S06` (`Q=240`) now achieves `0.9975–1.0000` standalone `IsolationForest` recall across all 5 seeds (`11, 22, 33, 42, 106`), Moderate `S06` (`3–4 sigma_R` borderline extraction) still shows `0.000–0.933` standalone `IsolationForest` recall depending on training-seed boundary positioning relative to mild background-trend normal episodes (with `Hybrid` reliably covering `0.7946–0.8320`).
2. **Single-Piezometer Identifiability:** Strong linear drift (`-0.20 m/d`) and unmodeled linear background decline (`-0.20 m/d`) remain mathematically indistinguishable at a single piezometer and continue to surface alternative physical explanations rather than definitive root-cause attribution.
3. **Browser E2E WebGL Inspection:** Streamlit server/UI logic is verified via `AppTest`; headless Chromium/Playwright browser rendering of 3D WebGL surfaces remains unexecuted.
4. **Recommendation:** Conduct a fresh strictly read-only independent audit verifying both targeted fixes (`state.py` context signature transitions and `ml_models.py` `val_block_bootstrap_q96` threshold calibration) prior to running final Stage 3 acceptance. Do not declare project acceptance or deploy prior to that verification.

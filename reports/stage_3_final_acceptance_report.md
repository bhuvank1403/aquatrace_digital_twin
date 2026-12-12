# AquaTrace Digital Twin — Stage 3 Final End-to-End Acceptance Report

**Overall Verdict:** **PASS WITH LIMITATIONS**  
**Acceptance Mode:** Strictly Read-Only End-to-End Verification  
**Deployment / Field Readiness:** **Ready for controlled software/scientific demonstration only; NOT ready for field testing or operational deployment.**  
**Browser / WebGL Status:** **NOT VERIFIED** (Playwright absent; Chrome DevTools unavailable — `AppTest` was not substituted)

---

## 1. Baseline Integrity & Repository State

- **Previous Audit Report Verified:** [independent_targeted_remediation_audit.md](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/reports/independent_targeted_remediation_audit.md) exists (`True`).
- **Git Status:** Repository initialized (`.git` present, `git status --short` exit code `0`, untracked initial workspace tree prior to any commit: `.gitignore`, `README.md`, `app.py`, `aquatrace/`, `docs/`, `pyproject.toml`, `reports/`, `requirements.txt`, `tests/`).
- **SHA-256 Integrity Check (Before vs. After All Stage 3 Execution):**
  - Tracked files before Stage 3 tests: **`77`**
  - Tracked files after Stage 3 tests (prior to writing this report): **`77`**
  - `ADDED=[]`, `REMOVED=[]`, `CHANGED=[]` (zero source, test, configuration, model, threshold, or dataset modifications).

---

## 2. Stage 3 Acceptance Criterion Matrix

| Category | Acceptance Criterion | Verdict | Observed Evidence |
| :--- | :--- | :--- | :--- |
| **2A. Causal Baseline** | `S02` pre-pumping (`window=0.40 d`, pump at `0.25 d`) freezes near `45 m`; `t=0` pumping -> `UNAVAILABLE_BASELINE`; missing/stale & multiwell `S04` causality | **PASS** | `S02` locked at `45.001889 m` (`final_R=+0.006545 m`, `max |R|=0.016374 m`); `t=0` -> `100% UNAVAILABLE_BASELINE`; missing flow/stale excluded (`locked=45.15 m`); `S04` locked at `44.999103 m` (`invariant=True`). |
| **2B. Recovery UI** | Incomplete `RecoveryAssessment` states (`recovery_percentage=None`, missing `t50/80/90`, `forecast_available=False`, `UNAVAILABLE`, `RECOVERED`) render without crashing | **PASS** | `0` exceptions across all 4 states in live `AppTest`; displays `'Recovery %: Unavailable (cessation reference absent/negligible) | t50=N/A, t80=N/A, t90=N/A'` and explicit unavailable labels. |
| **2C. Coarse Timestep & ML Readiness** | `dt=0.05 d`, `dur=0.10 d`, `short->long->short` transitions, deferred retry, no stale `READY` | **PASS** | `dt=0.05 d`: `READY (iforest-655125fe)`, `NORMAL` (`41` steps); `dur=0.10 d`: `DEFERRED_INSUFFICIENT_SAMPLES (0 < 20)`; `short->long`: resets `UNINITIALIZED` -> retries `READY`; `long->short`: clears model back to `DEFERRED`. |
| **2D. Default `S06` Detection & Uncertainty** | `(30,15) Q=240` across seeds `11, 22, 33, 42, 106`; nonzero uncertainty & outage abstention | **PASS** | `S02` `sigma_R=0.08562 m` (`exp=0.08537, obs=0.00655`); `S11` `uncertainty_available=False` (`86/577` steps); Default `S06` `Hybrid` `Prec=1.0000, Rec=0.9851, FPR=0.0000, Lat=0.0208 d`; `IForest` `Prec=1.0000, Rec=0.9975–1.0000 (mean 0.9990), FPR=0.0000`. |
| **2D. Moderate & Weak `S06`** | `(60,50) Q=80` & `(80,80) Q=40` sensitivity + abstention across seeds | **PASS WITH LIMITATIONS** | Moderate `S06`: `Hybrid` `Prec=1.0000, Rec=0.7946–0.8317, FPR=0.0000`; standalone `IForest` spans `0.0000–0.9332` across seeds. Weak `S06`: `Hybrid` `0.0000` (abstains inside uncertainty floor); `IForest` `0.0000–0.0025`. |
| **2E. Noise, Drift & Background Trends** | Noise `0.025/0.050 m`, mild drift `-0.04/-0.05 m/d`, strong `-0.20 m/d` drift & trend across seeds `11, 22, 33, 42, 106` | **PASS WITH LIMITATIONS** | `Noise 0.025/0.050 m` (`IF mean 0.0007/0.0042`, `Hyb=0.0000`); `Mild drift -0.04/-0.05` (`0.0000` all seeds); `-0.20 m/d` drift & bg trend produce identical `Hybrid 0.4107–0.4281` with explicit non-identifiability alternative explanations. |
| **2F. Physics & Isolation** | Theis vs `quad`, superposition & recovery, Darcy vs pore velocity, 5-layer isolation, Op vs Truth 3D | **PASS** | `theis_err=6.66e-16`, `superpos_err=0.00e+00`, `darcy_err=0.00e+00`, `pore_err=0.00e+00`, `hidden_in_op=False`, `hidden_in_tr=True`. |
| **3. UI & Export Flows (`AppTest`)** | Config submit, `S03`/`S06`/`S11` execution, recovery, missing-data UI, CSV/JSON/Scenario exports | **PASS** | `0` exceptions across all flows (`T=135.0`, `measured_pre_pumping`; `S03` `721` steps `ACTIVE_RECOVERY`; `S06` `577` steps; `S11` `86` `INSUFFICIENT_EVIDENCE`); valid CSV (`577` rows) & JSON (`recall=0.9851`, legal disclaimer present). |
| **4. Live Browser / WebGL Verification** | Launch Streamlit in real Chromium/Playwright, verify 3D WebGL canvas & console logs | **NOT VERIFIED** | `playwright` package absent (`False`), no Chrome/Edge on `PATH`, Chrome DevTools failed (`DevToolsActivePort` ENOENT). |
| **5. Compile & Complete Pytest Suite** | `compileall` and full `pytest -v` | **PASS** | `COMPILEALL_EXIT=0`; `PYTEST_EXIT=0`, **`39 passed in 353.19s (0:05:53)`**, `0` failed, `0` skipped. |

---

## 3. Detailed Quantitative Results

### 3.1 Per-Seed `S06` Evaluation (`seeds = 11, 22, 33, 42, 106`, `t_onset = 0.60 d`)

#### Default `S06` — `(30, 15), Q = 240 m^3/day`

| Seed | Threshold (`val_block_bootstrap_q96`) | IForest (Prec / Rec / FPR / Lat) | Hybrid (Prec / Rec / FPR / Lat) |
| :--- | :--- | :--- | :--- |
| `11` | `-0.05773` | `1.0000 / 0.9975 / 0.0000 / 0.0035 d` | `1.0000 / 0.9851 / 0.0000 / 0.0208 d` |
| `22` | `+0.00573` | `1.0000 / 0.9975 / 0.0000 / 0.0035 d` | `1.0000 / 0.9851 / 0.0000 / 0.0208 d` |
| `33` | `-0.04399` | `1.0000 / 1.0000 / 0.0000 / 0.0000 d` | `1.0000 / 0.9851 / 0.0000 / 0.0208 d` |
| `42` | `-0.04372` | `1.0000 / 1.0000 / 0.0000 / 0.0000 d` | `1.0000 / 0.9851 / 0.0000 / 0.0208 d` |
| `106` | `-0.05858` | `1.0000 / 1.0000 / 0.0000 / 0.0000 d` | `1.0000 / 0.9851 / 0.0000 / 0.0208 d` |

#### Moderate `S06` — `(60, 50), Q = 80 m^3/day`

| Seed | Threshold | IForest (Prec / Rec / FPR / Lat) | Hybrid (Prec / Rec / FPR / Lat) |
| :--- | :--- | :--- | :--- |
| `11` | `-0.05773` | `1.0000 / 0.9332 / 0.0000 / 0.0938 d` | `1.0000 / 0.8317 / 0.0000 / 0.2361 d` |
| `22` | `+0.00573` | `NaN / 0.0000 / 0.0000 / NaN` | `1.0000 / 0.8094 / 0.0000 / 0.2674 d` |
| `33` | `-0.04399` | `1.0000 / 0.0074 / 0.0000 / 0.3368 d` | `1.0000 / 0.7946 / 0.0000 / 0.2882 d` |
| `42` | `-0.04372` | `1.0000 / 0.9084 / 0.0000 / 0.1285 d` | `1.0000 / 0.8193 / 0.0000 / 0.2535 d` |
| `106` | `-0.05858` | `1.0000 / 0.8861 / 0.0000 / 0.1597 d` | `1.0000 / 0.8292 / 0.0000 / 0.2396 d` |

#### Weak `S06` — `(80, 80), Q = 40 m^3/day`

- Seeds `11, 22, 33, 42`: `IForest` (`NaN / 0.0000 / 0.0000 / NaN`), `Hybrid` (`NaN / 0.0000 / 0.0000 / NaN`).
- Seed `106`: `IForest` (`1.0000 / 0.0025 / 0.0000 / 1.3333 d`), `Hybrid` (`NaN / 0.0000 / 0.0000 / NaN`).

### 3.2 Noise, Drift & Background-Trend Scenarios (`S02` base, seeds `11, 22, 33, 42, 106`)

| Scenario | IForest Flagged Rate (`11, 22, 33, 42, 106`) | IForest Mean / Max | Hybrid Flagged Rate (`11, 22, 33, 42, 106`) | Hybrid Mean / Max | Physical Classification |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `Noise 0.025 m` | `[0.0035, 0.0, 0.0, 0.0, 0.0]` | `0.0007 / 0.0035` | `[0.0, 0.0, 0.0, 0.0, 0.0]` | `0.0000 / 0.0000` | Detectable normal noise |
| `Noise 0.050 m` | `[0.0139, 0.0, 0.0035, 0.0035, 0.0]` | `0.0042 / 0.0139` | `[0.0, 0.0, 0.0, 0.0, 0.0]` | `0.0000 / 0.0000` | Detectable high noise |
| `Mild drift -0.04 m/d` | `[0.0, 0.0, 0.0, 0.0, 0.0]` | `0.0000 / 0.0000` | `[0.0, 0.0, 0.0, 0.0, 0.0]` | `0.0000 / 0.0000` | Within uncertainty margin |
| `Mild drift -0.05 m/d` | `[0.0, 0.0, 0.0, 0.0, 0.0]` | `0.0000 / 0.0000` | `[0.0, 0.0, 0.0, 0.0, 0.0]` | `0.0000 / 0.0000` | Within uncertainty margin |
| `Strong drift -0.20 m/d` | `[0.6049, 0.0, 0.0173, 0.6412, 0.5598]` | `0.3646 / 0.6412` | `[0.4159, 0.4281, 0.4194, 0.4107, 0.4159]` | `0.4180 / 0.4281` | **Non-identifiable on 1 pz** |
| `Bg trend -0.20 m/d` | `[0.6049, 0.0, 0.0173, 0.6412, 0.5598]` | `0.3646 / 0.6412` | `[0.4159, 0.4281, 0.4194, 0.4107, 0.4159]` | `0.4180 / 0.4281` | **Non-identifiable on 1 pz** |

---

## 4. Physics, UI, Export & Browser Verification Summary

- **Physics & Isolation:** Numerical comparison matches analytical `scipy.integrate.quad` (`6.66e-16`), analytical multi-well shutdown/recovery superposition (`0.00e+00`), Darcy flux `q = -K * grad(H)` (`0.00e+00`), and pore velocity `v = q / n_e` (`0.00e+00`). Finite 3D grid (`[-100, 100] m`) remains strictly a display window over the laterally infinite Theis domain, operational 3D omits `well_b`, and Layer A truth remains isolated from Layer C/D.
- **UI & Exports (`AppTest`):** End-to-end execution across configuration form submission (`T=135.0`, `measured_pre_pumping`), `S03` (`ACTIVE_RECOVERY`), `S06` (`POSSIBLE_UNEXPLAINED_DRAWDOWN`), and `S11` (`86` `INSUFFICIENT_EVIDENCE` steps) passed with `0` exceptions. Exports generated valid CSV (`577` rows), structured evaluation JSON (`recall=0.9851`, explicit non-legal-proof / non-empirical disclaimer), and scenario JSON (`S06`).
- **Browser / WebGL Rendering:** **NOT VERIFIED.** Playwright is not installed (`PLAYWRIGHT_PKG=False`), Chromium/Edge is absent from `PATH`, and the Chrome DevTools browser subagent failed to attach (`DevToolsActivePort` ENOENT).

---

## 5. Final Regression Suite & Integrity Check

- `.\.venv\Scripts\python.exe -m compileall -q aquatrace tests` -> **`COMPILEALL_EXIT=0`**
- `.\.venv\Scripts\python.exe -m pytest -v` -> **`PYTEST_EXIT=0`**, **`39 passed in 353.19s (0:05:53)`**, `0` failed, `0` skipped.
- **File Integrity Verification:** SHA-256 hashes of all `77` pre-Stage-3 files remained identical (`ADDED=[]`, `REMOVED=[]`, `CHANGED=[]`) before creating this report.

---

## 6. Remaining Limitations & Readiness Determination

1. **Browser / WebGL Unverified:** Live client-side WebGL rendering of Plotly 3D surfaces, browser console diagnostics, and viewport responsiveness remain unverified in a real browser engine.
2. **ML Validation Sample Size & Borderline Sensitivity:** Standalone `IsolationForest` threshold calibration resamples `8` episodes across only `4` independent `group_id` blocks (`< 12–20` recommended groups) and exhibits `0.0000–0.9332` seed variance on borderline `3–4 sigma_R` `Moderate S06` (`Q=80`), while `Hybrid` maintains `0.7946–0.8317`.
3. **Single-Piezometer Ambiguity & Model Scope:** Strong uncalibrated drift and regional background head decline remain physically indistinguishable from unobserved extraction using a single piezometer (`alternative_explanations` surfaced cleanly; illegal extraction is never asserted). All physics remain confined, homogeneous, isotropic Theis assumptions with synthetic sensors only.
4. **Readiness Determination:** Approved with limitations for **controlled software/scientific demonstration** (pending live user-browser visual verification of Plotly 3D WebGL). **Not ready for field testing or operational deployment** without empirical hydrogeological calibration, multi-sensor spatial disambiguation, and verified live browser testing.

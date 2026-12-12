# AQUATRACE — Stage 1 Independent Read-Only Audit Report

**Overall Verdict:** **`ACCEPT STAGE 1 WITH LIMITATIONS`**  
**Audit Mode:** Strictly Read-Only (zero edits to existing source, tests, presets, configurations, datasets, or Stage 1 reports)  
**Basis:** Direct source inspection + independent Python probes + independent `compileall` & `pytest` execution (never trusting Stage 1 reports as proof)

---

## 1. Repository Integrity Verification — **`PASS`**

- **Pre-Audit Git Status (`git status --short`, exit `0`):**
  - Modified (`13`): `aquatrace/detection/expected_response.py`, `aquatrace/detection/hybrid_detector.py`, `aquatrace/detection/recovery_monitor.py`, `aquatrace/features/pipeline.py`, `aquatrace/schemas/__init__.py`, `aquatrace/schemas/aquifer.py`, `aquatrace/schemas/ground_truth.py`, `aquatrace/schemas/simulation.py`, `aquatrace/schemas/wells.py`, `aquatrace/sensors/channels.py`, `aquatrace/simulation/engine.py`, `aquatrace/simulation/observable.py`, `tests/test_sensors_and_simulation.py`
  - Untracked (`5`): `aquatrace/scenarios/presets/S13_site_two_aquifer_baseline.json`, `aquatrace/scenarios/presets/S14_site_hidden_extraction.json`, `reports/stage1_implementation_report.md`, `reports/stage1_test_results.md`, `tests/test_site_topology_and_stage1.py`
- **Tracked Files Before Audit:** `94` files hashed (`SHA-256`).
- **Protected Physics & Core Module Hashes (All Verified Byte-for-Byte Unchanged):**

| Protected Module | Pre-Audit SHA-256 | Post-Audit Status |
| :--- | :--- | :--- |
| `aquatrace/hydraulics/theis.py` | `cb406da524e455a8f867d88d6045b624e58cc38e0db96a0296ed2beff90125ce` | Unchanged |
| `aquatrace/hydraulics/superposition.py` | `3b7c3f21c3decbfaff535264573e1ac494af93103d87d083ddd955a2292d322a` | Unchanged |
| `aquatrace/hydraulics/field.py` | `e8ad8c6277bdc90d8d197253ddaaa6b8f302e50ae747a4f263add79c1b90c063` | Unchanged |
| `aquatrace/hydraulics/units.py` | `7b2d743cff54fd186723ace86d5cdf8cb7649feb74b380cc1b8b26aa1145da33` | Unchanged |
| `aquatrace/detection/uncertainty.py` | `63060edd75ebc169559db806bee917d36b8b13acd6d863698f257358a6d71184` | Unchanged |
| `aquatrace/sensors/base.py` | `31d67ecaddd2c3ad1476a4bf8babf76caa1fabae542610e85ba52e7313e84bbd` | Unchanged |
| `aquatrace/simulation/clock.py` | `56dbb60d46d1af9500c1d791040090b658451d4e52deb87496516decebc23675` | Unchanged |
| `aquatrace/simulation/integrator.py` | `ee6110eff8edd216945f0daca280a1d93ba5342654f75a48b6141755fd77a089` | Unchanged |

- **Post-Audit Confirmation:** Checked post-audit SHA-256 inventory against pre-audit snapshot (`TOTAL_AFTER = 95`, `CHANGED = []`, `REMOVED = []`, `ADDED = ['reports/stage1_independent_audit.md']`).

---

## 2. Independent Aquifer Isolation Audit (Tests A–D) — **`PASS`**

Constructed noiseless decoupled configurations (`dt = 0.025 d`, `duration = 1.5 d`) derived from two-aquifer geometry (`aq_shallow_confined` `H0 = 46.5 m`, `aq_deep_confined` `H0 = 42.0 m`):

- **Test A (Shallow Pump Only — `borewell_d = 120 m³/d`):**  
  `pz_2` (`aq_shallow`) reaches `expected_drawdown_m = 0.858080 m`; `pz_1` & `pz_3` (`aq_deep`) remain at **`min = 42.0 m, max = 42.0 m`** across all steps (zero crosstalk).
- **Test B (Deep Pumps Only — `borewell_a = 180`, `borewell_b = 140 m³/d`):**  
  `pz_1` reaches `1.517879 m` and `pz_3` reaches `1.193378 m`; shallow `pz_2` remains at **`min = 46.5 m, max = 46.5 m`** across all steps.
- **Test C (Simultaneous Pump, Stop Shallow at `0.50 d` While Deep Stays Active):**  
  At `t = 0.50 d`: `pz_2` enters `ACTIVE_RECOVERY`, while `pz_1` remains `NOT_RECOVERING`.  
  At `t = 1.50 d`: `pz_2` reaches **`RECOVERED` (`recovery_percentage = 92.69%`)**, while `pz_1` remains `NOT_RECOVERING` (`expected_drawdown_m = 0.873726 m`).
- **Test D (Staggered Shutdowns — Shallow Stops `0.40 d`, Deep Stops `0.90 d`):**  
  - `t = 0.60 d`: `pz_2 = ACTIVE_RECOVERY` (`elapsed_recovery_days = 0.20 d`), `pz_1 = NOT_RECOVERING` (`elapsed = None`).  
  - `t = 1.00 d`: `pz_2 = RECOVERED` (`90.61%`), `pz_1 = ACTIVE_RECOVERY` (`67.57%`, `elapsed = 0.10 d`).  
  - `t = 1.50 d`: `pz_2 = RECOVERED` (`94.41%`), `pz_1 = ACTIVE_RECOVERY` (`87.47%`).

---

## 3. Causal Baseline Tracking Audit — **`PASS`**

Inspected `pipeline.py:72-117, 132-227`, `expected_response.py:284-342, 468-491`, and `rolling.py:158-235` and ran staggered `measured_pre_pumping` (`window = 0.16 d`) with shallow pumping starting at `t = 0.0 d`, deep pumping at `0.20 d`/`0.30 d`, and `pz_1` water-level dropout `[0.02, 0.06] d`:
- Shallow `pz_2` (`t = 0` pumping) correctly yielded **`baseline_head_m = None` (`UNAVAILABLE_BASELINE`)**.
- Deep `pz_1` and `pz_3` remained unblocked and excluded dropout samples, locking causally at **`pz_1 = 42.0012 m`** and **`pz_3 = 42.000111 m`** (near true `42.0 m`).
- Mutating all head observations at `t > 0.16 d` to `10.0 m` produced **bit-identical** baseline values at `t = 0.16 d` across both deep piezometers (`True, True`).

---

## 4. Sensor, Well & Runtime Isolation Audit — **`PASS`**

- Inspected `channels.py:92-169`, `engine.py:155-220`, `observable.py:33-133`:
  - `water_level_monitored=False` emits `ChannelStatus.NOT_APPLICABLE`, `measured_head_m = None`, `measured_depth_to_water_m = None`, skips `VirtualSensorChannel.sample()` on the casing head sensor, and marks `quality_flags = [VALID]` when flow is valid (`[MISSING]` on flow dropout).
  - Flow telemetry, registered cumulative volume coverage, electrical telemetry, and `_ObservableWellScheduleTracker` schedule reconstruction operate normally for `borewell_a, borewell_b, borewell_d`.
  - Hidden `borewell_c` is absent from `ObservableSimulationContext` JSON (`"borewell_c" in ctx_s == False`), absent from `TelemetryFrame` history (`"borewell_c" in tel_s == False`), and omitted from `220.0` string serialization (`"220.0" in ctx_s == False`).
  - Layer A runtime `TypeError` guards and Pydantic `extra="forbid"` remain verified in `test_isolation_and_causality.py`.
  - Note: `GroundTruthSnapshot.true_heads_m` still records the Layer A physical aquifer head at `(w.x_m, w.y_m)` for monitored pumping wells (`engine.py:157`); this never enters Layer B telemetry when `water_level_monitored=False`.

---

## 5. Flow `zero_cutoff = 2.0` Audit — **`PASS WITH LIMITATIONS`**

Inspected `sensors/base.py:107-110` (`if self.config.zero_cutoff > 0.0 and val < self.config.zero_cutoff and float(true_value) == 0.0: val = 0.0`) and tested four probe cases:
1. **Quiescent Flow with Noise (`true_value = 0.0`, `noise_std = 0.5`, `zero_cutoff = 2.0`, `500` steps):** `0 / 500` nonzero readings (`max = 0.0 m³/d`). Eliminates false pre-pumping interruption during `S13`/`S14` resting baselines.
2. **Genuine Low-Rate Pumping (`true_value = 1.5 m³/d < 2.0`, `noise_std = 0.5`):** **Not suppressed** (`mean = 1.459 m³/d`, `0 / 100` clamped zeros) because `base.py:109` requires `float(true_value) == 0.0`.
3. **Bias (`bias = +1.5 m³/d`, `true_value = 0.0`):** Masked completely (`mean = 0.0`, `50/50` clamped to `0.0`).
4. **Gradual Drift (`drift = +4.0 m³/d/day`, `true_value = 0.0`):** Held silently at `0.0` from `t = 0.0` through `0.45 d`, then jumps discontinuously from `0.0` to `2.0` at `t = 0.50 d`.

**Assessment:** Operationally defensible (`4 * sigma`) to prevent Gaussian zero-flow chatter in synthetic `S13`/`S14`, with the documented limitation that it masks quiescent `< 2.0 m³/d` positive flow-sensor bias/early drift and relies on Layer A `true_value == 0.0` gating inside `base.py`.

---

## 6. Independent `S13` and `S14` Verification — **`PASS`**

Loaded `aquatrace/scenarios/presets/S13_site_two_aquifer_baseline.json` and `S14_site_hidden_extraction.json` directly from JSON and verified `SimulationConfig.model_validate()`:

- **`S13` (`577` steps, `t_end = 2.0 d`):**
  - `pz_1` (`aq_deep`): `obs=41.827, exp=41.8296, R=+0.0026, sig=0.0282, state=NORMAL, fpr=0.0`
  - `pz_2` (`aq_shallow`): `obs=45.825, exp=45.8272, R=+0.0022, sig=0.0671, state=NORMAL, fpr=0.0`
  - `pz_3` (`aq_deep`): `obs=41.829, exp=41.8300, R=+0.0010, sig=0.0281, state=NORMAL, fpr=0.0`
- **`S14` (`577` steps, `t_end = 2.0 d`, hidden `borewell_c = 220 m³/d` at `t = 0.60 d`):**
  - `pz_3` (`aq_deep`, `r = 18.0 m`): `obs=39.480, exp=40.7493, R=+1.2693, sig=0.1183, state=POSSIBLE_UNEXPLAINED_DRAWDOWN, Prec=1.0, Rec=0.9851, FPR=0.0, Latency=0.0208 d`
  - `pz_1` (`aq_deep`, `r = 80.6 m`): `obs=39.583, exp=40.4250, R=+0.8420, sig=0.1510, state=POSSIBLE_UNEXPLAINED_DRAWDOWN, Prec=1.0, Rec=0.9480, FPR=0.0, Latency=0.0729 d`
  - `pz_2` (`aq_shallow`, isolated): `obs=45.821, exp=45.8285, R=+0.0075, sig=0.0670, state=NORMAL, Rec=0.0, FPR=0.0`

All values match `reports/stage1_test_results.md` identically.

---

## 7. Legacy `S01`–`S12` Regression Audit — **`PASS`**

Executed all 12 legacy presets (`S01`–`S12`) independently:
- **`S01`–`S05`, `S07`–`S08`:** `FPR = 0.0` (`NORMAL` end state).
- **`S06` (`pz_1`, `577` steps):** `exp = 44.1292 m`, `obs = 42.860 m`, `R = +1.2692 m`, `sig = 0.0862 m`, `Rec = 0.985149`, `FPR = 0.0` — **exact match** to pre-Stage-1 Stage 3 values.
- **`S09` (`-0.2` drift):** `R = +0.5660 m` (`POSSIBLE_UNEXPLAINED_DRAWDOWN`, `fpr = 0.4662` — non-identifiability matches prior baseline).
- **`S10` (frozen WL):** `198` `SENSOR_FAULT` steps, `fpr = 0.0`.
- **`S11` (missing telemetry):** `86` `INSUFFICIENT_EVIDENCE` steps, `fpr = 0.0`.
- **`S12` (background trend):** `R = +0.4090 m`, `fpr = 0.8267`.
- **Minor documented change:** `PointExpectedResponseAndResidual.notes` now appends `"Aquifer: <aq_id>"`, and `tests/test_sensors_and_simulation.py:105` checks `len(ids) >= 12` to accommodate `S13`/`S14`.

---

## 8. Architecture, Scientific & Unmodified Downstream Audit — **`PASS WITH LIMITATIONS`**

Inspected all 12 modified Stage 1 modules plus Stage 2/UI touchpoints (`ml_models.py`, `ui/state.py`):
- **Verified Clean inside Stage 1 Scope:** Zero global pooling of aquifer baseline/flow/recovery inside `pipeline.py`, `expected_response.py`, `recovery_monitor.py`, or `engine.py`; zero hidden ground-truth leaks; clean separation of illustrative `GeologicalStratumSpec` (`is_hydraulically_solved=False`) from confined `AquiferLayerSpec` (`is_hydraulically_solved=True`).
- **Independently Discovered Architectural Defect / Limitation for Stage 2 Tracking (in untouched Stage 3 files):**
  1. **Cross-Aquifer ML Training Contamination (`aquatrace/detection/ml_models.py:198-234`):** When `DigitalTwinController` loads two-aquifer `S13`/`S14`, `generate_varied_normal_episodes()` simulates synthetic episodes inside a single default-layer `AquiferConfig` (putting Shallow `borewell_d` in the same aquifer as Deep `pz_1`), while evaluating `ExpectedHydraulicResponseEngine` under two-aquifer `det_ctx` (where `borewell_d` does NOT contribute to `pz_1`). On `S14`, this inflated `robust_stat_mad_scale` from `0.04043 m` (`S06`) to **`0.18856 m` (~4.7x)** and shifted `iforest_threshold` from `-0.05858` (`S06`) to **`-0.00500`**, causing `IsolationForest` to output **`False` (`score = -0.0905`)** on `pz_3` despite `physics_z = +10.7282`. *(Hybrid detection still succeeded via `physics_z`.)*
  2. **Controller Context Signature Gap (`aquatrace/ui/state.py:67-98`):** `_context_signature()` does not yet include `solved_aquifers`, `w.aquifer_layer_id`, `w.water_level_monitored`, or `p.aquifer_layer_id`. *(UI/controller updates were excluded from Stage 1 and must be added before enabling multi-aquifer controller/UI workflows in Stage 2/3.)*

---

## 9. Complete Independent Verification Execution — **`PASS`**

- `.\.venv\Scripts\python.exe -m compileall -q aquatrace tests` → **`COMPILEALL_EXIT = 0`**
- `.\.venv\Scripts\python.exe -m pytest -v` → **`PYTEST_EXIT = 0`**, **`49 passed in 650.74s (0:10:50)`**, `0 failed`, `0 skipped`.

---

## 10. Section Verdicts & Overall Determination

| Audit Section | Verdict |
| :--- | :--- |
| 1. Repository Integrity | **PASS** |
| 2. Aquifer Isolation (Tests A–D) | **PASS** |
| 3. Causal Baseline Tracking | **PASS** |
| 4. Sensor, Well & Runtime Isolation | **PASS** |
| 5. Flow `zero_cutoff = 2.0` | **PASS WITH LIMITATIONS** |
| 6. Independent `S13` / `S14` Verification | **PASS** |
| 7. Legacy `S01`–`S12` Regression | **PASS** |
| 8. Architecture & Scientific Audit | **PASS WITH LIMITATIONS** |
| 9. `compileall` & Full `pytest` Suite | **PASS** |

**Overall Verdict:** **`ACCEPT STAGE 1 WITH LIMITATIONS`**

**Stage 2 Gate Note:** Stage 1 schema, sensor, simulation, feature, and physics-residual foundations are verified ready. Before exposing `S13`/`S14` in the UI/controller or expanding ML in later stages, Stage 2/3 must address `DigitalTwinController._context_signature()` and prevent `generate_varied_normal_episodes()` from pooling decoupled aquifers (or mark multi-aquifer ML `UNAVAILABLE_MULTI_AQUIFER` while deterministic rule-based segmentation leads, per Stage 0).

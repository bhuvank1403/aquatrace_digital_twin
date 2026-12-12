# AquaTrace Digital Twin — Demonstration Scenario Specification

**Phase:** Phase 4 — Demonstration Readiness (Stage 3 Baseline Frozen)  
**Recommended Scenario:** **`S06` (`S06_unregistered_extraction.json`) — Registered + Unregistered Extraction**  
**Source Configuration File:** [S06_unregistered_extraction.json](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/scenarios/presets/S06_unregistered_extraction.json)

---

## 1. Selection Rationale

Among all 12 verified preset scenarios (`S01`–`S12`), **`S06`** is the sole existing preset that directly satisfies every requirement for a scientifically honest two-well demonstration without modifying the frozen physics, ML, or scenario codebase:
1. Contains **two pumping wells** (`well_a` registered/monitored and `well_b` unmonitored/hidden from operational telemetry).
2. Establishes an initial resting baseline (`t ∈ [0.0, 0.1) d`), followed by **registered pumping alone** (`t ∈ [0.1, 0.6) d`) so expected head matches observed head cleanly before the hidden stress.
3. Introduces a **second hidden extraction event** (`well_b` at `t = 0.60 d`) absent from Layer B/C/D inputs.
4. Observes the combined confined-aquifer drawdown at **`pz_1` (`(5, 10) m`)**, yielding causal residual growth (`R_head` reaching `+1.2692 m` vs `sigma_R = 0.0862 m`) and clean multi-method detection (`Hybrid` `Recall = 0.9851`, `FPR = 0.0000`, `Latency = 0.0208 d`).
5. Separates operational inference (`Operational Mode`) cleanly from ground truth (`Simulation Ground Truth Mode`, `Evaluation & Reporting` Layer E), while presenting explicit alternative physical explanations.

---

## 2. Exact Verified Configuration Values (`S06`)

### 2.1 Simulation Timing & Baseline Policy
- `scenario_id`: `"S06"`
- `name`: `"S06 — Registered + Unregistered Extraction"`
- `random_seed`: `106`
- `duration_days`: `2.0` days (`577` total steps `[0..576]`)
- `timestep_days`: `0.003472222222222222` days (`5` minutes = `5 / 1440` day)
- `baseline_mode`: `"configured_initial_head"` (`H0 = 45.0 m` prior)

### 2.2 Confined Aquifer & Visualization Display Grid
- `transmissivity_m2_per_day` ($T$): `120.0 m²/day`
- `storativity` ($S$): `0.0002` (dimensionless)
- `initial_head_m` ($H_0$): `45.0 m`
- `thickness_m` ($b$): `25.0 m` (hydraulic conductivity $K = T / b = 4.80\text{ m/day}$)
- `background_trend`: `{"mode": "none"}`
- `grid` (finite display extent only; analytical aquifer is laterally infinite): `x ∈ [-100.0, 100.0] m`, `y ∈ [-100.0, 100.0] m`, `41 × 41` nodes (`5.0 m` spacing).

### 2.3 Well & Piezometer Geometry and Schedules

| Entity | Role / Visibility | Coordinates `(x, y) m` | `r_w (m)` | Pumping Schedule | Virtual Sensor Configuration |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`well_a`** | `registered` (`monitored: true`) — Visible in Operational & Truth | `(-35.0, 0.0)` | `0.15` | `t = 0.10 d → 180.0 m³/day` | Water level `noise_std=0.005 m`; Flow `noise_std=0.5 m³/day`, `zero_cutoff=1.0` |
| **`well_b`** | `unmonitored` (`monitored: false`) — **Layer A Hidden Truth Only** | `(30.0, 15.0)` | `0.15` | `t = 0.60 d → 240.0 m³/day` | None (excluded from operational telemetry & `ObservableSimulationContext`) |
| **`pz_1`** | Observation Piezometer (`monitored` point) | `(5.0, 10.0)` | N/A | Non-pumping | Water level `noise_std=0.005 m`, `precision_decimals=3` |

---

## 3. Verified vs. Proposed Demonstration Elements

- **Verified Behaviour (Observed on Frozen Stage 3 Code):**
  - `ml_status`: `READY (iforest-a15eaed9)`
  - Radial distances to `pz_1 (5, 10)`: `r(well_a → pz_1) = sqrt(40² + 10²) ≈ 41.23 m`; `r(well_b → pz_1) = sqrt((-25)² + (-5)²) ≈ 25.50 m`.
  - Pre-hidden-onset behavior (`t < 0.60 d`, steps `0..172`): `Hybrid FPR = 0.0000`, `Physics z` remains well below threshold (`+0.08` at `t = 0.5972 d`).
  - Post-hidden-onset behavior (`t >= 0.6007 d`, steps `173..576`, `404` active steps): `Physics` (`Prec=1.0, Rec=0.9975`), `Robust Stat` (`Prec=1.0, Rec=0.9975`), `Isolation Forest` (`Prec=1.0, Rec=1.0000`), `Hybrid` (`Prec=1.0, Rec=0.9851, F1=0.9925, FPR=0.0, Latency=0.0208 d = 30 min`).
  - Layer isolation: `well_b` never enters `ObservableSimulationContext`, operational 3D figures, operational timeseries charts, or Layer C/D detector inputs.
- **Proposed Demonstration Enhancement (Documentation Only — No Code Changes):**
  - During live presentations, run deterministic step checkpoints (`+29`, `+143`, `+7`, `+109`, `Run All`) so viewers watch residual divergence evolve causally step-by-step instead of only seeing the completed `t = 2.0 d` state.

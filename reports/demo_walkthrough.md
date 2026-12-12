# AquaTrace Digital Twin — Live Demonstration Walkthrough

**Scenario Used:** `S06` (`S06_unregistered_extraction.json`, `seed=106`, `dt = 5 min = 0.003472 d`, `duration = 2.0 d`)  
**Scope Note:** All numerical state values below are **verified from live execution** on the frozen Stage 3 codebase. Step groupings (`Step +10` / `Run +50` / `Run All`) are **proposed interactive presenter actions**.

---

## 1. Operational vs. Simulation Truth Boundary (Key Concept for Audience)

Before starting, emphasize the strict architectural firewall:
- **Operational Monitoring (Layers B–D):** Sees ONLY `well_a` registered flow telemetry, `pz_1` / `well_a` noisy head measurements, configured aquifer priors ($T=120\text{ m}^2/\text{d}, S=2\times10^{-4}, H_0=45.0\text{ m}$), causal features, uncertainty envelopes ($\pm 3\sigma_R$), and detector evidence. `well_b` does not exist to the operational system.
- **Simulation Ground Truth (Layer A / Layer E Post-Hoc):** Contains `well_b`, its `240 m³/day` pumping schedule starting at `t = 0.60 d`, noiseless true heads, and exact extraction volumes. Strictly isolated for post-hoc evaluation and the explicitly red-badged `Simulation Ground Truth Mode` 3D view.

---

## 2. Step-by-Step Verified Demonstration Sequence

### Phase A — Initial Resting Condition (`idx = 0`, `t = 0.0000 d`)
- **Action:** Launch `.\.venv\Scripts\streamlit.exe run app.py`, select **`S06`** in sidebar, click **Load Selected Scenario**, then click **Step (+1)** once.
- **Verified Outputs (`pz_1`):**
  - `q_reg (well_a)`: `0.0 m³/day` | Ground truth (`well_a = 0.0`, `well_b = 0.0`)
  - `H_true = 45.0000 m`, `H_obs = 44.997 m`, `H_expected = 45.0000 m`
  - `R_head = +0.0030 m`, `sigma_R = 0.0212 m` (`z_phys = +0.14`, state = **`NORMAL`**)
- **Narration:** Aquifer starts in equilibrium at configured initial head `45.0 m`; minor sensor noise causes tiny `3 mm` residual well inside `sigma_R`.

### Phase B — Registered Pumping Starts (`idx = 29`, `t = 0.1007 d`)
- **Action:** Advance using `Run +10` / `Step (+1)` to **`idx = 29` (`t = 0.1007 d`)**.
- **Verified Outputs (`pz_1`):**
  - `q_reg (well_a)`: `179.69 m³/day` (noisy sensor reading around true `180.0 m³/day`; `well_b = 0.0`)
  - `H_true = 44.9747 m`, `H_obs = 44.969 m`, `H_expected = 44.9999 m`
  - `R_head = +0.0309 m`, `sigma_R = 0.0227 m` (`z_phys = +1.36`, `IForest = -0.1561 (False)`, state = **`NORMAL`**)
- **Narration:** `well_a` begins pumping. The expected hydraulic model tracks the registered drawdown cone in **Tab 3 (`Operational Mode`)**.

### Phase C — Registered Drawdown Consistent with Expectations (`idx = 172`, `t = 0.5972 d`)
- **Action:** Advance (`Run +50` × 2 + `Run +10` × 4 + `Step (+1)` × 3, or jump near `0.597 d`) to **`idx = 172` (`t = 0.5972 d`)**.
- **Verified Outputs (`pz_1`):**
  - `q_reg (well_a)`: `180.37 m³/day`
  - `H_true = 44.2864 m`, `H_obs = 44.282 m`, `H_expected = 44.2878 m`
  - `R_head = +0.0058 m`, `sigma_R = 0.0705 m` (`z_phys = +0.08`, `IForest = -0.1724 (False)`, state = **`NORMAL`**)
- **Narration:** After ~12 hours of pumping, head at `pz_1` has dropped by `~0.72 m` purely from `well_a`. Observed head agrees closely with Theis expectation (`R_head = +5.8 mm`, well inside `±3σ_R`).

### Phase D — Hidden Extraction Begins (`idx = 173`, `t = 0.6007 d`)
- **Action:** Click **Step (+1)** (`idx = 173`, `t = 0.6007 d`).
- **Verified Outputs (`pz_1`):**
  - `q_reg (well_a)`: `180.66 m³/day` (no operational anomaly in flow meter; hidden `well_b = 240.0 m³/day` active in Layer A)
  - `H_true = 44.1711 m`, `H_obs = 44.166 m`, `H_expected = 44.2870 m`
  - `R_head = +0.1210 m`, `sigma_R = 0.0706 m` (`z_phys = +1.71`, `IForest = -0.0580 (True)` > `-0.05858` threshold, state = **`NORMAL`**)
- **Narration:** First subtle departure (`+12.1 cm`), not yet exceeding `3σ_R` physics gate or persistence confirmation.

### Phase E — Physics Exceedance & Persistence Confirmation (`idx = 174` → `idx = 179`)
- **Action:** Click **Step (+1)** once (`idx = 174`, `t = 0.6042 d`), then 5 more times to **`idx = 179` (`t = 0.6215 d`)**.
- **Verified Outputs (`pz_1`):**
  - At `idx = 174` (`t = 0.6042 d`): `R_head = +0.3502 m`, `sigma_R = 0.0707 m`, **`z_phys = +4.95`**, `IForest = +0.039 (True)`, `persistence_steps = 1` (still `NORMAL` to reject single spikes).
  - At `idx = 179` (`t = 0.6215 d`, `30 min` post-onset): `H_obs = 43.668 m` vs `H_exp = 44.2821 m`, **`R_head = +0.6141 m`**, **`z_phys = +8.63`**, `IForest = +0.018 (True)`, `persistence_steps = 6` → State transitions to **`POSSIBLE_UNEXPLAINED_DRAWDOWN`**.
- **Narration:** Six consecutive steps (`30 min`) above `3σ_R` confirm persistent unexplained drawdown rather than transient sensor noise.

### Phase F — Mature Residual, Uncertainty, Evidence & Post-Hoc Truth Reveal (`idx = 288` → `idx = 576`)
- **Action:** Click **Run All** (`idx = 576`, `t = 2.0000 d`).
- **Verified Outputs (`pz_1`):**
  - `H_true = 42.8575 m`, `H_obs = 42.860 m`, `H_exp = 44.1292 m`
  - `R_head = +1.2692 m` (`± 0.0862 m` 1-sigma, `z_phys = +14.72`, `IForest = +0.0475 (True)`, `persistence = 403` steps)
  - State: **`POSSIBLE_UNEXPLAINED_DRAWDOWN`**
- **Tabs to Walk Through:**
  1. **Tab 5 (`Extraction Detection`):** Show residual `R_head` breaking cleanly outside the `±3σ_R` uncertainty envelope, compare parallel scores (`Physics z = +14.72`, `Robust Stat`, `Isolation Forest = +0.0475`), read the uncertainty breakdown (`σ_T, σ_S, σ_Q, σ_H0, σ_struct, σ_obs`), and highlight the **Alternative Physical Explanations Considered** list (unobserved nearby extraction, prescribed regional head decline, $T/S$ prior mismatch, gradual sensor drift). Explicitly clarify that positive residual indicates unexplained hydraulic stress, **not** legal proof of unauthorized pumping.
  2. **Tab 3 (`3D Aquifer Visualization`):** Compare **Operational Mode** (single cone around `well_a`, max drawdown ~`0.87 m` at `pz_1`) vs. switching the radio toggle to **Simulation Ground Truth Mode (Layer A)** (reveals hidden red `well_b (HIDDEN GT)` at `(30, 15)` and deep interference cone reaching `~2.90 m` max grid difference).
  3. **Tab 6 (`Evaluation and Reporting`):** Inspect Layer E metrics (`Precision = 1.000`, `Recall = 0.985`, `FPR = 0.0000`, `Latency = 0.0208 d`), compare the 4 detection methods side-by-side (`Benchmark` table), and demonstrate CSV / Evaluation JSON / Config JSON downloads.

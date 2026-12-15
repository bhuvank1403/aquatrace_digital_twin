# AquaTrace Digital Twin — Demonstration Playbook

This playbook defines three reproducible demonstration workflows (**Demo A**, **Demo B**, and **Demo C**) built on verified scenarios (`S13`, `S14`) and runtime Sandbox controls. All numerical outcomes below were directly observed from execution on the Stage 4B frozen baseline.

> **Presenter Rule:** Always explain that AquaTrace uses synthetic confined-aquifer data (Theis 1935 + superposition), treats `aq_shallow_confined` and `aq_deep_confined` as hydraulically independent with zero vertical leakage, and reports unexplained hydraulic discrepancies—never confirmed illegal extraction, source coordinates, or hidden extraction rates.

---

## Pre-Flight Check

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open `http://localhost:8501`. Confirm `Simulation State` reads `INITIALIZED (IDLE)` and left sidebar controls are visible.

---

## Demo A — Normal Groundwater Extraction (`S13`)

- **Scenario Selection:** `S13 — Two-Aquifer Baseline (Recommended Multi-Aquifer Demo)` (`duration = 2.0 d`, `dt = 0.003472 d`, `577` steps, `random_seed = 113`)
- **Approximate Demonstration Duration:** ~2–3 minutes
- **Objective:** Demonstrate independent shallow and deep confined aquifers, normal registered multi-well pumping, consistent multi-piezometer fingerprints, and unforced recovery truncation at simulation end.

### Pumping Schedule (Registered Only; Hidden `borewell_c` Idle)
- `borewell_a` (`aq_deep_confined`): `180.0 m³/d` from `t = 0.10 d` → `0.0 m³/d` at `t = 1.20 d`
- `borewell_b` (`aq_deep_confined`): `140.0 m³/d` from `t = 0.35 d` → `0.0 m³/d` at `t = 1.20 d`
- `borewell_d` (`aq_shallow_confined`): `90.0 m³/d` from `t = 0.20 d` (continuous through `t = 2.0 d`)
- `borewell_c` (`aq_deep_confined`, hidden): `0.0 m³/d` throughout

### Exact UI Sequence & Observed Outcomes

1. **Load Scenario:** In Sidebar → select `S13` → click **Load Scenario**.
2. **Initial Advance:** Expand **Batch Stepping & Telemetry Focus** → click **Run +50** (repeat once to reach `t ≈ 0.3438 d`, showing `borewell_a` active and `borewell_b` starting next).
3. **Inspect 3D Twin & Operations:**
   - Select **Digital Twin**: view both `aq_shallow_confined` and `aq_deep_confined` cones in **Operational Mode (Registered Only)**.
   - Select **Operations**: inspect live flow cards for `borewell_a`, `borewell_b`, and `borewell_d`.
4. **Complete Run:** Click **Run All** (`577 / 577` steps, `t = 2.0000 d`).
5. **Inspect Monitoring & Intelligence:**
   - **Hydraulic Fingerprints:** `ML Detector Status: DEFERRED_MULTI_AQUIFER`. Both `aq_shallow_confined` (`mean_r = +0.0022 m`, `max_z = 0.0324`) and `aq_deep_confined` (`mean_r = +0.0018 m`, `max_r = +0.0026 m`, `max_z = 0.093`) show `CONSISTENT_WITH_REGISTERED`.
   - **Operational Events:**
     - `aq_deep_confined`: `BASELINE` (`0.0000 → 0.1007 d`), `PUMPING_STARTED` (`0.1007 d`, `0.3507 d`), `ACTIVE_PUMPING` (`0.1007 → 1.2014 d`, `max_z = 2.0858`), `PUMPING_STOPPED` (`1.2014 d`), and `RECOVERY` (`1.2014 → 2.0000 d`, `TRUNCATED_AT_SIMULATION_END`, `UNRESOLVED_AT_SIMULATION_END`, `incomplete_recovery = True`).
     - `aq_shallow_confined`: `BASELINE` (`0.0000 → 0.2014 d`) → `ACTIVE_PUMPING` (`0.2014 → 2.0000 d`, `max_r = 0.0215 m`, `max_z = 0.9198`).
   - **Evidence Reports:** Zero `POSSIBLE_UNEXPLAINED_EXTRACTION` events; report downloads (`JSON` `4,447 B`, `Markdown` `2,627 B`, `CSV` `108,649 B`) contain zero hidden ground-truth terms.

---

## Demo B — Unexplained Groundwater Extraction (`S14`)

- **Scenario Selection:** `S14 — Two-Aquifer Anomaly (Recommended Unexplained-Drawdown Demo)` (`duration = 2.0 d`, `dt = 0.003472 d`, `577` steps, `random_seed = 114`)
- **Approximate Demonstration Duration:** ~4–5 minutes
- **Objective:** Demonstrate strict Layer A/B isolation, detection of unexplained multi-piezometer excess drawdown in `aq_deep_confined`, shallow-aquifer immunity, and leak-free Evidence Report generation.

### Pumping Schedule
- `borewell_a` (`aq_deep_confined`, registered): `180.0 m³/d` from `t = 0.10 d`
- `borewell_b` (`aq_deep_confined`, registered): `140.0 m³/d` from `t = 0.35 d`
- `borewell_d` (`aq_shallow_confined`, registered): `90.0 m³/d` from `t = 0.20 d`
- `borewell_c` (`aq_deep_confined`, **Hidden Layer A**): `220.0 m³/d` from `t = 0.60 d` (unknown to operational layers B–D)

### Exact UI Sequence & Observed Outcomes

1. **Load & Pre-Anomaly Phase:** Sidebar → select `S14` → click **Load Scenario**. Click **Run +50** three times (`150` steps, `t ≈ 0.517 d`). Notice `Digital Twin` (**Operational Mode**) shows only `borewell_a`, `borewell_b`, `borewell_d`; residuals remain nominal.
2. **Cross Hidden Onset:** Click **Run All** (`577` steps, `t = 2.0000 d`). *(Optional interactive pacing: set `Playback Speed = 10` and click **Play** past `t = 0.65 d`, then **Pause** / **Run All**.)*
3. **Walk Through Operational Evidence (`Monitoring & Intelligence`):**
   - **Piezometer Monitoring:** Select `pz_3` (`aq_deep_confined`), then `pz_1`, showing observed head dropping sharply below expected registered head after `t = 0.60 d` and positive $R_{\text{head}}$ exceeding `+3σ_R`. Switch to `pz_2` (`aq_shallow_confined`) to show completely unaffected registered response.
   - **Hydraulic Fingerprints:** `aq_deep_confined` displays `COHERENT_MULTI_PZ_EXCESS` (`affected = [pz_1, pz_3]`, final step `max_r = +1.2693 m`, `max_z = +10.7282`), `cause_attribution = UNDETERMINED`, and alternative physical explanations. `aq_shallow_confined` remains `CONSISTENT_WITH_REGISTERED` (`max_r = +0.0075 m`, `max_z = 0.1115`).
   - **Operational Events:** Shows exactly **one** consolidated `POSSIBLE_UNEXPLAINED_EXTRACTION` interval (`0.6562 → 2.0000 d`, `max_r = +1.2707 m`, `max_z = +10.9174`, `affected = [pz_1, pz_3]`) following brief initial `AMBIGUOUS_RESPONSE` (`0.6076 → 0.6562 d`).
   - **Evidence Reports:** Select the `POSSIBLE_UNEXPLAINED_EXTRACTION` event (`REP-EVT-aq_deep_confined-0006`); preview `Resolution = TRUNCATED_AT_SIMULATION_END`, `Cause Attribution = UNDETERMINED`, and download JSON (`5,080 B`), Markdown (`3,254 B`), and CSV (`187,762 B`)—all strictly free of `borewell_c`.
4. **Reveal Ground Truth (Post-Hoc Only):**
   - Open **Digital Twin** and toggle **Visualization Mode** to **Simulation Ground Truth Mode (Layer A)** (then switch back to **Operational Mode**), or open **Simulation Sandbox** to reveal `borewell_c` at `(55.0 m, 15.0 m)` pumping `220.0 m³/d` plus Layer E Precision/Recall metrics.

---

## Demo C — Hydraulic Recovery via Runtime Sandbox Controls (`S13` + Sandbox Intervention)

- **Scenario Selection:** `S13 — Two-Aquifer Baseline` (`duration = 2.0 d`, `dt = 0.003472 d`, `577` steps)
- **Approximate Demonstration Duration:** ~5 minutes
- **Objective:** Use interactive runtime **Simulation Sandbox** controls to inject a temporary hidden extraction, confirm operational detection, stop hidden extraction, and monitor realistic observational resolution followed by post-pumping hydraulic recovery (preserving unresolved tail behavior without forcing recovery).

### Exact UI Sequence & Observed Outcomes

1. **Step 1 — Establish Registered Baseline (`0 → 110` steps, `t = 0.3785 d`):**
   - Sidebar → load **`S13`** → advance `110` steps (`Run +50` × 2 + `Run +10` × 1).
   - Deep aquifer (`borewell_a` @ `180 m³/d`, `borewell_b` @ `140 m³/d`) is `CONSISTENT_WITH_REGISTERED`.
2. **Step 2 — Introduce Hidden Extraction (`t_eff = 0.3819 d`):**
   - Navigate to **Simulation Sandbox** → confirm `Select Configured Hidden Source` = `borewell_c`.
   - Set **Hidden Extraction Rate (m3/day)** = `220.0` → click **Activate Hidden Extraction**.
3. **Step 3 — Observe Discrepancies (`110 → 250` steps, `t = 0.8646 d`):**
   - Advance `+140` steps (`Run +50` × 2 + `Run +10` × 4) to step `250`.
   - Check **Monitoring & Intelligence → Operational Events / Hydraulic Fingerprints**: deep aquifer entered `POSSIBLE_UNEXPLAINED_EXTRACTION` at `t = 0.4167 d` reaching `max_r = +1.1215 m`, `max_z = +11.6954`, `COHERENT_MULTI_PZ_EXCESS` (`affected = [pz_1, pz_3]`), while `aq_shallow_confined` remains undisturbed.
4. **Step 4 — Stop Hidden Extraction (`t_eff = 0.8681 d`):**
   - Return to **Simulation Sandbox** → click **Stop Hidden Extraction** (`rate = 0.0 m³/d`).
5. **Step 5 — Monitor Observational Resolution & Post-Pumping Recovery (`250 → 577` steps, `t = 2.0000 d`):**
   - Click **Run +50** × 2 + **Run +10** × 1 (`360` steps, `t = 1.2465 d`): observe first that `POSSIBLE_UNEXPLAINED_EXTRACTION` closes (`t = 0.9549 d`) and marks `EVENT_COMPLETED` (`RESOLVED_OBSERVATIONALLY` by `1.0451 d`) while registered pumps `borewell_a`/`borewell_b` are still running (an **observational** resolution, not recovery); then after registered shutdown at `t = 1.2014 d`, `pz_3` enters `ACTIVE_RECOVERY`.
   - Click **Run All** (`t = 2.0000 d`, step `577`).
   - Open **Monitoring & Intelligence → Recovery Monitoring** and **Operational Events**:
     - `RecoveryMonitor` at `t = 2.0000 d`:
       - `pz_3`: `phase = ACTIVE_RECOVERY`, **`82.0%`** recovery progress (`remaining_drawdown_m = 0.223 m` vs `expected_remaining_drawdown_m = 0.170 m`, legacy tail deviation `+0.053 m`).
       - `pz_1`: `phase = ACTIVE_RECOVERY`, **`84.3%`** recovery progress (`remaining_drawdown_m = 0.225 m` vs `expected_remaining_drawdown_m = 0.170 m`, legacy tail deviation `+0.055 m`).
     - Multi-PZ end assessment returns to `CONSISTENT_WITH_REGISTERED` (`max_r = +0.0546 m`).
     - Deep aquifer ends in `RECOVERY` with **`TRUNCATED_AT_SIMULATION_END`** and **`UNRESOLVED_AT_SIMULATION_END`** (and intermittent `AMBIGUOUS_RESPONSE` tail fluctuations around `z ≈ 1.8–2.49` during `t = 1.27–1.99 d` as the prior hidden cone decays). Recovery is reported honestly as active and unresolved rather than artificially completed.

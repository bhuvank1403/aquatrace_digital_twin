# AquaTrace Digital Twin — User Guide

This guide documents the actual implemented interface, controls, views, and operational exports of the frozen AquaTrace Digital Twin Streamlit application (`app.py`).

---

## 1. Launching the Application

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open `http://localhost:8501` in Google Chrome or Microsoft Edge. Passive browser interactions never advance simulation time automatically; simulation time advances only when you click **Play**, **Step (+1)**, or one of the batch controls.

---

## 2. Persistent Shell & Sidebar Controls

### Status Header (Top of Every View)
Displays the **Active Scenario**, **Hydrogeological Topology** (`1` or `2 Confined Aquifer(s)`), **Operational Context**, **Simulation State** (`INITIALIZED (IDLE)`, `ACTIVE (READY)`, `RUNNING`, `PAUSED`, `COMPLETED`), **Simulated Time (`d`)**, **Recorded Steps**, and a progress bar.

### Left Sidebar (`AquaTrace Controls`)
- **Scenario Preset (S01–S14):** Choose any scenario (`S13` and `S14` are labeled as recommended multi-aquifer demonstrations) and click **Load Scenario** to initialize it cleanly at `t = 0.0000 d`.
- **Simulation Lifecycle:**
  - **Playback Speed (steps / tick):** Slider from `1` to `20` (default `4`).
  - **Play** / **Pause:** Starts or pauses fragment-driven background stepping (`0.5 s` tick interval).
  - **Step (+1)** / **Reset:** Advances exactly one simulation timestep or resets the active configuration cleanly back to `t = 0.0000 d`.
- **Batch Stepping & Telemetry Focus (Expander):**
  - **Run +10**, **Run +50**, **Run All:** Advances 10 steps, 50 steps, or runs to `duration_days`.
  - **Selected Piezometer:** Picks the primary piezometer (`pz_1`, `pz_2`, `pz_3`, etc.) focused across summary KPIs and charts.
  - **Flow Rate Display Unit:** Toggle display conversion between `m3/d`, `L/min`, and `m3/h` (canonical internal solver units remain `m3/d`).
  - **3D Snapshot Step Index:** Slider allowing inspection of historical computed steps without rewinding or re-running the clock.

---

## 3. Primary Sections (Horizontal Radio Navigation)

### 3.1 `Overview`
- Displays high-level operational telemetry for the selected piezometer (`Detection State`, `Observed Head`, `Expected Head (Reg.)`, `Residual R_head ± σ`, `Quality Status`) plus registered flow metrics (`Registered Flow`, `Vol Coverage`) per monitored borewell.
- Includes the expandable **Site & Hydraulic Configuration** form (applies edits and resets the simulation upon clicking **Apply Configuration & Reset Simulation**).

### 3.2 `Digital Twin` (Interactive 3D View)
- Renders the volumetric `Mesh3d` geological cross-section (`aq_shallow_confined`, `aq_deep_confined`, and illustrative confining strata) along with borewells, screened intervals, and piezometers.
- **Visualization Mode (Strict Isolation):**
  - **Operational Mode (Registered Only):** Computes potentiometric head or drawdown surfaces strictly from registered monitored flow telemetry; hidden extraction wells never appear.
  - **Simulation Ground Truth Mode (Layer A):** Exposes privileged Layer A true potentiometric cones and hidden extraction wells (such as `borewell_c`) for demonstration verification.
- Controls include **Vertical Exaggeration**, **Illustrative Strata**, **Darcy Flux q = -K∇H**, **Strata Transparency**, aquifer visibility checkboxes, **Hydraulic Surface Metric** (`Potentiometric Head H (m)` vs. `Expected Drawdown s (m)`), and camera presets (**Isometric Cutaway**, **Transparent Geo**, plus top/side/reset camera presets).

### 3.3 `Operations`
- Displays registered borewells only (e.g., `borewell_a`, `borewell_b`, `borewell_d` in `S13`/`S14`) with live measured flow, cumulative registered volume, telemetry quality, requested state, and effective command time (`t_now + timestep`).
- On each card:
  - Choose **Start Pump (ON)** or **Stop Pump (OFF)**, set **Target Rate (m3/d, demo max 5000)**, and click **Apply Command** (takes effect on the next simulation step; past telemetry is never rewritten).
  - Expand **Future Pumping Schedule** to inspect past/pending events or schedule timed future starts and optional stops (**Replace future schedule** or **Append to future schedule**) via **Add Scheduled Event**.

### 3.4 `Monitoring & Intelligence` (5 Sub-Views)
1. **Piezometer Monitoring:** Filter by aquifer, select any piezometer, adjust the **Observation Time Window (days)** slider, and inspect head hydrographs, drawdown plots, signed residuals $R_{\text{head}} = H_{\text{expected}} - H_{\text{observed}}$ with $\pm 3\sigma_R$ bands, standardized $z$-scores, and channel quality flags (`VALID`, `MISSING`, `FROZEN`, etc.).
2. **Hydraulic Fingerprints:** Shows `ML Detector Status` (`DEFERRED_MULTI_AQUIFER` on 2-aquifer scenarios; fitted status on eligible single-aquifer runs), aquifer-level `AquiferMultiPiezometerResponse` cards (`CONSISTENT_WITH_REGISTERED`, `COHERENT_MULTI_PZ_EXCESS`, `SINGLE_PZ_ISOLATED_ANOMALY`, etc.), synchronized multi-piezometer comparison plots within an aquifer, and an operational monitoring map (never localizing hidden sources).
3. **Operational Events:** Shows per-aquifer active states across `BASELINE`, `PUMPING_STARTED`, `ACTIVE_PUMPING`, `PUMPING_STOPPED`, `RECOVERY`, `POSSIBLE_UNEXPLAINED_EXTRACTION`, `SENSOR_QUALITY_WARNING`, `AMBIGUOUS_RESPONSE`, and `EVENT_COMPLETED`, along with a chronological timeline, separate peak residual vs. peak $z$ extrema, alternative explanations, and synchronized event-window charts.
4. **Recovery Monitoring:** Displays post-pumping recovery phase (`ACTIVE_RECOVERY`, etc.), `Recovery Progress` (`%` or `Not computable` when unavailable), `Remaining Drawdown`, `Expected Remaining`, `Recovery Deviation`, projected `t50 / t80 / t90`, and scientific caveats.
5. **Evidence Reports:** Generates strictly observable `OperationalEventReport` previews (`PROVISIONAL (SIMULATION IN PROGRESS)` or `FINALIZED AT SIMULATION END`) with zero Layer A hidden data and three validated downloads:
   - **Download Operational Report JSON**
   - **Download Operational Report Markdown**
   - **Download Operational Event CSV**

### 3.5 `Simulation Sandbox`
- **Upper Section (`SIMULATION SANDBOX — GROUND TRUTH AND EXPERIMENT CONTROLS`):** Allows demonstrators to select configured hidden Layer A sources (e.g., `borewell_c` in `S13`/`S14`), inspect ground-truth extraction rate/volume, click **Activate Hidden Extraction** or **Stop Hidden Extraction**, compare preset vs. live hidden schedules, and view the privileged **Sandbox 3D Ground-Truth Visualization (Layer A)**.
- **Lower Section (`Post-Hoc Ground-Truth Evaluation & Export (Layer E)`):** Computes post-hoc Precision, Recall, FPR, Detection Latency, multi-method benchmark comparison, truth-overlaid plots, and full evaluation artifacts (**Download Full Timeseries CSV**, **Download Evaluation Report JSON**, **Download Scenario Config JSON**).

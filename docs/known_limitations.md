# AquaTrace Digital Twin — Known Scientific & System Limitations

This document records the explicit scientific boundaries, modeling approximations, detection constraints, and environment limitations of the AquaTrace Digital Twin release.

---

## 1. Non-Negotiable Scientific & Modeling Boundaries

1. **Idealized Independent Confined Aquifers Only:** Transient drawdown and recovery use the homogeneous, isotropic, laterally infinite confined Theis (1935) solution with linear superposition. Two-aquifer presets (`S13`, `S14`) simulate `aq_shallow_confined` and `aq_deep_confined` as completely independent confined systems.
2. **No Vertical Leakage or Unsaturated Hydrology:** Confining strata rendered in 3D (`stratum_surficial_cap`, `stratum_middle_aquitard`, `stratum_bedrock_base`) are **illustrative geological layers only**. No leaky-aquitard flow, cross-aquifer hydraulic coupling, variable recharge infiltration, evapotranspiration, wellbore storage, skin losses, or unconfined water-table drainage is solved.
3. **No Hidden Source Localization:** Sparse piezometers (`PZ-1`, `PZ-2`, `PZ-3`) characterize multi-piezometer spatial consistency within an aquifer (e.g., `COHERENT_MULTI_PZ_EXCESS` vs. `SINGLE_PZ_ISOLATED_ANOMALY`), **not** inverse triangulation of an unmonitored well's $(x, y)$ location.
4. **No Hidden Extraction Rate Estimation:** The residual engine quantifies unexplained head discrepancy $R_{\text{head}} = H_{\text{expected}} - H_{\text{observed}}$ (`m`) and standardized $z$-score ($R_{\text{head}} / \sigma_R$), **not** the volumetric extraction rate ($Q$, $\text{m}^3/\text{d}$) of an unobserved source.
5. **No Confirmed Illegal-Extraction Attribution:** Operational alerts (`POSSIBLE_UNEXPLAINED_DRAWDOWN`, event state `POSSIBLE_UNEXPLAINED_EXTRACTION`, `cause_attribution = UNDETERMINED`) signify hydraulic behavior inconsistent with registered pumping within propagated uncertainty (`±3σ_R`). Alternative physical causes—including aquifer parameter ($T$, $S$, $H_0$) mismatch, prescribed regional head trends, coherent piezometer bias/drift, or registered flow-meter bias—cannot be ruled out purely from hydraulic heads, and legal proof of unauthorized extraction is never claimed.
6. **No Field Validation:** All telemetry, water levels, flow rates, currents, voltages, and residuals are synthetic. The system does not claim empirical calibration to real-world aquifers (such as Telangana field sites).
7. **Multi-Aquifer ML Intentionally Deferred:** When more than one solved confined aquifer is configured (including `S13` and `S14`), unsupervised `IsolationForest` training is intentionally deferred (`ml_status = DEFERRED_MULTI_AQUIFER`) rather than pooling decoupled aquifers into one distorted training distribution. Operational monitoring relies on the physics-based expected-response, first-order uncertainty propagation, and multi-piezometer fingerprint engines. Single-aquifer ML sensitivity also varies with signal-to-noise ratio (weak distant signals below $\sigma_R$ abstain cleanly; borderline moderate signals exhibit seed variability).
8. **Hydraulic Recovery ≠ Groundwater Resource Replenishment:** Observed head recovery toward a pre-pumping baseline after pump shutdown (or `RecoveryMonitor` phase `ACTIVE_RECOVERY` / `RECOVERED`) reflects confined elastic pressure rebound—not volumetric aquifer recharge, sustainable yield confirmation, or long-term resource replenishment. Similarly, observational anomaly resolution during continued registered pumping (`RESOLVED_OBSERVATIONALLY`) does not indicate physical recovery, and stopping at simulation end (`UNRESOLVED_AT_SIMULATION_END`) never implies completed recovery.
9. **Software-Only Digital Twin (No Hardware Integration):** The simulation and inference stack is completely decoupled from physical AquaTrace hardware (no ESP32, physical ultrasonic/flow sensors, MQTT brokers, or actuator control).

---

## 2. Implemented Scope & Environment Constraints

- **Automated Browser / WebGL Execution:** `playwright` and `selenium` are absent in the runtime `.venv`, and Chrome/Edge binaries are not on `PATH`; live browser WebGL rendering of the Plotly 3D scene (`Digital Twin`) was **not** executed automatically and requires following the manual checklist in [reports/final_system_acceptance_report.md](final_system_acceptance_report.md#manual-browser--webgl-acceptance-checklist) before audience demos.
- **Frozen UI Baseline (Stages 4A.2–4A.5 Deferred):** Visual redesign, layout polish, and typography updates are intentionally frozen at the Stage 4A.1 optimized baseline (`19.3 ms` server-side Overview rerun).
- **Overview Configuration Form Scope:** The expandable *Site & Hydraulic Configuration* form inside `Overview` edits single-step `schedule[0]` entries and `piezometers[0]` quality parameters cleanly for quick single-aquifer experiments; multi-step registered schedules (`S13`, `S14`) should be managed via the dedicated **Operations** view or scenario JSON files.
- **Operational Telemetry Cutoffs (`S13`/`S14`):** Registered flow meters in `S13`/`S14` use `zero_cutoff = 2.0 m³/d`, omitting registered pumping steps smaller than `2.0 m³/d` from registered flow recognition.
- **Single-Run Timing Note:** Full regression validation (`117` tests) runs ~25 minutes locally due to multi-episode `IsolationForest` calibration and end-to-end scenario stress tests.

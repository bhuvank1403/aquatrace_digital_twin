# AQUATRACE Digital Twin — Software Requirements Specification (SRS)

**Version:** 1.0 (Phase 0 — Python-Only / Streamlit Baseline)  
**Project:** AquaTrace Digital Twin  
**Technology Stack:** Python 3.13, Streamlit, NumPy, SciPy, Pandas, Plotly, Scikit-learn, Pydantic, Joblib, Pytest  
**Hardware Integration:** Explicitly excluded (standalone digital demonstration independent of the AquaTrace physical prototype)

---

## 1. Purpose, Scope, and Scientific Disclaimer

### 1.1 Purpose
AquaTrace Digital Twin is an interactive, Python-only groundwater simulation and monitoring system designed to model confined-aquifer hydraulic response to pumping and demonstrate how registered extraction, unregistered or unexplained hydraulic stress, post-pumping recovery, and sensor malfunctions can be analyzed using causal features, physics-based residuals, uncertainty propagation, and unsupervised machine learning.

### 1.2 Relationship to Physical Prototype
The AquaTrace physical prototype operates on a single water container with ultrasonic distance sensing, flow telemetry, and electrical pump monitoring. This Digital Twin is an **independent conceptual and computational demonstration** at aquifer scale. It does **not** connect to ESP32 hardware or MQTT telemetry, and physical prototype experiments do **not** validate aquifer-scale groundwater behavior.

### 1.3 Out of Scope
- Physical hardware telemetry, ESP32 control, or live IoT ingestion.
- Inverse localization of unknown borewell coordinates or exact hidden extraction rates from sparse piezometers.
- Legal determination or regulatory confirmation of "illegal extraction" from an anomaly score.
- Heterogeneous multi-layer numerical PDE groundwater modeling (e.g., MODFLOW), unconfined water-table drainage, or physically solved distributed recharge (unless separately specified later).
- React/JavaScript/Node.js frontends, external cloud databases, or empirical claims that synthetic scenarios represent real field aquifers.

---

## 2. Internal Units and Parameter Domains

All computational engines share strict internal SI-day units. User-facing inputs (e.g., $\text{L/min}$, $\text{m}^3/\text{h}$, hours) must convert explicitly at the schema/UI boundary.

| Quantity | Internal Unit | Valid Range / Constraints |
|---|---|---|
| Spatial coordinates $(x, y)$, distance $r$, effective radius $r_w$ | $\text{m}$ | Finite; $r_w > 0$ |
| Hydraulic head $H$, drawdown $s$, residuals $R_{\text{head}}$ | $\text{m}$ | Finite ($s \ge 0$ for constant positive pumping) |
| Simulation time $t$, timestep $\Delta t$, duration | $\text{d}$ (days) | $t \ge 0$; $\Delta t > 0$; duration $> 0$ |
| Pumping rate $Q$, registered flow $Q_{\text{reg}}$ | $\text{m}^3/\text{d}$ | Finite; $Q \ge 0$ |
| Cumulative volume $V$ | $\text{m}^3$ | Finite; $V \ge 0$ (or `None` when unobservable) |
| Transmissivity $T$ | $\text{m}^2/\text{d}$ | Finite; $T > 0$ |
| Storativity $S$ | dimensionless | Finite; $0 < S < 1$ |
| Electrical current / voltage / power (synthetic) | $\text{A}$, $\text{V}$, $\text{kW}$ | Finite; $\ge 0$ (or `None`) |

---

## 3. Functional Requirements

### 3.1 Aquifer & Groundwater Physics Engine
- **FR-001 (Confined Aquifer Parameters):** Support configurable domain bounds, transmissivity $T$, storativity $S$, initial baseline head $H_0$, aquifer thickness $b$, and optional prescribed background head trend (explicitly labeled as prescribed, not physical recharge).
- **FR-002 (Pumping Wells & Observation Piezometers):** Support at least two independent pumping wells (registered monitored wells and optional unobserved extraction wells) and one or more non-pumping observation piezometers at arbitrary $(x, y)$ coordinates with well/screen radii $r_w > 0$.
- **FR-003 (Theis Transient Drawdown):** Compute analytical drawdown $s(r, t) = \frac{Q}{4\pi T} E_1\!\left(\frac{r^2 S}{4 T t}\right)$ via `scipy.special.exp1`, clamping wellbore distance at $r_{\text{eff}} = \max(r, r_w)$ and handling $Q = 0$, $t \le 0$, tiny $u$ underflow guards, and non-finite checks.
- **FR-004 (Spatial & Temporal Superposition + Recovery):** Support multiple wells and piecewise-constant step changes $\Delta Q_{j,k}$ at arbitrary start/stop times $\tau_{j,k}$, producing physically continuous post-pumping recovery through superposition without instantaneous head reset.
- **FR-005 (2D Spatial Field & Gradients):** Evaluate hydraulic head $H(x,y,t)$, total drawdown, per-well drawdown contributions, and analytical head gradients on a configurable 2D grid to drive Plotly 3D/2D visualizations directly from the solver.

### 3.2 Deterministic Simulation Clock & Execution
- **FR-006 (Deterministic Lifecycle):** Support `CREATED`, `RUNNING`, `PAUSED`, and `COMPLETED` states with explicit `start`, `pause`, `resume`, `step`, `run_all`, and `reset` controls, deterministic seeded RNG replay, and identical physics outputs at identical simulation timestamps regardless of wall-clock or playback speed.
- **FR-007 (Streamlit Rerun Safety):** Store simulation session state cleanly in `st.session_state` so Streamlit UI reruns, widget changes, camera rotations, or tab switches never implicitly advance simulation time or alter historical telemetry.
- **FR-008 (Exact vs. Registered Volume Integration):** Integrate true cumulative extraction volume analytically over exact piecewise-constant schedule intervals (Layer A), while integrating observable registered volume strictly from `VALID` flow samples without converting missing samples to `0.0` (Layer B).

### 3.3 Virtual Sensor Engine
- **FR-009 (Virtual Channels):** Generate timestamped observations for piezometer water level/head, registered flow rate/volume, and synthetic pump current/voltage/power (explicitly flagged synthetic, not physically validated pump behavior).
- **FR-010 (Fault & Imperfection Injection):** Support configurable Gaussian noise, constant bias, linear drift, isolated spikes, frozen readings, missing/dropout windows, sampling intervals slower than $\Delta t$, and display precision using deterministic seed streams isolated from ground truth.
- **FR-011 (Per-Channel Missingness Semantics):** Preserve `ChannelStatus` independently per channel (`VALID`, `MISSING`, `NOT_SAMPLED`, `NOT_APPLICABLE`); never substitute `0.0` silently for `MISSING` or `NOT_SAMPLED` telemetry.

### 3.4 Causal Features, Expected Response, Uncertainty & Recovery
- **FR-012 (Strictly Causal Features):** Compute timestamp-aware hydraulic, pumping, recovery, and data-quality features using observations at timestamps $\le t$ only (prohibiting centered windows, future interpolation, or whole-run normalization).
- **FR-013 (Registered Pumping Reconstruction & Expected Response):** Reconstruct piecewise-constant registered pumping history strictly from monitored `VALID` flow observations (retaining unresolved `MISSING` state across `NOT_SAMPLED` ticks), reuse the Phase 1 Theis/superposition solver to compute expected head $H_{\text{expected}}$ relative to documented prior $H_0$, and propagate 1-sigma uncertainty ($\sigma_T, \sigma_S, \sigma_Q, \sigma_{H_0}, \sigma_{\text{struct}}, \sigma_{\text{obs}}, \sigma_{\text{cov}}$).
- **FR-014 (Canonical Hydraulic Residuals):** Compute $R_{\text{head}}(x, t) = H_{\text{expected}}(x, t) - H_{\text{observed}}(x, t) = s_{\text{observed}} - s_{\text{expected}}$ in metres (`m`), reporting availability (`VALID`, `PARTIAL_EVIDENCE`, `UNAVAILABLE_MISSING_HEAD`, `UNAVAILABLE_MISSING_FLOW`, `UNAVAILABLE_FLOW_GAP`).
- **FR-015 (Post-Pumping Recovery Assessment):** Evaluate remaining drawdown, recovery rate, recovery completeness percentage relative to fresh observable pre-pumping/cessation references, and uncertainty-bounded recovery trajectories where identifiable.

### 3.5 Anomaly Detection, Fingerprinting & Machine Learning
- **FR-016 (Borewell Hydraulic Fingerprinting):** Construct baseline statistical/hydraulic drawdown and recovery trajectories from normal simulated operating episodes under matched operating regimes without claiming universal uniqueness.
- **FR-017 (Multi-Method Detection & Comparison Framework):** Compare physics-based residual thresholding, robust statistical deviation detection, and unsupervised `scikit-learn` Isolation Forest novelty detection trained solely on causal observable features from episode-split normal runs.
- **FR-018 (Explainable Hybrid Detection Output):** Emit structured evidence states (`NORMAL`, `POSSIBLE_UNEXPLAINED_DRAWDOWN`, `SENSOR_FAULT`, `INSUFFICIENT_EVIDENCE`, `RECOVERING`, `RECOVERY_DEVIATION`) citing residual magnitude ($\text{m}$), persistence, uncertainty, sensor quality, fingerprint deviation, ML score, and alternative explanations (never *"illegal extraction confirmed"*).

### 3.6 Scenarios, Evaluation, Export & Streamlit UI
- **FR-019 (Declarative Scenarios):** Load validated JSON scenario presets starting with `S01`, `S02`, `S04`, and `S06` (and extensible to `S03`, `S05`, `S07`–`S12`).
- **FR-020 (Streamlit Multi-View Control Room):** Provide six dedicated views: `Overview`, `Simulation Configuration`, `3D Aquifer Visualization`, `Sensor Monitoring`, `Extraction Detection`, and `Evaluation and Reporting`, featuring interactive Plotly 3D surfaces/cutaways, synchronized Plotly 2D charts, CSV/JSON exports, and an isolated Layer E evaluation view.

---

## 4. Non-Functional Requirements

- **NFR-001 (Pure Python Stack):** 100% Python implementation with Streamlit + Plotly UI; zero React, Node.js, or external database servers.
- **NFR-002 (Reproducibility):** Identical scenario configs and random seeds must reproduce bit-identical telemetry, features, residuals, and detection outputs across runs and resets.
- **NFR-003 (Strict Ground-Truth Isolation):** Layer A (`GroundTruthSnapshot`, hidden well schedules, true drawdown, true volumes, true fault flags, `HydraulicFieldSnapshot`) must never be reachable by Layer C or Layer D code paths (verified by runtime `TypeError` checks and Pydantic `extra="forbid"`).
- **NFR-004 (Causality Guarantee):** Modifying future telemetry frames ($> t$) must produce zero change in any feature, residual, or detection output at timestamps $\le t$.
- **NFR-005 (Validation & Safety):** Reject non-finite values, invalid hydrogeological ranges, non-monotonic pumping schedules, and duplicate/corrupted scenario metadata explicitly.
- **NFR-006 (Bounded Memory & Interactive Performance):** Support responsive Streamlit reruns and bounded history storage suitable for local interactive execution on a standard laptop.

---

## 5. Failure Conditions & Known Limitations

### 5.1 Failure Conditions (Hard Reject / Safeguard Behavior)
- Non-positive $T$, $S \notin (0, 1)$, $r_w \le 0$, $\Delta t \le 0$, or NaN/Inf inputs $\rightarrow$ explicit `ValidationError` / `ValueError`.
- Layer A object passed into causal features or detection engine $\rightarrow$ immediate `TypeError`.
- Missing telemetry (`MISSING` / `NOT_SAMPLED`) $\rightarrow$ residual/detection degrades honestly to `INSUFFICIENT_EVIDENCE` / `UNAVAILABLE_*`; never silently becomes `0.0` or `NORMAL`.

### 5.2 Known Scientific & Operational Limitations
- Idealized homogeneous, isotropic, infinite confined Theis aquifer neglects wellbore storage, skin loss, well efficiency/turbulence, partial penetration, aquifer boundaries, heterogeneity, and natural recharge.
- Positive head residuals indicate unexplained hydraulic stress (or sensor/parameter/trend discrepancy) and are **not** uniquely attributable to unauthorized pumping or convertible to hidden flow rates without extra geological constraints.
- Synthetic uncertainty priors, thresholds, and ML metrics validate software behavior under simulation assumptions only—not empirical field accuracy.

---

## 6. Phase Completion Criteria (Gate Requirements)

| Phase | Required Gate Criteria |
|---|---|
| **Phase 0** | Approved `docs/` SRS, architecture, scientific assumptions, scenarios, isolation contract, and acceptance criteria; `app.py` untouched. |
| **Phase 1** | Physics solver passes analytical quadrature/reference verification, superposition, recovery, gradient, and boundary tests. |
| **Phase 2** | Clock, virtual sensors, exact vs. registered volume integration, `S01/S02/S04/S06` (+ extensions), and runtime isolation pass `pytest`. |
| **Phase 3** | Causal features, expected response, uncertainty propagation, and recovery metrics pass causality and missing-data invariants. |
| **Phase 4** | Episode-split Isolation Forest, statistical/physics baselines, fingerprinting, and evaluation metrics pass leakage/performance tests. |
| **Phase 5** | Streamlit 6-view control room + Plotly 3D/2D visualizations + exports verified via `AppTest` with rerun safety. |
| **Phase 6** | Complete end-to-end verification across scenarios, leakage audit, and scientific limitations documentation. |

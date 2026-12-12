# AQUATRACE Digital Twin — Acceptance & Validation Criteria

This document establishes quantitative validation gates, failure tests, and phase exit criteria for the Python/Streamlit AquaTrace Digital Twin.

---

## 1. Physics Engine Acceptance Criteria

| Check | Criterion / Pass Condition |
|---|---|
| **Zero pumping identity** | $Q = 0$ or $t \le \tau$ produces $s \equiv 0.0\text{ m}$ and zero gradient across all points. |
| **Analytical reference match** | `theis_drawdown()` agrees with independent `scipy.integrate.quad` integral $\int_u^\infty \frac{e^{-\xi}}{\xi}d\xi$ within relative error $\le 10^{-11}$ across $u \in [10^{-10}, 20]$. |
| **Monotonicity** | Drawdown increases strictly monotonically with $Q > 0$ and decreases strictly monotonically with radial distance $r > r_w$. |
| **Superposition & recovery** | Multi-well drawdowns sum to `total_drawdown_m` within `1e-12`; pumping cessation drives smooth asymptotic recovery ($0 < s(t_{\text{post}}) < s(t_{\text{stop}})$). |
| **Spatial grid & gradients** | 2D grid fields match point evaluation at shared coordinates; analytical gradients match central finite-difference head slopes within `1e-6` outside wellbore $r_w$. |
| **Validation rejection** | $T \le 0$, $S \le 0$, $S \ge 1$, $r_w \le 0$, non-finite inputs, and unsorted schedules raise explicit `ValueError` / `ValidationError`. |

---

## 2. Simulation, Volume & Virtual Sensor Criteria

| Check | Criterion / Pass Condition |
|---|---|
| **Seed & reset reproducibility** | Running the same scenario and seed produces identical Layer A & Layer B history; `reset()` reproduces bit-identical replays. |
| **Schedule volume integration** | Exact schedule integration recovers closed-form integrals (e.g., $180\text{ m}^3/\text{d}$ on $[0.25, 2.0]\text{ d} = 315.0\text{ m}^3$ exact) independent of timestep $\Delta t$. |
| **Registered flow integration** | Slow flow sensors and short/long gaps integrate strictly from `VALID` samples; missing intervals never become `0.0` and trigger `partial` / `unavailable` coverage metadata. |
| **Independent channel validity** | Water-level dropout keeps valid flow measurements valid (`flow=VALID`, `water_level=MISSING`), and flow dropout preserves valid water-level readings. |
| **Fault non-contamination** | Injecting spikes, drift, frozen values, or dropout modifies Layer B telemetry only and leaves Layer A `GroundTruthSnapshot` unchanged. |

---

## 3. Causality, Isolation & Detection Criteria

| Check | Criterion / Pass Condition |
|---|---|
| **Future-data invariance** | Corrupting all telemetry frames at $t > t_k$ produces zero diff in any Layer C feature, Layer D residual, uncertainty, or detection output at $t \le t_k$. |
| **Ground-truth isolation** | Passing `SimulationSession`, `GroundTruthSnapshot`, or `HydraulicFieldSnapshot` into feature/detection constructors raises `TypeError`; Pydantic rejects ground-truth keys on observable schemas. |
| **`S01` & `S02` specificity** | Resting (`S01`) and registered pumping (`S02`) maintain near-zero residuals (`mean |R_head| < sigma_R`) and converge to `NORMAL` without unexplained-extraction false alerts. |
| **`S04` interference accuracy** | Combined drawdown from two monitored wells sums accurately in expected response; no false anomaly triggered. |
| **`S06` unregistered extraction sensitivity** | Hidden `well_b` does not enter expected response (`per_well_expected_drawdown_m` contains `well_a` only), produces persistent positive $R_{\text{head}} > 3\sigma_R$ after $t = 0.6\text{ d}$, and triggers `POSSIBLE_UNEXPLAINED_DRAWDOWN` with explainable evidence. |
| **Uncertainty sensitivity** | Parametric perturbations ($\sigma_T, \sigma_S, \sigma_Q, \sigma_{H_0}, \sigma_{\text{pz}}$) scale $\sigma_{R_{\text{head}}}$ accurately; constant zero residual yields nonzero uncertainty; unavailable flow/head inputs mark `uncertainty_available = False`. |
| **Fault & outage discrimination** | Drift/spikes/frozen sensors (`S08`–`S10`) and telemetry gaps (`S11`) degrade evidence to `SENSOR_FAULT` / `INSUFFICIENT_EVIDENCE` / `PARTIAL_EVIDENCE` rather than asserting extraction. |
| **ML evaluation integrity** | Train/test datasets split strictly by episode ID; Isolation Forest, statistical detector, physics thresholding, and hybrid rules are benchmarked side-by-side on precision, recall, F1, false-positive rate, latency, and fault discrimination. |

---

## 4. Streamlit & Plotly UI Criteria

- **Rerun safety (`AppTest`):** Repeatedly rerunning `app.py` or changing UI tabs, chart toggles, or camera/overlay checkboxes never advances `simulation.clock.current_step` or alters stored telemetry.
- **Interactive controls:** Scenario selection (`S01`, `S02`, `S04`, `S06`), `Step`, `Run`, `Pause`, `Reset`, parameter controls, and JSON/CSV export operate end-to-end without uncaught exceptions.
- **3D scientific fidelity:** Plotly 3D potentiometric surface heights match `HydraulicFieldSnapshot.head_m` / computed grid values directly with explicit vertical exaggeration factor labeling.
- **No false legal/empirical claims:** UI copy consistently states *"possible unexplained hydraulic stress"* (never *"illegal extraction confirmed"*) and labels synthetic electrical/prior assumptions clearly.

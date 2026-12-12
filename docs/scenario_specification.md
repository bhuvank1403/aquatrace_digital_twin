# AQUATRACE Digital Twin — Scenario Specification

All scenarios are stored as declarative JSON configs validated against `SimulationConfig` (Layer A simulation inputs + Layer B sensor parameters + Layer E ground-truth metadata). Note that `ground_truth_labels` and `expected_behavior` reside strictly in Layer A/E and **never** enter Layer C or Layer D inference.

---

## 1. Common Baseline Aquifer & Geometry Reference (Default Template)

Unless overridden per scenario:
- **Domain:** $200\text{ m} \times 200\text{ m}$ ($x, y \in [-100, +100]\text{ m}$), grid resolution $41 \times 41$.
- **Confined Aquifer:** $T = 120.0\text{ m}^2/\text{d}$, $S = 2.0 \times 10^{-4}$, $H_0 = 45.0\text{ m}$, thickness $b = 25.0\text{ m}$, background trend `none`.
- **Default Registered Well (`well_a`):** $(x, y) = (-35.0, 0.0)\text{ m}$, $r_w = 0.15\text{ m}$, `monitored = True`.
- **Default Observation Piezometer (`pz_1`):** $(x, y) = (5.0, 10.0)\text{ m}$ ($r \approx 41.23\text{ m}$ from `well_a`), noise $\sigma = 0.005\text{ m}$.

---

## 2. Core Required Phase 1–3 Scenarios (`S01`, `S02`, `S04`, `S06`)

### S01 — No Pumping Baseline
- **Purpose:** Verify quiescent aquifer stability under sensor noise without false anomaly alerts.
- **Configuration:** `duration_days = 1.0`, `timestep_days = 5/1440` ($5\text{ min}$), `well_a` idle ($Q = 0\text{ m}^3/\text{d}$), no hidden wells, Gaussian noise $\sigma = 0.005\text{ m}$ on `pz_1`.
- **Layer A Ground Truth:** $s_{\text{true}} \equiv 0.0\text{ m}$, $H_{\text{true}} \equiv 45.0\text{ m}$, $V_{\text{true}} = 0.0\text{ m}^3$, `unregistered_extraction = False`.
- **Expected Physics & Detection Behavior:** $s_{\text{expected}} = 0.0\text{ m}$, zero-mean noise residuals ($|R_{\text{head}}| \lesssim 3\sigma_R$), detector state stabilizes at `NORMAL` once warm-up completes.

### S02 — Single Registered Well Pumping
- **Purpose:** Verify single-well Theis transient drawdown and confirm legitimate registered extraction is not misclassified as anomalous.
- **Configuration:** `duration_days = 2.0`, `timestep_days = 5/1440`, `well_a` steps from $0$ to $Q = 180.0\text{ m}^3/\text{d}$ at $t = 0.25\text{ d}$ through $t = 2.0\text{ d}$ ($V_{\text{true}} = 315.0\text{ m}^3$). Registered flow noise $\sigma_Q = 0.5\text{ m}^3/\text{d}$.
- **Layer A Ground Truth:** Analytical Theis drawdown matching `well_a` at `pz_1` ($s(2.0\text{ d}) \approx 0.836\text{ m}$), `unregistered_extraction = False`.
- **Expected Physics & Detection Behavior:** Observed drawdown tracks expected drawdown closely; $R_{\text{head}}$ stays near zero within uncertainty bounds $\sigma_R$; detector maintains `NORMAL`.

### S04 — Two Registered Wells with Hydraulic Interference
- **Purpose:** Verify spatial and temporal superposition across two monitored wells and demonstrate additive drawdown interference without triggering false anomalies.
- **Configuration:** `duration_days = 2.0`, `timestep_days = 5/1440`:
  - `well_a` (`monitored = True`, $(-35, 0)\text{ m}$): $Q = 150.0\text{ m}^3/\text{d}$ starting at $t = 0.1\text{ d}$.
  - `well_b` (`monitored = True`, $(35, 20)\text{ m}$): $Q = 200.0\text{ m}^3/\text{d}$ starting at $t = 0.5\text{ d}$.
  - `pz_1` at $(5, 10)\text{ m}$ observes both wells simultaneously.
- **Layer A Ground Truth:** $s_{\text{true}} = s_{\text{well\_a}} + s_{\text{well\_b}}$; both pumping schedules are observable via registered flow sensors; `unregistered_extraction = False`.
- **Expected Physics & Detection Behavior:** Reconstructed expected response sums `well_a` and `well_b` contributions; $R_{\text{head}}$ stays near zero; 3D potentiometric surface exhibits coalescing drawdown cones; detector remains `NORMAL`.

### S06 — Registered Pumping Plus Unregistered Extraction Well
- **Purpose:** Primary test case demonstrating detection of unexplained hydraulic stress caused by a hidden unmonitored well without exposing hidden schedules to Layer C/D.
- **Configuration:** `duration_days = 2.0`, `timestep_days = 5/1440`:
  - `well_a` (`monitored = True`, $(-35, 0)\text{ m}$): registered $Q = 180.0\text{ m}^3/\text{d}$ starting at $t = 0.1\text{ d}$.
  - `well_b` (`monitored = False`, $(30, 15)\text{ m}$): **unregistered** pumping $Q = 240.0\text{ m}^3/\text{d}$ starting at $t = 0.6\text{ d}$.
  - `pz_1` at $(5, 10)\text{ m}$ ($r \approx 25.5\text{ m}$ from `well_b`).
- **Layer A Ground Truth:** Both `well_a` and `well_b` drive $H_{\text{true}}$; `well_b` is flagged hidden (`monitored = False`, excluded from `ObservableSimulationContext` and `TelemetryFrame`).
- **Expected Physics & Detection Behavior:**
  - Before $t = 0.6\text{ d}$: observed drawdown matches `well_a` alone ($R_{\text{head}} \approx 0$).
  - After $t = 0.6\text{ d}$: `pz_1` drops faster and deeper than `well_a` explains; persistent positive residual $R_{\text{head}} > 0$ grows above $+1.0\text{ m}$ ($\gg 3\sigma_R$).
  - Detector emits `POSSIBLE_UNEXPLAINED_DRAWDOWN` with transparent physical evidence (citing residual magnitude in $\text{m}$, persistence, uncertainty, and non-attribution caveats—never confirming *"illegal extraction"* or inverting `well_b`'s rate).

---

## 3. Planned Extended Diagnostic Scenarios (`S03`, `S05`, `S07`–`S12`)

Specified cleanly for phased rollout to cover recovery, intermittent cycles, sensor faults, telemetry outages, and model limitations:

| ID | Scenario Name | Hydrological / Sensor Condition | Expected System / Detector Hypothesis |
|---|---|---|---|
| **S03** | Pump Shutdown & Normal Recovery | `well_a` stops pumping at $t = 1.0\text{ d}$; observation continues through $t = 2.5\text{ d}$. | Asymptotic recovery via superposition; residual near zero; recovery phase `ACTIVE_RECOVERY` $\to$ `RECOVERED`. |
| **S05** | Multi-Well Variable Superposition | Three registered wells with staggered rate steps and stops; multiple piezometers. | Superposition matches all sensors; fingerprint & expected response follow multi-step schedules. |
| **S07** | Legitimate High-Demand / Intermittent Pumping | High-rate or pulsed fully registered pumping on `well_a`. | Large drawdown is explained by registered flow; must **not** false-alarm as unexplained extraction. |
| **S08** | Sensor Spikes & Noise Burst | Transient spikes and elevated piezometer noise without hidden pumping. | Differentiated as transient noise / `SENSOR_FAULT` or uncertainty increase rather than sustained extraction alert. |
| **S09** | Sensor Bias & Gradual Drift | Linear negative drift on `pz_1` mimics increasing drawdown. | Triggers residual / drift anomaly evidence listing sensor drift as an explicit alternative explanation. |
| **S10** | Frozen Water-Level Sensor | `pz_1` locks at a constant reading during active registered pumping. | Observable constant-reading streak flagged (`PARTIAL_EVIDENCE` / `SENSOR_FAULT`), not normal drawdown match. |
| **S11** | Telemetry Interruption | Missing water-level or flow blocks (`MISSING`). | Missing readings remain `None`; detector emits `INSUFFICIENT_EVIDENCE` / stale alert rather than `NORMAL` or `0.0`. |
| **S12** | Prescribed Background Trend / Parameter Mismatch | Linear background head decline (`-0.2 m/d`) OR detection assumed $T, S$ differs from true $T, S$ without hidden pumping. | Explicitly demonstrates false-positive vulnerability from regional head decline or parameter mismatch without hidden wells. |

---

## 4. Scenario Schema & Validation Rules

Every JSON scenario file must specify:
- `scenario_id` (matching filename prefix `Sxx`), `name`, `description`, `random_seed` (`int >= 0`).
- `aquifer` (`AquiferConfig`), `grid` (`GridConfig`), `background_trend` (`PrescribedBackgroundTrend`).
- `wells` (`list[WellConfig]`), `piezometers` (`list[PiezometerConfig]`).
- `duration_days > 0`, `timestep_days > 0`.
- `ground_truth_labels` (`has_unregistered_extraction`, `anomaly_onset_days`, `expected_behavior`, `notes` — stripped before Layer B/C/D).
- Loader must reject duplicate `scenario_id` values, filename-vs-ID mismatches, invalid aquifer constants, and non-monotonic schedules.

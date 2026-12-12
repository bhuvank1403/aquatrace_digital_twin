# AQUATRACE Digital Twin — System Architecture

**Stack:** Python 3.13 | Streamlit | Plotly | NumPy | SciPy | Pandas | Scikit-learn | Pydantic | Joblib | Pytest

---

## 1. High-Level Architectural Principles

1. **Strict UI–Domain Separation:** All hydrogeological physics, virtual sensors, simulation state, causal feature extraction, expected-response modeling, ML detection, and evaluation live inside pure Python modules under `aquatrace/`, with zero Streamlit imports outside `aquatrace/ui/` and `app.py`.
2. **One-Way Information Flow (Layers A $\to$ E):** Hidden simulation ground truth (Layer A) feeds sensor simulation (Layer B) and post-hoc evaluation (Layer E) only. Causal features (Layer C) and detection/ML/recovery (Layer D) consume strictly sanitized Layer B observable telemetry and configured public aquifer/well metadata.
3. **Deterministic Clock Decoupled from Streamlit Reruns:** Because Streamlit re-executes `app.py` top-to-bottom on every widget interaction, the active `SimulationSession` and causal pipeline objects persist inside `st.session_state`. Advancing time requires an explicit user trigger (`Step`, `Run Next N Steps`, bounded `Play` tick, or `Run Full Scenario`), never a passive script rerun.

---

## 2. Layered Logical Architecture

```text
+-----------------------------------------------------------------------+
|                Streamlit UI & Plotly Visualization (app.py / ui/)      |
|  1. Overview   2. Simulation Config   3. 3D Aquifer   4. Sensors      |
|  5. Extraction Detection              6. Evaluation & Reporting       |
+-------------------+-----------------------------------+---------------+
                    | Reads B, C, D                     | Layer E tab only
                    v                                   v
+-----------------------------------+    +------------------------------+
| LAYER C & D: Observable Inference |    | LAYER E: Post-Hoc Evaluation |
| - features/ (causal <= t only)    |    | - Compares Layer D vs Layer A|
| - detection/expected_response.py  |    | - Precision/Recall/F1/Latency|
| - detection/uncertainty.py        |    | - CSV & JSON Export          |
| - detection/fingerprinting.py     |    +--------------+---------------+
| - detection/ml_models.py          |                   ^
| - detection/hybrid_detector.py    |                   | True labels &
+-------------------+---------------+                   | hidden well B
                    ^                                   |
                    | Sanitized ObservableDetectionBundle (deep copy)
+-------------------+-----------------------------------+---------------+
| LAYER B: Observable Telemetry     | LAYER A: Hidden Simulation Truth  |
| - Monitored PZ head (noisy/fault) | - True well schedules (incl. hidden|
| - Monitored well registered flow  |   unregistered wells)             |
| - Synthetic current/voltage/power | - True hydraulic field & head     |
| - Per-channel ChannelValidity     | - True drawdown & volumes         |
| - Observable quality flags        | - Injected true sensor fault flags|
+-------------------+---------------+-------------------+---------------+
                    ^                                   ^
                    +----------------+------------------+
                                     |
+------------------------------------+----------------------------------+
|               Core Simulation & Confined Aquifer Physics              |
| - simulation/clock.py + engine.py + integrator.py                     |
| - hydraulics/theis.py + superposition.py + field.py (SciPy + NumPy)   |
+-----------------------------------------------------------------------+
```

---

## 3. Target Module Structure & Data Contracts

| Layer / Package | Key Components | Primary Inputs | Primary Outputs |
|---|---|---|---|
| `aquatrace/schemas/` | `AquiferConfig`, `WellConfig`, `PumpingStepEvent`, `SimulationConfig`, `TelemetryFrame`, `GroundTruthSnapshot`, `CausalFeatureSet`, `HydraulicResidualFrame`, `DetectionOutput` | Dicts / JSON / user widgets | Validated immutable/strict Pydantic models (`extra="forbid"`) |
| `aquatrace/hydraulics/` | `theis.py`, `superposition.py`, `field.py`, `units.py` | `WellConfig[]`, observation $(x,y)$, $t$, `AquiferConfig` | Drawdown (`m`), hydraulic head (`m`), gradients ($\text{m/m}$), 2D grid fields |
| `aquatrace/sensors/` | `base.py`, `channels.py` | True head (`m`), true pumping rate ($\text{m}^3/\text{d}$), seeded RNG | `ObservableMeasurement` with `ChannelValidity` and quality flags |
| `aquatrace/simulation/` | `clock.py`, `integrator.py`, `observable.py`, `engine.py` | `SimulationConfig`, runtime pumping overrides | Layer A `GroundTruthSnapshot`, `HydraulicFieldSnapshot`, Layer B `TelemetryFrame`, `ObservableDetectionBundle` |
| `aquatrace/features/` | `rolling.py`, `hydraulic_features.py`, `pumping_features.py`, `recovery_features.py`, `pipeline.py` | `ObservableSimulationContext`, `TelemetryFrame` | Timestamped `CausalFeatureSet` (using $\le t$ only) |
| `aquatrace/detection/` | `expected_response.py`, `uncertainty.py`, `fingerprinting.py`, `ml_models.py`, `hybrid_detector.py`, `recovery_monitor.py` | `ObservableSimulationContext`, `TelemetryFrame`, `CausalFeatureSet` | `HydraulicResidualFrame`, `UncertaintyBreakdown`, `FingerprintComparison`, `DetectionOutput`, `RecoveryAssessment` |
| `aquatrace/evaluation/` | `metrics.py`, `exporter.py` | Layer D outputs + Layer A ground truth (post-hoc) | Confusion metrics, latency, CSV/JSON downloadable bundles |
| `aquatrace/ui/` | `state.py`, `controls.py`, `plot_3d.py`, `charts.py`, `panels.py` | `st.session_state` controller & simulation outputs | Interactive Streamlit pages & Plotly 2D/3D figures |

---

## 4. Streamlit Execution & Session Lifecycle

1. **Initialization:** `ui/state.py` initializes `SimulationSession`, `CausalFeaturePipeline`, `ExpectedHydraulicResponseEngine`, `HybridDetector`, and `RecoveryMonitor` in `st.session_state` upon first load or scenario selection.
2. **Configuration & Scenario Loading:** Edits in *Simulation Configuration* update draft parameters cleanly and prompt/apply via explicit *Apply & Reset Session* so active ground truth and detection histories never mix mismatched configurations.
3. **Stepping & Playback:**
   - **Step Forward:** Calls `session.step()` once $\to$ updates Layer A & Layer B $\to$ passes deep-copied `TelemetryFrame` through Layer C (`process_frame`) $\to$ updates Layer D (`evaluate_step`, `detect_step`, `assess_recovery`).
   - **Controlled Playback:** Runs $N$ bounded simulation steps per rerun cycle (or timed step batch) with an explicit `Pause` interrupt rather than unbounded loops blocking Streamlit threads.
   - **Historical Inspection / Replay:** A timeline scrubber selects any already-computed step index $0 \le k \le k_{\text{current}}$ to render the historical 3D field (`HydraulicFieldSnapshot` if ground truth display toggled, or observable well/piezometer markers) and charts without re-simulating or mutating clock state.
4. **3D Visualization Contract (`plot_3d.py`):**
   - Renders Plotly `Surface` for the confined **potentiometric surface** $H(x,y,t)$ directly from `field.py` grid values (with an explicitly displayed vertical exaggeration slider).
   - Renders geological confining layer bounding boxes visually clearly labeled as idealized homogeneous confined geometry (no false claim of multi-layer heterogeneous flow simulation).
   - Plots pumping well casings, pump status indicators, and non-pumping piezometer probes separately, with toggleable gradient cones/vectors derived strictly from `theis_drawdown_gradient_cartesian`.

---

## 5. Runtime Boundary & Data Leakage Controls

- **Entry-Point Guards:** `CausalFeaturePipeline`, `ExpectedHydraulicResponseEngine`, `HybridDetector`, and `RecoveryMonitor` perform explicit `isinstance` checks rejecting `SimulationSession`, `SimulationConfig`, `GroundTruthSnapshot`, `HydraulicFieldSnapshot`, and any well object containing hidden schedules.
- **Deep Copying:** `extract_observable_inputs(session)` returns an `ObservableDetectionBundle` containing deep-copied `ObservableSimulationContext` and `TelemetryFrame` lists so mutating simulation internals or detector caches never leaks references across layers.
- **Post-Hoc Evaluation Isolation:** `evaluation/metrics.py` is only invoked in the *Evaluation and Reporting* view (or offline test/benchmark scripts) after detection frames are finalized; hidden Layer A labels never feed detector parameters or thresholds.

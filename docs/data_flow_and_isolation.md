# AQUATRACE Digital Twin — Data Flow & Ground-Truth Isolation Contract

This document defines the five information layers (A–E), their exact schemas, permitted data flows, and runtime enforcement checks preventing target leakage and future-data leakage.

---

## 1. Five-Layer Isolation Model

| Layer | Name | Contains | Permitted Producers | Permitted Consumers |
|---|---|---|---|---|
| **Layer A** | Hidden Simulation Truth | Unmonitored well existence & true schedules (`well_b`), true extraction rates & analytical volumes $V_{\text{true}}$, true head $H_{\text{true}}(x,y,t)$, true drawdown breakdown, true injected sensor fault states, `HydraulicFieldSnapshot`, scenario `ground_truth_labels`. | `SimulationSession`, `hydraulics/` | Virtual sensor simulator (to corrupt into Layer B), 3D visual ground-truth overlay (display-only when toggled), Layer E post-hoc evaluation. |
| **Layer B** | Observable Sensor Telemetry | Deep-copied `ObservableSimulationContext` (monitored wells only + configured priors) and `TelemetryFrame` (`measured_head_m`, registered flow rate & coverage-tracked volume, synthetic electrical readings, independent `ChannelValidity`, observable `SensorQualityFlag`). | `sensors/`, `integrator.py`, `observable.py` | Layer C (`features/`), Layer D (`detection/`), Streamlit observable dashboards. |
| **Layer C** | Causal Derived Features | Timestamp-aware rolling statistics, drawdown/recovery rates & accelerations, observable pump-state flags, flow/electrical conflict flags, data-quality availability ratios computed using $\le t$ only. | `features/pipeline.py` | Layer D (`detection/`), feature charts. |
| **Layer D** | Detection & Recovery Outputs | Expected drawdown/head from registered pumping, canonical residual $R_{\text{head}}$ (`m`), 1-sigma `UncertaintyBreakdown`, borewell fingerprint score, ML anomaly score, persistence counter, explainable `DetectionOutput`, `RecoveryAssessment`. | `detection/` | Streamlit Detection & Monitoring UI, Layer E post-hoc evaluation. |
| **Layer E** | Post-Hoc Evaluation | Confusion metrics, precision, recall, F1, detection latency, false-positive rate, ground-truth vs. detected comparisons, CSV/JSON reports. | `evaluation/` | Streamlit *Evaluation and Reporting* view, benchmark reports (`pytest`). |

---

## 2. Hard Isolation Rules (Zero Leakage Invariants)

1. **No Unmonitored Well Leakage:** `extract_observable_inputs(session)` filters `wells` strictly to `w.monitored == True`, strips every `WellConfig.schedule`, and omits `ground_truth_labels` completely.
2. **No True Fault Label Leakage:** Layer B `quality_flags` reflect only observable signal sanity checks (e.g., `MISSING` from `None`, `NOISY`); hidden ground-truth labels (`bias`, `drift_rate`, `spike_active`, `frozen_fault_active`) remain exclusively inside `GroundTruthSnapshot`.
3. **No Shared Mutable References:** Every frame and context passed out of Layer A is produced via Pydantic `.model_copy(deep=True)`. Mutating Layer B/C/D containers cannot modify `SimulationSession` history or ground truth.
4. **Runtime Boundary Enforcement:** Entry points of `CausalFeaturePipeline`, `ExpectedHydraulicResponseEngine`, `FingerprintEngine`, `AnomalyDetector`, and `RecoveryMonitor` verify `isinstance` types at runtime and explicitly raise `TypeError` if passed `SimulationSession`, `SimulationConfig`, `GroundTruthSnapshot`, or `HydraulicFieldSnapshot`.
5. **Pydantic `extra="forbid"`:** All observable schemas reject unexpected hidden attributes (such as `actual_well_rates_m3_per_day` or `true_drawdown_m`) with `ValidationError`.
6. **Display-Only Ground-Truth Overlay Guarantee:** Toggling hidden Well B or true cones ON/OFF in the Streamlit *3D Aquifer Visualization* tab reads only UI state (`show_ground_truth: bool`) and must never re-run or alter Layer C/D outputs.

---

## 3. Causal Processing & ML Split Invariants

### 3.1 Strictly Causal Online Guarantee
For any simulation timestamp $t_k$:
- Computing Layer C features or Layer D outputs on telemetry prefix $[t_0, \dots, t_k]$ must equal computing them on the full series $[t_0, \dots, t_N]$ evaluated up to $t_k$.
- Modifying or corrupting any frame $t_m > t_k$ must leave all outputs at $t_0, \dots, t_k$ bit-for-bit identical.
- Prohibited operations: centered rolling windows, future interpolation (`bfill`), global min-max/z-score scaling across full runs, or offline smoothing (`filtfilt`, Savitzky–Golay with right neighbors).

### 3.2 Episode-Level ML Splitting Invariant
- Training sets for Isolation Forest and fingerprint baselines must be split strictly by **complete simulation episode ID / seed**—never by randomly shuffling overlapping sliding-window time-series rows from the same simulation run.
- Only causal observable features from Layer C/D (`ChannelStatus.VALID` availability checked explicitly) may enter ML models; missing features remain imputed/flagged explicitly or return unavailable scores rather than silently passing `0.0`.

---

## 4. Streamlit Session State Boundary

```text
st.session_state["aquatrace_session"]      -> SimulationSession (holds Layer A + generates Layer B)
st.session_state["aquatrace_bundle"]       -> ObservableDetectionBundle (Layer B only; synced via extract_observable_inputs)
st.session_state["aquatrace_features"]     -> list[dict[str, CausalFeatureSet]] (Layer C)
st.session_state["aquatrace_residuals"]    -> list[HydraulicResidualFrame] (Layer D physics)
st.session_state["aquatrace_detections"]   -> list[DetectionOutput] (Layer D hybrid + ML)
st.session_state["aquatrace_evaluation"]   -> PostHocEvaluation (Layer E, computed on demand only)
```

Detection components inside `st.session_state` hold references **only** to `aquatrace_bundle` and upstream Layer C/D caches—never to `aquatrace_session`.
